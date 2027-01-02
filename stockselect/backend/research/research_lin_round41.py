"""Round 41. Since 2012, a model names what he would have named among each day's surging stocks. Do those stocks do better?
Pools, orders and gates were fixed first in research/lin_round41/design.md."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pandas as pd
import research_lin_round40 as p
from research_lin_round38 import net
from research_lin_round39 import tail

r,WEIGHTS,LABEL,PERIODS = p.r,p.WEIGHTS,p.LABEL,p.PERIODS
OUT = Path(__file__).resolve().parents[1]/"research"/"lin_round41"
FLOOR,SEEN = 20e6,55                   # 20-day average turnover, bars needed in the last 60 days
WIDER = pd.Timestamp("2015-06-01")     # the daily price limit went from 7% to 10%
TOP,OTHERS,GAP,HOLD = 3,5,20,20        # picks per day, fewest others, days before a stock can be picked again, holding days
ORDERS = dict(taste="照他的口味",bias="離 20 日線最遠",amount="成交金額最大",done="創 60 日新高",foreign5="外資買超最多")
MAIN = ("taste","bias")
LEVEL = .025                           # two main questions share a 5% error
DRAWS,SEED = 200,41


def save(df, name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT/(name+".csv"),encoding="utf-8-sig",**q)


# ---------- data ----------

def describe(b, flow, start, end):
    """Daily arrays (days, stocks): who surged, who could be bought, and the four things he looks at.
    Everything is known after that day's close; chip data stops the day before."""
    days = b.c.index
    c,o,last = b.c.to_numpy(),b.o.to_numpy(),b.c.ffill()
    before = last.shift(1).to_numpy()
    limit = np.where(days<WIDER,.07,.10)[:,None]
    amount = b.amt.fillna(0).rolling(20).mean().to_numpy()
    seen = b.c.notna().rolling(60).sum().to_numpy()
    traded = b.vol.fillna(0).rolling(5).sum().shift(1).to_numpy()
    bought = pd.DataFrame(flow).rolling(5,min_periods=4).sum().shift(1).to_numpy()
    old = b.c.shift(1).rolling(60,min_periods=40).max().to_numpy()
    m = SimpleNamespace(days=days,ids=b.c.columns,o=o)
    m.ready = np.isfinite(c) & (seen>=SEEN) & (amount>=FLOOR)
    m.hot = m.ready & (c/before-1>=.9*limit-1e-9)
    priced = np.isfinite(o) & (o>0)
    m.buyable = priced & ~(((b.h-b.l).to_numpy()<=1e-4) & (c/before-1>=limit-.005))      # one-price limit-up cannot be bought
    m.easy = m.buyable & ~(o/before-1>=limit-.005)                                        # stricter: no buy when it opens at the limit
    m.exit = pd.DataFrame(np.where(priced,o,np.nan)).bfill(limit=10).fillna(pd.DataFrame(last.to_numpy())).to_numpy()
    m.traits = dict(amount=amount,bias=(last/last.rolling(20).mean()-1).to_numpy(),done=np.where(np.isfinite(old) & np.isfinite(c),c>old,np.nan),
                    foreign5=bought/np.where(traded>0,traded,np.nan))
    lo,hi = days.searchsorted(pd.to_datetime([start,end]))
    m.window = range(lo,min(hi,len(days)-1))                               # signal days that have a next session
    return m


def load(key):
    label,start,end = next((v,a,z or "2100-01-01") for k,v,a,z in r.pf.ACCOUNTS if k==key)
    b,z = r.pf.data.load(label)
    m = describe(b,z["f_net"],start,end)
    e = p.b.r29.etf(m.days)
    op = e.adj_open.where(e.adj_open>0)
    m.etf = (op.to_numpy(),op.bfill(limit=10).fillna(e.adj_close.ffill()).to_numpy())
    m.name = pd.Series(z["name"].astype(str),index=m.ids)
    return m


# ---------- picking ----------

def standing(v):
    """Ranks from -1 to 1 inside one pool; unknown values sit in the middle."""
    v = np.asarray(v,float)
    known,out = np.isfinite(v),np.zeros(len(v))
    x = v[known]
    if len(x)>1:
        below,same = (x[:,None]>x).sum(axis=1),(x[:,None]==x).sum(axis=1)
        out[known] = (2*below+same-1)/(len(x)-1)-1
    return out


def scorer(m, order, rng=None):
    """Score of every pool member on one day; the highest are picked first."""
    if order=="random":
        return lambda t,pool: rng.random(len(pool))
    if order=="taste":
        return lambda t,pool: sum(w*standing(m.traits[k][t,pool]) for k,w in WEIGHTS.items())
    return lambda t,pool: standing(m.traits[order][t,pool])


def choose(m, score, top=TOP, fill="buyable", seed=SEED):
    """Day by day: (day, picked, passed over). A stock picked in the last 20 sessions sits out; ties are drawn by lot."""
    last,rows,lot = np.full(len(m.ids),-10**9),[],np.random.default_rng(seed)
    can = getattr(m,fill)
    for t in m.window:
        pool = np.flatnonzero(m.hot[t] & can[t+1])
        pool = pool[t-last[pool]>GAP]
        if len(pool)<TOP+OTHERS:
            continue
        order = pool[np.lexsort((lot.random(len(pool)),-score(t,pool)))]
        last[order[:top]] = t
        rows.append((t,order[:top],order[top:]))
    return rows


# ---------- afterwards ----------

def ahead(m, h):
    """(days, stocks) gross return in percent from the open after each day to the open h days later. Rows without a full window are left out."""
    known = m.__dict__.setdefault("forward",{})
    if h not in known:
        known[h] = 100*(m.exit[1+h:]/m.o[1:len(m.days)-h]-1)
    return known[h]


def outcomes(m, rows, h=HOLD):
    """Percent per signal day with a full window: picks, the others, 0050 and every liquid electronics stock."""
    f,(op,sold),got = ahead(m,h),m.etf,[]
    cost = lambda v: 100*net(v/100)
    for t,picked,rest in rows:
        if t<len(f):
            a,b = f[t,picked],f[t,rest]
            got.append((m.days[t],a.mean(),b.mean(),a.mean()-b.mean(),cost(a).mean(),cost(b).mean(),100*(sold[t+1+h]/op[t+1]-1),f[t,m.ready[t] & m.buyable[t+1]].mean(),len(a)+len(b)))
    return pd.DataFrame(got,columns=["day","picked","rest","gap","picked_net","rest_net","etf","market","pool"])


def against_etf(d):
    """Net return of picks and of the others minus 0050 over the same days, usual 95% range. Added after the first results."""
    d,rows = d[d.etf.notna()],[]
    for name,g in [("all",d),*d.groupby(period(d.day))]:
        for who in ("picked","rest"):
            rows.append(dict(who=who,period=name,**interval(g[who+"_net"]-g.etf,g.day,.05)))
    return pd.DataFrame(rows)


def carried(markets, order):
    """How many picks beat the others' average, and how much the best five stocks contribute. Added after the first results."""
    rows = []
    for m in markets:
        f = ahead(m,HOLD)
        rows += [(m.ids[j],f[t,j]-f[t,b].mean()) for t,a,b in choose(m,scorer(m,order)) if t<len(f) for j in a]
    d = pd.DataFrame(rows,columns=["stock","lift"])
    worth = d.groupby("stock").lift.sum().sort_values(ascending=False)/len(d)
    return dict(order=order,picks=len(d),stocks=len(worth),above=100*(d.lift>0).mean(),gap=worth.sum(),without_five=worth.iloc[5:].sum())


def interval(v, day, level=LEVEL):
    """Mean and its range when all signal days of one quarter count as a single draw."""
    v = np.asarray(v,float)
    parts = pd.Series(v-v.mean()).groupby(pd.DatetimeIndex(day).to_period("Q").astype(str)).sum()
    n = len(parts)
    se = np.sqrt((parts**2).sum()*n/(n-1))/len(v)
    k = p.quantile(n-1,level)
    return dict(days=len(v),quarters=n,gap=v.mean(),se=se,low=v.mean()-k*se,high=v.mean()+k*se,p=tail(v.mean()/se,n-1))


def period(day):
    day = pd.DatetimeIndex(day)
    return np.select([day<"2017-01-01",day<"2024-01-01"],PERIODS[:2],PERIODS[2])


def ways():
    """(order, picks, holding days, fill rule): the two main tests first, the rest only describe."""
    out = [(o,TOP,HOLD,"buyable") for o in ORDERS]
    for o in MAIN:
        out += [(o,1,HOLD,"buyable"),(o,5,HOLD,"buyable"),(o,TOP,5,"buyable"),(o,TOP,10,"buyable"),(o,TOP,60,"buyable"),(o,TOP,HOLD,"easy")]
    return out


def test(markets):
    rows,daily = [],[]
    for order,top,h,fill in ways():
        parts,names = [],[]
        for m in markets:
            chosen = choose(m,scorer(m,order),top,fill)
            parts.append(outcomes(m,chosen,h))
            names += [("、".join(m.name.iloc[j] for j in a)) for t,a,_ in chosen if t+1+h<len(m.days)]
        d = pd.concat(parts,ignore_index=True)
        base = dict(order=order,label=ORDERS[order],top=top,hold=h,fill=fill)
        for name,g in [("all",d),*d.groupby(period(d.day))]:
            rows.append(dict(base,period=name,**interval(g.gap,g.day),**g[["picked","rest","picked_net","rest_net","etf","market"]].mean(),
                             better=100*(g.gap>0).mean(),median=g.gap.median(),pool=g["pool"].median()))
        if order in MAIN and (top,h,fill)==(TOP,HOLD,"buyable"):
            daily.append(d.assign(order=order,names=names))
    return pd.DataFrame(rows),pd.concat(daily,ignore_index=True)


def lottery(seeds):
    """Mean gap when the three stocks are drawn at random: has to sit around zero."""
    markets = [load(k) for k in LABEL]
    out = []
    for s in seeds:
        rng = np.random.default_rng([SEED,s])
        gap = [f[t,a].mean()-f[t,b].mean() for m in markets for f in [ahead(m,HOLD)] for t,a,b in choose(m,scorer(m,"random",rng),seed=s) if t<len(f)]
        out.append((s,len(gap),np.mean(gap)))
    return pd.DataFrame(out,columns=["seed","days","gap"])


def verdict(t):
    rows = []
    q = t[(t.top==TOP) & (t.hold==HOLD) & (t.fill=="buyable")].set_index(["order","period"])
    for o in MAIN:
        x,parts = q.loc[(o,"all")],[q.gap[(o,k)] for k in PERIODS]
        better,worse = x.low>0 and min(parts)>0,x.high<0 and max(parts)<0
        rows.append(dict(order=o,gap=x.gap,low=x.low,high=x.high,result="比較會漲" if better else "比較差" if worse else "分不出來"))
    return pd.DataFrame(rows)


# ---------- is the model a fair copy of him? ----------

def real_namings(m):
    """His strong-day namings of electronics stocks against the same day's surging stocks, in this round's own data."""
    import research_lin_round38 as s
    import research_lin_round39 as q
    shows,m2,f = s.setup()
    traits = q.describe(shows,m2,f)
    old = q.pools(shows,m2,f)
    old = old[(old.kind=="strong") & (old["size"]>=q.LEAST)]
    score,rows = scorer(m,"taste"),[]
    for x in old.itertuples():
        there = q.choices(old.loc[[x.Index]],{k:traits[k] for k in WEIGHTS})
        hit39 = q.hits(there,lambda v: v@np.array(list(WEIGHTS.values()))).hit.iloc[0]
        t = m.days.searchsorted(x.day,side="right")-1
        if x.group=="非電子" or m.days[t]!=x.day or x.stock not in m.ids or not m.hot[t,m.ids.get_loc(x.stock)]:
            rows.append(dict(day=x.day,stock=x.stock,name=x.name,used=False,hit39=hit39))
            continue
        j = m.ids.get_loc(x.stock)
        recent = {n for k in range(max(0,x.stream-s.GAP),x.stream+1) for n in shows[k].stocks}
        pool = np.r_[j,np.flatnonzero(m.hot[t] & ~m.ids.isin(recent))]
        v = score(t,pool)
        order = np.argsort(-v,kind="stable")
        row = dict(day=x.day,stock=x.stock,name=x.name,used=True,hit39=hit39,pool=len(pool),position=1+int((v[1:]>v[0]).sum()),hit=float((v[1:]>v[0]).sum()<TOP))
        f = ahead(m,HOLD)
        if t<len(f) and m.buyable[t+1,j]:
            others = [pool[k] for k in order if k!=0 and m.buyable[t+1,pool[k]]]
            row |= dict(named=f[t,j],model=f[t,others[:TOP]].mean(),rest=f[t,others[TOP:]].mean() if len(others)>TOP else np.nan)
        rows.append(row)
    return pd.DataFrame(rows)


def run():
    markets = [load(k) for k in LABEL]
    with ProcessPoolExecutor(max_workers=4) as pool:
        luck = pd.concat(pool.map(lottery,[range(a,DRAWS,4) for a in range(4)]),ignore_index=True).sort_values("seed")
    print("random picks: mean gap",round(luck.gap.mean(),4),"spread",luck.gap.std().round(3),flush=True)
    assert abs(luck.gap.mean())<.1
    real = real_namings(markets[list(LABEL).index(p.FULL)])
    used = real[real.used]
    print("copy of him: top three here",round(100*used.hit.mean(),1),"round 39 pools",round(100*used.hit39.mean(),1),"namings",len(used),flush=True)
    assert abs(used.hit.mean()-used.hit39.mean())<.05
    t,daily = test(markets)
    v = verdict(t)
    daily["year"] = daily.day.dt.year
    years = daily.groupby(["order","year"]).agg(days=("gap","size"),gap=("gap","mean"),picked=("picked_net","mean"),rest=("rest_net","mean"),etf=("etf","mean")).reset_index()
    etf = pd.concat([against_etf(g).assign(order=o) for o,g in daily.groupby("order")])
    extra = pd.DataFrame([carried(markets,o) for o in MAIN])
    for name,frame in (("gaps",t),("verdict",v),("years",years),("daily",daily.drop(columns="year")),("random",luck),("real",real),("etf",etf),("carried",extra)):
        save(frame,name)
    return t,v,years,etf,extra


if __name__=="__main__":
    pd.set_option("display.width",250,"display.max_columns",40,"display.max_rows",200)
    for q in run():
        print(q.round(3).to_string(index=False))
