"""Round 36 tables. Gates follow design.md. Path labels use hindsight and only describe."""
import numpy as np
import pandas as pd
import research_lin_round36 as s

P,FULL,EPS = s.r.P,s.r.FULL,s.EPS
SETTING = ["pool","exit","funding","omit"]
TYPES = dict(held="pullback",broken="failed",missing="missing",short="short")


def interval(day):
    """Percentiles of the mean over breakout days when whole years are redrawn."""
    yearly = day.groupby(day.index.str[:4]).agg(["sum","size"]).to_numpy()
    if len(yearly)<2:
        return np.nan,np.nan
    picks = np.random.default_rng(36).integers(0,len(yearly),(5000,len(yearly)))
    total = yearly[picks].sum(axis=1)
    return np.percentile(total[:,0]/total[:,1],[2.5,97.5])


def events():
    """One row per breakout: signal days, path label and net return on the whole slot for every plan."""
    frames = []
    for key,label,*_ in s.pf.ACCOUNTS:
        b,_,x = s.load(key)
        names = s.f.data.load(label)[1]["name"]
        arrays,mark = s.f.g.market_arrays(b),b.c.ffill().to_numpy()
        low,close = b.l.to_numpy(),b.c.to_numpy()
        ends = {q:b.index.searchsorted(pd.Timestamp(z)) for q,_,z in s.r.PERIODS[label]}
        for row in x.itertuples():
            j,k = row.j,row.k
            t,status,known = s.resolve(low[:,j],close[:,j],k,row.neck,row.floor)
            u,strong,_ = s.resolve(low[:,j],close[:,j],k,row.neck,row.floor,strong=True)
            left = (close[k:known+1,j]>s.BAND*row.neck).any()
            kind = TYPES.get(status,"away" if left else "near")
            d = dict(period=row.period,stock=row.stock,name=names[j],higher=row.higher,day=row.day,neck=row.neck,
                     floor=row.floor,above=100*(close[k,j]/row.neck-1),path=kind,wait_days=t-k if t>=0 else np.nan,
                     loose_days=row.retest_i-k if row.retest_i>=0 else np.nan,
                     either=strong,either_days=u-k if u>=0 else np.nan)
            for how,span in s.WINDOW.items():
                d["mature_"+how] = k+span<ends[row.period]
                if not d["mature_"+how]:
                    continue
                stop = k+span+1
                cutoff = tuple(a[:stop] for a in arrays),mark[:stop],low[:stop],close[:stop]
                for v in s.VARIANTS:
                    q = s.plan(*cutoff,k,j,row.neck,row.floor,v,how)
                    if q is None:
                        assert v.startswith("wait")
                        d[f"{v}_{how}"],d[f"{v}_{how}_in"] = 0.,0.
                        continue
                    one = q["first"]["path"][-1]-1
                    two = q["second"]["path"][-1]-1 if q["second"] else 0.
                    d[f"{v}_{how}"] = 100*(q["share"]*one+(1-q["share"])*two)
                    d[f"{v}_{how}_in"] = 100*(1. if q["second"] else q["share"])
                    if v in s.MAIN and q["second"]:
                        d[f"{v}_{how}_add"] = 100*two
                        if v=="cut":
                            d[f"cut_{how}_sold"] = q["second"]["reason"]=="bear_exit"
            frames.append(d)
    return pd.DataFrame(frames)


def samples(x):
    return [("higher",x[x.higher]),("all",x)]


def plans(x):
    """Loss profile of each plan plus its paired difference to buying everything at once."""
    rows = []
    for pool,sample in samples(x):
        for how in s.EXITS:
            for period in [*P,"all"]:
                m = sample[sample["mature_"+how]]
                m = m if period=="all" else m[m.period==period]
                if m.empty:
                    continue
                for v in s.VARIANTS:
                    y = m[f"{v}_{how}"]
                    by = y.groupby(m.day).mean()
                    gap = (y-m[f"full_{how}"]).groupby(m.day).mean()
                    low,high = interval(gap) if v!="full" else (np.nan,np.nan)
                    bad = np.sort(y)[:max(1,round(len(y)/10))]
                    rows.append(dict(pool=pool,exit=how,period=period,variant=v,n=len(y),days=len(by),mean=y.mean(),
                                     day_mean=by.mean(),median=y.median(),win=100*(y>0).mean(),loss15=100*(y<=-15).mean(),
                                     worst=bad.mean(),sd=y.std(),big=100*(y>=50).mean(),used=m[f"{v}_{how}_in"].mean(),
                                     gap=gap.mean(),low=low,high=high))
    return pd.DataFrame(rows)


def paths(x):
    """Hindsight labels: what each kind of breakout paid under each plan."""
    rows = []
    for pool,sample in samples(x):
        for how in s.EXITS:
            m = sample[sample["mature_"+how]]
            for kind,g in m.groupby("path"):
                rows.append(dict(pool=pool,exit=how,path=kind,n=len(g),share=100*len(g)/len(m),
                                 **{v:g[f"{v}_{how}"].mean() for v in s.FIRST},
                                 lose=100*(g[f"full_{how}"]<=-15).mean(),big=100*(g[f"full_{how}"]>=50).mean()))
    return pd.DataFrame(rows)


def second_lots(x):
    """The added half on its own, so a small average change is not read as skill."""
    rows = []
    for pool,sample in samples(x):
        for how in s.EXITS:
            m = sample[sample["mature_"+how]]
            for name,g,v in [("pullback",m[m[f"half_{how}_add"].notna()],"half"),
                             ("strong",m[m.either.eq("strong") & m[f"either_{how}_add"].notna()],"either"),
                             ("sold",m[m[f"cut_{how}_sold"].eq(True)],"cut")]:
                if g.empty:
                    continue
                alt = g[f"half_{how}"] if v!="half" else g[f"base_{how}"]
                rows.append(dict(pool=pool,exit=how,group=name,n=len(g),add=g[f"{v}_{how}_add"].mean(),
                                 first=g[f"full_{how}"].mean(),kept=g[f"half_{how}_add"].mean(),
                                 change=(g[f"{v}_{how}"]-alt).mean(),better=100*(g[f"{v}_{how}"]>alt+1e-9).mean()))
    return pd.DataFrame(rows)


def accounts(data):
    rows = []
    for setting,x in data.groupby([*SETTING,"segment"]):
        frames = {v:g.set_index("seed").sort_index() for v,g in x.groupby("variant")}
        if "full" not in frames:                       # Funding does not matter for a single lot.
            same = data[(data.pool==setting[0])&(data.exit==setting[1])&(data.funding=="reserve")&(data.omit==setting[3])
                        &(data.segment==setting[4])&(data.variant=="full")]
            frames["full"] = same.set_index("seed").sort_index()
        for v,g in frames.items():
            assert g.index.tolist()==list(range(s.r.N))
            row = dict(zip([*SETTING,"segment"],setting),variant=v,
                       **g[["cagr","mdd","e1","adds","e2","displaced","invested"]].median())
            for base,tag in [("E2",""),("full","f_")]:
                gain,risk = g.cagr-frames[base].cagr,g.mdd-frames[base].mdd
                row.update({tag+"gain":gain.median(),tag+"risk":risk.median(),tag+"win":100*(gain>EPS).mean()})
            rows.append(row)
    return pd.DataFrame(rows)


def gates(a):
    def pick(v,pool="higher",omit="none"):
        return a[(a.pool==pool)&(a.exit=="fixed")&(a.funding=="reserve")&(a.omit==omit)&(a.variant==v)].set_index("segment")
    rows = []
    for v in s.MAIN:
        t = pick(v)
        full = t.loc[FULL]
        tests = dict(e2_gain=full.gain>EPS,e2_win=full.win>=75,e2_risk=full.risk>=-EPS,e2_periods=t.loc[P,"gain"].min()>=-EPS,
                     full_gain=full.f_gain>EPS,full_risk=full.f_risk>=-EPS,
                     no_two=pick(v,omit="old").loc[FULL,"f_gain"]>EPS,wide=pick(v,pool="all").loc[FULL,"f_gain"]>EPS)
        rows.append(dict(variant=v,**tests,passed=all(tests.values())))
    return pd.DataFrame(rows)


def recent(x):
    """Every lot of the three 2024-26 main-sample breakouts, marked at the last close."""
    b,_,z = s.load(FULL)
    arrays,mark = s.f.g.market_arrays(b),b.c.ffill().to_numpy()
    rows = []
    for row in z[z.higher & z.period.eq("2024-26")].itertuples():
        for v in ("full","wait",*s.MAIN):
            q = s.plan(arrays,mark,b.l.to_numpy(),b.c.to_numpy(),row.k,row.j,row.neck,row.floor,v,"fixed")
            for part in ("first","second"):
                if q and q[part]:
                    leg = q[part]
                    weight = q["share"] if part=="first" else 1-q["share"]
                    rows.append(dict(stock=row.stock,name=x[x.stock==row.stock].name.iloc[0],variant=v,part=part,
                                     weight=100*weight,entry=b.index[leg["entry"]],end=b.index[leg["exit"]],
                                     reason=leg["reason"],status=q["status"],net=100*(leg["path"][-1]-1)))
    return pd.DataFrame(rows)


def run():
    data = pd.read_pickle(s.CACHE/"seeds.pkl")
    x = events()
    a = accounts(data)
    main = data[(data.pool=="higher")&(data.exit=="fixed")&(data.funding=="reserve")&(data.omit=="none")
                &data.segment.ne("2017-25")]
    for name,df in [("events",x),("plans",plans(x)),("paths",paths(x)),("second",second_lots(x)),("accounts",a),
                    ("verdict",gates(a)),("recent",recent(x)),
                    ("seeds",main[["segment","variant","seed","cagr","mdd","e1","adds","e2","displaced","invested"]])]:
        s.save(df,name)


if __name__=="__main__":
    run()
