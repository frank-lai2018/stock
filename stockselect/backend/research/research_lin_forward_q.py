"""研究基準的前瞻追蹤：電子九業 Q＋三層排序，同一批進場對帳「15% 移動停利」與「三成後放寬」兩種出場。

由 research_lin_forward.py 的 daily／scan 在雙引擎紀錄寫完之後接著執行，共用同一份快取 .local/lin_forward，
只寫自己的檔案，不碰雙引擎的 forward_log.csv、market_log.csv、forward_eval.csv、forward_latest.md。

規則直接呼叫當初回測的函式：
- 名單（第二十輪 Q）：週四收盤突破前 12 個完整週高點、週線收紅、站上 50 日線、20 日均額 2,000 萬以上；電子九業；
  最新月營收年增為正且近三月合計年增 20% 以上；控盤條件四項至少符合兩項。
  整週休市（農曆年）不算一週（2026-12-25 起；之前登錄的週沒有遇到，紀錄不受影響）。
  加權指數在季線下時照樣登錄，但標「跳過」，不進模擬帳戶。
- 層級（第二十二輪三層排序）：外資前三個交易日都買超且營收創 24 個月高為 2；只有外資連買為 1；其餘為 0。
- 出場：隔日開盤買；−20% 硬停損、雙破季線清倉、收盤自高點回落 15% 隔日開盤賣。跳過的列不套用雙破季線清倉（同引擎二）。
  三成後放寬（第二十七輪 Wide30）只差一點：首次收盤淨賺滿 30% 起，回落幅度改用 20%。
- 模擬帳戶：十檔、每檔為前一日權益的十分之一，同層級用 200 種固定亂數排序；對照現行引擎二名單與 0050 含息。

登錄後不改：每個週四只登錄一次（q_log.csv 名單、q_weeks.csv 當週篩選過程），重跑不會增刪。
只有隔個平日 09:00 前登錄的列算前瞻樣本（genuine），補登的列不進模擬帳戶。
檢討：每季看一次；滿 12 個月且至少 50 筆已出場才下結論，期間不改規則。研究用，不是投資建議。

    python research_lin_forward_q.py scan [--asof YYYY-MM-DD]     # 只用現有快取登錄與對帳（平常由 nightly 執行）
    python research_lin_forward_q.py evaluate                     # 只對帳
"""
import argparse
from datetime import datetime

import numpy as np
import pandas as pd

import research_lin_forward as fw
import research_lin_round19 as r19
import research_lin_round20 as r20
import research_lin_round21 as r21
import research_lin_round22 as r22
import research_lin_round23 as r23
import research_lin_round26 as r26
import research_lin_round27 as r27
import research_lin_round27_sim as sim

g = fw.g
LOG = fw.OUT / "q_log.csv"
WEEKS = fw.OUT / "q_weeks.csv"
EVAL = fw.OUT / "q_eval.csv"
LATEST = fw.OUT / "q_latest.md"
ETF = fw.data.CSV_ROOT / "0050" / "0050_adj.csv"
SLOTS, ORDERS = 10, r20.N
WIDE_AT, WIDE = 30, .20
MIN_MONTHS, MIN_CLOSED = 12, 50
SHOWN = 60                    # 報告只列最近幾筆，完整對帳在 q_eval.csv

LOG_COLS = fw.META_COLS + ["stock", "name", "sector", "action", "reason", "tier", "foreign3", "high24", "burst", "q",
                           "close", "ext_pct", "vol_ratio", "yoy", "yoy3"]
SHAPES = dict(qa="帶量長紅", qv="上漲日量大", qs="突破前沒長黑", qr="大盤跌時抗跌")     # 控盤（型態）四項，定義見第十九輪 pre_quality


# ---------- 名單 ----------

def pad(b):
    """末尾補一列空白的下一個平日：當天的訊號才有「隔日」，走到這列的部位就是還沒出場。"""
    return b.reindex(b.index.append(pd.DatetimeIndex([b.index[-1] + pd.offsets.BDay(1)])))


def sales_history(folder):
    """各月營收；未在次月 15 日前公布或非正數者視為缺值（同第二十一輪，只換資料來源）。"""
    sales = g.read_csv(folder, "sales", ["revenue_month", "available_date"])
    values = sales.pivot(index="revenue_month", columns="stock_id", values="revenue")
    available = sales.pivot(index="revenue_month", columns="stock_id", values="available_date")
    cutoff = values.index + pd.DateOffset(months=1, days=14)
    return values.where((values > 0) & available.le(cutoff, axis=0)).asfreq("MS")


def signals(b, s, twse, sales, t0, closed="skip"):
    """t0 起每個週四的電子九業週線突破，附營收、控盤分數與層級；sales_ok 且 q >= 2 才是合格名單。
    closed="blank" 只用來重現當初的回測（整週休市後 12 週沒有突破）。"""
    bb = pad(b)
    tw = twse.reindex(bb.index).ffill()
    always = pd.Series(np.arange(len(bb), dtype=float), index=bb.index)      # 季線下的突破也要找出來，之後標「跳過」
    x = r20.signals(bb, always, t0, closed=closed)
    i, j = x.i.to_numpy(int), x.j.to_numpy(int)
    x["on"] = (tw > tw.rolling(60, min_periods=40).mean()).to_numpy()[i]
    x["yoy"], x["yoy3"] = s["y"][i, j], s["y3"][i, j]
    x["sales_ok"] = (x.yoy > 0) & (x.yoy3 >= 20)
    ratio = (bb.vol / bb.vol.shift().rolling(20).mean()).to_numpy()
    marks = r19.pre_quality(bb.o.to_numpy(), bb.l.to_numpy(), bb.c.to_numpy(), bb.vol.to_numpy(), ratio, tw.to_numpy(),
                            x, r19.attack_bars(bb, "all", x))
    x["q"] = marks["q_score"]
    x["shapes"] = ["、".join(name for name, hit in zip(SHAPES.values(), row) if hit) for row in zip(*(marks[k] for k in SHAPES))]
    x["vol_ratio"] = ratio[i, j]
    x["burst"] = r23.volume_band(x.vol_ratio.to_numpy()) == "burst"
    x["F3"] = r22.streak(s["f_net"][i[:, None] - np.arange(1, 4), j[:, None]])
    x["H24"] = np.nan
    ok = x.sales_ok.to_numpy(bool)
    if ok.any():
        months = [g.sales_month(d) for d in b.index[i[ok]]]
        x.loc[ok, "H24"] = r21.sales_flags(sales, months, x.stock[ok])["H24"].to_numpy(float)
    x["HF"] = x.H24 * x.F3
    x["HFL"] = x.HF * (x.ext <= .20)
    x["tier"] = r22.priority(x, "Layer").astype(int)
    return x


def week_list(b, s, t, twse, sales):
    """第 t 天（週四）收盤後的合格名單，照先買順序排，和當週篩選過程。前瞻登錄、網頁與 LINE 都用這一份。"""
    x = signals(b.iloc[:t + 1], s, twse, sales, t)
    good = x[x.sales_ok & (x.q >= 2)].sort_values(["tier", "stock"], ascending=[False, True])
    tw = twse.reindex(b.index[:t + 1]).ffill()
    on = bool(tw.iloc[-1] > tw.rolling(60, min_periods=40).mean().iloc[-1])
    flag = lambda v: "" if not np.isfinite(v) else bool(v)
    rows = [dict(stock=r.stock, action="buy" if on else "skip", reason="" if on else "加權在季線下", tier=r.tier,
                 foreign3=flag(r.F3), high24=flag(r.H24), burst=r.burst, q=r.q, shapes=r.shapes,
                 close=round(float(b.c[r.stock].iloc[t]), 2), ext_pct=round(r.ext * 100, 1),
                 vol_ratio=round(r.vol_ratio, 2), yoy=round(r.yoy, 2), yoy3=round(r.yoy3, 2))
            for r in good.itertuples(index=False)]
    return rows, dict(tw=round(float(tw.iloc[-1]), 2), tw_above60=on, twse_last=twse.index.max().date().isoformat(),
                      breakouts=len(x), sales_ok=int(x.sales_ok.sum()), qualified=len(good),
                      foreign3_unknown=int(good.F3.isna().sum()))


def scan(asof=None, folder=fw.FWD, now=None):
    """週四收盤後登錄一次當週名單；其他日子或已登錄過的週四不動紀錄。回傳新增筆數，沒有登錄則為 None。"""
    b, s = fw.data.load("new", cache=folder / "neck")
    dates = b.c.index
    t = len(dates) - 1 if asof is None else dates.get_loc(pd.Timestamp(asof))
    day = dates[t].date().isoformat()
    if dates[t].weekday() != 3:
        return None
    if WEEKS.exists() and day in set(pd.read_csv(WEEKS, dtype=str).signal_day):
        print(f"研究基準 {day}：已登錄過，不再更動", flush=True)
        return None
    now = now or datetime.now(fw.TZ)
    meta = dict(signal_day=day, recorded_at=now.isoformat(timespec="seconds"),
                data_last_day=dates[-1].date().isoformat(), genuine=fw.is_genuine(dates[t], dates[-1], now))
    rows, week = week_list(b, s, t, fw.rg.load_twse(), sales_history(folder))
    names, sectors = (pd.Series(s[k], index=b.c.columns) for k in ("name", "sector"))
    rows = [dict(meta, name=names[r["stock"]], sector=sectors[r["stock"]], **r) for r in rows]
    fw.append_only(LOG, pd.DataFrame(rows, columns=LOG_COLS), ["signal_day", "stock"])
    fw.append_only(WEEKS, pd.DataFrame([dict(meta, **week)]), ["signal_day"])
    print(f"研究基準 {day}：登錄 {len(rows)} 檔（{'買進' if week['tw_above60'] else '季線下，跳過'}，genuine={meta['genuine']}）", flush=True)
    if week["twse_last"] < day:
        print("警告：加權指數檔尚未更新到訊號日，季線判斷沿用舊值", flush=True)
    if week["foreign3_unknown"]:
        print(f"警告：{week['foreign3_unknown']} 檔缺外資資料，層級以未連買計", flush=True)
    return len(rows)


# ---------- 對帳 ----------

def exits(arrays, close, bear, i, j):
    """同一筆進場的兩條淨值路徑（固定 15%、三成後放寬）與首次收盤淨賺滿三成的位置。輸入都含最後補上的空白日。"""
    base = r27.trail_path(arrays, close, bear, i + 1, j, len(close), fw.E2_TRAIL)
    hit = r26.trigger(base, str(WIDE_AT))
    if hit is None:
        return base, base, None
    return base, r27.trail_path(arrays, close, bear, i + 1, j, i + hit, WIDE), i + hit


def settle(log, b, bear):
    """每筆登錄的狀態、兩種出場結果，以及模擬帳戶要用的路徑（未出場者去掉空白日）。"""
    bb = pad(b)
    arrays, close = g.market_arrays(bb), bb.c.ffill().to_numpy()
    defense, none = np.append(bear, False), np.zeros(len(bb), bool)
    last, ids = len(b), b.c.columns
    rows, legs = [], []
    for r in log.itertuples(index=False):
        row, pair = dict(status="no_data"), None
        day = pd.Timestamp(r.signal_day)
        if day in b.index and r.stock in ids:
            i, j = b.index.get_loc(day), ids.get_loc(r.stock)
            if i + 1 == last:
                row = dict(status="pending")
            elif not arrays[3][i + 1, j]:
                row = dict(status="untradable", entry_day=b.index[i + 1])
            else:
                *pair, hit = exits(arrays, close, defense if r.action == "buy" else none, i, j)
                row = dict(status="held", j=j, entry=i + 1, entry_day=b.index[i + 1],
                           buy=arrays[0][i + 1, j] * 1.001, hit30_day=None if hit is None else b.index[hit])
                for k, (name, path) in enumerate(zip(("base", "wide"), pair)):
                    end = i + len(path)
                    row[name + "_status"] = "open" if end == last else "closed"
                    row[name + "_exit_day"] = None if end == last else b.index[end]
                    row[name + "_net"] = 100 * (path[-1] - 1)
                    pair[k] = path[:-1] if end == last else path
        rows.append(row)
        legs.append(pair)
    cols = ["status", "j", "entry", "entry_day", "buy", "hit30_day",
            *(f"{k}_{c}" for k in ("base", "wide") for c in ("status", "exit_day", "net"))]
    return pd.DataFrame(rows, columns=cols, index=log.index), legs


def account(out, legs, which, tier, use, start, days):
    """十檔模擬帳戶每日權益（200 種排序 × 天數）與進場筆數。亂數依登錄列序固定，之後新增紀錄不會改變舊排序。"""
    k = np.flatnonzero(use & (out.status == "held").to_numpy())
    if not len(k):
        return np.ones((ORDERS, days)), np.zeros(ORDERS)
    draw = np.vstack([np.random.default_rng(q).random(len(out)) for q in range(ORDERS)])
    rank = 2 * np.asarray(tier) + draw
    t = out.iloc[k][["j", "entry"]].astype(int).reset_index(drop=True)
    eq, filled, *_ = sim.book(t, [legs[q][which] for q in k], rank[:, k], start + 1, days, SLOTS, np.ones(len(k), bool))
    return eq, filled.sum(axis=1)


def performance(eq, start):
    """自 start 當日收盤起的累積報酬與最大回檔（%）。"""
    x = np.atleast_2d(eq)[:, start:]
    return 100 * (x[:, -1] / x[:, 0] - 1), 100 * (x / np.maximum.accumulate(x, axis=1) - 1).min(axis=1)


def read_log(path):
    return pd.read_csv(path, dtype={"stock": str, "signal_day": str}, keep_default_na=False, na_values={"yoy3": [""]})


def evaluate(folder=fw.FWD):
    """對帳並重算模擬帳戶；全部由登錄紀錄與行情推得，可隨時重跑。"""
    if not WEEKS.exists():
        return None
    b, s = fw.data.load("new", cache=folder / "neck")
    dates, bear = b.c.index, fw.dual_below_ma60(b, s)
    log, weeks = read_log(LOG), pd.read_csv(WEEKS, dtype={"signal_day": str})
    out, legs = settle(log, b, bear)
    ev = pd.concat([log, out.drop(columns=["j", "entry"])], axis=1)
    for c in [c for c in ev if c.endswith("_day") and c not in ("signal_day", "data_last_day")]:
        ev[c] = [v.date().isoformat() if pd.notna(v) else "" for v in ev[c]]
    for c in ("buy", "base_net", "wide_net"):
        ev[c] = ev[c].astype(float).round(2)
    ev["as_of"] = dates[-1].date().isoformat()
    ev.to_csv(EVAL, index=False, encoding="utf-8-sig")

    real = weeks[weeks.genuine.astype(str) == "True"]
    table, start = [], None
    if len(real) and pd.Timestamp(real.signal_day.min()) in dates:
        start = dates.get_loc(pd.Timestamp(real.signal_day.min()))
        buys = lambda x: ((x.genuine.astype(str) == "True") & (x.action == "buy")).to_numpy()
        for k, name in enumerate(("研究基準・15% 停利", "研究基準・三成後放寬")):
            table.append((name, *account(out, legs, k, log.tier.to_numpy(int), buys(log), start, len(dates))))
        e2 = pd.read_csv(fw.LOG, dtype={"stock": str, "signal_day": str})
        e2 = e2[e2.engine == "E2"].reset_index(drop=True)
        table.append(("現行引擎二・15% 停利", *account(*settle(e2, b, bear), 0, np.zeros(len(e2)), buys(e2), start, len(dates))))
        etf = pd.read_csv(ETF, parse_dates=["date"]).set_index("date").adj_close.sort_index()
        table.append(("0050 含息" + ("" if etf.index[-1] >= dates[-1] else f"（價格只到 {etf.index[-1].date()}）"),
                      etf.reindex(dates).ffill().to_numpy(), None))
    return dict(ev=ev, weeks=weeks, accounts=table, start=start, dates=dates)


# ---------- 報告 ----------

TIER = {2: "一（外資連買＋營收創高）", 1: "二（外資連買）", 0: "三"}


def outcome_text(r, name):
    if r.status != "held":
        return fw.STATUS[r.status]
    net = fw.fmt(getattr(r, name + "_net"), 1, True, "%")
    return f"持有中 {net}" if getattr(r, name + "_status") == "open" else f"{getattr(r, name + '_exit_day')} 出場 {net}"


def write_latest(res):
    ev, week, dates = res["ev"], res["weeks"].sort_values("signal_day").iloc[-1], res["dates"]
    yes = lambda v: {"True": "是", "False": "否"}.get(str(v), "缺資料")
    on = str(week.tw_above60) == "True"
    real = str(week.genuine) == "True"
    lines = [
        f"# 強哥研究基準前瞻紀錄｜{dates[-1].date()} 收盤", "",
        "電子九業 Q＋三層排序，同一批進場比較兩種停利。規則固定不改；研究用，不是投資建議。", "",
        f"## 最近一次週四名單：{week.signal_day}（{'前瞻登錄' if real else '補登，不計入前瞻樣本'}）", "",
        f"加權指數{'站上季線，名單列入模擬帳戶' if on else '在季線下，名單只作對照，模擬帳戶不買'}。"
        f"電子九業週線突破 {week.breakouts} 檔，其中營收成長 {week.sales_ok} 檔，再符合控盤條件的有 {week.qualified} 檔。", "",
    ]
    today = ev[ev.signal_day == week.signal_day]
    if len(today):
        lines += ["| 層級 | 股票 | 收盤 | 外資連買三日 | 營收創 24 個月高 | 近三月營收年增 | 控盤條件 | 高於 50 日線 | 爆量 |",
                  "|---|---|---:|---|---|---:|---:|---:|---|"]
        lines += [f"| {TIER[int(r.tier)]} | {r.name} {r.stock} | {float(r.close):,.2f} | {yes(r.foreign3)} | {yes(r.high24)} | "
                  f"{fw.fmt(float(r.yoy3), 0, True, '%')} | {r.q}／4 | {fw.fmt(float(r.ext_pct), 0, True, '%')} | {yes(r.burst)} |"
                  for r in today.itertuples(index=False)]
        lines.append("")

    lines += ["## 模擬帳戶", ""]
    if not res["accounts"]:
        lines += ["還沒有前瞻登錄的週四，尚未開始。", ""]
    else:
        lines += [f"{dates[res['start']].date()} 收盤起算，十檔、含成本，取 {ORDERS} 種買進順序的中位數。", "",
                  "| 帳戶 | 進場筆數 | 累積報酬 | 九成落在 | 最大回檔 |", "|---|---:|---:|---|---:|"]
        for name, eq, filled in res["accounts"]:
            total, dd = performance(eq, res["start"])
            low, high = np.quantile(total, [.05, .95])
            lines.append(f"| {name} | {'—' if filled is None else f'{np.median(filled):.0f}'} | {fw.fmt(np.median(total), 1, True, '%')} | "
                         f"{'—' if filled is None else fw.fmt(low, 1, True, '%') + ' 至 ' + fw.fmt(high, 1, True, '%')} | "
                         f"{fw.fmt(np.median(dd), 1, unit='%')} |")
        lines.append("")

    held = ev[(ev.status == "held") & (ev.action == "buy") & (ev.genuine.astype(str) == "True")]
    both = held[(held.base_status == "closed") & (held.wide_status == "closed")]
    won = held[held.hit30_day != ""]
    gap = (won.wide_net - won.base_net).astype(float)
    lines += ["## 兩種停利的差別", ""]
    lines += [f"前瞻買進中有 {len(won)} 筆曾收盤淨賺滿三成。放寬後平均每筆差 {fw.fmt(gap.mean(), 1, True, ' 點')}："
              f"{int((gap > 1e-9).sum())} 筆較好、{int((gap < -1e-9).sum())} 筆較差、{int((gap.abs() <= 1e-9).sum())} 筆相同。"
              if len(won) else "前瞻買進中還沒有收盤淨賺滿三成的部位，兩種停利目前相同。", "",
              f"每季看一次；滿 {MIN_MONTHS} 個月且至少 {MIN_CLOSED} 筆已出場才下結論。目前兩種停利都已出場的有 {len(both)} 筆。", "",
              "## 逐筆對帳", ""]
    if ev.empty:
        lines.append("還沒有合格名單。")
    else:
        lines += ["| 訊號日 | 股票 | 層級 | 動作 | 進場日 | 淨賺滿三成 | 15% 停利 | 三成後放寬 |", "|---|---|---|---|---|---|---|---|"]
        recent = ev.sort_values(["signal_day", "tier", "stock"], ascending=[False, False, True]).head(SHOWN)
        for r in recent.itertuples(index=False):
            act = fw.ACTION[r.action] + (f"（{r.reason}）" if r.reason else "") + ("" if str(r.genuine) == "True" else "・補登")
            lines.append(f"| {r.signal_day} | {r.name} {r.stock} | {TIER[int(r.tier)][0]} | {act} | {r.entry_day or '—'} | "
                         f"{r.hit30_day or '—'} | {outcome_text(r, 'base')} | {outcome_text(r, 'wide')} |")
        if len(ev) > SHOWN:
            lines += ["", f"只列最近 {SHOWN} 筆，全部 {len(ev)} 筆見 q_eval.csv。"]
    lines += ["", "跳過的列照樣對帳，但不套用雙破季線清倉。報酬已扣每邊 0.1% 滑價與來回 0.6% 稅費；持有中為帳面報酬。", ""]
    LATEST.write_text("\n".join(lines), encoding="utf-8")


def daily(asof=None, folder=fw.FWD, now=None):
    scan(asof, folder, now)
    res = evaluate(folder)
    if res is None:
        print("研究基準：尚無紀錄，下一個週四收盤後開始登錄", flush=True)
        return
    write_latest(res)
    print("已寫入", LATEST, flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description="強哥研究基準（電子九業 Q＋三層排序）前瞻追蹤（研究用）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("scan").add_argument("--asof", help="補登用；預設為快取最後一個交易日")
    sub.add_parser("evaluate")
    args = ap.parse_args(argv)
    if args.cmd == "scan":
        daily(args.asof)
    elif (res := evaluate()) is None:
        print("尚無紀錄", flush=True)
    else:
        write_latest(res)
        print("已寫入", LATEST, flush=True)


if __name__ == "__main__":
    main()
