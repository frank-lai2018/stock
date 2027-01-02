"""Summaries and post-hoc sensitivity checks, separate from the round 35 gates."""
import numpy as np
import pandas as pd
import research_lin_round35 as s

EPS = s.r.EPS


def interval(day):
    yearly = day.groupby(day.index.str[:4]).agg(["sum","size"]).to_numpy()
    if len(yearly)<2:
        return np.nan,np.nan
    picks = np.random.default_rng(35).integers(0,len(yearly),(5000,len(yearly)))
    total = yearly[picks].sum(axis=1)
    return np.percentile(total[:,0]/total[:,1],[2.5,97.5])


def event_stats(x):
    rows,groups = [],[]
    for pool, sample in [("higher",x[x.higher]),("all",x),("unique",x.drop_duplicates(["day","stock"]))]:
        for period in [*s.r.P,"all"]:
            d = sample if period=="all" else sample[sample.period==period]
            m = d[d.mature]
            day = m.groupby("day")[["direct","wait","gain"]].mean()
            low,high = interval(day.gain)
            bought = m.bought.eq(True)
            rows.append(dict(pool=pool,period=period,total=len(d),n=len(m),days=len(day),
                             bought=bought.sum(),broken=m.status.eq("broken").sum(),
                             timeout=m.status.eq("timeout").sum(),missing=m.status.eq("missing").sum(),
                             unfilled=(m.status.eq("held") & ~bought).sum(),
                             direct=m.direct.mean(),wait=m.wait.mean(),gain=m.gain.mean(),
                             same_direct=m.loc[bought,"direct"].mean(),same_wait=m.loc[bought,"wait"].mean(),
                             missed=m.loc[~bought,"direct"].mean(),direct_day=day.direct.mean(),
                             wait_day=day.wait.mean(),gain_day=day.gain.mean(),low=low,high=high))
            for feature in ("volume","market"):
                for name,g in m.groupby(feature):
                    by = g.assign(win=100*g.direct.gt(0)).groupby("day")[["direct","win"]].mean()
                    groups.append(dict(pool=pool,period=period,feature=feature,group=name,n=len(g),days=len(by),
                                       direct=g.direct.mean(),win=100*g.direct.gt(0).mean(),
                                       direct_day=by.direct.mean(),win_day=by.win.mean()))
    return pd.DataFrame(rows),pd.DataFrame(groups)


def account_stats(data):
    stats = []
    for seg,x in data.groupby("segment"):
        frames = {v:g.set_index("seed").sort_index() for v,g in x.groupby("variant")}
        for v,g in frames.items():
            assert g.index.tolist()==list(range(s.r.N))
            row = dict(segment=seg,variant=v,**g[["cagr","mdd","e1","e2","displaced"]].median())
            for base,prefix in [("E2",""),("break","b_")]:
                change = g.cagr-frames[base].cagr
                risk = g.mdd-frames[base].mdd
                row[prefix+"gain"] = change.median()
                row[prefix+"risk"] = risk.median()
                row[prefix+"win"] = 100*(change>EPS).mean()
                row[prefix+"ties"] = 100*(change.abs()<=EPS).mean()
            stats.append(row)
    return pd.DataFrame(stats)


def gates(stats):
    rows = []
    for v in s.RULES[1:]:
        a = stats[stats.variant==v].set_index("segment")
        full = a.loc[s.r.FULL]
        tests = dict(gain=full.gain>EPS,rank=full.win>=75,drawdown=full.risk>=-EPS,
                     periods=a.loc[s.r.P,"gain"].min()>=-EPS)
        improvement = full.b_gain>EPS and full.b_risk>=-EPS
        rows.append(dict(variant=v,**tests,vs_e2=all(tests.values()),improves_break=improvement,
                         promote=all(tests.values()) and improvement))
    return pd.DataFrame(rows)


def audit(x,seeds):
    e = s.r.read("events")
    b,ch = s.f.data.load("new")
    arrays,marks = s.f.g.market_arrays(b),b.c.ffill().to_numpy()
    recent = []
    for row in x[x.higher & (x.period=="2024-26")].itertuples():
        for method,i in [("break",row.k),("retest",row.retest_i)]:
            assert i>=0
            t = s.f.forward_outcome(arrays,marks,i,row.j)
            recent.append(dict(stock=row.stock,name=ch["name"][row.j],method=method,signal=b.index[i],
                               entry=b.index[t["entry_i"]],buy=t["buy"],end=b.index[t.get("exit_i",-1)],
                               status=t["status"],reason=t.get("reason","mark"),net=t.get("net",t.get("mark")),
                               mature=row.mature))
    s.save(pd.DataFrame(recent),"recent")
    data = s.accounts(s.r.FULL,b,e[e.period!="2012-16"],x[x.period!="2012-16"],audit=True)
    keys = ["variant","segment","seed"]
    overlap = data[data.variant.isin(s.RULES)&data.segment.ne("2017-25")].set_index(keys)
    ref = seeds.set_index(keys).loc[overlap.index]
    np.testing.assert_allclose(overlap[["cagr","mdd"]],ref[["cagr","mdd"]],atol=1e-8,rtol=0)
    rows = []
    for seg,d in data.groupby("segment"):
        tables = {v:g.set_index("seed").sort_index() for v,g in d.groupby("variant")}
        for v,g in tables.items():
            suffix = v[v.find("_"):] if "_" in v else ""
            base = tables["break"+suffix]
            change = g.cagr-base.cagr
            risk = g.mdd-tables["E2"].mdd
            trough = g.trough.value_counts()
            rows.append(dict(segment=seg,variant=v,cagr=g.cagr.median(),mdd=g.mdd.median(),
                             gain=(g.cagr-tables["E2"].cagr).median(),e1=g.e1.median(),
                             vs_break=change.median(),risk=(g.mdd-base.mdd).median(),
                             win=100*(change>EPS).mean(),trough=trough.index[0],trough_seeds=trough.iloc[0],
                             worse=(risk < -EPS).sum(),better=(risk > EPS).sum(),tie=(risk.abs()<=EPS).sum(),
                             same_drawdown=100*((g.trough==base.trough)&(g.peak==base.peak)&
                                                ((g.mdd-base.mdd).abs()<=EPS)).mean()))
    return pd.DataFrame(rows)


def run():
    x,seeds = s.read("events"),s.read("seeds")
    ev,gr = event_stats(x)
    stats = account_stats(seeds)
    for name,df in [("waiting",ev),("groups",gr),("accounts",stats),("verdict",gates(stats)),("audit",audit(x,seeds))]:
        s.save(df,name)


if __name__=="__main__":
    run()
