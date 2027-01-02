"""Round 23. Frozen hypotheses in research/lin_round23/design.md."""
import argparse
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
import research_lin_round22 as r22

r = r22.r
OUT = r22.OUT.parent / "lin_round23"
CACHE = r22.CACHE.parent / "lin_round23"
FULL, PERIODS, ALL = r22.FULL, r22.PERIODS, r22.ALL
EPS = 1e-9
RULES = {"Layer": (None, 0), "First": ("first",1), "Second": ("second",1),
         "Repeat": ("repeat",1), "Base60": ("base60",1), "Fresh": ("fresh",1),
         "Moderate": ("moderate",1), "Burst": ("burst",1), "LateMA": ("wide",-1),
         "LateHot": ("hot",-1), "LateBurst": ("burst",-1), "DropHot": ("hot",0)}
TESTS = ("first", "base60", "fresh", "moderate", "hot", "burst")
GROUPS = ("stage","sequence","range_days","ma_state","volume_band","heat","flow_return")
MODES = ("regular","opening","exclude5")


def save(df, name):
    df.to_csv(OUT / (name + ".csv"), index=False, float_format="%.10f", encoding="utf-8-sig")


def previous_breaks(b, i, j):
    high = b.h.resample("W-SUN").max()
    th = b.c.loc[b.index.weekday == 3].copy()
    th.index += pd.Timedelta(days=3)
    th = th.reindex(high.index)
    ceiling = high.rolling(12).max().shift()
    passed = th > ceiling
    week = high.index.get_indexer(b.index[i] + pd.Timedelta(days=3))
    assert (week >= 0).all() and passed.to_numpy()[week,j].all()
    valid = high.shift().rolling(24).count().to_numpy()[week,j] == 24
    freq = passed.shift().rolling(12).sum().to_numpy()[week,j]
    recent = passed.to_numpy()[week-1,j]
    return np.where(valid,freq,np.nan), np.where(valid,recent,np.nan)


def range_class(close):
    # Windows are ordered oldest to newest and end before the breakout week.
    out = np.zeros(len(close))
    for w in (20,40,60,120):
        c = close[:,-w:]
        out[c.max(axis=1) <= 1.30*c.min(axis=1)] = w
    return np.where((np.isfinite(close)&(close>0)).all(axis=1),out,np.nan)


def ma_class(m5,m20,m60):
    ok = np.isfinite(m5+m20+m60).all(axis=1)
    bull = (m5 > m20) & (m20 > m60)
    current = bull[:,-1]
    fresh = current & ~bull.all(axis=1)
    wide = current & (m5[:,-1] >= 1.20*m60[:,-1])
    group = np.select([~ok, ~current, fresh & wide, fresh, wide],
                      ["unknown","other","fresh_wide","fresh","old_wide"], default="old")
    return group, np.where(ok,fresh & ~wide,np.nan), np.where(ok,wide,np.nan)


def volume_band(ratio):
    return np.select([~np.isfinite(ratio),ratio<1,ratio<2,ratio<3],
                     ["unknown","dry","moderate","strong"], default="burst")


def heat_score(ret, wide, burst, flow):
    return np.where(np.isfinite(ret+wide+burst+flow),
                    (ret>=30).astype(float)+wide+burst+(flow<0),np.nan)


def features(t, b, f):
    i = t.i.to_numpy()
    j = b.c.columns.get_indexer(t.stock)
    assert j.min() >= 0 and (b.index[i].weekday==3).all()
    count, repeat = previous_breaks(b,i,j)
    t["prior"] = count
    t["first"] = np.where(np.isfinite(count),count==0,np.nan)
    t["second"] = np.where(np.isfinite(count),count==1,np.nan)
    t["repeat"] = repeat
    t["stage"] = np.select([np.isnan(count), count==0,count==1],["unknown","first","second"],default="later")
    t["sequence"] = np.select([np.isnan(count),count==0,repeat==1],
                               ["unknown","first","repeat"], default="restart")
    start = b.index.searchsorted(b.index[i]-pd.Timedelta(days=3))
    assert start.min() >= 120
    c = b.c.to_numpy()
    base = c[start[:,None]-np.arange(120,0,-1),j[:,None]]
    days = range_class(base)
    t["range_days"] = np.where(np.isnan(days),"unknown",np.nan_to_num(days).astype(int).astype(str))
    t["base60"] = np.where(np.isfinite(days),days>=60,np.nan)
    t["week_ret"] = 100*(c[i,j]/c[start-1,j]-1)
    window = (i[:,None]-np.arange(10,-1,-1),j[:,None])
    ma = [b.c.rolling(k).mean().to_numpy()[window] for k in (5,20,60)]
    t["ma_state"], t["fresh"], t["wide"] = ma_class(*ma)
    avg = b.vol.rolling(20).mean().to_numpy()[i-1,j]
    vol = b.vol.to_numpy()[i,j]
    ratio = np.divide(vol,avg,out=np.full(len(i),np.nan),where=(avg>0)&(vol>0))
    t["vol_ratio"] = ratio
    t["volume_band"] = volume_band(ratio)
    for k in ("moderate","burst"):
        t[k] = np.where(np.isfinite(ratio),t.volume_band==k,np.nan)
    flow = f[i[:,None]-np.arange(1,4),j[:,None]].sum(axis=1)
    ret = t.ret20.to_numpy()
    t["flow3"] = flow
    t["flow_return"] = np.select([~np.isfinite(ret+flow),(ret>=30)&(flow<0),ret>=30,flow<0],
                                 ["unknown","high_sell","high_other","low_sell"],default="low_other")
    score = heat_score(ret,t.wide.to_numpy(),t.burst.to_numpy(),flow)
    t["heat"] = np.where(np.isnan(score),"unknown",np.nan_to_num(score).astype(int).astype(str))
    t["hot"] = np.where(np.isfinite(score),score>=2,np.nan)
    t["tier"] = r22.priority(t,"Layer").astype(int)
    return t


def prepare():
    for key,label,*_ in r.pf.ACCOUNTS:
        b,chips = r.pf.data.load(label)
        for mode in ("regular","opening"):
            if mode=="opening" and key!=FULL:
                continue
            src = f"{key}_{mode}.pkl"
            dates,_,base,paths,_ = r22.prev.load(key,"tech",mode)
            t = pd.read_pickle(r22.CACHE/src)
            assert t[["stock","i","r9_idx"]].equals(base[["stock","i","r9_idx"]])
            assert b.index.equals(dates)
            t = features(t,b,chips["f_net"])
            t["net20_path"] = [path[min(20,len(path))-1]-1 for path in paths]
            t.loc[t.net120.isna(),"net20_path"] = np.nan
            t["first120"] = t.first120.astype(bool)
            t.to_pickle(CACHE/src)
            print(src,len(t),flush=True)


def select(t,rule):
    name, direction = RULES[rule]
    hit = t[name].eq(1).to_numpy() if name else np.zeros(len(t),bool)
    idx = np.flatnonzero(~hit) if rule=="DropHot" else np.arange(len(t))
    # Leave one full random unit for ties. No crossing of the three original tiers.
    return idx, (2.0*t.tier.to_numpy()+direction*hit)[idx]


def tasks():
    return [(key,mode,v) for key,*_ in reversed(r.pf.ACCOUNTS)
            for mode in MODES if key==FULL or mode=="regular" for v in RULES]


def sim_path(task):
    return CACHE / ("sim_"+"_".join(task)+".pkl")


def simulate(task):
    key,mode,v=task
    kind = "regular" if mode=="exclude5" else mode
    t = pd.read_pickle(CACHE / f"{key}_{kind}.pkl")
    dates,t0,base,paths,n = r22.prev.load(key,"tech",kind)
    assert t[["stock","i","r9_idx"]].equals(base[["stock","i","r9_idx"]])
    ix,rank = select(t,v)
    if mode=="exclude5":
        drops = pd.read_csv(r22.prev.OUT/"excluded.csv",dtype={"stock":str}).stock
        keep = ~t.stock.iloc[ix].isin(drops).to_numpy()
        ix,rank = ix[keep],rank[keep]
    sub = base.iloc[ix].reset_index(drop=True)
    legs = [paths[k] for k in ix]
    spans = [(seg,*dates.searchsorted(pd.to_datetime([a,z])),a,z)
             for seg,k,a,z in r.pf.SEGMENTS if k==key and (mode=="regular" or seg==FULL)]
    rid, ret, entry = sub.r9_idx.to_numpy(),sub.ret.to_numpy(),sub.entry.to_numpy()
    rows = []
    for seed in range(r.N):
        sub["prio"] = rank + np.random.default_rng(seed).random(n)[rid]
        eq,fills = r.pf.run_account(sub,legs,len(dates),10,np.random.default_rng(seed),"rank",("E2",),t0=t0)
        ids = np.array([k for k,_,_ in fills],int)
        weights = np.array([a for _,_,a in fills])
        assert abs(eq[-1]-1-weights@ret[ids]) < EPS
        for seg,lo,hi,a,z in spans:
            used = ids[(entry[ids]>=lo)&(entry[ids]<hi)]
            rows.append(dict(mode=mode,variant=v,seed=seed,segment=seg,entries=len(used),
                             **r.pf.seg_metrics(eq,dates,a,z)))
    pd.DataFrame(rows).to_pickle(sim_path(task))
    print(*task,flush=True)


def run_accounts(workers=6):
    with ProcessPoolExecutor(workers) as pool:
        list(pool.map(simulate,tasks()))


def calendar_stage(b,t):
    """Post-design check. Keep 12 calendar weeks but tolerate exchange-wide closed weeks."""
    high = b.h.resample("W-SUN").max()
    active = b.index.to_series().resample("W-SUN").count().gt(0)
    missing = high.isna().mul(active,axis=0).shift().rolling(24).sum()
    th = b.c[b.index.weekday==3].copy()
    th.index += pd.Timedelta(days=3)
    ceiling = high.rolling(12,min_periods=1).max().shift()
    count = (th.reindex(high.index)>ceiling).shift().rolling(12).sum()
    ix = (high.index.get_indexer(t.day + pd.Timedelta(days=3)),b.c.columns.get_indexer(t.stock))
    valid = missing.to_numpy()[ix]==0
    prior = np.where(valid,count.to_numpy()[ix],np.nan)
    keep = t.prior.notna().to_numpy()
    np.testing.assert_equal(prior[keep],t.prior.to_numpy()[keep])
    return np.select([~valid,prior==0,prior==1],["unknown","first","second"],default="later")


def episodes():
    frames = []
    for key,label,*_ in r.pf.ACCOUNTS:
        t = pd.read_pickle(CACHE / f"{key}_regular.pkl")
        b,_ = r.pf.data.load(label)
        t["calendar_stage"] = calendar_stage(b,t)
        frames.append(t)
    x = pd.concat(frames,ignore_index=True)
    old = pd.read_csv(r22.OUT/"episodes.csv",dtype={"stock":str},parse_dates=["day"])
    for col in ("stock","day","first120"):
        np.testing.assert_array_equal(x[col],old[col])
    np.testing.assert_allclose(x.net120,old.net120,rtol=0,atol=EPS)
    return x


def stats(t):
    y = t.net120
    keep = t.first120
    return dict(n=len(t),stocks=t.stock.nunique(),win50=int((y>=.5).sum()),win100=int((y>=1).sum()),
                loss20=int((t.net20_path<=-.10).sum()),hit50=t.hit.mean(),hit100=100*(y>=1).mean(),
                fast_loss=t.loss.mean(),mean120=100*y.mean(),median120=100*y.median(),
                clean_n=int(keep.sum()),clean_hit=t.hit[keep].mean(),clean_loss=t.loss[keep].mean())


def contrast(t,flag):
    z = t[t[flag].notna()]
    a,b = z[z[flag]==1],z[z[flag]==0]
    out = dict(n=len(a),ref_n=len(b))
    for col in ("hit","loss"):
        pair = z.groupby(["day","tier",flag])[col].mean().unstack().reindex(columns=[0,1]).dropna()
        delta = (pair[1]-pair[0]).groupby(level="day").mean()
        out.update({col:a[col].mean(), "ref_"+col:b[col].mean(),"gap_"+col:a[col].mean()-b[col].mean(),
                    "matched_"+col:delta.mean(),"days":len(delta),
                    "clean_"+col:a[a.first120][col].mean()-b[b.first120][col].mean()})
    return out


def stable(df,metric):
    by = df.set_index("segment")
    full = by.loc[ALL]
    parts = by.loc[list(PERIODS)]
    values = np.r_[parts["gap_"+metric],full["matched_"+metric],full["clean_"+metric]]
    if parts[["n","ref_n"]].min().min()<50:
        return "small"
    if (values>EPS).all():
        return "higher"
    if (values<-EPS).all():
        return "lower"
    return "mixed"


def event_reports():
    x = episodes()
    cols = ["segment","day","stock","tier","first120","net20_path","net120","prior",*GROUPS,
            "calendar_stage","ret20","week_ret","flow3","vol_ratio","ext_pct",*TESTS,"wide"]
    save(x[cols],"episodes")
    w = x[x.net120.notna()].copy()
    w["hit"] = 100.0*(w.net120>=.5)
    w["loss"] = 100.0*(w.net20_path<=-.10)
    rows,comp = [],[]
    for seg in (*PERIODS,ALL):
        t = w if seg==ALL else w[w.segment==seg]
        rows.append(dict(segment=seg,feature="Q",group="all",**stats(t)))
        for k in (*GROUPS,"calendar_stage","hot"):
            for label, sub in t.groupby(k):
                rows.append(dict(segment=seg,feature=k,group=label,**stats(sub)))
        for flag in TESTS:
            comp.append(dict(segment=seg,feature=flag,**contrast(t,flag)))
    events, contrasts = pd.DataFrame(rows),pd.DataFrame(comp)
    result = pd.DataFrame([dict(feature=k,hit=stable(sub,"hit"),loss=stable(sub,"loss"))
                           for k,sub in contrasts.groupby("feature")])
    save(events,"events")
    save(contrasts,"contrasts")
    save(result,"event_verdict")
    print(events[events.segment==ALL].round(2).to_string(index=False))
    print(contrasts[contrasts.segment==ALL].round(2).to_string(index=False))
    print(result.to_string(index=False))


def check(data):
    ref = pd.read_csv(r22.OUT/"seeds.csv")
    keys = ["mode","segment","seed"]
    cols = ["total","cagr","mdd","sharpe","entries"]
    current = data[(data.variant=="Layer") & (data["mode"]!="exclude5")]
    prev = ref[ref.variant=="Layer"]
    pd.testing.assert_frame_equal(current.set_index(keys)[cols].sort_index(),
                                  prev.set_index(keys)[cols].sort_index(),rtol=0,atol=EPS,check_exact=False)
    drop = pd.read_csv(r22.OUT/"stress.csv").set_index("scenario").loc["exclude5","Layer"]
    assert abs(data[(data.variant=="Layer")&(data["mode"]=="exclude5")].cagr.median()-drop)<EPS


def paired(x,y):
    return (x-y).mask((x-y).abs()<EPS,0.)


def compare(data):
    rows = []
    for (mode,seg),frame in data.groupby(["mode","segment"]):
        groups = {k:g.set_index("seed").sort_index() for k,g in frame.groupby("variant")}
        b = groups["Layer"]
        for v in RULES:
            x = groups[v]
            assert x.index.tolist()==list(range(r.N))
            gain,risk = paired(x.cagr,b.cagr), paired(x.mdd,b.mdd)
            rows.append(dict(mode=mode,segment=seg,variant=v,
                             **x[["cagr","mdd","sharpe","entries"]].median().to_dict(),
                             gain=gain.median(),beat=100*(gain>0).mean(),risk=risk.median(),
                             risk_win=100*(risk>0).mean(),p05=gain.quantile(.05),p95=gain.quantile(.95)))
    return pd.DataFrame(rows)


def verdict(acc):
    out = []
    for v in list(RULES)[1:]:
        x = acc[acc.variant==v]
        a = x[x["mode"]=="regular"].set_index("segment")
        f = a.loc[FULL]
        gates = dict(gain=f.gain>0,beat=f.beat>=75,risk=f.risk>=0,
                     periods=a.loc[list(PERIODS)].gain.ge(0).all(),
                     opening=x[x["mode"]=="opening"].gain.item()>0)
        out.append(dict(variant=v,passed=all(gates.values()),failed="|".join(k for k,v in gates.items() if not v),
                        **gates))
    return pd.DataFrame(out)


def account_reports():
    data = pd.concat([pd.read_pickle(sim_path(t)) for t in tasks()],ignore_index=True)
    check(data)
    acc = compare(data)
    gates = verdict(acc)
    save(data,"seeds")
    save(acc,"accounts")
    save(gates,"verdict")
    print(acc[(acc["mode"]=="regular")&(acc.segment==FULL)].round(3).to_string(index=False))
    print(acc.pivot(index="variant",columns=["mode","segment"],values="gain").round(2))
    print(gates.to_string(index=False))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage",choices=["all","prepare","events","simulate","accounts"],default="all")
    parser.add_argument("--workers",type=int,default=6)
    args=parser.parse_args()
    CACHE.mkdir(exist_ok=True)
    for stage,fn in [("prepare",prepare),("events",event_reports),("simulate",lambda:run_accounts(args.workers)),
                     ("accounts",account_reports)]:
        if args.stage in ("all",stage):
            fn()
