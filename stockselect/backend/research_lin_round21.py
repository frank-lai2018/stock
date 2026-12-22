"""Round 21. Predeclared tests on Round 20 Q trade paths, never changing live screens."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

import research_lin_round20 as r

OUT = r.OUT.parent / "lin_round21"
CACHE = r.CACHE.parent / "lin_round21"
FULL = r.FULL
PERIODS = r.SEGS[:-1]
SALES = ("H12", "H24", "HR", "G3", "ACC")
CHIPS = ("F3", "T3", "FT5", "OWN", "MD")
HORIZON = 120


def save(df, stem):
    df.to_csv(OUT / f"{stem}.csv", index=False, encoding="utf-8-sig", float_format="%.9f")


def signals(pool):
    return SALES + CHIPS if pool == "tech" else SALES


def rules(pool):
    return ("Q", *signals(pool), "only_H12", "only_H24")


def read_q(key, pool, mode):
    dates, t0, frame, paths, n = pd.read_pickle(r.CACHE / f"{key}_{pool}_{mode}.pkl")
    ix, _ = r.select(frame, "Q")
    t = frame.iloc[ix].reset_index(drop=True)
    assert (t.entry == t.i + 1).all() and dates[t.i].equals(pd.DatetimeIndex(t.day))
    return dates, t0, t, [paths[k] for k in ix], n


def sales_history():
    sales = pd.concat([r.g.read_csv(f, "sales", ["revenue_month", "available_date"])
                       for f in (r.g.DATA / "early", r.g.DATA)]).drop_duplicates()
    assert not sales.duplicated(["stock_id", "revenue_month"]).any()
    values = sales.pivot(index="revenue_month", columns="stock_id", values="revenue")
    available = sales.pivot(index="revenue_month", columns="stock_id", values="available_date")
    cutoff = values.index + pd.DateOffset(months=1, days=14)
    return values.where((values > 0) & available.le(cutoff, axis=0)).asfreq("MS")


def sales_flags(history, months, stocks):
    # Select only required cells after computing trailing statistics on the full calendar.
    col = history.columns.get_indexer(stocks)
    row = history.index.get_indexer(months)
    assert min(col) >= 0 and min(row) >= 0

    def get(frame):
        return frame.to_numpy()[row, col]

    prior = history.shift()
    current = get(history)
    flags = {}
    for h in (12, 24):
        high = get(prior.rolling(h).max())
        flags[f"H{h}"] = np.where(np.isfinite(high), current > high, np.nan)
    count = get(prior.expanding().count())
    first = get(history.notna().cumsum().gt(0).shift(fill_value=False).cumsum())
    peak = get(prior.expanding().max())
    flags["HR"] = np.where((count == first) & (count >= 24), current > peak, np.nan)
    yoy = history / history.shift(12) - 1
    total = history.rolling(3).sum()
    growth = total / total.shift(12) - 1
    assert (get(yoy) > 0).all() and (get(growth) >= .2 - 1e-10).all()
    flags["G3"] = (get(yoy.rolling(3).min()) > 0).astype(float)
    comp = get(growth.shift(3))
    flags["ACC"] = np.where(np.isfinite(comp), get(growth) > comp, np.nan)
    return pd.DataFrame(flags)


def read_ownership(request):
    """Look up just the required (date, stock) pairs in local snapshots."""
    sys.path.insert(0, str(r.pf.data.STARTER))
    import update_chips as u
    from concurrent.futures import ThreadPoolExecutor

    def stock_data(item):
        sid, days = item
        source = r.pf.data.FUND_DIR / sid / f"{sid}_shareholding.csv"
        if not source.exists():
            return {}
        df = pd.read_csv(source, usecols=["date", "ForeignInvestmentSharesRatio"])
        df = df[df.date.isin(days)]
        return {(d, sid): f for d, f in df.itertuples(index=False, name=None)}

    def daily(item):
        d, stocks = item
        folder = r.pf.data.CHIPS_DIR / d
        a, b = folder / "TWSE_QFIIS.csv", folder / "TPEX_qfii.json"
        rows = u.parse_foreign_twse(a.read_bytes(), d) if a.exists() else []
        if b.exists():
            rows += u.parse_foreign_tpex(u.tpex_data(json.loads(b.read_bytes().decode("utf8", "ignore"))), d)
        return {(d, s): f for s, _, f, *_ in rows if s in stocks and f is not None}

    by_date, by_stock, data = {}, {}, {}
    for d, s in request:
        by_date.setdefault(d, set()).add(s)
        by_stock.setdefault(s, set()).add(d)
    with ThreadPoolExecutor(6) as pool:
        for result in pool.map(stock_data, by_stock.items()):
            data.update(result)
        for result in pool.map(daily, by_date.items()):
            data.update(result)
    return {k: float(v) for k, v in data.items() if pd.notna(v) and 0 <= float(v) <= 100}


def own_keys(dates, t, lag):
    return list(zip(dates[t.i - lag].strftime("%Y-%m-%d"), t.stock))


def ownership():
    need = set()
    for key, *_ in r.pf.ACCOUNTS:
        for mode in ("regular", "opening"):
            dates, _, t, *_ = read_q(key, "tech", mode)
            for lag in (1, 21):
                need.update(own_keys(dates, t, lag))
    lookup = read_ownership(need)
    print("Foreign holding ratio records", len(lookup), "/", len(need), flush=True)
    pd.to_pickle(lookup, CACHE / "ownership.pkl")


def chip_flags(t, dates, b, chips, lookup):
    assert dates.equals(b.index)
    i, j = t.i.to_numpy(), b.c.columns.get_indexer(t.stock)
    assert i.min() >= 21 and j.min() >= 0
    f, trust = [chips[k][i[:, None] - np.arange(1, 6), j[:, None]] for k in ("f_net", "t_net")]
    flags = {}
    for name, matrix in [("F3", f), ("T3", trust)]:
        x = matrix[:, :3]
        flags[name] = np.where(np.isfinite(x).all(axis=1), (x > 0).all(axis=1), np.nan)
    a, z = f.sum(axis=1), trust.sum(axis=1)
    flags["FT5"] = np.where(np.isfinite(a + z), (a > 0) & (z > 0), np.nan)
    now, old = [np.array([lookup.get(k, np.nan) for k in own_keys(dates, t, n)]) for n in (1, 21)]
    flags["OWN"] = np.where(np.isfinite(now + old), now - old >= 1 - 1e-10, np.nan)
    mb = chips["m_bal"]
    today, yesterday = b.c.to_numpy()[i, j], b.c.to_numpy()[i-1, j]
    start, end = mb[i - 2, j], mb[i - 1, j]
    known = (start > 0) & (end >= 0) & np.isfinite(today + yesterday + start + end)
    flags["up"] = today > yesterday
    flags["MD"] = np.where(known, (end <= .95 * start) & flags["up"], np.nan)
    return pd.DataFrame(flags)


def prepare():
    history = sales_history()
    lookup = pd.read_pickle(CACHE / "ownership.pkl")
    for key, label, *_ in r.pf.ACCOUNTS:
        b, chips = r.pf.data.load(label)
        for pool in r.POOLS:
            for mode in ("regular", "opening"):
                if mode == "opening" and key != FULL:
                    continue
                dates, t0, t, legs, n = read_q(key, pool, mode)
                months = [r.g.sales_month(d) for d in t.day]
                t = t.join(sales_flags(history, months, t.stock))
                t["month"] = months
                if pool == "tech":
                    t = t.join(chip_flags(t, dates, b, chips, lookup))
                pd.to_pickle((dates, t0, t, legs, n), CACHE / f"{key}_{pool}_{mode}.pkl")
                print(key, pool, mode, len(t), flush=True)


def load(key, pool, mode):
    return pd.read_pickle(CACHE / f"{key}_{pool}_{mode}.pkl")


def select(t, rule):
    if rule == "Q":
        return np.arange(len(t)), np.zeros(len(t))
    # Extra comparisons requested by the post hoc diagnostics only.
    if rule in ("both_first", "both_only", "high_then_flow"):
        high = t.H24.eq(1).to_numpy()
        flow = t.F3.eq(1).to_numpy()
        if rule == "high_then_flow":
            return np.flatnonzero(high), flow[high].astype(float)
        if rule == "both_only":
            idx = np.flatnonzero(high & flow)
            return idx, np.zeros(len(idx))
        return np.arange(len(t)), (high & flow).astype(float)
    flag = t[rule.removeprefix("only_")].eq(1).to_numpy()
    if rule.startswith("only_"):
        return np.flatnonzero(flag), np.zeros(flag.sum())
    return np.arange(len(t)), flag.astype(float)


def tasks():
    return [(k, pool, mode, rule) for mode in ("regular", "opening")
            for k, *_ in reversed(r.pf.ACCOUNTS) if mode == "regular" or k == FULL
            for pool in r.POOLS for rule in rules(pool)]


def result_path(task):
    return CACHE / ("sim_" + "_".join(task) + ".pkl")


def simulate(task):
    key, pool, mode, rule = task
    dates, t0, t, legs, n = load(key, pool, mode)
    ix, rank = select(t, rule)
    sub = t.iloc[ix].reset_index(drop=True)
    paths = [legs[k] for k in ix]
    rid = sub.r9_idx.to_numpy()
    spans = [(seg, *dates.searchsorted(pd.to_datetime([a, z])), a, z)
             for seg, k, a, z in r.pf.SEGMENTS if k == key and (mode == "regular" or seg == FULL)]
    rows = []
    for seed in range(r.N):
        sub["prio"] = rank + np.random.default_rng(seed).random(n)[rid]
        eq, fills = r.pf.run_account(sub, paths, len(dates), 10, np.random.default_rng(seed),
                                     "rank", ("E2",), t0=t0)
        ids = np.array([k for k, _, _ in fills], dtype=int)
        amounts = np.array([a for _, _, a in fills])
        assert abs(eq[-1] - 1 - amounts @ sub.ret.to_numpy()[ids]) < 1e-9
        entry = sub.entry.to_numpy()[ids]
        for seg, lo, hi, a, z in spans:
            rows.append(dict(pool=pool, mode=mode, variant=rule, segment=seg, seed=seed,
                             entries=int(((entry >= lo) & (entry < hi)).sum()),
                             **r.pf.seg_metrics(eq, dates, a, z)))
    pd.DataFrame(rows).to_pickle(result_path(task))
    print(*task, flush=True)


def run_sims(workers):
    with ProcessPoolExecutor(workers) as executor:
        list(executor.map(simulate, tasks()))


def fixed_window(legs, entry, end, horizon=HORIZON):
    complete = entry + horizon <= end
    return np.array([path[min(len(path), horizon) - 1] - 1 if ok else np.nan
                     for path, ok in zip(legs, complete)])


def nonoverlap(stock, entry, horizon=HORIZON):
    last = {}
    keep = np.zeros(len(stock), dtype=bool)
    assert np.all(np.diff(entry) >= 0)
    for k, (s, day) in enumerate(zip(stock, entry)):
        if day >= last.get(s, -horizon) + horizon:
            keep[k] = True
            last[s] = day
    return keep


def episodes():
    frames = []
    for key, *_ in r.pf.ACCOUNTS:
        for pool in r.POOLS:
            dates, _, t, legs, _ = load(key, pool, "regular")
            for seg, account, a, z in r.pf.SEGMENTS:
                if key != account or seg == FULL:
                    continue
                lo, hi = dates.searchsorted(pd.to_datetime([a, z]))
                within = (t.i >= lo) & (t.i < hi)
                cols = ["day", "stock", "month", "entry", "q", *signals(pool)]
                if pool == "tech":
                    cols.append("up")
                x = t.loc[within, cols].copy()
                x["net120"] = fixed_window(legs, t.entry.to_numpy(), hi)[within]
                x["first120"] = nonoverlap(x.stock.to_numpy(), x.entry.to_numpy())
                x["pool"], x["segment"] = pool, seg
                frames.append(x)
    return pd.concat(frames, ignore_index=True)


def event_comparison(x, signal):
    block = x[x.net120.notna()].copy()
    if signal == "MD":
        block = block[block.up.eq(True)]
    valid = block[block[signal].notna()].copy()
    valid["hit"] = 100.0 * (valid.net120 >= .5)
    yes = valid[signal] == 1
    a, b = valid[yes], valid[~yes]
    day = valid.groupby(["day", signal]).hit.mean().unstack().reindex(columns=[0, 1]).dropna()
    diff = day[1] - day[0]
    return dict(complete=len(block), unknown=len(block) - len(valid), n=len(a), control=len(b),
                stocks=a.stock.nunique(), n50=int((a.net120 >= .5).sum()), n100=int((a.net120 >= 1).sum()),
                hit50=a.hit.mean(), ref50=b.hit.mean(), gap=a.hit.mean()-b.hit.mean(),
                hit100=100*(a.net120 >= 1).mean(), ref100=100*(b.net120 >= 1).mean(),
                average=100*a.net120.mean(), ref_average=100*b.net120.mean(),
                shared_days=len(day), date_gap=diff.mean(), distinct_n=int(a.first120.sum()),
                distinct_ref=int(b.first120.sum()), distinct_gap=a[a.first120].hit.mean()-b[b.first120].hit.mean())


def events(ep):
    rows, decisions = [], []
    for pool in r.POOLS:
        x = ep[ep.pool == pool]
        for name in signals(pool):
            checks = {}
            for seg in (*PERIODS, "2012-26"):
                block = x if seg == "2012-26" else x[x.segment == seg]
                stats = event_comparison(block, name)
                rows.append(dict(pool=pool, signal=name, segment=seg, **stats))
                if seg != "2012-26":
                    checks[seg + "_size"] = min(stats["n"], stats["control"]) >= 50
                    checks[seg + "_gap"] = stats["gap"] > 0
                else:
                    checks.update(same_day=stats["date_gap"] > 0, distinct=stats["distinct_gap"] > 0)
            decisions.append(dict(pool=pool, signal=name, passed=all(checks.values()),
                                  failed="|".join(k for k, v in checks.items() if not v)))
    return pd.DataFrame(rows), pd.DataFrame(decisions)


def replication(data):
    ref = pd.read_csv(r.OUT / "seeds.csv")
    for mode, base in [("regular", "Q"), ("opening", "OQ")]:
        a = data[(data.variant == "Q") & (data["mode"] == mode)]
        b = ref[(ref.variant == base) & ref.segment.isin(a.segment)]
        keys = ["pool", "segment", "seed"]
        cols = ["entries", "cagr", "mdd", "sharpe", "total"]
        pd.testing.assert_frame_equal(a.set_index(keys)[cols].sort_index(), b.set_index(keys)[cols].sort_index(),
                                      check_exact=False, atol=1e-7, rtol=0)


def compare(data):
    rows = []
    for (pool, mode, seg), block in data.groupby(["pool", "mode", "segment"]):
        base = block[block.variant == "Q"].set_index("seed").sort_index()
        for rule in rules(pool):
            x = block[block.variant == rule].set_index("seed").sort_index()
            assert list(base.index) == list(x.index) == list(range(r.N))
            d = x.cagr - base.cagr
            rows.append(dict(pool=pool, mode=mode, segment=seg, variant=rule,
                             **x[["cagr", "mdd", "sharpe", "entries"]].median().to_dict(),
                             gain=d.median(), beat=100*(d > 0).mean(), risk=(x.mdd-base.mdd).median(),
                             p05=d.quantile(.05), p95=d.quantile(.95)))
    return pd.DataFrame(rows)


def decisions(acc):
    rows = []
    for pool in r.POOLS:
        for rule in rules(pool)[1:]:
            sub = acc[(acc.pool == pool) & (acc.variant == rule)]
            x = sub[sub["mode"] == "regular"].set_index("segment")
            f = x.loc[FULL]
            checks = dict(gain=f.gain > 0, beat=f.beat >= 75, risk=f.risk >= 0,
                          periods=x.loc[list(PERIODS)].gain.ge(0).all(),
                          opening=sub[sub["mode"] == "opening"].gain.item() > 0)
            rows.append(dict(pool=pool, variant=rule, passed=all(checks.values()),
                             failed="|".join(k for k, v in checks.items() if not v), **checks))
    return pd.DataFrame(rows)


def run_events():
    ep = episodes()
    ev, verdict = events(ep)
    save(ep.drop(columns="entry"), "episodes")
    save(ev, "events")
    save(verdict, "event_verdict")
    print(ev[ev.segment == "2012-26"].round(2).to_string(index=False))
    print(verdict.to_string(index=False))


def summarize():
    data = pd.concat([pd.read_pickle(result_path(task)) for task in tasks()], ignore_index=True)
    replication(data)
    acc = compare(data)
    verdict = decisions(acc)
    for df, name in [(data, "seeds"), (acc, "accounts"), (verdict, "account_verdict")]:
        save(df, name)
    print(acc[(acc.segment == FULL) & (acc["mode"] == "regular")].round(3).to_string(index=False))
    print(verdict.to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=["all", "ownership", "prepare", "events", "simulate", "summarize"],
                        default="all")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    CACHE.mkdir(exist_ok=True)
    for stage, fn in [("ownership", ownership), ("prepare", prepare), ("events", run_events),
                      ("simulate", lambda: run_sims(args.workers)), ("summarize", summarize)]:
        if args.stage in ("all", stage):
            fn()
