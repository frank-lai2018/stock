"""Round 30. Strong stocks in three-day market pullbacks. See research/lin_round30/design.md."""
import numpy as np
import pandas as pd
import research_lin_round29 as prev

r=prev.r
s28=prev.prev
FULL,PERIODS,ALL=prev.FULL,prev.PERIODS,prev.ALL
OUT=prev.OUT.parent/"lin_round30"
CACHE=prev.CACHE.parent/"lin_round30"
SPLICE=pd.Timestamp("2016-06-01")
START=prev.START
LIQ=20e6
GAP=20
LOOK=60
EPS=1e-9


def save(df,name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.10f")


def read(name,**kw):
    return pd.read_csv(OUT/(name+".csv"),**kw)


def pullbacks():
    x=prev.read("market",parse_dates=["day"])
    tw=x.taiex
    up=(tw>tw.rolling(60,min_periods=40).mean()).shift(3,fill_value=False)
    flag=((x.run==3)&(x.fall<=-.02+EPS)&up).to_numpy()
    spaced=np.zeros(len(flag),bool)
    spaced[prev.episodes(flag,GAP)]=True
    return pd.DataFrame(dict(day=x.day,pullback=flag,spaced=spaced,fall=x.fall))


def bars():
    old,_=r.pf.data.load("old")
    new,_=r.pf.data.load("new")
    both=old.index[old.index>=SPLICE].intersection(new.index)
    cols=old.c.columns.intersection(new.c.columns)
    a,b=old.c.loc[both,cols],new.c.loc[both,cols]
    ok=a.notna()&b.notna()
    assert ((a==b)|~ok).all().all() and ok.to_numpy().sum()>0
    return pd.concat([old[old.index<SPLICE],new[new.index>=SPLICE]]).sort_index()


def cross_section(b,days,need_open):
    """One row per stock and pullback day with RS3, MOM, HELD and forward returns."""
    c,o,l=b.c.to_numpy(),b.o.to_numpy(),b.l.to_numpy()
    cf=b.c.ffill().to_numpy()
    liquid=(b.amt.rolling(20).mean()>=LIQ).to_numpy()
    T=len(b)
    pos=b.index.get_indexer(days)
    assert (pos>=0).all()
    rows=[]
    for day,s in zip(days,pos):
        if s<63:
            continue
        ok=liquid[s]&np.isfinite(c[s]+c[s-3]+c[s-63])&(c[s-3]>0)&(c[s-63]>0)
        if need_open:
            ok&=(s+1<T)&(np.nan_to_num(o[min(s+1,T-1)])>0)
        j=np.flatnonzero(ok)
        prior=np.nanmin(l[s-22:s-2,j],axis=0)
        recent=np.nanmin(l[s-2:s+1,j],axis=0)
        frame=dict(day=day,stock=b.c.columns[j],rs3=c[s,j]/c[s-3,j]-1,mom=c[s-3,j]/c[s-63,j]-1,
                   held=np.where(np.isfinite(prior+recent),recent>=prior,np.nan))
        if need_open:
            for h in (20,60):
                frame[f"f{h}"]=100*(cf[s+h,j]/o[s+1,j]-1) if s+h<T else np.full(len(j),np.nan)
        rows.append(pd.DataFrame(frame))
    x=pd.concat(rows,ignore_index=True)
    x["pct"]=x.groupby("day").rs3.rank(pct=True)
    x["quint"]=np.ceil(5*x.pct).clip(1,5).astype(int)
    x["mom3"]=x.groupby("day").mom.transform(lambda v:np.ceil(3*v.rank(pct=True))).clip(1,3).astype(int)
    x["rs_in_mom"]=x.groupby(["day","mom3"]).rs3.transform(lambda v:np.ceil(3*v.rank(pct=True))).clip(1,3).astype(int)
    return x


def episode_stats(x):
    rows=[]
    for day,g in x.groupby("day"):
        row=dict(day=day,segment=prev.segment(day),stocks=len(g))
        for h in (20,60):
            f=f"f{h}"
            if g[f].isna().all():
                continue
            e=g[f]-g[f].mean()
            q=e.groupby(g.quint).mean()
            row[f"spread{h}"]=q.get(5,np.nan)-q.get(1,np.nan)
            row[f"top{h}"]=q.get(5,np.nan)
            inner=[]
            for _,m in g.groupby("mom3"):
                em=(m[f]-g[f].mean()).groupby(m.rs_in_mom).mean()
                if 1 in em and 3 in em:
                    inner.append(em[3]-em[1])
            row[f"controlled{h}"]=np.mean(inner) if inner else np.nan
            known=g.held.notna()
            hh=e[known].groupby(g.held[known]).mean()
            row[f"held{h}"]=hh.get(1.,np.nan)-hh.get(0.,np.nan)
        rows.append(row)
    return pd.DataFrame(rows)


def summarize(ep):
    rows=[]
    for seg in (*PERIODS,ALL):
        g=ep if seg==ALL else ep[ep.segment==seg]
        row=dict(segment=seg,episodes=len(g))
        for k in ("spread","top","controlled","held"):
            for h in (20,60):
                v=g[f"{k}{h}"].dropna()
                row[f"{k}{h}"]=v.mean()
                row[f"{k}{h}_up"]=100*v.gt(0).mean() if len(v) else np.nan
                row[f"{k}{h}_n"]=len(v)
        rows.append(row)
    s=pd.DataFrame(rows)
    q=s.set_index("segment")
    lead=(all(q.at[p,"spread20"]>EPS for p in PERIODS) and q.at[ALL,"spread20_up"]>=60
          and all(q.at[p,"controlled20"]>EPS for p in PERIODS))
    return s,lead


def trade_features(t,dates,feature):
    """Most recent pullback within LOOK sessions up to the signal day; the stock's RS3 percentile and HELD then."""
    pb=pullbacks()
    days=pb.day[pb.pullback]
    pos=dates.get_indexer(days)
    keep=pos>=0
    days,pos=days[keep].to_numpy(),pos[keep]
    sig=t.i.to_numpy()
    k=np.searchsorted(pos,sig,side="right")-1
    ok=(k>=0)&(sig-pos[np.maximum(k,0)]<=LOOK)
    when=np.where(ok,days[np.maximum(k,0)],np.datetime64("NaT"))
    f=feature.set_index(["day","stock"])
    key=pd.MultiIndex.from_arrays([pd.to_datetime(when),t.stock.to_numpy()])
    got=f.reindex(key)
    return pd.DataFrame(dict(pullback=pd.to_datetime(when),pct=got.pct.to_numpy(),held=got.held.to_numpy()),index=t.index)


def prepare():
    OUT.mkdir(exist_ok=True)
    CACHE.mkdir(exist_ok=True)
    b=bars()
    pb=pullbacks()
    save(pb,"pullbacks")
    spaced=pd.DatetimeIndex(pb.day[pb.spaced&(pb.day>=START)])
    x=cross_section(b,spaced,True)
    save(x,"stocks")
    ep=episode_stats(x)
    save(ep,"episodes")
    s,lead=summarize(ep)
    save(s.assign(lead=lead),"event_summary")
    every=pd.DatetimeIndex(pb.day[pb.pullback])
    rank=cross_section(b,every,False)
    rank.to_pickle(CACHE/"rank_universe.pkl")
    out=[]
    for key,*_ in r.pf.ACCOUNTS:
        for kind in (["regular","opening"] if key==FULL else ["regular"]):
            dates,t0,t,n,variants=pd.read_pickle(s28.CACHE/f"{key}_{kind}_16.pkl")
            assert pd.Index(t.i).equals(pd.Index(t.entry-1))
            f=trade_features(t,dates,rank)
            f.to_pickle(CACHE/f"features_{key}_{kind}.pkl")
            if kind=="regular":
                ret=100*np.array([y[-1]-1 for y in variants["Layer"]])
                out.append(t[["day","stock","tier","segment"]].assign(key=key,ret=ret,**f))
    trades=pd.concat(out,ignore_index=True)
    save(trades,"trades")
    return s,lead,trades


def trade_summary(trades):
    rows=[]
    z=trades.dropna(subset=["pct"]).copy()
    z["quint"]=np.ceil(5*z.pct).clip(1,5).astype(int)
    for seg in (*PERIODS,ALL):
        g=z if seg==ALL else z[z.segment==seg]
        q=g.groupby("quint").ret
        total=len(trades if seg==ALL else trades[trades.segment==seg])
        row=dict(segment=seg,trades=total,known=len(g),share=100*len(g)/max(1,total))
        for qq in range(1,6):
            row[f"q{qq}"]=q.mean().get(qq,np.nan)
            row[f"n{qq}"]=int(q.size().get(qq,0))
            row[f"big{qq}"]=100*g[g.quint==qq].ret.ge(50).mean() if (g.quint==qq).any() else np.nan
        row["spread"]=row["q5"]-row["q1"]
        h=g.dropna(subset=["held"])
        row["held_gap"]=h[h.held==1].ret.mean()-h[h.held==0].ret.mean()
        rows.append(row)
    return pd.DataFrame(rows)


if __name__=="__main__":
    s,lead,trades=prepare()
    save(trade_summary(trades),"trade_summary")
    pd.set_option("display.width",250)
    print(s.round(2).to_string(index=False))
    print("lead",lead)
    print(trade_summary(trades).round(2).to_string(index=False))
