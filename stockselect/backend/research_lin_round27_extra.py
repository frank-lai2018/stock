"""Exploratory tests after viewing the prespecified round 27 tables."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import research_lin_round27 as s
from research_lin_round27_sim import book,cases
from research_lin_round27_results import read

EXTRA=("Always",*(v+str(p) for p in s.LEVELS for v in ("Revenue","Fresh","RevenueSplit","Calendar")))


def strata(x):
    rows=[]
    x=x[x.updated].copy()
    x["age_group"]=pd.cut(x.age,[0,10,20,40,60,np.inf],labels=False)
    for p,y in x.groupby("level"):
        for seg in [s.ALL,*s.PERIODS]:
            g=y if seg==s.ALL else y[y.segment==seg]
            for adjusted in [False,True]:
                keys=["segment","age_group"] if adjusted else ["level"]
                for metric in ["hit50","remaining"]:
                    q=g.dropna(subset=["R",metric]).groupby(keys+["R"])[metric].agg(["size","mean"])
                    m=q["mean"].unstack().reindex(columns=[0,1]).dropna()
                    n=q["size"].unstack().reindex_like(m)
                    v=np.average(m,weights=n[0],axis=0)*(100 if metric=="hit50" else 1)
                    rows.append(dict(level=p,segment=seg,adjusted=adjusted,metric=metric,n=int(n[1].sum()),
                                     control=int(n[0].sum()),yes=v[1],no=v[0],delta=v[1]-v[0]))
    return pd.DataFrame(rows)


def prepare():
    history=s.sales.sales_history()
    for key,label,*_ in s.r.pf.ACCOUNTS:
        b,_=s.r.pf.data.load(label)
        orig=s.r.g.market_arrays(b)
        close=b.c.ffill()
        market=pd.read_pickle(s.r.r12.r10.CACHE/f"{key}.pkl")["flags"]["X_dual60"].to_numpy()
        for kind in (["regular","opening"] if key==s.FULL else ["regular"]):
            dates,t0,t,paths,n,alts=pd.read_pickle(s.CACHE/f"{key}_{kind}.pkl")
            a=orig if kind=="regular" else (*orig[:3],*s.r.open_masks(orig[0],close.shift().to_numpy()))
            j=b.c.columns.get_indexer(t.stock)
            x=s.checkpoints(t,paths,dates,a[0],a[-1],j)
            s.revenue(x,history)
            flags={(row.level,row.k):(row.R,row.updated) for row in x.itertuples()}
            assert flags.keys()==alts.keys()
            cl=close.to_numpy()
            always=[s.trail_path(a,cl,market,row.entry,j[k],row.entry,.20) for k,row in enumerate(t.itertuples())]
            pd.to_pickle((flags,always),s.CACHE/f"extra_{key}_{kind}.pkl")


def adapt(paths,flags,alts,rule):
    action,p=rule[:-2],int(rule[-2:])
    if action not in ["Revenue","Fresh","RevenueSplit","Calendar"]:
        raise ValueError(rule)
    out=paths.copy()
    for (level,k),(passed,updated) in flags.items():
        if p!=level:
            continue
        if (action=="Calendar" and updated) or (action!="Calendar" and passed==1 and (action!="Fresh" or updated)):
            out[k]=alts[(level,k)][2]
        elif passed==0 and action=="RevenueSplit":
            out[k]=alts[(level,k)][1]
    return out


def run(case):
    key,mode,slots=case
    kind="opening" if mode=="opening" else "regular"
    dates,t0,t,paths,n,alts=pd.read_pickle(s.CACHE/f"{key}_{kind}.pkl")
    flags,always=pd.read_pickle(s.CACHE/f"extra_{key}_{kind}.pkl")
    drops=pd.read_csv(s.sales.OUT/"excluded.csv",dtype={"stock":str}).stock if mode=="exclude5" else []
    ranks=2*t.tier.to_numpy()+np.vstack([np.random.default_rng(q).random(n)[t.r9_idx.to_numpy()] for q in range(s.r.N)])
    keep=~t.stock.isin(drops).to_numpy()
    detailed=mode=="regular" and slots==10
    spans=[(seg,a,end) for seg,k,a,end in s.r.pf.SEGMENTS if k==key and (detailed or seg==s.FULL)]
    frames=[]
    truncated=[]
    yearlys=[]
    for v in EXTRA+(("Layer","Wide10","Wide20","Wide30","Split30") if detailed else ()):
        if v=="Always":
            legs=always
        elif v in s.RULES:
            legs=s.adapt(paths,alts,v)
        else:
            legs=adapt(paths,flags,alts,v)
        eq,*_=book(t,legs,ranks,t0,len(dates),slots,keep)
        if detailed and key==s.FULL:
            sub=pd.DataFrame([s.r.pf.seg_metrics(row,dates,"2017-01-01","2026-01-01") for row in eq])
            truncated.append(sub.assign(variant=v,seed=np.arange(len(eq))))
        if detailed:
            for year in np.unique(dates[t0:].year):
                ix=np.where(dates.year==year)[0]
                a=max(t0,ix[0])
                value=100*(eq[:,ix[-1]]/eq[:,a-1]-1)
                yearlys.append(pd.DataFrame(dict(variant=v,year=year,seed=np.arange(s.r.N),annual=value)))
        if v in EXTRA:
            for seg,a,z in spans:
                y=pd.DataFrame([s.r.pf.seg_metrics(row,dates,a,z) for row in eq])
                frames.append(y.assign(mode=mode,slots=slots,variant=v,segment=seg,seed=np.arange(len(eq))))
    if truncated:
        pd.concat(truncated,ignore_index=True).to_pickle(s.CACHE/"cutoff.pkl")
    return pd.concat(frames),yearlys


def summarize(extra,yearly):
    old=read("seeds")
    data=pd.concat([old[old.variant.isin(["Layer","Wide10","Wide20","Wide30"])],extra])
    rows=[]
    for (mode,slots,seg),g in data.groupby(["mode","slots","segment"]):
        d={v:b.set_index("seed").sort_index() for v,b in g.groupby("variant")}
        for v,x in d.items():
            if v=="Layer":
                continue
            row=dict(variant=v,mode=mode,slots=slots,segment=seg,cagr=x.cagr.median(),mdd=x.mdd.median())
            for ref,label in [("Layer",""),("Always","Always"),("Wide"+v[-2:],"Wide"),("Calendar"+v[-2:],"Calendar")]:
                if ref in d:
                    delta=s.prev.paired(x.cagr,d[ref].cagr)
                    row.update({"gain"+label:delta.median(),"beat"+label:100*delta.gt(0).mean(),
                                "risk"+label:s.prev.paired(x.mdd,d[ref].mdd).median()})
            rows.append(row)
    annual=[]
    for year,block in yearly.groupby("year"):
        q=block.pivot(index="seed",columns="variant",values="annual")
        for v in q:
            diff=s.prev.paired(q[v],q.Layer)
            annual.append(dict(year=year,variant=v,annual=q[v].median(),gain=diff.median(),beat=100*diff.gt(0).mean()))
    return pd.DataFrame(rows),pd.DataFrame(annual)


if __name__=="__main__":
    checks=strata(read("checkpoints"))
    s.save(checks,"updated")
    prepare()
    with ProcessPoolExecutor(max_workers=4) as pool:
        parts=list(pool.map(run,cases()))
    data=pd.concat([a for a,b in parts],ignore_index=True)
    years=pd.concat([d for a,b in parts for d in b],ignore_index=True)
    a,y=summarize(data,years)
    short=pd.read_pickle(s.CACHE/"cutoff.pkl")
    rows=[]
    for ref in ["Layer","Calendar10","Calendar20","Calendar30"]:
        x=short[short.variant==ref].set_index("seed")
        for v,g in short.groupby("variant"):
            if ref!="Layer" and v!="Fresh"+ref[-2:]:
                continue
            b=g.set_index("seed")
            delta=s.prev.paired(b.cagr,x.cagr)
            rows.append(dict(variant=v,ref=ref,cagr=b.cagr.median(),mdd=b.mdd.median(),
                             gain=delta.median(),beat=100*delta.gt(0).mean(),risk=s.prev.paired(b.mdd,x.mdd).median()))
    s.save(pd.DataFrame(rows),"through2025")
    s.save(short,"through2025_seeds")
    s.save(data,"extra_seeds")
    s.save(a,"extra_accounts")
    s.save(y,"annual")
    print(checks[checks.segment==s.ALL].round(2).to_string(index=False))
    print(a[(a["mode"]=="regular")&(a.slots==10)&(a.segment==s.FULL)].round(2).to_string(index=False))
    print(a.pivot(index="variant",columns=["mode","slots","segment"],values="gain").round(2))
