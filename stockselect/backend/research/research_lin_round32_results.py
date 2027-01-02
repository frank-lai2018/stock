"""Combined account comparisons, gates and factor effects for round 32."""
import numpy as np
import pandas as pd
import research_lin_round32 as s
from research_lin_round32_sim import COMBOS,RULES,EXITS,label

paired=s.paired


def compare(df):
    rows=[]
    for (mode,slots,seg),g in df.groupby(["mode","slots","segment"]):
        d={v:b.set_index("seed").sort_index() for v,b in g.groupby("variant")}
        for v in RULES:
            x=d[v]
            assert list(x.index)==list(range(s.r.N))
            delta=paired(x.cagr,d["Layer"].cagr)
            rows.append(dict(mode=mode,slots=slots,segment=seg,variant=v,
                             **x[["cagr","mdd","sharpe","entries","exposure"]].median().to_dict(),
                             gain=delta.median(),risk=paired(x.mdd,d["Layer"].mdd).median(),beat=100*delta.gt(0).mean()))
    return pd.DataFrame(rows)


def gates(acc):
    b=acc.set_index(["variant","mode","slots","segment"])
    rows=[]
    for v in RULES[1:]:
        def get(mode="regular",slots=10,seg=s.FULL):
            return b.loc[(v,mode,slots,seg)]
        x=get()
        main=dict(gain=x.gain>0,beat=x.beat>=75,risk=x.risk>=0,
                  periods=all(get(seg=p).gain>=0 for p in s.PERIODS),opening=get("opening").gain>0)
        more=dict(exclude5=get("exclude5").gain>0,slots5=get(slots=5).gain>=0,slots20=get(slots=20).gain>=0,
                  through2025=get(seg=s.CUTOFF[0]).gain>0)
        checks={**main,**more}
        rows.append(dict(variant=v,passed=all(main.values()),robust=all(checks.values()),
                         failed="|".join(k for k,y in checks.items() if not y),**checks))
    return pd.DataFrame(rows)


def effects(df):
    """Seed-paired effect of switching one factor while the other two stay fixed."""
    q=df[(df["mode"]=="regular")&(df.slots==10)]
    rows=[]
    pairs=[]
    for e,k,o in COMBOS:
        if k=="Tier":
            pairs.append(("Burst",label(e,"Burst",o),label(e,k,o),f"{e}·{o}"))
        if o=="None":
            pairs.append(("Panic",label(e,k,"Panic"),label(e,k,o),f"{e}·{k}"))
        if e!="Layer":
            pairs.append((e,label(e,k,o),label("Layer",k,o),f"{k}·{o}"))
    for seg,g in q.groupby("segment"):
        piv=g.pivot(index="seed",columns="variant",values="cagr")
        risk=g.pivot(index="seed",columns="variant",values="mdd")
        for factor,a,b,context in pairs:
            d=paired(piv[a],piv[b])
            rows.append(dict(factor=factor,context=context,segment=seg,gain=d.median(),beat=100*d.gt(0).mean(),
                             risk=paired(risk[a],risk[b]).median()))
    return pd.DataFrame(rows)


def annual(y):
    rows=[]
    for (key,year),block in y.groupby(["key","year"]):
        q=block.pivot(index="seed",columns="variant",values="annual")
        for v in RULES:
            diff=paired(q[v],q.Layer)
            rows.append(dict(key=key,year=year,variant=v,annual=q[v].median(),gain=diff.median(),
                             beat=100*diff.gt(0).mean()))
    return pd.DataFrame(rows)


def main():
    data=s.read("seeds")
    acc=compare(data)
    ver=gates(acc)
    eff=effects(data)
    for name,frame in [("accounts",acc),("verdict",ver),("effects",eff),("annual",annual(s.read("annual_seeds")))]:
        s.save(frame,name)
    pd.set_option("display.width",250)
    m=acc[(acc["mode"]=="regular")&(acc.slots==10)]
    print(m.pivot(index="variant",columns="segment",values="gain").loc[list(RULES)].round(2).to_string())
    print(m[m.segment==s.FULL].set_index("variant").loc[list(RULES),["cagr","mdd","gain","beat","risk"]].round(2).to_string())
    print(ver[["variant","passed","robust","failed"]].to_string(index=False))
    print(eff.groupby(["factor","segment"]).gain.agg(["mean","min","max"]).round(2).to_string())


if __name__=="__main__":
    main()
