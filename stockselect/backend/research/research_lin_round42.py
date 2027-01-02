"""Round 42. His kind of surging stock in a ten-slot account, against random surging stocks and 0050.
Rules, controls and gates were fixed first in research/lin_round42/design.md."""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
import numpy as np
import pandas as pd
import research_lin_round11 as r11
import research_lin_round41 as p
from research_lin_round29_sim import book

r,LABEL,PERIODS,FULL = p.r,p.LABEL,p.PERIODS,p.p.FULL
OUT = Path(__file__).resolve().parents[1]/"research"/"lin_round42"
CACHE = p.p.CACHE.parent/"lin_round42"
N,FEW,BATCH,SEED,SLOTS,EPS = 1000,200,250,42,10,1e-8
DAYS,OFFICIAL = dict(horizon=20,loss=None,trail=None),dict(horizon=None,loss=.20,trail=.15)
# way of selling -> setting -> (sale rule, market rules, slots, picks a day, which opens can be bought)
WAYS = dict(
    days=dict(main=(DAYS,False,SLOTS,3,"buyable"),five=(DAYS,False,5,3,"buyable"),twenty=(DAYS,False,20,3,"buyable"),easy=(DAYS,False,SLOTS,3,"easy"),
              single=(DAYS,False,SLOTS,1,"buyable"),hold10=(dict(DAYS,horizon=10),False,SLOTS,3,"buyable"),hold60=(dict(DAYS,horizon=60),False,SLOTS,3,"buyable"),clean=(DAYS,False,SLOTS,3,"buyable")),
    official=dict(main=(OFFICIAL,True,SLOTS,3,"buyable"),five=(OFFICIAL,True,5,3,"buyable"),twenty=(OFFICIAL,True,20,3,"buyable"),easy=(OFFICIAL,True,SLOTS,3,"easy"),
                  single=(OFFICIAL,True,SLOTS,1,"buyable"),nomarket=(OFFICIAL,False,SLOTS,3,"buyable"),clean=(OFFICIAL,True,SLOTS,3,"buyable")))
SETTINGS = ("five","twenty","easy")    # the ones that count
SHEETS = ((FULL,3,"buyable",N),(FULL,3,"easy",FEW),(FULL,1,"buyable",FEW),("2012-16",3,"buyable",N))


def save(df, name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT/(name+".csv"),encoding="utf-8-sig",**q)


# ---------- data and lists ----------

@lru_cache(maxsize=2)
def load(key):
    """Round 41's market plus what an account needs: daily prices, what can be sold, and the two market conditions."""
    m,z = p.load(key),pd.read_pickle(r11.r10.CACHE/f"{key}.pkl")
    b,_ = r.pf.data.load(LABEL[key])
    assert b.index.equals(m.days) and z["dates"].equals(m.days)
    o,h,l = b.o.to_numpy(),b.h.to_numpy(),b.l.to_numpy()
    m.close,m.blank = b.c.ffill().to_numpy(),b.c.isna().cumsum().to_numpy()
    before = b.c.ffill().shift(1).to_numpy()
    limit = np.where(m.days<p.WIDER,.07,.10)[:,None]
    traded = np.isfinite(o) & (o>0) & (b.vol.fillna(0).to_numpy()>0)
    stuck = (h==l) & (b.c.to_numpy()<=before*(1-limit+.005))               # one-price limit-down cannot be sold
    m.arrays = (o,h,l,m.buyable,traded & ~stuck)
    m.above,m.weak,m.t0 = z["flags"]["core"].to_numpy(bool),z["flags"]["X_dual60"].to_numpy(bool),int(z["t0"])
    return m


def lots(m, top, fill, n):
    """n lists drawn by lot at once under round 41's rules: at least eight to choose from, and each list pauses its own picks for 20 sessions.
    Returns list number, stock-day code and buying order (with three picks 3 is bought first) of every pick."""
    last,can,rows = np.full((n,len(m.ids)),-10**9),getattr(m,fill),[]
    for t in m.window:
        pool = np.flatnonzero(m.hot[t] & can[t+1])
        free = t-last[:,pool]>p.GAP
        s = np.flatnonzero(free.sum(axis=1)>=p.TOP+p.OTHERS)
        if len(s):
            score = np.where(free,np.random.default_rng([SEED,t]).random(free.shape),-1)[s]
            pick = pool[np.argsort(-score,axis=1)[:,:top]]
            last[s[:,None],pick] = t
            rows.append((np.repeat(s,top),(t*len(m.ids)+pick).ravel(),np.tile(np.arange(top,0,-1),len(s))))
    return [np.concatenate(c) for c in zip(*rows)]


def sheet(m, s, code, place):
    """Every stock-day on any list as one table, and each list's buying order (0 = not on that list)."""
    every,column = np.unique(code,return_inverse=True)
    order = np.zeros((s.max()+1,len(every)),np.uint8)
    order[s,column] = place
    i,j = every//len(m.ids),every%len(m.ids)
    return pd.DataFrame(dict(i=i,j=j,prio=0,r9_idx=0,day=m.days[i],stock=m.ids[j],name=m.name.to_numpy()[j],E_eq60=True)),order


def prepare(case):
    """Row 0 of the sheet is his taste, the rest are drawn by lot."""
    key,top,fill,n = case
    m = p.load(key)
    his = p.choose(m,p.scorer(m,"taste"),top,fill)
    s,code,place = lots(m,top,fill,n)
    pd.to_pickle(sheet(m,np.r_[np.zeros(len(his)*top,int),s+1],np.r_[np.concatenate([t*len(m.ids)+a for t,a,_ in his]),code],
                       np.r_[np.tile(np.arange(top,0,-1),len(his)),place]),CACHE/f"{key}_{top}_{fill}.pkl")


# ---------- accounts ----------

def sell(m, t, rule, market):
    """Sale day and daily value of every trade under one way of selling, costs included."""
    return r11.build_paths(t,m.arrays,m.close,bear_exit=m.weak if market else None,gain=None,**rule)


def measure(m, t, paths, order, slots, spans):
    """Yearly return, drawdown and trade figures of every account in every span, plus the curves and the trades taken."""
    eq,filled,marked,_,_ = book(t,paths,order.astype(float),m.t0,len(m.days),slots,order>0)
    out = []
    for name,a,z in spans:
        lo,hi = m.days.searchsorted(pd.to_datetime([a,z]))
        took = (filled & t.entry.between(lo,hi-1).to_numpy()).astype(float)
        n = took.sum(axis=1)
        out.append(pd.DataFrame([r.pf.seg_metrics(y,m.days,a,z) for y in eq]).assign(
            segment=name,seed=np.arange(len(eq)),entries=n,win=100*(took@(t.ret>0))/n,average=100*(took@t.ret)/n,held=(took@t.hold_days)/n,
            exposure=100*(marked[:,lo:hi]/eq[:,lo:hi]).mean(axis=1)))
    return eq,filled,pd.concat(out,ignore_index=True)


def yearly(m, eq):
    """Return of every calendar year, one row per account."""
    ends = [np.flatnonzero(m.days.year==y)[-1] for y in np.unique(m.days[m.t0:].year)]
    v = eq[:,ends]/np.c_[eq[:,m.t0-1],eq[:,ends[:-1]]]-1
    return pd.DataFrame(100*v,columns=m.days[ends].year)


def simulate(case):
    key,way,name = case
    rule,market,slots,top,fill = WAYS[way][name]
    m = load(key)
    t,order = pd.read_pickle(CACHE/f"{key}_{top}_{fill}.pkl")
    order = order[:1+(N if name=="main" else FEW)]
    if market:
        order = order*m.above[t.i]
    t,paths = sell(m,t,rule,market)
    if name=="clean":                                                      # added after the first results: some stock-months are missing from the data
        order = order*(m.blank[t.exit,t.j]-m.blank[t.entry,t.j]<10)
    spans = [(s,a,z) for s,k,a,z in r.pf.SEGMENTS if k==key and (name=="main" or s==FULL)]
    rows,years,extra = [],[],{}
    for a in range(0,len(order),BATCH):
        eq,filled,got = measure(m,t,paths,order[a:a+BATCH],slots,spans)
        rows.append(got.assign(seed=got.seed+a))
        if name=="main":
            years.append(yearly(m,eq))
            if not a:
                extra["bought"] = t[filled[0]].assign(way=way,key=key)
                extra["curve"] = pd.DataFrame(dict(day=m.days[m.t0-1:],way=way,key=key,equity=eq[0,m.t0-1:]))
    if name=="main" and key==FULL:                                         # without the five stocks that added most
        worth = extra["bought"].groupby("stock").ret.sum().sort_values(ascending=False)
        one = order[:1]*~t.stock.isin(worth.index[:5]).to_numpy()
        extra["without"] = measure(m,t,paths,one,slots,spans)[2].assign(way=way,dropped="、".join(t.drop_duplicates("stock").set_index("stock").name[worth.index[:5]]))
    print(*case,flush=True)
    return pd.concat(rows).assign(way=way,setting=name),pd.concat(years,ignore_index=True).assign(way=way) if years else None,extra


# ---------- comparisons ----------

def same_as_before():
    """His list has to be the one saved by round 41, day by day, and so does every fixed-days return unless a locked limit-down delayed the sale."""
    names,late,total = [],0,0
    for key in LABEL:
        m = load(key)
        t,order = pd.read_pickle(CACHE/f"{key}_3_buyable.pkl")
        t = t.assign(place=-order[0].astype(int))[order[0]>0].sort_values(["i","place"])
        t = t[t.i+1+p.HOLD<len(m.days)]
        names.append(t.groupby("day").name.agg("、".join))
        gap = sell(m,t,DAYS,False)[0].ret-p.net(p.ahead(m,p.HOLD)[t.i,t.j]/100)
        late,total = late+int((gap.abs()>1e-9).sum()),total+len(t)
    old = p.read("daily",parse_dates=["day"]).query("order=='taste'").set_index("day").names
    assert pd.concat(names).to_dict()==old.to_dict()
    return dict(days=len(old),trades=total,delayed=late)



def etf_accounts():
    """0050 with dividends over the same two spans: return of every year and the daily curves."""
    years,curves = [],[]
    for key in LABEL:
        m = load(key)
        v = p.p.b.r29.etf(m.days).adj_close.to_numpy()
        years.append(yearly(m,v[None]).T[0])
        curves.append(pd.DataFrame(dict(day=m.days[m.t0-1:],way="etf",key=key,equity=v[m.t0-1:]/v[m.t0-1])))
    return pd.concat(years),curves


def missing_months():
    """Whole months without one price although the stock traded before and after, and how many trades of the main strategies ran through ten such sessions.
    Added after the first results."""
    months,touched = [],[]
    for key in LABEL:
        m = load(key)
        has = r.pf.data.load(LABEL[key])[0].c.notna()
        count = has.groupby(has.index.to_period("M")).sum()
        for s in count.columns[count.eq(0).any()]:
            q = count[s]
            on = np.flatnonzero(q>0)
            months += [(s,m.name[s],str(k)) for k,v in q.iloc[on[0]:on[-1]].items() if not v] if len(on) else []
        for pool in ("E2","Q"):
            _,_,t,paths,_ = p.p.candidates(key,"regular",pool)
            j,a = m.ids.get_indexer(t.stock),t.entry.to_numpy()
            z = a+np.array([len(y) for y in paths])-1
            touched.append(dict(key=key,pool=pool,trades=len(t),touched=int((m.blank[z,j]-m.blank[a,j]>=10).sum())))
    return pd.DataFrame(months,columns=["stock","name","month"]).drop_duplicates().sort_values(["stock","month"]),pd.DataFrame(touched)


def by_season():
    """Net 20-session return of all surging stocks on days above and below the season line, next to 0050. Added after the first results."""
    rows = []
    for key in LABEL:
        m = load(key)
        f,(op,sold) = p.ahead(m,p.HOLD),m.etf
        for t in m.window:
            pool = np.flatnonzero(m.hot[t] & m.buyable[t+1])
            if len(pool)>=p.TOP+p.OTHERS and t<len(f):
                rows.append((m.days[t],m.above[t],100*p.net(f[t,pool]/100).mean(),100*(sold[t+1+p.HOLD]/op[t+1]-1)))
    d = pd.DataFrame(rows,columns=["day","above","net","etf"]).dropna()
    parts = [d.assign(period="all"),d.assign(period=p.period(d.day))]
    return pd.concat(parts).groupby(["period","above"]).agg(days=("net","size"),net=("net","mean"),etf=("etf","mean")).reset_index()


def compare(d, etf):
    """His account against the random ones of the same setting and against 0050."""
    rows = []
    for (way,name,seg),g in d.groupby(["way","setting","segment"],sort=False):
        x,luck,e = g[g.seed==0].iloc[0],g[g.seed>0],etf.loc[seg]
        rows.append(dict(way=way,setting=name,segment=seg,cagr=x.cagr,mdd=x.mdd,sharpe=x.sharpe,beat=100*(luck.cagr<x.cagr-EPS).mean(),
                         middle=luck.cagr.median(),low=luck.cagr.quantile(.025),high=luck.cagr.quantile(.975),mdd_middle=luck.mdd.median(),
                         etf=e.cagr,etf_mdd=e.mdd,luck_over_etf=100*(luck.cagr>e.cagr+EPS).mean(),entries=x.entries,win=x.win,average=x.average,held=x.held,exposure=x.exposure,
                         entries_middle=luck.entries.median(),win_middle=luck.win.median(),average_middle=luck.average.median(),held_middle=luck.held.median(),exposure_middle=luck.exposure.median()))
    return pd.DataFrame(rows)


def verdict(a):
    rows = []
    for way in WAYS:
        q = a[a.way==way].set_index(["setting","segment"])
        x = q.loc[("main",FULL)]
        over = lambda s,seg: q.cagr[(s,seg)]>q.etf[(s,seg)]+EPS
        checks = dict(taste=x.beat>=97.5,etf=all(over("main",s) for s in PERIODS),risk=x.mdd>=x.etf_mdd-EPS,settings=all(over(s,FULL) for s in SETTINGS))
        rows.append(dict(way=way,passed=all(checks.values()),failed="|".join(k for k,v in checks.items() if not v),**checks))
    return pd.DataFrame(rows)


def run():
    CACHE.mkdir(parents=True,exist_ok=True)
    with ProcessPoolExecutor(max_workers=4) as pool:
        list(pool.map(prepare,SHEETS))
        print("same list as round 41",same_as_before(),flush=True)
        cases = [(key,way,name) for name in ("main","twenty","five","easy","single","hold60","hold10","nomarket","clean") for key in (FULL,"2012-16") for way in WAYS
                 if name in WAYS[way] and (key==FULL or name=="main")]
        parts = list(pool.map(simulate,cases))
    d = pd.concat([a for a,_,_ in parts],ignore_index=True)
    a = compare(d,p.p.b.benchmark().set_index("segment"))
    y = pd.concat([b.rename_axis("seed").reset_index().melt(["way","seed"],var_name="year",value_name="ret") for _,b,_ in parts if b is not None])
    y = y.dropna().groupby(["way","year"]).ret.agg(his=lambda v:v.iloc[0],middle=lambda v:v.iloc[1:].median()).reset_index()
    etf,lines = etf_accounts()
    y["etf"] = y.year.map(etf)
    months,touched = missing_months()
    pick = lambda k: pd.concat([e[k] for *_,e in parts if k in e],ignore_index=True)
    v = verdict(a)
    for name,frame in (("accounts",a),("verdict",v),("years",y),("bought",pick("bought")[["way","key","day","stock","name","entry","exit","hold_days","closed","reason","ret"]]),
                       ("without",pick("without")),("curve",pd.concat([pick("curve"),*lines])),("missing_months",months),("touched",touched),("season",by_season())):
        save(frame,name)
    d.to_pickle(CACHE/"accounts.pkl")
    return a,v,y,pick("without")


if __name__=="__main__":
    pd.set_option("display.width",260,"display.max_columns",40)
    for q in run():
        print(q.round(2).to_string(index=False))
