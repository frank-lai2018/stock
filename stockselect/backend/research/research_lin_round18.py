"""Round 18: fixed defense levels and confirmation rules, research only."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_round17 as r17

pf, FULL = r17.pf, r17.FULL
OUT = Path(__file__).resolve().parents[1]/"research"/"lin_round18"
CACHE = r17.CACHE.parent/"lin_round18"
LEVELS = dict(L="訊號日低點", W="當週低點", M="突破實體中點", P="原壓力", S="前波低點")
RULES = dict(I="盤中觸價", C="收盤跌破", D="連兩收跌破", V="爆量長黑收破", F="週收盤跌破")
MAIN = dict(day="L",week="W")
SEGS = ("2012-16","2017-23","2024-26",FULL)


def save(df,name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.8f")


def pivot_price(low):
    # A pivot at t-2 first becomes observable on t.
    v = low.shift(2)
    around = [low.shift(k) for k in (0,1,3,4)]
    confirmed = v.where((v<around[0]) & (v<around[1]) & (v<around[2]) & (v<around[3]))
    return confirmed.ffill(limit=58)


def levels(b, pool, sub, pivot):
    i,j = sub.i.to_numpy(), sub.j.to_numpy()
    week = b.index.to_period("W-SUN")
    low = b.l.groupby(week).cummin().to_numpy()[i,j]
    if pool=="week":
        pressure = r17.week_levels(b)[0][i,j]
        # Expanding prefix only. First valid open never changes later in the week.
        opening = b.o.groupby(week).transform("first").to_numpy()[i,j]
        assert np.isfinite(b.o.to_numpy()[i,j]).all()
    else:
        pressure = b.h.shift().rolling(60).max().to_numpy()[i,j]
        opening = b.o.to_numpy()[i,j]
    c = b.c.to_numpy()[i,j]
    assert (c>pressure).all() and (c>opening).all()
    lines = dict(L=b.l.to_numpy()[i,j],W=low,M=(opening+c)/2,P=pressure,S=pivot[i,j])
    return {k:np.where(c>=v,v,np.nan) for k,v in lines.items()}


def week_end(dates):
    w = dates.to_period("W-SUN")
    return np.r_[w[:-1]!=w[1:],False]


def first_index(hit, ids, times, n, missing):
    out = np.full(n,missing,dtype=int)
    np.minimum.at(out,ids[hit],times[hit])
    return out


def scan(sub, line, o, low, close, volume_black, friday, sell, calendar):
    """Find first evidence while holding. Decisions after close cannot alter the same bar."""
    n,T = len(sub),len(o)
    e,ex,j = [sub[col].to_numpy() for col in ("entry","exit","j")]
    size = ex-e+1
    ids = np.repeat(np.arange(n),size)
    t = np.arange(len(ids)) + (e-size.cumsum()+size)[ids]
    col,level = j[ids],line[ids]
    under = close[t,col]<level
    two = under & (t>e[ids]) & (close[t-1,col]<level)
    hits = dict(C=under,D=two,V=under & volume_black[t,col],F=under & friday[t])
    out = {}
    for k, hit in hits.items():
        signal = first_index(hit,ids,t,n,T)
        out[k] = calendar[np.minimum(signal+1,T),j]
    done = sub.closed.to_numpy()
    event = (low[t,col]<level) & ((t<ex[ids]) | ~done[ids])
    out["event"] = first_index(event,ids,t,n,T)
    # Intraday can be activated on the original exit day unless an opening sale takes precedence.
    touch = first_index(low[t,col]<=level,ids,t,n,T)
    out["I"] = calendar[touch,j]
    out["delayed"] = out["I"]>touch
    return out


def adjusted(sub, legs, line, info, rule, o):
    """Truncate a baseline price path only if the new sale precedes the old one."""
    n = len(sub)
    e,j,ex = (sub[col].to_numpy() for col in ("entry","j","exit"))
    proposed = info[rule]
    enabled = np.isfinite(line)
    keep = np.ones(n,bool)
    if rule=="I":
        keep = ~enabled | (o[e,j]>line)
        enabled &= line>sub.stop.to_numpy()
    # Original hard stop during the session can be preceded by an opening exit.
    before = (proposed < ex) | ((proposed==ex) & (sub.reason.eq("stop").to_numpy() | ~sub.closed.to_numpy()))
    change = before & enabled & keep
    result = sub.copy()
    result.loc[change,"exit"] = proposed[change]
    result.loc[change,"closed"] = True
    result.loc[change,"reason"] = "defense"
    paths = []
    for idx in np.flatnonzero(keep):
        path = legs[idx][0]
        if change[idx]:
            end = proposed[idx]
            price = o[end,j[idx]]
            if rule=="I" and not info["delayed"][idx]:
                price = min(price,line[idx])
            path = path[:end-e[idx]+1].copy()
            path[-1] = price*.999/(o[e[idx],j[idx]]*1.001)-.006
        paths.append(path)
    return result[keep].reset_index(drop=True),paths


def next_sale(sell):
    n,m = sell.shape
    i = np.where(sell,np.arange(n)[:,None],n).astype(np.int32)
    return np.vstack((np.minimum.accumulate(i[::-1],axis=0)[::-1],np.full((1,m),n,dtype=np.int32)))


def event_frame(sub,line,first,dates,data,pool,key,level):
    c,o,ratio,heavy,base = data
    T = len(dates)
    use = np.flatnonzero(first<T)
    t = first[use]
    j = sub.j.to_numpy()[use]
    v = line[use]
    d = dates[t]
    # Keep a fixed clock for price classification. Never carry a quote forward.
    def at(x,k):
        return np.where(t+k<T,x[np.minimum(t+k,T-1),j],np.nan)
    def complete(k):
        return (t+k<T) & ((key=="2012-16") | (d.year>=2024) | (dates[np.minimum(t+k,T-1)].year<2024))
    quotes = np.column_stack([at(c,k) for k in range(6)])
    above = quotes>=v[:,None]
    valid = complete(5) & np.isfinite(quotes).all(axis=1)
    recovery = np.where(above.any(axis=1),above.argmax(axis=1),6)
    day1 = np.select([above[:,0],above[:,1]],["same","next"],default="below")
    relvol = at(ratio,0)
    group = np.select([~np.isfinite(relvol),relvol<=.8,relvol>=1.5],["missing","thin","high"],default="normal")
    raw = at(o,22)/at(o,2)-1
    ok = complete(22) & np.isfinite(quotes[:,:2]).all(axis=1) & np.isfinite(raw)
    return pd.DataFrame(dict(pool=pool,level=level,day=d,stock=sub.stock.to_numpy()[use],
                       entry=dates[sub.entry.to_numpy()[use]],support=v,first_close=quotes[:,0],
                       next_close=quotes[:,1],valid=valid,recovery=np.where(valid,recovery,-1),
                       held5=valid & above[:,5],state=day1,volume=group,heavy=heavy[t,j],
                       raw=np.where(ok,raw,np.nan),excess=np.where(ok,raw-base[t],np.nan)))


def prepare(source):
    key,label,*_ = source
    b = pd.read_pickle(r17.r16.CACHE/(label+".pkl"))
    o,_,low,_,sell = r17.g.market_arrays(b)
    c = b.c.to_numpy()
    liquid = b.amt.rolling(20).mean()>=20e6
    base = (b.o.shift(-22)/b.o.shift(-2)-1).where(liquid.shift(-1,fill_value=False)).mean(axis=1).to_numpy()
    ratio = (b.vol/b.vol.shift().rolling(20).mean()).to_numpy()
    heavy = (ratio>=1.5) & ((b.o-b.c+1e-10>=.04*b.c.shift()).to_numpy())
    pivot = pivot_price(b.l).to_numpy()
    calendar = next_sale(sell)
    events,coverage = [],[]
    for pool in MAIN:
        dates,t0,sub,legs,length,_ = pd.read_pickle(r17.CACHE/f"{key}_{pool}_0.pkl")
        assert dates.equals(b.index)
        lines = levels(b,pool,sub,pivot)
        def cache(variant,frame,prices):
            pd.to_pickle((dates,t0,frame,prices,length),CACHE/f"{key}_{pool}_{variant}.pkl")
        cache("base",sub,[x[0] for x in legs])
        for lvl,line in lines.items():
            info = scan(sub,line,o,low,c,heavy,week_end(dates),sell,calendar)
            events.append(event_frame(sub,line,info["event"],dates,(c,o,ratio,heavy,base),pool,key,lvl))
            for rule in RULES:
                code = lvl+rule
                tc,paths = adjusted(sub,legs,line,info,rule,o)
                if code==MAIN[pool]+"I":
                    _,_,prev,prices,_,_ = pd.read_pickle(r17.CACHE/f"{key}_{pool}_1.pkl")
                    for col in ("entry","j","exit","closed"):
                        np.testing.assert_array_equal(tc[col].to_numpy(),prev[col].to_numpy())
                    np.testing.assert_allclose(np.concatenate(paths),np.concatenate([a[0] for a in prices]),
                                               rtol=0,atol=1e-12)
                coverage.append(dict(account=key,pool=pool,variant=code,candidates=len(sub),
                                     has_level=np.isfinite(line).sum(),skipped=len(sub)-len(tc),
                                     changed=tc.reason.eq("defense").sum()))
                cache(code,tc,paths)
    print("prepared",key,flush=True)
    return pd.concat(events,ignore_index=True),pd.DataFrame(coverage)


def simulate(task):
    key,pool,code = task
    dates,t0,sub,paths,length = pd.read_pickle(CACHE/f"{key}_{pool}_{code}.pkl")
    e,ex,rid,closed = [sub[k].to_numpy() for k in ("entry","exit","r9_idx","closed")]
    extra = sub.reason.eq("defense").to_numpy()
    rank = sub.prio.to_numpy().astype(float)
    final = np.array([p[-1] for p in paths])
    spans = [(seg,*dates.searchsorted(pd.to_datetime([a,z])),a,z)
             for seg,k,a,z in pf.SEGMENTS if k==key]
    rows = []
    for seed in range(r17.N):
        sub["prio"] = rank+np.random.default_rng(seed).random(length)[rid]
        eq,fills = pf.run_account(sub,paths,len(dates),10,np.random.default_rng(seed),"rank",("E2",),t0=t0)
        ids = np.array([x[0] for x in fills],dtype=int)
        alloc = np.array([x[2] for x in fills])
        assert abs(eq[-1]-1-alloc@(final[ids]-1))<1e-9
        invested = r17.exposure(eq,ids,alloc,e,ex,closed,e,e,(1.,0.,0.),final)
        for seg,lo,hi,a,z in spans:
            sales = ids[(ex[ids]>=lo)&(ex[ids]<hi)&closed[ids]]
            rows.append(dict(pool=pool,variant=code,segment=seg,seed=seed,**pf.seg_metrics(eq,dates,a,z),
                             entries=((e[ids]>=lo)&(e[ids]<hi)).sum(),defenses=extra[sales].sum(),
                             invested=invested[lo:hi].mean()))
    df = pd.DataFrame(rows)
    if code in ("base",MAIN[pool]+"I"):
        ref = pd.read_csv(r17.OUT/"seeds.csv")
        ref = ref[(ref.pool==pool)&(ref.variant==("full" if code=="base" else "full_K")) &
                  ref.segment.isin(df.segment)]
        cols = ["cagr","mdd","sharpe","entries","invested"]
        def aligned(frame):
            return frame.set_index(["segment","seed"]).sort_index()[cols]
        pd.testing.assert_frame_equal(aligned(df),aligned(ref),check_exact=False,rtol=0,atol=1e-6)
    df.to_pickle(CACHE/f"sim_{key}_{pool}_{code}.pkl")
    return task


VARIANTS = ["base"]+[x+y for x in LEVELS for y in RULES]
TASKS = [(key,pool,v) for key,*_ in pf.ACCOUNTS for pool in MAIN for v in VARIANTS]


def accounts(workers):
    with ProcessPoolExecutor(max_workers=workers) as executor:
        for n,task in enumerate(executor.map(simulate,TASKS),1):
            if n%10==0 or n==len(TASKS):
                print("accounts",n,task,flush=True)


def recovery_stats(g):
    valid = g[g.valid]
    k = valid.recovery
    return dict(events=len(g),complete=len(k),same=k.eq(0).sum(),next_day=k.eq(1).sum(),
                later=k.between(2,5).sum(),persistent=k.eq(6).sum(),quick=100*k.le(1).mean(),
                reclaimed=100*k.lt(6).mean(),above5=100*valid.held5.mean(),
                lost_again=100*(k.lt(6)&~valid.held5).mean())


def trimmed(x):
    values = np.sort(x.to_numpy())
    tail = len(x)//20
    return values[tail:len(x)-tail].mean()


def events_summary(events):
    counts,post = [],[]
    for seg in SEGS:
        year = events.day.dt.year
        bounds = {"2012-16":(2012,2016),"2017-23":(2017,2023),"2024-26":(2024,2026),FULL:(2017,2026)}
        for (pool,level),g in events[year.between(*bounds[seg])].groupby(["pool","level"]):
            keys = dict(pool=pool,segment=seg,level=level)
            counts.append(dict(**keys,**recovery_stats(g)))
            for state,x in g.groupby("state"):
                cuts = [("all",x),("black",x[x.heavy]),*x.groupby("volume")]
                for vol,s in cuts:
                    obs = s.dropna(subset=["excess"])
                    if obs.empty:
                        continue
                    # Use initial event date as the cluster, including when several cohorts overlap.
                    d = obs.groupby("day")[["raw","excess"]].mean()
                    post.append(dict(**keys,state=state,volume=vol,signals=len(obs),days=len(d),
                                     raw=100*d.raw.mean(),excess=100*d.excess.mean(),
                                     median=100*d.excess.median(),trim=100*trimmed(d.excess),
                                     positive=100*(d.excess>0).mean(),
                                     **recovery_stats(s)))
    return pd.DataFrame(counts),pd.DataFrame(post)


def events_report():
    packs = [pd.read_pickle(CACHE/(key+".pkl")) for key,*_ in pf.ACCOUNTS]
    events = pd.concat([p[0] for p in packs],ignore_index=True)
    events["volume"] = events.volume.replace("NA","missing")
    counts,post = events_summary(events)
    save(counts,"recovery")
    save(post,"forward")
    save(pd.concat([p[1] for p in packs],ignore_index=True),"coverage")
    save(events[(events.pool=="week")&(events.level=="W")],"week_events")


def decision(group):
    a = group.set_index("segment")
    return bool(a.loc[FULL,"gain"]>1e-8 and a.loc[FULL,"risk"]>=-1e-8 and
                a.loc[["2017-23","2024-26"],"gain"].min()>=-1e-8)


def summarize(data):
    rows = []
    for (pool,segment),g in data.groupby(["pool","segment"]):
        variants = {k:x.set_index("seed").sort_index() for k,x in g.groupby("variant")}
        base = variants["base"]
        for v,x in variants.items():
            assert len(x)==r17.N and x.index.is_unique
            ref = variants[(MAIN[pool] if v=="base" else v[0])+"I"]
            gain = x.cagr-base.cagr
            rows.append(dict(pool=pool,segment=segment,variant=v,**x.median(numeric_only=True).to_dict(),
                             gain=gain.median(),risk=(x.mdd-base.mdd).median(),
                             vs_touch=(x.cagr-ref.cagr).median(),beat=100*(gain>1e-8).mean(),
                             p05=gain.quantile(.05),p95=gain.quantile(.95)))
    acc = pd.DataFrame(rows)
    verdicts = []
    for (pool,v),g in acc[acc.variant!="base"].groupby(["pool","variant"]):
        verdicts.append(dict(pool=pool,variant=v,primary=v[0]==MAIN[pool] and v[1] in "ICD",
                             passed=decision(g)))
    verdict = pd.DataFrame(verdicts)
    return acc,verdict


def account_report():
    pieces = [pd.read_pickle(CACHE/f"sim_{key}_{pool}_{code}.pkl") for key,pool,code in TASKS]
    data = pd.concat(pieces,ignore_index=True)
    acc,verdict = summarize(data)
    save(acc,"accounts")
    save(verdict,"verdict")
    save(data,"seeds")
    print(verdict[verdict.primary|verdict.passed].to_string(index=False))


def same_candidates(workers):
    jobs = []
    for pool,lvl in MAIN.items():
        prefix = f"{FULL}_{pool}_{lvl}"
        common = pd.read_pickle(CACHE/(prefix+"I.pkl"))[2]
        for rule in ("C","D"):
            dates,t0,sub,paths,length = pd.read_pickle(CACHE/(prefix+rule+".pkl"))
            keep = np.flatnonzero(sub.r9_idx.isin(common.r9_idx).to_numpy())
            frame = sub.iloc[keep].reset_index(drop=True)
            pd.testing.assert_frame_equal(frame[["entry","j","r9_idx"]],common[["entry","j","r9_idx"]])
            pd.to_pickle((dates,t0,frame,[paths[i] for i in keep],length),CACHE/(prefix+rule+"_common.pkl"))
            jobs.append((FULL,pool,lvl+rule+"_common"))
    with ProcessPoolExecutor(max_workers=workers) as executor:
        list(executor.map(simulate,jobs))
    rows = []
    for key,pool,v in jobs:
        def series(code):
            df = pd.read_pickle(CACHE/f"sim_{key}_{pool}_{code}.pkl")
            return df[df.segment==FULL].set_index("seed")
        x = series(v)
        rows.append(dict(pool=pool,variant=v,cagr=x.cagr.median(),mdd=x.mdd.median(),
                         vs_touch=(x.cagr-series(v[0]+"I").cagr).median(),
                         vs_base=(x.cagr-series("base").cagr).median()))
    save(pd.DataFrame(rows),"matched")


def run(workers):
    CACHE.mkdir(exist_ok=True,parents=True)
    OUT.mkdir(exist_ok=True,parents=True)
    for source in pf.ACCOUNTS:
        pd.to_pickle(prepare(source),CACHE/(source[0]+".pkl"))
    events_report()
    accounts(workers)
    account_report()
    same_candidates(workers)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers",type=int,default=6)
    run(parser.parse_args().workers)

