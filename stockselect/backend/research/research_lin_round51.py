"""Round 51. The way 強哥 buys and drops stocks, turned into fixed rules and tried on the thirteen years before his slips.
The taste is learned from his purchases of 2025-26, the exit from the tags he dropped for good; neither looks at a later price.
Rules, questions and gates were fixed first in research/lin_round51/design.md. Offline: the completed data of round 43."""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
import argparse
import numpy as np
import pandas as pd
import research_lin_round39 as r39
import research_lin_round41 as r41
import research_lin_round43 as b43
import research_lin_round49 as r49
from research_lin_round38 import ROUND_TRIP_COST as COST, SLIPPAGE as SLIP, net

OUT = Path(__file__).resolve().parents[1]/"research"/"lin_round51"
KEYS = ("2012-16","2017-26")
FIRST = pd.Timestamp("2025-06-27")                                          # his first dated purchase: from here on the model has seen the market
FLOOR,SEEN = r41.FLOOR,r41.SEEN                                             # 20-day average turnover, bars needed in the last 60 days
HOLD,GAP,PER_DAY,SLOTS = 20,20,3,10
PERIODS,WHOLE = ("2012–16","2017–23","2024–25"),"2017–25"                    # by day of purchase; the last one ends before FIRST
N,FEW,SEED,FILL = 1000,200,51,.5                                            # accounts, accounts of the side runs, and the least share of a slot worth buying
RIDGE = 1.
# What stood out in his purchases in round 49 beyond their size, as far as the data goes back to 2012. Weights are fixed in the design.
TASTE = dict(amount=2.519,bias=1.490,foreign5=.773,r1=.523,rev_high=.501,volume=.368,r20=.274,top60=-.205,gap=.155,r5=-.124,done=-.080)
LABELS = dict(amount="成交金額（20 日平均）",bias="離 20 日均線多遠",foreign5="近 5 日外資買超占成交量",r1="當天漲跌",rev_high="月營收創兩年新高",volume="當天成交量是平常幾倍",
              r20="近 20 日漲跌",top60="離 60 日最高價多遠",gap="留下上升缺口",r5="近 5 日漲跌",done="收盤創 60 日新高")
EXITS = dict(under="收盤低於買進價",drop1="當天跌 1% 以上",fall5="從最高收盤跌 5% 以上",drop3="當天跌 3% 以上",ma5="收盤跌破 5 日線",under5="收盤低於買進價 5%",under10="收盤低於買進價 10%")
MAIN = "under"


def save(df, name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT/(name+".csv"),dtype={"stock":str},encoding="utf-8-sig",**q)


# ---------- data ----------

def first_sale(can, days):
    """For every day the first day from then on with an open at which the stock can be sold; the number of days if there is none."""
    out = np.where(can,np.arange(days)[:,None],days)
    return np.minimum.accumulate(out[::-1],axis=0)[::-1]


def describe(b, flow, high, member):
    """Daily arrays (days, stocks). Traits are known on the evening of the day, after the close and the chip data."""
    days,c = b.c.index,b.c.to_numpy()
    o,h,l,last = b.o.to_numpy(),b.h.to_numpy(),b.l.to_numpy(),b.c.ffill()
    before = last.shift(1).to_numpy()
    limit = np.where(days<r41.WIDER,.07,.10)[:,None]
    amount = b.amt.fillna(0).rolling(20).mean().to_numpy()
    traded = b.vol.fillna(0).rolling(5).sum().to_numpy()
    old = b.c.shift(1).rolling(60,min_periods=40).max().to_numpy()
    top = b.h.shift(1).to_numpy()
    m = SimpleNamespace(days=days,ids=b.c.columns,o=o,last=last.to_numpy())
    m.ready = np.isfinite(c) & (b.c.notna().rolling(60).sum().to_numpy()>=SEEN) & (amount>=FLOOR) & member
    priced,flat = np.isfinite(o) & (o>0),(h-l)<=1e-4
    m.buyable = priced & ~(flat & (c/before-1>=limit-.005))                 # one-price limit-up cannot be bought
    m.easy = m.buyable & ~(o/before-1>=limit-.005)                          # stricter: no buy when it opens at the limit
    m.sale = first_sale(priced & ~(flat & (c/before-1<=-(limit-.005))),len(days))      # one-price limit-down cannot be sold
    at = np.minimum(m.sale,len(days)-1)
    m.exit = np.where(m.sale<len(days),np.take_along_axis(o,at,axis=0),m.last[-1])     # never sold again: the last known close
    m.traits = dict(amount=amount,bias=(last/last.rolling(20).mean()-1).to_numpy(),foreign5=pd.DataFrame(flow).rolling(5,min_periods=4).sum().to_numpy()/np.where(traded>0,traded,np.nan),
                    r1=(last/last.shift(1)-1).to_numpy(),rev_high=np.asarray(high,float),volume=(b.vol/b.vol.shift(1).rolling(20,min_periods=15).mean()).to_numpy(),
                    r20=(last/last.shift(20)-1).to_numpy(),top60=(last/b.h.rolling(60,min_periods=40).max()-1).to_numpy(),
                    gap=np.where(np.isfinite(top) & np.isfinite(l),l>top,np.nan),r5=(last/last.shift(5)-1).to_numpy(),done=np.where(np.isfinite(old) & np.isfinite(c),c>old,np.nan))
    m.ma5 = last.rolling(5).mean().to_numpy()
    return m


@lru_cache(maxsize=2)
def load(key):
    d = b43.market(key,b43.STEPS[-1])
    m = describe(d.b,d.flow,d.high,d.member)
    m.key,m.t0,m.names,m.above = key,d.t0,d.names,d.above                   # above: TAIEX above its season line that evening
    e = r41.p.b.r29.etf(m.days)
    op = e.adj_open.where(e.adj_open>0).bfill(limit=10)                     # 0050 was halted for its split
    m.etf_open,m.etf_exit,m.etf = op.to_numpy(),op.fillna(e.adj_close.ffill()).to_numpy(),e.adj_close.to_numpy()
    return m


# ---------- what is learned, without any later price ----------

def purchases(m):
    """His dated purchases that were in the pool of electronics the evening before."""
    p = r49.read("purchases",parse_dates=["day","shown"])
    p = p.assign(t=m.days.get_indexer(p.day)-1,j=m.ids.get_indexer(p.stock))
    p = p[(p.t>=0) & (p.j>=0)]
    return p[m.ready[p.t,p.j]].reset_index(drop=True)


def sets(m, p):
    """One matrix per purchase: ranks of the traits from -1 to 1 among all he could have bought, his own stock in the first row."""
    out = []
    for r in p.itertuples():
        pool = np.r_[r.j,np.setdiff1d(np.flatnonzero(m.ready[r.t]),p.j[p.t==r.t])]
        out.append(np.column_stack([r41.standing(m.traits[k][r.t,pool]) for k in TASTE]))
    return out


def found(x, w):
    """Standing of his stock by the score (100 best), its position, and how much likelier the model makes it than luck does (log)."""
    v = x@w
    q = np.exp(v-v.max())
    above,same = (v[1:]>v[0]+1e-12).sum(),(np.abs(v[1:]-v[0])<=1e-12).sum()
    return 100*(1-(above+same/2)/(len(v)-1)),1+above,np.log(q[0]/q.sum()*len(v))


def learn():
    """The weights, and how well purchases of a month are found by a model that has not seen that month."""
    m = load(KEYS[1])
    p = purchases(m)
    x,month = sets(m,p),p.day.dt.strftime("%Y-%m").to_numpy()
    w = pd.Series(r39.fit(x,RIDGE),index=list(TASTE))
    size = list(TASTE).index("amount")
    rows = []
    for u in np.unique(month):
        rest = [a for a,q in zip(x,month) if q!=u]
        full,one = r39.fit(rest,RIDGE),r39.fit([a[:,[size]] for a in rest],RIDGE)
        rows += [(r.day,r.stock,r.name,len(a),*found(a,full),*found(a[:,[size]],one)) for r,a in zip(p[month==u].itertuples(),[a for a,q in zip(x,month) if q==u])]
    d = pd.DataFrame(rows,columns=["day","stock","name","pool","place","position","likelier","size_place","size_position","size_likelier"])
    return w,d,r39.tune(x,month)


def dropped():
    """Which simple condition tells best that a tag is gone for good (more than ten streams) and not still there. From round 50's table of evenings."""
    import research_lin_round50 as z
    x = z.read("lists")
    x["gone"] = x.gone.astype(bool)
    x = x[~x.gone | (x.away==11)]
    kinds = {"比第一次標的時候低":x.gain<0,"當天跌 1% 以上":x.r1<=-.01,"當天下跌":x.r1<0,"從最高收盤跌 5% 以上":x.fall<=-.05,"當天跌 3% 以上":x.r1<=-.03,"收盤跌破 5 日線":x.ma5<0,
             "收盤跌破 20 日線":x.bias<0,"從最高收盤跌 10% 以上":x.fall<=-.1,"近 5 日下跌":x.r5<0,"近 20 日下跌":x.r20<0,"收盤跌破前 10 日最低價":x.broke==1}
    rows = [dict(condition=k,gone=100*v[x.gone].mean(),kept=100*v[~x.gone].mean(),if_yes=100*x.gone[v].mean(),if_no=100*x.gone[~v].mean()) for k,v in kinds.items()]
    return pd.DataFrame(rows).assign(apart=lambda q: q.gone-q.kept,events=int(x.gone.sum()),evenings=int((~x.gone).sum())).sort_values("apart",ascending=False,ignore_index=True)


# ---------- 1. does the kind of stock he buys do better? ----------

def candidates(m, fill="buyable"):
    """Evening by evening: who is in the pool and can be bought at the next open. The last day has no next open."""
    return m.ready & np.vstack([getattr(m,fill)[1:],np.zeros((1,m.o.shape[1]),bool)])


def places(a, pool):
    """Ranks from -1 to 1 inside the pool of every evening; unknown values sit in the middle."""
    r = pd.DataFrame(np.where(pool,a,np.nan))
    n = r.notna().sum(axis=1)
    return (r.rank(axis=1).sub(1).div((n-1).where(n>1),axis=0)*2-1).fillna(0).to_numpy()


def scores(m, pool, taste=TASTE):
    return np.where(pool,sum(w*places(m.traits[k],pool) for k,w in taste.items()),-np.inf)


def chances(score):
    """How likely he is to buy each stock the next morning; every evening adds up to one."""
    top = score.max(axis=1,keepdims=True)
    q = np.exp(np.where(np.isfinite(score),score-np.where(np.isfinite(top),top,0),-np.inf))
    total = q.sum(axis=1,keepdims=True)
    return np.divide(q,total,out=np.zeros_like(q),where=total>0)


def even(pool):
    n = pool.sum(axis=1,keepdims=True)
    return np.divide(pool,n,out=np.zeros(pool.shape),where=n>0)


def ahead(m, h):
    """Gross return from the open after each evening to the sale h trading days later; missing without a full window."""
    out = np.full(m.o.shape,np.nan)
    out[:-1-h] = m.exit[1+h:]/m.o[1:len(m.days)-h]-1
    return out


def average(q, r):
    """Evening by evening the mean of r with weights q; stocks without weight may be missing."""
    return (q*np.where(q>0,r,0)).sum(axis=1)


def evenings(m, h=HOLD, learned=False):
    """Signal evenings whose purchase and sale both lie before his first slip, or those after it."""
    t = np.arange(m.t0-1,len(m.days)-1-h)
    first = m.days.searchsorted(FIRST)
    return t[t+1>=first] if learned else t[t+1+h<first]


def period(day):
    day = pd.DatetimeIndex(day)
    return np.select([day<"2017-01-01",day<"2024-01-01",day<FIRST],PERIODS,"學習期")


def daily(m, q, pool, h=HOLD, learned=False):
    """Percent per evening: what he would buy, all candidates, their gap, and 0050 over the same days."""
    r,t = ahead(m,h),evenings(m,h,learned)
    t = t[pool[t].any(axis=1)]
    own,rest,day = average(q,r)[t],average(even(pool),r)[t],m.days[t+1]
    d = pd.DataFrame(dict(day=day,period=period(day),own=100*own,rest=100*rest,gap=100*(own-rest),own_net=100*net(own),rest_net=100*net(rest),etf=100*(m.etf_exit[t+1+h]/m.etf_open[t+1]-1)))
    return d.assign(over_etf=d.own_net-d.etf)


def line(d, what="gap", level=r41.LEVEL):
    a = r41.interval(d[what],d.day,level)
    return dict(days=a["days"],quarters=a["quarters"],value=a["gap"],low=a["low"],high=a["high"],p=a["p"])


def by_period(d, what="gap", level=r41.LEVEL):
    return pd.DataFrame([dict(period=n,own=g.own.mean(),rest=g.rest.mean(),own_net=g.own_net.mean(),etf=g.etf.mean(),won=100*(g[what]>0).mean(),**line(g,what,level))
                         for n,g in [("全部",d),*d.groupby("period",sort=False)] if g.day.dt.to_period("Q").nunique()>2])


def shuffled(m, q, pool, seeds):
    """The same chances handed to other candidates by lot: the mean gap has to be about zero."""
    r = ahead(m,HOLD)
    t = evenings(m)
    base,out = average(even(pool),r)[t],[]
    for s in seeds:
        rng = np.random.default_rng([SEED,s])
        own = [np.dot(rng.permutation(q[i,pool[i]]),r[i,pool[i]]) for i in t]
        out.append((s,len(t),100*np.sum(np.array(own)-base)))
    return pd.DataFrame(out,columns=["seed","days","total"])


# ---------- 2. dropping what is under water ----------

def signals(m, t, j, how):
    """Closes of the first to the nineteenth day after the purchase by stocks: does this one say drop it?"""
    k = slice(t+1,t+HOLD)
    c,paid = m.last[k][:,j],m.o[t+1,j]
    if how.startswith("under"):
        return c<paid*(1-float(how[5:] or 0)/100)
    if how.startswith("drop"):
        return m.traits["r1"][k][:,j]<=-float(how[4:])/100
    if how=="ma5":
        return c<m.ma5[k][:,j]
    return c<=np.maximum.accumulate(c,axis=0)*(1-float(how[4:])/100)


def baskets(m, q):
    """Gross return of a fresh purchase of his kind, by holding days (0 to 20) and evening."""
    return np.vstack([np.zeros(len(m.days))]+[np.where(np.arange(len(m.days))<len(m.days)-1-h,average(q,np.nan_to_num(ahead(m,h))),np.nan) for h in range(1,HOLD+1)])


def switches(m, q, how=MAIN, fresh=None, learned=False):
    """Every purchase that gives the signal: hold on to the twentieth day, or sell at the next open and buy what he would buy that evening.
    One row per evening of purchase, weighted by how likely he was to buy the stock."""
    fresh = baskets(m,q) if fresh is None else fresh
    last,rows = len(m.days)-1,[]
    for t in evenings(m,learned=learned):
        j = np.flatnonzero(q[t])
        said = signals(m,t,j,how)
        hit = said.any(axis=0)
        w,k,j,end = q[t,j[hit]],said.argmax(axis=0)[hit]+1,j[hit],t+1+HOLD
        out = np.minimum(m.sale[np.minimum(t+k+1,last),j],end)                       # the open at which it can really be sold
        go = out<end
        stay = np.where(go,m.exit[end,j]/m.exit[t+k+1,j]-1,0)
        new = np.where(go,net(fresh[end-out,out-1]),0)
        etf = np.where(go,m.etf_exit[end]/m.etf_open[out]-1,0)
        rows.append((m.days[t+1],q[t].sum(),w.sum(),w@k,100*w@(new-stay),100*w@stay,100*w@new,100*w@etf))
    d = pd.DataFrame(rows,columns=["day","every","hit","k","gain","stay","new","etf"])
    return d.assign(period=period(d.day))


def ratio(d, what="gain", level=r41.LEVEL):
    """Mean per dropped purchase, its range with every quarter as one draw."""
    total = d.hit.sum()
    mean = d[what].sum()/total
    parts = (d[what]-mean*d.hit).groupby(d.day.dt.year*4+d.day.dt.quarter).sum()
    n = len(parts)
    se = np.sqrt((parts**2).sum()*n/(n-1))/total
    k = r41.p.quantile(n-1,level)
    return dict(days=len(d),quarters=n,value=mean,low=mean-k*se,high=mean+k*se,p=r39.tail(mean/se,n-1))


def switch_lines(d, how):
    return pd.DataFrame([dict(how=how,label=EXITS[how],period=n,share=100*g.hit.sum()/g.every.sum(),after=g.k.sum()/g.hit.sum(),stay=g.stay.sum()/g.hit.sum(),
                              new=g.new.sum()/g.hit.sum(),etf=g.etf.sum()/g.hit.sum(),**ratio(g)) for n,g in [("全部",d),*d.groupby("period",sort=False)]])


# ---------- 3. in an account ----------

def accounts(m, q, a, z, n, slots=SLOTS, cut=False, seed=0, log=None):
    """n accounts side by side from day a to day z. Every evening up to three free slots draw a stock by lot with the chances q;
    a stock bought in the last 20 sessions or still held is drawn again. Money from a sale can be used on the next trading day.
    log: a list that receives account, day of purchase, slot, stock, day of sale (-1: still held), money and return of every trade."""
    rng,size,row = np.random.default_rng([SEED,seed]),len(m.days),np.arange(n)
    total = np.cumsum(q,axis=1)
    stock,slot_day = np.full((n,slots),-1),np.zeros((n,slots),int)
    paid,money,price = np.zeros((n,slots)),np.zeros((n,slots)),np.zeros((n,slots))
    leave = np.full((n,slots),size+1)
    fixed = np.zeros((n,slots),bool)
    until = np.full((n,q.shape[1]),-1)
    start = a+rng.integers(0,HOLD,n)
    cash,equity = np.ones(n),np.ones((n,size))
    trades,wins,gains,held,invested = np.zeros(n),np.zeros(n),np.zeros(n),np.zeros(n),np.zeros(n)
    worth = lambda p: money*(p*(1-SLIP)/np.where(paid>0,paid,1)/(1+SLIP)-COST)
    back,freed = np.zeros(n),np.zeros((n,slots),bool)
    for d in range(a,z+1):
        cash,back = cash+back,np.zeros(n)
        stock[freed],money[freed] = -1,0
        freed[:] = False
        # purchases at the open
        want = np.minimum((stock<0).sum(axis=1),PER_DAY)*(d>=start)
        target = equity[:,d-1]/slots
        for i in range(PER_DAY):
            who = np.flatnonzero((want>i) & (cash>=target*FILL))
            pick = np.full(len(who),-1)
            todo = np.arange(len(who)) if total[d-1,-1]>0 else np.arange(0)
            for _ in range(500):
                if not len(todo):
                    break
                j = np.searchsorted(total[d-1],rng.random(len(todo))*total[d-1,-1],side="right")
                ok = until[who[todo],np.minimum(j,q.shape[1]-1)]<d
                pick[todo[ok]] = j[ok]
                todo = todo[~ok]
            who,j = who[pick>=0],pick[pick>=0]
            k = (stock[who]<0).argmax(axis=1)
            alloc = np.minimum(target[who],cash[who])
            cash[who] -= alloc
            stock[who,k],slot_day[who,k],paid[who,k],money[who,k],fixed[who,k] = j,d,m.o[d,j],alloc,False
            until[who,j] = d+GAP
            end = min(d+HOLD,size-1)
            leave[who,k] = np.where(m.sale[end,j]<size,m.sale[end,j],end) if d+HOLD<size else size+1
            price[who,k] = m.exit[end,j]
        # sales at the open
        on = stock>=0
        sold = on & (leave==d)
        if sold.any():
            value = np.where(sold,worth(price),0)
            back = value.sum(axis=1)
            r = np.where(sold,value/np.where(money>0,money,1)-1,0)
            trades += sold.sum(axis=1)
            wins += (sold & (r>0)).sum(axis=1)
            gains += r.sum(axis=1)
            held += np.where(sold,d-slot_day,0).sum(axis=1)
            if log is not None:
                log += [(int(x),int(slot_day[x,k]),int(k),int(stock[x,k]),d,money[x,k],r[x,k]) for x,k in zip(*np.nonzero(sold))]
            freed = sold
        # the close
        open_ = on & ~sold
        close = np.where(open_,m.last[d][np.maximum(stock,0)],0)
        marked = np.where(open_,worth(close),0).sum(axis=1)
        equity[:,d] = cash+back+marked
        invested += marked/equity[:,d]
        if cut and d+1<size:
            drop = open_ & ~fixed & (close<paid) & (d+1<slot_day+HOLD)
            x,k = np.nonzero(drop)
            j = stock[x,k]
            leave[x,k] = np.where(m.sale[d+1,j]<size,m.sale[d+1,j],d+1)
            price[x,k] = m.exit[d+1,j]
            fixed[x,k] = True
        # a stock that could not be sold on the day planned stays blocked while it is held
        late = open_ & (slot_day+GAP<=d)
        if late.any():
            x,k = np.nonzero(late)
            until[x,stock[x,k]] = d+1
    if log is not None:
        log += [(int(x),int(slot_day[x,k]),int(k),int(stock[x,k]),-1,money[x,k],np.nan) for x,k in zip(*np.nonzero((stock>=0) & ~freed))]
    return equity,pd.DataFrame(dict(trades=trades,win=100*wins/np.maximum(trades,1),average=100*gains/np.maximum(trades,1),held=held/np.maximum(trades,1),exposure=100*invested/(z-a+1)))


def spans(m, learned=False):
    """The days one run of accounts covers, and the stretches in which it is measured."""
    first = m.days.searchsorted(FIRST)
    if learned:
        return first,len(m.days)-1,[("學習期",FIRST,"2100-01-01")]
    if m.key==KEYS[0]:
        return m.t0,len(m.days)-1,[(PERIODS[0],"2012-01-01","2017-01-01")]
    return m.t0,first-1,[(PERIODS[1],"2017-01-01","2024-01-01"),(PERIODS[2],"2024-01-01",FIRST),(WHOLE,"2017-01-01",FIRST)]


def measure(m, equity, stretches):
    return pd.concat([pd.DataFrame([r41.r.pf.seg_metrics(y,m.days,a,z) for y in np.atleast_2d(equity)]).assign(stretch=n,account=np.arange(len(np.atleast_2d(equity)))) for n,a,z in stretches],ignore_index=True)


# ---------- described only ----------

def first_few(score, count):
    """Equal weights for the highest scores of every evening."""
    order = np.argsort(-score,axis=1,kind="stable")[:,:count]
    out = np.zeros(score.shape)
    np.put_along_axis(out,order,np.where(np.isfinite(np.take_along_axis(score,order,axis=1)),1.,0),axis=1)
    return even(out>0)


def tenths(m, score, pool):
    """Percent after twenty days by score, from the least (1) to the most (10) like his purchases."""
    r,t = ahead(m,HOLD),evenings(m)
    s = pd.DataFrame(np.where(pool,score,np.nan))[lambda q: q.index.isin(t)]
    group = np.ceil(s.rank(axis=1,method="first").div(s.notna().sum(axis=1),axis=0)*10).to_numpy()
    out = [np.where((group==g).any(axis=1),average(even(group==g),r[t]),np.nan) for g in range(1,11)]
    return pd.DataFrame(100*np.array(out).T,columns=range(1,11)).assign(day=m.days[t+1])


def alone(m, pool, key):
    """One trait by itself: the highest tenth of the evening, or all stocks with a yes."""
    a = np.where(pool,m.traits[key],np.nan)
    if key in ("rev_high","gap","done"):
        return a==1
    rank = pd.DataFrame(a).rank(axis=1,ascending=False,method="first")
    return (rank.le(rank.max(axis=1)/10,axis=0)).to_numpy()


def carriers(m, q, pool):
    """What every stock adds to the mean gap, in points times evenings."""
    r,t = ahead(m,HOLD)[evenings(m)],evenings(m)
    base = average(even(pool)[t],r)
    return pd.Series(100*(q[t]*np.where(q[t]>0,r-base[:,None],0)).sum(axis=0),index=[f"{a} {b}".strip() for a,b in zip(m.ids,m.names)])


def tonight(m, count=20):
    """The stocks he is most likely to buy next, by the model, on the last evening of the data."""
    q = chances(scores(m,m.ready))[-1]
    j = np.argsort(-q)[:count]
    return pd.DataFrame(dict(day=m.days[-1],stock=m.ids[j],name=m.names[j],chance=100*q[j],**{k:m.traits[k][-1,j] for k in TASTE}))


# ---------- added after the results: why? ----------

def as_good(d, learned):
    """Was any stretch of the years before as good for his kind of stock as the time the model was learned from? Same number of evenings."""
    n,own = len(learned),learned.gap.mean()
    d = d.sort_values("day",ignore_index=True)
    r = d.gap.rolling(n).mean()
    k = int(r.idxmax())
    return pd.DataFrame([dict(evenings=n,learned=own,stretches=int(r.notna().sum()),as_good=int((r>=own).sum()),positive=100*(r.dropna()>0).mean(),best=r[k],since=d.day[k-n+1],until=d.day[k],worst=r.min())])


def by_trait(table):
    """What he looks for next to what helped: where his purchases stood in round 49, and the highest tenth of each trait since 2012."""
    his = r49.read("stocks_summary").set_index("key")
    rows = []
    for k,w in TASTE.items():
        g = table[table.way==f"only_{k}"].set_index("period")
        a = g.loc["全部"]
        rows.append(dict(key=k,label=LABELS[k],weight=w,place=his.place[k],value=a.value,low=a.low,high=a.high,p=a.p,own_net=a.own_net,etf=a.etf,agree=bool((np.sign(g.value[list(PERIODS)])==np.sign(a.value)).all())))
    return pd.DataFrame(rows)


def halves(m, q, k):
    """Purchases that stand below their price at the close of day k against those that do not: percent from the next open to the twentieth day."""
    rows = []
    for t in evenings(m):
        j = np.flatnonzero(q[t])
        w,low,r = q[t,j],m.last[t+k,j]<m.o[t+1,j],100*(m.exit[t+1+HOLD,j]/m.exit[t+k+1,j]-1)
        if low.any() and not low.all():
            rows.append((m.days[t+1],w[low].sum(),np.average(r[low],weights=w[low]),np.average(r[~low],weights=w[~low])))
    return pd.DataFrame(rows,columns=["day","share","under","over"]).assign(after=k,gap=lambda d: d.under-d.over)


def corners(m, pool):
    """Thirds by turnover (first figure) and by distance from the 20-day average (second): points more than all candidates after twenty days."""
    r,t = 100*ahead(m,HOLD),evenings(m)
    third = lambda k: np.ceil(pd.DataFrame(np.where(pool,m.traits[k],np.nan)).rank(axis=1,pct=True).to_numpy()*3)
    size,far,base = third("amount"),third("bias"),average(even(pool),r)
    d = {f"{a}{b}":np.where(((size==a) & (far==b)).any(axis=1),average(even((size==a) & (far==b)),r)-base,np.nan)[t] for a in (1,2,3) for b in (1,2,3)}
    return pd.DataFrame(d).assign(day=m.days[t+1])


def corner_table(d):
    rows = []
    for k in d.columns.drop("day"):
        g = d[["day",k]].dropna().rename(columns={k:"gap"})
        part = g.groupby(period(g.day)).gap.mean()
        rows.append(dict(size=int(k[0]),far=int(k[1]),**line(g,level=.05),agree=bool((np.sign(part)==np.sign(g.gap.mean())).all())))
    return pd.DataFrame(rows)


def lately(stocks, day, streams=10):
    """Was a stock tagged in one of the last streams up to that day?"""
    import research_lin_round50 as z
    shows,m = z.s.setup()[:2]
    titles = pd.read_csv(z.s.OUT/"titles.csv",dtype=str,encoding="utf-8-sig").set_index("video").title
    names = {k.split("-")[0].rstrip("*").strip():s for s,k in m.name.dropna().items()}
    tags = z.tagged(shows,titles,names)[0]
    seen = tags[[w.day<=day for w in shows]].tail(streams)
    return [bool(k in seen and seen[k].any()) for k in stocks]


# ---------- everything ----------

def job_daily(key):
    m = load(key)
    pool = candidates(m)
    score = scores(m,pool)
    q = chances(score)
    main = daily(m,q,pool).assign(way="main",hold=HOLD)
    rows = [main.assign(above=m.above[m.days.get_indexer(main.day)-1])]
    rows += [daily(m,q,pool,h).assign(way=f"hold{h}",hold=h) for h in (5,10,40,60)]
    rows += [daily(m,first_few(score,k),pool).assign(way=f"first{k}",hold=HOLD) for k in (3,10,20)]
    rows += [daily(m,even(alone(m,pool,k)),pool).assign(way=f"only_{k}",hold=HOLD)[lambda d: ~d.day.isin(d.day[np.isnan(d.own)])] for k in TASTE]
    if key==KEYS[1]:
        rows += [daily(m,q,pool,learned=True).assign(way="learned",hold=HOLD),daily(m,first_few(score,10),pool,learned=True).assign(way="learned10",hold=HOLD)]
        save(tonight(m).assign(tagged=lambda x: lately(x.stock,x.day[0])),"tonight")
    return pd.concat(rows,ignore_index=True),tenths(m,score,pool),carriers(m,q,pool),corners(m,pool)


def job_luck(key):
    m = load(key)
    pool = candidates(m)
    return shuffled(m,chances(scores(m,pool)),pool,range(200))


def job_switch(key):
    m = load(key)
    q = chances(scores(m,candidates(m)))
    fresh = baskets(m,q)
    rows = [switches(m,q,how,fresh).assign(how=how) for how in EXITS]
    if key==KEYS[1]:
        rows.append(switches(m,q,MAIN,fresh,learned=True).assign(how="learned"))
    return pd.concat(rows,ignore_index=True),pd.concat([halves(m,q,k) for k in (3,5,10)],ignore_index=True)


WAYS = dict(hold="抱滿 20 日",cut="跌破買進價就賣")
SETTINGS = dict(main={},five=dict(slots=5),twenty=dict(slots=20),easy={},learned={})


def job_account(case):
    key,who,way,setting = case
    m = load(key)
    pool = candidates(m,"easy" if setting=="easy" else "buyable")
    q = chances(scores(m,pool)) if who=="taste" else even(pool)
    a,z,stretches = spans(m,setting=="learned")
    equity,trades = accounts(m,q,a,z,N if setting=="main" else FEW,cut=way=="cut",**SETTINGS[setting])
    d = measure(m,equity,stretches).merge(trades.rename_axis("account").reset_index(),on="account")
    curve = pd.DataFrame(dict(day=m.days[a-1:z+1],middle=np.median(equity[:,a-1:z+1],axis=0),low=np.quantile(equity[:,a-1:z+1],.1,axis=0),high=np.quantile(equity[:,a-1:z+1],.9,axis=0),etf=m.etf[a-1:z+1]/m.etf[a-1]))
    tag = dict(who=who,way=way,setting=setting,key=key)
    return d.assign(**tag),curve.assign(**tag),measure(m,m.etf,stretches).assign(**tag)


def cases():
    out = [(key,who,way,"main") for key in KEYS[::-1] for who in ("taste","even") for way in WAYS]
    return out+[(KEYS[1],"taste",way,s) for s in ("five","twenty","easy") for way in WAYS]+[(KEYS[1],who,way,"learned") for who in ("taste","even") for way in WAYS]


def account_table(d, e):
    """Middle account of every run next to 0050."""
    by = ["who","way","setting","stretch"]
    g = d.groupby(by,sort=False)
    t = g[["cagr","mdd","trades","win","average","held","exposure"]].median().join(g.cagr.quantile([.1,.9]).unstack().set_axis(["low","high"],axis=1))
    t = t.join(e.groupby(by)[["cagr","mdd"]].first().add_prefix("etf_")).reset_index()
    over = d.merge(t[[*by,"etf_cagr"]],on=by)
    return t.merge(over.assign(beat=100*(over.cagr>over.etf_cagr)).groupby(by,sort=False).beat.mean().reset_index(),on=by)


def verdict(one, two, table):
    """The gates of the design."""
    rows = []
    for key,question,d in (("taste","他會買的那種股票比較會漲",one),("cut","跌破買進價就丟比較好",two)):
        a,rest = d[d.period=="全部"].iloc[0],d[d.period.isin(PERIODS)]
        assert len(rest)==3
        good,bad = a.low>0 and (rest.value>0).all(),a.high<0 and (rest.value<0).all()
        rows.append(dict(key=key,question=question,value=a.value,low=a.low,high=a.high,passed=bool(good),answer="比較好" if good else "比較差" if bad else "分不出來"))
    t = table.set_index(["who","way","setting","stretch"])
    for way,label in WAYS.items():
        at = lambda s,p,c,who="taste": t.loc[(who,way,s,p),c]
        gates = dict(etf=all(at("main",p,"cagr")>at("main",p,"etf_cagr") for p in PERIODS),
                     risk=all(at("main",p,"mdd")>=at("main",p,"etf_mdd") for p in (PERIODS[0],WHOLE)),
                     settings=all(at(s,WHOLE,"cagr")>at(s,WHOLE,"etf_cagr") for s in ("five","twenty","easy")),
                     luck=all(at("main",p,"cagr")>at("main",p,"cagr","even") for p in PERIODS))
        rows.append(dict(key=f"account_{way}",question=f"帳戶：{label}",value=at("main",WHOLE,"cagr"),passed=all(gates.values()),answer="通過" if all(gates.values()) else "沒過",**{k:bool(v) for k,v in gates.items()}))
    return pd.DataFrame(rows)


def run(workers=6):
    with ProcessPoolExecutor(workers) as pool:
        luck,days,switch,books = [[pool.submit(f,c) for c in q] for f,q in ((job_luck,KEYS),(job_daily,KEYS),(job_switch,KEYS),(job_account,cases()))]
        lots = pd.concat([q.result() for q in luck]).groupby("seed")[["days","total"]].sum()
        lots = lots.assign(gap=lots.total/lots.days).reset_index()
        save(lots,"luck")
        print("chances dealt by lot: mean gap",lots.gap.mean().round(4),"widest",lots.gap.abs().max().round(4),flush=True)
        assert lots.gap.abs().max()<.1
        parts = [q.result() for q in days]
        d = pd.concat([a[0] for a in parts],ignore_index=True)
        save(d[d.way.isin(["main","learned"])],"daily")
        table = pd.concat([by_period(g.sort_values("day")).assign(way=k) for k,g in d.groupby("way",sort=False)],ignore_index=True)
        save(table,"taste")
        main = d[d.way=="main"].sort_values("day")
        save(pd.concat([by_period(main,"over_etf",.05).assign(what="扣成本後減 0050"),by_period(main[main.above.astype(bool)],level=.05).assign(what="大盤在季線上"),
                        by_period(main[~main.above.astype(bool)],level=.05).assign(what="大盤在季線下")]),"taste_more")
        save(main.assign(year=main.day.dt.year).groupby("year")[["own","rest","gap","own_net","etf"]].mean().reset_index(),"yearly")
        g = pd.concat([a[1] for a in parts]).assign(period=lambda q: period(q.day))
        save(pd.concat([g.drop(columns=["day","period"]).mean().rename("全部").to_frame().T,g.drop(columns="day").groupby("period",sort=False).mean()]).rename_axis("period").reset_index(),"tenths")
        c = parts[0][2].add(parts[1][2],fill_value=0).sort_values(ascending=False)/len(main)
        save(c.rename("points").rename_axis("stock").reset_index(),"carriers")
        save(as_good(main,d[d.way=="learned"]),"extra_stretches")
        save(by_trait(table),"extra_traits")
        save(corner_table(pd.concat([a[3] for a in parts])),"extra_corners")
        switch = [q.result() for q in switch]
        g = pd.concat([b for _,b in switch])
        save(pd.DataFrame([dict(after=k,share=100*u.share.mean(),under=u.under.mean(),over=u.over.mean(),**line(u,level=.05)) for k,u in g.groupby("after")]),"extra_halves")
        w = pd.concat([a for a,_ in switch],ignore_index=True)
        save(w[w.how.isin([MAIN,"learned"])],"switch_days")
        lines = pd.concat([switch_lines(w[w.how==k].sort_values("day"),k) for k in EXITS],ignore_index=True)
        save(pd.concat([lines,switch_lines(w[w.how=="learned"],MAIN).assign(how="learned")[lambda q: q.period!="全部"]]),"switch")
        books = [q.result() for q in books]
    a,e = pd.concat([q[0] for q in books],ignore_index=True),pd.concat([q[2] for q in books],ignore_index=True)
    save(a.drop(columns="key"),"accounts")
    save(pd.concat([q[1] for q in books if q[1].setting.iloc[0] in ("main","learned")]),"curves")
    t = account_table(a,e)
    save(t,"accounts_summary")
    v = verdict(table[table.way=="main"],lines[lines.how==MAIN],t)
    save(v,"verdict")
    return table,lines,t,v


if __name__=="__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--learn",action="store_true",help="weights and exit condition only, no later prices")
    ap.add_argument("--luck",action="store_true",help="only the control: chances dealt out by lot")
    q = ap.parse_args()
    if q.learn:
        w,d,ridge = learn()
        print("ridge",ridge,w.round(3).to_dict())
        print(d[["pool","place","likelier","size_place","size_likelier"]].mean().round(3).to_dict(),"in first 10/20:",[round(100*(d.position<=k).mean(),1) for k in (10,20)],[round(100*(d.size_position<=k).mean(),1) for k in (10,20)])
        k = dropped()
        print(k.round(1).to_string(index=False))
        save(w.rename("weight").rename_axis("key").reset_index().assign(label=lambda v: v.key.map(LABELS)),"weights")
        save(d,"found")
        save(k,"dropped")
    elif q.luck:
        with ProcessPoolExecutor(2) as pool:
            lots = pd.concat(pool.map(job_luck,KEYS)).groupby("seed")[["days","total"]].sum()
        print((lots.total/lots.days).describe().round(4).to_string())
    else:
        for t in run():
            print(t.round(2).to_string(index=False),"\n")
