"""Exploratory year omissions on unchanged Round 20 holdings. Does not change decision gates."""
import numpy as np
import pandas as pd

import research_lin_round20 as r


def yearly(pool, rule):
    dates, t0, t, paths, length = pd.read_pickle(r.CACHE / f"{r.FULL}_{pool}_regular.pkl")
    idx, rank = r.select(t, rule)
    sub = t.iloc[idx].reset_index(drop=True)
    legs = [paths[k] for k in idx]
    years = np.unique(dates[t0:].year)
    end = dates.searchsorted(pd.to_datetime([str(y) for y in [*years, years[-1] + 1]])) - 1
    duration = np.diff(dates[end].to_numpy()) / np.timedelta64(1, "D") / 365.25
    returns = []
    for seed in range(r.N):
        sub["prio"] = rank[idx] + np.random.default_rng(seed).random(length)[sub.r9_idx.to_numpy()]
        eq, _ = r.pf.run_account(sub, legs, len(dates), 10, np.random.default_rng(seed), "rank", ("E2",), t0=t0)
        returns.append(np.diff(np.log(eq[end])))
    return years, duration, np.array(returns)


def run():
    rows = []
    ref = pd.read_csv(r.OUT / "seeds.csv")
    for pool in r.POOLS:
        logs = {}
        for v in ("B", "Q"):
            years, span, logs[v] = yearly(pool, v)
            ref_v = ref[(ref.segment == r.FULL) & (ref.pool == pool) & (ref.variant == v)].sort_values("seed")
            np.testing.assert_allclose(100 * np.expm1(logs[v].sum(axis=1) / span.sum()),
                                       ref_v.cagr, rtol=0, atol=1e-7)
        for y in years:
            k = years != y
            b, q = [100 * np.expm1(logs[v][:, k].sum(axis=1) / span[k].sum()) for v in ("B", "Q")]
            rows.append(dict(pool=pool, omit=y, gain=np.median(q - b), beat=100 * (q > b).mean()))
    r.save(pd.DataFrame(rows), "omit_year")


if __name__ == "__main__":
    run()
