"""強哥選股研究第七輪：雙引擎研究規則的帳戶層級模擬。

把第六輪的兩套研究規則放進同一個帳戶：
- 持股上限 slots 檔，每檔投入「前一日收盤權益 / slots」，現金不足半格就不買；不融資、現金不計息。
- 當日出場的資金與空位要到下一個交易日開盤才能再用；同一檔持有中不重複買。
- 訊號、進出場與成本完全沿用回測（隔日開盤買、±20% 停利停損、最長 60 日、跌停鎖死延後停損、來回 0.8%）。
- 訊號多於空位時比較兩種挑法：random（隨機，跑多組種子看運氣分布）與 rank（研究排序：引擎一「20 日融資減＋
  5 日外資買」優先、其次營收成長；引擎二核心／受惠種子股優先；同級再隨機）。
只讀本機快取與指數檔，不改正式選股策略；研究用，不是投資建議。
"""
import sys as _sys; from pathlib import Path as _Path; [_sys.path.insert(0, _p) for _p in (str(_Path(__file__).resolve().parents[1]), str(_Path(__file__).resolve().parent)) if _p not in _sys.path]
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_ai as ai
import research_lin_forward as fw
import research_lin_growth as g
import research_lin_neck as n
import research_lin_neck_data as data
import research_lin_regime as rg

OUT = Path(__file__).resolve().parents[1] / "research" / "lin_portfolio"
# 兩個帳戶：2012–16 用早期快取；2017 起用近期快取連續跑到最新，再切 2017–23 與 2024–26 兩段報告
ACCOUNTS = [("2012-16", "old", "2012-01-01", "2017-01-01"), ("2017-26", "new", "2017-01-01", None)]
SEGMENTS = [("2012-16", "2012-16", "2012-01-01", "2017-01-01"),
            ("2017-23", "2017-26", "2017-01-01", "2024-01-01"),
            ("2024-26", "2017-26", "2024-01-01", "2027-01-01"),
            ("2017-26", "2017-26", "2017-01-01", "2027-01-01")]
BENCH_0050 = OUT / "bench_0050.csv"           # 0050 還原價（含息、已處理分割），可投資的被動對照
BENCHES = ("eq_tech", "taiex", "etf0050")
SLOTS = (5, 10, 20)
MAIN_SLOTS = 10
SEEDS = 200
MIN_FILL = 0.5


def fetch_0050(env_file=None):
    """自資料庫唯讀抽出 0050 還原收盤價存檔，之後的模擬只讀這個檔。"""
    import os
    from app import db
    if env_file:
        from dotenv import load_dotenv
        load_dotenv(env_file, override=False)
        db.DATABASE_URL = os.environ.get("DATABASE_URL", "")
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = BENCH_0050.with_suffix(".part")
    with db._cursor() as cur, tmp.open("wb") as handle:
        cur.copy_expert("COPY (SELECT trade_date, adj_close FROM price_daily WHERE stock_id='0050' "
                        "AND adj_close > 0 ORDER BY trade_date) TO STDOUT WITH CSV HEADER", handle)
    tmp.replace(BENCH_0050)


# ---------- 候選訊號與每筆路徑 ----------

def engine_signals(b, s, mt, label, start, stop):
    """回傳兩引擎在 [start, stop) 的全部候選訊號（尚未考慮帳戶空位），欄位 engine i j prio。"""
    ev = n.detect(b, s["y"], s["y3"], start, stop, chips=s)
    ev = ev[ev.kind == "trend"]
    keep = (mt.mkt_dd.to_numpy()[ev.i] <= -0.10) & mt.eq_up.to_numpy()[ev.i]
    ev = ev[keep]
    fm20 = ev.fm20.astype(bool) if "fm20" in ev else pd.Series(False, index=ev.index)
    e1 = pd.DataFrame(dict(engine="E1", i=ev.i.to_numpy(), j=ev.j.to_numpy(),
                           prio=(2 * fm20.astype(int) + ev.growth.astype(int)).to_numpy(),
                           robust=mt.eq_age2_up.to_numpy()[ev.i]))

    full_m, seed_m, _ = ai.load_l3_themes()
    ai9 = set().union(*(full_m[c] for c in ai.AI_HARDWARE_9))
    seeds = set().union(*(seed_m[c] for c in ai.AI_HARDWARE_9))
    ind = g.read_csv(g.DATA, "sector").set_index("stock_id").industry
    folder = g.DATA / "early" if label == "old" else g.DATA
    growth = g.growth_table(g.read_csv(folder, "sales", ["revenue_month", "available_date"]))
    sig = g.signals(b, ind, growth, start_year=pd.Timestamp(start).year)
    sig = sig[(sig.setup == "breakout") & sig.stock.isin(ai9) & (sig.yoy > 0) & (sig.yoy3 >= 20)]
    sig = sig[sig.day >= pd.Timestamp(start)]
    if stop:
        sig = sig[sig.day < pd.Timestamp(stop)]
    sig = sig[mt.tw_above60.to_numpy()[sig.i]]
    e2 = pd.DataFrame(dict(engine="E2", i=sig.i.to_numpy(), j=sig.j.to_numpy(),
                           prio=sig.stock.isin(seeds).astype(int).to_numpy(), robust=True))
    return pd.concat([e1, e2], ignore_index=True).sort_values(["i", "engine", "j"]).reset_index(drop=True)


def trade_paths(cands, arrays, close):
    """每筆候選的進場日、出場日與「每日清算價值 / 投入金額」路徑（出場日為實現值）。無法成交者剔除。"""
    T = len(close)
    rows, paths = [], []
    for c in cands.itertuples(index=False):
        res = fw.forward_outcome(arrays, close, c.i, c.j)
        if res["status"] not in ("closed", "open"):
            continue
        e, buy = res["entry_i"], res["buy"]
        k = res["exit_i"] if res["status"] == "closed" else T - 1
        path = close[e:k + 1, c.j] * .999 / buy - .006
        if res["status"] == "closed":
            path[-1] = 1 + res["net"] / 100
        rows.append(dict(engine=c.engine, i=c.i, j=c.j, prio=c.prio, robust=bool(getattr(c, "robust", True)), entry=e, exit=k,
                         closed=res["status"] == "closed", ret=path[-1] - 1))
        paths.append(path)
    return pd.DataFrame(rows), paths


# ---------- 帳戶 ----------

def engine_mask(c, engines):
    """engines 可含 E1、E2 與 E1r（引擎一穩健版：10 日低點已過 >= 2 天且收漲）。"""
    mask = c.engine.isin(engines).to_numpy()
    if "E1r" in engines:
        mask = mask | ((c.engine.to_numpy() == "E1") & c.robust.to_numpy(dtype=bool))   # isin 結果可能唯讀
    return mask


def run_account(c, paths, T, slots, rng, mode="random", engines=("E1", "E2"), t0=0, *, e1_cap=None):
    """逐日模擬單一帳戶。c 為 trade_paths 的表；回傳每日權益（起始 1.0）與成交紀錄。"""
    use = np.flatnonzero(engine_mask(c, engines))
    limited = (c.engine.to_numpy() == "E1") if e1_cap is not None else None
    e1_held = 0
    entry, exit_, j, prio = (c[k].to_numpy() for k in ("entry", "exit", "j", "prio"))
    by_entry = {}
    for ci in use:
        if entry[ci] >= t0:
            by_entry.setdefault(int(entry[ci]), []).append(ci)

    equity = np.ones(T)
    cash, prev = 1.0, 1.0
    pos, held, fills = [], set(), []
    for t in range(t0, T):
        todays = by_entry.get(t)
        if todays and len(pos) < slots:
            noise = rng.random(len(todays))
            order = np.lexsort((noise, -prio[todays])) if mode == "rank" else np.argsort(noise)
            slot = prev / slots
            for ci in (todays[k] for k in order):
                if len(pos) >= slots or cash < slot * MIN_FILL:
                    break
                if j[ci] in held:
                    continue
                if limited is not None and limited[ci]:
                    if e1_held >= e1_cap:
                        continue
                    e1_held += 1
                alloc = min(slot, cash)
                cash -= alloc
                pos.append((ci, alloc))
                held.add(j[ci])
                fills.append((ci, t, alloc))
        value, keep = 0.0, []
        for ci, alloc in pos:
            v = alloc * paths[ci][t - entry[ci]]
            if exit_[ci] == t:
                cash += v
                if limited is not None and limited[ci]:
                    e1_held -= 1
                held.discard(j[ci])
            else:
                value += v
                keep.append((ci, alloc))
        pos = keep
        equity[t] = cash + value
        prev = equity[t]
    return equity, fills


def seg_metrics(eq, dates, a, z):
    """區段 [a, z) 的報酬指標；以區段前一個交易日權益為基準。"""
    lo = dates.searchsorted(pd.Timestamp(a))
    hi = dates.searchsorted(pd.Timestamp(z))
    if hi - lo < 2:
        return None
    base = eq[lo - 1] if lo > 0 else eq[lo]
    x = eq[lo:hi] / base
    years = (dates[hi - 1] - (dates[lo - 1] if lo > 0 else dates[lo])).days / 365.25
    path = np.concatenate([[1.0], x])
    dd = path / np.maximum.accumulate(path) - 1
    r = np.diff(path) / path[:-1]
    sd = r.std()
    return dict(total=(x[-1] - 1) * 100, cagr=(x[-1] ** (1 / years) - 1) * 100, mdd=dd.min() * 100,
                vol=sd * np.sqrt(252) * 100, sharpe=(r.mean() / sd * np.sqrt(252)) if sd > 0 else np.nan)


def worst_drawdown(eq, dates):
    dd = eq / np.maximum.accumulate(eq) - 1
    trough = int(np.argmin(dd))
    peak = int(np.argmax(eq[:trough + 1]))
    rec = np.flatnonzero(eq[trough:] >= eq[peak])
    return dict(peak=dates[peak].date().isoformat(), trough=dates[trough].date().isoformat(),
                recover=dates[trough + rec[0]].date().isoformat() if len(rec) else "",
                mdd=dd[trough] * 100)


# ---------- 主程式 ----------

def build(label, start, stop, twse):
    b, s = data.load(label)
    mt = rg.market_regime_table(b, s, twse)
    cands = engine_signals(b, s, mt, label, start, stop)
    arrays = g.market_arrays(b)
    close = b.c.ffill().to_numpy()
    c, paths = trade_paths(cands, arrays, close)
    dates = b.c.index
    t0 = int(dates.searchsorted(pd.Timestamp(start)))
    T = int(dates.searchsorted(pd.Timestamp(stop))) if stop else len(dates)
    bench = pd.DataFrame(dict(eq_tech=mt.eq_idx, taiex=mt.tw), index=dates)
    if BENCH_0050.exists():
        etf = pd.read_csv(BENCH_0050, parse_dates=["trade_date"]).set_index("trade_date").adj_close
        bench["etf0050"] = etf.reindex(dates).ffill()
    return dict(c=c, paths=paths, dates=dates[:T], T=T, t0=t0, bench=bench.iloc[:T],
                ids=b.c.columns, cands=len(cands))


def simulate_all(acc, configs, seeds=SEEDS):
    """configs: [(slots, mode, engines)]。回傳 {config: (equity 矩陣 seeds×T, fills 清單)}。"""
    out = {}
    for slots, mode, engines in configs:
        eqs, fills = [], []
        for seed in range(seeds):
            eq, f = run_account(acc["c"], acc["paths"], acc["T"], slots, np.random.default_rng(seed),
                                mode, engines, acc["t0"])
            eqs.append(eq)
            fills.append(f)
        out[(slots, mode, engines)] = (np.vstack(eqs), fills)
    return out


def summarize(accounts, sims):
    rows = []
    for seg, acc_name, a, z in SEGMENTS:
        acc = accounts[acc_name]
        dates = acc["dates"]
        for name in acc["bench"].columns:
            m = seg_metrics(acc["bench"][name].to_numpy(), dates, a, z)
            rows.append(dict(segment=seg, slots=0, mode="bench", engines=name, seeds=1,
                             **{k + "_p50": v for k, v in m.items()}))
        for (slots, mode, engines), (eqs, fills) in sims[acc_name].items():
            ms = pd.DataFrame([seg_metrics(e, dates, a, z) for e in eqs])
            lo, hi = dates.searchsorted(pd.Timestamp(a)), dates.searchsorted(pd.Timestamp(z))
            c = acc["c"]
            n_tr, win, expo = [], [], []
            for e, f in zip(eqs, fills):
                idx = [ci for ci, t, _ in f if lo <= t < hi]
                done = c.iloc[idx]
                n_tr.append(len(idx))
                win.append((done.ret > 0).mean() * 100 if len(idx) else np.nan)
            cand = c[(c.entry >= lo) & (c.entry < hi) & engine_mask(c, engines)]
            row = dict(segment=seg, slots=slots, mode=mode, engines="+".join(engines), seeds=len(eqs),
                       candidates=len(cand), trades_p50=np.median(n_tr), win_p50=np.nanmedian(win))
            for k in ms.columns:
                row[k + "_p50"] = ms[k].median()
                row[k + "_p05"] = ms[k].quantile(.05)
                row[k + "_p95"] = ms[k].quantile(.95)
            rows.append(row)
    return pd.DataFrame(rows)


def exposure_table(accounts, sims, slots=MAIN_SLOTS, mode="rank"):
    """主設定下的平均持股比重、滿倉天數比例、各引擎貢獻（以種子中位數計）。"""
    rows = []
    for seg, acc_name, a, z in SEGMENTS:
        acc = accounts[acc_name]
        dates, c, paths = acc["dates"], acc["c"], acc["paths"]
        lo, hi = dates.searchsorted(pd.Timestamp(a)), dates.searchsorted(pd.Timestamp(z))
        eqs, fills = sims[acc_name][(slots, mode, ("E1", "E2"))]
        inv, full, share_e1 = [], [], []
        for eq, f in zip(eqs, fills):
            held = np.zeros(acc["T"])
            npos = np.zeros(acc["T"])
            pnl = {"E1": 0.0, "E2": 0.0}
            for ci, t, alloc in f:
                e, k = c.entry.iat[ci], c.exit.iat[ci]
                p = paths[ci]
                last = k if c.closed.iat[ci] else k + 1     # 出場當日已轉回現金
                held[e:last] += alloc * p[:last - e]
                npos[e:last] += 1
                if lo <= t < hi:
                    pnl[c.engine.iat[ci]] += alloc * (p[-1] - 1)
            inv.append((held[lo:hi] / eq[lo:hi]).mean() * 100)
            full.append((npos[lo:hi] >= slots).mean() * 100)
            tot = abs(pnl["E1"]) + abs(pnl["E2"])
            share_e1.append(pnl["E1"] / tot * 100 if tot else np.nan)
        rows.append(dict(segment=seg, invested_pct=np.median(inv), full_days_pct=np.median(full),
                         e1_pnl_share_pct=np.nanmedian(share_e1)))
    return pd.DataFrame(rows)


def yearly(accounts, sims, slots=MAIN_SLOTS):
    rows = []
    for acc_name, acc in accounts.items():
        dates = acc["dates"]
        years = sorted(set(dates[acc["t0"]:].year))
        for y in years:
            a, z = f"{y}-01-01", f"{y + 1}-01-01"
            row = dict(year=y)
            for name in acc["bench"].columns:
                row[name] = seg_metrics(acc["bench"][name].to_numpy(), dates, a, z)["total"]
            for mode in ("rank", "random"):
                eqs, _ = sims[acc_name][(slots, mode, ("E1", "E2"))]
                tot = [seg_metrics(e, dates, a, z)["total"] for e in eqs]
                row[f"{mode}_p50"], row[f"{mode}_p05"], row[f"{mode}_p95"] = (
                    np.median(tot), np.quantile(tot, .05), np.quantile(tot, .95))
            for tag, engines in (("e2_only", ("E2",)), ("e1r_e2", ("E1r", "E2"))):
                eqs, _ = sims[acc_name][(slots, "rank", engines)]
                row[f"{tag}_p50"] = np.median([seg_metrics(e, dates, a, z)["total"] for e in eqs])
            rows.append(row)
    return pd.DataFrame(rows)


def curves(accounts, sims, slots=MAIN_SLOTS):
    rows = []
    for acc_name, acc in accounts.items():
        t0, dates = acc["t0"], acc["dates"]
        bench = acc["bench"].iloc[t0:]
        out = pd.DataFrame(dict(day=dates[t0:].strftime("%Y-%m-%d"), account=acc_name))
        for name in acc["bench"].columns:
            out[name] = (bench[name] / acc["bench"][name].iloc[t0 - 1]).to_numpy()
        for mode in ("rank", "random"):
            eqs, _ = sims[acc_name][(slots, mode, ("E1", "E2"))]
            x = eqs[:, t0:]
            out[f"{mode}_p50"], out[f"{mode}_p05"], out[f"{mode}_p95"] = (
                np.median(x, 0), np.quantile(x, .05, 0), np.quantile(x, .95, 0))
            dd = x / np.maximum.accumulate(x, axis=1) - 1
            out[f"{mode}_dd_p50"] = np.median(dd, 0)
        eqs, _ = sims[acc_name][(slots, "rank", ("E2",))]
        out["e2_only_p50"] = np.median(eqs[:, t0:], 0)
        rows.append(out)
    return pd.concat(rows, ignore_index=True)


def drawdowns(accounts, sims, slots=MAIN_SLOTS, mode="rank"):
    rows = []
    for acc_name, acc in accounts.items():
        eqs, _ = sims[acc_name][(slots, mode, ("E1", "E2"))]
        t0, dates = acc["t0"], acc["dates"]
        med = int(np.argsort([e[-1] for e in eqs])[len(eqs) // 2])     # 期末權益居中的那組種子
        rows.append(dict(account=acc_name, seed=med, **worst_drawdown(eqs[med][t0 - 1:], dates[t0 - 1:])))
    return pd.DataFrame(rows)


def e1_wave(accounts, sims, slots=MAIN_SLOTS):
    """引擎一訊號在每段回檔中的先後（前／中／後三分之一）與報酬，以及主設定下被帳戶選中的比例。"""
    rows = []
    for acc_name, acc in accounts.items():
        c, dates = acc["c"], acc["dates"]
        e1 = c[c.engine == "E1"].copy()
        if e1.empty:
            continue
        e1["day"] = dates[np.minimum(e1.entry.to_numpy(), len(dates) - 1)]
        e1["ep"] = n.episodes(e1.day).reindex(e1.day).to_numpy()
        e1["third"] = pd.cut(e1.groupby("ep").entry.rank(method="first", pct=True), [0, 1 / 3, 2 / 3, 1],
                             labels=["early", "mid", "late"])
        _, fills = sims[acc_name][(slots, "rank", ("E1", "E2"))]
        hit = np.zeros(len(c))
        for f in fills:
            for ci, _, _ in f:
                hit[ci] += 1
        e1["taken_rate"] = hit[e1.index] / len(fills)
        for third, x in e1.groupby("third", observed=True):
            rows.append(dict(account=acc_name, third=str(third), n=len(x), win=(x.ret > 0).mean() * 100,
                             mean=x.ret.mean() * 100, robust_share=x.robust.mean() * 100,
                             taken_rate=x.taken_rate.mean() * 100))
    return pd.DataFrame(rows)


def run_all(seeds=SEEDS):
    OUT.mkdir(parents=True, exist_ok=True)
    twse = rg.load_twse()
    accounts = {name: build(label, start, stop, twse) for name, label, start, stop in ACCOUNTS}
    configs = [(k, m, ("E1", "E2")) for k in SLOTS for m in ("random", "rank")]
    configs += [(MAIN_SLOTS, "rank", ("E1",)), (MAIN_SLOTS, "rank", ("E2",)),
                (MAIN_SLOTS, "rank", ("E1r", "E2")), (MAIN_SLOTS, "rank", ("E1r",))]
    sims = {name: simulate_all(acc, configs, seeds) for name, acc in accounts.items()}
    summarize(accounts, sims).round(2).to_csv(OUT / "portfolio_summary.csv", index=False, encoding="utf-8-sig")
    exposure_table(accounts, sims).round(1).to_csv(OUT / "portfolio_exposure.csv", index=False, encoding="utf-8-sig")
    yearly(accounts, sims).round(2).to_csv(OUT / "portfolio_yearly.csv", index=False, encoding="utf-8-sig")
    curves(accounts, sims).round(4).to_csv(OUT / "portfolio_curve.csv", index=False, encoding="utf-8-sig")
    drawdowns(accounts, sims).round(2).to_csv(OUT / "portfolio_drawdowns.csv", index=False, encoding="utf-8-sig")
    e1_wave(accounts, sims).round(1).to_csv(OUT / "portfolio_e1_wave.csv", index=False, encoding="utf-8-sig")
    cand = pd.concat([acc["c"].assign(account=name) for name, acc in accounts.items()], ignore_index=True)
    cand.groupby(["account", "engine"]).agg(trades=("ret", "size"), win=("ret", lambda r: (r > 0).mean() * 100),
                                            mean=("ret", lambda r: r.mean() * 100)).round(2).to_csv(
        OUT / "portfolio_candidates.csv", encoding="utf-8-sig")
    print("Saved Round 7 outputs to", OUT, flush=True)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="強哥雙引擎研究規則帳戶層級模擬（研究用）")
    ap.add_argument("--fetch-0050", action="store_true", help="先自資料庫更新 0050 還原價對照檔")
    ap.add_argument("--env-file", help="含 DATABASE_URL 的 .env 路徑")
    args = ap.parse_args()
    if args.fetch_0050:
        fetch_0050(args.env_file)
    run_all()
