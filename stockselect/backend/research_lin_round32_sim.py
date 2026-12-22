"""Combined candidate accounts: exit x ranking x market base. See research/lin_round32/design.md."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import research_lin_round32 as s
from research_lin_round29_sim import book,Overlay

s27=s.prev.s27
R23=s.prev.CACHE.parent/"lin_round23"
EXITS=("Layer","Wide10","Wide30","Once")
RANKS=("Tier","Burst")
BASES=("None","Panic")
METRICS=["total","cagr","mdd","sharpe","vol"]


def label(e,k,o):
    return e+("+Burst" if k=="Burst" else "")+("+Panic" if o=="Panic" else "")


COMBOS=[(e,k,o) for e in EXITS for k in RANKS for o in BASES]
RULES=tuple(label(*c) for c in COMBOS)


def cases():
    return [(k,mode,slots) for k,*_ in reversed(s.r.pf.ACCOUNTS)
            for mode in (["regular","opening","exclude5"] if k==s.FULL else ["regular"])
            for slots in ([10,5,20] if k==s.FULL and mode=="regular" else [10])]


def exit_paths(key,kind,variants):
    _,_,t27,paths,_,alts=pd.read_pickle(s27.CACHE/f"{key}_{kind}.pkl")
    out=dict(Layer=variants["Layer"],Wide10=variants["Wide10"],Once=variants["Once"],
             Wide30=s27.adapt(paths,alts,"Wide30"))
    for a,b in zip(paths,variants["Layer"]):
        assert len(a)==len(b) and np.allclose(a,b,atol=1e-12,rtol=0)
    return out


def simulate(case):
    key,mode,slots=case
    kind="opening" if mode=="opening" else "regular"
    dates,t0,t,n,variants=pd.read_pickle(s.s28.CACHE/f"{key}_{kind}_16.pkl")
    t23=pd.read_pickle(R23/f"{key}_{kind}.pkl")
    assert t23[["stock","i","r9_idx"]].reset_index(drop=True).equals(t[["stock","i","r9_idx"]].reset_index(drop=True))
    burst=t23.burst.eq(1).to_numpy()
    inp=pd.read_pickle(s.r29.CACHE/f"inputs_{key}_{kind}.pkl")
    entry=s.r29.entry_days(inp["flags"]["PANIC"],inp["buy"])
    exits=exit_paths(key,kind,variants)
    drops=pd.read_csv(s27.sales.OUT/"excluded.csv",dtype={"stock":str}).stock if mode=="exclude5" else []
    base=2*t.tier.to_numpy()+np.vstack([np.random.default_rng(q).random(n)[t.r9_idx.to_numpy()] for q in range(s.r.N)])
    keep=~t.stock.isin(drops).to_numpy()
    detailed=mode=="regular" and slots==10
    segs=[(seg,a,end) for seg,k,a,end in s.r.pf.SEGMENTS if k==key and (detailed or seg==s.FULL)]
    if detailed and key==s.FULL:
        segs.append(s.CUTOFF)
    out,years=[],[]
    for e,k,o in COMBOS:
        ranks=base-(1.*burst if k=="Burst" else 0.)
        overlay=Overlay(entry,inp["op"],inp["cl"],inp["sell"],hold=120) if o=="Panic" else None
        eq,filled,marked,extra,log=book(t,exits[e],ranks,t0,len(dates),slots,keep,overlay)
        v=label(e,k,o)
        for seg,a,end in segs:
            lo,hi=dates.searchsorted(pd.to_datetime([a,end]))
            mask=t.entry.between(lo,hi-1).to_numpy()
            y=pd.DataFrame([s.r.pf.seg_metrics(row,dates,a,end) for row in eq])
            out.append(y.assign(mode=mode,slots=slots,variant=v,segment=seg,seed=np.arange(len(eq)),
                                entries=filled[:,mask].sum(axis=1),
                                exposure=((marked+extra)[:,lo:hi]/eq[:,lo:hi]).mean(axis=1)*100))
        if detailed:
            for year in np.unique(dates[t0:].year):
                ix=np.flatnonzero(dates.year==year)
                a=max(t0,ix[0])
                years.append(pd.DataFrame(dict(key=key,variant=v,year=year,seed=np.arange(len(eq)),
                                               annual=100*(eq[:,ix[-1]]/eq[:,a-1]-1))))
    print(*case,flush=True)
    return pd.concat(out,ignore_index=True),pd.concat(years,ignore_index=True) if years else None


def reference():
    """Earlier-round seed metrics that single components must reproduce."""
    keys=["mode","slots","segment","variant","seed"]
    r28=pd.read_csv(s.s28.OUT/"seeds.csv")
    r28=r28[r28.variant.isin(["Layer","Wide10","Once"])&r28["mode"].isin(["regular","opening","exclude5"])]
    r29=pd.read_csv(s.r29.OUT/"seeds.csv")
    r29=r29[r29.variant=="Panic120"].assign(variant="Layer+Panic")
    r27=pd.read_csv(s27.OUT/"seeds.csv")
    r27=r27[r27.variant=="Wide30"]
    r23=pd.read_csv(s.prev.OUT.parent/"lin_round23"/"seeds.csv")
    r23=r23[r23.variant=="LateBurst"].assign(variant="Layer+Burst",slots=10)
    return pd.concat([r28,r29,r27,r23],ignore_index=True).set_index(keys)[METRICS].sort_index()


def verify(data):
    ref=reference()
    got=data.set_index(["mode","slots","segment","variant","seed"]).loc[ref.index,METRICS]
    pd.testing.assert_frame_equal(ref,got,rtol=0,atol=1e-9,check_exact=False)
    return ref.reset_index().groupby("variant").size().to_dict()


def run():
    with ProcessPoolExecutor(max_workers=4) as pool:
        parts=list(pool.map(simulate,cases()))
    data=pd.concat([a for a,_ in parts],ignore_index=True)
    print("reproduced",verify(data),flush=True)
    s.save(data,"seeds")
    s.save(pd.concat([b for _,b in parts if b is not None],ignore_index=True),"annual_seeds")


if __name__=="__main__":
    run()
