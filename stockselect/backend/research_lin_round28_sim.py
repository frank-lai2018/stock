"""Replay round 28 exits with the unchanged round 27 allocation engine."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import research_lin_round28 as s
from research_lin_round27_sim import book

CALENDAR=dict(regular=16,opening=16,exclude5=16,delay21=21,delay1=1)
CUTOFF=("through2025","2017-01-01","2026-01-01")
METRICS=["total","cagr","mdd","sharpe","vol"]


def cases():
    return [(k,mode,slots) for k,*_ in reversed(s.r.pf.ACCOUNTS)
            for mode in (list(CALENDAR) if k==s.FULL else ["regular"])
            for slots in ([10,5,20] if k==s.FULL and mode=="regular" else [10])]


def load(key,mode):
    kind="opening" if mode=="opening" else "regular"
    return pd.read_pickle(s.CACHE/f"{key}_{kind}_{CALENDAR[mode]}.pkl")


def spans(key,mode,slots):
    detailed=mode=="regular" and slots==10
    out=[(seg,a,end) for seg,k,a,end in s.r.pf.SEGMENTS if k==key and (detailed or seg==s.FULL)]
    return out+([CUTOFF] if detailed and key==s.FULL else [])


def simulate(case):
    key,mode,slots=case
    dates,t0,t,n,variants=load(key,mode)
    drops=pd.read_csv(s.prev.sales.OUT/"excluded.csv",dtype={"stock":str}).stock if mode=="exclude5" else []
    ranks=2*t.tier.to_numpy()+np.vstack([np.random.default_rng(q).random(n)[t.r9_idx.to_numpy()] for q in range(s.r.N)])
    keep=~t.stock.isin(drops).to_numpy()
    detailed=mode=="regular" and slots==10
    frames,years=[],[]
    for v in s.RULES:
        eq,fills,marked,ret=book(t,variants[v],ranks,t0,len(dates),slots,keep)
        for seg,a,end in spans(key,mode,slots):
            lo,hi=dates.searchsorted(pd.to_datetime([a,end]))
            mask=t.entry.between(lo,hi-1).to_numpy()
            y=pd.DataFrame([s.r.pf.seg_metrics(row,dates,a,end) for row in eq])
            frames.append(y.assign(mode=mode,slots=slots,variant=v,segment=seg,seed=np.arange(len(eq)),
                                   entries=fills[:,mask].sum(axis=1),
                                   exposure=(marked[:,lo:hi]/eq[:,lo:hi]).mean(axis=1)*100))
        if detailed:
            for year in np.unique(dates[t0:].year):
                ix=np.flatnonzero(dates.year==year)
                a=max(t0,ix[0])
                years.append(pd.DataFrame(dict(key=key,variant=v,year=year,seed=np.arange(len(eq)),
                                               annual=100*(eq[:,ix[-1]]/eq[:,a-1]-1))))
            np.savez_compressed(s.CACHE/f"fills_{key}_{v}.npz",fills=fills,ret=ret)
    print(*case,flush=True)
    return pd.concat(frames,ignore_index=True),pd.concat(years,ignore_index=True) if years else None


def expected():
    """Round 27 Layer, Wide10 and RevenueSplit10 (= Once) seed metrics."""
    out=s.prev.OUT
    old=pd.read_csv(out/"seeds.csv")
    extra=pd.read_csv(out/"extra_seeds.csv")
    cut=pd.read_csv(out/"through2025_seeds.csv").assign(mode="regular",slots=10,segment=CUTOFF[0])
    ref=pd.concat([old[old.variant.isin(["Layer","Wide10"])],extra[extra.variant=="RevenueSplit10"],
                   cut[cut.variant.isin(["Layer","Wide10","RevenueSplit10"])]],ignore_index=True)
    ref["variant"]=ref.variant.replace({"RevenueSplit10":"Once"})
    main=ref[(ref["mode"]=="regular")&(ref.slots==10)&(ref.segment==s.FULL)]
    delayed=[main.assign(mode=m) for m in ("delay21","delay1")]
    return pd.concat([ref,*delayed],ignore_index=True)


def verify(data):
    keys=["mode","slots","segment","variant","seed"]
    ref=expected().set_index(keys)[METRICS].sort_index()
    got=data.set_index(keys).loc[ref.index,METRICS]
    pd.testing.assert_frame_equal(ref,got,rtol=0,atol=1e-9,check_exact=False)
    return len(ref)


def run():
    with ProcessPoolExecutor(max_workers=4) as pool:
        parts=list(pool.map(simulate,cases()))
    data=pd.concat([a for a,_ in parts],ignore_index=True)
    print("reproduced",verify(data),"round 27 seed rows",flush=True)
    s.save(data,"seeds")
    s.save(pd.concat([b for _,b in parts if b is not None],ignore_index=True),"annual_seeds")


if __name__=="__main__":
    run()
