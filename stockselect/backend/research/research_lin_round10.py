"""Round 10 • E2 bear-market avoidance: strict entry gates vs bear-regime exits. See design.md."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse

import numpy as np
import pandas as pd

import research_lin_round9 as r9

r8 = r9.r8
pf = r9.pf
g = r9.g
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round10"
CACHE = r8.CACHE.parent / "lin_round10"
REF = "core"
N = 200

ENTRY_RULES = ("E_ma60_up", "E_ma240", "E_eq60", "E_breadth50")
EXIT_RULES = ("X_ma60", "X_ma60_2d", "X_dual60", "X_dd10")
VARIANTS = (REF, *ENTRY_RULES, *EXIT_RULES)


def save(frame, name):
    frame.to_csv(OUT / (name + ".csv"), index=False, float_format="%.7f", encoding="utf-8-sig")


def regime_flags(b, mt):
    """Build causal daily entry gates and bear-exit triggers using only data up to day t."""
    tw = mt.tw
    tw_ma60 = tw.rolling(60, min_periods=40).mean()
    assert (tw > tw_ma60).equals(mt.tw_above60)

    liquid = b.amt.rolling(20).mean() >= 20_000_000
    stock_ma60 = b.c.rolling(60).mean()
    valid = liquid & stock_ma60.notna()
    breadth60 = (b.c > stock_ma60).where(valid).mean(axis=1)

    below60 = ~mt.tw_above60
    return pd.DataFrame(dict(
        core=mt.tw_above60,
        E_ma60_up=mt.tw_above60 & (tw_ma60 > tw_ma60.shift(20)),
        E_ma240=mt.tw_above60 & mt.tw_above240,
        E_eq60=mt.tw_above60 & mt.eq_above60,
        E_breadth50=mt.tw_above60 & (breadth60 > 0.5),
        X_ma60=below60,
        X_ma60_2d=below60 & below60.shift(1, fill_value=False),
        X_dual60=below60 & (~mt.eq_above60),
        X_dd10=below60 & mt.mkt_dd.le(-0.10),
        breadth60_pct=100.0 * breadth60,
    ), index=mt.index)


def outcome_with_bear_exit(arrays, close, i, j, bear_exit=None, rule=pf.fw.RULE):
    """Causal trade outcome with optional market bear-regime exit at next tradable open."""
    if bear_exit is None:
        return pf.fw.forward_outcome(arrays, close, i, j, rule)
    o, h, l, enter, sell = arrays
    horizon, gain, loss = rule
    T = len(o)
    first, due = i + 1, i + 1 + horizon
    if first >= T:
        return dict(status="pending")
    if not enter[first, j]:
        return dict(status="untradable", entry_i=first)
    buy = o[first, j] * 1.001
    stop = buy * (1 - loss) if loss else None
    target = buy * (1 + gain) if gain else None
    delayed_stop = False
    delayed_bear = False
    for k in range(first, T):
        bear_due = delayed_bear or (k > first and bool(bear_exit[k - 1]))
        if not sell[k, j]:
            if stop and l[k, j] <= stop:
                delayed_stop = True
            if bear_due:
                delayed_bear = True
            continue
        op = o[k, j]
        if delayed_stop or k >= due:
            price, reason = op, "delayed_stop" if delayed_stop else "time"
        elif bear_due:
            price, reason = op, "bear_exit"
        elif stop and op <= stop:
            price, reason = op, "gap_stop"
        elif target and op >= target:
            price, reason = op, "gap_target"
        elif stop and l[k, j] <= stop:
            price, reason = stop, "stop"
        elif target and h[k, j] >= target:
            price, reason = target, "target"
        else:
            continue
        return dict(status="closed", entry_i=first, buy=buy, exit_i=k, reason=reason,
                    net=100 * (price * .999 / buy - 1 - .006))
    last = T - 1
    return dict(status="open", entry_i=first, buy=buy, held=last - first + 1,
                mark=100 * (close[last, j] * .999 / buy - 1 - .006))


def build_variant_paths(base_c, arrays, close, bear_exit=None):
    """Build trade table and daily liquidation paths for a given bear-exit array."""
    T = len(close)
    rows, paths = [], []
    for c in base_c.itertuples(index=False):
        res = outcome_with_bear_exit(arrays, close, c.i, c.j, bear_exit)
        assert res["status"] in ("closed", "open")
        e, buy = res["entry_i"], res["buy"]
        k = res["exit_i"] if res["status"] == "closed" else T - 1
        path = close[e:k + 1, c.j] * .999 / buy - .006
        if res["status"] == "closed":
            path[-1] = 1 + res["net"] / 100
        rows.append(dict(
            engine="E2", i=c.i, j=c.j, prio=c.prio, r9_idx=c.r9_idx,
            day=c.day, stock=c.stock, name=c.name,
            entry=e, exit=k, closed=res["status"] == "closed",
            reason=res.get("reason", "open"), ret=path[-1] - 1,
        ))
        paths.append(path)
    return pd.DataFrame(rows), paths


def prepare(source, rebuild=False):
    key, label, start, stop = source
    r9_pkl = r9.CACHE / (key + ".pkl")
    if rebuild or not r9_pkl.exists():
        acc9, _, _ = r9.prepare(source, rebuild=rebuild)
        r9.CACHE.mkdir(parents=True, exist_ok=True)
        pd.to_pickle(acc9, r9_pkl)
    else:
        acc9 = pd.read_pickle(r9_pkl)

    b, s = pf.data.load(label)
    dates = b.index
    assert dates.equals(acc9["dates"])
    mt = pf.rg.market_regime_table(b, s, pf.rg.load_twse())
    flags = regime_flags(b, mt)

    sub9 = r9.selection(acc9["c"], "core", 0, "none").copy()
    sub9["r9_idx"] = sub9.index.to_numpy()
    sub9 = sub9.reset_index(drop=True)

    arrays = g.market_arrays(b)
    close = b.c.ffill().to_numpy()

    # Verify zero-exit path matches Round 9 core candidates & paths identically.
    core_c, core_paths = build_variant_paths(sub9, arrays, close, bear_exit=None)
    zero_c, _ = build_variant_paths(sub9, arrays, close, bear_exit=np.zeros(len(dates), dtype=bool))
    pd.testing.assert_frame_equal(core_c, zero_c)
    for col in ("i", "j", "prio", "entry", "exit", "closed", "ret"):
        np.testing.assert_allclose(core_c[col].to_numpy(), sub9[col].to_numpy(), atol=1e-12, rtol=0)
    for p_new, idx9 in zip(core_paths, sub9["r9_idx"]):
        np.testing.assert_allclose(p_new, acc9["paths"][idx9], atol=1e-12, rtol=0)

    for rule in ENTRY_RULES:
        core_c[rule] = flags[rule].to_numpy()[core_c.i]

    exit_tables = {}
    for xrule in EXIT_RULES:
        # Baseline requires tw_above60 on signal day i, so all X_* triggers are False on day i.
        assert not flags[xrule].to_numpy()[sub9.i].any()
        xc, xpaths = build_variant_paths(sub9, arrays, close, bear_exit=flags[xrule].to_numpy())
        exit_tables[xrule] = (xc, xpaths)

    bundle = dict(
        dates=dates, T=acc9["T"], t0=acc9["t0"], bench=acc9["bench"],
        len_c9=len(acc9["c"]), core_c=core_c, core_paths=core_paths,
        exit_tables=exit_tables, flags=flags,
    )
    CACHE.mkdir(parents=True, exist_ok=True)
    pd.to_pickle(bundle, CACHE / (key + ".pkl"))
    return bundle


def trade_diagnostics(bundles):
    rows = []
    for seg, key, a, z in pf.SEGMENTS:
        bundle = bundles[key]
        dates = bundle["dates"]
        lo, hi = dates.searchsorted([pd.Timestamp(a), pd.Timestamp(z)])
        horizon = pf.fw.RULE[0]

        # Core & Entry filters: evaluate on fixed-window eligible trades (signal + 60d inside segment).
        cc = bundle["core_c"]
        elig_core = (cc.i >= lo) & (cc.i < hi) & (cc.entry + horizon < hi) & cc.closed & (cc.exit < hi)
        base_sub = cc[elig_core]
        rows.append(dict(
            segment=seg, variant=REF, subset="kept",
            **r8.trade_summary(base_sub),
            bear_exits=0, stops=int(base_sub.reason.isin(["stop", "gap_stop", "delayed_stop"]).sum()),
            targets=int(base_sub.reason.isin(["target", "gap_target"]).sum()),
            times=int(base_sub.reason.eq("time").sum()),
        ))
        for erule in ENTRY_RULES:
            for kept, label in ((True, "kept"), (False, "skipped")):
                sub = cc[elig_core & (cc[erule] == kept)]
                summary = r8.trade_summary(sub) if len(sub) else dict(n=0, days=0, win=np.nan, mean=np.nan, equal_day=np.nan, worst_day=np.nan)
                rows.append(dict(
                    segment=seg, variant=erule, subset=label, **summary,
                    bear_exits=0,
                    stops=int(sub.reason.isin(["stop", "gap_stop", "delayed_stop"]).sum()),
                    targets=int(sub.reason.isin(["target", "gap_target"]).sum()),
                    times=int(sub.reason.eq("time").sum()),
                ))
        for xrule in EXIT_RULES:
            xc, _ = bundle["exit_tables"][xrule]
            elig_x = (xc.i >= lo) & (xc.i < hi) & (xc.entry + horizon < hi) & xc.closed & (xc.exit < hi)
            sub = xc[elig_x]
            rows.append(dict(
                segment=seg, variant=xrule, subset="kept",
                **r8.trade_summary(sub),
                bear_exits=int(sub.reason.eq("bear_exit").sum()),
                stops=int(sub.reason.isin(["stop", "gap_stop", "delayed_stop"]).sum()),
                targets=int(sub.reason.isin(["target", "gap_target"]).sum()),
                times=int(sub.reason.eq("time").sum()),
            ))
    save(pd.DataFrame(rows), "trades")


def get_variant_data(bundle, variant):
    if variant == REF:
        return bundle["core_c"].copy(), bundle["core_paths"]
    if variant in ENTRY_RULES:
        cc = bundle["core_c"]
        mask = cc[variant].to_numpy(dtype=bool)
        idx = np.flatnonzero(mask)
        return cc.iloc[idx].reset_index(drop=True), [bundle["core_paths"][i] for i in idx]
    if variant in EXIT_RULES:
        xc, xpaths = bundle["exit_tables"][variant]
        return xc.copy(), xpaths
    raise ValueError(variant)


def simulate(task):
    key, variant = task
    bundle = pd.read_pickle(CACHE / (key + ".pkl"))
    dates, T, t0 = bundle["dates"], bundle["T"], bundle["t0"]
    sub, paths = get_variant_data(bundle, variant)
    r9_idx = sub["r9_idx"].to_numpy()
    rank = sub["prio"].to_numpy().copy()
    starts, exits = sub["entry"].to_numpy(), sub["exit"].to_numpy()
    closed = sub["closed"].to_numpy()
    is_bear_exit = sub["reason"].eq("bear_exit").to_numpy()
    ret = sub["ret"].to_numpy()

    spans = [(seg, *dates.searchsorted([pd.Timestamp(a), pd.Timestamp(z)]), a, z)
             for seg, k, a, z in pf.SEGMENTS if k == key]
    years = sorted(set(dates[t0:].year))
    bounds = dates.searchsorted(pd.to_datetime([str(y) for y in years + [years[-1] + 1]])) - 1

    daily, annual = [], []
    for seed in range(N):
        sub["prio"] = rank + np.random.default_rng(seed).random(bundle["len_c9"])[r9_idx]
        eq, fills = pf.run_account(sub, paths, T, 10, np.random.default_rng(seed), "rank", ("E2",), t0=t0)
        fill_idx = np.array([ci for ci, _, _ in fills], dtype=int)
        if abs(eq[-1] - 1 - sum(a * ret[ci] for ci, _, a in fills)) > 1e-9:
            raise AssertionError("Ledger mismatch")

        held_val = np.zeros(T)
        for ci, _, alloc in fills:
            e, k = starts[ci], exits[ci]
            last = k if closed[ci] else k + 1
            if last > e:
                held_val[e:last] += alloc * paths[ci][:last - e]

        for seg, lo, hi, a, z in spans:
            in_seg = fill_idx[(starts[fill_idx] >= lo) & (starts[fill_idx] < hi)]
            ntr = len(in_seg)
            nbear = int(is_bear_exit[in_seg].sum()) if ntr else 0
            inv_pct = float((held_val[lo:hi] / eq[lo:hi]).mean() * 100)
            m = pf.seg_metrics(eq, dates, a, z)
            calmar = m["cagr"] / abs(m["mdd"]) if m["mdd"] < 0 else np.nan
            daily.append(dict(
                segment=seg, variant=variant, seed=seed,
                trades=ntr, bear_exits=nbear,
                bear_exit_pct=(100.0 * nbear / ntr) if ntr else 0.0,
                invested_pct=inv_pct, calmar=calmar, **m,
            ))
        annual.append((eq[bounds[1:]] / eq[bounds[:-1]] - 1) * 100)

    annual_rows = [dict(year=y, variant=variant, total=v) for y, v in zip(years, np.median(annual, axis=0))]
    print(key, variant, "ok", flush=True)
    return daily, annual_rows


def check_round9_baseline(results_df):
    r9_acc = pd.read_csv(r9.OUT / "accounts.csv")
    r9_core = r9_acc[r9_acc.variant == "core"].set_index("segment")
    r10_core = results_df[results_df.variant == REF].groupby("segment")[["cagr", "mdd", "total", "sharpe"]].median()
    for col in ("cagr", "mdd", "total", "sharpe"):
        np.testing.assert_allclose(r10_core.loc[r9_core.index, col], r9_core[col], atol=1e-6, rtol=0)


def summarize(df):
    ref = df[df.variant.eq(REF)].set_index(["segment", "seed"])
    data = df.join(ref[["cagr", "mdd"]], on=["segment", "seed"], rsuffix="_ref", validate="many_to_one")
    data["gain"] = data.cagr - data.cagr_ref
    data["risk"] = data.mdd - data.mdd_ref
    data["beat_pct"] = 100.0 * (data.gain > 1e-10)
    data["shallower_mdd_pct"] = 100.0 * (data.risk >= -1e-10)
    save(data, "paired")

    by = data.groupby(["segment", "variant"])
    cols = ["cagr", "mdd", "total", "sharpe", "calmar", "trades", "bear_exits",
            "bear_exit_pct", "invested_pct", "gain", "risk"]
    out = by[cols].median()
    out["beat_pct"] = by.beat_pct.mean()
    out["shallower_mdd_pct"] = by.shallower_mdd_pct.mean()
    out["gain_p05"] = by.gain.quantile(0.05)
    out["gain_p95"] = by.gain.quantile(0.95)
    results = out.reset_index()
    save(results, "accounts")

    delta = results.pivot(index="variant", columns="segment", values="gain")
    delta["risk"] = out.loc["2017-26", "risk"]
    delta["cagr_2017_26"] = out.loc["2017-26", "cagr"]
    delta["mdd_2017_26"] = out.loc["2017-26", "mdd"]
    delta["passed"] = (
        (delta["2017-26"] > 1e-10)
        & (delta["risk"] >= -1e-10)
        & (delta["2017-23"] >= -1e-10)
        & (delta["2024-26"] >= -1e-10)
    )
    save(delta.reset_index(), "verdict")


def main(rebuild=False):
    OUT.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    bundles, bench, bench_yr = {}, [], []
    for source in pf.ACCOUNTS:
        key = source[0]
        bundle = prepare(source, rebuild=rebuild)
        bundles[key] = bundle
        dates, etf, t0 = bundle["dates"], bundle["bench"], bundle["t0"]
        for seg, acc_key, a, z in pf.SEGMENTS:
            if acc_key == key:
                m = pf.seg_metrics(etf, dates, a, z)
                bench.append(dict(segment=seg, calmar=m["cagr"] / abs(m["mdd"]), **m))
        for y in sorted(set(dates[t0:].year)):
            bench_yr.append(dict(year=y, variant="0050", total=pf.seg_metrics(etf, dates, str(y), str(y + 1))["total"]))

    save(pd.DataFrame(bench), "benchmark")
    trade_diagnostics(bundles)

    tasks = [(key, variant) for key, *_ in pf.ACCOUNTS for variant in VARIANTS]
    results, annual = [], list(bench_yr)
    with ProcessPoolExecutor(max_workers=4) as pool:
        for rows, yr in pool.map(simulate, tasks):
            results.extend(rows)
            annual.extend(yr)

    results_df = pd.DataFrame(results)
    check_round9_baseline(results_df)
    summarize(results_df)
    save(pd.DataFrame(annual), "annual")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true", help="rebuild Round 9/10 caches from price data")
    main(parser.parse_args().rebuild)
