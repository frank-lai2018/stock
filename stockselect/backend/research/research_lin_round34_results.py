"""Summaries with matched signal dates, fixed denominators and paired account seeds."""
import numpy as np
import pandas as pd
import research_lin_round34 as s


def interval(d):
    a = d.groupby(d.index.str[:4]).agg(["sum","size"]).to_numpy()
    if len(a) < 2:
        return np.nan,np.nan
    pick = np.random.default_rng(34).integers(0,len(a),(5000,len(a)))
    total = a[pick].sum(axis=1)
    return np.percentile(total[:,0]/total[:,1],[2.5,97.5])


def windows(e):
    for p in s.P:
        yield p, e[e.period == p]
    yield "all", e


def contrasts(e):
    rows, comparisons = [], []
    for test in s.TESTS:
        base = e[e.down] if test in ("red","body") else e
        for p, x in windows(base):
            for col in ("signal","delta","net120","swing"):
                valid = x.dropna(subset=[col])
                a,b = (valid[valid[test]==flag].groupby("day")[col] for flag in (True,False))
                pair = pd.concat([a.mean().rename("yes"), b.mean().rename("no")],axis=1).dropna()
                d = pair.yes - pair.no
                if p == "all":
                    comparisons.append(pair.assign(test=test,metric=col,diff=d).reset_index())
                lo,hi = interval(d)
                rows.append(dict(test=test,period=p,metric=col, n=int(a.size().sum()),other_n=int(b.size().sum()),
                                 days=a.ngroups,other_days=b.ngroups, mean=a.mean().mean(),other=b.mean().mean(),
                                 paired_days=len(d), years=d.index.str[:4].nunique() if len(d) else 0,
                                 paired_mean=pair.yes.mean(),paired_other=pair.no.mean(),diff=d.mean(),low=lo,high=hi))
    return pd.DataFrame(rows),pd.concat(comparisons,ignore_index=True)


def waits(e):
    rows = []
    for pool in s.POOLS:
        for p,x in windows(e[e[pool] & e.gain.notna()]):
            filled = x[x.bought.eq(True)]
            day = x.groupby("day")[["immediate","waited","gain"]].mean()
            lo,hi = interval(day.gain)
            row = dict(pool=pool,period=p,n=len(x),days=len(day),triggers=x.wait_status.eq("break").sum(),
                       broken=x.wait_status.eq("broken").sum(), timeout=x.wait_status.eq("timeout").sum(),
                       missing=x.wait_status.eq("missing").sum(), bought=len(filled),
                       unfilled=x.wait_status.eq("break").sum()-len(filled),
                       immediate=x.immediate.mean(),waited=x.waited.mean(), gain=x.gain.mean(),
                       day_gain=day.gain.mean(),low=lo,high=hi, direct_if_filled=filled.immediate.mean(),
                       wait_if_filled=filled.waited.mean(), direct_if_missed=x[x.bought.eq(False)].immediate.mean())
            rows.append(row)
    return pd.DataFrame(rows)


def account_stats(seeds):
    stats = []
    for seg, x in seeds.groupby("segment"):
        frames = {v:g.set_index("seed").sort_index() for v,g in x.groupby("variant")}
        for v, frame in frames.items():
            assert frame.index.tolist() == list(range(s.N))
            paired = frame.cagr - frames["E2"].cagr
            risk = frame.mdd - frames["E2"].mdd
            direct = frame.cagr - frames[v.split("_")[0]].cagr
            stats.append(dict(segment=seg, variant=v, **frame[["cagr","mdd","e1","e2","displaced"]].median(),
                              gain=paired.median(), risk=risk.median(), win=100*(paired>s.EPS).mean(),
                              direct_gain=direct.median(), direct_win=100*(direct>s.EPS).mean()))
    out = pd.DataFrame(stats)
    verdict = []
    for v in s.VARIANTS[1:]:
        by = out[out.variant==v].set_index("segment")
        full = by.loc[s.FULL]
        gates = dict(positive=full.gain>s.EPS,win75=full.win>=75,risk_ok=full.risk>=-s.EPS,
                     periods_ok=by.loc[s.P,"gain"].min()>=-s.EPS,
                     better_direct=not v.endswith("_wait") or full.direct_gain>s.EPS)
        verdict.append(dict(variant=v,**gates,passed=all(gates.values())))
    return out,pd.DataFrame(verdict)


def run():
    e = s.read("events")
    tests, days = contrasts(e)
    accounts, verdict = account_stats(s.read("seeds"))
    for name,df in [("comparisons",tests),("matched_days",days),("waiting",waits(e)),
                    ("accounts",accounts),("verdict",verdict)]:
        s.save(df,name)


if __name__ == "__main__":
    run()
