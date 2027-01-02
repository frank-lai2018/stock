"""Round 52. Which rules of the research baseline carry its result? Seven switches, 128 combinations, on the completed data.
Rules, questions and labels were fixed first in research/lin_round52/design.md. Offline: the completed data of round 43.
A hole found on the way, no breakouts for 12 weeks after a holiday week, is filled as fixed in research/lin_round52/addendum.md."""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from math import factorial
from pathlib import Path
from types import SimpleNamespace
import argparse

import numpy as np
import pandas as pd

import research_lin_round41 as r41
import research_lin_round43 as b43
import research_lin_round44 as b44
from research_lin_round19 import EPS
from research_lin_round51 import first_sale

OUT = Path(__file__).resolve().parents[1]/"research"/"lin_round52"
CACHE = b43.CACHE.parent/"lin_round52"
KEYS = tuple(b43.LABEL)
RULES = ("breakout","revenue","pattern","order","above","weak","trail")
LABELS = dict(breakout="只買突破的",revenue="營收要成長",pattern="型態要好",order="法人和營收創高的先買",above="加權在季線上才買",weak="大盤轉弱全部賣",trail="沒跌就續抱")
PICK,TIME = RULES[:4],RULES[4:]                                            # what to buy; when to buy and sell
ALL = 2**len(RULES)-1
SPANS = ("2012-16","2017-23","2024-26")                                     # the three periods; "2017-26" is measured as well
FULL = b43.FULL
N,MANY,SETS,SLOTS,HOLD = 300,1000,200,10,40
SIDE = (20,60)                                                              # other holding times, described only
LEVEL,SHARE,SHALLOW,SAME = .01,75,1.,1.                                      # two-sided range, contexts, points of drawdown, points for the short version
FEWEST = 3                                                                  # stocks with and without a trait that an evening needs
LOSS,TRAIL,BUY,SELL,COST = .20,.15,1.001,.999,.006
FILL = b43.pf.MIN_FILL
TAILS = {"":"blank","_filled":"skip","_calendar":"calendar"}                 # how a week without any trading is treated: as in the rounds before; as corrected; another way, described only
WEEKS,GROWTH,CAP,BIG,BAD = (4,8,12,26,52),(0,10,20,30,50),30,30,-15         # only for the looks added after the results


def save(df, name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT/(name+".csv"),encoding="utf-8-sig",**q)


def bits(*on):
    return sum(1<<RULES.index(k) for k in on)


NAMED = {"none":0,"pick":bits(*PICK),"time":bits(*TIME),"all":ALL}


# ---------- the switches, evening by evening ----------

def quality(m, t, opening):
    """How many of the four traits of round 19 a stock shows on the evenings t; as pre_quality there, but for every stock at once."""
    b,c,o,low,vol = m.b,m.b.c.to_numpy(),m.b.o.to_numpy(),m.b.l.to_numpy(),m.b.vol.to_numpy()
    week = m.days.to_period("W-SUN")
    top,bottom = b.h.groupby(week).cummax().to_numpy()[t],b.l.groupby(week).cummin().to_numpy()[t]
    ratio = (b.vol/b.vol.shift().rolling(20).mean()).to_numpy()[t]
    span,last = top-bottom,c[t]
    score = ((span>0) & (last-bottom+EPS>=.75*span) & (last+EPS>=1.04*opening) & (ratio+EPS>=1.2)).astype(int)
    tw = m.tw.to_numpy()
    for k,i in enumerate(t):
        w,v = c[i-10:i+1],vol[i-9:i+1]
        up,down = np.diff(w,axis=0)>0,np.diff(w,axis=0)<0
        with np.errstate(invalid="ignore",divide="ignore"):
            more = np.where(up,v,0).sum(axis=0)/up.sum(axis=0)+EPS>=1.2*(np.where(down,v,0).sum(axis=0)/down.sum(axis=0))
        score[k] += np.isfinite(w).all(axis=0) & np.isfinite(v).all(axis=0) & up.any(axis=0) & (~down.any(axis=0) | more)
        before,x,y,z = c[i-6:i-1],o[i-5:i],c[i-5:i],low[i-5:i]
        whole = np.isfinite(before).all(axis=0) & np.isfinite(x+y+z).all(axis=0)
        score[k] += whole & (x-y<.03*before-EPS).all(axis=0) & (z[2:].min(axis=0)+EPS>=z[:2].min(axis=0))
        w,g = c[i-20:i+1],tw[i-20:i+1]
        r,g = w[1:]/w[:-1]-1,g[1:]/g[:-1]-1
        if (g<0).any():
            score[k] += np.isfinite(w).all(axis=0) & (r[g<0].mean(axis=0)>g[g<0].mean())
    return score


def ceiling(b, weeks=12, closed="skip"):
    """Highest price of the weeks before, by the Sunday of the week. A stock's own missing week leaves it unknown.
    closed: a week in which the exchange never opened is no week (skip), a week without a price of its own (calendar),
    or, as the rounds up to 51 had it, a missing week of every stock, so that nothing is a breakout for 12 weeks (blank)."""
    high = b.h.resample("W-SUN").max()
    traded = b.index.to_series().resample("W-SUN").count()>0
    if closed=="skip":
        return high[traded].rolling(weeks).max().shift()
    if closed=="calendar":
        gaps = high.isna().mul(traded,axis=0).rolling(weeks).sum().shift()
        return high.rolling(weeks,min_periods=1).max().shift().where(gaps==0)
    return high.rolling(weeks).max().shift()


def switches(m, closed="skip"):
    """The pool of every Thursday and which of its stocks each rule of choice lets through."""
    b,c,T = m.b,m.b.c.to_numpy(),len(m.days)
    t = np.array([i for i in np.flatnonzero(m.days.weekday==3) if m.t0<=i<T-1])
    line = b.c.rolling(50).mean().to_numpy()[t]
    liquid = (b.amt.rolling(20).mean()>=20e6).to_numpy()[t]
    top = ceiling(b,closed=closed).reindex(m.days[t]+pd.Timedelta(days=3)).to_numpy()
    opening = np.array([b.o.loc[d-pd.Timedelta(days=3):d].bfill().iloc[0].to_numpy() for d in m.days[t]])
    pool = m.member[t] & liquid & np.isfinite(line) & np.isfinite(top) & np.isfinite(c[t]) & m.arrays[3][t+1]
    foreign = np.array([(m.flow[i-3:i]>0).all(axis=0) for i in t])
    high = m.high[t]
    return dict(t=t,pool=pool,breakout=pool & (c[t]>line) & (c[t]>top) & (c[t]>opening),revenue=pool & (m.y[t]>0) & (m.y3[t]>=20),
                pattern=pool & (quality(m,t,opening)>=2),foreign=foreign,high=high,tier=foreign.astype(int)+(foreign & high))


def compact(m, closed="skip"):
    """What the accounts and the regression need of a market of round 43."""
    (o,_,low,_,sell),(core,seeds) = m.arrays,b43.ai_list()
    last = np.where((m.origin=="absent") & (m.last<len(m.days)-1),m.last,-1)   # a missing company is sold at its last close when it stops trading
    return dict(key=m.key,days=m.days,ids=np.array(m.ids,str),names=m.names,t0=m.t0,above=m.above,bear=m.bear,o=o,low=low,sell=sell,close=m.close,final=last,
                core=np.isin(m.ids,list(core)),seeded=np.isin(m.ids,list(seeds)),**switches(m,closed))


def prepare(key):
    CACHE.mkdir(exist_ok=True)
    m = b43.market(key,b43.STEPS[-1])
    for tail,closed in TAILS.items():
        pd.to_pickle(compact(m,closed),CACHE/f"{key}{tail}.pkl")
    return key


@lru_cache(maxsize=1)
def load(name):
    return SimpleNamespace(**pd.read_pickle(CACHE/f"{name}.pkl"))


def official(m):
    """The official strategy E2 in the shape of the baseline: the AI list takes the place of the pattern, its core stocks come first."""
    return SimpleNamespace(**vars(m)|dict(pattern=m.pool & m.core,tier=np.broadcast_to(m.seeded.astype(int),m.pool.shape)))


# ---------- accounts ----------

def allowed(m, k, on):
    """May anything be bought after this Thursday? Without the entry rule the market exit still forbids buying what it would sell at once."""
    i = m.t[k]
    if on&bits("above"):
        return bool(m.above[i])
    return not (on&bits("weak") and m.bear[i])


def chosen(m, k, on):
    """Pool of this Thursday after the rules of choice that are switched on."""
    return np.logical_and.reduce([m.pool[k],*(getattr(m,r)[k] for r in RULES[:3] if on&bits(r))])


def luck(m, k, j, n):
    """The numbers drawn by n accounts for stocks j, the same in every combination and the same as in round 43."""
    day = m.days[m.t[k]].toordinal()
    return np.column_stack([np.random.default_rng([b43.SEED,int(m.ids[x]),day]).random(n) for x in j])


def drawn(m, k, shape):
    """Per account a random part of the candidates, as many as the whole baseline has on this Thursday."""
    keep = int(chosen(m,k,ALL).sum())
    lot = np.random.default_rng([b43.SEED,1,int(m.t[k])]).random(shape)
    return lot<=np.partition(lot,keep-1,axis=1)[:,[keep-1]] if keep else np.zeros(shape,bool)


def accounts(m, on, n, slots=SLOTS, hold=HOLD, thin=False, numbers=luck, loss=LOSS, fall=TRAIL, log=None, alarm=None):
    """n accounts side by side under the rules of `on`: equity of every day, purchases per day.
    thin: every account first keeps a random part of the candidates, as many as the whole baseline would have that evening.
    log: a list that receives every trade: day sold (the number of days if it is still held), account, stock, day bought, return after costs.
    alarm: days by stocks on which a stock that is held has to be sold the next morning, whatever its price does."""
    T,rows = len(m.days),np.arange(n)
    trail,weak,order = bool(on&bits("trail")),bool(on&bits("weak")),bool(on&bits("order"))
    week = {int(i)+1:k for k,i in enumerate(m.t)}
    stock,day = np.full((n,slots),-1),np.zeros((n,slots),int)
    paid,peak,money = np.ones((n,slots)),np.zeros((n,slots)),np.zeros((n,slots))
    late,hit,freed = np.zeros((n,slots),bool),np.zeros((n,slots),bool),np.zeros((n,slots),bool)      # late: should have been sold already, but could not be
    cash,back,equity,bought = np.ones(n),np.zeros(n),np.ones((n,T)),np.zeros((n,T),np.int8)
    place = np.full(m.pool.shape[1],-1)
    for d in range(m.t0,T):
        cash += back
        stock[freed] = -1
        k = week.get(d)
        if k is not None and allowed(m,k,on):
            j = np.flatnonzero(chosen(m,k,on))
            free = (stock<0).sum(axis=1)
            most = min(int(free.max()),len(j))
            if most:
                u = numbers(m,k,j,n)
                if thin:
                    u[~drawn(m,k,u.shape)] = -np.inf
                if order:
                    u = u+2*m.tier[k,j]
                place[j] = np.arange(len(j))
                at = np.where(stock>=0,place[stock],-1)
                place[j] = -1
                x,y = np.nonzero(at>=0)
                u[x,at[x,y]] = -np.inf
                best = np.argpartition(-u,most-1,axis=1)[:,:most]
                best = np.take_along_axis(best,np.argsort(-np.take_along_axis(u,best,axis=1),axis=1),axis=1)
                target = equity[:,d-1]/slots
                for r in range(most):
                    who = np.flatnonzero((free>r) & np.isfinite(u[rows,best[:,r]]) & (cash>=target*FILL))
                    if not len(who):
                        break
                    s,c = (stock[who]<0).argmax(axis=1),j[best[who,r]]
                    spend = np.minimum(target[who],cash[who])
                    cash[who] -= spend
                    stock[who,s],day[who,s],money[who,s],paid[who,s],peak[who,s] = c,d,spend,m.o[d,c]*BUY,m.o[d,c]
                    late[who,s],hit[who,s] = False,False
                    bought[who,d] += 1
        held = stock>=0
        j = np.where(held,stock,0)
        can,opening,close = held & m.sell[d][j],m.o[d][j],m.close[d][j]
        due = late | ((weak and bool(m.bear[d-1])) | (False if alarm is None else alarm[d-1][j])) & (day<d)
        due = due | hit if trail else due | (d>=day+hold)
        stop = paid*(1-loss)
        with np.errstate(invalid="ignore"):
            under,gap = trail & (m.low[d][j]<=stop),trail & (opening<=stop)
        first = can & (due | gap)
        sold = first | (can & under)
        price = np.where(first,opening,stop)
        late = held & ~can & (due | under)
        rest = held & ~sold
        peak = np.where(rest,np.maximum(peak,close),peak)
        hit = rest & (close<=peak*(1-fall))
        over = rest & (m.final[j]==d)
        price = np.where(sold,price,close)
        value = np.where(held,money*(price*SELL/paid-COST),0.)
        freed = sold | over
        back = np.where(freed,value,0).sum(axis=1)
        equity[:,d] = cash+value.sum(axis=1)
        if log is not None:
            for x,when in ((freed,d),*(((held & ~freed,T),) if d==T-1 else ())):
                who,s = np.nonzero(x)
                log.append((np.full(len(who),when),who,stock[who,s],day[who,s],value[who,s]/money[who,s]-1))
    return equity,bought


# ---------- measures ----------

def stretches(key):
    return b43.spans_of(key)


def measure(m, equity, bought=None):
    """Yearly return, deepest fall and purchases of every account in every stretch."""
    out = []
    for name,a,z in stretches(m.key):
        lo,hi = m.days.searchsorted(pd.to_datetime([a,z]))
        x = equity[:,lo:hi]/equity[:,[lo-1]]
        years = (m.days[hi-1]-m.days[lo-1]).days/365.25
        path = np.column_stack([np.ones(len(x)),x])
        fall = (path/np.maximum.accumulate(path,axis=1)-1).min(axis=1)
        out.append(pd.DataFrame(dict(segment=name,seed=np.arange(len(x)),cagr=100*(x[:,-1]**(1/years)-1),mdd=100*fall,entries=0 if bought is None else bought[:,lo:hi].sum(axis=1))))
    return pd.concat(out,ignore_index=True)


def quarters(m, equity):
    """Mean log growth of the accounts, quarter by quarter."""
    level = np.log(equity).mean(axis=0)
    q = m.days.year*4+m.days.quarter-1
    ends = [np.flatnonzero(q==v)[-1] for v in np.unique(q[m.t0:])]
    return pd.Series(np.diff(np.r_[level[m.t0-1],level[ends]]),index=[f"{m.days[e].year}Q{m.days[e].quarter}" for e in ends])


def shares(v):
    """Average gain from switching a rule on, over all orders in which the seven can be added. v: 128 rows (one per combination), any columns."""
    v,n = np.asarray(v,float),len(RULES)
    size = np.array([bin(s).count("1") for s in range(2**n)])
    out = np.zeros((n,*v.shape[1:]))
    for k in range(n):
        s = np.flatnonzero(~np.arange(2**n)>>k&1)
        w = np.array([factorial(q)*factorial(n-1-q)/factorial(n) for q in size[s]])
        out[k] = np.tensordot(w,v[s|1<<k]-v[s],axes=1)
    return out


def contexts(v):
    """Gain from switching each rule on in each of the 64 settings of the others."""
    v = np.asarray(v,float)
    s = np.arange(len(v))
    return np.array([v[s[~s>>k&1==1]|1<<k]-v[s[~s>>k&1==1]] for k in range(len(RULES))])


def span_of(quarter):
    """Period of a quarter such as 2017Q3."""
    year = np.array([int(q[:4]) for q in quarter])
    return np.select([year<2017,year<2024],SPANS[:2],SPANS[2])


def points(log, full, none):
    """Log points a year to percentage points a year, so that the seven shares still add up to the whole difference."""
    gap = full-none
    return 100*log*(np.exp(full)-np.exp(none))/gap if abs(gap)>1e-12 else 100*log*np.exp(full)


# ---------- stock by stock ----------

def afterwards(m, hold):
    """Percent from the open after each Thursday to the first open `hold` days later at which the stock can be sold; the last close if there is none."""
    T = len(m.days)
    if "sale" not in m.__dict__:
        m.sale = first_sale(m.sell,T)
        at = np.minimum(m.sale,T-1)
        m.exit = np.where(m.sale<T,np.take_along_axis(m.o,at,axis=0),m.close[-1])
    out = np.full(m.pool.shape,np.nan)
    ok = m.t+1+hold<T
    out[ok] = 100*(m.exit[m.t[ok]+1+hold]/m.o[m.t[ok]+1]-1)
    return out


def traits(m, k, split=False, fake=None):
    """Columns of the regression for the pool of one Thursday."""
    j = np.flatnonzero(m.pool[k])
    x = [m.breakout[k,j],m.revenue[k,j],m.pattern[k,j]]
    if fake is not None:
        x[1] = fake.permutation(x[1])
    x += [m.foreign[k,j],m.high[k,j]] if split else [m.tier[k,j]]
    return j,np.column_stack(x).astype(float)


def coefficients(x, y):
    """Least squares with a constant. A trait that too few stocks have, or too few lack, is left out of this evening."""
    out = np.full(x.shape[1],np.nan)
    use = ((x>0).sum(axis=0)>=FEWEST) & ((x==0).sum(axis=0)>=FEWEST)
    a = np.column_stack([np.ones(len(x)),x[:,use]])
    out[use] = np.linalg.lstsq(a,y,rcond=None)[0][1:]
    return out


def evenings(m, hold=HOLD, above=True, split=False, seed=None):
    """One row of coefficients per Thursday with a full window, TAIEX above its season line (or below)."""
    r = afterwards(m,hold)
    fake = None if seed is None else np.random.default_rng([b43.SEED,2,seed])
    names = [*RULES[:3],*(("foreign","high") if split else ("order",))]
    rows = []
    for k in np.flatnonzero((m.above[m.t]==above) & (m.t+1+hold<len(m.days))):
        j,x = traits(m,k,split,fake)
        y = r[k,j]
        all_three = x[:,:3].all(axis=1)
        rows.append((m.days[m.t[k]+1],len(j),*coefficients(x,y),y[all_three].mean()-y.mean() if all_three.any() else np.nan,y.mean()))
    return pd.DataFrame(rows,columns=["day","stocks",*names,"together","market"])


def lines(d, level=LEVEL, **tag):
    """Mean of every coefficient with its range, over all years and by period."""
    out = []
    for c in d.columns.drop(["day","stocks","market"]):
        g = d[["day",c]].dropna()
        for p,x in [("全部",g),*g.groupby(np.select([g.day<"2017-01-01",g.day<"2024-01-01"],SPANS[:2],SPANS[2]))]:
            a = r41.interval(x[c],x.day,level)
            out.append(dict(key=c,period=p,evenings=a["days"],quarters=a["quarters"],value=a["gap"],low=a["low"],high=a["high"],p=a["p"],**tag))
    return pd.DataFrame(out)


# ---------- labels fixed in the design ----------

def label(periods, share, account_low, stock_low=np.nan):
    """periods: gains in the three periods; share: percent of settings that got better; low ends of the ranges."""
    good = all(v>0 for v in periods)
    if good and share>=SHARE:
        return "站得住" if account_low>0 or stock_low>0 else "可能有用"
    if all(v<0 for v in periods) and share<=100-SHARE:
        return "幫倒忙"
    return "看不出來"


def verdict(table, fall, single):
    """One line per rule. table: quarters in rows, combinations in columns (log growth); fall: median deepest fall per combination and span."""
    q = shares(table.to_numpy().T)                                          # rules by quarters
    where = span_of(table.index)
    year = 4*np.array([[q[k][where==p].mean() for p in SPANS] for k in range(len(RULES))])
    ends = {p:(4*table[ALL][where==p].mean(),4*table[0][where==p].mean()) for p in SPANS}
    whole = 4*table[ALL].mean(),4*table[0].mean()
    better = 100*(contexts(table.sum().to_numpy())>0).mean(axis=1)
    calmer = {s:shares(fall[s].to_numpy()) for s in fall}
    rows = []
    for k,r in enumerate(RULES):
        a = r41.interval(q[k],pd.PeriodIndex(table.index,freq="Q").to_timestamp(),LEVEL)
        low = single.low[r] if r in PICK else np.nan
        rows.append(dict(key=r,label=LABELS[r],verdict=label(year[k],better[k],a["low"],low),calmer=all(calmer[s][k]>=SHALLOW for s in fall),
                         gain=points(4*a["gap"],*whole),low=points(4*a["low"],*whole),high=points(4*a["high"],*whole),p=a["p"],contexts=better[k],
                         **{f"gain_{p}":points(year[k][n],*ends[p]) for n,p in enumerate(SPANS)},**{f"fall_{s}":calmer[s][k] for s in fall},
                         **({} if r not in PICK else dict(stock=single.value[r],stock_low=single.low[r],stock_high=single.high[r]))))
    return pd.DataFrame(rows)


def short_version(v):
    return bits(*v.key[(v.verdict.isin(["站得住","可能有用"])) | v.calmer])


def paired(d, base):
    """Median over the same accounts of the change against the baseline, and how many got better."""
    q = d.merge(base,on=["segment","seed"],suffixes=("","_base"))
    q = q.assign(change=q.cagr-q.cagr_base,deeper=q.mdd-q.mdd_base)
    g = q.groupby("segment")
    return g[["cagr","mdd","entries","change","deeper"]].median().assign(better=100*g.change.apply(lambda x: (x>1e-8).mean())).reset_index()


def simpler(t):
    """May the short version replace the baseline? t: rows of `paired`."""
    t = t.set_index("segment")
    return bool(all(t.change[p]>=-SAME for p in SPANS) and all(t.deeper[s]>=-SHALLOW for s in ("2012-16",FULL)))


# ---------- added after the results were known; description only ----------

def by_year(table):
    """Log points every calendar year adds, rule by rule. table: quarters in rows, combinations in columns."""
    year,q = np.array([int(k[:4]) for k in table.index]),100*shares(table.to_numpy().T)
    return pd.DataFrame({r:[q[k][year==y].sum() for y in np.unique(year)] for k,r in enumerate(RULES)},index=pd.Index(np.unique(year),name="year"))


def with_choice(table):
    """What the rules of timing add, in log points a year, with all four rules of choice on and with all four off."""
    where,rows = span_of(table.index),[]
    for r in TIME:
        for name,pick in (("on",NAMED["pick"]),("off",0)):
            rest = [s for s in table.columns if s&NAMED["pick"]==pick and not s&bits(r)]
            g = 400*(table[[s|bits(r) for s in rest]].to_numpy()-table[rest].to_numpy()).mean(axis=1)
            rows.append(dict(key=r,choice=name,settings=len(rest),whole=g.mean(),**{p:g[where==p].mean() for p in SPANS}))
    return pd.DataFrame(rows)


def other_ways(m, z, closed="skip"):
    """Breakouts over other numbers of weeks and growth over other thresholds, for the Thursdays of the switches z."""
    b,t = m.b,z.t
    c,line = b.c.to_numpy()[t],b.c.rolling(50).mean().to_numpy()[t]
    opening = np.array([b.o.loc[d-pd.Timedelta(days=3):d].bfill().iloc[0].to_numpy() for d in m.days[t]])
    top = lambda w: ceiling(b,w,closed).reindex(m.days[t]+pd.Timedelta(days=3)).to_numpy()
    out = {("breakout",w):z.pool & (c>line) & (c>opening) & (c>top(w)) for w in WEEKS}
    return out|{("revenue",g):z.pool & (m.y[t]>0) & (m.y3[t]>=g) for g in GROWTH}


def looks(z, ways):
    """One row per Thursday above the season line: the four conditions by rank and with big gains cut off, under other definitions,
    and how often the stocks that meet the first three win or lose big, next to the whole pool."""
    r,rows = afterwards(z,HOLD),[]
    for k in np.flatnonzero(z.above[z.t] & (z.t+1+HOLD<len(z.days))):
        j,x = traits(z,k)
        if not len(j):                                                      # only while the hole after a holiday week is still open
            continue
        v = r[k,j]
        place,capped = 100*(pd.Series(v).rank().to_numpy()-1)/(len(v)-1),np.minimum(v,CAP)
        row = dict(day=z.days[z.t[k]+1],stocks=len(j),market=v.mean())
        for name,y in (("rank",place),("capped",capped)):
            row |= {f"{name}_{a}":u for a,u in zip(PICK,coefficients(x,y))}
        for (a,w),mask in ways.items():
            y = x.copy()
            y[:,PICK.index(a)] = mask[k,j]
            row[f"{a}_{w}"] = coefficients(y,v)[PICK.index(a)]
        three = x[:,:3].all(axis=1)
        if three.any():
            row |= dict(together_rank=place[three].mean()-50,together_capped=capped[three].mean()-capped.mean(),together_above=100*(v[three]>np.median(v)).mean(),
                        together_big=100*(v[three]>BIG).mean(),pool_big=100*(v>BIG).mean(),together_bad=100*(v[three]<BAD).mean(),pool_bad=100*(v<BAD).mean())
        rows.append(row)
    return pd.DataFrame(rows)


def counted(z):
    """How many stocks a Thursday offers."""
    up = z.above[z.t]
    row = dict(key=z.key,evenings=len(z.t),above=int(up.sum()),bear=int(z.bear[z.t].sum()),pool=z.pool.sum(axis=1).mean(),**{r:100*getattr(z,r).sum()/z.pool.sum() for r in RULES[:3]})
    three = (z.breakout & z.revenue & z.pattern)[up].sum(axis=1)
    return row|dict(three=three.mean(),none=int((three==0).sum()),empty=int((~z.pool.any(axis=1)).sum()),empty_above=int((~z.pool[up].any(axis=1)).sum()))


def later(case):
    key,tail = case
    m,z = b43.market(key,b43.STEPS[-1]),load(key+tail)
    ways = other_ways(m,z,TAILS[tail])
    assert (ways["breakout",12]==z.breakout).all() and (ways["revenue",20]==z.revenue).all()
    return looks(z,ways),counted(z)


def extra(tail=""):
    table = read("quarters"+tail,index_col="quarter")
    table.columns = table.columns.astype(int)
    save(by_year(table).reset_index(),"extra_years"+tail)
    save(with_choice(table),"extra_settings"+tail)
    with ProcessPoolExecutor(2) as pool:
        parts = list(pool.map(later,[(k,tail) for k in KEYS]))
    t = lines(pd.concat([d for d,_ in parts]).sort_values("day"),what="later")
    save(t,"extra_looks"+tail)
    save(pd.DataFrame([c for _,c in parts]),"extra_counts"+tail)
    return by_year(table).reset_index(),with_choice(table),t[t.period=="全部"],pd.DataFrame([c for _,c in parts])


# ---------- everything ----------

def job(case):
    """One run of accounts. What is kept depends on its purpose."""
    name,kind,on,n,q = case
    m = load(name)
    if kind=="E2":
        m = official(m)
    equity,bought = accounts(m,on,n,**q)
    d = measure(m,equity,bought)
    out = dict(case=case,rows=d,quarters=quarters(m,equity))
    if kind=="named":
        out["curve"] = pd.DataFrame(dict(day=m.days[m.t0-1:],middle=np.median(equity[:,m.t0-1:],axis=0)))
    return out


def fakes(case):
    """Random marks instead of the revenue rule: the coefficient has to be about zero."""
    first,count = case
    return pd.concat([lines(pd.concat([evenings(load_both(k),seed=s) for k in KEYS])[["day","stocks","revenue","market"]],seed=s) for s in range(first,first+count)])


@lru_cache(maxsize=2)
def load_both(name):
    return SimpleNamespace(**pd.read_pickle(CACHE/f"{name}.pkl"))


def stock_tables(tail=""):
    rows = []
    for tag,q in dict(main={},hold20=dict(hold=20),hold60=dict(hold=60),below=dict(above=False),split=dict(split=True)).items():
        rows.append(lines(pd.concat([evenings(load_both(k+tail),**q) for k in KEYS]).sort_values("day"),what=tag))
    return pd.concat(rows,ignore_index=True)


def cases(tail=""):
    late,both = [k+tail for k in KEYS[::-1]],[k+tail for k in KEYS]
    out = [(k,"factorial",s,N,{}) for k in late for s in range(2**len(RULES))]
    big = [(k,"named",s,MANY,{}) for k in late for s in NAMED.values()]
    big += [(k,"without",ALL^bits(r),MANY,{}) for k in late for r in RULES]
    big += [(k,"thin",ALL^bits(r),MANY,dict(thin=True)) for k in late for r in RULES[:3]]
    side = [(k,"side",s,N,dict(slots=c)) for k in both for s in NAMED.values() for c in (5,20)]
    side += [(k,"side",s,N,dict(hold=h)) for k in both for s in (0,NAMED["pick"],ALL^bits("trail")) for h in SIDE]
    return big+out+side


def same_as(new, key, rule, old, what):
    """The accounts of an earlier round, one by one."""
    ref = pd.read_pickle(old)["rows"]
    q = new.merge(ref[(ref.rule==rule) & (ref.setting=="main")],on=["segment","seed"],suffixes=("","_old"))
    assert len(q)==MANY*len(stretches(key))
    gap = float(np.abs(q[["cagr","mdd","entries"]].to_numpy()-q[["cagr_old","mdd_old","entries_old"]].to_numpy()).max())
    assert gap<1e-6,(key,what,gap)
    return dict(account=key,what=what,accounts=len(q),gap=gap)


def reproduce(done):
    """The baseline has to be the 1,000 accounts of round 43, and without the market exit those of round 44."""
    return pd.DataFrame([r for k in KEYS for r in (same_as(done[(k,"named",ALL)],k,"Q",b43.CACHE/f"done_{k}_{b43.STEPS[-1]}.pkl","研究基準對第四十三輪"),
                                                   same_as(done[(k,"without",ALL^bits("weak"))],k,"Q",b44.CACHE/f"done_{k}_none.pkl","拿掉轉弱全賣對第四十四輪"))])


def purchases(m, z):
    """Every stock the baseline may buy and what it brings after costs under the official selling rules, by the programs of the earlier rounds."""
    k,j = np.nonzero(z.breakout & z.revenue & z.pattern & z.above[z.t][:,None])
    x = pd.DataFrame(dict(i=z.t[k],j=j,stock=z.ids[j]))
    t,paths = b43.r11.build_paths(b43.r12.as_base(x,m.days,dict(zip(m.ids,m.names))),m.arrays,m.close,bear_exit=m.bear,horizon=None,gain=None,loss=LOSS,trail=TRAIL)
    t,_ = b43.close_out(m,t.assign(origin=m.origin[x.j]),paths)
    np.testing.assert_array_equal(t[["i","j"]],x[["i","j"]])
    return pd.DataFrame(dict(day=m.days[t.i],stock=x.stock,ret=100*t.ret))


def missed(key):
    """The purchases of the corrected baseline, and which of them the old way of counting weeks left out."""
    t = purchases(b43.market(key,b43.STEPS[-1]),load(key+"_filled"))
    old = load(key)
    return t.assign(missed=t.day.isin(old.days[old.t[~old.pool.any(axis=1)]]))


def hole_years(t):
    """Per calendar year: trades left out and all others, their mean result, and what the middle of the accounts earned before and after the correction."""
    g = t.groupby([t.day.dt.year,"missed"]).ret.agg(["size","mean"]).unstack()
    out = pd.DataFrame({"missed":g["size",True],"missed_mean":g["mean",True],"others":g["size",False],"others_mean":g["mean",False]}).rename_axis("year")
    for tail,name in (("","before"),("_filled","after")):
        q = read("quarters"+tail,index_col="quarter")[str(ALL)]
        out[name] = 100*(np.exp(q.groupby([int(k[:4]) for k in q.index]).sum())-1)
    return out.assign(missed=out.missed.fillna(0).astype(int)).reset_index()


def holes(workers):
    """Baseline and official strategy with and without the 12 weeks after a holiday week, the same account each time."""
    jobs = [(k+tail,kind,ALL,MANY,{}) for k in KEYS for tail in TAILS for kind in ("named","E2")]
    with ProcessPoolExecutor(workers) as pool:
        done = {q["case"][:2]:q["rows"] for q in pool.map(job,jobs)}
    for k in KEYS:
        print(same_as(done[(k,"named")],k,"Q",b43.CACHE/f"done_{k}_{b43.STEPS[-1]}.pkl","Q"),same_as(done[(k,"E2")],k,"E2",b43.CACHE/f"done_{k}_{b43.STEPS[-1]}.pkl","E2"))
    rows = pd.concat([paired(done[(k+tail,kind)],done[(k,kind)]).assign(rule="E2" if kind=="E2" else "Q",weeks=closed) for k in KEYS for tail,closed in TAILS.items() for kind in ("named","E2")],ignore_index=True)
    save(rows,"holes")
    with ProcessPoolExecutor(2) as pool:
        years = hole_years(pd.concat(pool.map(missed,KEYS)))
    save(years,"hole_years")
    return rows,years


def run(workers, tail=""):
    with ProcessPoolExecutor(workers) as pool:
        results = list(pool.map(job,cases(tail),chunksize=1))
    done = {q["case"][:3]:q["rows"] for q in results if q["case"][1] in ("named","without")}
    if not tail:
        save(reproduce(done),"reproduced")
    part = [q for q in results if q["case"][1]=="factorial"]
    table = pd.concat([pd.DataFrame({q["case"][2]:q["quarters"] for q in part if q["case"][0]==k+tail}) for k in KEYS])
    table = table[sorted(table.columns)]
    save(table.rename_axis("quarter").reset_index(),"quarters"+tail)
    middle = pd.concat([q["rows"].groupby("segment")[["cagr","mdd","entries"]].median().reset_index().assign(on=q["case"][2]) for q in part],ignore_index=True)
    save(middle.assign(**{r:lambda d,r=r: d.on&bits(r)>0 for r in RULES}),"factorial"+tail)
    fall = middle.pivot(index="on",columns="segment",values="mdd")[["2012-16",FULL]]
    stocks = stock_tables(tail)
    save(stocks,"stocks"+tail)
    v = verdict(table,fall,stocks[(stocks.what=="main") & (stocks.period=="全部")].set_index("key"))
    save(v,"verdict"+tail)
    base = {k+tail:done[(k+tail,"named",ALL)] for k in KEYS}
    rows = [paired(q["rows"],base[q["case"][0]]).assign(kind=q["case"][1],on=q["case"][2]) for q in results if q["case"][1] in ("named","without","thin")]
    short = short_version(v)
    with ProcessPoolExecutor(2) as pool:
        rows += [paired(q["rows"],base[q["case"][0]]).assign(kind="short",on=short) for q in pool.map(job,[(k+tail,"short",short,MANY,{}) for k in KEYS])]
    rows = pd.concat(rows,ignore_index=True)
    save(rows,"accounts"+tail)
    save(pd.DataFrame([dict(short=short,rules="、".join(LABELS[r] for r in RULES if short&bits(r)),passed=short!=ALL and simpler(rows[rows.kind=="short"]))]),"short"+tail)
    save(pd.concat([q["rows"].groupby("segment")[["cagr","mdd","entries"]].median().reset_index().assign(on=q["case"][2],**q["case"][4]) for q in results if q["case"][1]=="side"]),"side"+tail)
    save(pd.concat([q["curve"].assign(key=q["case"][0][:len(q["case"][0])-len(tail)],on=q["case"][2]) for q in results if q["case"][1]=="named"]),"curves"+tail)
    save(b43.benchmark().reset_index(),"etf")
    return v,rows,stocks


if __name__=="__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage",choices=["prepare","fake","all","extra","holes"])
    ap.add_argument("--workers",type=int,default=7)
    ap.add_argument("--tail",default="",choices=list(TAILS),help="which treatment of weeks without trading; _filled is the corrected one")
    a = ap.parse_args()
    if a.stage=="prepare":
        with ProcessPoolExecutor(2) as pool:
            print(list(pool.map(prepare,KEYS)))
    elif a.stage=="fake":
        with ProcessPoolExecutor(a.workers) as pool:
            d = pd.concat(pool.map(fakes,[(s,SETS//20) for s in range(0,SETS,SETS//20)]))
        d = d[d.period=="全部"]
        save(d,"fake")
        print("mean",d.value.mean().round(4),"range misses zero in",int(((d.low>0) | (d.high<0)).sum()),"of",len(d))
    else:
        for x in run(a.workers,a.tail) if a.stage=="all" else extra(a.tail) if a.stage=="extra" else holes(a.workers):
            print(x.round(2).to_string(index=False),"\n")
