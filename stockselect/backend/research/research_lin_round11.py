"""Round 11 • combined dual-index entry+exit and uncapped profit exits under X_dual60. See design.md."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse

import numpy as np
import pandas as pd

import research_lin_round10 as r10

r9 = r10.r9
r8 = r10.r8
pf = r10.pf
g = r10.g
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round11"
CACHE = r8.CACHE.parent / "lin_round11"
N = 200

BASELINES = ("core", "X_dual60", "X_dd10")
COMBO_RULES = ("C_dual60", "C_dd10")
SWING_RULES = ("T_nocap60", "T_trail15", "T_trail20", "T_ma20", "T_ma50")
VARIANTS = (*BASELINES, *COMBO_RULES, *SWING_RULES)

PARENT_MAP = {
    "core": "core",
    "X_dual60": "core",
    "X_dd10": "core",
    "C_dual60": "X_dual60",
    "C_dd10": "X_dd10",
    "T_nocap60": "X_dual60",
    "T_trail15": "X_dual60",
    "T_trail20": "X_dual60",
    "T_ma20": "X_dual60",
    "T_ma50": "X_dual60",
}


def save(frame, name):
    frame.to_csv(OUT / (name + ".csv"), index=False, float_format="%.7f", encoding="utf-8-sig")


def outcome_swing(arrays, close, i, j, *, bear_exit=None, horizon=60, gain=0.20, loss=0.20,
                  trail=None, ma_arr=None):
    """Causal daily simulator with optional market bear-exit and close-triggered trailing/MA exit."""
    o, h, l, enter, sell = arrays
    T = len(o)
    first = i + 1
    due = (first + horizon) if horizon is not None else None
    if first >= T:
        return dict(status="pending")
    if not enter[first, j]:
        return dict(status="untradable", entry_i=first)
    buy_raw = o[first, j]
    buy = buy_raw * 1.001
    stop = buy * (1.0 - loss) if loss is not None else None
    target = buy * (1.0 + gain) if gain is not None else None
    swing_reason = "trail_exit" if trail is not None else ("ma_exit" if ma_arr is not None else None)

    delayed_stop = False
    delayed_bear = False
    delayed_swing = False
    peak = buy_raw
    prev_swing_hit = False

    for k in range(first, T):
        bear_due = delayed_bear or (bear_exit is not None and k > first and bool(bear_exit[k - 1]))
        swing_due = delayed_swing or prev_swing_hit
        time_due = (due is not None) and (k >= due)

        if not sell[k, j]:
            if stop is not None and l[k, j] <= stop:
                delayed_stop = True
            if bear_due:
                delayed_bear = True
            if swing_due:
                delayed_swing = True
            ck = close[k, j]
            if ck > peak:
                peak = ck
            if trail is not None and ck <= peak * (1.0 - trail):
                prev_swing_hit = True
            elif ma_arr is not None and ck < ma_arr[k, j]:
                prev_swing_hit = True
            else:
                prev_swing_hit = False
            continue

        op = o[k, j]
        if delayed_stop or time_due:
            price, reason = op, "delayed_stop" if delayed_stop else "time"
        elif bear_due:
            price, reason = op, "bear_exit"
        elif swing_due:
            price, reason = op, swing_reason
        elif stop is not None and op <= stop:
            price, reason = op, "gap_stop"
        elif target is not None and op >= target:
            price, reason = op, "gap_target"
        elif stop is not None and l[k, j] <= stop:
            price, reason = stop, "stop"
        elif target is not None and h[k, j] >= target:
            price, reason = target, "target"
        else:
            ck = close[k, j]
            if ck > peak:
                peak = ck
            if trail is not None and ck <= peak * (1.0 - trail):
                prev_swing_hit = True
            elif ma_arr is not None and ck < ma_arr[k, j]:
                prev_swing_hit = True
            else:
                prev_swing_hit = False
            continue

        return dict(status="closed", entry_i=first, buy=buy, exit_i=k, reason=reason,
                    net=100.0 * (price * 0.999 / buy - 1.0 - 0.006))

    last = T - 1
    return dict(status="open", entry_i=first, buy=buy, held=last - first + 1,
                mark=100.0 * (close[last, j] * 0.999 / buy - 1.0 - 0.006))


def build_paths(base_c, arrays, close, **kwargs):
    T = len(close)
    rows, paths = [], []
    for c in base_c.itertuples(index=False):
        res = outcome_swing(arrays, close, c.i, c.j, **kwargs)
        assert res["status"] in ("closed", "open")
        e, buy = res["entry_i"], res["buy"]
        k = res["exit_i"] if res["status"] == "closed" else T - 1
        path = close[e:k + 1, c.j] * 0.999 / buy - 0.006
        if res["status"] == "closed":
            path[-1] = 1.0 + res["net"] / 100.0
        rows.append(dict(
            engine="E2", i=c.i, j=c.j, prio=c.prio, r9_idx=c.r9_idx,
            day=c.day, stock=c.stock, name=c.name, E_eq60=bool(c.E_eq60),
            entry=e, exit=k, hold_days=k - e + 1,
            closed=res["status"] == "closed",
            reason=res.get("reason", "open"), ret=path[-1] - 1.0,
        ))
        paths.append(path)
    return pd.DataFrame(rows), paths


def prepare(source, rebuild=False):
    key, label, start, stop = source
    r10_pkl = r10.CACHE / (key + ".pkl")
    b10 = r10.prepare(source, rebuild=rebuild) if rebuild or not r10_pkl.exists() else pd.read_pickle(r10_pkl)

    b, _ = pf.data.load(label)
    dates = b.index
    assert dates.equals(b10["dates"])
    arrays = g.market_arrays(b)
    c_ff = b.c.ffill()
    close = c_ff.to_numpy()
    ma20 = c_ff.rolling(20, min_periods=20).mean().to_numpy()
    ma50 = c_ff.rolling(50, min_periods=50).mean().to_numpy()

    base_c = b10["core_c"]
    flags = b10["flags"]
    x_dual = flags["X_dual60"].to_numpy()
    x_dd10 = flags["X_dd10"].to_numpy()

    tables = {}
    tables["core"] = build_paths(base_c, arrays, close, bear_exit=None, horizon=60, gain=0.20, loss=0.20)
    tables["X_dual60"] = build_paths(base_c, arrays, close, bear_exit=x_dual, horizon=60, gain=0.20, loss=0.20)
    tables["X_dd10"] = build_paths(base_c, arrays, close, bear_exit=x_dd10, horizon=60, gain=0.20, loss=0.20)

    # Verify exact match with Round 10 tables & paths
    for ref_key, r10_pair in [("core", (b10["core_c"], b10["core_paths"])),
                              ("X_dual60", b10["exit_tables"]["X_dual60"]),
                              ("X_dd10", b10["exit_tables"]["X_dd10"])]:
        tc, tp = tables[ref_key]
        rc, rp = r10_pair
        for col in ("i", "j", "entry", "exit", "closed", "reason", "ret"):
            if col == "ret":
                np.testing.assert_allclose(tc[col].to_numpy(), rc[col].to_numpy(), atol=1e-12, rtol=0)
            else:
                np.testing.assert_array_equal(tc[col].to_numpy(), rc[col].to_numpy())
        for p1, p2 in zip(tp, rp):
            np.testing.assert_allclose(p1, p2, atol=1e-12, rtol=0)

    # Line 2: Swing/trailing exits under X_dual60 protection
    tables["T_nocap60"] = build_paths(base_c, arrays, close, bear_exit=x_dual, horizon=60, gain=None, loss=0.20)
    tables["T_trail15"] = build_paths(base_c, arrays, close, bear_exit=x_dual, horizon=None, gain=None, loss=0.20, trail=0.15)
    tables["T_trail20"] = build_paths(base_c, arrays, close, bear_exit=x_dual, horizon=None, gain=None, loss=0.20, trail=0.20)
    tables["T_ma20"] = build_paths(base_c, arrays, close, bear_exit=x_dual, horizon=None, gain=None, loss=0.20, ma_arr=ma20)
    tables["T_ma50"] = build_paths(base_c, arrays, close, bear_exit=x_dual, horizon=None, gain=None, loss=0.20, ma_arr=ma50)

    bundle = dict(
        dates=dates, T=b10["T"], t0=b10["t0"], bench=b10["bench"],
        len_c9=b10["len_c9"], tables=tables,
    )
    CACHE.mkdir(parents=True, exist_ok=True)
    pd.to_pickle(bundle, CACHE / (key + ".pkl"))
    return bundle


def get_variant_data(bundle, variant):
    if variant == "C_dual60":
        tc, tp = bundle["tables"]["X_dual60"]
        idx = np.flatnonzero(tc["E_eq60"].to_numpy())
        return tc.iloc[idx].reset_index(drop=True), [tp[i] for i in idx]
    if variant == "C_dd10":
        tc, tp = bundle["tables"]["X_dd10"]
        idx = np.flatnonzero(tc["E_eq60"].to_numpy())
        return tc.iloc[idx].reset_index(drop=True), [tp[i] for i in idx]
    tc, tp = bundle["tables"][variant]
    return tc.copy(), tp


def trade_diagnostics(bundles):
    rows = []
    for seg, key, a, z in pf.SEGMENTS:
        bundle = bundles[key]
        dates = bundle["dates"]
        lo, hi = dates.searchsorted([pd.Timestamp(a), pd.Timestamp(z)])
        for variant in VARIANTS:
            tc, _ = get_variant_data(bundle, variant)
            # Same entry cohort: signals inside [lo, hi) with >= 60 sessions remaining in segment
            cohort = tc[(tc.i >= lo) & (tc.i < hi) & (tc.entry + 60 < hi)]
            closed_in_seg = cohort[cohort.closed & (cohort.exit < hi)]
            open_at_end = len(cohort) - len(closed_in_seg)
            by_day = closed_in_seg.groupby("day").ret.mean()
            rows.append(dict(
                segment=seg, variant=variant,
                cohort_n=len(cohort), closed_n=len(closed_in_seg), open_at_seg_end=open_at_end,
                days=len(by_day),
                win=100.0 * closed_in_seg.ret.gt(0).mean() if len(closed_in_seg) else np.nan,
                mean=100.0 * closed_in_seg.ret.mean() if len(closed_in_seg) else np.nan,
                median_ret=100.0 * closed_in_seg.ret.median() if len(closed_in_seg) else np.nan,
                max_ret=100.0 * closed_in_seg.ret.max() if len(closed_in_seg) else np.nan,
                equal_day=100.0 * by_day.mean() if len(by_day) else np.nan,
                median_hold=float(closed_in_seg.hold_days.median()) if len(closed_in_seg) else np.nan,
                gt20_n=int((closed_in_seg.ret > 0.20).sum()),
                gt50_n=int((closed_in_seg.ret > 0.50).sum()),
                bear_exits=int(closed_in_seg.reason.eq("bear_exit").sum()),
                swing_exits=int(closed_in_seg.reason.isin(["trail_exit", "ma_exit"]).sum()),
                stops=int(closed_in_seg.reason.isin(["stop", "gap_stop", "delayed_stop"]).sum()),
                targets=int(closed_in_seg.reason.isin(["target", "gap_target"]).sum()),
                times=int(closed_in_seg.reason.eq("time").sum()),
            ))
    save(pd.DataFrame(rows), "trades")


def simulate(task):
    key, variant = task
    bundle = pd.read_pickle(CACHE / (key + ".pkl"))
    dates, T, t0 = bundle["dates"], bundle["T"], bundle["t0"]
    sub, paths = get_variant_data(bundle, variant)
    r9_idx = sub["r9_idx"].to_numpy()
    rank = sub["prio"].to_numpy().copy()
    starts, exits = sub["entry"].to_numpy(), sub["exit"].to_numpy()
    closed = sub["closed"].to_numpy()
    ret = sub["ret"].to_numpy()
    hold_days = sub["hold_days"].to_numpy()

    spans = [(seg, *dates.searchsorted([pd.Timestamp(a), pd.Timestamp(z)]), a, z)
             for seg, k, a, z in pf.SEGMENTS if k == key]
    years = sorted(set(dates[t0:].year))
    bounds = dates.searchsorted(pd.to_datetime([str(y) for y in years + [years[-1] + 1]])) - 1

    daily, annual = [], []
    for seed in range(N):
        sub["prio"] = rank + np.random.default_rng(seed).random(bundle["len_c9"])[r9_idx]
        eq, fills = pf.run_account(sub, paths, T, 10, np.random.default_rng(seed), "rank", ("E2",), t0=t0)
        fill_idx = np.array([ci for ci, _, _ in fills], dtype=int)
        if abs(eq[-1] - 1.0 - sum(a * ret[ci] for ci, _, a in fills)) > 1e-9:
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
            inv_pct = float((held_val[lo:hi] / eq[lo:hi]).mean() * 100.0)
            avg_hold = float(hold_days[in_seg].mean()) if ntr else 0.0
            m = pf.seg_metrics(eq, dates, a, z)
            calmar = m["cagr"] / abs(m["mdd"]) if m["mdd"] < 0 else np.nan
            daily.append(dict(
                segment=seg, variant=variant, seed=seed,
                trades=ntr, avg_hold=avg_hold, invested_pct=inv_pct, calmar=calmar, **m,
            ))
        annual.append((eq[bounds[1:]] / eq[bounds[:-1]] - 1.0) * 100.0)

    annual_rows = [dict(year=y, variant=variant, total=v) for y, v in zip(years, np.median(annual, axis=0))]
    print(key, variant, "ok", flush=True)
    return daily, annual_rows


def summarize(df, bench_df):
    core_ref = df[df.variant.eq("core")].set_index(["segment", "seed"])[["cagr", "mdd"]]
    data = df.join(core_ref, on=["segment", "seed"], rsuffix="_core", validate="many_to_one")
    data["gain_core"] = data.cagr - data.cagr_core
    data["risk_core"] = data.mdd - data.mdd_core

    # Also pair each variant against its pre-registered Round 10 parent
    parent_lookup = df.set_index(["variant", "segment", "seed"])[["cagr", "mdd"]]
    parents = [PARENT_MAP[v] for v in data.variant]
    p_idx = pd.MultiIndex.from_arrays([parents, data.segment, data.seed], names=["variant", "segment", "seed"])
    p_vals = parent_lookup.loc[p_idx].to_numpy()
    data["parent"] = parents
    data["gain_parent"] = data.cagr.to_numpy() - p_vals[:, 0]
    data["risk_parent"] = data.mdd.to_numpy() - p_vals[:, 1]
    data["beat_parent_pct"] = 100.0 * (data.gain_parent > 1e-10)
    data["beat_core_pct"] = 100.0 * (data.gain_core > 1e-10)
    save(data, "paired")

    by = data.groupby(["segment", "variant"])
    cols = ["cagr", "mdd", "total", "sharpe", "calmar", "trades", "avg_hold",
            "invested_pct", "gain_core", "risk_core", "gain_parent", "risk_parent"]
    out = by[cols].median()
    out["beat_parent_pct"] = by.beat_parent_pct.mean()
    out["beat_core_pct"] = by.beat_core_pct.mean()
    out["gain_parent_p05"] = by.gain_parent.quantile(0.05)
    out["gain_parent_p95"] = by.gain_parent.quantile(0.95)
    results = out.reset_index()
    results["parent"] = results.variant.map(PARENT_MAP)
    save(results, "accounts")

    # Build dual-level verdict table
    dp = results.pivot(index="variant", columns="segment", values="gain_parent")
    dc = results.pivot(index="variant", columns="segment", values="gain_core")
    b_2017_26 = float(bench_df.set_index("segment").loc["2017-26", "cagr"])

    verdict_rows = []
    for v in VARIANTS:
        r_full = out.loc[("2017-26", v)]
        is_candidate = v not in BASELINES
        pass_parent = bool(
            is_candidate
            and dp.loc[v, "2017-26"] > 1e-10
            and r_full["risk_parent"] >= -1e-10
            and dp.loc[v, "2017-23"] >= -1e-10
            and dp.loc[v, "2024-26"] >= -1e-10
        )
        pass_core = bool(
            v != "core"
            and dc.loc[v, "2017-26"] > 1e-10
            and r_full["risk_core"] >= -1e-10
            and dc.loc[v, "2017-23"] >= -1e-10
            and dc.loc[v, "2024-26"] >= -1e-10
        )
        verdict_rows.append(dict(
            variant=v,
            parent=PARENT_MAP[v],
            cagr_2017_26=r_full["cagr"],
            mdd_2017_26=r_full["mdd"],
            sharpe_2017_26=r_full["sharpe"],
            gain_parent_2012_16=dp.loc[v, "2012-16"],
            gain_parent_2017_23=dp.loc[v, "2017-23"],
            gain_parent_2024_26=dp.loc[v, "2024-26"],
            gain_parent_2017_26=dp.loc[v, "2017-26"],
            risk_parent_2017_26=r_full["risk_parent"],
            gain_core_2017_26=dc.loc[v, "2017-26"],
            risk_core_2017_26=r_full["risk_core"],
            beat_0050=bool(r_full["cagr"] > b_2017_26),
            pass_core=pass_core,
            passed=pass_parent,
        ))
    save(pd.DataFrame(verdict_rows), "verdict")


def check_round10_baselines(results_df):
    r10_acc = pd.read_csv(r10.OUT / "accounts.csv")
    for base in BASELINES:
        ref = r10_acc[r10_acc.variant == base].set_index("segment")
        cur = results_df[results_df.variant == base].groupby("segment")[["cagr", "mdd", "total", "sharpe"]].median()
        for col in ("cagr", "mdd", "total", "sharpe"):
            np.testing.assert_allclose(cur.loc[ref.index, col], ref[col], atol=1e-6, rtol=0)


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

    bench_df = pd.DataFrame(bench)
    save(bench_df, "benchmark")
    trade_diagnostics(bundles)

    tasks = [(key, variant) for key, *_ in pf.ACCOUNTS for variant in VARIANTS]
    results, annual = [], list(bench_yr)
    with ProcessPoolExecutor(max_workers=4) as pool:
        for rows, yr in pool.map(simulate, tasks):
            results.extend(rows)
            annual.extend(yr)

    results_df = pd.DataFrame(results)
    check_round10_baselines(results_df)
    summarize(results_df, bench_df)
    save(pd.DataFrame(annual), "annual")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true", help="rebuild Round 10/11 caches from price data")
    main(parser.parse_args().rebuild)
