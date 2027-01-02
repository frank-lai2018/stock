"""Conditional event rates and full-account paired comparisons."""
import numpy as np
import pandas as pd
import research_lin_round27 as s


def read(name):
    return pd.read_csv(s.OUT/(name+".csv"))


def dedup(x):
    keep=pd.Series(False,index=x.index)
    last={}
    for row in x.sort_values(["day","signal","stock"]).itertuples():
        if row.stock not in last or row.day>last[row.stock]:
            keep.at[row.Index]=True
            last[row.stock]=row.end
    return keep


def describe(x):
    result=dict(n=len(x),stocks=x.stock.nunique(),marked=x.marked.mean(),priced=x.remaining.count(),
                remaining=x.remaining.mean(),median=x.remaining.median(),clean_n=int(x.clean.sum()),
                clean_hit=100*x.loc[x.clean,"hit50"].mean(),already=int(x.marked.ge(50).sum()),
                updated_n=int(x.updated.sum()),wide=(x.wide-x.final).mean(),tight=(x.tight-x.final).mean())
    for name in ("hit50","hit100","hit200","loss"):
        result[name]=100*x[name].mean()
        result["n_"+name]=int(x[name].sum())
    return result


def inspect_flag(g,f):
    y=g[g[f]==1]
    n=g[g[f]==0]
    matched=g.groupby(["cluster",f]).hit50.mean().unstack().reindex(columns=[0,1]).dropna()
    return dict(n=len(y),control=len(n),months=len(matched),diff=100*(y.hit50.mean()-n.hit50.mean()),
                delta=y.remaining.mean()-n.remaining.mean(),
                same=100*(matched[1]-matched[0]).mean(),
                clean=100*(y.loc[y.clean,"hit50"].mean()-n.loc[n.clean,"hit50"].mean()))


def verdict(g):
    q=g.set_index("segment")
    parts=q.loc[list(s.PERIODS)]
    full=q.loc[s.ALL]
    diffs=np.r_[parts["diff"],full.same,full.clean]
    state=("small" if parts[["n","control"]].min().min()<30 or full.months<30
           else "higher" if (diffs>s.EPS).all() else "lower" if (diffs<-s.EPS).all() else "mixed")
    return state,bool((state=="higher" and full.delta>s.EPS) or (state=="lower" and full.delta< -s.EPS))


def events(df):
    rows,contrasts,tests=[],[],[]
    for level,block in df.groupby("level"):
        d=block.copy()
        d["clean"]=dedup(d)
        d["cluster"]=d.day.str[:7]
        for seg in [*s.PERIODS,s.FULL,s.ALL]:
            g=d if seg==s.ALL else d[d.segment!=s.PERIODS[0]] if seg==s.FULL else d[d.segment==seg]
            def add(test,code,x):
                rows.append(dict(level=level,segment=seg,test=test,group=code,**describe(x)))
            add("all","all",g)
            for f in s.FLAGS:
                for num,code in [(1,"yes"),(0,"no")]:
                    add(f,code,g[g[f]==num])
                contrasts.append(dict(level=level,segment=seg,test=f,**inspect_flag(g,f)))
            for score in range(6):
                add("score",str(score),g[g.score==score])
            add("score","missing",g[g.score.isna()])
            for flag in ("updated",):
                for value in (True,False):
                    add(flag,"yes" if value else "no",g[g[flag]==value])
    c=pd.DataFrame(contrasts)
    for (level,f),group in c.groupby(["level","test"]):
        state,ok=verdict(group)
        tests.append(dict(level=level,test=f,direction=state,follow=ok))
    return pd.DataFrame(rows),c,pd.DataFrame(tests)


def compare(df):
    rows=[]
    for (mode,slots,seg),g in df.groupby(["mode","slots","segment"]):
        d={v:b.set_index("seed").sort_index() for v,b in g.groupby("variant")}
        for v in s.RULES:
            x=d[v]
            assert list(x.index)==list(range(s.r.N))
            row=dict(mode=mode,slots=slots,segment=seg,variant=v,
                     **x[["cagr","mdd","sharpe","entries","exposure"]].median().to_dict())
            for ref,label in [("Layer",""),("Wide"+v[-2:],"Wide"),("Tight"+v[-2:],"Tight")]:
                if ref not in d:
                    continue
                delta=s.prev.paired(x.cagr,d[ref].cagr)
                risk=s.prev.paired(x.mdd,d[ref].mdd)
                row.update({"gain"+label:delta.median(),"risk"+label:risk.median(),
                            "beat"+label:100*delta.gt(0).mean()})
            rows.append(row)
    return pd.DataFrame(rows)


def gates(acc):
    rows=[]
    for v in s.RULES[1:]:
        b=acc[acc.variant==v].set_index(["mode","slots","segment"])
        def get(mode="regular",slots=10,seg=s.FULL):
            return b.loc[(mode,slots,seg)]
        x=get()
        main=dict(gain=x.gain>0,beat=x.beat>=75,risk=x.risk>=0,
                  periods=all(get(seg=p).gain>=0 for p in s.PERIODS),opening=get("opening").gain>0)
        more=dict(exclude5=get("exclude5").gain>0,slots5=get(slots=5).gain>=0,slots20=get(slots=20).gain>=0)
        checks={**main,**more}
        rows.append(dict(variant=v,passed=all(main.values()),robust=all(checks.values()),
                         failed="|".join(k for k,y in checks.items() if not y),**checks))
    return pd.DataFrame(rows)


def fill(v):
    with np.load(s.CACHE/f"{s.FULL}_{v}.npz") as f:
        return f["fills"],f["ret"]


def overlap():
    base,ret=fill("Layer")
    rows=[]
    for v in s.RULES[1:]:
        a,y=fill(v)
        for name,mask in [("shared",a&base),("lost",base&~a),("new",a&~base)]:
            w=mask.sum(axis=0)
            def metrics(r,prefix):
                return {prefix+"avg":100*np.average(r,weights=w) if w.sum() else np.nan,
                        prefix+"50":w[r>=.50].sum()/s.r.N,prefix+"100":w[r>=1].sum()/s.r.N}
            row=dict(variant=v,group=name,entries=w.sum()/s.r.N)
            if name!="new":
                row.update(metrics(ret,"base"))
            if name!="lost":
                row.update(metrics(y,"alt"))
            rows.append(row)
    return pd.DataFrame(rows)


def main():
    e,c,t=events(read("checkpoints"))
    acc=compare(read("seeds"))
    ver=gates(acc)
    for name,data in [("events",e),("contrasts",c),("direction",t),("accounts",acc),
                      ("verdict",ver),("overlap",overlap())]:
        s.save(data,name)
    print(acc[(acc["mode"]=="regular")&(acc.slots==10)&(acc.segment==s.FULL)].iloc[:,3:15].round(2).to_string(index=False))
    print(acc.pivot(index="variant",columns=["mode","slots","segment"],values="gain").round(2))
    print(c[c.segment==s.ALL].merge(t).round(2).to_string(index=False))
    print(ver[ver.passed].to_string(index=False))


if __name__=="__main__":
    main()
