"""Round 36. Two-lot entries after the round 35 neckline breakouts, see research/lin_round36/design.md."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import pandas as pd
import research_lin_round35 as p

r, f, pf = p.r, p.f, p.pf
OUT = Path(__file__).resolve().parents[1]/"research"/"lin_round36"
CACHE = r.r11.CACHE.parent/"lin_round36"
FAIL, BAND, DAYS, WAIT = .97, 1.03, 20, 5
FIRST = dict(full=1., wait=1., base=.5, half=.5, third=.3, either=.5, cut=.5)   # share bought in the first lot
MAIN = ["half","third","either","cut"]
LOOSE = [v+"_loose" for v in ("wait","half","third","either")]
VARIANTS = [*FIRST, *LOOSE]
EXITS = dict(fixed=dict(horizon=60,gain=.2,loss=.2), run=dict(horizon=None,gain=None,loss=.2,trail=.15))
WINDOW = dict(fixed=81, run=121)      # last observed day after k
AT_OPEN = {"time","delayed_stop","gap_stop","gap_target","bear_exit","trail_exit"}
DROP = dict(no2355=["2355"], no3715=["3715"], old=["2355","3715"])
CORE, EPS = "T_trail15", r.EPS


def save(df, name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.8f")


def read(name):
    return pd.read_csv(OUT/(name+".csv"),dtype={"stock":str})


# ---------- signals and lots ----------

def resolve(low, close, k, neck, floor, loose=False, strong=False):
    """Second-lot decision after breakout day k: (signal day or -1, status, day the decision is known)."""
    away = loose or close[k]>BAND*neck
    for t in range(k+1,min(k+DAYS+1,len(close))):
        if not np.isfinite([low[t],close[t]]).all():
            return -1,"missing",t
        if low[t]<floor or close[t]<FAIL*neck:
            return -1,"broken",t
        if away and low[t]<=BAND*neck and close[t]>=neck:
            return t,"held",t
        if strong and t>=k+WAIT and close[t]>close[k:t].max():
            return t,"strong",t
        away = away or close[t]>BAND*neck
    return -1,("timeout" if k+DAYS<len(close) else "short"),min(k+DAYS,len(close)-1)


def lot(arrays, mark, i, j, how, below=None):
    """Buy at the open after day i. Values are per unit of cash and net of all costs. below: daily flag, sell next open."""
    res = r.r11.outcome_swing(arrays,mark,i,j,bear_exit=below,**EXITS[how])
    if res["status"] in ("pending","untradable"):
        return None
    e,x = res["entry_i"],res.get("exit_i",len(mark)-1)
    path = mark[e:x+1,j]*.999/res["buy"]-.006
    if res["status"]=="closed":
        path[-1] = 1+res["net"]/100
    return dict(entry=e,exit=x,path=path,reason=res.get("reason","open"))


def plan(arrays, mark, low, close, k, j, neck, floor, variant, how):
    """One slot. hold is the last day unspent cash stays reserved, None when nothing is reserved."""
    name,_,tail = variant.partition("_")
    t,status,known = resolve(low[:,j],close[:,j],k,neck,floor,loose=bool(tail),strong=name=="either")
    if name=="wait":
        first = lot(arrays,mark,t,j,how) if t>=0 else None
        return dict(signal=t,share=1.,first=first,second=None,hold=None,status=status) if first else None
    first = lot(arrays,mark,k,j,how)
    if first is None:
        return None
    if name in ("full","base"):
        return dict(signal=k,share=FIRST[name],first=first,second=None,hold=None,status=status)
    second = None
    if t>=0:
        gone = first["exit"]<t+1 or (first["exit"]==t+1 and first["reason"] in AT_OPEN)
        if gone:
            status = "closed"
        else:
            second = lot(arrays,mark,t,j,how,mark[:,j]<FAIL*neck if name=="cut" else None)
            if second is None:
                status,known = "unfilled",min(t+1,len(mark)-1)
    hold = first["exit"] if status=="closed" else min(known,first["exit"])
    return dict(signal=k,share=FIRST[name],first=first,second=second,status=status,hold=None if second else hold)


# ---------- ten-slot book ----------

def book(t, plans, ranks, t0, T, reserve=True):
    """Vectorised over seeds. t has entry, j. Lots settle next day; a name keeps one slot until its last lot is sold."""
    n,idx = len(ranks),np.arange(len(ranks))
    entry,stock = t.entry.to_numpy(),t.j.to_numpy()
    share = np.array([q["share"] for q in plans])
    split = np.array([q["second"] is not None or q["hold"] is not None for q in plans])
    upfront = np.where(split&reserve,1.,share)       # part of the slot taken out of cash on day one
    end1 = np.array([q["first"]["exit"] for q in plans])
    equity = np.ones((n,T))
    marked,locked = np.zeros((n,T)),np.zeros((n,T))
    release = np.zeros((n,T+1))
    free = np.zeros((n,T+1),int)
    until = np.full((n,stock.max()+1),-1)
    count,cash = np.zeros(n,int),np.ones(n)
    budget,extra = np.zeros((n,len(t))),np.zeros((n,len(t)))
    todays = t.groupby("entry").indices
    adds = {}
    for k,q in enumerate(plans):
        assert len(q["first"]["path"])==end1[k]-entry[k]+1 and q["first"]["entry"]==entry[k]
        if q["second"]:
            assert entry[k]<q["second"]["entry"]<=end1[k]
            adds.setdefault(q["second"]["entry"],[]).append(k)
    assert t0>0 and entry.min()>=t0

    def buy(who, k, size, leg):
        a,z = leg["entry"],leg["exit"]
        marked[who,a:z+1] += size[:,None]*leg["path"]
        release[who,z+1] += size*leg["path"][-1]

    for day in range(t0,T):
        cash += release[:,day]
        count -= free[:,day]
        if day in todays:
            ids = todays[day]
            slot = equity[:,day-1]/10
            for k in ids[np.argsort(-ranks[:,ids],axis=1)].T:
                size = np.minimum(cash,slot)
                ok = (count<10)&(until[idx,stock[k]]<day)&(size>=pf.MIN_FILL*slot)
                who,pick = idx[ok],k[ok]
                budget[who,pick] = size[ok]
                cash[who] -= size[ok]*upfront[pick]
                count[who] += 1
                until[who,stock[pick]] = end1[pick]
                free[who,end1[pick]+1] += 1
            for k in ids:
                who = np.flatnonzero(budget[:,k])
                size,q = budget[who,k],plans[k]
                buy(who,k,size*share[k],q["first"])
                if reserve and split[k]:
                    rest = size*(1-share[k])
                    last = q["hold"] if q["second"] is None else q["second"]["entry"]-1
                    locked[who,day:last+1] += rest[:,None]
                    if q["second"] is None:
                        release[who,last+1] += rest
        for k in adds.get(day,[]):
            who = np.flatnonzero(budget[:,k])
            size = budget[who,k]*(1-share[k])
            if not reserve:
                room = np.minimum(size,cash[who])
                ok = room>=pf.MIN_FILL*size
                who,size = who[ok],room[ok]
                cash[who] -= size
            leg = plans[k]["second"]
            buy(who,k,size,leg)
            extra[who,k] = size
            if leg["exit"]>end1[k]:
                until[who,stock[k]] = leg["exit"]
                free[who,end1[k]+1] -= 1
                free[who,leg["exit"]+1] += 1
        assert count.max()<=10 and cash.min()>=-1e-10
        equity[:,day] = cash+marked[:,day]+locked[:,day]
    gain = np.array([q["first"]["path"][-1]-1 for q in plans])*share
    gain2 = np.array([q["second"]["path"][-1]-1 if q["second"] else 0. for q in plans])
    np.testing.assert_allclose(equity[:,-1],1+budget@gain+extra@gain2,atol=1e-9,rtol=0)
    return equity,budget>0,marked,extra>0


# ---------- inputs ----------

def breakouts(label, b):
    """Round 35 breakouts with levels rebuilt from the pivot dates; one row per stock and breakout day."""
    x,e = p.read("events"),r.read("events")
    periods = [q for q,*_ in r.PERIODS[label]]
    x = x[x.period.isin(periods)].merge(e[["day","stock","left","right"]].rename(columns={"day":"original"}),
                                        on=["original","stock"],validate="1:1")
    left,right = (b.index.get_indexer(pd.to_datetime(x[c])) for c in ("left","right"))
    low,high = b.l.to_numpy(),b.h.to_numpy()
    x["floor"] = low[right,x.j]
    x["neck"] = [high[a+1:z,j].max() for a,z,j in zip(left,right,x.j)]
    np.testing.assert_allclose(x.neck,p.read("events").set_index(["original","stock"]).neck.loc[
        list(zip(x.original,x.stock))],atol=1e-8,rtol=0)
    x = x.drop_duplicates(["k","j"]).reset_index(drop=True)
    for row in x.itertuples():
        old = p.retest(low[:,row.j],b.c.to_numpy()[:,row.j],row.k,row.neck,row.floor)
        assert old==(row.retest_i,row.status)
        assert resolve(low[:,row.j],b.c.to_numpy()[:,row.j],row.k,row.neck,row.floor,loose=True)[:2]==old
    return x


def pools(x):
    return {"higher":x[x.higher],"all":x}


def rank_keys(b, e, x):
    """Round 34 and 35 random positions first, so shared trades keep their old order."""
    old = r.candidates(e)[["i","j"]].drop_duplicates().sort_values(["i","j"])
    prev = pd.concat([old,p.choose(p.read("events").pipe(lambda d:d[d.period.isin(e.period.unique())]),"retest")
                      .sort_values(["i","j"])]).drop_duplicates()
    low,close = b.l.to_numpy(),b.c.to_numpy()
    new = [(row.k,row.j) for row in x.itertuples()]
    for loose in (True,False):
        for row in x.itertuples():
            t,*_ = resolve(low[:,row.j],close[:,row.j],row.k,row.neck,row.floor,loose=loose)
            if t>=0:
                new.append((t,row.j))
    keys = pd.concat([prev,pd.DataFrame(sorted(set(new)),columns=["i","j"])]).drop_duplicates()
    # Trades that could never fill were dropped before drawing in round 35, keep that rule.
    can = f.g.market_arrays(b)[3]
    keys = keys[[i+1<len(b) and can[i+1,j] for i,j in keys.itertuples(index=False)]]
    return {key:n for n,key in enumerate(keys.itertuples(index=False,name=None))}


def load(key):
    label = {q[0]:q[1] for q in pf.ACCOUNTS}[key]
    b,_ = f.data.load(label)
    e = r.read("events")
    e = e[e.period.isin([q for q,*_ in r.PERIODS[label]])]
    return b,e,breakouts(label,b)


# ---------- accounts ----------

def simulate(task):
    """task: account, pool, exit, variants, funding, omitted stocks."""
    key,pool,how,variants,reserve,omit = task
    b,e,x = load(key)
    bundle = pd.read_pickle(r.r11.CACHE/(key+".pkl"))
    assert b.index.equals(bundle["dates"])
    core,paths = r.r11.get_variant_data(bundle,CORE)
    place = rank_keys(b,e,x)
    a = np.stack([np.random.default_rng(q).random(bundle["len_c9"])[core.r9_idx.to_numpy()] for q in range(r.N)])
    z = np.stack([np.random.default_rng([34,q]).random(len(place)) for q in range(r.N)])
    base = [dict(share=1.,second=None,hold=None,first=dict(entry=u,exit=v,path=w))
            for u,v,w in zip(core.entry,core.exit,paths)]
    arrays,mark,low,close = f.g.market_arrays(b),b.c.ffill().to_numpy(),b.l.to_numpy(),b.c.to_numpy()
    sample = pools(x)[pool]
    if omit in DROP:
        recent = sample.day>="2026-01-01"
        assert set(sample.loc[recent & sample.higher,"stock"])=={"2355","3715"}
        sample = sample[~(recent & sample.stock.isin(DROP[omit]))]
    elif omit:
        sample = sample[~sample.day.str.startswith(omit)]
    spans = [(s,*q) for s,acc,*q in pf.SEGMENTS if acc==key]
    if key==r.FULL:
        spans.append(("2017-25","2017-01-01","2026-01-01"))
    output,kept = [],None
    for v in ["E2",*variants]:
        got = [] if v=="E2" else [(row,plan(arrays,mark,low,close,row.k,row.j,row.neck,row.floor,v,how))
                                  for row in sample.itertuples()]
        got = [(row,q) for row,q in got if q]
        t = pd.DataFrame(dict(entry=[*core.entry,*(q["first"]["entry"] for _,q in got)],
                              j=[*core.j,*(row.j for row,_ in got)]))
        assert not t.iloc[len(core):].duplicated().any()
        score = np.hstack([2+core.prio.to_numpy()+a,z[:,[place[(q["signal"],row.j)] for row,q in got]]])
        eq,fills,marked,added = book(t,base+[q for _,q in got],score,bundle["t0"],len(b),reserve)
        bought = fills[:,:len(core)]
        kept = bought if v=="E2" else kept
        for seg,a0,z0 in spans:
            lo,hi = b.index.searchsorted([pd.Timestamp(a0),pd.Timestamp(z0)])
            active = t.entry.between(lo,hi-1).to_numpy()
            m = pd.DataFrame([pf.seg_metrics(y,b.index,a0,z0) for y in eq])[["cagr","mdd"]]
            output.append(m.assign(pool=pool,exit=how,funding="reserve" if reserve else "free",omit=omit or "none",
                                   segment=seg,variant=v,seed=np.arange(r.N),
                                   e1=(fills[:,len(core):]&active[len(core):]).sum(axis=1),
                                   adds=(added[:,len(core):]&active[len(core):]).sum(axis=1),
                                   e2=bought[:,active[:len(core)]].sum(axis=1),
                                   displaced=(kept&~bought&active[:len(core)]).sum(axis=1),
                                   invested=100*(marked[:,lo:hi]/eq[:,lo:hi]).mean(axis=1)))
    print(*[key,pool,how,"reserve" if reserve else "free",omit or "-",len(variants)],flush=True)
    return pd.concat(output,ignore_index=True)


def tasks():
    """Long 2017-26 runs are split so four workers stay busy."""
    jobs = []
    for key in (r.FULL,"2012-16"):
        for pool in ("higher","all"):
            for how in EXITS:
                parts = [VARIANTS[:4],VARIANTS[4:8],VARIANTS[8:]] if key==r.FULL else [VARIANTS]
                jobs += [(key,pool,how,part,True,None) for part in parts]
    jobs += [(key,"higher","fixed",MAIN,False,None) for key in (r.FULL,"2012-16")]
    jobs += [(r.FULL,"higher","fixed",["full","wait",*MAIN,*LOOSE],True,omit) for omit in DROP]
    # Post-hoc: drop one trigger year, or the two decisive stocks, for the pullback-only control in the wide pool.
    years = sorted(load(r.FULL)[2].day.str[:4].unique())
    jobs += [(r.FULL,"all","fixed",["full","wait"],True,omit) for omit in (*years,"old")]
    return jobs


def verify(data):
    """Single-lot books must reproduce round 35 seed by seed."""
    ref = p.read("seeds")
    cols = ["cagr","mdd","e1","e2","displaced"]
    now = data[(data.pool=="higher")&(data.exit=="fixed")&(data.funding=="reserve")&(data.omit=="none")
               &data.segment.ne("2017-25")]
    for v,old in [("E2","E2"),("full","break"),("wait_loose","retest")]:
        a = now[now.variant==v].drop_duplicates(["segment","seed"]).set_index(["segment","seed"])[cols].sort_index()
        b = ref[ref.variant==old].set_index(["segment","seed"])[cols].sort_index()
        assert len(a)==800 and a.index.equals(b.index)
        np.testing.assert_allclose(a,b,atol=1e-7,rtol=0)
        print("reproduced",old,len(a),flush=True)


def run():
    CACHE.mkdir(parents=True,exist_ok=True)
    with ProcessPoolExecutor(max_workers=4) as workers:
        data = pd.concat(workers.map(simulate,tasks()),ignore_index=True)
    data = data.drop_duplicates(["pool","exit","funding","omit","segment","variant","seed"]).reset_index(drop=True)
    verify(data)
    data.to_pickle(CACHE/"seeds.pkl")


if __name__=="__main__":
    run()
