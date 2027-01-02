"""Update-event contrasts, paired account gates and trade diagnostics. See research/lin_round28/design.md."""
import numpy as np
import pandas as pd
import research_lin_round28 as s
from research_lin_round28_sim import CUTOFF

SEGS=(*s.PERIODS,s.ALL)
MIN_N=20
LOSS=-10.
BIG=30.
TOL=1e-9


def read(name):
    return pd.read_csv(s.OUT/(name+".csv"),dtype={"stock":str})


def calendar():
    days=pd.DatetimeIndex([])
    for key,*_ in s.r.pf.ACCOUNTS:
        days=days.union(pd.read_pickle(s.prev.CACHE/f"{key}_regular.pkl")[0])
    return days


def spaced(x,days,gap=60):
    """Same stock: keep an update only after the previous kept 60-session window has ended."""
    pos=pd.Series(days.get_indexer(pd.to_datetime(x.day)),index=x.index)
    assert pos.min()>=0
    keep=pd.Series(False,index=x.index)
    last={}
    for i in x.assign(pos=pos).sort_values(["day","signal","stock"]).itertuples():
        if i.stock not in last or i.pos-last[i.stock]>=gap:
            keep.at[i.Index]=True
            last[i.stock]=i.pos
    return keep


def samples(x,days):
    x=x[x.future20.notna()&x.future60.notna()].copy()
    x["cluster"]=x.day.str[:7]
    first=x.sort_values(["signal","day","stock"]).drop_duplicates(["stock","month"]).sort_index()
    return dict(dedup=first,all=x,spaced=x[spaced(x,days)])


def rates(g):
    return dict(n=len(g),stocks=g.stock.nunique(),loss=100*(g.future20<=LOSS+TOL).mean(),
                mean20=g.future20.mean(),mean60=g.future60.mean(),median60=g.future60.median(),
                big=100*(g.future60>=BIG-TOL).mean())


def contrast(g,f):
    a,b=rates(g[g[f]==1]),rates(g[g[f]==0])
    return dict(n=a["n"],control=b["n"],loss_yes=a["loss"],loss_no=b["loss"],diff=a["loss"]-b["loss"],
                mean_yes=a["mean60"],mean_no=b["mean60"],mean60=a["mean60"]-b["mean60"],
                big_yes=a["big"],big_no=b["big"],big=a["big"]-b["big"])


def same_month(g,f):
    q=g[g[f].isin([0,1])]
    grouped=q.groupby(["cluster",f])
    loss=grouped.future20.apply(lambda v:100*(v<=LOSS+TOL).mean()).unstack().reindex(columns=[0,1]).dropna()
    mean=grouped.future60.mean().unstack().reindex(columns=[0,1]).dropna()
    return dict(months=len(loss),same=(loss[1]-loss[0]).mean(),same60=(mean[1]-mean[0]).mean())


def verdict(g):
    q=g.set_index("segment")
    parts=q.loc[list(s.PERIODS)]
    full=q.loc[s.ALL]
    diffs=np.r_[parts["diff"],full["diff"],full.same]
    small=parts[["n","control"]].min().min()<MIN_N or full.months<MIN_N
    state="small" if small else "warn" if (diffs>s.EPS).all() else "reverse" if (diffs<-s.EPS).all() else "mixed"
    return dict(direction=state,stable=state=="warn",min_n=int(parts[["n","control"]].min().min()),
                months=int(full.months))


def events(x,days):
    base,rows=[],[]
    for name,d in samples(x,days).items():
        for seg in SEGS:
            g=d if seg==s.ALL else d[d.segment==seg]
            base.append(dict(sample=name,segment=seg,group="all",**rates(g)))
            for w in (20,10):
                base.append(dict(sample=name,segment=seg,group=f"width{w}",**rates(g[g.width==w])))
            for f in s.FLAGS:
                row=dict(sample=name,segment=seg,test=f,**contrast(g,f))
                row.update(same_month(g,f))
                rows.append(row)
    c=pd.DataFrame(rows)
    tests=pd.DataFrame([dict(test=f,**verdict(g)) for f,g in c[c["sample"]=="dedup"].groupby("test",sort=False)])
    return pd.DataFrame(base),c,tests


def compare(df):
    rows=[]
    for (mode,slots,seg),g in df.groupby(["mode","slots","segment"]):
        d={v:b.set_index("seed").sort_index() for v,b in g.groupby("variant")}
        for v in s.RULES:
            x=d[v]
            assert list(x.index)==list(range(s.r.N))
            row=dict(mode=mode,slots=slots,segment=seg,variant=v,
                     **x[["cagr","mdd","sharpe","entries","exposure"]].median().to_dict())
            for ref,label in [("Once",""),("Layer","Layer"),("Wide10","Wide")]:
                delta=s.paired(x.cagr,d[ref].cagr)
                row.update({"gain"+label:delta.median(),"risk"+label:s.paired(x.mdd,d[ref].mdd).median(),
                            "beat"+label:100*delta.gt(0).mean()})
            rows.append(row)
    return pd.DataFrame(rows)


def gates(acc):
    rows=[]
    for v in s.NEW:
        b=acc[acc.variant==v].set_index(["mode","slots","segment"])

        def get(mode="regular",slots=10,seg=s.FULL):
            return b.loc[(mode,slots,seg)]
        x=get()
        main=dict(gain=x.gain>0,beat=x.beat>=75,risk=x.risk>=0,
                  periods=all(get(seg=p).gain>=0 for p in s.PERIODS),opening=get("opening").gain>0)
        more=dict(exclude5=get("exclude5").gain>0,slots5=get(slots=5).gain>=0,slots20=get(slots=20).gain>=0,
                  delay21=get("delay21").gain>0,delay1=get("delay1").gain>0,through2025=get(seg=CUTOFF[0]).gain>0)
        checks={**main,**more}
        rows.append(dict(variant=v,passed=all(main.values()),robust=all(checks.values()),
                         failed="|".join(k for k,y in checks.items() if not y),**checks))
    return pd.DataFrame(rows)


def annual(y):
    rows=[]
    for (key,year),block in y.groupby(["key","year"]):
        q=block.pivot(index="seed",columns="variant",values="annual")
        for v in s.RULES:
            diff=s.paired(q[v],q.Once)
            rows.append(dict(key=key,year=year,variant=v,annual=q[v].median(),gain=diff.median(),
                             beat=100*diff.gt(0).mean()))
    return pd.DataFrame(rows)


def fill(key,v):
    with np.load(s.CACHE/f"fills_{key}_{v}.npz") as f:
        return f["fills"],f["ret"]


def trades():
    """Direct path changes against Once, before any re-allocation of freed cash."""
    rows=[]
    for key,*_ in s.r.pf.ACCOUNTS:
        *_,variants=pd.read_pickle(s.CACHE/f"{key}_regular_16.pkl")
        once=variants["Once"]
        base=np.array([y[-1]-1 for y in once])
        size=np.array([len(y) for y in once])
        held,_=fill(key,"Once")
        w=held.mean(axis=0)
        for v in s.NEW:
            ret=np.array([y[-1]-1 for y in variants[v]])
            n=np.array([len(y) for y in variants[v]])
            delta=100*(ret-base)
            moved=(n!=size)|(np.abs(delta)>1e-10)
            cut=(base>=.5)&(delta<-1e-10)
            rows.append(dict(key=key,variant=v,changed=int(moved.sum()),earlier=int((n<size).sum()),
                             later=int((n>size).sum()),better=int((delta>1e-10).sum()),worse=int((delta<-1e-10).sum()),
                             delta=delta[moved].mean() if moved.any() else 0.,total=delta.sum(),
                             cut50=int(cut.sum()),cut100=int((cut&(base>=1)).sum()),lost50=delta[cut].sum(),
                             spared=int(((base<0)&(delta>1e-10)).sum()),held=(w*moved).sum(),
                             held_delta=(w*delta).sum()/max((w*moved).sum(),1e-12)))
    return pd.DataFrame(rows)


def overlap():
    base,ret=fill(s.FULL,"Once")
    rows=[]
    for v in s.NEW:
        a,y=fill(s.FULL,v)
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


OUTCOMES=("loss","small","half","double")


def diagnostics(x,days):
    """Post hoc, never used by a gate: equal 20% trail only, and flag rates by the trade's final Once result."""
    d=samples(x,days)["dedup"]
    w=d[d.width==20]
    rows=[]
    for f in s.FLAGS:
        for seg in SEGS:
            g=w if seg==s.ALL else w[w.segment==seg]
            row=dict(test=f,segment=seg,**contrast(g,f))
            row.update(same_month(g,f))
            rows.append(row)
    final={}
    for key,*_ in s.r.pf.ACCOUNTS:
        *_,variants=pd.read_pickle(s.CACHE/f"{key}_regular_16.pkl")
        final[key]=np.array([y[-1]-1 for y in variants["Once"]])
    d=d.assign(final=[100*final[key][k] for key,k in zip(d.key,d.k)])
    d["outcome"]=pd.cut(d.final,[-np.inf,0,50,100,np.inf],labels=OUTCOMES,right=False)
    out=[]
    for name,g in d.groupby("outcome",observed=False):
        out.append(dict(outcome=name,n=len(g),final=g.final.mean(),
                        **{f:100*g[f].eq(1).sum()/g[f].isin([0,1]).sum() for f in s.FLAGS}))
    return pd.DataFrame(rows),pd.DataFrame(out)


def main():
    days=calendar()
    width,outcomes=diagnostics(read("updates"),days)
    s.save(width,"width20")
    s.save(outcomes,"outcomes")
    base,c,t=events(read("updates"),days)
    acc=compare(read("seeds"))
    ver=gates(acc)
    for name,data in [("event_rates",base),("contrasts",c),("direction",t),("accounts",acc),("verdict",ver),
                      ("annual",annual(read("annual_seeds"))),("trades",trades()),("overlap",overlap())]:
        s.save(data,name)
    pd.set_option("display.width",250)
    print(base[base.group=="all"].round(2).to_string(index=False))
    print(c[(c["sample"]=="dedup")].round(2).to_string(index=False))
    print(t.to_string(index=False))
    print(acc[(acc["mode"]=="regular")&(acc.slots==10)&(acc.segment==s.FULL)].iloc[:,3:].round(2).to_string(index=False))
    print(acc.pivot(index="variant",columns=["mode","slots","segment"],values="gain").round(2).to_string())
    print(ver.to_string(index=False))


if __name__=="__main__":
    main()
