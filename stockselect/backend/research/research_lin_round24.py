"""Round 24. See research/lin_round24/design.md for timing, exclusions and decision gates."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import research_lin_round23 as prev

r = prev.r
OUT = prev.OUT.parent / "lin_round24"
CACHE = prev.CACHE.parent / "lin_round24"
FULL, PERIODS, ALL = prev.FULL, prev.PERIODS, prev.ALL
EPS = prev.EPS
NOW = ("A","S","B","D","N","L","H","W","AB")
LATER = ("K","V","KV","P","U","F")
RANKS = {"Layer":(None,0), "LateBurst":("burst",-1), "EarlyA":("A",1), "EarlyB":("B",1),
         "EarlyAB":("AB",1),"LateS":("S",-1),"LateD":("D",-1),"LateN":("N",-1),
         "LateH":("H",-1),"LateW":("W",-1),"ExceptA":("except_a",-1)}
WAITS = ("Wait","WaitK","WaitKV")
EXITS = ("ExitF","ExitP")
RULES = (*RANKS,*WAITS,*EXITS)


def save(df,name):
    df.to_csv(OUT / (name+".csv"), index=False, encoding="utf-8-sig", float_format="%.10f")


def at_close(o,h,l,c,y,vol,foreign,ret20,prior):
    span = h-l
    ok = np.isfinite(o+h+l+c+y) & (span>0) & (y>0)
    strong = (c-o >= .04*y-EPS) & (h-c <= .20*span+EPS)
    shadow = (h-np.maximum(o,c))*3 >= span-EPS
    a = np.where(ok,strong,np.nan)
    s = np.where(ok,shadow,np.nan)
    assert not np.any((a==1)&(s==1))
    ratio = np.divide(foreign*100,vol,out=np.full(len(c),np.nan),
                      where=np.isfinite(foreign+vol)&(vol>0)&(np.abs(foreign)<=vol))
    buy = np.where(np.isfinite(ratio),ratio>=10,np.nan)
    sell = np.where(np.isfinite(ratio),ratio<=-10,np.nan)
    stall = np.where(np.isfinite(c+y),c<=y,np.nan)
    valid = np.isfinite(prior).all(axis=1)&np.isfinite(ret20)
    again = (prior>=3).any(axis=1)
    high = ret20>=30
    low_first = np.where(valid,~high & ~again,np.nan)
    hot_repeat = np.where(valid,high & again,np.nan)
    warning = (s==1)|(sell==1)|(stall==1)|(hot_repeat==1)
    return dict(A=a,S=s,B=buy,D=sell,N=stall,L=low_first,H=hot_repeat,W=warning.astype(float),
                AB=a*buy, foreign_pct=ratio,
                candle=np.select([~ok,(a==1)&(c==h),a==1,s==1],
                                 ["flat","top","strong","shadow"],default="other"),
                flow=np.select([~np.isfinite(ratio),buy==1,sell==1],["missing","buy","sell"],default="middle"),
                position=np.select([~valid,high&again,high,again],
                                   ["missing","high_repeat","high_first","low_repeat"],default="low_first"))


def at_three(c,v,signal,volume,line):
    ok = (np.isfinite(c+v)&(c>0)&(v>0)).all(axis=1)
    hold = (c>=line[:,None]).all(axis=1)
    shrink = v.mean(axis=1)<=.60*volume
    up = c[:,-1]>signal
    fails = c[:,-1]<line
    flags = dict(K=hold,V=shrink,KV=hold&shrink,P=(c<=signal[:,None]).all(axis=1),U=up&shrink,F=fails)
    return {k:np.where(ok,val,np.nan) for k,val in flags.items()}


def features(t,b,f):
    i,j = t.i.to_numpy(), b.c.columns.get_indexer(t.stock)
    assert i.min()>=40 and j.min()>=0
    c,v = b.c.to_numpy(),b.vol.to_numpy()
    ceiling = b.h.resample("W-SUN").max().rolling(12).max().shift()
    line = ceiling.to_numpy()[ceiling.index.get_indexer(t.day+pd.Timedelta(days=3)),j]
    assert (c[i,j]>line).all()
    ratio = (b.vol/b.vol.shift().rolling(20).mean()).to_numpy()
    prior = ratio[i[:,None]-np.arange(1,21),j[:,None]]
    vals = at_close(b.o.to_numpy()[i,j],b.h.to_numpy()[i,j],b.l.to_numpy()[i,j],
                    c[i,j],c[i-1,j],v[i,j],f[i,j],t.ret20.to_numpy(),prior)
    obs = i[:,None]+np.arange(1,4)
    ix = (np.minimum(obs,len(c)-1),j[:,None])
    after = at_three(np.where(obs<len(c),c[ix],np.nan),v[ix],c[i,j],v[i,j],line)
    for k,val in {**vals,**after}.items():
        t[k] = val
    t["except_a"] = t.A.ne(1)
    t["line"] = line
    return t,j


def delayed(t,j,dates,arrays,close,bear):
    o,_,_,enter,_ = arrays
    i=t.i.to_numpy()
    ok=(i+4<len(dates)) & t.burst.eq(1).to_numpy() & t.K.notna().to_numpy()
    ix=np.flatnonzero(ok)
    ix=ix[enter[i[ix]+4,j[ix]] & ~bear[i[ix]+3]]
    base=t.iloc[ix].copy()
    base["i"]=i[ix]+3
    base["j"]=j[ix]
    base["day"]=dates[base.i]
    y,paths=r.prev.r11.build_paths(base,arrays,close,bear_exit=bear,horizon=None,gain=None,loss=.20,trail=.15)
    # Keep original stock keys in the mixed account; only market arrays use local tech column indices.
    assert np.array_equal(y.entry,i[ix]+4)
    t["can_delay"]=False
    t.loc[ix,"can_delay"]=True
    for col in ("obs_return","d20","d120","d117","now_common"):
        t[col]=np.nan
    t.loc[ix,"obs_return"]=o[i[ix]+4,j[ix]]/o[i[ix]+1,j[ix]]-1
    for seg,_,_,z in r.pf.SEGMENTS:
        if seg not in PERIODS:
            continue
        hi = dates.searchsorted(pd.Timestamp(z))
        mask = (t.segment.to_numpy()[ix]==seg)&(i[ix]+4+120<=hi)
        for h in (20,117,120):
            t.loc[ix[mask],f"d{h}"]=[paths[k][min(h,len(paths[k]))-1]-1 for k in np.flatnonzero(mask)]
    t["now_common"]=t.net120.where(t.d120.notna())
    return {k:(row.entry,row.exit,row.ret,path) for k,row,path in zip(ix,y.itertuples(),paths)}


def exits(t,j,arrays,paths):
    o,_,_,_,sell=arrays
    changes={}
    for k in np.flatnonzero(t.burst.eq(1)&(t.F.eq(1)|t.P.eq(1))):
        e=t.entry.iat[k]
        last=t.exit.iat[k]
        day=e+3
        while day<=last and not sell[day,j[k]]:
            day+=1
        if day>last:
            continue
        ret=o[day,j[k]]*.999/(o[e,j[k]]*1.001)-1-.006
        path=paths[k][:day-e+1].copy()
        path[-1]=1+ret
        changes[k]=(e,day,ret,path)
    return changes


def prepare():
    for key,label,*_ in r.pf.ACCOUNTS:
        b,chips=r.pf.data.load(label)
        arrays=r.g.market_arrays(b)
        close=b.c.ffill()
        flag=pd.read_pickle(r.r12.r10.CACHE/f"{key}.pkl")["flags"]["X_dual60"]
        assert flag.index.equals(b.index)
        for mode in ("regular","opening"):
            if mode=="opening" and key!=FULL:
                continue
            dates,t0,base,paths,n=prev.r22.prev.load(key,"tech",mode)
            t=pd.read_pickle(prev.CACHE/f"{key}_{mode}.pkl").reset_index(drop=True)
            assert dates.equals(b.index) and base[["stock","r9_idx","i"]].equals(t[["stock","r9_idx","i"]])
            t,j=features(t,b,chips["f_net"])
            bars=arrays if mode=="regular" else (*arrays[:3],*r.open_masks(arrays[0],close.shift().to_numpy()))
            waits=delayed(t,j,dates,bars,close.to_numpy(),flag.to_numpy())
            out=exits(t,j,bars,paths)
            pd.to_pickle((dates,t0,t,paths,n,waits,out),CACHE/f"{key}_{mode}.pkl")
            print(key,mode,len(t),len(waits),len(out),flush=True)


def strategy(t,paths,waits,out,rule,drops=()):
    burst=t.burst.eq(1).to_numpy()
    keep=~t.stock.isin(drops).to_numpy()
    rank=2.*t.tier.to_numpy()
    updated={}
    if rule in RANKS:
        flag,sign=RANKS[rule]
        if flag:
            rank+=sign*(burst&t[flag].eq(1).to_numpy())
    elif rule in WAITS:
        valid=t.can_delay.to_numpy().copy()
        if rule!="Wait":
            valid &= t[rule[4:]].eq(1).to_numpy()
        keep &= ~burst | valid
        updated=waits
    elif rule in EXITS:
        updated={k:value for k,value in out.items() if t[rule[-1]].iat[k]==1}
    else:
        raise ValueError(rule)
    ix=np.flatnonzero(keep)
    sub=t.loc[ix,["engine","entry","exit","ret","j","prio","r9_idx"]].copy()
    legs=[paths[k] for k in ix]
    change=np.zeros(len(ix),bool)
    for p,k in enumerate(ix):
        if k in updated:
            e,z,ret,path=updated[k]
            change[p]=True
            sub.at[k,"entry"]=e
            sub.at[k,"exit"]=z
            sub.at[k,"ret"]=ret
            legs[p]=path
    assert np.array_equal(sub.exit-sub.entry+1,[len(path) for path in legs])
    return sub.reset_index(drop=True),legs,rank[ix],change


def tasks():
    return [(key,mode,v) for key,*_ in reversed(r.pf.ACCOUNTS)
            for mode in prev.MODES if key==FULL or mode=="regular" for v in RULES]


def sim_path(task):
    return CACHE / ("sim_"+"_".join(task)+".pkl")


def simulate(task):
    key,mode,v=task
    kind="regular" if mode=="exclude5" else mode
    dates,t0,t,paths,n,waits,out=pd.read_pickle(CACHE/f"{key}_{kind}.pkl")
    drops=()
    if mode=="exclude5":
        drops=pd.read_csv(prev.r22.prev.OUT/"excluded.csv",dtype={"stock":str}).stock
    sub,legs,rank,change=strategy(t,paths,waits,out,v,drops)
    spans=[(seg,*dates.searchsorted(pd.to_datetime([a,z])),a,z)
           for seg,k,a,z in r.pf.SEGMENTS if k==key and (mode=="regular" or seg==FULL)]
    rid,ret,entry=sub.r9_idx.to_numpy(),sub.ret.to_numpy(),sub.entry.to_numpy()
    rows=[]
    for seed in range(r.N):
        sub["prio"]=rank+np.random.default_rng(seed).random(n)[rid]
        eq,fills=r.pf.run_account(sub,legs,len(dates),10,np.random.default_rng(seed),"rank",("E2",),t0=t0)
        ids=np.array([k for k,_,_ in fills],int)
        weights=np.array([a for _,_,a in fills])
        assert abs(eq[-1]-1-weights@ret[ids])<EPS
        for seg,lo,hi,a,z in spans:
            used=ids[(entry[ids]>=lo)&(entry[ids]<hi)]
            rows.append(dict(mode=mode,variant=v,seed=seed,segment=seg,entries=len(used),
                             adjusted=int(change[used].sum()),**r.pf.seg_metrics(eq,dates,a,z)))
    pd.DataFrame(rows).to_pickle(sim_path(task))
    print(*task,flush=True)


def run_accounts(workers=6):
    with ProcessPoolExecutor(workers) as pool:
        list(pool.map(simulate,tasks()))


def episodes():
    frames=[]
    for key,*_ in r.pf.ACCOUNTS:
        dates,_,t,*_=pd.read_pickle(CACHE/f"{key}_regular.pkl")
        x=t[t.burst==1].copy()
        x["entry_day"]=dates[x.entry]
        x["delay_day"]=dates[x.i+4].where(x.can_delay)
        for seg,g in x.groupby("segment"):
            for h,name in [(1,"clean_now"),(4,"clean_delay")]:
                sub=g[g.net120.notna()] if h==1 else g[g.d120.notna()]
                x.loc[sub.index,name]=prev.r22.prev.nonoverlap(sub.stock.to_numpy(),sub.i.to_numpy()+h)
        frames.append(x)
    return pd.concat(frames,ignore_index=True)


def describe(df,clock):
    y=df.y
    out=dict(n=len(y), stocks=df.stock.nunique(), n50=int((y>=.5).sum()), n100=int((y>=1).sum()),
             nloss=int((df.z<=-.1).sum()), loss=df.loss.mean(), hit=df.hit.mean(), double=100*(y>=1).mean(),
             avg=100*y.mean(), med=100*y.median(), clean_n=int(df.clean.sum()),
             clean_hit=df.hit[df.clean].mean(),clean_loss=df.loss[df.clean].mean())
    if clock=="delay":
        out.update(observed=100*df.obs_return.mean(),same_end_now=100*df.now_common.mean(),
                   same_end_delay=100*df.d117.mean(), same_end_gap=100*(df.d117-df.now_common).mean())
    return out


def event_frame(x,clock):
    y,z=("net120","net20_path") if clock=="now" else ("d120","d20")
    d=x[x[y].notna()].copy()
    d["y"],d["z"]=d[y],d[z]
    d["clean"]=d["clean_"+clock].astype(bool)
    d["hit"]=100.*(d.y>=.50)
    d["loss"]=100.*(d.z<=-.10)
    assert d.z.notna().all()
    return d


def contrast(d,flag):
    v=d[d[flag].notna()]
    a,b=v[v[flag]==1],v[v[flag]==0]
    out=dict(n=len(a),control=len(b))
    for k in ("hit","loss"):
        tab=v.groupby(["day",flag])[k].mean().unstack().reindex(columns=[0,1]).dropna()
        out.update({f"gap_{k}":a[k].mean()-b[k].mean(),
                    f"clean_{k}":a.loc[a.clean,k].mean()-b.loc[b.clean,k].mean(),
                    f"date_{k}":(tab[1]-tab[0]).mean(),"days":len(tab)})
    return out


def direction(g,metric):
    a=g.set_index("segment")
    parts=a.loc[list(PERIODS)]
    full=a.loc[ALL]
    if parts[["n","control"]].min().min()<30 or full.days<30:
        return "small"
    delta=np.r_[parts["gap_"+metric],full["date_"+metric],full["clean_"+metric]]
    if (delta>EPS).all():
        return "higher"
    if (delta<-EPS).all():
        return "lower"
    return "mixed"


def event_reports():
    x=episodes()
    cols=["segment","day","stock","tier","entry_day","delay_day","line","vol_ratio","foreign_pct","ret20",
          "candle","flow","position",*NOW,*LATER,"net20_path","net120","obs_return","can_delay","d20",
          "d120","d117","now_common","clean_now","clean_delay"]
    save(x[cols],"episodes")
    rows,comp=[],[]
    for clock,flags in [("now",NOW),("delay",LATER)]:
        w=event_frame(x,clock)
        for seg in (*PERIODS,ALL):
            d=w if seg==ALL else w[w.segment==seg]
            def add(test,group,block):
                rows.append(dict(clock=clock,segment=seg,test=test,group=group,**describe(block,clock)))
            add("all","all",d)
            if clock=="now":
                for test in ("candle","flow","position"):
                    for name,block in d.groupby(test):
                        add(test,name,block)
            else:
                for (k,v),block in d.groupby(["K","V"]):
                    add("cross",f"K{int(k)}V{int(v)}",block)
            for flag in flags:
                for value,name in [(1,"yes"),(0,"no")]:
                    add(flag,name,d[d[flag]==value])
                comp.append(dict(clock=clock,segment=seg,test=flag,**contrast(d,flag)))
    e,c=pd.DataFrame(rows),pd.DataFrame(comp)
    gates=pd.DataFrame([dict(test=k,hit=direction(g,"hit"),loss=direction(g,"loss"))
                         for k,g in c.groupby("test")])
    save(e,"events")
    save(c,"contrasts")
    save(gates,"event_verdict")
    print(e[(e.segment==ALL)&(e.group!="no")].round(2).to_string(index=False))
    print(c[c.segment==ALL].round(2).to_string(index=False))
    print(gates.to_string(index=False))


def verify(df):
    old=pd.read_csv(prev.OUT/"seeds.csv")
    ids=["mode","variant","segment","seed"]
    cols=["total","cagr","mdd","sharpe","entries"]
    refs=["Layer","LateBurst"]
    def take(frame):
        return frame[frame.variant.isin(refs)].set_index(ids)[cols].sort_index()
    pd.testing.assert_frame_equal(take(df),take(old),check_exact=False,rtol=0,atol=EPS)


def compare(df):
    rows=[]
    for (mode,seg),block in df.groupby(["mode","segment"]):
        groups={k:g.set_index("seed").sort_index() for k,g in block.groupby("variant")}
        for v in RULES:
            x=groups[v]
            assert list(x.index)==list(range(r.N))
            row=dict(mode=mode,segment=seg,variant=v,
                     **x[["cagr","mdd","sharpe","entries","adjusted"]].median().to_dict())
            for base,suffix in [("Layer",""),("LateBurst","_late")]:
                gain=prev.paired(x.cagr,groups[base].cagr)
                risk=prev.paired(x.mdd,groups[base].mdd)
                row.update({"gain"+suffix:gain.median(),"beat"+suffix:100*(gain>0).mean(),
                            "risk"+suffix:risk.median()})
                if not suffix:
                    row.update(p05=gain.quantile(.05),p95=gain.quantile(.95))
            rows.append(row)
    return pd.DataFrame(rows)


def verdict(acc):
    rows=[]
    for v in RULES[1:]:
        x=acc[acc.variant==v]
        a=x[x["mode"]=="regular"].set_index("segment")
        f=a.loc[FULL]
        criteria=dict(gain=f.gain>0,beat=f.beat>=75,risk=f.risk>=0,
                      periods=a.loc[list(PERIODS)].gain.ge(0).all(),
                      opening=x[x["mode"]=="opening"].gain.item()>0)
        rows.append(dict(variant=v,passed=all(criteria.values()),
                         failed="|".join(k for k,val in criteria.items() if not val),**criteria))
    return pd.DataFrame(rows)


def account_reports():
    data=pd.concat([pd.read_pickle(sim_path(task)) for task in tasks()],ignore_index=True)
    verify(data)
    a=compare(data)
    v=verdict(a)
    save(data,"seeds")
    save(a,"accounts")
    save(v,"verdict")
    print(a[(a["mode"]=="regular")&(a.segment==FULL)].round(3).to_string(index=False))
    print(a.pivot(index="variant",columns=["mode","segment"],values="gain").round(2))
    print(v.to_string(index=False))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage",choices=["all","prepare","events","simulate","accounts"],default="all")
    parser.add_argument("--workers",type=int,default=6)
    args=parser.parse_args()
    CACHE.mkdir(exist_ok=True)
    for stage,fn in [("prepare",prepare),("events",event_reports),("simulate",lambda:run_accounts(args.workers)),
                     ("accounts",account_reports)]:
        if args.stage in ("all",stage):
            fn()
