"""Paired account gates, controls and base-position diagnostics for round 29."""
import numpy as np
import pandas as pd
import research_lin_round29 as s
from research_lin_round29_sim import RULES
from research_lin_round28_sim import CUTOFF

paired=s.prev.paired
TESTED=tuple(v for v in RULES if v not in ("Layer","Once","OncePanic"))


def compare(df):
    rows=[]
    for (mode,slots,seg),g in df.groupby(["mode","slots","segment"]):
        d={v:b.set_index("seed").sort_index() for v,b in g.groupby("variant")}
        for v in RULES:
            x=d[v]
            assert list(x.index)==list(range(s.r.N))
            row=dict(mode=mode,slots=slots,segment=seg,variant=v,
                     **x[["cagr","mdd","sharpe","entries","exposure","base_exposure","bases"]].median().to_dict())
            refs=[("Layer",""),("Dip","Dip"),("Random","Random")]
            if v=="OncePanic":
                refs=[("Once",""),("Layer","Layer")]
            elif v=="Once":
                refs=[("Layer","")]
            for ref,label in refs:
                delta=paired(x.cagr,d[ref].cagr)
                row.update({"gain"+label:delta.median(),"risk"+label:paired(x.mdd,d[ref].mdd).median(),
                            "beat"+label:100*delta.gt(0).mean()})
            row["fewer"]=(d["Layer"].entries-x.entries).median()
            rows.append(row)
    return pd.DataFrame(rows)


def gates(acc):
    b=acc.set_index(["variant","mode","slots","segment"])
    rows=[]
    for v in TESTED:
        def get(mode="regular",slots=10,seg=s.FULL,name=v):
            return b.loc[(name,mode,slots,seg)]
        x=get()
        main=dict(gain=x.gain>0,beat=x.beat>=75,risk=x.risk>=0,
                  periods=all(get(seg=p).gain>=0 for p in s.PERIODS),opening=get("opening").gain>0)
        more=dict(exclude5=get("exclude5").gain>0,slots5=get(slots=5).gain>=0,slots20=get(slots=20).gain>=0,
                  through2025=get(seg=CUTOFF[0]).gain>0)
        if v=="Panic":
            more["once"]=get(name="OncePanic").gain>0
        checks={**main,**more}
        rows.append(dict(variant=v,passed=all(main.values()),robust=all(checks.values()) and v=="Panic",
                         failed="|".join(k for k,y in checks.items() if not y),**checks))
    return pd.DataFrame(rows)


def annual(y):
    rows=[]
    for (key,year),block in y.groupby(["key","year"]):
        q=block.pivot(index="seed",columns="variant",values="annual")
        for v in RULES:
            ref="Once" if v=="OncePanic" else "Layer"
            diff=paired(q[v],q[ref])
            rows.append(dict(key=key,year=year,variant=v,annual=q[v].median(),gain=diff.median(),
                             beat=100*diff.gt(0).mean()))
    return pd.DataFrame(rows)


def positions(log):
    """One row per variant and entry day: how many of the 200 accounts bought, and the 0050 result."""
    g=log.groupby(["key","variant","day","sold"])
    out=g.agg(accounts=("seed","nunique"),size=("size","mean"),ret=("ret","mean"),spread=("ret","std")).reset_index()
    assert (out.spread.fillna(0)<1e-9).all()
    return out.drop(columns="spread")


def overlay_summary(log):
    rows=[]
    for (key,v),g in log.groupby(["key","variant"]):
        per=g.groupby("seed")
        rows.append(dict(key=key,variant=v,bases=per.size().median(),ret=g.ret.mean(),up=100*g.ret.gt(0).mean(),
                         size=100*g["size"].mean(),worst=g.ret.min(),best=g.ret.max()))
    return pd.DataFrame(rows)


def crowd():
    """Stock trades bought by the plain account but not after adding the Panic base, and vice versa."""
    import research_lin_round29_sim as sim
    dates,t0,t,n,variants=pd.read_pickle(s.prev.CACHE/f"{s.FULL}_regular_16.pkl")
    inp=pd.read_pickle(s.CACHE/f"inputs_{s.FULL}_regular.pkl")
    ranks=2*t.tier.to_numpy()+np.vstack([np.random.default_rng(q).random(n)[t.r9_idx.to_numpy()] for q in range(s.r.N)])
    keep=np.ones(len(t),bool)
    paths=variants["Layer"]
    plain=sim.book(t,paths,ranks,t0,len(dates),10,keep)[1]
    based=sim.book(t,paths,ranks,t0,len(dates),10,keep,sim.overlay_for("Panic",inp,dates,t0,s.r.N))[1]
    ret=100*np.array([y[-1]-1 for y in paths])
    year=pd.DatetimeIndex(dates[t.entry.to_numpy()]).year
    rows,trades=[],[]
    for y in np.unique(year):
        m=year==y
        lost,new=plain[:,m]&~based[:,m],based[:,m]&~plain[:,m]
        r=np.broadcast_to(ret[m],lost.shape)
        rows.append(dict(year=y,plain=plain[:,m].sum(axis=1).mean(),based=based[:,m].sum(axis=1).mean(),
                         lost=lost.sum(axis=1).mean(),lost_ret=r[lost].mean() if lost.any() else np.nan,
                         new=new.sum(axis=1).mean(),new_ret=r[new].mean() if new.any() else np.nan))
        for k,c in zip(np.flatnonzero(m),lost.sum(axis=0)):
            if c:
                trades.append(dict(year=y,day=dates[t.entry.iat[k]],stock=t.stock.iat[k],accounts=int(c),ret=ret[k]))
    return pd.DataFrame(rows),pd.DataFrame(trades).sort_values(["year","accounts"],ascending=[True,False])


def main():
    years,lost=crowd()
    s.save(years,"crowd")
    s.save(lost,"crowd_trades")
    acc=compare(s.read("seeds"))
    ver=gates(acc)
    log=s.read("bases",parse_dates=["day","sold"])
    for name,data in [("accounts",acc),("verdict",ver),("annual",annual(s.read("annual_seeds"))),
                      ("positions",positions(log)),("overlay",overlay_summary(log))]:
        s.save(data,name)
    pd.set_option("display.width",250)
    cols=["variant","cagr","mdd","gain","beat","risk","gainDip","gainRandom","bases","base_exposure","fewer"]
    print(acc[(acc["mode"]=="regular")&(acc.slots==10)&(acc.segment==s.FULL)][cols].round(2).to_string(index=False))
    print(acc.pivot(index="variant",columns=["mode","slots","segment"],values="gain").round(2).to_string())
    print(ver.to_string(index=False))
    print(overlay_summary(log).round(2).to_string(index=False))


if __name__=="__main__":
    main()
