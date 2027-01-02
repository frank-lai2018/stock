"""Round 8. Frozen rules in research/lin_round8/design.md. Read-only Round 7 inputs."""
from pathlib import Path
import argparse
import numpy as np
import pandas as pd
import research_lin_portfolio as pf

OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round8"
CACHE = Path(__file__).resolve().parents[1] / ".local" / "lin_round8"
FILTERS = ("D5", "R3", "S2")
RULES = ("base", "robust", *FILTERS)


def gates(mt, raw):
    prior = pd.Series(0, index=mt.index)
    prior.iloc[raw.loc[raw.engine == "E1", "i"].unique()] = 1
    count = prior.shift(1).rolling(20).sum()
    days = mt.mkt_dd.le(-.10).rolling(5).sum()
    bounce = mt.eq_idx / mt.eq_idx.rolling(10).min() - 1
    return pd.DataFrame(dict(D5=days.eq(5), R3=bounce.ge(.03 - 1e-12),
                             S2=count.ge(2), previous_days=count, rebound_pct=100*bounce,
                             drawdown_pct=100*mt.mkt_dd))


def prepare(name, label, start, stop):
    b, s = pf.data.load(label)
    dates = b.index
    t0 = dates.searchsorted(pd.Timestamp(start))
    T = dates.searchsorted(pd.Timestamp(stop)) if stop else len(dates)
    assert t0 >= 20 and T == len(dates)
    mt = pf.rg.market_regime_table(b, s, pf.rg.load_twse())
    raw = pf.engine_signals(b, s, mt, label, str(dates[t0-20].date()), stop)
    rules = gates(mt, raw)
    raw = raw.loc[raw.i >= t0].reset_index(drop=True)
    c, paths = pf.trade_paths(raw, pf.g.market_arrays(b), b.c.ffill().to_numpy())
    for k in rules:
        c[k] = rules[k].to_numpy()[c.i]
    c["base"] = True
    c["day"] = dates[c.i]
    c["stock"] = b.c.columns[c.j]
    etf = pd.read_csv(pf.BENCH_0050, parse_dates=["trade_date"]).set_index("trade_date").adj_close
    bench = etf.reindex(dates).ffill().to_numpy()
    assert np.isfinite(bench[t0-1:]).all()
    assert all(np.isfinite(x).all() for x in paths)
    acc = dict(c=c, paths=paths, dates=dates, T=T, t0=t0, bench=bench, raw=raw)
    CACHE.mkdir(parents=True, exist_ok=True)
    pd.to_pickle(acc, CACHE / (name + ".pkl"))
    print(name, len(raw), c.engine.value_counts().to_dict(), "ready", flush=True)
    return acc


def configs():
    return [("E2", "E2")] + [(rule, mode) for rule in RULES for mode in ("solo", "mix")]


def subset(acc, rule, mode):
    c = acc["c"]
    use = (c.engine == "E2") & (mode != "solo")
    if mode != "E2":
        use |= c.engine.eq("E1") & c[rule]
    return c.loc[use].reset_index(drop=True), [acc["paths"][j] for j in np.flatnonzero(use)]


def run_config(task):
    name, rule, mode = task
    acc = pd.read_pickle(CACHE / (name + ".pkl"))
    dates = acc["dates"]
    c, paths = subset(acc, rule, mode)
    arrays = {k: c[k].to_numpy() for k in ["entry", "engine", "ret"]}
    eqs, fills = [], []
    for seed in range(pf.SEEDS):
        eq, fill = pf.run_account(c, paths, acc["T"], pf.MAIN_SLOTS, np.random.default_rng(seed),
                                  mode="rank", t0=acc["t0"])
        idx = np.array([ci for ci, _, _ in fill], dtype=int)
        pnl = sum(a * arrays["ret"][ci] for ci, _, a in fill)
        if not np.isclose(eq[-1] - 1, pnl, atol=1e-9, rtol=0):
            raise AssertionError((task, seed, eq[-1], pnl))
        eqs.append(eq)
        fills.append(idx)
    eqs = np.stack(eqs)
    rows, years = [], []
    for seg, key, a, z in pf.SEGMENTS:
        if key != name:
            continue
        lo, hi = dates.searchsorted([pd.Timestamp(a), pd.Timestamp(z)])
        ms = pd.DataFrame([pf.seg_metrics(e, dates, a, z) for e in eqs])
        for engine in ["E1", "E2"]:
            eligible = (arrays["entry"] >= lo) & (arrays["entry"] < hi) & (arrays["engine"] == engine)
            ms[engine + "_fills"] = [eligible[f].sum() for f in fills]
        rows.append(dict(segment=seg, rule=rule, mode=mode, **ms.median().to_dict(),
                         cagr_p05=ms.cagr.quantile(.05), cagr_p95=ms.cagr.quantile(.95),
                         mdd_p05=ms.mdd.quantile(.05), mdd_p95=ms.mdd.quantile(.95)))
    for year in sorted(set(dates[acc["t0"]:].year)):
        lo, hi = dates.searchsorted([pd.Timestamp(year,1,1), pd.Timestamp(year+1,1,1)])
        years.append(dict(year=year, rule=rule, mode=mode,
                          total=np.median(eqs[:,hi-1]/eqs[:,lo-1]-1)*100))
    print(name, rule, mode, "done", flush=True)
    return rows, years


def account_results():
    from concurrent.futures import ProcessPoolExecutor
    rows, years = [], []
    tasks = [(name, rule, mode) for name, *_ in pf.ACCOUNTS for rule, mode in configs()]
    with ProcessPoolExecutor(max_workers=4) as pool:
        for result, yr in pool.map(run_config, tasks):
            rows.extend(result)
            years.extend(yr)
    for name, *_ in pf.ACCOUNTS:
        acc = pd.read_pickle(CACHE / (name + ".pkl"))
        dates, etf = acc["dates"], acc["bench"]
        for seg, key, a, z in pf.SEGMENTS:
            if key == name:
                rows.append(dict(segment=seg, rule="0050", mode="bench", **pf.seg_metrics(etf, dates, a, z)))
        for y in sorted(set(dates[acc["t0"]:].year)):
            years.append(dict(year=y, rule="0050", mode="bench",
                              total=pf.seg_metrics(etf, dates, str(y), str(y+1))["total"]))
    summary = pd.DataFrame(rows)
    reference = pd.read_csv(pf.OUT / "portfolio_summary.csv")
    for (rule, mode), engine in {("E2","E2"):"E2", ("base","solo"):"E1", ("base","mix"):"E1+E2",
                                 ("robust","mix"):"E1r+E2", ("0050","bench"):"etf0050"}.items():
        old = reference[(reference.engines == engine) & (reference.slots.isin([0, 10])) &
                        reference["mode"].isin(["bench","rank"])].set_index("segment")
        new = summary[(summary.rule == rule) & (summary["mode"] == mode)].set_index("segment")
        for k in ("cagr","mdd"):
            np.testing.assert_allclose(new.loc[old.index, k], old[k + "_p50"], atol=.00501)
    save(summary, "accounts")
    save(pd.DataFrame(years), "annual")
    print("Round 7 reproduced", flush=True)


def save(frame, name):
    frame.to_csv(OUT / (name + ".csv"), index=False, float_format="%.7f", encoding="utf-8-sig")


def eligible(c, lo, hi):
    horizon = pf.fw.RULE[0]
    return ((c.i >= lo) & (c.i < hi) & (c.entry + horizon < hi) & c.closed & (c.exit < hi))


def trade_summary(x):
    by_day = x.groupby("day").ret.mean()
    return dict(n=len(x), days=len(by_day), win=100*x.ret.gt(0).mean(), mean=100*x.ret.mean(),
                equal_day=100*by_day.mean(), worst_day=100*by_day.min())


def trades():
    rows, audit = [], []
    for seg, key, a, z in pf.SEGMENTS:
        acc = pd.read_pickle(CACHE / (key + ".pkl"))
        dates = acc["dates"]
        c = acc["c"].query("engine == 'E1'").copy()
        lo, hi = dates.searchsorted([pd.Timestamp(a),pd.Timestamp(z)])
        full = eligible(c, lo, hi)
        c["complete_window"] = full
        c["entry_date"] = dates[c.entry]
        c["exit_or_mark"] = dates[c.exit]
        if seg != "2017-26":
            audit.append(c[(c.i >= lo) & (c.i < hi)].assign(segment=seg))
        for rule in RULES:
            for kept in (True, False):
                if rule == "base" and not kept:
                    continue
                x = c[full & (c[rule] == kept)]
                rows.append(dict(segment=seg, rule=rule, kept=kept, **trade_summary(x)))
    save(pd.DataFrame(rows), "trades")
    save(pd.concat(audit, ignore_index=True), "e1_audit")


def audit_drop():
    """Recover exact first-foot and peak prices for every observed E1 candidate."""
    candidates = pd.read_csv(OUT / "e1_audit.csv", dtype={"stock": str}, parse_dates=["day"])
    parts = []
    for _, label, start, stop in pf.ACCOUNTS:
        b, s = pf.data.load(label)
        events = pf.n.detect(b, s["y"], s["y3"], start, stop)
        parts.append(events.loc[events.kind.eq("trend"), ["day","stock","P","L1"]])
    audit = candidates[["segment","day","stock"]].merge(pd.concat(parts), on=["day","stock"],
                                                        how="left", validate="one_to_one")
    assert audit.P.notna().all() and audit.L1.notna().all()
    audit["drop_pct"] = 100 * (1 - audit.L1 / audit.P)
    audit["below_20"] = audit.drop_pct < 20 - 1e-9
    save(audit, "drop_audit")


def verdict(summary):
    c = summary.set_index(["rule", "mode", "segment"])
    rows = []
    for rule in FILTERS:
        row = {"rule": rule}
        for seg in ["2012-16","2017-23","2024-26","2017-26"]:
            delta = c.loc[rule, "mix", seg] - c.loc["E2", "E2", seg]
            row[seg] = delta.cagr
            if seg == "2017-26":
                row["mdd_delta"] = delta.mdd
                row["vs_0050"] = c.loc[rule,"mix",seg].cagr - c.loc["0050","bench",seg].cagr
        row["passed"] = (row["2017-26"] > 0 and row["mdd_delta"] >= 0 and
                         row["2017-23"] >= 0 and row["2024-26"] >= 0)
        rows.append(row)
    return pd.DataFrame(rows)


def paired_order(c, seed):
    # Fix the tie break for every original candidate BEFORE filtering. Higher priority
    # still wins. run_account's later random tie break cannot alter distinct scores.
    return c.assign(prio=c.prio + np.random.default_rng(seed).random(len(c)))


def paired():
    """Post hoc diagnostic; no new tradable gate. Compare E2 vs S2 with common tie breaks."""
    acc = pd.read_pickle(CACHE / "2017-26.pkl")
    dates, c = acc["dates"], acc["c"]
    paths = acc["paths"]
    keys = np.flatnonzero(c.engine.eq("E2") | c.S2)
    last = len(c)
    engines = c.engine.to_numpy()
    entry, end = c.entry.to_numpy(), c.exit.to_numpy()
    hist, may = [], []
    for seed in range(pf.SEEDS):
        ordered = paired_order(c,seed)
        fills, equities = {}, {}
        for label, choice in [("E2", np.flatnonzero(engines=="E2")), ("S2", keys)]:
            eq, trades_ = pf.run_account(ordered.iloc[choice].reset_index(drop=True),
                    [paths[i] for i in choice], acc["T"], 10, np.random.default_rng(seed), "rank", t0=acc["t0"])
            mask = np.zeros(last, dtype=bool)
            mask[choice[[k for k, _, _ in trades_]]] = True
            fills[label], equities[label] = mask, eq
        # Positions opened before this session still use a slot on their exit day.
        occupied = np.zeros(acc["T"]+1, dtype=int)
        all_positions = np.zeros_like(occupied)
        for k in np.flatnonzero(fills["S2"]):
            all_positions[entry[k]+1:end[k]+1] += 1
            if engines[k] == "E1":
                occupied[entry[k]+1:end[k]+1] += 1
        for i in np.unique(c.i[c.day.between("2025-05-01","2025-05-31")]):
            x = (c.i.to_numpy() == i)
            may.append(dict(day=dates[i], entry_date=dates[i+1], seed=seed,
                            E1_before=occupied[i+1], slots_before=10-all_positions[i+1],
                            E1_bought=(fills["S2"] & x & (engines=="E1")).sum(),
                            E2_bought=(fills["S2"] & x & (engines=="E2")).sum(),
                            E2_baseline=(fills["E2"] & x).sum()))
        for label,a,z in [("2017-26","2017","2027"),("2017-23","2017","2024"),("2024-26","2024","2027"),
                          ("2025","2025","2026"),("2025-05","2025-05","2025-06"),("2025-06","2025-06","2025-07")]:
            lo,hi = dates.searchsorted([pd.Timestamp(a),pd.Timestamp(z)])
            x = (entry>=lo) & (entry<hi)
            missed = x & fills["E2"] & ~fills["S2"]
            mm = [pf.seg_metrics(equities[k], dates, a,z) for k in ("S2","E2")]
            hist.append(dict(segment=label, seed=seed, delta_cagr=mm[0]["cagr"]-mm[1]["cagr"],
                     delta_total=mm[0]["total"]-mm[1]["total"], delta_mdd=mm[0]["mdd"]-mm[1]["mdd"],
                     e2_alone=sum(x & fills["E2"]), e2_mix=sum(x & fills["S2"] & (engines=="E2")),
                     e1_mix=sum(x & fills["S2"] & (engines=="E1")), missed=missed.sum(),
                     e1_present=(occupied[entry[missed]]>0).sum(),
                     full_with_e1=((occupied[entry[missed]]>0) & (all_positions[entry[missed]]==10)).sum()))
    save(pd.DataFrame(hist),"paired")
    save(pd.DataFrame(may).drop(columns="seed").groupby(["day","entry_date"]).median().reset_index(), "may_2025")



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse", action="store_true", help="reuse locally prepared Round 8 paths")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    if not args.reuse:
        for source in pf.ACCOUNTS:
            prepare(*source)
    trades()
    account_results()
    save(verdict(pd.read_csv(OUT / "accounts.csv")), "verdict")
    paired()
    audit_drop()
