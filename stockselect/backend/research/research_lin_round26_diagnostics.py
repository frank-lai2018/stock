"""Post-hoc sensitivity of the sale rule on identical 10% add-on opportunities."""
import pandas as pd
import numpy as np
import research_lin_round26 as s


def prices(leg,op,close,sell,trail):
    peak=np.maximum.accumulate(np.r_[op[0],close[:-1]])[1:]
    alerts=close[:-1]<=peak*(1-trail)
    due=np.r_[False,np.logical_or.accumulate(alerts)]
    hits=np.flatnonzero(due&sell)
    if not len(hits):
        return leg.hold[-1],False
    d=hits[0]
    value=op[d]*.999/(op[0]*1.001)-.006
    return value,d<len(op)-1 or abs(value-leg.hold[-1])>1e-10


def nonoverlap(events):
    keep=pd.Series(False,index=events.index)
    last={}
    for row in events.sort_values(["entry","signal","stock"]).itertuples():
        if row.stock not in last or row.entry>last[row.stock]:
            keep.at[row.Index]=True
            last[row.stock]=row.end
    return keep


def make():
    excluded=pd.read_csv(s.prev.prev.prev.r22.prev.OUT/"excluded.csv",dtype={"stock":str}).stock
    rows=[]
    for key,label,*_ in s.r.pf.ACCOUNTS:
        b,_=s.r.pf.data.load(label)
        op,_,_,_,sell=s.r.g.market_arrays(b)
        close=b.c.ffill().to_numpy()
        dates,_,t,_,_,legs=pd.read_pickle(s.CACHE/f"{key}_regular.pkl")
        col=b.c.columns.get_indexer(t.stock)
        assert col.min()>=0 and b.index.equals(dates)
        for k,row in enumerate(t.itertuples()):
            leg=legs[k]["10"]
            if not leg:
                continue
            rec=dict(key=key,segment=row.segment,stock=row.stock,signal=row.day,entry=dates[leg.entry],
                     end=dates[leg.exit],core=100*row.ret,hold=100*(leg.hold[-1]-1))
            ix=(slice(leg.entry,leg.exit+1),col[k])
            for pct in [8,10,12,15]:
                end,early=prices(leg,op[ix],close[ix],sell[ix],pct/100)
                if pct==8:
                    assert abs(end-leg.weak[-1])<1e-9 and early==leg.early
                rec["ret"+str(pct)]=100*(end-1)
                rec["early"+str(pct)]=early
            rows.append(rec)
    df=pd.DataFrame(rows)
    df["clean"]=nonoverlap(df)
    df["ex5"]=~df.stock.isin(excluded)
    return df


def summarize(df):
    rows=[]
    for seg in [*s.PERIODS,s.FULL,s.ALL]:
        g=df if seg==s.ALL else df[df.key==s.FULL] if seg==s.FULL else df[df.segment==seg]
        for label,b in [("all",g),("clean",g[g.clean]),("ex5",g[g.ex5]),("core50",g[g.core>=50]),("rest",g[g.core<50])]:
            for pct in [8,10,12,15]:
                y=b["ret"+str(pct)]
                delta=y-b.hold
                saved=delta>1e-9
                lost=delta< -1e-9
                rows.append(dict(segment=seg,group=label,pct=pct,n=len(b),early=int(b["early"+str(pct)].sum()),
                                 hold=b.hold.mean(),sold=y.mean(),delta=delta.mean(),better=int(saved.sum()),
                                 worse=int(lost.sum()),saved=delta[saved].mean(),lost=delta[lost].mean(),
                                 hold50=int((b.hold>=50).sum()),sell50=int((y>=50).sum()),
                                 hold100=int((b.hold>=100).sum()),sell100=int((y>=100).sum())))
    return pd.DataFrame(rows)


if __name__=="__main__":
    data=make()
    s.save(data,"trails")
    a=summarize(data)
    s.save(a,"sensitivity")
    print(a[(a.segment==s.FULL)&a.group.isin(["all","clean","ex5"])].round(2).to_string(index=False))
    print(a[a.group=="all"].pivot(index="pct",columns="segment",values="delta").round(2))
