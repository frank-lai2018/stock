"""Monthly exits after a first +10% net close. See research/lin_round28/design.md."""
import numpy as np
import pandas as pd
import research_lin_round27 as prev
from research_lin_round27_extra import adapt as once_paths

r=prev.r
FULL,PERIODS,ALL=prev.FULL,prev.PERIODS,prev.ALL
CACHE=prev.CACHE.parent/"lin_round28"
OUT=prev.OUT.parent/"lin_round28"
REFS=("Layer","Wide10","Once")
WARN=("Slow","Down","Peak","Foreign","Margin","Joint","Fail2")
FLAGS=("Fail",*WARN)
NEW=("Monthly","Sticky","Restore","Neutral","Exit","Exit2",*WARN,"JointExit")
RULES=(*REFS,*NEW)
EPS=1e-9
paired=prev.prev.paired


def save(df,name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.10f")


def read(name):
    return pd.read_csv(OUT/(name+".csv"))


def any_known(*args):
    vals=np.stack(args)
    return np.where((vals==1).any(axis=0),1.,np.where((vals==0).all(axis=0),0.,np.nan))


def both(a,b):
    return 1-any_known(1-a,1-b)


def schedule(dates,months,when):
    if when not in (16,21,1):
        raise ValueError(when)
    cutoff=months+pd.DateOffset(months=2 if when==1 else 1,days=when-1)
    return dates.searchsorted(cutoff)


def revenue(history,x):
    i=history.index.get_indexer(x.month)
    j=history.columns.get_indexer(x.stock)
    def extract(df):
        return np.where((i>=0)&(j>=0),df.to_numpy()[i,j],np.nan)
    total=history.rolling(3).sum()
    yoy=history/history.shift(12)-1
    gr=total/total.shift(12)-1
    valid=yoy.notna()&gr.notna()
    fail=((yoy<=0)|(gr<.20-1e-10)).astype(float).where(valid)
    x["Fail"]=extract(fail)
    x["Fail2"]=both(x.Fail.to_numpy(),extract(fail.shift()))
    x["yoy"]=100*extract(yoy)
    x["growth"]=100*extract(gr)
    diff=extract(yoy.diff())
    x["Slow"]=prev.check(np.isfinite(diff),diff<=-.20+1e-10)
    y,y1,y2=(extract(history.shift(k)) for k in range(3))
    x["Down"]=prev.check(np.isfinite(y+y1+y2),(y<y1)&(y1<y2))
    peak=extract(history.shift().rolling(12).max())
    x["Peak"]=prev.check(np.isfinite(y+peak),y<=peak*.80)


def chips_at(x,c,chips):
    d,j=x.d.to_numpy(),x.j.to_numpy()
    assert d.min()>=21
    flow=chips["f_net"][d[:,None]-np.arange(1,11),j[:,None]]
    x["Foreign"]=prev.check(np.isfinite(flow).all(axis=1),
                            (flow[:,:5].sum(axis=1)<0)&(flow[:,5:].sum(axis=1)>=0))
    m=chips["m_bal"]
    a,b=m[d-21,j],m[d-1,j]
    p,q=c[d-21,j],c[d-1,j]
    ok=np.isfinite(a+b+p+q)&(a>0)&(b>=0)&(p>0)&(q>0)
    x["Margin"]=prev.check(ok,(b>=1.20*a)&(q<=p))
    x["Joint"]=both(any_known(x.Fail,x.Slow,x.Down,x.Peak),any_known(x.Foreign,x.Margin))


def decision(rule,width,row):
    if rule=="Monthly":
        return 10 if row.Fail==1 else 20 if row.Fail==0 else width
    if rule=="Neutral":
        return 15 if row.Fail==1 else 20 if row.Fail==0 else width
    if rule=="Restore":
        return 20 if row.Fail==0 else width
    if rule=="Sticky":
        return 10 if row.Fail==1 else width
    if rule in ("Exit","Exit2","JointExit"):
        key={"Exit":"Fail","Exit2":"Fail2","JointExit":"Joint"}[rule]
        return 0 if getattr(row,key)==1 else width
    if rule in WARN:
        return 10 if getattr(row,rule)==1 else width
    if rule=="Once":
        return width
    raise ValueError(rule)


def trigger_day(initial,start,updates,hits,rule,end):
    """First irrevocable close signal, with updates applied before that day's close check."""
    width=initial
    next_signal=hits[width][start]
    for row in updates:
        if row.offset>next_signal:
            break
        width=decision(rule,width,row)
        if width==0:
            return row.offset
        next_signal=hits[width][row.offset]
    return min(end,next_signal)


def next_hit(mask):
    idx=np.arange(len(mask))
    return np.minimum.accumulate(np.where(mask,idx,len(idx))[::-1])[::-1]


def realized(maxpath,trigger,opens,sell):
    # The 20% reference contains all hard, market and previously queued exits.
    if trigger>=len(maxpath)-1:
        return maxpath
    eligible=np.flatnonzero(sell[trigger+1:])
    if len(eligible)==0:
        return maxpath
    end=trigger+1+eligible[0]
    y=maxpath[:end+1].copy()
    y[-1]=opens[end]*.999/(opens[0]*1.001)-.006
    return y


def make_frames(t,dates,paths,wide,flags,j,history,calendar):
    switches=schedule(dates,history.index,calendar)
    events=[]
    initial={}
    for k,core in enumerate(paths):
        if (10,k) not in flags:
            continue
        e=t.entry.iat[k]
        offset=prev.prev.trigger(core,"10")-1
        day=e+offset
        month=r.g.sales_month(dates[day])
        passed,_=flags[(10,k)]
        initial[k]=(offset,20 if passed==1 else 10 if passed==0 else 15)
        for h in np.flatnonzero((switches>day)&(switches<e+len(wide[k])-1)&(history.index>month)):
            d=switches[h]
            events.append(dict(k=k,j=j[k],stock=t.stock.iat[k],signal=t.day.iat[k],gate=dates[day],
                               original=month,width=initial[k][1],d=d,day=dates[d],offset=d-e,
                               month=history.index[h]))
    return pd.DataFrame(events),initial


def prepare_one(key,kind,calendar,history,b,chips,orig,bear):
    dates,t0,t,paths,n,alts=pd.read_pickle(prev.CACHE/f"{key}_{kind}.pkl")
    flags,_=pd.read_pickle(prev.CACHE/f"extra_{key}_{kind}.pkl")
    assert dates.equals(b.index) and dates.equals(bear.index)
    wide=prev.adapt(paths,alts,"Wide10")
    once=once_paths(paths,flags,alts,"RevenueSplit10")
    cl=b.c.ffill()
    c=cl.to_numpy()
    o,_,lo,_,sell=orig
    if kind=="opening":
        _,sell=r.open_masks(o,cl.shift().to_numpy())
    j=b.c.columns.get_indexer(t.stock)
    assert j.min()>=0
    x,initial=make_frames(t,dates,paths,wide,flags,j,history,calendar)
    revenue(history,x)
    chips_at(x,b.c.to_numpy(),chips)
    groups={k:list(g.itertuples()) for k,g in x.groupby("k")}
    variants={v:once.copy() for v in NEW}
    variants.update(Layer=paths,Wide10=wide,Once=once)
    first=[]
    for k,(start,width) in initial.items():
        base=wide[k]
        e=t.entry.iat[k]
        ix=(slice(e,e+len(base)),j[k])
        closes=c[ix]
        op=o[ix]
        can=sell[ix]
        peak=np.maximum.accumulate(np.maximum(op[0],closes))
        hits={p:next_hit(closes<=peak*(1-p/100)) for p in (10,15,20)}
        rows=groups.get(k,[])
        refday=trigger_day(width,start,rows,hits,"Once",len(base))
        compare=realized(base,refday,op,can)
        assert len(compare)==len(once[k]) and np.allclose(compare,once[k],atol=1e-10,rtol=0)
        if not rows:
            continue
        # A sale triggered before the review cannot be cancelled. A locked stock may still be in the book.
        blocked=bear.to_numpy()[e:e+len(base)]|((~can)&(lo[ix]<=op[0]*1.001*.8))
        queued=next_hit(blocked)[0]
        before=next_hit((closes<=peak*.85)&(np.arange(len(base))<start))[0]
        deadline=min(refday,queued,before)
        if rows[0].offset<=deadline and rows[0].offset<len(once[k])-1:
            row=rows[0]
            a=row.d+1
            result=dict(row._asdict())
            result.update(key=key,segment="2012-16" if key!=FULL else "2017-23" if dates[row.d].year<2024 else "2024-26",
                          age=row.d-e+1,exit_day=dates[e+len(once[k])-1],priced=bool(can[row.offset+1]),
                          complete=bool(a+60<=len(dates)),mark=100*(once[k][row.offset]-1))
            for h in [20,60]:
                result["future"+str(h)]=100*((once[k][min(row.offset+h,len(once[k])-1)]+.006)*op[0]/op[row.offset+1]-1) if result["priced"] and result["complete"] else np.nan
            first.append(result)
        for v in NEW:
            when=trigger_day(width,start,rows,hits,v,len(base))
            variants[v][k]=realized(base,when,op,can)
    pd.to_pickle((dates,t0,t,n,variants),CACHE/f"{key}_{kind}_{calendar}.pkl")
    print(key,kind,calendar,len(initial),len(x),len(first),flush=True)
    return pd.DataFrame(first).drop(columns=["Index","j","offset","d"])


def prepare():
    CACHE.mkdir(exist_ok=True)
    history=prev.sales.sales_history()
    events=[]
    for key,label,*_ in r.pf.ACCOUNTS:
        b,chips=r.pf.data.load(label)
        orig=r.g.market_arrays(b)
        bear=pd.read_pickle(r.r12.r10.CACHE/f"{key}.pkl")["flags"]["X_dual60"]
        for kind,calendar in ([("regular",16),("opening",16),("regular",21),("regular",1)] if key==FULL else [("regular",16)]):
            frame=prepare_one(key,kind,calendar,history,b,chips,orig,bear)
            if kind=="regular" and calendar==16:
                events.append(frame)
    save(pd.concat(events,ignore_index=True),"updates")


if __name__=="__main__":
    prepare()
