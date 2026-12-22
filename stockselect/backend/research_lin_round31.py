"""Round 31. Candlestick reversals: one red engulfing three blacks, island bottoms and the bearish triple.
See research/lin_round31/design.md."""
import numpy as np
import pandas as pd
import research_lin_round30 as prev

r=prev.r
r29=prev.prev
s28=r29.prev
s27=s28.prev
FULL,PERIODS,ALL=prev.FULL,prev.PERIODS,prev.ALL
OUT=prev.OUT.parent/"lin_round31"
CACHE=prev.CACHE.parent/"lin_round31"
START=prev.START
LIQ=20e6
GAP=20
HORIZONS=(5,20,60)
PATTERNS=("R3B","ISL","BEAR")
CONTROL=dict(R3B="R3B_ctl",ISL="ISL_ctl",BEAR="BEAR_ctl")
EPS=1e-9


def save(df,name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.10f")


def read(name,**kw):
    return pd.read_csv(OUT/(name+".csv"),**kw)


def lag(a,k):
    out=np.full(a.shape,np.nan)
    out[k:]=a[:-k]
    return out


def roll(a,k,how):
    """Statistic over the k rows ending at t-1 (excluding t)."""
    f=pd.DataFrame(a).rolling(k)
    x=(f.max() if how=="max" else f.min()).to_numpy()
    return lag(x,1)


def patterns(o,h,l,c):
    """Boolean T x N arrays for each pattern and its control, using data up to each close only."""
    known=np.isfinite(o+h+l+c)
    black=np.where(known,c<o,False)
    red=np.where(known,c>o,False)
    b=[lag(black.astype(float),k)==1 for k in (1,2,3)]
    c1,c2,c3=(lag(c,k) for k in (1,2,3))
    o1,o2,o3=(lag(o,k) for k in (1,2,3))
    three=b[0]&b[1]&b[2]&(c1<c2)&(c2<c3)
    r3b=three&red&(o<=c1)&(c>=np.fmax(np.fmax(o1,o2),o3))
    out=dict(R3B=r3b,R3B_ctl=three&known&~r3b)
    low60=pd.DataFrame(l).rolling(60).min().to_numpy()
    isl=np.zeros(c.shape,bool)
    for k in range(1,11):
        top=roll(h,k,"max")
        bottom=roll(l,k,"min")
        down=lag(h,k)<lag(l,k+1)
        isl|=(l>top)&down&(bottom<=lag(low60,1)+EPS)
    recent=roll(l,10,"min")<=lag(low60,1)+EPS
    gap=l>lag(h,1)
    out.update(ISL=isl,ISL_ctl=gap&recent&~isl)
    brb=black&(lag(red.astype(float),1)==1)&b[1]
    bear=brb&(c<c2)&(c<o1)
    out.update(BEAR=bear,BEAR_ctl=brb&~bear)
    return out


def dedup(mask,gap=GAP):
    """Per stock, keep a signal only if the same signal did not fire in the previous gap sessions."""
    out=np.zeros(mask.shape,bool)
    for j in range(mask.shape[1]):
        idx=np.flatnonzero(mask[:,j])
        if len(idx):
            out[prev.prev.episodes(np.isin(np.arange(mask.shape[0]),idx),gap),j]=True
    return out


def forward(o,c,liquid):
    """Per day and stock: return from the next open to close h sessions later, and the same-day pool mean."""
    T=len(c)
    cf=pd.DataFrame(c).ffill().to_numpy()
    nxt=lag(o[::-1],1)[::-1]
    out={}
    for h in HORIZONS:
        later=np.full(c.shape,np.nan)
        later[:T-h]=cf[h:]
        f=100*(later/nxt-1)
        f[~(np.nan_to_num(nxt)>0)]=np.nan
        pool=np.where(liquid,f,np.nan)
        out[h]=(f,np.nanmean(pool,axis=1))
    return out


def events(b):
    o,h,l,c=(b[k].to_numpy() for k in ["o","h","l","c"])
    liquid=(b.amt.rolling(20).mean()>=LIQ).to_numpy()
    days=b.index
    pats=patterns(o,h,l,c)
    fwd=forward(o,c,liquid)
    late=(days>=START)[:,None]
    rows=[]
    for name,mask in pats.items():
        hit=dedup(mask&liquid&late)
        t,j=np.nonzero(hit)
        frame=dict(pattern=name,day=days[t],stock=b.c.columns[j])
        for hh,(f,pool) in fwd.items():
            frame[f"r{hh}"]=f[t,j]
            frame[f"x{hh}"]=f[t,j]-pool[t]
        rows.append(pd.DataFrame(frame))
    x=pd.concat(rows,ignore_index=True)
    x["segment"]=x.day.map(prev.prev.segment)
    return x


def sales_flag(x):
    """Revenue qualified (R) for (day, stock) rows, from the month usable on that day."""
    history=s27.sales.sales_history()
    total=history.rolling(3).sum()
    grow=total/total.shift(12)-1
    yoy=history/history.shift(12)-1
    ok=((grow>=.2-1e-10)&(yoy>0)).astype(float).where(grow.notna()&yoy.notna())
    months=pd.DatetimeIndex([r.g.sales_month(d) for d in pd.DatetimeIndex(x.day)])
    i=ok.index.get_indexer(months)
    j=ok.columns.get_indexer(x.stock)
    v=ok.to_numpy()
    return np.where((i>=0)&(j>=0),v[np.maximum(i,0),np.maximum(j,0)],np.nan)


def summarize(x):
    rows=[]
    for name in [*PATTERNS,*CONTROL.values()]:
        for seg in (*PERIODS,ALL):
            g=x[x.pattern==name]
            g=g if seg==ALL else g[g.segment==seg]
            row=dict(pattern=name,segment=seg,events=len(g),stocks=g.stock.nunique(),days=g.day.nunique())
            for h in HORIZONS:
                v=g.dropna(subset=[f"x{h}"])
                row[f"r{h}"]=v[f"r{h}"].mean()
                row[f"x{h}"]=v[f"x{h}"].mean()
                daily=v.groupby("day")[f"x{h}"].mean()
                row[f"up{h}"]=100*daily.gt(0).mean() if len(daily) else np.nan
            rows.append(row)
    s=pd.DataFrame(rows)
    q=s.set_index(["pattern","segment"])
    verdict=[]
    for name in PATTERNS:
        sign=-1 if name=="BEAR" else 1
        own=[q.at[(name,p),"x20"] for p in PERIODS]
        ctl=[q.at[(CONTROL[name],p),"x20"] for p in PERIODS]
        works=all(sign*v>EPS for v in own) and all(sign*(a-b)>EPS for a,b in zip(own,ctl))
        verdict.append(dict(pattern=name,works=works,**{f"x20_{p}":v for p,v in zip(PERIODS,own)},
                            **{f"gap20_{p}":a-b for p,a,b in zip(PERIODS,own,ctl)}))
    return s,pd.DataFrame(verdict)


def market():
    """Patterns on 0050 adjusted candles as the market proxy, with 0050 returns from the next open."""
    days=pd.DatetimeIndex(r29.read("market",parse_dates=["day"]).day)
    e=r29.etf(days)
    o,h,l,c=(e[k].to_numpy()[:,None] for k in ["adj_open","adj_high","adj_low","adj_close"])
    pats=patterns(o,h,l,c)
    op,cl=e.adj_open.to_numpy(),e.adj_close.to_numpy()
    base=r29.read("baseline").set_index("segment")
    rows=[]
    for name in PATTERNS:
        flag=pats[name][:,0]
        idx=r29.episodes(flag,GAP)
        idx=idx[days[idx]>=START]
        y=r29.forward(op,cl,idx)
        for n,i in enumerate(idx):
            seg=r29.segment(days[i])
            rows.append(dict(pattern=name,day=days[i],segment=seg,signals=int(flag[(days>=START)].sum()),
                             r20=y["r20"][n],r60=y["r60"][n],worst=y["worst"][n],
                             excess20=y["r20"][n]-base.at[seg,"r20"],excess60=y["r60"][n]-base.at[seg,"r60"]))
    return pd.DataFrame(rows),{k:v[:,0] for k,v in pats.items()}


def first_offset(flags,start=0):
    idx=np.flatnonzero(flags[start:])
    return int(idx[0])+start if len(idx) else None


def exit_paths(paths,t,o,sell,flags,j,threshold=None):
    """Truncate each path at the first sellable open after the first flagged close while held."""
    out,changed=[],0
    for k,path in enumerate(paths):
        e=t.entry.iat[k]
        span=slice(e,e+len(path))
        f=flags[span] if flags.ndim==1 else flags[span,j[k]]
        start=0
        if threshold is not None:
            hit=np.flatnonzero(path[:-1]>=1+threshold)
            if not len(hit):
                out.append(path)
                continue
            start=int(hit[0])
        q=first_offset(f[:len(path)-1],start)
        y=path if q is None else s28.realized(path,q,o[span,j[k]],sell[span,j[k]])
        changed+=y is not path and (len(y)!=len(path) or abs(y[-1]-path[-1])>1e-12)
        out.append(y)
    return out,changed


def r3b_trades(b,dates,arrays,bear,kind):
    """Extra R3B entries: liquid, revenue qualified, not in the dual-MA60 state, buyable next open."""
    o,h,l,c=(b[k].to_numpy() for k in ["o","h","l","c"])
    liquid=(b.amt.rolling(20).mean()>=LIQ).to_numpy()
    hit=patterns(o,h,l,c)["R3B"]&liquid&~bear[:,None]
    t,j=np.nonzero(hit)
    keep=t+1<len(dates)
    t,j=t[keep],j[keep]
    enter=arrays[3]
    keep=enter[t+1,j]
    t,j=t[keep],j[keep]
    x=pd.DataFrame(dict(day=dates[t],stock=b.c.columns[j],i=t,j=j,entry=t+1))
    x["R"]=sales_flag(x)
    x=x[x.R==1].reset_index(drop=True)
    close=b.c.ffill().to_numpy()
    paths=[s27.trail_path(arrays,close,bear,row.entry,row.j,len(dates),.15) for row in x.itertuples()]
    return x,paths


def prepare():
    OUT.mkdir(exist_ok=True)
    CACHE.mkdir(exist_ok=True)
    x=events(prev.bars())
    x["R"]=np.where(x.pattern.str.startswith("R3B"),sales_flag(x),np.nan)
    save(x,"events")
    s,v=summarize(x)
    save(s,"event_summary")
    save(v,"verdict_events")
    m,flags=market()
    save(m,"market_events")
    days=pd.DatetimeIndex(r29.read("market",parse_dates=["day"]).day)
    for key,label,*_ in r.pf.ACCOUNTS:
        b,_=r.pf.data.load(label)
        orig=r.g.market_arrays(b)
        close=b.c.ffill()
        bear=pd.read_pickle(r.r12.r10.CACHE/f"{key}.pkl")["flags"]["X_dual60"].to_numpy()
        o,h,l,c=(b[k].to_numpy() for k in ["o","h","l","c"])
        stock_bear=patterns(o,h,l,c)["BEAR"]
        pos=days.get_indexer(b.index)
        mkt=np.where(pos>=0,flags["BEAR"][np.maximum(pos,0)],False)
        for kind in (["regular","opening"] if key==FULL else ["regular"]):
            dates,t0,t,n,variants=pd.read_pickle(s28.CACHE/f"{key}_{kind}_16.pkl")
            assert dates.equals(b.index)
            arrays=orig if kind=="regular" else (*orig[:3],*r.open_masks(orig[0],close.shift().to_numpy()))
            sell=arrays[4]
            j=b.c.columns.get_indexer(t.stock)
            assert j.min()>=0
            out=dict(extra=r3b_trades(b,dates,arrays,bear,kind))
            for base in ("Layer","Once"):
                paths=variants[base]
                out[(base,"ExitBear")]=exit_paths(paths,t,orig[0],sell,stock_bear,j)
                out[(base,"ExitBear10")]=exit_paths(paths,t,orig[0],sell,stock_bear,j,threshold=.10)
                out[(base,"MarketBear")]=exit_paths(paths,t,orig[0],sell,mkt,j)
            pd.to_pickle(out,CACHE/f"inputs_{key}_{kind}.pkl")
            print(key,kind,"R3B trades",len(out["extra"][0]),
                  {k[0]+k[1]:v[1] for k,v in out.items() if k!="extra"},flush=True)
    return s,v,m


if __name__=="__main__":
    s,v,m=prepare()
    pd.set_option("display.width",250)
    print(s[["pattern","segment","events","days","x5","x20","x60","up20"]].round(2).to_string(index=False))
    print(v.round(2).to_string(index=False))
    print(m.groupby(["pattern","segment"])[["excess20","excess60"]].agg(["count","mean"]).round(2))
