"""Round 29. Market panic, margin deleveraging and a 20% 0050 base position. See research/lin_round29/design.md."""
import csv
import json
from pathlib import Path
import numpy as np
import pandas as pd
import research_lin_round28 as prev

r=prev.r
FULL,PERIODS,ALL=prev.FULL,prev.PERIODS,prev.ALL
OUT=prev.OUT.parent/"lin_round29"
CACHE=prev.CACHE.parent/"lin_round29"
FUND=Path(r"H:\data\Fundamentals")
CHIPS=Path(r"H:\data\Chips")
ETF=Path(r"H:\data\0050\0050_adj.csv")
TWSE=Path(r"H:\data\Index\TWSE.csv")
SPLICE=pd.Timestamp("2016-06-01")
TEN=pd.Timestamp("2015-06-01")
LAST=pd.Timestamp("2026-12-18")
# Lin, 2026-10-30: about NT$10bn a day and NT$30bn in total, against NT$623.5bn TWSE margin loans that day,
# i.e. -1.6% and -4.8% of official loans. Official 2025-26 changes are about 1.24x (daily) and 1.48x (10-day)
# the lot-based proxy, so the proxy cut-offs are -1.3% and -3.3%.
OFFICIAL_CUT=(-.016,-.048)
DAY_CUT,TOTAL_CUT=-.013,-.033
EPS=1e-9


def save(df,name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.10f")


def read(name,**kw):
    return pd.read_csv(OUT/(name+".csv"),**kw)


def read_bars():
    cols=["trade_date","stock_id","adj_close","amount","volume"]
    parts=[]
    for folder,early in [(r.g.DATA/"early",True),(r.g.DATA,False)]:
        x=pd.read_csv(folder/"bars.csv",usecols=cols,dtype={"stock_id":str},parse_dates=["trade_date"])
        parts.append(x[(x.trade_date<SPLICE) if early else (x.trade_date>=SPLICE)])
    x=pd.concat(parts,ignore_index=True)
    x=x[x.trade_date<=LAST]
    x["vwap"]=(x.amount/x.volume).where(x.volume>0)
    close=x.pivot(index="trade_date",columns="stock_id",values="adj_close").sort_index()
    vwap=x.pivot(index="trade_date",columns="stock_id",values="vwap").reindex_like(close)
    return close,vwap


def limit_down(close):
    """Close at or beyond 95% of the daily limit (7% before 2015-06-01, then 10%)."""
    prior=close.shift()
    known=close.notna()&prior.notna()
    floor=np.where(close.index<TEN,.07,.10)*.95
    hit=(close/prior-1).le(-floor[:,None]+1e-12)&known
    return pd.DataFrame(dict(stocks=known.sum(axis=1),down=hit.sum(axis=1)),index=close.index)


def margin_lots(stocks):
    series=[]
    for s in stocks:
        p=FUND/s/f"{s}_margin.csv"
        if p.is_file():
            m=pd.read_csv(p,usecols=["date","MarginPurchaseTodayBalance"],parse_dates=["date"])
            m=m.drop_duplicates("date",keep="last").set_index("date").MarginPurchaseTodayBalance
            series.append(m.rename(s))
    return pd.concat(series,axis=1,sort=True)


def chips_lots():
    """Per-stock margin lots from the daily TWSE and TPEx files, used after the history files end."""
    rows=[]
    for d in sorted(p for p in CHIPS.iterdir() if p.is_dir()):
        day=pd.Timestamp(d.name)
        tw,tp=d/"TWSE_MI_MARGN.csv",d/"TPEX_margin.json"
        if tw.is_file():
            for row in csv.reader(tw.read_text(encoding="big5",errors="replace").splitlines()):
                code=row[0].strip('="').strip() if row else ""
                if len(row)>6 and code.isalnum() and code.isascii() and 4<=len(code)<=6:
                    if row[6].replace(",","").isdigit():
                        rows.append((day,code,float(row[6].replace(",",""))))
        if tp.is_file():
            data=json.loads(tp.read_text(encoding="utf8"))
            for table in data.get("tables",[]):
                if "資餘額" not in table.get("fields",[]):
                    continue
                k=table["fields"].index("資餘額")
                for row in table.get("data",[]):
                    if row[k].replace(",","").isdigit():
                        rows.append((day,row[0].strip(),float(row[k].replace(",",""))))
    x=pd.DataFrame(rows,columns=["date","stock","lots"]).drop_duplicates(["date","stock"],keep="last")
    return x.pivot(index="date",columns="stock",values="lots").sort_index()


def splice_lots(history,daily):
    end=history.dropna(how="all").index.max()
    later=daily[daily.index>end].reindex(columns=history.columns)
    return pd.concat([history[history.index<=end],later]).sort_index(),end


def margin_change(lots,vwap):
    """Daily change of margin lots valued at the previous traded price, matched stocks only."""
    m=lots.reindex(index=vwap.index,columns=vwap.columns)
    p=vwap.ffill(limit=5)
    before=m.shift()
    weight=p.shift()*before
    ok=weight.notna()&m.notna()&(before>=0)
    num=(p.shift()*(m-before)).where(ok).sum(axis=1)
    den=weight.where(ok).sum(axis=1)
    return (num/den).where(den>0),ok.sum(axis=1)


def official():
    rows=[]
    for d in sorted(p for p in CHIPS.iterdir() if p.is_dir()):
        tw,tp=d/"TWSE_MI_MARGN.csv",d/"TPEX_margin.json"
        if not (tw.is_file() and tp.is_file()):
            continue
        twse=None
        for row in csv.reader(tw.read_text(encoding="big5",errors="replace").splitlines()):
            if row and row[0]=="融資金額(仟元)":
                twse=(float(row[4].replace(",","")),float(row[5].replace(",","")))
        data=json.loads(tp.read_text(encoding="utf8"))
        tpex=None
        for table in data.get("tables",[]):
            for row in table.get("summary") or []:
                if len(row)>6 and row[1]=="融資金(仟元)":
                    tpex=(float(row[2].replace(",","")),float(row[6].replace(",","")))
        if twse and tpex:
            rows.append(dict(day=pd.Timestamp(d.name),twse_prior=twse[0],twse=twse[1],tpex_prior=tpex[0],tpex=tpex[1]))
    return pd.DataFrame(rows)


def streaks(tw):
    down=tw<tw.shift()
    run=down.groupby((~down).cumsum()).cumsum()
    start=tw.shift(1).where(run==1).ffill()
    return run,(tw/start-1).where(run>0,0.)


def first(flag,gap=0):
    """First day of each run of True; with gap>0, also require no True in the previous gap sessions."""
    f=flag.fillna(False).astype(bool)
    if gap:
        seen=f.shift(1,fill_value=False).rolling(gap,min_periods=1).max().astype(bool)
        return f&~seen
    return f&~f.shift(1,fill_value=False)


def market():
    close,vwap=read_bars()
    counts=limit_down(close)
    lots,_=splice_lots(margin_lots(close.columns),chips_lots())
    change,matched=margin_change(lots,vwap)
    tw=pd.read_csv(TWSE,parse_dates=["date"]).set_index("date").price.sort_index().reindex(close.index).ffill()
    run,drop=streaks(tw)
    roll=np.log1p(change.fillna(0.)).rolling(10).sum()
    big=(change<=DAY_CUT+EPS).rolling(10).sum()
    x=pd.DataFrame(dict(taiex=tw,run=run,fall=drop,dd60=tw/tw.rolling(60).max()-1,**counts,
                        margin=change,margin_n=matched,margin10=np.expm1(roll),big=big),index=close.index)
    x["L100"]=x.down>=100
    x["STK"]=first((x.run>=5)&(x.fall<=-.05+EPS))
    x["DLV"]=(x.margin10<=TOTAL_CUT+EPS)&(x.big>=2)
    x["PANIC"]=x.L100|x.STK
    x["CONFIRM"]=x.DLV&x.PANIC.rolling(11,min_periods=1).max().astype(bool)
    x["DIP"]=first(x.dd60<=-.10+EPS)
    return x.rename_axis("day").reset_index()


def build():
    OUT.mkdir(exist_ok=True)
    CACHE.mkdir(exist_ok=True)
    x=market()
    save(x,"market")
    o=official()
    o["official"]=(o.twse+o.tpex)/(o.twse_prior+o.tpex_prior)-1
    o["twse_change"]=o.twse/o.twse_prior-1
    q=o.merge(x[["day","margin"]],on="day")
    save(q,"margin_check")
    return x,q


SIGNALS=("PANIC","L100","STK","DLV","CONFIRM","DIP")
HORIZONS=(5,20,60)
START=pd.Timestamp("2012-01-01")
GAP=20


def segment(day):
    return "2012-16" if day.year<2017 else "2017-23" if day.year<2024 else "2024-26"


HALT=(pd.Timestamp("2025-06-11"),pd.Timestamp("2025-06-17"))  # 0050 one-to-four split, no trading


def etf(days):
    e=pd.read_csv(ETF,parse_dates=["date"]).set_index("date").sort_index()
    missing=days[~days.isin(e.index)]
    assert ((missing>=HALT[0])&(missing<=HALT[1])).all()
    e=e.reindex(days)
    for k in ["adj_close","adj_high","adj_low"]:
        e[k]=e[k].ffill()
    return e


def episodes(flag,gap=GAP):
    """Signal days with no signal of the same kind in the previous gap sessions."""
    idx=np.flatnonzero(np.asarray(flag,bool))
    return np.array([i for k,i in enumerate(idx) if k==0 or i-idx[k-1]>gap],int)


def forward(op,cl,i):
    """0050 bought at the next open: close returns after 5, 20, 60 sessions and the worst close in 60."""
    i=np.atleast_1d(i)
    T=len(cl)
    out={}
    for h in HORIZONS:
        ok=i+h<T
        y=np.full(len(i),np.nan)
        y[ok]=100*(cl[i[ok]+h]/op[i[ok]+1]-1)
        out[f"r{h}"]=y
    worst=np.full(len(i),np.nan)
    for n,k in enumerate(i):
        if k+60<T:
            worst[n]=100*(cl[k+1:k+61].min()/op[k+1]-1)
    out["worst"]=worst
    return out


def events(x):
    days=pd.DatetimeIndex(x.day)
    e=etf(days)
    op,cl=e.adj_open.to_numpy(),e.adj_close.to_numpy()
    rows=[]
    for f in SIGNALS:
        idx=episodes(x[f])
        idx=idx[days[idx]>=START]
        y=forward(op,cl,idx)
        for n,i in enumerate(idx):
            rows.append(dict(signal=f,day=days[i],segment=segment(days[i]),down=x.down.iat[i],run=x.run.iat[i],
                             fall=100*x.fall.iat[i],dd60=100*x.dd60.iat[i],margin10=100*x.margin10.iat[i],
                             **{k:v[n] for k,v in y.items()}))
    ev=pd.DataFrame(rows)
    allidx=np.flatnonzero(days>=START)
    every=pd.DataFrame(forward(op,cl,allidx)).assign(segment=[segment(d) for d in days[allidx]])
    base=every.groupby("segment").mean()
    base.loc[ALL]=every.drop(columns="segment").mean()
    ev["excess60"]=ev.r60-ev.segment.map(base.r60)
    ev["excess20"]=ev.r20-ev.segment.map(base.r20)
    return ev,base.rename_axis("segment").reset_index()


def summarize(ev,base):
    rows=[]
    b=base.set_index("segment")
    for f in SIGNALS:
        for seg in (*PERIODS,ALL):
            g=ev[ev.signal==f]
            g=g if seg==ALL else g[g.segment==seg]
            done=g.dropna(subset=["r60"])
            rows.append(dict(signal=f,segment=seg,n=len(g),n60=len(done),r5=g.r5.mean(),r20=g.r20.mean(),
                             r60=done.r60.mean(),median60=done.r60.median(),up60=100*done.r60.gt(0).mean() if len(done) else np.nan,
                             worst=done.worst.mean(),base20=b.at[seg,"r20"],base60=b.at[seg,"r60"],
                             excess20=g.excess20.mean(),excess60=done.excess60.mean(),
                             median_excess60=done.excess60.median()))
    s=pd.DataFrame(rows)
    q=s.set_index(["signal","segment"])
    verdict=[]
    for f in SIGNALS:
        parts=[q.at[(f,p),"excess60"] for p in PERIODS]
        ok=all(np.isfinite(v) and v>EPS for v in parts) and q.at[(f,ALL),"median_excess60"]>EPS
        verdict.append(dict(signal=f,rebound=bool(ok),**{f"excess60_{p}":v for p,v in zip(PERIODS,parts)},
                            median_excess60=q.at[(f,ALL),"median_excess60"]))
    return s,pd.DataFrame(verdict)


def masks(e,kind):
    o,h,l,c=(e[k].to_numpy() for k in ["adj_open","adj_high","adj_low","adj_close"])
    prior=np.r_[np.nan,c[:-1]]
    valid=np.isfinite(o)&(o>0)&(e.volume.to_numpy()>0)
    if kind=="opening":
        return valid&(o<1.09*prior),valid&(o>.91*prior)
    locked=h==l
    return valid&~(locked&(c>=prior*1.095)),valid&~(locked&(c<=prior*.905))


def entry_days(signal,buy,window=5):
    """First buyable open within window sessions after each signal day."""
    sig=np.atleast_2d(np.asarray(signal,bool))
    T=sig.shape[1]
    nxt=np.full(T+1,T)
    for i in range(T-1,-1,-1):
        nxt[i]=i if buy[i] else nxt[i+1]
    out=np.zeros_like(sig)
    for q,s in zip(*np.nonzero(sig)):
        d=nxt[min(s+1,T)]
        if d<T and d<=s+window:
            out[q,d]=True
    return out if np.ndim(signal)==2 else out[0]


def random_signals(dates,t0,counts,n):
    """Per seed, counts[p] distinct random signal days in each period p of this account."""
    seg=np.array([segment(d) if d>=START else "" for d in dates])
    idx=np.arange(len(dates))
    out=np.zeros((n,len(dates)),bool)
    for q in range(n):
        rng=np.random.default_rng(1000+q)
        for p in PERIODS:
            pool=np.flatnonzero((seg==p)&(idx>=t0)&(idx<len(dates)-1))
            if len(pool):
                out[q,rng.choice(pool,counts[p],replace=False)]=True
    return out


def hold_paths(key,kind,label,panic):
    """Layer paths with the dual-MA60 exit muted on PANIC days and the next 10 sessions."""
    b,_=r.pf.data.load(label)
    orig=r.g.market_arrays(b)
    close=b.c.ffill()
    bear=pd.read_pickle(r.r12.r10.CACHE/f"{key}.pkl")["flags"]["X_dual60"]
    dates,t0,t,paths,n,_=pd.read_pickle(prev.prev.CACHE/f"{key}_{kind}.pkl")
    assert dates.equals(b.index) and dates.equals(bear.index)
    arrays=orig if kind=="regular" else (*orig[:3],*r.open_masks(orig[0],close.shift().to_numpy()))
    quiet=pd.Series(np.asarray(panic,bool)).rolling(11,min_periods=1).max().astype(bool).to_numpy()
    muted=bear.to_numpy()&~quiet
    j=b.c.columns.get_indexer(t.stock)
    cl=close.to_numpy()
    out,changed=[],0
    for k in range(len(t)):
        e=t.entry.iat[k]
        y=prev.prev.trail_path(arrays,cl,muted,e,j[k],len(dates),.15)
        if len(y)!=len(paths[k]) or not np.allclose(y,paths[k],atol=1e-12,rtol=0):
            changed+=1
        out.append(y)
    return out,changed


def run_events():
    x=read("market",parse_dates=["day"])
    ev,base=events(x)
    s,v=summarize(ev,base)
    save(ev,"events")
    save(base,"baseline")
    save(s,"event_summary")
    save(v,"rebound")
    return ev,s,v


if __name__=="__main__":
    import sys
    if "events" in sys.argv:
        ev,s,v=run_events()
        pd.set_option("display.width",250)
        print(s.round(2).to_string(index=False))
        print(v.round(2).to_string(index=False))
    else:
        x,q=build()
        print(q[["official","twse_change","margin"]].corr().round(3))
        print(x[list(SIGNALS)].sum())
