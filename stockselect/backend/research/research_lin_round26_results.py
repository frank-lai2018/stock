"""Round 26 paired gates, order timing, and selection diagnostics."""
import numpy as np
import pandas as pd
import research_lin_round26 as s
import research_lin_round26_sim as sim

MATCH={"HalfWeak":"HalfHold","PyrWeak":"PyrHold","CashWeak":"CashHold"}


def verify(df):
    ids=["mode","slots","segment","seed"]
    cols=["cagr","mdd","total","sharpe","vol"]
    def take(x):
        return x[x.variant=="Layer"].set_index(ids)[cols].sort_index()
    pd.testing.assert_frame_equal(take(df),take(pd.read_csv(s.prev.OUT/"seeds.csv")),atol=1e-9,rtol=0,check_exact=False)


def compare(df):
    rows=[]
    for (mode,slots,seg),g in df.groupby(["mode","slots","segment"]):
        d={v:b.set_index("seed").sort_index() for v,b in g.groupby("variant")}
        for v in s.RULES:
            a=d[v]
            assert list(a.index)==list(range(s.r.N))
            for ref in (["Layer",MATCH[v]] if v in MATCH else ["Layer"]):
                gain=s.paired(a.cagr,d[ref].cagr)
                risk=s.paired(a.mdd,d[ref].mdd)
                rows.append(dict(mode=mode,slots=slots,segment=seg,variant=v,ref=ref,
                                 **a[["cagr","mdd","sharpe"]].median().to_dict(),gain=gain.median(),risk=risk.median(),
                                 beat=100*gain.gt(0).mean(),p05=gain.quantile(.05),p95=gain.quantile(.95)))
    return pd.DataFrame(rows)


def gates(a):
    rows=[]
    for (v,ref),g in a.groupby(["variant","ref"]):
        if v==ref:
            continue
        b=g.set_index(["mode","slots","segment"])
        def get(mode="regular",slots=10,seg=s.FULL):
            return b.loc[(mode,slots,seg)]
        x=get()
        main=dict(gain=x.gain>0,beat=x.beat>=75,risk=x.risk>=0,
                  periods=all(get(seg=p).gain>=0 for p in s.PERIODS),opening=get("opening").gain>0)
        more=dict(exclude5=get("exclude5").gain>0,slots5=get(slots=5).gain>=0,slots20=get(slots=20).gain>=0)
        checks={**main,**more}
        rows.append(dict(variant=v,ref=ref,passed=all(main.values()),robust=all(checks.values()),
                         failed="|".join(k for k,y in checks.items() if not y),**checks))
    return pd.DataFrame(rows)


def fill(key,v):
    with np.load(s.CACHE/f"fills_{key}_{v}.npz") as f:
        return f["core"],f["added"]


def events():
    rows=[]
    signals=[]
    for key,*_ in s.r.pf.ACCOUNTS:
        dates,t0,t,paths,n,legs=pd.read_pickle(s.CACHE/f"{key}_regular.pkl")
        base,_=fill(key,"Layer")
        half,_=fill(key,"HalfWeak")
        cash,paid=fill(key,"CashHold")
        weak,paidweak=fill(key,"CashWeak")
        assert not (paid&~cash).any() and not (paidweak&~weak).any()
        for k,item in enumerate(legs):
            c=t.iloc[k]
            for code,leg in item.items():
                if leg is None:
                    continue
                weakday=leg.entry+len(leg.weak)-1
                rows.append(dict(key=key,segment=c.segment,stock=c.stock,signal=c.day,core_day=dates[c.entry],
                                 trigger=code,entry=dates[leg.entry],held_until=dates[leg.exit],sold=dates[weakday],
                                 core_closed=c.closed,core=100*c.ret,delay=int(leg.entry-c.entry),
                                 hold=100*(leg.hold[-1]-1),weak=100*(leg.weak[-1]-1),
                                 delta=100*(leg.weak[-1]-leg.hold[-1]),early=leg.early,
                                 before=100*(paths[k][leg.entry-c.entry-1]-1),
                                 tier=c.tier,layer=int(base[:,k].sum()),half=int(half[:,k].sum()),
                                 cash=int(paid[:,k].sum()),missed=int((cash[:,k]&~paid[:,k]).sum()),
                                 fundedweak=int(paidweak[:,k].sum()),missedweak=int((weak[:,k]&~paidweak[:,k]).sum())))
        for v in s.RULES:
            buy,_=fill(key,v)
            for category,mask in [("shared",base&buy),("lost",base&~buy),("new",buy&~base)]:
                counts=mask.sum(axis=0)
                signals.append(dict(key=key,variant=v,group=category,entries=counts.sum()/s.r.N,
                                    avg=100*np.average(t.ret,weights=counts) if counts.sum() else np.nan,
                                    n50=counts[t.ret>=.5].sum()/s.r.N,n100=counts[t.ret>=1].sum()/s.r.N))
    ev=pd.DataFrame(rows)
    cols=["half","cash","missed","fundedweak","missedweak"]
    ev.loc[ev.trigger!="10",cols]=np.nan
    return ev,pd.DataFrame(signals)


def summarize(e):
    rows=[]
    for seg in [*s.PERIODS,s.FULL,s.ALL]:
        g=e if seg==s.ALL else e[e.key==s.FULL] if seg==s.FULL else e[e.segment==seg]
        for code,block in g.groupby("trigger"):
            groups=["all","early"]
            if code=="10":
                groups+=["layer","half","cash","missed","fundedweak","missedweak"]
            for mode in groups:
                weights=np.ones(len(block)) if mode=="all" else block[mode].to_numpy(float)
                if weights.sum()==0:
                    continue
                def avg(x):
                    return np.average(x,weights=weights)
                rows.append(dict(segment=seg,trigger=code,group=mode,n=int((weights>0).sum()),
                                 count=weights.sum()/(1 if mode in ("all","early") else s.r.N),
                                 **{k:avg(block[k]) for k in ("before","hold","weak","delta","early")},
                                 positive=100*avg(block.delta>1e-9),negative=100*avg(block.delta< -1e-9),
                                 saved=avg(block.delta.clip(lower=0)),lost=avg(-block.delta.clip(upper=0)),
                                 h50=100*avg(block.hold>=50),w50=100*avg(block.weak>=50),
                                 h100=100*avg(block.hold>=100),w100=100*avg(block.weak>=100),
                                 base50=100*avg(block.core>=50)))
    return pd.DataFrame(rows)


def diagnostic(stats,df):
    a=stats[(stats["mode"]=="regular")&(stats.slots==10)].copy()
    b=df[(df["mode"]=="regular")&(df.slots==10)]
    b=b[b.segment.isin([s.FULL,s.PERIODS[0]])].rename(columns={"segment":"key"})
    a=a.merge(b[["key","variant","seed","cagr"]],on=["key","variant","seed"],validate="one_to_one")
    a=a.merge(b[b.variant=="Layer"][["key","seed","cagr"]],on=["key","seed"],suffixes=("","_base"))
    a["gap"]=a.cagr-a.cagr_base
    a["core_gap"]=a.gap-a.add_points
    return a.groupby(["key","variant"])[["entries","adds","missed","early","exposure","add_points",
                                           "gap","core_gap","winners"]].mean().reset_index()


def main():
    runs=[pd.read_pickle(sim.cache(t)) for t in sim.tasks()]
    data,stats=(pd.concat(x,ignore_index=True) for x in zip(*runs))
    verify(data)
    acc=compare(data)
    ver=gates(acc)
    detail,overlap=events()
    summary=summarize(detail)
    funding=diagnostic(stats,data)
    for name,d in [("seeds",data),("accounts",acc),("verdict",ver),("orders",detail),("events",summary),
                   ("overlap",overlap),("funding",funding),("activity",stats)]:
        s.save(d,name)
    print(acc[(acc["mode"]=="regular")&(acc.slots==10)&(acc.segment==s.FULL)].iloc[:,3:11].round(2).to_string(index=False))
    print(acc[acc.ref=="Layer"].pivot(index="variant",columns=["mode","slots","segment"],values="gain").round(2))
    print(funding[funding.key==s.FULL].round(2).to_string(index=False))
    print(summary[(summary.segment==s.FULL)&(summary.trigger=="10")].round(2).to_string(index=False))
    print(ver[ver.passed].shape)


if __name__=="__main__":
    main()
