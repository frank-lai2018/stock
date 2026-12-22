"""Round 32. Cross-period persistence of every tested rule, and the 0050 benchmark. See research/lin_round32/design.md."""
import numpy as np
import pandas as pd
import research_lin_round31 as prev

r=prev.r
r29=prev.r29
s28=prev.s28
FULL,PERIODS,ALL=prev.FULL,prev.PERIODS,prev.ALL
OUT=prev.OUT.parent/"lin_round32"
CACHE=prev.CACHE.parent/"lin_round32"
RESEARCH=prev.OUT.parent
ROUNDS=tuple(range(22,32))
SEGMENTS=(*PERIODS,FULL)
CUTOFF=("through2025","2017-01-01","2026-01-01")
POSTHOC={"Always","Revenue10","Revenue20","Revenue30","Fresh10","Fresh20","Fresh30","RevenueSplit10",
         "RevenueSplit20","RevenueSplit30","Calendar10","Calendar20","Calendar30"}
EPS=1e-9
paired=s28.paired


def save(df,name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.10f")


def read(name,**kw):
    return pd.read_csv(OUT/(name+".csv"),**kw)


def load_round(k):
    frames=[]
    for name in ("seeds.csv","extra_seeds.csv"):
        p=RESEARCH/f"lin_round{k}"/name
        if p.exists():
            x=pd.read_csv(p)
            if "slots" in x:
                x=x[x.slots==10]
            x=x[x["mode"]=="regular"]
            frames.append(x[["variant","segment","seed","cagr","mdd"]])
    return pd.concat(frames,ignore_index=True)


def reference(k,v):
    if k==28 and v not in ("Layer","Wide10","Once"):
        return "Once"
    if k>=29 and v.startswith("Once") and v!="Once":
        return "Once"
    return "Layer"


def gains():
    """One row per first appearance of a tested rule: seed-paired median CAGR gain against its reference."""
    anchor=load_round(28)
    anchor=anchor[anchor.variant=="Layer"].set_index(["segment","seed"]).cagr
    rows,checks,seen=[],[],set()
    for k in ROUNDS:
        x=load_round(k)
        layer=x[x.variant=="Layer"].set_index(["segment","seed"]).cagr
        both=layer.index.intersection(anchor.index)
        checks.append(dict(round=k,cells=len(both),max_diff=float((layer[both]-anchor[both]).abs().max())))
        refs={"Layer","Once"}|({"Wide10"} if k==28 else set())
        for v in sorted(x.variant.unique()):
            if v in refs or v in seen:
                continue
            seen.add(v)
            ref=reference(k,v)
            row=dict(round=k,variant=v,reference=ref,posthoc=v in POSTHOC)
            for seg in SEGMENTS:
                q=x[x.segment==seg].pivot_table(index="seed",columns="variant",values="cagr",aggfunc="first")
                base="Once" if ref=="Once" and "Once" in q else ref
                if v not in q or base not in q:
                    row[f"g{seg}"]=np.nan
                    continue
                d=paired(q[v],q[base])
                row[f"g{seg}"]=d.median()
                if seg==FULL:
                    row["beat"]=100*d.gt(0).mean()
            rows.append(row)
    return pd.DataFrame(rows),pd.DataFrame(checks)


def persistence(g):
    a=g.dropna(subset=[f"g{s}" for s in SEGMENTS])
    rho_mid=a[["g2017-23","g2024-26"]].corr("spearman").iloc[0,1]
    rho_old=a[["g2017-26","g2012-16"]].corr("spearman").iloc[0,1]
    lead=a["g2017-26"]>EPS
    mid=a["g2017-23"]>EPS
    stats=dict(rules=len(a),posthoc=int(a.posthoc.sum()),rho_mid=rho_mid,rho_old=rho_old,
               lead=int(lead.sum()),lead_old=100*(a.loc[lead,"g2012-16"]>EPS).mean(),
               lag_old=100*(a.loc[~lead,"g2012-16"]>EPS).mean(),
               mid_lead=int(mid.sum()),mid_new=100*(a.loc[mid,"g2024-26"]>EPS).mean(),
               mid_lag_new=100*(a.loc[~mid,"g2024-26"]>EPS).mean(),
               all_three=int(((a[[f"g{p}" for p in PERIODS]]>EPS).all(axis=1)).sum()))
    stats["fragile"]=bool(rho_mid<.3 or rho_old<.3 or stats["lead_old"]<60)
    return pd.DataFrame([stats]),a.nlargest(10,"g2017-26")


def benchmark():
    rows=[]
    for seg,key,a,end in [*r.pf.SEGMENTS,(CUTOFF[0],FULL,*CUTOFF[1:])]:
        dates=pd.read_pickle(s28.CACHE/f"{key}_regular_16.pkl")[0]
        e=r29.etf(dates).adj_close.to_numpy()
        rows.append(dict(segment=seg,**r.pf.seg_metrics(e,dates,a,end)))
    return pd.DataFrame(rows)


def prepare():
    OUT.mkdir(exist_ok=True)
    CACHE.mkdir(exist_ok=True)
    g,checks=gains()
    save(g,"rule_gains")
    save(checks,"layer_check")
    stats,top=persistence(g)
    save(stats,"persistence")
    save(top,"top10")
    save(benchmark(),"bench_0050")
    return g,checks,stats,top


if __name__=="__main__":
    g,checks,stats,top=prepare()
    pd.set_option("display.width",250)
    print(checks.to_string(index=False))
    print(stats.round(3).to_string(index=False))
    print(top.round(2).to_string(index=False))
    print(read("bench_0050").round(2).to_string(index=False))
