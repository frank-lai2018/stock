"""Independent check of round 51: traits, ranks, chances, returns, switches and accounts are written again from the raw arrays of round 43,
without importing the round 51 program. The accounts use other random numbers, so their middles only have to come close."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import math
import sys
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT.parents[1]))          # the folder of stock_paths.py
from stock_paths import DATA_DIR
OUT = ROOT/"research"/"lin_round51"
FIRST = np.datetime64("2025-06-27")
WEIGHT = {"成交金額（20 日平均）":2.519,"離 20 日均線多遠":1.490,"近 5 日外資買超占成交量":.773,"當天漲跌":.523,"月營收創兩年新高":.501,"當天成交量是平常幾倍":.368,
          "近 20 日漲跌":.274,"離 60 日最高價多遠":-.205,"留下上升缺口":.155,"近 5 日漲跌":-.124,"收盤創 60 日新高":-.080}      # copied from the design by hand
KEYS = ("2012-16","2017-26")


def after_cost(g):
    return (1+g)*.999/1.001-1-.006


def filled(a):
    """Last known value, column by column."""
    out = a.copy()
    for t in range(1,len(out)):
        gone = np.isnan(out[t])
        out[t,gone] = out[t-1,gone]
    return out


def back(a, k):
    return a if not k else np.vstack([np.full((k,a.shape[1]),np.nan),a[:-k]])


def total(a, k):
    """Sum and number of the known values of the last k days, one day at a time."""
    ok = np.isfinite(a)
    v,s,n = np.where(ok,a,0),np.zeros(a.shape),np.zeros(a.shape,np.int16)
    for i in range(k):
        s[i:] += v[:len(v)-i]
        n[i:] += ok[:len(v)-i]
    return s,n


def highest(a, k):
    out = a.copy()
    for i in range(1,k):
        np.fmax(out[i:],a[:len(a)-i],out=out[i:])
    return out,total(a,k)[1]


def revenue_high(key, days, ids, origin):
    """Revenue of the newest month that is out, against the 24 months before it. Before 2015 the reporting basis changed; there round 43's table is used."""
    import research_lin_round43 as b43
    d = b43.load(key)
    now = d.sales.now.reindex(columns=ids)
    theirs = b43.two_year_high_same_basis(d.sales.now,d.sales.ago).reindex(columns=ids)
    months,v = {m:k for k,m in enumerate(now.index)},now.to_numpy()
    out,plain = np.zeros((len(days),len(ids)),bool),0
    for t,day in enumerate(pd.DatetimeIndex(days)):
        lag = 1 if day.day>15 else 2
        y,q = divmod(day.year*12+day.month-1-lag,12)
        month = pd.Timestamp(y,q+1,1)
        k = months.get(month)
        if k is None:
            continue
        if month>=pd.Timestamp("2015-01-01"):
            past = v[k-24:k]
            out[t] = np.isfinite(past).all(axis=0) & (v[k]>np.where(np.isfinite(past).all(axis=0),past.max(axis=0),np.inf))
            plain += 1
        else:
            out[t] = theirs.iloc[k].to_numpy(bool)
    return out,plain


def market(key):
    d = pd.read_pickle(ROOT/".local"/"lin_round43"/f"{key}.pkl")
    days,ids = d["days"].to_numpy(),d["ids"]
    o,h,l,c = (d["data"][k].to_numpy(float)*d["level"] for k in "ohlc")
    vol,amt,flow = d["data"]["vol"].to_numpy(float),d["data"]["amt"].to_numpy(float),d["flow"]
    T,last = len(days),filled(c)
    before,limit = back(last,1),np.where(days<np.datetime64("2015-06-01"),.07,.10)[:,None]
    none = lambda a: np.where(np.isnan(a),0,a)
    turnover = total(none(amt),20)[0]/20
    seen = total(c,60)[1]
    pool = np.isfinite(c) & (seen>=55) & (turnover>=20e6) & d["then"]
    has = np.isfinite(o) & (o>0)
    one = h-l<=1e-4
    can_buy = has & ~(one & (c/before-1>=limit-.005))
    can_sell = has & ~(one & (c/before-1<=-limit+.005))
    sale = np.full((T,len(ids)),T)
    nxt = np.full(len(ids),T)
    for t in range(T-1,-1,-1):
        nxt = np.where(can_sell[t],t,nxt)
        sale[t] = nxt
    price = np.where(sale<T,o[np.minimum(sale,T-1),np.arange(len(ids))],last[-1])
    (prior,known),(top,tops),(usual,days20),(bought,days5),five = highest(back(c,1),60),highest(h,60),total(back(vol,1),20),total(flow,5),total(vol,5)[0]
    high,plain = revenue_high(key,days,ids,d["origin"])
    with np.errstate(invalid="ignore",divide="ignore"):
        traits = {"成交金額（20 日平均）":turnover,"離 20 日均線多遠":last/(total(last,20)[0]/20)-1,
                  "近 5 日外資買超占成交量":np.where((days5>=4) & (five>0),bought/five,np.nan),
                  "當天漲跌":last/before-1,"月營收創兩年新高":high.astype(float),
                  "當天成交量是平常幾倍":np.where(days20>=15,vol/(usual/days20),np.nan),
                  "近 20 日漲跌":last/back(last,20)-1,"離 60 日最高價多遠":np.where(tops>=40,last/top-1,np.nan),
                  "留下上升缺口":np.where(np.isfinite(l) & np.isfinite(back(h,1)),l>back(h,1),np.nan),"近 5 日漲跌":last/back(last,5)-1,
                  "收盤創 60 日新高":np.where(np.isfinite(c) & (known>=40),c>prior,np.nan)}
    e = pd.read_csv(Path(DATA_DIR)/"0050"/"0050_adj.csv",parse_dates=["date"]).set_index("date").reindex(pd.DatetimeIndex(days))
    etf_open = e.adj_open.where(e.adj_open>0).bfill().to_numpy()
    return dict(key=key,days=days,ids=ids,o=o,last=last,pool=pool,can_buy=can_buy,sale=sale,price=price,traits=traits,t0=d["t0"],etf=e.adj_close.ffill().to_numpy(),etf_open=etf_open,plain=plain)


def rank(v):
    """-1 for the lowest, 1 for the highest, ties share, unknown 0."""
    out,ok = np.zeros(len(v)),np.isfinite(v)
    x = v[ok]
    if len(x)>1:
        order = np.sort(x)
        out[ok] = (np.searchsorted(order,x,"left")+np.searchsorted(order,x,"right")-1)/(len(x)-1)-1
    return out


def chance(m, t):
    """Stocks that can be bought the next morning and how likely he is to buy each."""
    j = np.flatnonzero(m["pool"][t] & m["can_buy"][t+1])
    s = sum(w*rank(m["traits"][k][t,j]) for k,w in WEIGHT.items())
    p = np.exp(s)
    return j,p/p.sum()


def critical(df, p):
    """Two-sided critical value of Student's t, from the density itself."""
    x = np.linspace(0,60,600001)
    f = np.exp(math.lgamma((df+1)/2)-math.lgamma(df/2))/math.sqrt(df*math.pi)*(1+x**2/df)**(-(df+1)/2)
    area = np.r_[0,np.cumsum((f[1:]+f[:-1])/2*np.diff(x))]
    return float(np.interp(.5-p/2,area,x))


def spread(num, den, day, p=.025):
    """Ratio of sums, every calendar quarter one draw."""
    mean = num.sum()/den.sum()
    q = pd.DatetimeIndex(day).year*10+pd.DatetimeIndex(day).quarter
    parts = np.array([(num-mean*den)[q==k].sum() for k in np.unique(q)])
    n = len(parts)
    se = math.sqrt((parts**2).sum()*n/(n-1))/den.sum()
    return mean,mean-critical(n-1,p)*se,mean+critical(n-1,p)*se


def evenings(m, part, parts):
    """Every purchase whose sale lies before his first slip; one stretch of the days."""
    T,out = len(m["days"]),[]
    every = [t for t in range(m["t0"]-1,T-21) if m["days"][t+21]<FIRST]
    mine = np.array_split(every,parts)[part]
    q = {t:chance(m,t) for t in range(mine[0],min(mine[-1]+22,T-1))}
    for t in mine:
        j,p = q[t]
        end,paid = t+21,m["o"][t+1,j]
        g = m["price"][end,j]/paid-1
        row = dict(day=m["days"][t+1],own=100*(p@g),rest=100*g.mean(),etf=100*(m["etf_open"][end]/m["etf_open"][t+1]-1))
        hit = gain = stays = news = when = 0.
        under = m["last"][t+1:t+20][:,j]<paid
        for i in np.flatnonzero(under.any(axis=0)):
            k = int(np.flatnonzero(under[:,i])[0])+1
            sold = min(int(m["sale"][t+k+1,j[i]]),end)
            stay = new = 0.
            if sold<end:
                jj,pp = q[sold-1]
                key = ("basket",sold,end)
                if key not in q:
                    q[key] = after_cost(pp@(m["price"][end,jj]/m["o"][sold,jj]-1))
                stay,new = m["price"][end,j[i]]/m["o"][sold,j[i]]-1,q[key]
            hit,gain,stays,news,when = hit+p[i],gain+100*p[i]*(new-stay),stays+100*p[i]*stay,news+100*p[i]*new,when+p[i]*k
        out.append(row|dict(hit=hit,gain=gain,stay=stays,new=news,k=when))
    return pd.DataFrame(out)


def one_account(m, q, a, z, cut, rng, slots=10):
    """A single account, day by day, with a list of holdings."""
    cash,worth,hold,blocked,start,curve = 1.,1.,[],np.full(len(m["ids"]),-1),a+int(rng.integers(20)),[]
    waiting = 0.
    for d in range(a,z+1):
        cash,waiting = cash+waiting,0.
        for _ in range(min(3,slots-len(hold)) if d>=start else 0):
            target = worth/slots
            if cash<target/2:
                break
            j,p = q[d-1]
            free = blocked[j]<d
            line = np.cumsum(p[free])
            pick = int(j[free][np.searchsorted(line,rng.random()*line[-1],side="right")])
            money = min(target,cash)
            cash -= money
            hold.append(dict(j=pick,since=d,money=money,paid=m["o"][d,pick],plan=d+20))
            blocked[pick] = d+20
        keep,total = [],0.
        for x in hold:
            j = x["j"]
            if d>=x["plan"] and x["since"]<d:
                s = m["sale"][x["plan"],j]
                if s==d or s==len(m["days"]):
                    waiting += x["money"]*(1+after_cost((m["o"][d,j] if s==d else m["last"][-1,j])/x["paid"]-1))
                    continue
            total += x["money"]*(m["last"][d,j]*.999/(x["paid"]*1.001)-.006)
            if cut and m["last"][d,j]<x["paid"] and d+1<x["plan"]:
                x["plan"] = d+1
            if d>=x["since"]+20:
                blocked[j] = d+1
            keep.append(x)
        hold = keep
        worth = cash+waiting+total
        curve.append(worth)
    return curve


def yearly(curve, days, a, start, stop):
    """Return a year and the deepest fall between two dates, from a curve that begins on day a."""
    d = pd.DatetimeIndex(days[a-1:a+len(curve)])
    v = np.r_[1.,curve]
    on = np.flatnonzero((d>=start) & (d<stop))
    x = v[on[0]-1:on[-1]+1]
    years = (d[on[-1]]-d[on[0]-1]).days/365.25
    return 100*((x[-1]/x[0])**(1/years)-1),100*(x/np.maximum.accumulate(x)-1).min()


def many(case):
    key,cut,seed,count = case
    m = market(key)
    a,z = m["t0"],len(m["days"])-1
    if key==KEYS[1]:
        z = int(np.searchsorted(m["days"],FIRST))-1
    q = {t:chance(m,t) for t in range(a-1,z)}
    rng = np.random.default_rng(seed)
    curves = [one_account(m,q,a,z,cut,rng) for _ in range(count)]
    parts = [("2012–16","2012-01-01","2017-01-01")] if key==KEYS[0] else [("2017–23","2017-01-01","2024-01-01"),("2024–25","2024-01-01","2025-06-27"),("2017–25","2017-01-01","2025-06-27")]
    out = [dict(cut=cut,stretch=n,cagr=x[0],mdd=x[1],etf=e[0],etf_mdd=e[1]) for n,s,t in parts for e in [yearly(m["etf"][a:z+1]/m["etf"][a-1],m["days"],a,s,t)] for x in [yearly(c,m["days"],a,s,t) for c in curves]]
    return pd.DataFrame(out)


def days_of(case):
    m = market(case[0])
    return evenings(m,*case[1:]),(case[0],m["plain"])


def run():
    with ProcessPoolExecutor(6) as pool:
        first = [pool.submit(days_of,k) for k in ((KEYS[0],0,1),(KEYS[1],0,2),(KEYS[1],1,2))]
        second = [pool.submit(many,(k,cut,900+i,75)) for i,(k,cut) in enumerate([(k,c) for k in KEYS for c in (False,True)]*2)]
        parts = [f.result() for f in first]
        books = pd.concat([f.result() for f in second])
    d = pd.concat([a for a,_ in parts]).sort_values("day").reset_index(drop=True)
    r = lambda name: pd.read_csv(OUT/(name+".csv"),encoding="utf-8-sig")
    rows = []
    # Stocks standing exactly on their 20-day average share a rank only up to rounding (35 stock-evenings), worth at most .0007 points on one evening.
    tie = .001
    def check(what, theirs, mine, close=1e-6):
        rows.append(dict(what=what,program=theirs,audit=mine,same=bool(abs(theirs-mine)<=close)))
    a = r("daily")[lambda v: v.way=="main"].sort_values("day").reset_index(drop=True)
    check("檢驗期交易日數",len(a),len(d))
    check("日期不同的天數",0,int((pd.to_datetime(a.day)!=d.day).sum()))
    for k,label in (("own","他會買的"),("rest","全部候選股"),("etf","0050")):
        check(f"每天的{label}報酬，最大差異",0,float((a[k]-d[k]).abs().max()),tie)
    b = r("switch_days")[lambda v: v.how=="under"].sort_values("day").reset_index(drop=True)
    for k,label in (("hit","跌破機率"),("gain","換股減續抱"),("stay","續抱"),("new","換股"),("k","第幾天")):
        check(f"每天的{label}，最大差異",0,float((b[k]-d[k]).abs().max()),tie)
    era = np.select([d.day<np.datetime64("2017-01-01"),d.day<np.datetime64("2024-01-01")],["2012–16","2017–23"],"2024–25")
    one,two = r("taste")[lambda v: v.way=="main"].set_index("period"),r("switch")[lambda v: v.how=="under"].set_index("period")
    for p in ("全部","2012–16","2017–23","2024–25"):
        on = np.ones(len(d),bool) if p=="全部" else era==p
        x = d[on]
        for t,q,num,den in ((one,"問題 1",(x.own-x.rest).to_numpy(),np.ones(len(x))),(two,"問題 2",x.gain.to_numpy(),x.hit.to_numpy())):
            for k,v in zip(("value","low","high"),spread(num,den,x.day)):
                check(f"{q} {p} {dict(value='平均',low='下緣',high='上緣')[k]}",float(t.loc[p,k]),v,1e-4)
        check(f"問題 1 {p} 扣成本後",float(one.loc[p,"own_net"]),100*after_cost(x.own.mean()/100))
        check(f"問題 2 {p} 跌破的比例",float(two.loc[p,"share"]),100*x.hit.mean())
    t = r("accounts_summary")
    for (cut,p),g in books.groupby(["cut","stretch"],sort=False):
        s = t[(t.who=="taste") & (t.way==("cut" if cut else "hold")) & (t.setting=="main") & (t.stretch==p)].iloc[0]
        label = f"帳戶 {'跌破就賣' if cut else '抱滿 20 日'} {p}"
        noise = 4*1.2533*g.cagr.std()/math.sqrt(len(g))
        check(f"{label} 年化中位數（{len(g)} 個另外抽的帳戶，容許 {noise:.1f} 點）",s.cagr,g.cagr.median(),noise)
        check(f"{label} 最大回檔中位數",s.mdd,g.mdd.median(),4*1.2533*g.mdd.std()/math.sqrt(len(g)))
        check(f"{label} 0050 年化",s.etf_cagr,g.etf.iloc[0],1e-6)
        check(f"{label} 0050 最大回檔",s.etf_mdd,g.etf_mdd.iloc[0],1e-6)
    out = pd.DataFrame(rows)
    out.to_csv(OUT/"audit.csv",index=False,encoding="utf-8-sig",float_format="%.8f")
    print("two-year revenue highs written again on",dict(n for _,n in parts),"days")
    return out


if __name__=="__main__":
    out = run()
    print(out.round(4).to_string(index=False))
    print("same",int(out.same.sum()),"of",len(out))
