"""Candlestick entries and exits in the round 27 account. See research/lin_round31/design.md."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import research_lin_round31 as s
from research_lin_round28_sim import CUTOFF
from research_lin_round29_sim import book

BASE=("Layer","AddR3B","ExitBear","ExitBear10","MarketBear")
RULES=(*BASE,*("Once"+v if v!="Layer" else "Once" for v in BASE))
METRICS=["total","cagr","mdd","sharpe","vol"]


def cases():
    return [(k,mode,slots) for k,*_ in reversed(s.r.pf.ACCOUNTS)
            for mode in (["regular","opening","exclude5"] if k==s.FULL else ["regular"])
            for slots in ([10,5,20] if k==s.FULL and mode=="regular" else [10])]


def book_inputs(v,t,variants,inp,base_ranks,listed,n_seeds,columns):
    """Trade table, paths, ranks and buy mask for one rule."""
    base="Once" if v.startswith("Once") else "Layer"
    rule=v[4:] if v.startswith("Once") else v
    rule=rule or "Layer"
    j=columns.get_indexer(t.stock)
    table=pd.DataFrame(dict(j=j,entry=t.entry.to_numpy()))
    if rule in ("ExitBear","ExitBear10","MarketBear"):
        return table,inp[(base,rule)][0],base_ranks,listed
    paths=variants[base]
    if rule=="Layer":
        return table,paths,base_ranks,listed
    extra,more=inp["extra"]
    both=pd.concat([table,pd.DataFrame(dict(j=extra.j.to_numpy(),entry=extra.entry.to_numpy()))],ignore_index=True)
    noise=np.vstack([np.random.default_rng(2000+q).random(len(extra)) for q in range(n_seeds)])
    ranks=np.hstack([base_ranks,-2+noise])
    keep=np.r_[listed,inp["extra_keep"]]
    return both,list(paths)+list(more),ranks,keep


def simulate(case):
    key,mode,slots=case
    kind="opening" if mode=="opening" else "regular"
    dates,t0,t,n,variants=pd.read_pickle(s.s28.CACHE/f"{key}_{kind}_16.pkl")
    inp=pd.read_pickle(s.CACHE/f"inputs_{key}_{kind}.pkl")
    columns=pd.read_pickle(s.CACHE/f"columns_{key}.pkl")
    drops=pd.read_csv(s.s27.sales.OUT/"excluded.csv",dtype={"stock":str}).stock if mode=="exclude5" else []
    base=2*t.tier.to_numpy()+np.vstack([np.random.default_rng(q).random(n)[t.r9_idx.to_numpy()] for q in range(s.r.N)])
    listed=~t.stock.isin(drops).to_numpy()
    inp["extra_keep"]=~inp["extra"][0].stock.isin(drops).to_numpy()
    detailed=mode=="regular" and slots==10
    segs=[(seg,a,end) for seg,k,a,end in s.r.pf.SEGMENTS if k==key and (detailed or seg==s.FULL)]
    if detailed and key==s.FULL:
        segs.append(CUTOFF)
    out,years=[],[]
    for v in RULES:
        table,paths,ranks,keep=book_inputs(v,t,variants,inp,base,listed,s.r.N,columns)
        eq,filled,marked,_,_=book(table,paths,ranks,t0,len(dates),slots,keep)
        extra=filled[:,len(t):].sum(axis=1)
        for seg,a,end in segs:
            lo,hi=dates.searchsorted(pd.to_datetime([a,end]))
            mask=table.entry.between(lo,hi-1).to_numpy()
            y=pd.DataFrame([s.r.pf.seg_metrics(row,dates,a,end) for row in eq])
            out.append(y.assign(mode=mode,slots=slots,variant=v,segment=seg,seed=np.arange(len(eq)),
                                entries=filled[:,mask].sum(axis=1),extra=filled[:,len(t):][:,mask[len(t):]].sum(axis=1),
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
    old=pd.read_csv(s.s28.OUT/"seeds.csv")
    old=old[old.variant.isin(["Layer","Once"])&old["mode"].isin(["regular","opening","exclude5"])]
    keys=["mode","slots","segment","variant","seed"]
    ref=old.set_index(keys)[METRICS].sort_index()
    got=data.set_index(keys).loc[ref.index,METRICS]
    pd.testing.assert_frame_equal(ref,got,rtol=0,atol=1e-9,check_exact=False)
    return len(ref)


def run():
    for key,label,*_ in s.r.pf.ACCOUNTS:
        b,_=s.r.pf.data.load(label)
        pd.to_pickle(b.c.columns,s.CACHE/f"columns_{key}.pkl")
    with ProcessPoolExecutor(max_workers=4) as pool:
        parts=list(pool.map(simulate,cases()))
    data=pd.concat([a for a,_ in parts],ignore_index=True)
    print("reproduced",verify(data),"round 28 seed rows",flush=True)
    s.save(data,"seeds")
    s.save(pd.concat([b for _,b in parts if b is not None],ignore_index=True),"annual_seeds")


if __name__=="__main__":
    run()
