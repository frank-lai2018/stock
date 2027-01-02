"""Replay re-ranked opportunities with the original portfolio timing and new exits."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import research_lin_round27 as s


def book(t,paths,ranks,t0,days,slots,keep):
    n=len(ranks)
    seeds=np.arange(n)
    by_day=defaultdict(list)
    j=t.j.to_numpy()
    b=t.entry.to_numpy()
    z=b+np.array([len(y) for y in paths])-1
    assert z.max()<days and t0>0
    for k in np.flatnonzero(keep):
        by_day[b[k]].append(k)
    release=np.zeros((n,days+1))
    marked=np.zeros((n,days))
    equity=np.ones_like(marked)
    amount=np.zeros((n,len(t)))
    free=np.zeros((n,days+1),int)
    held=np.zeros(n,int)
    until=np.full((n,j.max()+1),-1,int)
    cash=np.ones(n)
    for d in range(t0,days):
        cash+=release[:,d]
        held-=free[:,d]
        if d in by_day:
            ids=np.array(by_day[d])
            order=ids[np.argsort(-ranks[:,ids],axis=1)]
            target=equity[:,d-1]/slots
            for k in order.T:
                ok=(held<slots)&(until[seeds,j[k]]<d)&(cash>=target*s.r.pf.MIN_FILL)
                who=seeds[ok]
                pick=k[ok]
                alloc=np.minimum(target[ok],cash[ok])
                cash[who]-=alloc
                held[who]+=1
                until[who,j[pick]]=z[pick]
                free[who,z[pick]+1]+=1
                amount[who,pick]=alloc
            for k in ids:
                who=np.flatnonzero(amount[:,k]>0)
                if len(who):
                    alloc=amount[who,k]
                    marked[who,d:z[k]+1]+=alloc[:,None]*paths[k]
                    release[who,z[k]+1]+=alloc*paths[k][-1]
            assert cash.min()>=-1e-10 and held.max()<=slots
        equity[:,d]=cash+marked[:,d]
    ret=np.array([y[-1]-1 for y in paths])
    np.testing.assert_allclose(equity[:,-1],1+amount@ret,atol=1e-9,rtol=0)
    return equity,amount>0,marked,ret


def cases():
    return [(k,mode,slots) for k,*_ in reversed(s.r.pf.ACCOUNTS)
            for mode in (["regular","opening","exclude5"] if k==s.FULL else ["regular"])
            for slots in ([10,5,20] if k==s.FULL and mode=="regular" else [10])]


def simulate(case):
    key,mode,slots=case
    kind="opening" if mode=="opening" else "regular"
    dates,t0,t,paths,n,alts=pd.read_pickle(s.CACHE/f"{key}_{kind}.pkl")
    drops=pd.read_csv(s.sales.OUT/"excluded.csv",dtype={"stock":str}).stock if mode=="exclude5" else []
    ranks=2*t.tier.to_numpy()+np.vstack([np.random.default_rng(q).random(n)[t.r9_idx.to_numpy()] for q in range(s.r.N)])
    keep=~t.stock.isin(drops).to_numpy()
    spans=[(seg,a,end) for seg,k,a,end in s.r.pf.SEGMENTS if k==key and
           ((mode=="regular" and slots==10) or seg==s.FULL)]
    frames=[]
    for v in s.RULES:
        legs=s.adapt(paths,alts,v)
        eq,fills,marked,ret=book(t,legs,ranks,t0,len(dates),slots,keep)
        for seg,a,end in spans:
            lo,hi=dates.searchsorted(pd.to_datetime([a,end]))
            mask=t.entry.between(lo,hi-1).to_numpy()
            y=pd.DataFrame([s.r.pf.seg_metrics(row,dates,a,end) for row in eq])
            frames.append(y.assign(mode=mode,slots=slots,variant=v,segment=seg,seed=np.arange(len(eq)),
                                   entries=fills[:,mask].sum(axis=1),
                                   exposure=(marked[:,lo:hi]/eq[:,lo:hi]).mean(axis=1)*100))
        if slots==10 and mode=="regular":
            np.savez_compressed(s.CACHE/f"{key}_{v}.npz",fills=fills,ret=ret)
    print(key,mode,slots,flush=True)
    return pd.concat(frames,ignore_index=True)


def verify(data):
    prior=pd.read_csv(s.prev.OUT/"seeds.csv")
    def take(df):
        keys=["slots","segment","seed","mode"]
        return df[df.variant=="Layer"].set_index(keys)[["total","cagr","mdd","sharpe","vol"]].sort_index()
    pd.testing.assert_frame_equal(take(prior),take(data),rtol=0,atol=1e-9,check_exact=False)


def run():
    with ProcessPoolExecutor(max_workers=4) as pool:
        data=pd.concat(pool.map(simulate,cases()),ignore_index=True)
    verify(data)
    s.save(data,"seeds")


if __name__=="__main__":
    run()
