"""Round 25: slot reservation and two independent entry legs on volume bursts."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import research_lin_round24 as prev
from research_lin_round24_reserve import reserve

r=prev.r
OUT=prev.OUT.parent/"lin_round25"
CACHE=prev.CACHE.parent/"lin_round25"
FULL,PERIODS,ALL=prev.FULL,prev.PERIODS,prev.ALL
MODES=prev.prev.MODES
REFS=("Layer","Wait","Reserve","LateBurst")
SUBSETS=("A","S","F3","Top")
CHOICES={prefix+k:(k,prefix=="Only") for k in SUBSETS for prefix in ("Only","Other")}
STAGE={"Part20":(.2,None),"Part50":(.5,None),"PartK":(.2,"K"),"PartKV":(.2,"KV")}
RULES=(*REFS,*CHOICES,"LateReserve",*STAGE)
paired=prev.prev.paired


def save(df,name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.10f")


def flag(t,col):
    return t.tier.eq(2) if col=="Top" else t[col].eq(1)


def combine(p,q,weight):
    n=max(len(p),len(q))
    def pad(x):
        return np.pad(x,(0,n-len(x)),mode="edge")
    return weight*pad(p)+(1-weight)*pad(q)


def plan(t,paths,waits,days,rule,drops=()):
    if rule in ("Layer","Wait","LateBurst"):
        a,b,c,_=prev.strategy(t,paths,waits,{},rule,drops)
        return a,b,c
    if rule in CHOICES:
        col,yes=CHOICES[rule]
        apply=flag(t,col).eq(yes)
        t=t.assign(burst=t.burst.where(apply,0.))
    sub,legs,rank,_=reserve(t,paths,waits,drops,days)
    ix=t.index[~t.stock.isin(drops)].to_numpy()
    burst=t.burst.eq(1).to_numpy()[ix]
    if rule=="LateReserve":
        rank-=burst
    elif rule in STAGE:
        w,gate=STAGE[rule]
        for pos in np.flatnonzero(burst):
            k=ix[pos]
            q=legs[pos]
            if gate and t[gate].iat[k]!=1:
                q=np.ones(min(days-sub.entry.iat[pos],4))
            legs[pos]=mix=combine(paths[k],q,w)
            sub.at[pos,"exit"]=sub.entry.iat[pos]+len(mix)-1
            sub.at[pos,"ret"]=mix[-1]-1
    elif rule not in CHOICES and rule!="Reserve":
        raise ValueError(rule)
    assert np.array_equal(sub.exit-sub.entry+1,[len(x) for x in legs])
    return sub,legs,rank


def tasks():
    return [(key,mode,slots,v) for key,*_ in reversed(r.pf.ACCOUNTS)
            for mode in (MODES if key==FULL else ("regular",))
            for slots in ((10,5,20) if mode=="regular" and key==FULL else (10,)) for v in RULES]


def cache(task):
    return CACHE/("_".join(map(str,task))+".pkl")


def simulate(task):
    key,mode,slots,v=task
    kind="opening" if mode=="opening" else "regular"
    dates,t0,t,paths,n,waits,_=pd.read_pickle(prev.CACHE/f"{key}_{kind}.pkl")
    drops=pd.read_csv(prev.prev.r22.prev.OUT/"excluded.csv",dtype={"stock":str}).stock if mode=="exclude5" else ()
    sub,legs,rank=plan(t,paths,waits,len(dates),v,drops)
    rid,ret=sub.r9_idx.to_numpy(),sub.ret.to_numpy()
    spans=[(seg,a,z) for seg,k,a,z in r.pf.SEGMENTS if k==key and
           ((mode=="regular" and slots==10) or seg==FULL)]
    rows=[]
    tally=np.zeros(n,int)
    for seed in range(r.N):
        sub["prio"]=rank+np.random.default_rng(seed).random(n)[rid]
        eq,fills=r.pf.run_account(sub,legs,len(dates),slots,np.random.default_rng(seed),"rank",("E2",),t0=t0)
        ids=np.array([k for k,_,_ in fills],int)
        tally[rid[ids]]+=1
        assert abs(eq[-1]-1-np.array([a for _,_,a in fills])@ret[ids])<prev.EPS
        for seg,a,z in spans:
            rows.append(dict(mode=mode,slots=slots,segment=seg,variant=v,seed=seed,
                             **r.pf.seg_metrics(eq,dates,a,z)))
    pd.to_pickle((pd.DataFrame(rows),tally),cache(task))
    print(*task,flush=True)


def run():
    CACHE.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=6) as pool:
        list(pool.map(simulate,tasks()))


if __name__=="__main__":
    run()
