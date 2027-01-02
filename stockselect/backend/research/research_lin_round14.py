"""Round 14 • the 'don't chase' rule (low extension vs 50-day MA) inside the account simulation. See design.md."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse

import numpy as np
import pandas as pd

import research_lin_round12 as r12

pf = r12.pf
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round14"
CACHE = r12.CACHE.parent / "lin_round14"
SEG_FULL = "2017-26"
CAPS = {"X20": 0.20, "X25": 0.25, "X30": 0.30}
AI9 = ("base", *CAPS, "P_ext")
ALL = ("all_base", "all_X25", "all_P")
VARIANTS = (*AI9, *ALL)


def parent(variant):
    return "base" if variant in AI9 else "all_base"


def save(frame, name):
    frame.to_csv(OUT / (name + ".csv"), index=False, float_format="%.7f", encoding="utf-8-sig")


def extension(b):
    return (b.c / b.c.rolling(50).mean() - 1).to_numpy()


def prepare(source):
    key, label, *_ = source
    b12 = pd.read_pickle(r12.CACHE / (key + ".pkl"))
    b, _ = pf.data.load(label)
    assert b.index.equals(b12["dates"])
    ext = extension(b)
    tables = {}
    for name, (tc, tp) in (("ai9", b12["ai9"]["T_trail15"]), ("all", b12["pools"]["all"]["T15"])):
        tc = tc.copy()
        tc["ext"] = ext[tc.i.to_numpy(), tc.j.to_numpy()]
        assert np.isfinite(tc.ext).all()                  # E2 requires close above the 50-day MA
        tables[name] = (tc, tp)
    bundle = {k: b12[k] for k in ("dates", "T", "t0", "bench", "len_c9")} | {"tables": tables}
    CACHE.mkdir(parents=True, exist_ok=True)
    pd.to_pickle(bundle, CACHE / (key + ".pkl"))
    return bundle


def variant_data(bundle, variant):
    """Return (candidates, paths, random_len, rank) for one variant."""
    pool = "ai9" if variant in AI9 else "all"
    tc, tp = bundle["tables"][pool]
    rand_len = bundle["len_c9"] if pool == "ai9" else len(tc)
    seed_prio = tc.prio.to_numpy().astype(float) if pool == "ai9" else np.zeros(len(tc))
    rule = variant.removeprefix("all_")
    keep = np.ones(len(tc), dtype=bool)
    if rule in CAPS:
        keep = tc.ext.to_numpy() <= CAPS[rule]
    rank = seed_prio.copy()
    if rule in ("P_ext", "P"):
        rank = 1000.0 * seed_prio - 100.0 * tc.ext.to_numpy()   # lower extension first; U(0,1) breaks <1% ties
    idx = np.flatnonzero(keep)
    return tc.iloc[idx].reset_index(drop=True), [tp[i] for i in idx], rand_len, rank[idx]


def simulate(task):
    key, variant = task
    bundle = pd.read_pickle(CACHE / (key + ".pkl"))
    sub, paths, rand_len, rank = variant_data(bundle, variant)
    return r12.account_runs(key, variant, bundle, sub, paths, rand_len, rank)


def summarize(df, bench):
    ref = df.set_index(["variant", "segment", "seed"])[["cagr", "mdd"]]
    parents = df.variant.map(parent)
    pv = ref.loc[pd.MultiIndex.from_arrays([parents, df.segment, df.seed])].to_numpy()
    data = df.assign(parent=parents, gain=df.cagr.to_numpy() - pv[:, 0], risk=df.mdd.to_numpy() - pv[:, 1])
    data["beat_pct"] = 100.0 * (data.gain > 1e-10)
    by = data.groupby(["segment", "variant"])
    acc = by[["cagr", "mdd", "total", "sharpe", "calmar", "trades", "avg_hold", "invested_pct", "gain", "risk"]].median()
    acc["beat_pct"] = by.beat_pct.mean()
    acc = acc.reset_index()
    save(acc, "accounts")
    b0050 = float(bench.set_index("segment").loc[SEG_FULL, "cagr"])
    gp = acc.pivot(index="variant", columns="segment", values="gain")
    full = acc[acc.segment.eq(SEG_FULL)].set_index("variant")
    rows = []
    for v in VARIANTS:
        passed = bool(v != parent(v) and gp.loc[v, SEG_FULL] > 1e-10 and full.loc[v, "risk"] >= -1e-10
                      and gp.loc[v, "2017-23"] >= -1e-10 and gp.loc[v, "2024-26"] >= -1e-10)
        rows.append(dict(variant=v, parent=parent(v), cagr_2017_26=full.loc[v, "cagr"], mdd_2017_26=full.loc[v, "mdd"],
                         sharpe_2017_26=full.loc[v, "sharpe"], trades_2017_26=full.loc[v, "trades"],
                         gain_2012_16=gp.loc[v, "2012-16"], gain_2017_23=gp.loc[v, "2017-23"],
                         gain_2024_26=gp.loc[v, "2024-26"], gain_2017_26=gp.loc[v, SEG_FULL],
                         risk_2017_26=full.loc[v, "risk"], beat_pct=full.loc[v, "beat_pct"],
                         passed=passed, beat_0050=bool(full.loc[v, "cagr"] > b0050)))
    verdict = pd.DataFrame(rows).set_index("variant")
    save(verdict.reset_index(), "verdict")
    return verdict, acc


def recommend(verdict):
    v = verdict
    rows = [
        dict(rule="X25 排除乖離 > 25%", passed=bool(v.loc["X25", "passed"] and v.loc["X20", "gain_2017_26"] > 1e-10
                                               and v.loc["X30", "gain_2017_26"] > 1e-10
                                               and v.loc["all_X25", "gain_2017_26"] > 1e-10)),
        dict(rule="P_ext 同日乖離小者先買", passed=bool(v.loc["P_ext", "passed"] and v.loc["all_P", "gain_2017_26"] > 1e-10)),
    ]
    frame = pd.DataFrame(rows)
    save(frame, "criteria")
    return frame


def check_round12(acc):
    ref = pd.read_csv(r12.OUT / "accounts.csv").set_index(["variant", "segment"])
    for mine, theirs in (("base", "T_trail15"), ("all_base", "all_T15")):
        cur = acc[acc.variant.eq(mine)].set_index("segment")
        for col in ("cagr", "mdd", "total", "sharpe"):
            np.testing.assert_allclose(cur[col].to_numpy(), ref.loc[theirs].loc[cur.index, col].to_numpy(), atol=1e-6, rtol=0)


def main(workers=4):
    OUT.mkdir(parents=True, exist_ok=True)
    bench = pd.read_csv(r12.OUT / "benchmark.csv")
    bundles = {src[0]: prepare(src) for src in pf.ACCOUNTS}
    tasks = [(key, v) for key in bundles for v in VARIANTS]
    results, annual = [], []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for rows, yr, _ in pool.map(simulate, tasks):
            results.extend(rows)
            annual.extend(yr)
    verdict, acc = summarize(pd.DataFrame(results), bench)
    check_round12(acc)
    yearly = pd.concat([pd.read_csv(r12.OUT / "annual.csv").query("variant == '0050'"), pd.DataFrame(annual)])
    save(yearly, "annual")
    excluded = []
    for key, b in bundles.items():
        for pool in ("ai9", "all"):
            tc = b["tables"][pool][0]
            excluded.append(dict(account=key, pool=pool, candidates=len(tc),
                                 **{f"over_{k}": int((tc.ext > c).sum()) for k, c in CAPS.items()}))
    save(pd.DataFrame(excluded), "excluded")
    print(verdict[["cagr_2017_26", "mdd_2017_26", "gain_2017_23", "gain_2024_26", "gain_2017_26", "risk_2017_26",
                   "beat_pct", "passed"]].round(2).to_string())
    print(recommend(verdict).to_string(index=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workers", type=int, default=4)
    main(ap.parse_args().workers)
