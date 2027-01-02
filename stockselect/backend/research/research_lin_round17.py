"""Round 17: fixed-slot breakout accounts. See research/lin_round17/design.md."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse

import numpy as np
import pandas as pd

import research_lin_round12 as r12
import research_lin_round16 as r16

pf, g = r12.pf, r12.g
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round17"
CACHE = r12.CACHE.parent / "lin_round17"
POOLS = ("day", "week")
WEIGHTS = dict(full=(1., 0., 0.), probe=(.3, 0., 0.), staged=(.3, .3, .4))
STRATS = [k+s for s in ("", "_K") for k in WEIGHTS]
FULL = "2017-26"
N = 200


def save(df, name):
    df.to_csv(OUT/(name+".csv"), index=False, float_format="%.8f", encoding="utf-8-sig")


def confirmations(i, j, support, top, bars, end):
    """R16 first-touch conditions. Dates are signal closes, never fill dates."""
    o, h, low, c, vol, liquid = bars
    d = -1
    for t in range(i+1, min(i+16, end)):
        if d == -1 and t > i+10:
            break
        if not np.isfinite(o[t,j]+h[t,j]+low[t,j]+c[t,j]+vol[t,j]):
            break
        if low[t,j] < support*.98-1e-10 or c[t,j] < support:
            break
        if d == -1:
            if low[t,j] > support*1.02+1e-10:
                continue
            if not liquid[t,j] or vol[t,j] > .8:
                break
            d = t
        elif c[t,j] > top:
            if liquid[t,j] and vol[t,j] >= 1.2 and c[t,j] > o[t,j]:
                return d, t
            break
    return d, -1


def week_levels(b):
    dates = b.index
    sunday = dates.to_period("W-SUN").end_time.normalize()
    prev = b.h.resample("W-SUN").max().rolling(12).max().shift(1)
    return (prev.reindex(sunday).to_numpy(), b.h.groupby(sunday).cummax().to_numpy(),
            b.l.groupby(sunday).cummin().to_numpy())


def candidates(b, bundle, bear, tradable, label):
    market = pd.read_csv(r16.OUT/"twse.csv", parse_dates=["date"]).set_index("date").price
    _, liquid, start, line, ratio = r16.features(b, market)
    data = [b[k].to_numpy() for k in "ohlc"] + [ratio.to_numpy(), liquid.to_numpy()]
    o, h, low, c = data[:4]
    rows = []
    for period, (source, first, stop) in r16.PERIODS.items():
        if source != label:
            continue
        begin, end = b.index.searchsorted(pd.to_datetime([str(first), str(stop)]))
        ix = slice(begin,end)
        _, original = r16.paths(b.iloc[ix],start.iloc[ix],line.iloc[ix],ratio.iloc[ix],liquid.iloc[ix])
        for j, offset, dd, rr, *_ in original:
            i = offset+begin
            d, r = confirmations(i,j,line.iat[i,j],h[i,j],data,end)
            assert (d,r) == tuple(begin+t if t is not None else -1 for t in (dd,rr))
            if i+1 < len(b) and tradable[i+1,j] and not bear[i]:
                rows.append((i,j,0,len(rows),low[i,j],d,r))
    columns = ["i","j","prio","r9_idx","low","d","r"]
    day = pd.DataFrame(rows, columns=columns)
    ceiling, high_w, low_w = week_levels(b)
    rows = []
    orig = bundle["ai9"]["T_trail15"][0]
    for x in orig.itertuples():
        i, j = x.i, x.j
        assert c[i,j] > ceiling[i,j] and not bear[i] and b.index[i].weekday() == 3
        d,r = confirmations(i,j,ceiling[i,j],high_w[i,j],data,len(b))
        rows.append((i,j,x.prio,x.r9_idx,low_w[i,j],d,r))
    return {"day":day, "week":pd.DataFrame(rows, columns=columns)}


def stop_level(price, low, use_k):
    hard = price*1.001*.8
    return max(hard,low) if use_k else hard


def fixed_exit(arrays,close,bear,e,j,stop):
    """Use the absolute candle low directly, including exact touches. Mirror R11 trail and delay rules."""
    o,_,low,_,sell = arrays
    peak = o[e,j]
    delayed,market,trail = False,False,False
    for t in range(e,len(o)):
        market = market or (t>e and bear[t-1])
        if sell[t,j]:
            if delayed:
                return t,"delayed_stop",o[t,j]
            if market:
                return t,"bear_exit",o[t,j]
            if trail:
                return t,"trail_exit",o[t,j]
            if o[t,j]<=stop:
                return t,"gap_stop",o[t,j]
            if low[t,j]<=stop:
                return t,"stop",stop
        elif low[t,j]<=stop:
            delayed = True
        peak = max(peak,close[t,j])
        trail = trail or close[t,j]<=peak*.85
    return len(o)-1,"open",close[-1,j]


def build_trade(x, arrays, close, bear, use_k):
    """One stock, common exit. A later fill is valid on an intraday stop day but not after an opening exit."""
    o, _, _, enter, _ = arrays
    i,j = x.i,x.j
    e = i+1
    if use_k and o[e,j] <= x.low:
        return None
    stop = stop_level(o[e,j],x.low,use_k)
    exit_i,reason,last = fixed_exit(arrays,close,bear,e,j,stop)
    closed = reason != "open"
    price = close[e:exit_i+1,j].copy()
    price[-1] = last
    fills = [e]
    for signal in (x.d,x.r):
        t = signal+1
        if (signal < e or t > exit_i or (t == exit_i and closed and reason != "stop")
                or not enter[t,j] or o[t,j] <= stop):
            break
        fills.append(t)
    # Each leg remains at par as reserved cash before execution.
    legs = []
    for t in fills:
        leg = np.ones(len(price))
        leg[t-e:] = price[t-e:]*.999/(o[t,j]*1.001)-.006
        legs.append(leg)
    meta = dict(engine="E2", j=j, i=i, prio=x.prio, r9_idx=x.r9_idx, entry=e, exit=exit_i,
                closed=closed, reason=reason, stop=stop, d=fills[1] if len(fills)>1 else -1,
                r=fills[2] if len(fills)>2 else -1)
    return meta, legs


def blend(legs, weights):
    return 1+sum(w*(leg-1) for w,leg in zip(weights,legs) if w)


def prepare(source):
    key,label,*_ = source
    bundle = pd.read_pickle(r12.CACHE/(key+".pkl"))
    bear = pd.read_pickle(r12.r10.CACHE/(key+".pkl"))["flags"]["X_dual60"].to_numpy()
    b = pd.read_pickle(r16.CACHE/(label+".pkl"))
    assert b.index.equals(bundle["dates"])
    arrays, close = g.market_arrays(b), b.c.ffill().to_numpy()
    pools = candidates(b,bundle,bear,arrays[3],label)
    for pool, frame in pools.items():
        for use_k in (False,True):
            metas, legs = [], []
            for x in frame.itertuples():
                trade = build_trade(x,arrays,close,bear,use_k)
                if trade is not None:
                    meta, paths = trade
                    metas.append(meta)
                    legs.append(paths)
            sub = pd.DataFrame(metas)
            sub["stock"] = b.c.columns[sub.j.to_numpy()]
            if pool=="week" and not use_k:
                orig, paths = bundle["ai9"]["T_trail15"]
                for col in ("entry","exit","j","closed","reason"):
                    np.testing.assert_array_equal(sub[col].to_numpy(),orig[col].to_numpy())
                np.testing.assert_allclose(np.concatenate([p[0] for p in legs]),np.concatenate(paths),atol=1e-12,rtol=0)
            rand_len = len(frame) if pool=="day" else bundle["len_c9"]
            pd.to_pickle((b.index,bundle["t0"],sub,legs,rand_len,len(frame)-len(sub)),
                         CACHE/f"{key}_{pool}_{int(use_k)}.pkl")
    print(key,"prepared",flush=True)


def exposure(eq, idx, budget, entries, exits, closed, d, r, weights, final):
    """Recover stock value from account NAV less uncommitted and reserved cash."""
    flow = np.zeros(len(eq))
    for times,w in zip((entries,d,r),weights):
        days = times[idx]
        ok = days>=0
        np.add.at(flow,days[ok],-budget[ok]*w)
    done = closed[idx]
    sold = idx[done]
    invested = weights[0]+weights[1]*(d[sold]>=0)+weights[2]*(r[sold]>=0)
    np.add.at(flow,exits[sold],budget[done]*(final[sold]-1+invested))
    cash = 1+np.cumsum(flow)
    assert cash.min() >= -1e-9 and (eq-cash).min() >= -1e-9
    return (eq-cash)/eq*100


def simulate(task):
    key,pool,variant = task
    use_k = variant.endswith("_K")
    weights = (.35,0.,0.) if variant.startswith("fixed35") else WEIGHTS[variant.removesuffix("_K")]
    dates,t0,sub,legs,length,rejected = pd.read_pickle(CACHE/f"{key}_{pool}_{int(use_k)}.pkl")
    paths = [blend(p,weights) for p in legs]
    final = np.array([p[-1] for p in paths])
    spans = [(seg,*dates.searchsorted(pd.to_datetime([a,z])),a,z)
             for seg,k,a,z in pf.SEGMENTS if k==key]
    rank = sub.prio.to_numpy().astype(float)
    rid,entries,exits,closed,d,r = [sub[k].to_numpy() for k in ("r9_idx","entry","exit","closed","d","r")]
    reason = sub.reason.to_numpy()
    samples, audit = [], []
    for seed in range(N):
        sub["prio"] = rank+np.random.default_rng(seed).random(length)[rid]
        eq,fills = pf.run_account(sub,paths,len(dates),10,np.random.default_rng(seed),"rank",("E2",),t0=t0)
        idx = np.array([i for i,_,_ in fills],dtype=int)
        budget = np.array([v for _,_,v in fills])
        assert abs(eq[-1]-1-(budget@(final[idx]-1)))<1e-9
        invested = exposure(eq,idx,budget,entries,exits,closed,d,r,weights,final)
        for seg,lo,hi,a,z in spans:
            def during(times):
                return (times[idx]>=lo)&(times[idx]<hi)
            done = closed[idx]&during(exits)
            sold = idx[done]
            metric = pf.seg_metrics(eq,dates,a,z)
            samples.append(dict(pool=pool,variant=variant,segment=seg,seed=seed,**metric,
                    invested=invested[lo:hi].mean(), entries=during(entries).sum(),
                    add_d=during(d).sum() if weights[1] else 0, add_r=during(r).sum() if weights[2] else 0,
                    stops=np.isin(reason[sold],["stop","gap_stop","delayed_stop"]).sum(),
                    trail=(reason[sold]=="trail_exit").sum(), bear=(reason[sold]=="bear_exit").sum(),
                    win=(final[sold]>1).mean()*100))
        if seed==0:
            for i,amt in zip(idx,budget):
                audit.append(dict(pool=pool,account=key,variant=variant,stock=sub.stock.iat[i],
                        entry=dates[entries[i]],budget=amt,stop=sub.stop.iat[i],
                        add_d=dates[d[i]] if weights[1] and d[i]>=0 else pd.NaT,
                        add_r=dates[r[i]] if weights[2] and r[i]>=0 else pd.NaT,
                        end=dates[exits[i]],reason=reason[i],slot_return=final[i]-1))
    print(key,pool,variant,"ok",flush=True)
    return pd.DataFrame(samples),pd.DataFrame(audit),dict(account=key,pool=pool,variant=variant,
                                                         eligible=len(sub),open_rejected=rejected)


def compare(data):
    pairs = [(v,"full") for v in STRATS if v!="full"] + [
        ("staged","probe"),("staged_K","probe_K"),("staged_K","full_K"),
        ("probe_K","probe"),("staged_K","staged")]
    frames = []
    for (pool,segment), group in data.groupby(["pool","segment"]):
        table = {v:g.set_index("seed").sort_index() for v,g in group.groupby("variant")}
        for v,parent in pairs:
            new, old = table[v],table[parent]
            diff = new.cagr-old.cagr
            frames.append(dict(pool=pool,segment=segment,variant=v,parent=parent,gain=diff.median(),
                       risk=(new.mdd-old.mdd).median(),beat_pct=(diff>1e-10).mean()*100,
                       sharpe=(new.sharpe-old.sharpe).median(),p05=diff.quantile(.05),p95=diff.quantile(.95)))
    return pd.DataFrame(frames)


def judge(diffs):
    rows = []
    for (pool,v),g1 in diffs[diffs.parent=="full"].groupby(["pool","variant"]):
        a = g1.set_index("segment")
        good = a.loc[FULL,"gain"]>1e-10 and a.loc[FULL,"risk"]>=-1e-10
        split = (a.loc[["2017-23","2024-26"],"gain"]>=-1e-10).all()
        rows.append(dict(pool=pool,variant=v,full_ok=good,split_ok=split,passed=good and split))
    verdict = pd.DataFrame(rows)
    probe = diffs.query("pool=='week' and segment=='2017-26' and variant=='staged_K' and parent=='probe_K'")
    adopt = verdict[verdict.variant=="staged_K"].passed.all() and probe.gain.iloc[0]>1e-10
    return verdict, bool(adopt)


def verify(data):
    ref = pd.read_csv(r12.OUT/"paired.csv")
    def baseline(df,name):
        return df[df.variant==name].set_index(["segment","seed"]).sort_index()
    old = baseline(ref,"T_trail15")
    cur = baseline(data[data.pool=="week"],"full")
    assert old.index.equals(cur.index)
    for k in ["cagr","mdd","total","sharpe","vol"]:
        np.testing.assert_allclose(old[k],cur[k],rtol=0,atol=1e-6)
    np.testing.assert_allclose(old.invested_pct,cur.invested,rtol=0,atol=1e-6)
    assert (data.add_r <= data.entries+10).all()
    assert data.invested.between(0,100+1e-8).all()


def diagnostics(data):
    lines, stops = [], []
    for key,*_ in pf.ACCOUNTS:
        for pool in POOLS:
            dates,_,base,bl,*_ = pd.read_pickle(CACHE/f"{key}_{pool}_0.pkl")
            _,_,tight,tl,*_ = pd.read_pickle(CACHE/f"{key}_{pool}_1.pkl")
            base["normal"] = [p[0][-1]-1 for p in bl]
            tight["tight"] = [p[0][-1]-1 for p in tl]
            pair = base.merge(tight,on=["entry","j"],suffixes=("_orig","_k"),validate="one_to_one")
            earlier = pair[pair.exit_k < pair.exit_orig]
            assert earlier.reason_k.isin(["stop","gap_stop","delayed_stop"]).all()
            for seg,account,a,z in pf.SEGMENTS:
                if key!=account:
                    continue
                lo,hi = dates.searchsorted(pd.to_datetime([a,z]))
                for_day = lambda x: x[(x.entry >= lo)&(x.entry < hi)]
                cut = for_day(earlier)
                delta = 100*(cut.tight-cut.normal)
                stops.append(dict(pool=pool,segment=seg,common=len(for_day(pair)),early=len(cut),
                                  better_pct=100*(delta>0).mean(),mean=delta.mean(),median=delta.median(),
                                  normal=100*cut.normal.mean(),tight=100*cut.tight.mean(),
                                  recovered=int((cut.normal>0).sum())))
        for suffix in ("","_K"):
            rows,_,_ = simulate((key,"week","fixed35"+suffix))
            for seg,q in rows.groupby("segment"):
                s = data[(data.segment==seg)&(data.pool=="week")&(data.variant=="staged"+suffix)].set_index("seed")
                q = q.set_index("seed")
                lines.append(dict(segment=seg,variant="staged"+suffix,fixed_invested=q.invested.median(),
                                  fixed_cagr=q.cagr.median(),fixed_mdd=q.mdd.median(),fixed_sharpe=q.sharpe.median(),
                                  gain=(s.cagr-q.cagr).median(),risk=(s.mdd-q.mdd).median(),
                                  beat_pct=(s.cagr>q.cagr).mean()*100))
    save(pd.DataFrame(stops),"early_exit")
    save(pd.DataFrame(lines),"fixed35")


def run(reuse=False,workers=4):
    CACHE.mkdir(parents=True,exist_ok=True)
    if not reuse:
        for source in pf.ACCOUNTS:
            prepare(source)
    tasks = [(key,pool,v) for key,*_ in pf.ACCOUNTS for pool in POOLS for v in STRATS]
    with ProcessPoolExecutor(max_workers=workers) as executor:
        result = list(executor.map(simulate,tasks))
    data = pd.concat([x[0] for x in result],ignore_index=True)
    verify(data)
    save(data,"seeds")
    save(pd.concat([x[1] for x in result],ignore_index=True),"ledger_seed0")
    save(pd.DataFrame([x[2] for x in result]),"candidates")
    summary = data.drop(columns="seed").groupby(["pool","segment","variant"]).median().reset_index()
    save(summary,"accounts")
    diffs = compare(data)
    save(diffs,"paired")
    verdict,adopt = judge(diffs)
    save(verdict,"verdict")
    diagnostics(data)
    print(verdict.to_string(index=False),"adopt",adopt)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reuse",action="store_true")
    parser.add_argument("--workers",type=int,default=4)
    args = parser.parse_args()
    run(args.reuse,args.workers)
