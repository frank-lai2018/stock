"""三項短線選股：每天的名單與實際紀錄。規則見 goal80/protocol.md 的亥之一百零二，記錄方式見亥之一百零三。

用法：
    python nk_daily.py              最近一個交易日的名單、大盤條件與已存名單的結果，只看不存
    python nk_daily.py 2026-12-24   指定日期的名單

每晚由 monthly.py 呼叫：存下當天名單，再算出已存名單目前的結果，網頁 /brooks 的「每日短線」讀這份結果。
名單一天一個檔案，存在 stockselect/backend/.local/brooks/short/，存過就不再更改，隔天開盤後才算出來的不存。
只讀資料庫，不需要研究用的快取，每一台電腦都能執行。
"""
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

KEEP = Path(__file__).resolve().parents[2] / "stockselect" / "backend" / ".local" / "brooks" / "short"
FIRST = "2026-12-28"   # 第一份名單。更早的日子不補，避免把回測混進實際紀錄
BUY, SHOW = 5, 10      # 規則只買前 5 檔，網頁列出 10 檔
GOAL, DAYS = .08, 40   # 扣成本淨賺 8% 就賣，否則抱滿 40 個交易日、下一個交易日開盤賣
LONGEST = 70           # 到期卻停牌或跌停賣不掉時，最多等到第 70 個交易日
TARGET = (1 + GOAL + .006) * 1.001 / .999   # 淨賺 8% 需要漲到買價的幾倍
FACTORS = ("near", "trust", "growth")       # 接近一年高、投信 5 日買超占均量、營收加速
FRESH = 300            # 最近一季財報距今超過這個天數，當作沒有資料
WAIT, FAIL, HOLD, LAST, WON, TIME = "等待買進", "沒買到", "持有中", "明天開盤賣出", "已停利", "到期賣出"


class Missing(Exception):
    """當天的資料還沒到齊，不能算名單。"""


def net(ratio):
    """賣價是買價的幾倍，換算成扣掉成本後的報酬。"""
    return ratio * .999 / 1.001 - 1 - .006


def quoted(codes):
    return "'" + "','".join(codes) + "'"


# ---------- 當天的名單 ----------
def newest():
    """資料庫裡最新的股價日期。"""
    from goal_snapshot import pull
    return pull("select max(trade_date)::text d from price_daily where stock_id = '2330'").d[0]


def ranked(day):
    """day 收盤後的名單。回傳（依分數排好的表, 全部合格電子股代號），只用當天收盤後已經公布的資料。"""
    import pandas as pd
    from goal_snapshot import pull
    from s1 import ELEC

    text = {"id": str}
    q = pull(f"""select p.stock_id id, s.name, p.trade_date::text d, p.close::float8 * p.adj_factor::float8 c, p.high::float8 * p.adj_factor::float8 h,
                        p.close::float8 raw, p.volume::float8 v, p.amount::float8 a
                 from price_daily p join stock s using (stock_id)
                 where s.security_type = 'stock' and s.market in ('上市','上櫃') and s.industry in ({quoted(sorted(ELEC))})
                   and p.stock_id ~ '^[1-9][0-9]{{3}}$' and p.close > 0 and p.trade_date between '{day}'::date - 420 and '{day}'""", dtype=text)
    traded = q.groupby("d").size()
    days = traded.index[traded >= .5 * traded.median()][-251:]
    if not len(days) or days[-1] != day:
        raise Missing(f"{day} 的股價還沒進資料庫")
    C, H, R, V, A = (q.pivot(index="id", columns="d", values=k).reindex(columns=days) for k in ("c", "h", "raw", "v", "a"))
    V, live, last = V.fillna(0), C.notna(), C.ffill(axis=1)

    # 合格：一年內幾乎天天有成交、近 20 日每天都有成交而且平均 2,000 萬以上、股價 10 元以上、近 60 日沒有減資之類的跳動
    jump = (C / C.shift(axis=1) - 1).abs() > .105
    ok = ((live.iloc[:, -250:].sum(axis=1) >= 245) & (A.iloc[:, -20:].mean(axis=1, skipna=False) >= 2e7) & (R.iloc[:, -1] >= 10)
          & live.iloc[:, -1] & ~jump.iloc[:, -60:].any(axis=1))
    base = ok.index[ok]
    if not len(base):
        raise Missing(f"{day} 沒有合格的股票，請檢查股價資料")
    chosen = quoted(base)

    e = pull(f"""select distinct on (stock_id) stock_id id, period_date::text p, coalesce(net_income::float8, eps::float8) profit, eps::float8 eps
                 from fundamentals_quarterly where stock_id in ({chosen}) and eps is not null and available_date <= '{day}'
                 order by stock_id, period_date desc""", dtype=text).set_index("id")
    e = e[(pd.Timestamp(day) - pd.to_datetime(e.p)).dt.days < FRESH]

    # 只取真正的交易日，因為法人資料表裡偶爾有休市日的資料。少一個市場時筆數不到平常的六成，股災全面跌停那天約七成七
    t = pull(f"select stock_id id, trade_date::text d, trust_net::float8 net from inst_trades where stock_id in ({chosen}) and trade_date in ({quoted(days[-5:])})", dtype=text)
    count = t.groupby("d").size()
    if not count.get(day, 0) >= .7 * count.max():
        raise Missing(f"{day} 的法人資料還沒進資料庫，或還不完整")

    m = pull(f"""select stock_id id, revenue_month::text m, available_date::text a, revenue::float8 v from monthly_revenue
                 where stock_id in ({chosen}) and available_date <= '{day}' and revenue_month >= '{day}'::date - 1200""", dtype=text)
    m["k"] = m.m.str[:4].astype(int) * 12 + m.m.str[5:7].astype(int)
    growth = {}
    for code, x in m.groupby("id"):
        x = x.set_index("k")
        newest = x.index.max()
        if len(days) - 1 - days.searchsorted(x.a[newest]) >= 45:
            continue                                # 超過 45 個交易日沒有新營收
        total = lambda end, months: sum(x.v[end - n] for n in range(months))
        try:
            growth[code] = (total(newest, 3) / total(newest - 12, 3) - 1) - (total(newest, 12) / total(newest - 12, 12) - 1)
        except (KeyError, ZeroDivisionError):
            pass

    name = q.drop_duplicates("id").set_index("id").name
    z = pd.DataFrame(dict(name=name, close=R.iloc[:, -1], near=last.iloc[:, -1] / H.where(live, last).iloc[:, -250:].max(axis=1),
                          trust=t.groupby("id").net.sum().reindex(base).fillna(0) / (V.iloc[:, -20:].mean(axis=1) * 5),
                          growth=pd.Series(growth, dtype=float), eps=e.eps, profit=e.profit)).reindex(base)
    z = z[(z.profit > 0) & z[list(FACTORS)].notna().all(axis=1)]
    z["score"] = sum(z[k].astype("float32").rank(pct=True) for k in FACTORS)
    return z.sort_values("score", ascending=False, kind="stable"), base.tolist()


def coming(run, month):
    """現在可以買的時候，下個月底可能怎麼變。run 與 month 以最近一個收完的月份為準。"""
    from monthly import add_months, spoken
    after = spoken(add_months(month, 1))
    if run >= 19:                                   # 站上就滿 20 個月；跌破則長走勢結束，要再等 10 個月
        return f"到 {after}收盤前有效，那天收盤後不論漲跌都會變成不能買。"
    if run >= 15:
        return f"{after}如果收在 20 個月均線之下，就會變成不能買。"
    return f"下次更新是 {after}收盤後。"


def market(index, day):
    """S1 的大盤條件，只看收完的月份：月中沿用上個月底的結果，月底當天收盤後就更新。"""
    import s1
    from monthly import next_step
    later = index.index[index.index > day]
    finished = later[0][:7] != day[:7] if len(later) else s1.months_end(day)
    base = day if finished else index.index[index.index < day[:7]][-1]
    allowed, why, *_ = s1.verdict(index, base)
    w = s1.months_above(index[index.index <= base]).iloc[-1]
    run, gap = int(w.run), int(w.gap)
    return dict(allowed=bool(allowed), reason=why + "。", next=coming(run, base[:7]) if allowed else next_step(run, gap, base[:7], True))


# ---------- 存檔 ----------
def opening(day):
    """day 之後第一個交易日的開盤時間。"""
    import pandas as pd
    import s1
    n = pd.Timestamp(day) + pd.offsets.BDay(1)
    while s1.closed(n):
        n += pd.offsets.BDay(1)
    return n.to_pydatetime() + timedelta(hours=9)


def store(data, now):
    """存下當天名單。回傳沒有存的原因，已經存好或早就存過則回傳空字串。"""
    from monthly import write
    day = data["signal"]
    path = KEEP / f"{day}.json"
    if path.exists():
        return ""
    if day < FIRST:
        return f"實際紀錄從 {FIRST} 開始，這一天的名單只供參考。"
    if now >= opening(day):
        return "這份名單在隔天開盤後才算出來，來不及買，所以不列入紀錄。"
    write(dict(data, recorded=now.strftime("%Y-%m-%d %H:%M")), path)
    return ""


def load():
    """已存的名單，由舊到新。"""
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted(KEEP.glob("????-??-??.json"))}


# ---------- 已存名單的結果 ----------
def panel(codes, first):
    """從 first 起的還原股價。沒有成交的日子用前一天收盤價代替。can 為開盤買得到，stuck 為賣不掉。"""
    import numpy as np
    import pandas as pd
    from goal_snapshot import pull
    q = pull(f"""select stock_id id, trade_date::text d, open::float8 o, high::float8 h, low::float8 l, close::float8 c, adj_factor::float8 f
                 from price_daily where stock_id in ({quoted(codes)}) and close > 0 and trade_date >= '{first}'""", dtype={"id": str})
    q = q[(q[list("ohlcf")] > 0).all(axis=1) & (q.h >= q[["o", "c"]].max(axis=1)) & (q.l <= q[["o", "c"]].min(axis=1))]
    traded = q.groupby("d").size()
    days = traded.index[traded >= .5 * traded.median()]
    o, h, l, c, f = (q.pivot(index="id", columns="d", values=k).reindex(index=codes, columns=days).to_numpy(float) for k in "ohlcf")
    fill = lambda x: pd.DataFrame(x).ffill(axis=1).to_numpy()
    live, C = np.isfinite(c), fill(c * f)
    O, H, L = (np.where(live, x * f, C) for x in (o, h, l))
    before = np.full_like(C, np.nan)
    before[:, 1:] = C[:, :-1]
    gap, flat = O / before - 1, H == L
    return SimpleNamespace(days=days.tolist(), O=O, H=H, C=C, raw=o, factor=fill(f), n=len(days),
                           can=live & ~(flat & (gap >= .095)) & (np.abs(gap) < .5), stuck=~live | (flat & (gap <= -.095)))


def follow(p, rows, t):
    """rows 這幾檔在第 t 天收盤選出，隔天開盤買。回傳（淨報酬, 賣出日的位置, 是不是停利）。

    還沒賣的用最近的收盤價計算，賣出日的位置為 -1。"""
    import numpy as np
    buy, end = t + 1, min(t + 1 + LONGEST, p.n)
    paid = p.O[rows, buy]
    O, H, free = p.O[rows, buy:end] / paid[:, None], p.H[rows, buy:end] / paid[:, None], ~p.stuck[rows, buy:end]
    never = 10 ** 6
    first = lambda m: np.where(m.any(axis=1), m.argmax(axis=1), never)
    hit, late = first(free & (H >= TARGET * (1 - 1e-7))), first(free & (np.arange(end - buy)[None] >= DAYS))
    won, sold = hit < late, np.minimum(hit, late)
    price = O[np.arange(len(rows)), np.minimum(sold, end - buy - 1)]
    price = np.where(won, np.where(hit == 0, TARGET, np.maximum(price, TARGET)), price)
    ratio = np.where(sold < never, price, p.C[rows, end - 1] / paid)
    return net(ratio), np.where(sold < never, buy + np.minimum(sold, end), -1), won


def results(saved):
    """已存名單的每一筆買賣，由舊到新。同一檔還抱著就不重複買，可以買與不能買的日子分開計算。"""
    import numpy as np
    codes = sorted({c for s in saved.values() for c in s["base"]} | {r["id"] for s in saved.values() for r in s["list"]})
    p = panel(codes, min(saved))
    row, at = {c: k for k, c in enumerate(codes)}, {d: k for k, d in enumerate(p.days)}
    busy, everyone, out = {}, {}, []
    for day, s in saved.items():
        if day not in at:
            continue
        t = at[day]
        for r in s["list"][:BUY]:
            key, i = (s["allowed"], r["id"]), row[r["id"]]
            if busy.get(key, -1) > t:
                continue
            x = dict(signal=day, id=r["id"], name=r["name"], rank=r["rank"], allowed=s["allowed"], state=WAIT, bought=None, price=None, day=0,
                     net=None, sold=None, goal=None, full=False, all_net=None, all_win=None)
            out.append(x)
            if t + 1 >= p.n:
                continue
            if not p.can[i, t + 1]:
                x["state"] = FAIL
                continue
            if t not in everyone:                   # 同一天全部合格電子股，用同樣的規則買賣
                every = np.array([row[c] for c in s["base"]])
                gains = follow(p, every[p.can[every, t + 1]], t)[0]
                everyone[t] = (gains.mean() * 100, (gains > 0).mean() * 100)
            gain, sold, won = (v[0] for v in follow(p, np.array([i]), t))
            held = (sold if sold >= 0 else p.n - 1) - t
            busy[key] = sold if sold >= 0 else 10 ** 9
            x.update(state=(WON if won else TIME) if sold >= 0 else LAST if held >= DAYS else HOLD, bought=p.days[t + 1], price=float(p.raw[i, t + 1]), day=int(held),
                     net=float(gain * 100), sold=p.days[sold] if sold >= 0 else None, full=t + 1 + DAYS < p.n, all_net=float(everyone[t][0]), all_win=float(everyone[t][1]),
                     goal=None if sold >= 0 else float(p.O[i, t + 1] * TARGET / p.factor[i, -1]))
    return out


def summary(trades, allowed):
    """一種日子的統計。只有抱滿 40 個交易日的訊號計入勝率，還沒抱滿的另外列。"""
    x = [r for r in trades if r["allowed"] == allowed and r["net"] is not None]
    full, rest = [r for r in x if r["full"]], [r for r in x if not r["full"]]
    mean = lambda rows, k: round(sum(r[k] for r in rows) / len(rows), 1) if rows else None
    return dict(allowed=allowed, count=len(full), win=round(100 * sum(r["net"] > 0 for r in full) / len(full), 1) if full else None, net=mean(full, "net"),
                all_win=mean(full, "all_win"), all_net=mean(full, "all_net"), rest=len(rest), rest_won=sum(r["state"] == WON for r in rest),
                rest_net=mean(rest, "net"), rest_all_net=mean(rest, "all_net"))


# ---------- 給網頁的資料 ----------
def snapshot(index, save=True, now=None):
    """index 最後一天的名單與已存名單的結果。資料還沒到齊時沒有名單，已存的結果照樣更新。"""
    day = index.index[-1]
    now = now or datetime.now(ZoneInfo("Asia/Taipei")).replace(tzinfo=None)
    state, rows, eligible, warning, note = market(index, day), [], 0, "", ""
    try:
        if save and newest() > day:                 # 股價進來了，加權指數卻沒有，不檢查就會默默少存一天
            raise Missing(f"加權指數只更新到 {day}，比股價舊")
        table, base = ranked(day)
    except Missing as e:
        warning = f"{e}，所以沒有新名單。"
    else:
        eligible = len(table)
        rows = [dict(rank=k + 1, id=r.Index, name=r.name, close=round(r.close, 2), near=round((r.near - 1) * 100, 1), trust=round(r.trust * 100, 1),
                     growth=round(r.growth * 100, 1), eps=round(r.eps, 2), score=round(float(r.score), 3)) for k, r in enumerate(table.head(SHOW).itertuples())]
        if save:
            note = store(dict(signal=day, allowed=state["allowed"], reason=state["reason"], index=round(float(index.iloc[-1]), 2), eligible=eligible, list=rows, base=base), now)
    saved = load()
    trades = results(saved) if saved else []
    held = {r["id"] for r in trades if r["allowed"] == state["allowed"] and r["state"] in (HOLD, LAST)}
    groups = [summary(trades, a) for a in (True, False)]
    for r in trades:
        r.pop("all_win"), r.pop("full")
        r.update({k: None if r[k] is None else round(r[k], 2 if k in ("price", "goal") else 1) for k in ("price", "goal", "net", "all_net")})
    return dict(as_of=day, first=FIRST, days=len(saved), warning=warning, note=note, market=state, eligible=eligible,
                list=[dict(r, buy=r["rank"] <= BUY, held=r["id"] in held) for r in rows], groups=groups, trades=trades[::-1])


def main(argv=None):
    import s1
    argv = sys.argv[1:] if argv is None else argv
    index = s1.series(None)
    if argv:
        index = index[index.index <= argv[0]]
    d = snapshot(index, save=False)
    print(f"{d['as_of']} 收盤後　加權指數 {index.iloc[-1]:,.0f}　大盤條件：{'可以買' if d['market']['allowed'] else '不能買，名單只供對照'}")
    print(d["market"]["reason"] + d["market"]["next"])
    if d["warning"]:
        print(d["warning"])
    if d["list"]:
        import pandas as pd
        pd.set_option("display.unicode.east_asian_width", True)
        print(f"\n有賺錢的合格電子股 {d['eligible']} 檔，分數最高的 {len(d['list'])} 檔。規則只買前 {BUY} 檔，手上還有的不重複買：")
        print(pd.DataFrame([dict(名次=r["rank"], 代號=r["id"], 名稱=r["name"], 收盤=r["close"], 離一年高=f"{r['near']:.1f}%", 投信五日買超占均量=f"{r['trust']:.1f}%",
                                 營收加速=f"{r['growth']:+.0f}", 最近一季EPS=r["eps"], 分數=round(r["score"], 2)) for r in d["list"]]).to_string(index=False))
        print(f"隔天開盤買，盤中漲到買價的 {TARGET:.3f} 倍就賣（扣成本淨賺 8%），否則抱滿 {DAYS} 個交易日、下一個交易日開盤賣，不停損。")
    print(f"\n已存 {d['days']} 天名單，第一份是 {FIRST}")
    for g in d["groups"]:
        if g["count"] or g["rest"]:
            print(("可以買的日子" if g["allowed"] else "不能買的日子，只對照") + "："
                  + (f"抱滿 40 個交易日的 {g['count']} 筆，勝率 {g['win']}%、每筆 {g['net']:+.1f}%（同一天全部電子股 {g['all_win']}%、{g['all_net']:+.1f}%）。" if g["count"] else "")
                  + (f"還沒抱滿的 {g['rest']} 筆，{g['rest_won']} 筆已停利，目前平均 {g['rest_net']:+.1f}%（同一天全部電子股 {g['rest_all_net']:+.1f}%）。" if g["rest"] else ""))


if __name__ == "__main__":
    if any(a in ("-h", "--help") for a in sys.argv):
        sys.exit(__doc__)
    main()
