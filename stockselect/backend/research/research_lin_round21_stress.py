"""Post hoc stress tests. These do not change the predeclared verdict."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

import research_lin_round21 as s

RULES = ("Q", "F3", "only_H24")


def replay(task):
    rule, remove = task
    dates, t0, table, legs, size = s.load(s.FULL, "tech", "regular")
    idx, rank = s.select(table, rule)
    valid = ~table.stock.iloc[idx].isin(remove).to_numpy()
    idx = idx[valid]
    sub = table.iloc[idx].reset_index(drop=True)
    paths = [legs[k] for k in idx]
    years = np.unique(dates[t0:].year)
    bounds = dates.searchsorted(pd.to_datetime([str(y) for y in [*years, years[-1] + 1]])) - 1
    span = np.diff(dates[bounds].to_numpy()) / np.timedelta64(1, "D") / 365.25
    log = []
    for seed in range(s.r.N):
        sub["prio"] = rank[valid] + np.random.default_rng(seed).random(size)[sub.r9_idx.to_numpy()]
        eq, fills = s.r.pf.run_account(sub, paths, len(dates), 10, np.random.default_rng(seed),
                                        "rank", ("E2",), t0=t0)
        ret = sub.ret.to_numpy()
        assert abs(eq[-1] - 1 - sum(ret[j]*a for j, _, a in fills)) < 1e-9
        log.append(np.diff(np.log(eq[bounds])))
    return years, span, np.array(log)


def stress():
    _, _, q, *_ = s.load(s.FULL, "tech", "regular")
    best = q[q.closed].groupby("stock").ret.max().nlargest(5)
    s.save(best.rename("best_closed_net").reset_index(), "excluded")
    tasks = [(rule, drop) for drop in [(), tuple(best.index)] for rule in RULES]
    with ProcessPoolExecutor(6) as pool:
        sims = list(pool.map(replay, tasks))
    ref = pd.read_csv(s.OUT / "seeds.csv")
    ref = ref[(ref.segment == s.FULL) & (ref.pool == "tech") & (ref["mode"] == "regular")]
    years, span = sims[0][:2]
    rows, annual = [], []
    for start, label in [(0, "base"), (3, "exclude5")]:
        logs = {rule: sims[start + j][2] for j, rule in enumerate(RULES)}
        for rule in RULES:
            if not start:
                np.testing.assert_allclose(100*np.expm1(logs[rule].sum(axis=1) / span.sum()),
                                           ref[ref.variant == rule].sort_values("seed").cagr, rtol=0, atol=1e-7)
                pct = 100 * np.expm1(logs[rule])
                for y, x, diff in zip(years, np.median(pct, axis=0),
                                      np.median(pct - 100*np.expm1(logs["Q"]), axis=0)):
                    annual.append(dict(variant=rule, year=y, total=x, paired=diff))
        for omit in ([None] if start else [None, *years]):
            k = np.ones(len(years), dtype=bool) if omit is None else years != omit
            a = {v: 100 * np.expm1(m[:, k].sum(axis=1) / span[k].sum()) for v, m in logs.items()}
            for v in RULES[1:]:
                delta = a[v] - a["Q"]
                rows.append(dict(variant=v, scenario=label if omit is None else f"omit_{omit}",
                                 base=np.median(a["Q"]), cagr=np.median(a[v]), gain=np.median(delta),
                                 beat=100*(delta > 0).mean()))
    s.save(pd.DataFrame(rows), "stress")
    s.save(pd.DataFrame(annual), "annual")


def cross():
    data = s.episodes()
    x = data[(data.pool == "tech") & data.net120.notna()].dropna(subset=["H24", "F3"])
    rows = []
    for seg in (*s.PERIODS, "2012-26"):
        a = x if seg == "2012-26" else x[x.segment == seg]
        for (h, f), g in a.groupby(["H24", "F3"]):
            y = g.net120
            z = g[g.first120].net120
            rows.append(dict(segment=seg, H24=int(h), F3=int(f), n=len(g), stocks=g.stock.nunique(),
                             n50=int((y>=.5).sum()), n100=int((y>=1).sum()), hit50=100*(y>=.5).mean(),
                             hit100=100*(y>=1).mean(), mean=100*y.mean(), first_n=len(z),
                             first_hit50=100*(z>=.5).mean()))
    s.save(pd.DataFrame(rows), "joint")


if __name__ == "__main__":
    cross()
    stress()
