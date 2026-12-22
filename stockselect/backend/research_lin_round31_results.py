"""Paired account gates and event breakdowns for round 31."""
import numpy as np
import pandas as pd
import research_lin_round31 as s
from research_lin_round31_sim import BASE,RULES
from research_lin_round28_sim import CUTOFF

paired=s.r29.prev.paired
TESTED=BASE[1:]


def reference(v):
    return "Once" if v.startswith("Once") else "Layer"


def compare(df):
    rows=[]
    for (mode,slots,seg),g in df.groupby(["mode","slots","segment"]):
        d={v:b.set_index("seed").sort_index() for v,b in g.groupby("variant")}
        for v in RULES:
            x=d[v]
            assert list(x.index)==list(range(s.r.N))
            ref=d[reference(v)]
            delta=paired(x.cagr,ref.cagr)
            rows.append(dict(mode=mode,slots=slots,segment=seg,variant=v,
                             **x[["cagr","mdd","sharpe","entries","extra","exposure"]].median().to_dict(),
                             gain=delta.median(),risk=paired(x.mdd,ref.mdd).median(),beat=100*delta.gt(0).mean()))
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
                  through2025=get(seg=CUTOFF[0]).gain>0,once=get(name="Once"+v).gain>0)
        checks={**main,**more}
        rows.append(dict(variant=v,passed=all(main.values()),robust=all(checks.values()),
                         failed="|".join(k for k,y in checks.items() if not y),**checks))
    return pd.DataFrame(rows)


def annual(y):
    rows=[]
    for (key,year),block in y.groupby(["key","year"]):
        q=block.pivot(index="seed",columns="variant",values="annual")
        for v in RULES:
            diff=paired(q[v],q[reference(v)])
            rows.append(dict(key=key,year=year,variant=v,annual=q[v].median(),gain=diff.median(),
                             beat=100*diff.gt(0).mean()))
    return pd.DataFrame(rows)


def r3b_breakdown():
    """Descriptive: R3B by revenue status (prespecified) and, post hoc, by distance from the 60-day high."""
    x=s.read("events",dtype={"stock":str},parse_dates=["day"])
    b=s.prev.bars()
    high=b.c.rolling(60).max()
    r=x[x.pattern=="R3B"].copy()
    i=b.index.get_indexer(r.day)
    j=b.c.columns.get_indexer(r.stock)
    r["dd60"]=100*(b.c.to_numpy()[i,j]/high.to_numpy()[i,j]-1)
    r["low"]=np.where(r.dd60<=-20+1e-9,"far","near")
    rows=[]
    for col,labels in [("R",{1.:"revenue_ok",0.:"revenue_fail"}),("low",{"far":"down20","near":"not_down20"})]:
        for value,label in labels.items():
            for seg in (*s.PERIODS,s.ALL):
                g=r[r[col]==value]
                g=g if seg==s.ALL else g[g.segment==seg]
                rows.append(dict(group=label,segment=seg,events=len(g),x20=g.x20.mean(),x60=g.x60.mean(),
                                 up20=100*g.groupby("day").x20.mean().gt(0).mean() if len(g) else np.nan))
    return pd.DataFrame(rows)


def signal_day():
    """Return on the signal day itself (close over the previous close) for R3B and its control, plus ISL clustering."""
    x=s.read("events",dtype={"stock":str},parse_dates=["day"])
    c=s.prev.bars().c
    rows=[]
    for name in ("R3B","R3B_ctl"):
        g=x[x.pattern==name]
        i=c.index.get_indexer(g.day)
        j=c.columns.get_indexer(g.stock)
        v=100*(c.to_numpy()[i,j]/c.to_numpy()[i-1,j]-1)
        rows.append(dict(pattern=name,events=len(g),mean=np.nanmean(v),median=np.nanmedian(v)))
    isl=x[x.pattern=="ISL"]
    crash=isl.day.dt.year.isin([2020,2025,2026])
    rows.append(dict(pattern="ISL_crash_years",events=int(crash.sum()),mean=100*crash.mean(),median=np.nan))
    return pd.DataFrame(rows)


def main():
    s.save(signal_day(),"signal_day")
    acc=compare(s.read("seeds"))
    ver=gates(acc)
    for name,data in [("accounts",acc),("verdict",ver),("annual",annual(s.read("annual_seeds"))),
                      ("r3b_breakdown",r3b_breakdown())]:
        s.save(data,name)
    pd.set_option("display.width",250)
    print(acc[(acc["mode"]=="regular")&(acc.slots==10)&(acc.segment==s.FULL)].iloc[:,3:].round(2).to_string(index=False))
    print(acc.pivot(index="variant",columns=["mode","slots","segment"],values="gain").round(2).to_string())
    print(acc.pivot(index="variant",columns=["mode","slots","segment"],values="beat").round(1).to_string())
    print(ver.to_string(index=False))
    print(r3b_breakdown().round(2).to_string(index=False))


if __name__=="__main__":
    main()
