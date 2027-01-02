"""First profit checkpoints. See research/lin_round27/design.md."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import research_lin_round21 as sales
import research_lin_round26 as prev

r=prev.r
OUT=prev.OUT.parent/"lin_round27"
CACHE=prev.CACHE.parent/"lin_round27"
FULL,PERIODS,ALL=prev.FULL,prev.PERIODS,prev.ALL
LEVELS=(10,20,30)
ACTIONS=("Wide","Tight","Run","Guard","Split")
RULES=("Layer",*(v+str(p) for p in LEVELS for v in ACTIONS))
FACTORS=("R","F","M","T","B")
FLAGS=(*FACTORS,"H","Fast","Ext","Strong")
EPS=1e-9


def save(df,name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.10f")


def checkpoints(t,paths,dates,op,sell,j):
    rows=[]
    for k,path in enumerate(paths):
        row=t.iloc[k]
        for level in LEVELS:
            offset=prev.trigger(path,str(level))
            if offset is None:
                continue
            a=row.entry+offset
            rel=(path[-1]+.006)*op[row.entry,j[k]]/op[a,j[k]]-1 if sell[a,j[k]] else np.nan
            rows.append(dict(k=k,level=level,segment=row.segment,stock=row.stock,signal=row.day,
                             initial=dates[row.entry],d=a-1,day=dates[a-1],age=offset,prior_month=row.month,
                             tier=row.tier,marked=100*(path[offset-1]-1),end=dates[row.exit],closed=row.closed,
                             final=100*row.ret,remaining=100*rel,hit50=int(row.ret>=.5),hit100=int(row.ret>=1),
                             hit200=int(row.ret>=2),loss=int(row.ret<=0)))
    return pd.DataFrame(rows)


def check(valid,yes):
    return np.where(valid,yes,np.nan).astype(float)


def revenue(x,history):
    months=pd.DatetimeIndex([r.g.sales_month(d) for d in x.day])
    i=history.index.get_indexer(months)
    j=history.columns.get_indexer(x.stock)
    def get(f):
        return np.where((i>=0)&(j>=0),f.to_numpy()[i,j],np.nan)
    total=history.rolling(3).sum()
    growth=get(total/total.shift(12)-1)
    yoy=get(history/history.shift(12)-1)
    high=get(history.shift().rolling(24).max())
    current=get(history)
    x["month"]=months
    x["updated"]=months>x.prior_month
    x["R"]=check(np.isfinite(growth+yoy),(growth>=.2-1e-10)&(yoy>0))
    x["H"]=check(np.isfinite(current+high),current>high)


def breadth(c,ma,sectors,i,j):
    known=np.isfinite(c+ma)&(c>0)&(ma>0)
    above=known&(c>ma)
    count=np.zeros(len(i),int)
    wins=np.zeros(len(i),int)
    for group in np.unique(sectors):
        cols=sectors==group
        take=cols[j]
        count[take]=known[:,cols].sum(axis=1)[i[take]]
        wins[take]=above[:,cols].sum(axis=1)[i[take]]
    count-=known[i,j]
    wins-=above[i,j]
    return np.divide(wins,count,out=np.full(len(i),np.nan),where=count>=10)


def add_features(x,b,chips,history):
    revenue(x,history)
    i=x.d.to_numpy()
    j=b.c.columns.get_indexer(x.stock)
    assert i.min()>=60 and j.min()>=0
    raw=b.c.where(b.c>0)
    c=raw.to_numpy()
    ma=raw.rolling(20).mean().to_numpy()
    m5,m20,m60=(f[i,j] for f in (raw.rolling(5).mean().to_numpy(),ma,raw.rolling(60).mean().to_numpy()))
    old=ma[i-5,j]
    x["T"]=check(np.isfinite(m5+m20+m60+old),(m5>m20)&(m20>m60)&(m20>old))
    x["breadth"]=breadth(c,ma,chips["sector"],i,j)
    x["B"]=check(x.breadth.notna(),x.breadth>=.6)
    f=chips["f_net"][i[:,None]-np.arange(1,4),j[:,None]]
    x["F"]=check(np.isfinite(f).all(axis=1),(f>0).all(axis=1))
    known,down=r.margin_flags(chips["m_bal"],i,j)
    x["M"]=check(known,down)
    x["Ext"]=check(np.isfinite(c[i,j]+m20),c[i,j]>=1.20*m20)
    x["Fast"]=(x.age<=10).astype(float)
    x["score"]=x[list(FACTORS)].sum(axis=1,min_count=len(FACTORS))
    x["Strong"]=check(x.score.notna(),x.score>=3)


def trail_path(arrays,close,bear,entry,j,switch,width):
    """Fixed original defense until the designated close. A queued sale stays queued."""
    o,_,lo,_,sell=arrays
    buy=o[entry,j]*1.001
    stop=buy*.80
    peak=o[entry,j]
    pending=False
    last=len(bear)-1
    for d in range(entry,len(bear)):
        op=o[d,j]
        price=None
        if sell[d,j]:
            if pending or op<=stop:
                price=op
            elif lo[d,j]<=stop:
                price=stop
        if price is not None:
            y=close[entry:d+1,j]*.999/buy-.006
            y[-1]=price*.999/buy-.006
            return y
        peak=max(peak,close[d,j])
        trail=width if d>=switch else .15
        pending=pending or lo[d,j]<=stop or bear[d] or close[d,j]<=peak*(1-trail)
    return close[entry:last+1,j]*.999/buy-.006


def select_width(action,strong):
    if action=="Wide" or (strong==1 and action in ("Run","Split")):
        return .20
    if action=="Tight" or (strong==0 and action in ("Guard","Split")):
        return .10
    return .15


def prepare():
    CACHE.mkdir(exist_ok=True)
    history=sales.sales_history()
    records=[]
    for key,label,*_ in r.pf.ACCOUNTS:
        b,chips=r.pf.data.load(label)
        original=r.g.market_arrays(b)
        close=b.c.ffill()
        bear=pd.read_pickle(r.r12.r10.CACHE/f"{key}.pkl")["flags"]["X_dual60"]
        assert bear.index.equals(b.index)
        for kind in (["regular","opening"] if key==FULL else ["regular"]):
            dates,t0,t,paths,n,*_=pd.read_pickle(prev.CACHE/f"{key}_{kind}.pkl")
            arrays=original if kind=="regular" else (*original[:3],*r.open_masks(original[0],close.shift().to_numpy()))
            assert b.index.equals(dates) and np.array_equal(t.index,np.arange(len(t)))
            j=b.c.columns.get_indexer(t.stock)
            assert j.min()>=0
            x=checkpoints(t,paths,dates,arrays[0],arrays[-1],j)
            add_features(x,b,chips,history)
            alts={}
            cl,market=close.to_numpy(),bear.to_numpy()
            for k,path in enumerate(paths):
                base=trail_path(arrays,cl,market,t.entry.iat[k],j[k],len(dates),.15)
                assert len(base)==len(path) and np.allclose(base,path,rtol=0,atol=1e-10)
            for row in x.itertuples():
                k=row.k
                pair=[]
                for width in (.10,.20):
                    y=trail_path(arrays,cl,market,t.entry.iat[k],j[k],row.d,width)
                    assert len(y)>row.age and np.array_equal(y[:row.age],paths[k][:row.age])
                    pair.append(y)
                alts[(row.level,k)]=(row.Strong,*pair)
            for idx,col in [(1,"tight"),(2,"wide")]:
                x[col]=[100*(alts[(a.level,a.k)][idx][-1]-1) for a in x.itertuples()]
            pd.to_pickle((dates,t0,t,paths,n,alts),CACHE/f"{key}_{kind}.pkl")
            if kind=="regular":
                records.append(x)
            print(key,kind,len(t),len(x),flush=True)
    save(pd.concat(records,ignore_index=True),"checkpoints")


def adapt(paths,alts,v):
    out=paths.copy()
    if v!="Layer":
        level=int(v[-2:])
        action=v[:-2]
        if action not in ACTIONS or level not in LEVELS:
            raise ValueError(v)
        for (p,k),(strong,tight,wide) in alts.items():
            if p==level:
                width=select_width(action,strong)
                if width!=.15:
                    out[k]=tight if width==.10 else wide
    return out


if __name__=="__main__":
    prepare()
