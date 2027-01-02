"""Independent check of round 52: pool, rules, trades, accounts, shares, ranges, coefficients and labels are written again from the raw arrays of round 43,
without importing the round 52 program. The accounts draw the same numbers (stock, evening), so they have to agree exactly, not only roughly."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import math
import numpy as np
import pandas as pd

from research_lin_round51_audit import DATA_DIR, critical, revenue_high, spread

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"research"/"lin_round52"
LOCAL = ROOT/".local"/"lin_round52"
KEYS = ("2012-16","2017-26")
RULES = ("breakout","revenue","pattern","order","above","weak","trail")      # bit 0 to bit 6
PERIODS = ("2012-16","2017-23","2024-26")
SPANS = {"2012-16":[("2012-16","2012-01-01","2017-01-01")],"2017-26":[("2017-23","2017-01-01","2024-01-01"),("2024-26","2024-01-01","2027-01-01"),("2017-26","2017-01-01","2027-01-01")]}
SOME = (5,18,31,44,57,70,83,96,103,111,119,122,125)                         # combinations checked account by account, next to the four named ones


# ---------- the market, once more ----------

def raw(key):
    import research_lin_round43 as b43
    d = b43.load(key)
    pd.to_pickle(marks(key,d,revenue_high(key,d.days.to_numpy(),d.ids,d.origin)[0],b43.ai_list()),LOCAL/f"audit_{key}.pkl")
    return key


def marks(key, d, high, lists):
    """Pool and marks of every Thursday from daily arrays and monthly revenue. high: two-year high of the revenue that is out on the day; lists: core stocks and seeds."""
    days,T = d.days,len(d.days)
    o,h,l,c = (d.data[k].to_numpy(float)*d.level for k in "ohlc")
    amt,vol,tw = d.data["amt"].to_numpy(float),d.data["vol"].to_numpy(float),d.tw.to_numpy(float)
    J,ids = c.shape[1],[str(s) for s in d.ids]
    last = c.copy()
    for t in range(1,T):
        last[t] = np.where(np.isnan(last[t]),last[t-1],last[t])
    before = np.vstack([np.full((1,J),np.nan),last[:-1]])
    with np.errstate(invalid="ignore"):
        trades = (o>0) & (amt>0) & (vol>0)
        enter,sell = trades & (h>l),trades & ~((h==l) & ((c<=before*.905) | np.isnan(before)))
    # weeks by their Monday; only weeks with trading exist
    monday = np.array([(x-pd.Timedelta(days=x.weekday())).toordinal() for x in days])
    weeks,where = np.unique(monday,return_inverse=True)
    top = np.full((len(weeks),J),np.nan)
    for t in range(T):
        top[where[t]] = np.fmax(top[where[t]],h[t])
    # market
    above = np.array([tw[t]>tw[max(0,t-59):t+1].mean() if t>=39 else False for t in range(T)])
    liquid = np.array([(amt[t-19:t+1].mean(axis=0)>=20e6) if t>=19 else np.zeros(J,bool) for t in range(T)])
    level,index = 1.,np.ones(T)
    for t in range(1,T):
        on = liquid[t-1] & d.then[t] & np.isfinite(c[t]) & np.isfinite(c[t-1])
        level *= 1+((c[t,on]/c[t-1,on]-1).mean() if on.any() else 0)
        index[t] = level
    weak = np.array([not above[t] and not (t>=59 and index[t]>index[t-59:t+1].mean()) for t in range(T)])
    # revenue: the month that is out on the day
    now,ago = (f.reindex(columns=d.ids).to_numpy() for f in (d.sales.now,d.sales.ago))
    months = {(x.year,x.month):k for k,x in enumerate(d.sales.now.index)}
    t = np.array([i for i in range(d.t0,T-1) if days[i].weekday()==3])
    out = {k:np.zeros((len(t),J),bool) for k in ("pool","pool_old","revenue","pattern","foreign","high")}
    out |= {f"breakout_{w}":np.zeros((len(t),J),bool) for w in (4,8,12,26,52)}|{f"revenue_{g}":np.zeros((len(t),J),bool) for g in (0,10,20,30,50)}
    for k,i in enumerate(t):
        w,line = where[i],c[i-49:i+1].mean(axis=0)
        first = np.full(J,np.nan)
        for x in range(i,-1,-1):
            if where[x]!=w:
                break
            first = np.where(np.isnan(o[x]),first,o[x])
        level12 = top[w-12:w].max(axis=0)
        whole = weeks[w-12]==weeks[w]-84                                      # the old way needs 12 calendar weeks with trading
        base = d.then[i] & liquid[i] & np.isfinite(line) & np.isfinite(c[i]) & enter[i+1]
        out["pool"][k] = base & np.isfinite(level12)
        out["pool_old"][k] = out["pool"][k] & whole
        with np.errstate(invalid="ignore",divide="ignore"):
            for n in (4,8,12,26,52):
                if w>=n:
                    out[f"breakout_{n}"][k] = out["pool"][k] & (c[i]>line) & (c[i]>first) & (c[i]>top[w-n:w].max(axis=0))
            back = 1 if days[i].day>15 else 2
            y,q = divmod(days[i].year*12+days[i].month-1-back,12)
            m = months.get((y,q+1))
            if m is not None and m>=2:
                one,three = now[m]/ago[m],(now[m]+now[m-1]+now[m-2])/(ago[m]+ago[m-1]+ago[m-2])
                for g in (0,10,20,30,50):
                    out[f"revenue_{g}"][k] = out["pool"][k] & (one>1) & (100*(three-1)>=g)
            # four marks, two are enough
            tall,deep = np.nanmax(np.where(np.isnan(h[i]),np.nan,h[i-3:i+1][where[i-3:i+1]==w]),axis=0,initial=-np.inf),np.nanmin(l[i-3:i+1][where[i-3:i+1]==w],axis=0,initial=np.inf)
            strong = (tall>deep) & (c[i]-deep+1e-10>=.75*(tall-deep)) & (c[i]+1e-10>=1.04*first) & (vol[i]/vol[i-20:i].mean(axis=0)+1e-10>=1.2)
            step = c[i-9:i+1]-c[i-10:i]
            v,known = vol[i-9:i+1],np.isfinite(step).all(axis=0) & np.isfinite(vol[i-9:i+1]).all(axis=0)
            ups,downs = (step>0).sum(axis=0),(step<0).sum(axis=0)
            busy = known & (ups>0) & ((downs==0) | (np.where(step>0,v,0).sum(axis=0)*downs+1e-10*ups*downs>=1.2*np.where(step<0,v,0).sum(axis=0)*ups))
            calm = ((o[i-5:i]-c[i-5:i])<.03*c[i-6:i-1]-1e-10).all(axis=0) & (l[i-3:i].min(axis=0)+1e-10>=l[i-5:i-3].min(axis=0)) & np.isfinite(o[i-5:i]+c[i-5:i]+l[i-5:i]+c[i-6:i-1]).all(axis=0)
            bad = np.flatnonzero(tw[i-19:i+1]<tw[i-20:i])
            own = (c[i-19:i+1]/c[i-20:i]-1)[bad].sum(axis=0)/max(1,len(bad))
            firm = np.isfinite(c[i-20:i+1]).all(axis=0) & (len(bad)>0) & (own>(tw[i-19:i+1]/tw[i-20:i]-1)[bad].sum()/max(1,len(bad)))
        out["pattern"][k] = out["pool"][k] & (strong.astype(int)+busy+calm+firm>=2)
        out["foreign"][k] = (d.flow[i-1]>0) & (d.flow[i-2]>0) & (d.flow[i-3]>0)
        out["high"][k] = high[i]
    ends = np.array([np.flatnonzero(np.isfinite(c[:,j]))[-1] if np.isfinite(c[:,j]).any() else -1 for j in range(J)])
    core,seeds = lists
    m = SimpleNamespace(key=key,days=days,ids=ids,t0=d.t0,t=t,o=o,l=l,last=last,sell=sell,above=above,weak=weak,stop=np.where((d.origin=="absent") & (ends<T-1),ends,-1),
                        core=np.array([s in set(core) for s in ids]),seeded=np.array([s in set(seeds) for s in ids]),**out)
    m.breakout,m.revenue = out["breakout_12"],out["revenue_20"]
    return vars(m)


def ready(key):
    return SimpleNamespace(**pd.read_pickle(LOCAL/f"audit_{key}.pkl"))


def cells(key):
    """Marks that differ from the program's, inside the pool."""
    m,rows = ready(key),[]
    for tail,pool in (("",m.pool_old),("_filled",m.pool)):
        p = pd.read_pickle(LOCAL/f"{key}{tail}.pkl")
        rows.append((f"{key}{tail} 週四與大盤狀態不同的天數",0,int((p["t"]!=m.t).sum()+(p["above"][m.t0:]!=m.above[m.t0:]).sum()+(p["bear"][m.t0-1:]!=m.weak[m.t0-1:]).sum())))
        rows.append((f"{key}{tail} 底池不同的股票數",0,int((p["pool"]!=pool).sum())))
        for name in ("breakout","revenue","pattern"):
            rows.append((f"{key}{tail} {name} 不同的股票數",0,int((p[name]!=getattr(m,name) & pool).sum())))
        layer = np.where(m.foreign,np.where(m.high,2,1),0)
        rows.append((f"{key}{tail} 買進順序不同的股票數",0,int(((p["tier"]!=layer) & pool).sum())))
    return rows


# ---------- one trade, one account ----------

def trade(m, t, j, weak, trail, hold=40):
    """Value of one unit of money on every day from the purchase at the open after evening t to the sale."""
    a,T = t+1,len(m.days)
    paid,b = m.o[a,j]*1.001,min(T,a+130)
    while True:
        op,lo,cl,can = m.o[a:b,j],m.l[a:b,j],m.last[a:b,j],m.sell[a:b,j]
        due = np.zeros(b-a,bool)
        if weak:
            due[1:] |= m.weak[a:b-1]
        with np.errstate(invalid="ignore"):
            if trail:
                peak = np.maximum(np.maximum.accumulate(cl),op[0])
                due[1:] |= cl[:-1]<=.85*peak[:-1]
                low = lo<=.8*paid
            else:
                due[hold:],low = True,np.zeros(b-a,bool)
        gone = m.stop[j]-a if m.stop[j]>=0 else T
        event = np.flatnonzero(due | low)
        e = event[0] if len(event) else b-a
        if e<b-a and not can[e]:                                              # wanted out but could not: the next open at which it can be sold
            later = np.flatnonzero(can[e+1:])
            e,price = (e+1+later[0],None) if len(later) else (b-a,None)
        elif e<b-a:
            price = op[e] if due[e] or op[e]<=.8*paid else .8*paid
        if gone<e and gone<b-a:                                               # stopped trading before that
            return np.array([*(cl[:gone+1]*.999/paid-.006)]),True
        if e<b-a:
            return np.r_[cl[:e]*.999/paid-.006,(op[e] if price is None else price)*.999/paid-.006],True
        if b==T:
            return cl*.999/paid-.006,False
        b = min(T,b+400)


def books(m, on, n, official=False, slots=10):
    """n accounts, one after the other. Equity is one plus what every purchase has gained so far."""
    T,use = len(m.days),[bool(on>>k&1) for k in range(7)]
    paths,todo = {},[]
    for k,i in enumerate(m.t):
        if (use[4] and not m.above[i]) or (not use[4] and use[5] and m.weak[i]):
            continue
        ok = m.pool[k].copy()
        for r,mask in enumerate((m.breakout,m.revenue,m.core[None].repeat(len(m.t),0) if official else m.pattern)):
            if use[r]:
                ok &= mask[k]
        j = np.flatnonzero(ok)
        if len(j):
            u = np.array([np.random.default_rng([43,int(m.ids[x]),m.days[i].toordinal()]).random(n) for x in j])
            if use[3]:
                u = u+2*(m.seeded[j] if official else np.where(m.foreign[k,j],np.where(m.high[k,j],2,1),0))[:,None]
            todo.append((int(i),j,np.argsort(-u,axis=0).astype(np.int16)))
    curves,counts = np.ones((n,T)),np.zeros((n,T),int)
    for a in range(n):
        gain,cash,held,after = np.zeros(T),1.,{},np.zeros(T+1)
        done,upto = 0.,0
        for i,j,order in todo:
            d = i+1
            for x in [x for x,(end,_) in held.items() if end<d]:
                cash += held.pop(x)[1]
            done += after[upto:d].sum()
            upto = d
            worth = 1+gain[d-1]+done
            for x in j[order[:,a]] if len(held)<slots else ():
                x = int(x)
                if x in held:
                    continue
                if len(held)>=slots or cash<worth/slots*.5:
                    break
                if (i,x) not in paths:
                    paths[i,x] = trade(m,i,x,use[5],use[6])
                v,ended = paths[i,x]
                money = min(worth/slots,cash)
                cash -= money
                end = d+len(v)-1
                gain[d:end+1] += money*(v-1)
                if ended:
                    after[end+1] += money*(v[-1]-1)
                held[x] = (end if ended else T,money*v[-1])
                counts[a,d] += 1
        curves[a] = 1+gain+np.cumsum(after[:T])
    return curves,counts


def summary(m, curves, counts):
    out = {}
    for name,s,z in SPANS[m.key]:
        on = np.flatnonzero((m.days>=s) & (m.days<z))
        x = np.concatenate([curves[:,on[0]-1:on[0]],curves[:,on]],axis=1)
        years = (m.days[on[-1]]-m.days[on[0]-1]).days/365.25
        out[name] = np.array([100*((x[:,-1]/x[:,0])**(1/years)-1),100*(x/np.maximum.accumulate(x,axis=1)-1).min(axis=1),counts[:,on].sum(axis=1)])
    return out


def account(case):
    key,on,n,official = case
    m = ready(key)
    if on<0:                                                                # the rounds up to 51: nothing after a holiday week
        m.pool,on = m.pool_old,-on
    curves,counts = books(m,on,n,official)
    quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
    ends = [np.flatnonzero(quarter==q)[-1] for q in pd.unique(quarter[m.t0:])]
    level = np.log(curves[:,[m.t0-1,*ends]]).mean(axis=0)
    return case,summary(m,curves,counts),pd.Series(np.diff(level),index=quarter[ends])


# ---------- stock by stock ----------

def evening_rows(key):
    """Coefficients by the normal equations, the comparisons of round 52 and its later looks, one row per Thursday above the season line."""
    m,rows = ready(key),[]
    T = len(m.days)
    for k,i in enumerate(m.t):
        if i+41>=T:
            continue
        j = np.flatnonzero(m.pool[k])
        out = []
        for x in j:
            on = np.flatnonzero(m.sell[i+41:,x])
            out.append((m.o[i+41+on[0],x] if len(on) else m.last[-1,x])/m.o[i+1,x])
        y = 100*(np.array(out)-1)
        layer = np.where(m.foreign[k,j],np.where(m.high[k,j],2,1),0).astype(float)
        base = [m.breakout[k,j],m.revenue[k,j],m.pattern[k,j],layer]
        three = base[0] & base[1] & base[2]
        row = dict(day=m.days[i+1],above=bool(m.above[i]),together=y[three].mean()-y.mean() if three.any() else np.nan)

        def solve(columns, target):
            fine = [c for c in range(len(columns)) if (columns[c]>0).sum()>=3 and (columns[c]==0).sum()>=3]
            a = np.column_stack([np.ones(len(j)),*[columns[c].astype(float) for c in fine]])
            b = np.linalg.pinv(a.T@a)@(a.T@target)
            return {c:b[1+n] for n,c in enumerate(fine)}
        for c,v in solve(base,y).items():
            row[("breakout","revenue","pattern","order")[c]] = v
        if m.above[i]:
            place = np.array([100*((y<v).sum()+((y==v).sum()-1)/2)/(len(y)-1) for v in y])
            for tag,target in (("rank",place),("capped",np.minimum(y,30))):
                row |= {f"{tag}_{('breakout','revenue','pattern','order')[c]}":v for c,v in solve(base,target).items()}
            for w in (4,8,12,26,52):
                row[f"breakout_{w}"] = solve([m.__dict__[f"breakout_{w}"][k,j],*base[1:]],y).get(0,np.nan)
            for g in (0,10,20,30,50):
                row[f"revenue_{g}"] = solve([base[0],m.__dict__[f"revenue_{g}"][k,j],*base[2:]],y).get(1,np.nan)
            if three.any():
                row |= dict(together_rank=place[three].mean()-50,together_capped=np.minimum(y,30)[three].mean()-np.minimum(y,30).mean(),together_above=100*(y[three]>np.median(y)).mean(),
                            together_big=100*(y[three]>30).mean(),pool_big=100*(y>30).mean(),together_bad=100*(y[three]<-15).mean(),pool_bad=100*(y<-15).mean())
        rows.append(row)
    return pd.DataFrame(rows)


def by_year(key):
    """Trades of the corrected baseline: year, whether the old way of counting weeks left it out, result in percent."""
    m = ready(key)
    gone = ~m.pool_old.any(axis=1)
    return [(m.days[m.t[k]].year,bool(gone[k]),100*(trade(m,int(m.t[k]),int(j),True,True)[0][-1]-1))
            for k in np.flatnonzero(m.above[m.t]) for j in np.flatnonzero(m.breakout[k] & m.revenue[k] & m.pattern[k])]


# ---------- shares and labels ----------

def dividends(v):
    """Share of each rule from what every group of rules adds beyond its smaller groups, not from orders of adding them."""
    d = np.array(v,float)
    for k in range(7):
        for s in range(128):
            if s>>k&1:
                d[s] -= d[s^1<<k]
    return np.array([sum(d[s]/bin(s).count("1") for s in range(128) if s>>k&1) for k in range(7)])


def judged(tail):
    """The table of labels, from the quarterly growth and the medians on file."""
    r = lambda name: pd.read_csv(OUT/f"{name}{tail}.csv",encoding="utf-8-sig")
    s = r("stocks")
    return labels(r("quarters").set_index("quarter"),r("factorial"),s[(s.what=="main") & (s.period=="全部")].set_index("key"))


def labels(q, f, s):
    """q: growth by quarter and combination; f: medians of the accounts; s: coefficients stock by stock with their ranges."""
    v = q[[str(s) for s in range(128)]].to_numpy().T
    year = np.array([int(s[:4]) for s in q.index])
    era = np.where(year<2017,PERIODS[0],np.where(year<2024,PERIODS[1],PERIODS[2]))
    share = dividends(v)
    fall = {p:dividends(f[f.segment==p].sort_values("on").mdd.to_numpy()) for p in ("2012-16","2017-26")}
    turn = lambda log,on: 100*log*(math.exp(4*v[127,on].mean())-math.exp(4*v[0,on].mean()))/(4*v[127,on].mean()-4*v[0,on].mean())
    rows,all_ = [],np.ones(len(year),bool)
    for k,name in enumerate(RULES):
        n,mean = len(year),share[k].mean()
        half = critical(n-1,.01)*math.sqrt(((share[k]-mean)**2).sum()*n/(n-1))/n
        parts = [4*share[k][era==p].mean() for p in PERIODS]
        better = 100*np.mean([v[x|1<<k].sum()>v[x].sum() for x in range(128) if not x>>k&1])
        sure = mean>half or (k<4 and s.low[name]>0)
        mark = ("站得住" if sure else "可能有用") if min(parts)>0 and better>=75 else "幫倒忙" if max(parts)<0 and better<=25 else "看不出來"
        rows.append(dict(key=name,verdict=mark,calmer=min(fall[p][k] for p in fall)>=1,gain=turn(4*mean,all_),low=turn(4*(mean-half),all_),high=turn(4*(mean+half),all_),contexts=better,
                         **{f"gain_{p}":turn(x,era==p) for p,x in zip(PERIODS,parts)},**{f"fall_{p}":fall[p][k] for p in fall}))
    return pd.DataFrame(rows).set_index("key")


def run():
    rows = []
    def check(what, theirs, mine, close=1e-6):
        rows.append(dict(what=what,program=theirs,audit=mine,same=bool(abs(theirs-mine)<=close)))
    r = lambda name: pd.read_csv(OUT/f"{name}.csv",encoding="utf-8-sig")
    named = {"隨便買":0,"只用選股規則":15,"只用大盤和出場規則":112,"研究基準":127,"精簡版":111}
    with ProcessPoolExecutor(6) as pool:
        list(pool.map(raw,KEYS))
        jobs = [(k,s,1000,False) for k in KEYS[::-1] for s in named.values()]+[(k,127,1000,True) for k in KEYS]+[(k,s,300,False) for k in KEYS[::-1] for s in SOME]+[(k,-100,300,False) for k in KEYS]
        first,second,third,fourth = pool.map(cells,KEYS),pool.map(account,jobs),pool.map(evening_rows,KEYS),pool.map(by_year,KEYS)
        for part in first:
            for what,theirs,mine in part:
                check(what,theirs,mine)
        done = list(second)
        d = pd.concat(third,ignore_index=True)
        years = pd.DataFrame([x for part in fourth for x in part],columns=["year","missed","ret"])
    q,f,a,h = r("quarters_filled").set_index("quarter"),r("factorial_filled").set_index(["on","segment"]),r("accounts_filled").set_index(["kind","on","segment"]),r("holes").set_index(["rule","weeks","segment"])
    oldq,oldf = r("quarters").set_index("quarter"),r("factorial").set_index(["on","segment"])
    for (key,on,n,official),spans,growth in done:
        if n==300:
            table,medians,on,label = (oldq,oldf,-on,f"組合 {-on}（修正前）") if on<0 else (q,f,on,f"組合 {on}")
            check(f"{label} {key} 每季平均成長，最大差異",0,float(np.abs(table[str(on)].reindex(growth.index)-growth).max()),1e-7)
            for p,x in spans.items():
                check(f"{label} {p} 年化、回檔、筆數中位數，最大差異",0,float(np.abs(medians.loc[(on,p),["cagr","mdd","entries"]].to_numpy(float)-np.median(x,axis=1)).max()))
        else:
            label = "正式策略 E2" if official else next(k for k,v in named.items() if v==on)
            for p,x in spans.items():
                t = h.loc[("E2","skip",p)] if official else a.loc[("short" if on==111 else "named",on,p)]
                for c,v in zip(("cagr","mdd","entries"),np.median(x,axis=1)):
                    check(f"{label} {p} {dict(cagr='年化',mdd='最大回檔',entries='買進筆數')[c]}",float(t[c]),float(v))
                if on==127:                                                 # change against the accounts kept by round 43
                    old = pd.read_pickle(ROOT/".local"/"lin_round43"/f"done_{key}_revenue.pkl")["rows"]
                    old = old[(old.rule==("E2" if official else "Q")) & (old.setting=="main") & (old.segment==p)].sort_values("seed")
                    check(f"{label} {p} 修正前後同一帳戶相差",float(h.loc[("E2" if official else "Q","skip",p),"change"]),float(np.median(x[0]-old.cagr.to_numpy())))
    for tail in ("","_filled"):
        mine,theirs = judged(tail),r("verdict"+tail).set_index("key")
        for k in RULES:
            check(f"{k}{tail} 判定與降低風險",1,int(theirs.verdict[k]==mine.verdict[k] and bool(theirs.calmer[k])==bool(mine.calmer[k])))
            check(f"{k}{tail} 貢獻、範圍、情境、時期、回檔，最大差異",0,float(np.abs(theirs.loc[k,mine.columns[2:]].to_numpy(float)-mine.loc[k,mine.columns[2:]].to_numpy(float)).max()),1e-4)
    y = r("hole_years").set_index("year")
    for gone,name,label in ((True,"missed","漏掉的"),(False,"others","其他的")):
        g = years[years.missed==gone].groupby("year").ret.agg(["size","mean"]).reindex(y.index)
        check(f"研究基準{label}買進，逐年筆數最大差異",0,float((y[name]-g["size"].fillna(0)).abs().max()))
        check(f"研究基準{label}買進，逐年平均報酬最大差異",0,float((y[name+"_mean"]-g["mean"]).abs().max()))
    for tail,name in (("","before"),("_filled","after")):
        w = r("quarters"+tail).set_index("quarter")["127"]
        mine = pd.Series({v:100*(math.exp(w[[k for k in w.index if k[:4]==str(v)]].sum())-1) for v in y.index})
        check(f"研究基準逐年報酬（{'修正後' if tail else '修正前'}），最大差異",0,float((y[name]-mine).abs().max()))
    era = np.where(d.day<pd.Timestamp("2017-01-01"),PERIODS[0],np.where(d.day<pd.Timestamp("2024-01-01"),PERIODS[1],PERIODS[2]))
    s = pd.concat([r("stocks_filled")[lambda x: x.what.isin(["main","below"])],r("extra_looks_filled")])
    for (what,key),g in s.groupby(["what","key"],sort=False):
        worst,on = 0.,d.above==(what!="below")
        for x in g.itertuples():
            v = d[on & ((x.period=="全部") | (era==x.period)) & d[key].notna()]
            worst = max(worst,abs(x.evenings-len(v)),*np.abs(np.array([x.value,x.low,x.high])-spread(v[key].to_numpy(),np.ones(len(v)),v.day,.01)))
        check(f"個股 {what} {key} 平均與範圍，最大差異",0,float(worst),1e-4)
    for p in PERIODS+("2017-26",):
        e = pd.read_csv(Path(DATA_DIR)/"0050"/"0050_adj.csv",parse_dates=["date"]).set_index("date").adj_close
        s0,z0 = {"2012-16":("2012-01-01","2017-01-01"),"2017-23":("2017-01-01","2024-01-01"),"2024-26":("2024-01-01","2026-12-19"),"2017-26":("2017-01-01","2026-12-19")}[p]
        x = pd.concat([e[e.index<s0].iloc[-1:],e[(e.index>=s0) & (e.index<z0)]])
        check(f"0050 {p} 年化",float(r("etf").set_index("segment").etf[p]),float(100*((x.iloc[-1]/x.iloc[0])**(365.25/(x.index[-1]-x.index[0]).days)-1)))
        check(f"0050 {p} 最大回檔",float(r("etf").set_index("segment").etf_mdd[p]),float(100*(x/x.cummax()-1).min()))
    out = pd.DataFrame(rows)
    out.to_csv(OUT/"audit.csv",index=False,encoding="utf-8-sig",float_format="%.8f")
    return out


if __name__=="__main__":
    out = run()
    print(out.round(5).to_string(index=False))
    print("same",int(out.same.sum()),"of",len(out))
