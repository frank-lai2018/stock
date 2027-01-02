"""Round 40. Same-week breakouts: does buying the largest turnover first, or what he would have picked, do better?
Orders, controls and gates were fixed first in research/lin_round40/design.md."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import pandas as pd
import research_lin_round11 as r11
import research_lin_round32 as b
from research_lin_round29_sim import book
from research_lin_round39 import tail

r,FULL,PERIODS = b.r,b.FULL,b.PERIODS
OUT = Path(__file__).resolve().parents[1]/"research"/"lin_round40"
CACHE = b.CACHE.parent/"lin_round40"
WEIGHTS = dict(amount=1.459,bias=.696,done=.255,foreign5=.421)     # learned from 113 namings, no returns used
MAIN = ("amount","taste")
N,OLD,EPS = 1000,200,1e-8
LABEL = {k:v for k,v,*_ in r.pf.ACCOUNTS}
CASES = [(key,mode,slots,pool) for key in (FULL,"2012-16") for pool in ("Q","E2") for mode,slots in
         ([("regular",10),("regular",5),("regular",20),("opening",10),("exclude5",10)] if key==FULL and pool=="Q" else [("regular",10)])]


def save(df, name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT/(name+".csv"),encoding="utf-8-sig",**q)


# ---------- candidates and orders ----------

def candidates(key, kind="regular", pool="Q"):
    """Every qualified breakout with its trade path: dates, first account day, table, paths, numbers drawn per ordering."""
    if pool=="E2":
        bundle = pd.read_pickle(r11.CACHE/f"{key}.pkl")
        t,paths = r11.get_variant_data(bundle,"T_trail15")
        return bundle["dates"],bundle["t0"],t.assign(tier=t.prio.astype(int)).reset_index(drop=True),paths,bundle["len_c9"]
    dates,t0,t,n,variants = pd.read_pickle(b.s28.CACHE/f"{key}_{kind}_16.pkl")
    return dates,t0,t.reset_index(drop=True),variants["Layer"],n


def traits(t, bars, flow):
    """The four things he looks at, as known at the signal close; chip data stops the day before."""
    i,j = t.i.to_numpy(),bars.c.columns.get_indexer(t.stock)
    assert j.min()>=0 and i.min()>=60
    amount,volume = bars.amt.fillna(0),bars.vol.fillna(0)
    last = bars.c.ffill()
    old = bars.c.shift(1).rolling(60,min_periods=40).max().to_numpy()[i,j]
    net = pd.DataFrame(flow).rolling(5,min_periods=4).sum().to_numpy()[i-1,j]
    traded = volume.rolling(5).sum().to_numpy()[i-1,j]
    x = {f"amount{d}":amount.rolling(d).mean().to_numpy()[i,j] for d in (5,20,60)}
    return pd.DataFrame(dict(amount=x["amount20"],bias=(last/last.rolling(20).mean()-1).to_numpy()[i,j],
                             done=np.where(np.isfinite(old),bars.c.to_numpy()[i,j]>old,np.nan),
                             foreign5=net/np.where(traded>0,traded,np.nan),amount5=x["amount5"],amount60=x["amount60"]))


def taste(day, x):
    """Weighted standing of each candidate among all candidates of its day, every trait from -1 to 1."""
    v = x[list(WEIGHTS)].astype(float)
    g = v.groupby(np.asarray(day))
    n = g.transform("count")
    place = (g.rank()-1)/(n-1).where(n>1)*2-1
    return (place.fillna(0)*pd.Series(WEIGHTS)).sum(axis=1).to_numpy()


def standing(groups, score, tie):
    """Within each group: the highest score gets the highest number, all strictly between 0 and 1."""
    t = pd.DataFrame(dict(g=np.asarray(groups),s=np.asarray(score,float),tie=np.asarray(tie,float)))
    assert np.isfinite(t.s).all()
    t = t.sort_values(["g","s","tie"],kind="stable")
    n = t.groupby("g").s.transform("size")
    return ((t.groupby("g").cumcount()+1)/(n+1)).sort_index().to_numpy()


def orders(t, x):
    """Priority of every candidate under each fixed order. Higher buys first, layers stay apart unless named flat."""
    x = x.assign(taste=taste(t.i,x))
    layer = t.i.to_numpy()*10+t.tier.to_numpy()
    def inside(c, sign=1):
        return 2*t.tier.to_numpy()+standing(layer,sign*x[c],sign*x.amount)
    out = {c:inside(c) for c in MAIN}
    out |= {c+"_reversed":inside(c,-1) for c in MAIN}
    out |= {c:inside(c) for c in ("amount5","amount60")}
    out |= {c+"_flat":standing(t.i,x[c],x.amount) for c in MAIN}
    return out


def draws(t, n, seeds):
    return np.vstack([np.random.default_rng(q).random(n)[t.r9_idx.to_numpy()] for q in range(seeds)])


# ---------- accounts ----------

def measure(t, paths, ranks, dates, t0, slots, keep, spans, amount):
    eq,filled,marked,_,_ = book(t,paths,ranks,t0,len(dates),slots,keep)
    out = []
    for seg,a,z in spans:
        lo,hi = dates.searchsorted(pd.to_datetime([a,z]))
        inside = filled & t.entry.between(lo,hi-1).to_numpy()
        size = np.where(inside,amount,np.nan)
        m = pd.DataFrame([r.pf.seg_metrics(y,dates,a,z) for y in eq])
        out.append(m.assign(segment=seg,seed=np.arange(len(eq)),entries=inside.sum(axis=1),bought=np.nanmedian(size,axis=1)/1e8,
                            exposure=100*(marked[:,lo:hi]/eq[:,lo:hi]).mean(axis=1)))
    return pd.concat(out,ignore_index=True)


def simulate(case):
    key,mode,slots,pool = case
    dates,t0,t,paths,n = candidates(key,"opening" if mode=="opening" else "regular",pool)
    bars,z = r.pf.data.load(LABEL[key])
    assert dates.equals(bars.index)
    x = traits(t,bars,z["f_net"])
    drops = pd.read_csv(b.prev.s27.sales.OUT/"excluded.csv",dtype={"stock":str}).stock if mode=="exclude5" else []
    keep = ~t.stock.isin(drops).to_numpy()
    spans = [(s,a,e) for s,k,a,e in r.pf.SEGMENTS if k==key and ((mode=="regular" and slots==10) or s==FULL)]
    tag = dict(pool=pool,mode=mode,slots=slots)
    luck = 2*t.tier.to_numpy()+draws(t,n,N)
    rows = [measure(t,paths,luck,dates,t0,slots,keep,spans,x.amount.to_numpy()).assign(order="random",**tag)]
    fixed = orders(t,x)
    got = measure(t,paths,np.vstack(list(fixed.values())),dates,t0,slots,keep,spans,x.amount.to_numpy())
    rows.append(got.assign(order=np.array(list(fixed))[got.seed],seed=0,**tag))
    if mode=="regular" and slots==10:
        rows.append(measure(t,paths,draws(t,n,N),dates,t0,slots,keep,spans,x.amount.to_numpy()).assign(order="random_flat",**tag))
    print(*case,flush=True)
    return pd.concat(rows,ignore_index=True)


def verify(d):
    """The first 200 random orders are the ones used since round 21; both baselines have to come back exactly."""
    cols = ["cagr","mdd","sharpe","entries"]
    old = pd.read_csv(b.OUT/"seeds.csv").query("variant=='Layer' and segment!='through2025'").set_index(["mode","slots","segment","seed"])[cols].sort_index()
    q = d[(d.pool=="Q") & (d.order=="random") & (d.seed<OLD)].set_index(["mode","slots","segment","seed"])[cols].sort_index()
    pd.testing.assert_frame_equal(old,q,check_exact=False,rtol=0,atol=1e-7)
    e = pd.read_csv(r11.OUT.parent/"lin_round36"/"seeds.csv") if (r11.OUT.parent/"lin_round36"/"seeds.csv").exists() else None
    checked = len(q)
    if e is not None:
        e = e[(e.variant=="E2") & e.segment.isin((*PERIODS,FULL))].drop_duplicates(["segment","seed"]).set_index(["segment","seed"])[["cagr","mdd"]].sort_index()
        q = d[(d.pool=="E2") & (d.order=="random") & (d.seed<OLD)].set_index(["segment","seed"])[["cagr","mdd"]].sort_index()
        pd.testing.assert_frame_equal(e,q,check_exact=False,rtol=0,atol=1e-6)
        checked += len(q)
    return checked


def compare(d):
    """Each fixed order against the random orders of the same account."""
    rows = []
    for key,g in d.groupby(["pool","mode","slots","segment"]):
        for o,q in g[~g.order.str.startswith("random")].groupby("order"):
            q,luck = q.iloc[0],g[g.order==("random_flat" if o.endswith("_flat") else "random")]
            if not len(luck):
                continue
            rows.append(dict(zip(("pool","mode","slots","segment"),key),order=o,cagr=q.cagr,middle=luck.cagr.median(),low=luck.cagr.quantile(.025),high=luck.cagr.quantile(.975),
                             beat=100*(luck.cagr<q.cagr-EPS).mean(),mdd=q.mdd,mdd_middle=luck.mdd.median(),sharpe=q.sharpe,sharpe_middle=luck.sharpe.median(),
                             entries=q.entries,exposure=q.exposure,bought=q.bought,bought_middle=luck.bought.median()))
    return pd.DataFrame(rows)


# ---------- single trades ----------

def halves(t, rank, ret):
    """Per signal day: mean net return of the first half minus the second half, layers weighted by their size."""
    d = pd.DataFrame(dict(i=t.i.to_numpy(),tier=t.tier.to_numpy(),rank=rank,ret=ret)).sort_values(["i","tier","rank"],ascending=[True,True,False])
    g = d.groupby(["i","tier"])
    n,place = g.ret.transform("size"),g.cumcount()
    d["side"] = np.select([place<n//2,place>=n-n//2],[1,-1],0)
    d = d[(n>1) & (d.side!=0)]
    m = d.groupby(["i","tier","side"]).ret.mean().unstack("side")
    size = g.size().reindex(m.index)
    gap = (m[1]-m[-1])*size
    return (gap.groupby("i").sum()/size.groupby("i").sum()).rename("gap")


def quantile(df, p=.05):
    """Two-sided critical value of Student's t."""
    lo,hi = 0.,50.
    for _ in range(60):
        mid = (lo+hi)/2
        lo,hi = (mid,hi) if tail(mid,df)>p else (lo,mid)
    return (lo+hi)/2


def interval(v, group):
    """Mean with a 95% range that treats every signal day of one quarter as a single draw."""
    v = np.asarray(v,float)
    parts = pd.Series(v-v.mean()).groupby(np.asarray(group)).sum()
    n = len(parts)
    se = np.sqrt((parts**2).sum()*n/(n-1))/len(v)
    return v.mean(),se,v.mean()-quantile(n-1)*se,v.mean()+quantile(n-1)*se,n


def singles(pool):
    """All candidates of both data sets, whether or not an account had room for them."""
    parts = []
    for key,label in LABEL.items():
        dates,t0,t,paths,_ = candidates(key,"regular",pool)
        bars,z = r.pf.data.load(label)
        x = traits(t,bars,z["f_net"])
        ret = 100*np.array([p[-1]-1 for p in paths])
        day = dates[t.i]
        o = orders(t,x)
        q = pd.DataFrame(dict(key=key,i=t.i,day=day,stock=t.stock,tier=t.tier,ret=ret)).join(x).assign(taste=taste(t.i,x),**{"rank_"+c:o[c] for c in MAIN})
        parts.append(q[(t.entry>=t0).to_numpy()])
    q = pd.concat(parts,ignore_index=True)
    q["period"] = np.select([q.day<"2017-01-01",q.day<"2024-01-01"],PERIODS[:2],PERIODS[2])
    return q


def single_trades(pool):
    q = singles(pool)
    rows,groups = [],[]
    for c in MAIN:
        gap = pd.concat([halves(g,g["rank_"+c],g.ret).reset_index().assign(key=k) for k,g in q.groupby("key")])
        gap = gap.merge(q.drop_duplicates(["key","i"])[["key","i","day","period"]],on=["key","i"])
        for name,d in [("all",gap),*gap.groupby("period")]:
            mean,se,low,high,n = interval(d.gap,d.day.dt.to_period("Q").astype(str))
            rows.append(dict(pool=pool,order=c,period=name,days=len(d),quarters=n,gap=mean,se=se,low=low,high=high,p=tail(mean/se,n-1),detect=(quantile(n-1)+.84)*se))
        place = standing(q.key+q.i.astype(str),q[c],q.amount)
        part = np.select([place<=1/3,place<=2/3],["low","middle"],"high")
        for name,d in q.groupby(part):
            groups.append(dict(pool=pool,order=c,part=name,trades=len(d),ret=d.ret.mean(),median=d.ret.median(),win=100*(d.ret>0).mean(),hit50=100*(d.ret>=50).mean(),
                               ret_days=d.groupby(["key","i"]).ret.mean().mean(),amount=d.amount.median()/1e8))
    return pd.DataFrame(rows),pd.DataFrame(groups)


# ---------- verdict ----------

def verdict(acc, one):
    rows = []
    a = acc[acc.pool=="Q"].set_index(["order","mode","slots","segment"])
    s = one[(one.pool=="Q") & (one.period=="all")].set_index("order")
    for c in MAIN:
        def get(mode="regular", slots=10, seg=FULL, order=c):
            return a.loc[(order,mode,slots,seg)]
        x = get()
        checks = dict(single=s.low[c]>0,beat=x.beat>=97.5,periods=all(get(seg=p).cagr>get(seg=p).middle+EPS for p in PERIODS),risk=x.mdd>=x.mdd_middle-EPS,
                      reversed=get(order=c+"_reversed").cagr<x.middle-EPS,
                      settings=all(get(*q).cagr>get(*q).middle+EPS for q in (("opening",10),("exclude5",10),("regular",5),("regular",20))))
        rows.append(dict(order=c,passed=all(checks.values()),failed="|".join(k for k,v in checks.items() if not v),**checks))
    return pd.DataFrame(rows)


def run():
    CACHE.mkdir(parents=True,exist_ok=True)
    with ProcessPoolExecutor(max_workers=4) as pool:
        d = pd.concat(pool.map(simulate,CASES),ignore_index=True)
    print("random orders reproduced",verify(d),flush=True)
    d.to_pickle(CACHE/"accounts.pkl")
    acc = compare(d)
    one,groups = (pd.concat(q,ignore_index=True) for q in zip(*(single_trades(p) for p in ("Q","E2"))))
    v = verdict(acc,one)
    for name,frame in (("accounts",acc),("singles",one),("groups",groups),("verdict",v)):
        save(frame,name)
    return acc,one,groups,v


if __name__=="__main__":
    pd.set_option("display.width",260,"display.max_columns",40)
    for q in run():
        print(q.round(3).to_string(index=False))
