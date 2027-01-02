"""Within-tier ranking by the most recent pullback strength. See research/lin_round30/design.md."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import research_lin_round30 as s
import research_lin_round28 as s28
from research_lin_round28_sim import CUTOFF
from research_lin_round29_sim import book

BASE=("Layer","StrongFirst","WeakLast","DropWeak","HeldFirst")
RULES=(*BASE,*("Once"+v if v!="Layer" else "Once" for v in BASE))
METRICS=["total","cagr","mdd","sharpe","vol"]


def adjust(v,f):
    """Rank bump (+1, -1 or 0 within the same tier) and the buy mask for one rule."""
    rule=v[4:] if v.startswith("Once") else v
    pct,held=f.pct.to_numpy(),f.held.to_numpy()
    strong=np.nan_to_num(pct,nan=.5)>=.8-1e-12
    weak=np.nan_to_num(pct,nan=.5)<=.2+1e-12
    bump=np.zeros(len(f))
    keep=np.ones(len(f),bool)
    if rule=="StrongFirst":
        bump=strong*1.
    elif rule=="WeakLast":
        bump=-1.*weak
    elif rule=="DropWeak":
        keep=~weak
    elif rule=="HeldFirst":
        bump=(held==1)*1.
    elif rule not in ("Layer",""):
        raise ValueError(v)
    return bump,keep


def cases():
    return [(k,mode,slots) for k,*_ in reversed(s.r.pf.ACCOUNTS)
            for mode in (["regular","opening","exclude5"] if k==s.FULL else ["regular"])
            for slots in ([10,5,20] if k==s.FULL and mode=="regular" else [10])]


def simulate(case):
    key,mode,slots=case
    kind="opening" if mode=="opening" else "regular"
    dates,t0,t,n,variants=pd.read_pickle(s28.CACHE/f"{key}_{kind}_16.pkl")
    f=pd.read_pickle(s.CACHE/f"features_{key}_{kind}.pkl")
    assert f.index.equals(t.index)
    drops=pd.read_csv(s28.prev.sales.OUT/"excluded.csv",dtype={"stock":str}).stock if mode=="exclude5" else []
    base=2*t.tier.to_numpy()+np.vstack([np.random.default_rng(q).random(n)[t.r9_idx.to_numpy()] for q in range(s.r.N)])
    listed=~t.stock.isin(drops).to_numpy()
    detailed=mode=="regular" and slots==10
    segs=[(seg,a,end) for seg,k,a,end in s.r.pf.SEGMENTS if k==key and (detailed or seg==s.FULL)]
    if detailed and key==s.FULL:
        segs.append(CUTOFF)
    frames,years,fills={},[],{}
    out=[]
    for v in RULES:
        bump,keep=adjust(v,f)
        paths=variants["Once" if v.startswith("Once") else "Layer"]
        eq,filled,marked,_,_=book(t,paths,base+bump,t0,len(dates),slots,listed&keep)
        fills[v]=filled
        for seg,a,end in segs:
            lo,hi=dates.searchsorted(pd.to_datetime([a,end]))
            mask=t.entry.between(lo,hi-1).to_numpy()
            y=pd.DataFrame([s.r.pf.seg_metrics(row,dates,a,end) for row in eq])
            ref=fills["Once" if v.startswith("Once") else "Layer"]
            out.append(y.assign(mode=mode,slots=slots,variant=v,segment=seg,seed=np.arange(len(eq)),
                                entries=filled[:,mask].sum(axis=1),
                                changed=(filled[:,mask]!=ref[:,mask]).sum(axis=1),
                                exposure=(marked[:,lo:hi]/eq[:,lo:hi]).mean(axis=1)*100))
        if detailed:
            for year in np.unique(dates[t0:].year):
                ix=np.flatnonzero(dates.year==year)
                a=max(t0,ix[0])
                years.append(pd.DataFrame(dict(key=key,variant=v,year=year,seed=np.arange(len(eq)),
                                               annual=100*(eq[:,ix[-1]]/eq[:,a-1]-1))))
    print(*case,flush=True)
    return pd.concat(out,ignore_index=True),pd.concat(years,ignore_index=True) if years else None


def verify(data):
    old=pd.read_csv(s28.OUT/"seeds.csv")
    old=old[old.variant.isin(["Layer","Once"])&old["mode"].isin(["regular","opening","exclude5"])]
    keys=["mode","slots","segment","variant","seed"]
    ref=old.set_index(keys)[METRICS].sort_index()
    got=data.set_index(keys).loc[ref.index,METRICS]
    pd.testing.assert_frame_equal(ref,got,rtol=0,atol=1e-9,check_exact=False)
    return len(ref)


def run():
    with ProcessPoolExecutor(max_workers=4) as pool:
        parts=list(pool.map(simulate,cases()))
    data=pd.concat([a for a,_ in parts],ignore_index=True)
    print("reproduced",verify(data),"round 28 seed rows",flush=True)
    s.save(data,"seeds")
    s.save(pd.concat([b for _,b in parts if b is not None],ignore_index=True),"annual_seeds")


if __name__=="__main__":
    run()
