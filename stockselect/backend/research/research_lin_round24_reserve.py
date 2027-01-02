"""Post-hoc capital reservation experiment, separate from registered rules."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import research_lin_round24 as s


def reserve(t,paths,waits,drops,days):
    sub,legs,rank,_=s.strategy(t,paths,waits,{},"Layer",drops)
    blocked=np.zeros(len(sub),bool)
    for k,idx in enumerate(t.index[~t.stock.isin(drops)]):
        if t.burst.at[idx]!=1:
            continue
        start=sub.entry.iat[k]
        if idx in waits:
            entry,end,ret,path=waits[idx]
            assert entry==start+3
            legs[k]=np.r_[np.ones(3),path]
        else:
            blocked[k]=True
            end=min(start+3,days-1)
            ret=0.
            legs[k]=np.ones(end-start+1)
        sub.at[k,"exit"]=end
        sub.at[k,"ret"]=ret
    assert np.array_equal(sub.exit-sub.entry+1,[len(p) for p in legs])
    return sub,legs,rank,blocked


def run(task):
    key,mode=task
    kind="opening" if mode=="opening" else "regular"
    dates,t0,t,paths,n,waits,_=pd.read_pickle(s.CACHE/f"{key}_{kind}.pkl")
    drops=pd.read_csv(s.prev.r22.prev.OUT/"excluded.csv",dtype={"stock":str}).stock if mode=="exclude5" else ()
    sub,legs,rank,blocked=reserve(t,paths,waits,drops,len(dates))
    rid=sub.r9_idx.to_numpy()
    focus=t.loc[(t.stock=="3680")&(t.day==pd.Timestamp("2019-07-11")),"r9_idx"]
    spans=[(seg,a,z) for seg,k,a,z in s.r.pf.SEGMENTS if k==key and (mode=="regular" or seg==s.FULL)]
    rows=[]
    for seed in range(s.r.N):
        sub["prio"]=rank+np.random.default_rng(seed).random(n)[rid]
        eq,fills=s.r.pf.run_account(sub,legs,len(dates),10,np.random.default_rng(seed),"rank",("E2",),t0=t0)
        ids=np.array([k for k,_,_ in fills])
        assert abs(eq[-1]-1-np.array([a for _,_,a in fills])@sub.ret.to_numpy()[ids])<s.EPS
        for seg,a,z in spans:
            lo,hi=dates.searchsorted(pd.to_datetime([a,z]))
            used=ids[(sub.entry.to_numpy()[ids]>=lo)&(sub.entry.to_numpy()[ids]<hi)]
            rows.append(dict(mode=mode,segment=seg,seed=seed,reserved=len(used),unfilled=int(blocked[used].sum()),
                             focus=int(np.isin(rid[used[~blocked[used]]],focus).sum()),**s.r.pf.seg_metrics(eq,dates,a,z)))
    return pd.DataFrame(rows)


def main():
    with ProcessPoolExecutor(max_workers=4) as pool:
        result=pd.concat(pool.map(run,[(k,m) for k,*_ in s.r.pf.ACCOUNTS for m in s.prev.MODES
                                       if k==s.FULL or m=="regular"]),ignore_index=True)
    keys=["mode","segment","seed"]
    old=pd.read_csv(s.OUT/"seeds.csv")
    for rule in ("Layer","Wait"):
        base=old[old.variant==rule][keys+["cagr","mdd"]]
        result=result.merge(base,on=keys,validate="one_to_one",suffixes=("",rule))
        result["gain"+rule]=s.prev.paired(result.cagr,result["cagr"+rule])
        result["risk"+rule]=s.prev.paired(result.mdd,result["mdd"+rule])
        result["win"+rule]=100*(result["gain"+rule]>0)
    s.save(result,"reserve_seeds")
    g=result.groupby(keys[:2])
    cols=["cagr","mdd","gainLayer","riskLayer","gainWait","riskWait"]
    a=g[cols].median().join(g[["winLayer","winWait"]].mean()).join(g.focus.sum()).reset_index()
    s.save(a,"reserve")
    print(a.round(3).to_string(index=False))


if __name__=="__main__":
    main()
