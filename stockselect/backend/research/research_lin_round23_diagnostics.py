"""Post hoc diagnostics, separate from the registered verdict."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import research_lin_round23 as s

EXTRA = ("Layer","DropHot","Random","Late2.5","Late3","Late3.5","Late4")


def matched_subset(days,tier,keep,seed):
    group = days*3 + tier.astype(int)
    ix = s.r.placebo(group,keep,seed)
    assert np.array_equal(np.sort(group[ix]),np.sort(group[keep]))
    return ix


def replay(task):
    key,v=task
    dates,t0,t,p,n = s.r22.prev.load(key,"tech","regular")
    x = pd.read_pickle(s.CACHE / f"{key}_regular.pkl")
    assert x[["stock","i","r9_idx"]].equals(t[["stock","i","r9_idx"]])
    tier = x.tier.to_numpy()
    rank = 2*tier
    ix = np.arange(len(t))
    keep = ~x.hot.eq(1).to_numpy()
    if v=="DropHot":
        ix = np.flatnonzero(keep)
    if v.startswith("Late"):
        rank -= x.vol_ratio.ge(float(v[4:])).to_numpy()
    rid = t.r9_idx.to_numpy()
    entry,close,end = (t[c].to_numpy() for c in ("entry","closed","exit"))
    y = x.net120.to_numpy()
    loss = x.net20_path.to_numpy()<=-.1
    ret = t.ret.to_numpy()
    spans = [(seg,*dates.searchsorted(pd.to_datetime([a,z])),a,z)
             for seg,k,a,z in s.r.pf.SEGMENTS if k==key]
    rows=[]
    for seed in range(s.r.N):
        if v=="Random":
            ix = matched_subset(x.i.to_numpy(),tier,keep,seed)
        sub = t.iloc[ix].reset_index(drop=True)
        sub["prio"] = rank[ix]+np.random.default_rng(seed).random(n)[rid[ix]]
        eq,fills = s.r.pf.run_account(sub,[p[k] for k in ix],len(dates),10,np.random.default_rng(seed),
                                      "rank",("E2",),t0=t0)
        held = np.zeros(len(dates))
        for ci,_,amt in fills:
            k=ix[ci]
            e,z = entry[k],end[k]+int(not close[k])
            held[e:z] += amt * p[k][:z-e]
        assert abs(eq[-1]-1-sum(a*ret[ix[k]] for k,_,a in fills))<s.EPS
        ids = ix[[k for k,_,_ in fills]]
        for seg,lo,hi,a,z in spans:
            used = ids[(entry[ids]>=lo)&(entry[ids]<hi)]
            clean = used[np.isfinite(y[used])]
            rows.append(dict(segment=seg,variant=v,seed=seed,entries=len(used),eligible=len(clean),
                             exposure=100*np.mean(held[lo:hi]/eq[lo:hi]),loss20=loss[clean].sum(),
                             win50=(y[clean]>=.50).sum(),win100=(y[clean]>=1).sum(),
                             **s.r.pf.seg_metrics(eq,dates,a,z)))
    return pd.DataFrame(rows)


def run():
    with ProcessPoolExecutor(6) as pool:
        data = pd.concat(pool.map(replay,[(k,v) for k,*_ in reversed(s.r.pf.ACCOUNTS) for v in EXTRA]),
                         ignore_index=True)
    old = pd.read_csv(s.OUT/"seeds.csv")
    rows=[]
    for seg,d in data.groupby("segment"):
        groups = {v:z.set_index("seed").sort_index() for v,z in d.groupby("variant")}
        for v,x in groups.items():
            if v in ("Layer","DropHot","Late3"):
                rule = "LateBurst" if v=="Late3" else v
                check = old[(old.variant==rule)&(old.segment==seg)&(old["mode"]=="regular")].sort_values("seed")
                np.testing.assert_allclose(x.cagr,check.cagr,rtol=0,atol=s.EPS)
            row = dict(segment=seg,variant=v,**x.median(numeric_only=True).to_dict())
            for b in ("Layer","Random"):
                gap = s.paired(x.cagr,groups[b].cagr)
                row["gain_"+b] = gap.median()
                row["beat_"+b] = 100*(gap>0).mean()
            rows.append(row)
    s.save(pd.DataFrame(rows),"diagnostics")


if __name__=="__main__":
    run()
