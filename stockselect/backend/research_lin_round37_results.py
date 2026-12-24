"""Round 37 tables and gates, exactly as fixed in research/lin_round37/design.md."""
import numpy as np
import pandas as pd
import research_lin_round37 as s

P,FULL,EPS = s.P,s.FULL,s.EPS
LIMIT,STRICT = .05,.05/22                      # 22 = round 36 variants times pools the clue was picked from
NEAR = [(-np.inf,0),(0,3),(3,6),(6,10),(10,np.inf)]     # close above the neckline when buying, percent


def pvalue(actual, control):
    return (1+(control>=actual-EPS).sum())/(1+len(control))


def load():
    x = pd.read_pickle(s.CACHE/"breakouts.pkl")
    net = np.load(s.CACHE/"net.npy")
    assert len(x)==len(net) and np.isnan(net[~x.mature.to_numpy()]).all()
    dates = {q:s.f.data.load(q)[0].index for q in x.label.unique()}
    x["signal"] = [str(dates[q.label][q.k+q.wait].date()) if q.wait>0 else "" for q in x.itertuples()]
    return x,net


def signal_net(x, net):
    """Net return of each pullback buy, NaN when there was none or it could not be bought."""
    wait = x.wait.to_numpy()
    return np.where(wait>0,net[np.arange(len(x)),np.maximum(wait,0)],np.nan)


def interval(gap, year):
    """95% range of the mean when whole breakout years are redrawn."""
    t = pd.Series(gap).groupby(np.asarray(year)).agg(["sum","size"]).to_numpy()
    pick = np.random.default_rng(s.SEED).integers(0,len(t),(5000,len(t)))
    total = t[pick].sum(axis=1)
    return np.percentile(total[:,0]/total[:,1],[2.5,97.5])


def same_day(x, net):
    """Each pullback buy against every other surviving breakout stock that could be bought the same morning."""
    out = np.full(len(x),np.nan)
    mine = signal_net(x,net)
    for _,g in x.groupby("label"):
        k,last,j = (g[c].to_numpy() for c in ("k","alive","j"))
        rows = g.index.to_numpy()
        for n,row in enumerate(rows):
            if not np.isfinite(mine[row]):
                continue
            delay = k[n]+x.wait[row]-k
            ok = (delay>=0)&(delay<=last)&(j!=j[n])
            rest = net[rows[ok],delay[ok]]
            if np.isfinite(rest).any():
                out[row] = mine[row]-np.nanmean(rest)
    return out


def single(x, net):
    """Per-trade comparison with both random controls, by sample and period."""
    rows,draws = [],[]
    for pool in ("E1","others"):
        for period in ["all",*P]:
            use = (x.pool.eq(pool)&x.mature&(x.period.eq(period) if period!="all" else True)).to_numpy()
            m,r = x[use].reset_index(drop=True),net[use]
            mine = signal_net(m,r)
            hit = np.isfinite(mine)
            d = dict(pool=pool,period=period,breakouts=len(m),signals=int((m.wait>0).sum()),bought=int(hit.sum()),
                     mean=mine[hit].mean(),median=np.median(mine[hit]),win=100*(mine[hit]>0).mean(),
                     loss15=100*(mine[hit]<=-15).mean(),sd=mine[hit].std(ddof=1),
                     same_stocks=np.nanmean(r[hit,0]),breakout=np.nanmean(r[:,0]),breakout_win=100*(r[:,0]>0).mean())
            for mode in s.MODES:
                rng = np.random.default_rng([s.SEED,10+s.MODES.index(mode)])
                pick,days = s.controls(rng,m.year.to_numpy(),m.alive.to_numpy(),m.wait.to_numpy(),mode,s.DRAWS["trade"])
                control = np.nanmean(r[pick,days],axis=1)
                d.update({mode:control.mean(),mode+"_low":np.percentile(control,2.5),mode+"_high":np.percentile(control,97.5),
                          mode+"_p":pvalue(d["mean"],control)})
                if period=="all":
                    draws.append(pd.DataFrame(dict(level="trade",pool=pool,mode=mode,value=control)))
                # Expected control for the same year and delay, so whole years can be redrawn.
                chance = np.array([np.nanmean(r[(m.year==y)&(m.alive>=v),v]) for y,v in
                                   zip(m.year[hit],m.wait[hit] if mode=="late" else np.zeros(hit.sum(),int))])
                d[mode+"_ci_low"],d[mode+"_ci_high"] = interval(mine[hit]-chance,m.year[hit])
            gap = same_day(m,r)
            d.update(same_n=int(np.isfinite(gap).sum()),same_gap=np.nanmean(gap),
                     same_low=np.nan,same_high=np.nan)
            ok = np.isfinite(gap)
            d["same_low"],d["same_high"] = interval(gap[ok],m.year[ok])
            rows.append(d)
    return pd.DataFrame(rows),pd.concat(draws,ignore_index=True)


def rebounds(x, net):
    """E1 pullback buys grouped into market rebounds: a new one starts after 40 trading days without a signal."""
    d = x.assign(net=signal_net(x,net))[lambda d:d.pool.eq("E1")&d.net.notna()]
    d = d.assign(t=d.k+d.wait).sort_values(["day","t"]).sort_values(["label","t"],ascending=[False,True],kind="stable")
    d["group"] = (d.t.diff().gt(40)|d.label.ne(d.label.shift())).cumsum()
    g = d.groupby("group")
    return g.agg(start=("signal","min"),end=("signal","max"),period=("period","last"),buys=("net","size"),mean=("net","mean"),
                 win=("net",lambda v:100*(v>0).mean())).reset_index(drop=True)


def distance(x, net):
    """Average result of buying on any surviving day, grouped by how far the close was above the neckline."""
    far = x[[f"d{d}" for d in range(net.shape[1])]].to_numpy()
    rows = []
    for pool in ("E1","others"):
        use = (x.pool.eq(pool)&x.mature).to_numpy()
        for low,high in NEAR:
            v = np.where((far[use]>=low)&(far[use]<high),net[use],np.nan)
            has = np.isfinite(v).any(axis=1)
            by = np.nanmean(v[has],axis=1)
            ci = interval(by,x.year[use][has])
            rows.append(dict(pool=pool,low=low,high=high,breakouts=len(by),days=int(np.isfinite(v).sum()),mean=by.mean(),
                             win=100*np.nanmean(np.where(np.isfinite(v[has]),v[has]>0,np.nan),axis=1).mean(),ci_low=ci[0],ci_high=ci[1]))
    return pd.DataFrame(rows)


def chasing(x, net):
    """Added after the results: 10% or more above the neckline against under 6%, on the same calendar day."""
    far,rows = x[[f"d{d}" for d in range(net.shape[1])]].to_numpy(),[]
    for pool in ("E1","others"):
        gaps = []
        for _,g in x[x.pool.eq(pool)&x.mature].groupby("label"):
            n,k,last,year = g.index.to_numpy(),g.k.to_numpy(),g.alive.to_numpy(),g.year.to_numpy()
            for day in range(k.min(),k.max()+net.shape[1]):
                d = day-k
                ok = (d>=0)&(d<=last)
                v,w = net[n[ok],d[ok]],far[n[ok],d[ok]]
                high,low = v[np.isfinite(v)&(w>=10)],v[np.isfinite(v)&(w<6)]
                if len(high) and len(low):
                    gaps.append((year[ok][0],high.mean()-low.mean()))
        year,gap = map(np.array,zip(*gaps))
        ci = interval(gap,year)
        rows.append(dict(pool=pool,days=len(gap),gap=gap.mean(),ci_low=ci[0],ci_high=ci[1]))
    return pd.DataFrame(rows)


def recent():
    """Added after the results: which 2024-26 pullbacks the ten-slot account could really buy, and how full it was."""
    c = s.context(FULL)
    x = c.events["E1"]
    got = s.trades(c,s.pullbacks(c,x))
    _,amount,entry,n = s.account(c,got)
    last = entry+np.array([len(q) for q in [*c.paths,*(q["path"] for *_,q in got)]])-1
    who,full = x.drop_duplicates("j").set_index("j"),x.set_index(["k","j"]).mature
    rows = []
    for m,(i,j,q) in enumerate(got):
        if c.dates[i]<pd.Timestamp("2024-01-01"):
            continue
        day = n+m
        held = ((amount>0)&(entry<=entry[day])&(last>=entry[day])&(np.arange(len(entry))!=day)).sum(axis=1)
        k = x[(x.j==j)&(x.k+x.wait==i)].k.iloc[0]
        rows.append(dict(stock=who.stock[j],name=who.loc[j,"name"],signal=str(c.dates[i].date()),end=str(c.dates[q["exit"]].date()),
                         reason=q["reason"],net=100*(q["path"][-1]-1),mature=bool(full[(k,j)]),bought=100*(amount[:,day]>0).mean(),
                         held=np.median(held)))
    return pd.DataFrame(rows).sort_values("signal")


def accounts(run, omit):
    """Every account next to E2 with the same number of slots."""
    keys = ["variant","pool","fill","slots","segment"]
    base = run[run.variant.eq("E2")].set_index(["slots","segment","seed"])[["cagr","mdd"]]
    full = pd.concat([run.assign(drop=0),omit.rename(columns={"omit":"variant","size":"drop"}).assign(pool="E1",fill="open")],
                     ignore_index=True)
    ref = base.loc[pd.MultiIndex.from_frame(full[["slots","segment","seed"]])].to_numpy()
    full["gain"],full["risk"] = full.cagr-ref[:,0],full.mdd-ref[:,1]
    g = full.groupby(["drop",*keys])
    t = g[["cagr","mdd","gain","risk","e1","displaced"]].median()
    t["win"] = 100*g.gain.apply(lambda v:(v>EPS).mean())
    assert (g.size()==s.r.N).all()
    return t.reset_index()


def control_accounts(run, control):
    """Real rule against the random controls, both on the first 50 orderings."""
    few = run[(run.pool=="E1")&(run.fill=="open")&(run.slots==10)&(run.seed<s.QUICK)]
    paired = few.pivot(index=["segment","seed"],columns="variant",values="cagr")
    rows = []
    for name in (s.MAIN,"full"):
        actual = (paired[name]-paired.E2).groupby("segment").median()
        for (mode,seg),g in control.groupby(["mode","segment"]):
            assert g.draw.is_unique and len(g)==s.DRAWS["account"]
            rows.append(dict(variant=name,segment=seg,mode=mode,actual=actual[seg],control=g.gain.mean(),median=g.gain.median(),
                             low=g.gain.quantile(.025),high=g.gain.quantile(.975),above=100*(g.gain>EPS).mean(),
                             p=pvalue(actual[seg],g.gain)))
    return pd.DataFrame(rows)


def gates(single, account, control):
    at = lambda **q: account[np.logical_and.reduce([account[k]==v for k,v in dict(dict(segment=FULL,pool="E1",fill="open",slots=10,drop=0),**q).items()])]
    good = lambda t: (t.gain>EPS)&(t.win>=75)
    c = control[(control.variant==s.MAIN)&(control.segment==FULL)].set_index("mode").p
    t = single[(single.pool=="others")&(single.period=="all")].iloc[0]
    near = at().loc[lambda d:d.variant.isin(set(s.GRID)-{s.MAIN})]
    slots = pd.concat([at(variant=s.MAIN,slots=q) for q in (5,20)])
    fills = pd.concat([at(variant=s.MAIN,fill=q) for q in s.FILLS])
    single_drop,top = at(drop=1),at(drop=5)
    assert (len(near),len(slots),len(fills),len(top))==(15,2,3,1)
    rows = [("1","few",c["few"],c["few"]<=LIMIT),("1","late",c["late"],c["late"]<=LIMIT),
            ("2","few",t.few_p,t.few_p<=LIMIT),("2","late",t.late_p,t.late_p<=LIMIT),("2","same_day",t.same_gap,t.same_gap>EPS),
            ("3","neighbours",good(near).sum(),good(near).sum()>=12),("3","slots",good(slots).sum(),good(slots).all()),
            ("3","fills",good(fills).sum(),good(fills).all()),
            ("4","each",single_drop.gain.min(),single_drop.gain.min()>EPS),("4","top5",top.gain.iloc[0],top.gain.iloc[0]>EPS)]
    v = pd.DataFrame(rows,columns=["question","test","value","passed"])
    v["question_passed"] = v.groupby("question").passed.transform("all")
    return v


def needed(t):
    """Trades needed to tell the observed gap from zero, one-sided 5% with 80% power."""
    rows = []
    for q in t[t.period=="all"].itertuples():
        for mode in s.MODES:
            gap = q.mean-getattr(q,mode)
            rows.append(dict(pool=q.pool,mode=mode,gap=gap,sd=q.sd,trades=((1.644854+.841621)*q.sd/gap)**2 if gap>0 else np.nan))
    return pd.DataFrame(rows)


def run():
    x,net = load()
    data = {k:pd.read_pickle(s.CACHE/(k+".pkl")) for k in ("run","control","omit","share")}
    t,draws = single(x,net)
    a = accounts(data["run"],data["omit"])
    c = control_accounts(data["run"],data["control"])
    v = gates(t,a,c)
    full = data["control"].query("segment==@FULL")
    draws = pd.concat([draws,pd.DataFrame(dict(level="account",pool="E1",mode=full["mode"],value=full.gain))],ignore_index=True)
    out = x.drop(columns=["j","k"]).assign(pullback=signal_net(x,net),direct=net[:,0])
    main = data["run"].query("pool=='E1' and fill=='open' and slots==10 and variant in ['E2','full',@s.MAIN]")
    for name,df in [("breakouts",out),("single",t),("distance",distance(x,net)),("chasing",chasing(x,net)),("accounts",a),("controls",c),("verdict",v),
                    ("needed",needed(t)),("rebounds",rebounds(x,net)),("recent",recent()),("draws",draws),("share",data["share"]),
                    ("seeds",main[["segment","variant","seed","cagr","mdd","e1","displaced"]])]:
        s.save(df,name)


if __name__=="__main__":
    run()
