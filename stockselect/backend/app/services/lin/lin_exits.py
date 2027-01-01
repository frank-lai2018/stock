"""逐檔賣出檢查：交易帳上每一筆還沒賣的股票，照強哥週線突破的規則該不該賣、離賣出價還有多遠。

出場規則和正式策略（E2）、研究基準（Q）相同，收盤後檢查，任何一條成立就是下一個交易日開盤賣：
  停損     盤中最低價碰到買價的八成
  回落     收盤價比買進後最高的收盤價低 15%；買進後沒有漲過，就和買價比
  大盤轉弱 加權指數和電子股平均都在季線（60 日均線）下
成立過就算數，之後漲回來也一樣，直到交易帳記了賣出。研究裡停損是盤中就賣；改成隔天開盤賣，每年報酬只差 0.1 點左右。

交易帳沒有記是照哪套規則買的，所以每一檔股票都檢查；買進前一週內的週四名單上有這檔，才註明是哪一套名單。
ETF 沒有研究過，不檢查。比較時用還原價，除權息不會造成假的賣出；顯示時換回當天看得到的價格。只讀資料庫，不寫入。
"""
from datetime import date, timedelta
from functools import lru_cache

import pandas as pd

import research_lin_forward as fw
import research_lin_forward_q as fq

from ... import db
from ...strategies import execution, ledger
from . import lin_screener

VERSION = "lin-exits-v1"
STOP, FALL = fw.E2_RULE[2], fw.E2_TRAIL
LISTS = dict(E2="正式策略", Q="研究基準")
SAME = 1 + 1e-9                 # 剛好等於也算碰到，不受小數誤差影響


def text(price):
    """價格最多兩位小數，後面的零不寫。"""
    return f"{price:,.2f}".rstrip("0").rstrip(".")


def tradable(price):
    """不高於這個數字的最高成交價位；收盤或盤中跌到這裡，就是碰到了。"""
    nearest = execution.to_tick(price)
    return nearest if nearest <= price * SAME else execution.tick_down(price)


# ---------- 交易帳 ----------

def positions(transactions):
    """還沒賣的買進。同一檔同一天買的算一筆，買價取平均；配股（買價 0）併入同一檔最早的那一筆。"""
    groups, out = {}, []
    for t in transactions:
        groups.setdefault((t.get("user_id"), t["stock_id"]), []).append(t)
    for (user, stock), rows in sorted(groups.items(), key=lambda x: (str(x[0][0]), x[0][1])):
        days, gifts = {}, []
        for lot in ledger.build(rows)["open_lots"]:
            day = execution.day(lot["date"])
            if lot["price"] > 0:
                shares, cost = days.get(day, (0., 0.))
                days[day] = (shares + lot["shares"], cost + lot["shares"] * lot["price"])
            else:
                gifts.append((day, lot["shares"]))
        mine = [dict(user=user, stock=stock, day=day, shares=shares, price=cost / shares) for day, (shares, cost) in sorted(days.items())]
        if gifts and mine:
            mine[0]["shares"] += sum(shares for _, shares in gifts)
        elif gifts:
            mine = [dict(user=user, stock=stock, day=min(day for day, _ in gifts), shares=sum(shares for _, shares in gifts), price=None)]
        out += mine
    return out


def transactions(user_id=None, until=None):
    """一個使用者的交易；沒有指定時只看管理者的（LINE 收件人是這台電腦的主人，不能收到別人的持股）。"""
    if not db.query("SELECT to_regclass('public.trade_log') AS t")[0]["t"]:
        return []
    who = "t.user_id = %(user)s" if user_id is not None else "(t.user_id IS NULL OR u.role = 'admin')"
    return db.query(
        "SELECT t.id, t.user_id, t.stock_id, t.action, t.trade_date, t.shares, t.price, t.fee, t.tax "
        f"FROM trade_log t LEFT JOIN app_user u ON u.id = t.user_id WHERE {who} "
        "AND (%(until)s::date IS NULL OR t.trade_date <= %(until)s) ORDER BY t.trade_date, t.id",
        {"user": user_id, "until": until})


# ---------- 規則 ----------

def check(position, bars, weak=()):
    """一筆買進從買進日到最後一根 K 線的檢查。bars 是這檔的日線（還原價，raw_* 是原始價），weak 是大盤轉弱的日子。"""
    out = dict(position, state="unknown", since=None, reasons=[], why="", notes=[])
    bars = sorted((b for b in bars if execution.day(b["trade_date"]) >= position["day"] and execution.factor(b)
                   and all(execution.number(b.get(k)) for k in ("low", "raw_low", "raw_high"))), key=lambda b: execution.day(b["trade_date"]))
    if position["price"] is None:
        out["notes"].append("配股沒有買價，無法檢查")
        return out
    if not bars:
        return dict(out, state="waiting")
    first, last = bars[0], bars[-1]
    if execution.day(first["trade_date"]) != position["day"]:
        out["notes"].append("買進日沒有行情，請核對日期")
    elif not float(first["raw_low"]) / 1.001 <= position["price"] <= float(first["raw_high"]) * 1.001:
        out["notes"].append("買價不在當天的高低價之間，請核對")
    paid = position["price"] * execution.factor(first)
    peak, peak_day = paid, None
    turned = min((d for d in weak if d >= position["day"]), default=date.max)         # 買進後大盤第一次轉弱；那天停牌的，從下一次有行情算
    for bar in bars:
        day, now, low, close = execution.day(bar["trade_date"]), execution.factor(bar), float(bar["low"]), float(bar["close"])
        if close > peak * SAME:
            peak, peak_day = close, day
        found = [name for name, hit in (("stop", low <= paid * (1 - STOP) * SAME), ("fall", close <= peak * (1 - FALL) * SAME), ("market", day >= turned)) if hit]
        if found and out["since"] is None:
            told = dict(
                stop=f"盤中最低 {text(low / now)}，碰到停損價 {text(tradable(paid * (1 - STOP) / now))}",
                fall=f"收 {text(close / now)}，比{'買進後最高的收盤價' if peak_day else '買價'} {text(peak / now)} 低 {100 * (1 - close / peak):.1f}%",
                market="加權和電子股平均都在季線下")
            out.update(since=day, reasons=found, why="；".join(told[name] for name in found))
    now, close = execution.factor(last), float(last["close"])
    line = peak * (1 - FALL)
    return dict(out, state="sell" if out["since"] else "hold", last_day=execution.day(last["trade_date"]), close=close / now, gain_pct=100 * (close / paid - 1),
                peak=peak / now, peak_day=peak_day, sell_close=tradable(line / now), sell_low=tradable(paid * (1 - STOP) / now), room_pct=100 * (line / close - 1))


# ---------- 大盤與名單 ----------

@lru_cache(maxsize=2)
def _weak_days(stamp):
    b, s = fw.data.load("new", cache=lin_screener.CACHE / "neck")
    twse = fw.rg.load_twse()
    days = [d.date() for d in b.c.index]
    return frozenset(d for d, below in zip(days, fw.dual_below_ma60(b, s, twse)) if below), min(days[-1], twse.index[-1].date())


def weak_days():
    """(大盤轉弱的日子, 檢查到哪一天)；和網頁上方「雙破季線」同一份快取。快取讀不到時沒有日期。"""
    try:
        return _weak_days(lin_screener.fingerprint())
    except Exception:
        return frozenset(), None


def published():
    """每晚登錄的週四名單：{股票: {(名單日, 哪一套)}}。"""
    out = {}
    for path, engine in ((fw.LOG, "E2"), (fq.LOG, "Q")):
        if not path.exists():
            continue
        log = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        for r in (log[log.engine == engine] if "engine" in log else log).itertuples():
            out.setdefault(r.stock, set()).add((date.fromisoformat(r.signal_day), engine))
    return out


def on_list(position, lists):
    """買進前一週內的週四名單上有沒有這檔。"""
    found = sorted((day, engine) for day, engine in lists.get(position["stock"], ()) if timedelta(0) < position["day"] - day <= timedelta(7))
    return [f"{day:%m/%d} {LISTS[engine]}" for day, engine in found]


# ---------- 整份檢查 ----------

def report(user_id=None, until=None):
    """網頁與 LINE 共用：每一筆還沒賣的股票的檢查結果。該賣的排前面（越新越前面），其餘照離賣出價的遠近排。"""
    until = execution.day(until) if until else None
    as_of = db.query("SELECT max(trade_date) AS d FROM price_daily WHERE %(until)s::date IS NULL OR trade_date <= %(until)s", {"until": until})[0]["d"]
    mine = positions(transactions(user_id, until))
    ids = sorted({p["stock"] for p in mine})
    info = {r["stock_id"]: r for r in db.query("SELECT stock_id, name, security_type FROM stock WHERE stock_id = ANY(%(ids)s)", {"ids": ids})} if ids else {}
    name = lambda stock: (info.get(stock) or {}).get("name") or stock
    funds = {stock for stock in ids if (info.get(stock) or {}).get("security_type") == "etf"}
    mine = [p for p in mine if p["stock"] not in funds]
    bars, days = {}, []
    if mine:
        for r in db.query("SELECT stock_id, trade_date, adj_low AS low, adj_close AS close, low AS raw_low, high AS raw_high, close AS raw_close FROM price_daily "
                          "WHERE stock_id = ANY(%(ids)s) AND trade_date BETWEEN %(since)s AND %(as_of)s ORDER BY stock_id, trade_date",
                          {"ids": sorted({p["stock"] for p in mine}), "since": min(p["day"] for p in mine), "as_of": as_of}):
            bars.setdefault(r["stock_id"], []).append(r)
        days = sorted({execution.day(b["trade_date"]) for rows in bars.values() for b in rows} | ({as_of} if as_of else set()))
    weak, checked = weak_days()
    lists, rows = published(), []
    for p in mine:
        r = check(p, bars.get(p["stock"], []), weak)
        if r["state"] == "waiting" and as_of and p["day"] <= as_of:
            r.update(state="unknown", notes=[*r["notes"], "找不到買進日之後的行情"])
        elif r.get("last_day") and r["last_day"] < as_of:
            r["notes"].append(f"{r['last_day']:%m/%d} 之後沒有行情")
        rows.append(dict(r, name=name(p["stock"]), lists=on_list(p, lists)))
    order = dict(sell=0, hold=1, waiting=2, unknown=3)
    rows.sort(key=lambda r: (order[r["state"]], -r["since"].toordinal() if r["since"] else 0, -r.get("room_pct", 0), r["stock"], r["day"]))
    return dict(version=VERSION, as_of=as_of, days=days[-3:], market=dict(checked=checked, weak=bool(checked and checked in weak)),
                rows=rows, not_checked=[f"{name(stock)} {stock}" for stock in sorted(funds)])
