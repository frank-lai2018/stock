"""Round 27 allocation engine plus a cash-funded 0050 base position. See research/lin_round29/design.md."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import research_lin_round29 as s
import research_lin_round28 as s28
from research_lin_round28_sim import CUTOFF

SIGNAL=dict(Panic="PANIC",L100="L100",Streak="STK",Delever="DLV",Confirm="CONFIRM",Dip="DIP",
            Panic20="PANIC",Panic120="PANIC",PanicClose="PANIC",OncePanic="PANIC")
HOLD=dict(Panic20=20,Panic120=120)
RULES=("Layer","Panic","L100","Streak","Delever","Confirm","Dip","Random","Panic20","Panic120","PanicClose",
       "HoldPanic","Once","OncePanic")
COUNTS={"2012-16":9,"2017-23":8,"2024-26":5}
METRICS=["total","cagr","mdd","sharpe","vol"]


class Overlay:
    def __init__(self,entry,op,cl,sell,hold=60,close=False,size=.20,floor=.10):
        self.entry,self.op,self.cl,self.sell=entry,op,cl,sell
        self.hold,self.close,self.size,self.floor=hold,close,size,floor
        self.cache={}

    def path(self,d):
        """Net value marks from the buy session to the sale open (or the last close)."""
        if d not in self.cache:
            buy=(self.cl[d] if self.close else self.op[d])*1.001
            T=len(self.cl)
            later=np.flatnonzero(self.sell[d+self.hold:]) if d+self.hold<T else []
            if len(later):
                x=d+self.hold+int(later[0])
                y=self.cl[d:x+1]*.999/buy-.006
                y[-1]=self.op[x]*.999/buy-.006
            else:
                x=T-1
                y=self.cl[d:]*.999/buy-.006
            self.cache[d]=(y,x)
        return self.cache[d]


def book(t,paths,ranks,t0,days,slots,keep,overlay=None):
    """One row of ranks per account. keep: one flag per trade, or one row of flags per account."""
    n=len(ranks)
    keep=np.broadcast_to(keep,(n,len(t)))
    seeds=np.arange(n)
    by_day=defaultdict(list)
    j=t.j.to_numpy()
    b=t.entry.to_numpy()
    z=b+np.array([len(y) for y in paths])-1
    assert z.max()<days and t0>0
    for k in np.flatnonzero(keep.any(axis=0)):
        by_day[b[k]].append(k)
    release=np.zeros((n,days+1))
    marked=np.zeros((n,days))
    extra=np.zeros((n,days))
    equity=np.ones_like(marked)
    amount=np.zeros((n,len(t)))
    free=np.zeros((n,days+1),int)
    held=np.zeros(n,int)
    until=np.full((n,j.max()+1),-1,int)
    cash=np.ones(n)
    busy=np.full(n,-1)
    pnl=np.zeros(n)
    bases=[]
    want=None if overlay is None else np.broadcast_to(np.atleast_2d(overlay.entry),(n,days))
    for d in range(t0,days):
        cash+=release[:,d]
        held-=free[:,d]
        if d in by_day:
            ids=np.array(by_day[d])
            order=ids[np.argsort(-ranks[:,ids],axis=1)]
            target=equity[:,d-1]/slots
            for k in order.T:
                ok=keep[seeds,k]&(held<slots)&(until[seeds,j[k]]<d)&(cash>=target*s.r.pf.MIN_FILL)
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
        if want is not None and want[:,d].any():
            base=equity[:,d-1]
            size=np.minimum(overlay.size*base,cash)
            go=want[:,d]&(busy<d)&(size>=overlay.floor*base-1e-12)
            if go.any():
                y,x=overlay.path(d)
                who=seeds[go]
                cash[who]-=size[who]
                extra[who,d:x+1]+=size[who,None]*y
                release[who,x+1]+=size[who]*y[-1]
                busy[who]=x
                pnl[who]+=size[who]*(y[-1]-1)
                bases.append(pd.DataFrame(dict(seed=who,entry=d,exit=x,size=size[who]/base[who],ret=100*(y[-1]-1))))
            assert cash.min()>=-1e-10
        equity[:,d]=cash+marked[:,d]+extra[:,d]
    ret=np.array([y[-1]-1 for y in paths])
    np.testing.assert_allclose(equity[:,-1],1+amount@ret+pnl,atol=1e-9,rtol=0)
    log=pd.concat(bases,ignore_index=True) if bases else pd.DataFrame(columns=["seed","entry","exit","size","ret"])
    return equity,amount>0,marked,extra,log


def cases():
    return [(k,mode,slots) for k,*_ in reversed(s.r.pf.ACCOUNTS)
            for mode in (["regular","opening","exclude5"] if k==s.FULL else ["regular"])
            for slots in ([10,5,20] if k==s.FULL and mode=="regular" else [10])]


def prepare():
    """Signals, 0050 arrays and HoldPanic paths for each account and price mask."""
    s.CACHE.mkdir(exist_ok=True)
    x=s.read("market",parse_dates=["day"]).set_index("day")
    for key,label,*_ in s.r.pf.ACCOUNTS:
        for kind in (["regular","opening"] if key==s.FULL else ["regular"]):
            dates,t0,t,n,variants=pd.read_pickle(s28.CACHE/f"{key}_{kind}_16.pkl")
            m=x.reindex(dates)
            flags={f:m[f].fillna(False).to_numpy(bool) for f in s.SIGNALS}
            e=s.etf(dates)
            buy,sell=s.masks(e,kind)
            hold,changed=s.hold_paths(key,kind,label,flags["PANIC"])
            pd.to_pickle(dict(flags=flags,op=e.adj_open.to_numpy(),cl=e.adj_close.to_numpy(),buy=buy,sell=sell,
                              hold=hold,changed=changed),s.CACHE/f"inputs_{key}_{kind}.pkl")
            print(key,kind,"HoldPanic changed",changed,flush=True)


def overlay_for(v,inp,dates,t0,n):
    if v in ("Layer","HoldPanic","Once"):
        return None
    if v=="Random":
        sig=s.random_signals(dates,t0,COUNTS,n)
    else:
        sig=inp["flags"][SIGNAL[v]]
    close=v=="PanicClose"
    if close:
        entry=sig&inp["buy_close"] if sig.ndim==1 else None
    else:
        entry=s.entry_days(sig,inp["buy"])
    return Overlay(entry,inp["op"],inp["cl"],inp["sell"],hold=HOLD.get(v,60),close=close)


def simulate(case):
    key,mode,slots=case
    kind="opening" if mode=="opening" else "regular"
    dates,t0,t,n,variants=pd.read_pickle(s28.CACHE/f"{key}_{kind}_16.pkl")
    inp=pd.read_pickle(s.CACHE/f"inputs_{key}_{kind}.pkl")
    e=s.etf(dates)
    prior=np.r_[np.nan,e.adj_close.to_numpy()[:-1]]
    locked=(e.adj_high==e.adj_low).to_numpy()
    inp["buy_close"]=(e.volume.to_numpy()>0)&~(locked&(e.adj_close.to_numpy()>=prior*1.095))
    drops=pd.read_csv(s.prev.prev.sales.OUT/"excluded.csv",dtype={"stock":str}).stock if mode=="exclude5" else []
    ranks=2*t.tier.to_numpy()+np.vstack([np.random.default_rng(q).random(n)[t.r9_idx.to_numpy()] for q in range(s.r.N)])
    keep=~t.stock.isin(drops).to_numpy()
    detailed=mode=="regular" and slots==10
    segs=[(seg,a,end) for seg,k,a,end in s.r.pf.SEGMENTS if k==key and (detailed or seg==s.FULL)]
    if detailed and key==s.FULL:
        segs.append(CUTOFF)
    frames,years,logs=[],[],[]
    for v in RULES:
        paths=inp["hold"] if v=="HoldPanic" else variants["Once" if v.startswith("Once") else "Layer"]
        eq,fills,marked,extra,log=book(t,paths,ranks,t0,len(dates),slots,keep,overlay_for(v,inp,dates,t0,s.r.N))
        for seg,a,end in segs:
            lo,hi=dates.searchsorted(pd.to_datetime([a,end]))
            mask=t.entry.between(lo,hi-1).to_numpy()
            y=pd.DataFrame([s.r.pf.seg_metrics(row,dates,a,end) for row in eq])
            inside=log[(log.entry>=lo)&(log.entry<hi)]
            count=inside.groupby("seed").size().reindex(range(s.r.N),fill_value=0).to_numpy()
            frames.append(y.assign(mode=mode,slots=slots,variant=v,segment=seg,seed=np.arange(len(eq)),
                                   entries=fills[:,mask].sum(axis=1),bases=count,
                                   exposure=(marked[:,lo:hi]/eq[:,lo:hi]).mean(axis=1)*100,
                                   base_exposure=(extra[:,lo:hi]/eq[:,lo:hi]).mean(axis=1)*100))
        if detailed:
            for year in np.unique(dates[t0:].year):
                ix=np.flatnonzero(dates.year==year)
                a=max(t0,ix[0])
                years.append(pd.DataFrame(dict(key=key,variant=v,year=year,seed=np.arange(len(eq)),
                                               annual=100*(eq[:,ix[-1]]/eq[:,a-1]-1))))
            if len(log):
                logs.append(log.assign(key=key,variant=v,day=dates[log.entry.to_numpy()],
                                       sold=dates[log.exit.to_numpy()]))
    print(*case,flush=True)
    return (pd.concat(frames,ignore_index=True),pd.concat(years,ignore_index=True) if years else None,
            pd.concat(logs,ignore_index=True) if logs else None)


def verify(data):
    """Layer and Once reproduce round 28 seed by seed in every shared cell."""
    old=pd.read_csv(s28.OUT/"seeds.csv")
    old=old[old.variant.isin(["Layer","Once"])&old["mode"].isin(["regular","opening","exclude5"])]
    keys=["mode","slots","segment","variant","seed"]
    ref=old.set_index(keys)[METRICS].sort_index()
    got=data.set_index(keys).loc[ref.index,METRICS]
    pd.testing.assert_frame_equal(ref,got,rtol=0,atol=1e-9,check_exact=False)
    return len(ref)


def run():
    prepare()
    with ProcessPoolExecutor(max_workers=4) as pool:
        parts=list(pool.map(simulate,cases()))
    data=pd.concat([a for a,_,_ in parts],ignore_index=True)
    print("reproduced",verify(data),"round 28 seed rows",flush=True)
    s.save(data,"seeds")
    s.save(pd.concat([b for _,b,_ in parts if b is not None],ignore_index=True),"annual_seeds")
    s.save(pd.concat([c for _,_,c in parts if c is not None],ignore_index=True),"bases")


if __name__=="__main__":
    run()
