"""Round 37. Does "wait for a real pullback" carry information, or is it just fewer and later trades?
Rules, controls and gates were fixed first in research/lin_round37/design.md."""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
import argparse
import numpy as np
import pandas as pd
import research_lin_round36 as p

r, f, pf = p.r, p.f, p.pf
OUT = Path(__file__).resolve().parents[1]/"research"/"lin_round37"
CACHE = r.r11.CACHE.parent/"lin_round37"
FULL, P, EPS = r.FULL, r.P, r.EPS
RULE = dict(leave=1.03, back=1.03, days=20, fail=.97)          # frozen, same as round 36
GRID = {f"b{100*(band-1):.0f}d{days}":dict(RULE,leave=band,back=band,days=days)
        for band in (1.02,1.03,1.04,1.05) for days in (10,15,20,30)}
MAIN = "b3d20"
EXTRA = dict(fail95=dict(RULE,fail=.95), fail100=dict(RULE,fail=1.), leave5=dict(RULE,leave=1.05))
FILLS = ("limit","dear","late")      # no fill at a limit-up open, pay 0.5% more, buy at the close instead
MODES = ("few","late")               # random controls: fewer trades, or fewer trades at the same delays
SPAN, SEED = p.WINDOW["fixed"], 37
DRAWS = dict(trade=2000, account=500)
QUICK = 50                           # orderings used for each random control account


def save(df, name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.8f")


def read(name):
    return pd.read_csv(OUT/(name+".csv"),dtype={"stock":str})


# ---------- signals ----------

def resolve(low, close, k, neck, floor, leave, back, days, fail):
    """First real pullback after breakout day k: (signal day or -1, status)."""
    away = close[k]>leave*neck
    for t in range(k+1,min(k+days+1,len(close))):
        if not np.isfinite([low[t],close[t]]).all():
            return -1,"missing"
        if low[t]<floor or close[t]<fail*neck:
            return -1,"broken"
        if away and low[t]<=back*neck and close[t]>=neck:
            return t,"held"
        away = away or close[t]>leave*neck
    return -1,("timeout" if k+days<len(close) else "short")


def survives(low, close, k, neck, floor, days=RULE["days"], fail=RULE["fail"]):
    """How many days after k the breakout has neither failed nor gone missing, at most days."""
    for t in range(k+1,min(k+days+1,len(close))):
        if not np.isfinite([low[t],close[t]]).all() or low[t]<floor or close[t]<fail*neck:
            return t-1-k
    return min(k+days,len(close)-1)-k


def others(label, b, z):
    """The same pattern and breakout while the market is less than 10% off its 60-day high."""
    spans = r.PERIODS[label]
    mt = f.rg.market_regime_table(b,{},pd.Series(0.,index=b.index))
    e = f.n.detect(b,z["y"],z["y3"],spans[0][1],spans[-1][2])
    e = e[e.kind.eq("trend") & ~(mt.mkt_dd.to_numpy()[e.i]<=f.PULLBACK)]
    low,close,rows = b.l.to_numpy(),b.c.to_numpy(),[]
    for q in e.itertuples():
        _,k = r.wait_signal(low[:,q.j],close[:,q.j],q.i,q.L2,q.neck)
        if k>=0:
            rows.append((q.stock,q.j,k,q.neck,q.L2))
    return pd.DataFrame(rows,columns=["stock","j","k","neck","floor"]).drop_duplicates(["k","j"])


def collect(label):
    """All breakouts of one data set plus the net return of buying after each day they were still alive."""
    b,z = f.data.load(label)
    x = p.breakouts(label,b)[["stock","j","k","neck","floor"]].assign(pool="E1")
    y = others(label,b,z)
    y = y[~pd.MultiIndex.from_frame(y[["k","j"]]).isin(pd.MultiIndex.from_frame(x[["k","j"]]))]
    x = pd.concat([x,y.assign(pool="others")],ignore_index=True)
    arrays,mark,low,close = f.g.market_arrays(b),b.c.ffill().to_numpy(),b.l.to_numpy(),b.c.to_numpy()
    spans = [(q,*b.index.searchsorted([pd.Timestamp(a),pd.Timestamp(e)])) for q,a,e in r.PERIODS[label]]
    net,rows = np.full((len(x),RULE["days"]+1),np.nan),[]
    for n,q in enumerate(x.itertuples()):
        j,k = q.j,q.k
        t,status = resolve(low[:,j],close[:,j],k,q.neck,q.floor,**RULE)
        assert (t,status)==p.resolve(low[:,j],close[:,j],k,q.neck,q.floor)[:2]
        alive = survives(low[:,j],close[:,j],k,q.neck,q.floor)
        assert t<0 or t-k<=alive
        period,end = next((s,z0) for s,a,z0 in spans if a<=k<z0)
        mature = k+SPAN<end
        if mature:
            cut = k+SPAN+1
            part = tuple(a[:cut,j:j+1] for a in arrays),mark[:cut,j:j+1]
            for d in range(alive+1):
                one = p.lot(*part,k+d,0,"fixed")
                net[n,d] = 100*(one["path"][-1]-1) if one else np.nan
        rows.append(dict(label=label,period=period,name=z["name"][j],day=str(b.index[k].date()),year=b.index[k].year,
                         wait=t-k if t>=0 else -1,status=status,alive=alive,mature=mature,
                         **{f"d{d}":100*(close[k+d,j]/q.neck-1) if d<=alive else np.nan for d in range(net.shape[1])}))
    return pd.concat([x,pd.DataFrame(rows)],axis=1),net


# ---------- random controls ----------

def controls(rng, year, alive, wait, mode, n):
    """n random controls: (n, signals) row numbers and the delay of each signal, matched on breakout year.

    "late" hands the year's real waiting days to breakouts still alive that day. Whoever survives a longer wait also
    survives a shorter one, so shuffling from the longest wait down makes every matching equally likely.
    """
    rows,days,who = [],[],np.arange(n)
    for y in np.unique(year):
        pool = np.flatnonzero(year==y)
        pool = pool[np.argsort(-alive[pool],kind="stable")]
        d = np.sort(wait[pool][wait[pool]>0])[::-1]
        d = d if mode=="late" else np.zeros_like(d)
        deck = np.tile(pool,(n,1))
        for s,v in enumerate(d):
            pick = rng.integers(s,(alive[pool]>=v).sum(),n)
            taken = deck[who,pick]
            deck[who,pick] = deck[:,s]
            deck[:,s] = taken
        rows.append(deck[:,:len(d)])
        days.append(d)
    return np.hstack(rows),np.concatenate(days)


# ---------- accounts ----------

def lot(c, i, j, fill="open"):
    """One buy after signal day i, sold by the usual 20% / 60-day rule. None when it cannot be bought."""
    if fill=="open":
        return p.lot(c.arrays,c.mark,i,j,"fixed")
    first = i+1
    if first>=len(c.mark):
        return None
    o,h,l,enter,sell = (a[:,j:j+1] for a in c.arrays)
    if fill=="limit":
        cap = .10 if c.dates[first]>=pd.Timestamp("2015-06-01") else .07
        if o[first,0]/c.mark[i,j]-1>=cap-.006:           # price ticks keep limit prices slightly below the cap
            return None
    else:
        o,h,l = o.copy(),h.copy(),l.copy()
        if fill=="dear":
            o[first] *= 1.005
        else:
            o[first] = h[first] = l[first] = c.mark[first,j]
    return p.lot((o,h,l,enter,sell),c.mark[:,j:j+1],i,0,"fixed")


def ledger(entry, stock, paths, ranks, t0, T, slots):
    """Round 36 book for single lots and any number of slots, vectorised over orderings."""
    n,idx = len(ranks),np.arange(len(ranks))
    last = entry+np.array([len(q) for q in paths])-1
    equity,marked = np.ones((n,T)),np.zeros((n,T))
    release,free = np.zeros((n,T+1)),np.zeros((n,T+1),int)
    until = np.full((n,stock.max()+1),-1)
    count,cash,amount = np.zeros(n,int),np.ones(n),np.zeros((n,len(entry)))
    today = pd.Series(entry).groupby(entry).indices
    assert t0>0 and entry.min()>=t0 and last.max()<T
    for day in range(t0,T):
        cash += release[:,day]
        count -= free[:,day]
        if day in today:
            ids,slot = today[day],equity[:,day-1]/slots
            for k in ids[np.argsort(-ranks[:,ids],axis=1)].T:
                size = np.minimum(cash,slot)
                ok = (count<slots)&(until[idx,stock[k]]<day)&(size>=pf.MIN_FILL*slot)
                who,pick = idx[ok],k[ok]
                amount[who,pick] = size[ok]
                cash[who] -= size[ok]
                count[who] += 1
                until[who,stock[pick]] = last[pick]
                free[who,last[pick]+1] += 1
            for k in ids:
                who = np.flatnonzero(amount[:,k])
                value = amount[who,k,None]*paths[k]
                marked[who,day:last[k]+1] += value
                release[who,last[k]+1] += value[:,-1]
        equity[:,day] = cash+marked[:,day]
    assert count.max()<=slots and cash.min()>=-1e-10
    np.testing.assert_allclose(equity[:,-1],1+amount@np.array([q[-1]-1 for q in paths]),atol=1e-9,rtol=0)
    return equity,amount


@lru_cache(None)
def context(key):
    """Everything one account period needs, loaded once per process."""
    label = {q[0]:q[1] for q in pf.ACCOUNTS}[key]
    b,e,x = p.load(key)
    bundle = pd.read_pickle(r.r11.CACHE/(key+".pkl"))
    assert b.index.equals(bundle["dates"])
    core,paths = r.r11.get_variant_data(bundle,p.CORE)
    place = p.rank_keys(b,e,x)
    a = np.stack([np.random.default_rng(q).random(bundle["len_c9"])[core.r9_idx.to_numpy()] for q in range(r.N)])
    old = np.stack([np.random.default_rng([34,q]).random(len(place)) for q in range(r.N)])
    events = pd.read_pickle(CACHE/"breakouts.pkl")
    spans = [(s,*b.index.searchsorted([pd.Timestamp(z) for z in q]),*q) for s,acc,*q in pf.SEGMENTS if acc==key]
    return SimpleNamespace(key=key,dates=b.index,arrays=f.g.market_arrays(b),mark=b.c.ffill().to_numpy(),low=b.l.to_numpy(),
                           close=b.c.to_numpy(),core=core,paths=paths,prio=2+core.prio.to_numpy()+a,place=place,old=old,
                           t0=bundle["t0"],spans=spans,events={q:g.reset_index(drop=True) for q,g in events[events.label==label].groupby("pool")},
                           lots={},base={})


def chance(c, i, j):
    """Order among same-day candidates: round 36 numbers when that trade existed there, otherwise fixed by day and stock."""
    if (i,j) in c.place:
        return c.old[:,c.place[(i,j)]]
    return np.random.default_rng([SEED,i,j]).random(r.N)


def trades(c, signals, fill="open"):
    """(signal day, stock column) pairs that could be bought, each with its lot."""
    out = []
    for i,j in dict.fromkeys(signals):
        if (i,j,fill) not in c.lots:
            c.lots[(i,j,fill)] = lot(c,i,j,fill)
        if c.lots[(i,j,fill)]:
            out.append((i,j,c.lots[(i,j,fill)]))
    return out


def account(c, got, slots=10, seeds=r.N):
    n = len(c.core)
    entry = np.r_[c.core.entry,[q["entry"] for *_,q in got]].astype(int)
    stock = np.r_[c.core.j,[j for _,j,_ in got]].astype(int)
    ranks = np.column_stack([c.prio[:seeds],*(chance(c,i,j)[:seeds] for i,j,_ in got)])
    equity,amount = ledger(entry,stock,[*c.paths,*(q["path"] for *_,q in got)],ranks,c.t0,len(c.dates),slots)
    return equity,amount,entry,n


def baseline(c, slots, seeds):
    if (slots,seeds) not in c.base:
        c.base[(slots,seeds)] = account(c,[],slots,seeds)
    return c.base[(slots,seeds)]


def growth(c, equity):
    """Annual return per ordering for every segment of this account."""
    out = {}
    for s,lo,hi,*_ in c.spans:
        years = (c.dates[hi-1]-c.dates[lo-1]).days/365.25
        out[s] = 100*((equity[:,hi-1]/equity[:,lo-1])**(1/years)-1)
    return out


def measure(c, got, slots=10, **tags):
    equity,amount,entry,n = account(c,got,slots)
    kept = baseline(c,slots,r.N)[1][:,:n]>0
    out,rate = [],growth(c,equity)
    for s,lo,hi,a,z in c.spans:
        m = pd.DataFrame([pf.seg_metrics(y,c.dates,a,z) for y in equity])[["cagr","mdd"]]
        np.testing.assert_allclose(m.cagr,rate[s],atol=1e-9,rtol=0)
        inside = (entry>=lo)&(entry<hi)
        out.append(m.assign(segment=s,seed=np.arange(r.N),slots=slots,e1=(amount[:,n:]>0)[:,inside[n:]].sum(axis=1),
                            displaced=(kept&~(amount[:,:n]>0))[:,inside[:n]].sum(axis=1),**tags))
    return pd.concat(out,ignore_index=True)


def pullbacks(c, x, rule=RULE):
    found = ((resolve(c.low[:,q.j],c.close[:,q.j],q.k,q.neck,q.floor,**rule)[0],q.j) for q in x.itertuples())
    return [(t,j) for t,j in found if t>=0]


def weights(c, got):
    """Average profit of each bottom trade as a share of the account just before it was bought, summed by stock."""
    equity,amount,entry,n = account(c,got)
    share = amount[:,n:]/equity[:,entry[n:]-1]*np.array([q["path"][-1]-1 for *_,q in got])
    return pd.Series(100*share.mean(axis=0),index=[j for _,j,_ in got]).groupby(level=0).sum().sort_values(ascending=False)


def work(task):
    kind,key,*rest = task
    c = context(key)
    x = c.events["E1"]
    if kind=="control":
        mode,start,stop = rest
        base = growth(c,baseline(c,10,QUICK)[0])
        rows,days = controls(np.random.default_rng([SEED,MODES.index(mode),start]),x.year.to_numpy(),x.alive.to_numpy(),
                             x.wait.to_numpy(),mode,stop-start)
        out = []
        for q,row in enumerate(rows):
            got = trades(c,list(zip((x.k.to_numpy()[row]+days).tolist(),x.j.to_numpy()[row].tolist())))
            rate = growth(c,account(c,got,seeds=QUICK)[0])
            out += [dict(mode=mode,draw=start+q,segment=s,gain=np.median(rate[s]-base[s])) for s in rate]
        return kind,pd.DataFrame(out)
    if kind=="omit":
        got = trades(c,pullbacks(c,x))
        return kind,pd.concat([measure(c,[q for q in got if q[1] not in drop],omit=name).assign(size=len(drop))
                               for name,drop in rest[0]],ignore_index=True)
    out = []
    for name,pool,rule,fill,slots in rest[0]:
        y = c.events[pool]
        signals = [] if name=="E2" else list(zip(y.k.tolist(),y.j.tolist())) if name=="full" else pullbacks(c,y,rule)
        out.append(measure(c,trades(c,signals,fill),slots,variant=name,pool=pool,fill=fill))
    return kind,pd.concat(out,ignore_index=True)


def tasks():
    jobs = []
    for key in (FULL,"2012-16"):
        plan = [("E2","E1",None,"open",10),("full","E1",None,"open",10)]
        plan += [(v,"E1",rule,"open",10) for v,rule in {**GRID,**EXTRA}.items()]
        plan += [(MAIN,"E1",RULE,fill,10) for fill in FILLS]
        plan += [(v,"E1",RULE,"open",slots) for slots in (5,20) for v in ("E2","full",MAIN)]
        jobs += [("run",key,plan[q::3]) for q in range(3)]
        jobs += [("run",key,[(v,"others",RULE,"open",10)]) for v in ("full",MAIN)]
        jobs += [("control",key,mode,q,q+25) for mode in MODES for q in range(0,DRAWS["account"],25)]
    c = context(FULL)
    share = weights(c,trades(c,pullbacks(c,c.events["E1"])))
    names = c.events["E1"].drop_duplicates("j").set_index("j").stock
    each = [(names[j],[j]) for j in share.index]+[("top5",share.index[:5].tolist())]
    jobs += [("omit",FULL,each[q::8]) for q in range(8)]
    return jobs,pd.DataFrame(dict(stock=names[share.index].to_numpy(),share=share.to_numpy()))


def verify(data):
    """E2, buying the breakout and buying the pullback must reproduce round 36 ordering by ordering."""
    ref = pd.read_pickle(p.CACHE/"seeds.pkl")
    ref = ref[(ref.pool=="all")&(ref.exit=="fixed")&(ref.funding=="reserve")&(ref.omit=="none")]
    now = data[(data.pool=="E1")&(data.fill=="open")&(data.slots==10)]
    cols = ["cagr","mdd","e1","displaced"]
    for v,old in [("E2","E2"),("full","full"),(MAIN,"wait")]:
        a = now[now.variant==v].set_index(["segment","seed"])[cols].sort_index()
        b = ref[(ref.variant==old)&ref.segment.isin([*P,FULL])].set_index(["segment","seed"])[cols].sort_index()
        assert len(a)==4*r.N and a.index.equals(b.index)
        np.testing.assert_allclose(a,b,atol=1e-7,rtol=0)
        print("reproduced round 36",old,len(a),flush=True)


def run(workers):
    CACHE.mkdir(parents=True,exist_ok=True)
    with ProcessPoolExecutor(max_workers=min(2,workers)) as pool:
        parts = list(pool.map(collect,["old","new"]))
    pd.concat([x for x,_ in parts],ignore_index=True).to_pickle(CACHE/"breakouts.pkl")
    np.save(CACHE/"net.npy",np.vstack([net for _,net in parts]))
    jobs,share = tasks()
    found = {"run":[],"control":[],"omit":[]}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for kind,frame in pool.map(work,jobs):
            found[kind].append(frame)
    data = {kind:pd.concat(frames,ignore_index=True) for kind,frames in found.items()}
    verify(data["run"])
    share.to_pickle(CACHE/"share.pkl")
    for kind,frame in data.items():
        frame.to_pickle(CACHE/(kind+".pkl"))


if __name__=="__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workers",type=int,default=4)
    run(ap.parse_args().workers)
