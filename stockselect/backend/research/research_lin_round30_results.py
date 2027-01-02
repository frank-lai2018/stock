"""Paired account comparisons and gates for round 30 rankings."""
import numpy as np
import pandas as pd
import research_lin_round30 as s
from research_lin_round30_sim import BASE,RULES
from research_lin_round28_sim import CUTOFF

paired=s.prev.prev.paired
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
                             **x[["cagr","mdd","sharpe","entries","changed","exposure"]].median().to_dict(),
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


def coverage():
    """Share of breakout candidates with a pullback reading, and how many are strong, weak or held."""
    rows=[]
    for key,*_ in s.r.pf.ACCOUNTS:
        f=pd.read_pickle(s.CACHE/f"features_{key}_regular.pkl")
        rows.append(dict(key=key,trades=len(f),known=int(f.pct.notna().sum()),strong=int((f.pct>=.8-1e-12).sum()),
                         weak=int((f.pct<=.2+1e-12).sum()),held=int((f.held==1).sum())))
    return pd.DataFrame(rows)


def profile():
    """Average over episodes of each RS3 quintile's excess return, by period."""
    x=s.read("stocks",dtype={"stock":str},parse_dates=["day"])
    rows=[]
    for h in (20,60):
        e=x[f"f{h}"]-x.groupby("day")[f"f{h}"].transform("mean")
        per=x.assign(e=e).groupby(["day","quint"]).e.mean().reset_index()
        per["segment"]=per.day.map(s.prev.segment)
        for seg in (*s.PERIODS,s.ALL):
            g=per if seg==s.ALL else per[per.segment==seg]
            for q,v in g.groupby("quint").e.mean().items():
                rows.append(dict(horizon=h,segment=seg,quint=q,excess=v))
    e20=x.f20-x.groupby("day").f20.transform("mean")
    z=x.assign(e20=e20)
    stats=pd.DataFrame(dict(held=z.groupby("quint").held.mean()*100,
                            std20=z.groupby(["day","quint"]).e20.std().groupby("quint").mean(),
                            big20=z.groupby("quint").e20.apply(lambda v:100*(v>=10).mean()))).reset_index()
    return pd.DataFrame(rows),stats


def trade_split():
    t=s.read("trades",dtype={"stock":str}).dropna(subset=["pct"])
    t["quint"]=np.ceil(5*t.pct).clip(1,5).astype(int)
    g=t.dropna(subset=["held"]).groupby(["quint","held"]).ret
    return pd.DataFrame(dict(trades=g.size(),ret=g.mean(),big=g.apply(lambda v:100*(v>=50).mean()),
                             loss=g.apply(lambda v:100*(v<0).mean()))).reset_index()


def main():
    prof,stats=profile()
    s.save(prof,"profile")
    s.save(stats,"quint_stats")
    s.save(trade_split(),"trade_split")
    acc=compare(s.read("seeds"))
    ver=gates(acc)
    for name,data in [("accounts",acc),("verdict",ver),("annual",annual(s.read("annual_seeds"))),("coverage",coverage())]:
        s.save(data,name)
    pd.set_option("display.width",250)
    print(acc[(acc["mode"]=="regular")&(acc.slots==10)&(acc.segment==s.FULL)].iloc[:,3:].round(2).to_string(index=False))
    print(acc.pivot(index="variant",columns=["mode","slots","segment"],values="gain").round(2).to_string())
    print(acc.pivot(index="variant",columns=["mode","slots","segment"],values="beat").round(1).to_string())
    print(ver.to_string(index=False))
    print(coverage().to_string(index=False))


if __name__=="__main__":
    main()
