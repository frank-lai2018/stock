"""Round 49. The stocks 強哥 told his members to buy, on the day he told them: which days, which stocks, and what followed.
Questions and gates were fixed first in research/lin_round49/design.md. Offline: hand-checked slips and price snapshots."""
from types import SimpleNamespace
import argparse
import numpy as np
import pandas as pd
import research_lin_round38 as s
import research_lin_round39 as r39

OUT, CACHE = s.ROOT/"research"/"lin_round49", s.ROOT/".local"/"lin_round49"
CUT = pd.Timestamp("2026-10-01")                                            # streams from here on were read before the design
SAME, AROUND, NEAR = 5, 10, 100                                             # days of one purchase, days around it, stocks of like turnover
HOLD, SPANS, GAP = 20, (5,10,20,40,60), 20
CHIPS = ("foreign5","trust5","margin20","foreign_own","etfs","ai")          # already a day old in round 39, or fixed
MORE = dict(r1=("前 1 日漲跌","",0),r5=("前 5 日漲跌","",0),r20=("前 20 日漲跌","",0),top60=("離 60 日最高價多遠","",0))
TRAITS = {k:v for k,v in {**r39.SAID,**MORE}.items() if k!="again"}
MARKET = dict(low="當天最低點，比前一天收盤",close="當天收盤漲跌",before5="前 5 日漲跌",season="前一天收盤離 60 日均線")
SWING, BACK, TOUCH = 5, 250, .01                                            # a turning point, how far back, and how close counts


def save(df, name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT/(name+".csv"),dtype={"stock":str},encoding="utf-8-sig",**q)


# ---------- the purchases ----------

def purchases(slips, m):
    """Dated purchases in order; the same stock again within a few trading days belongs to the first one."""
    x = slips[slips.act.isin(["buy","add"]) & slips.day.isin(m.days) & slips.stock.isin(m.ids)].sort_values(["day","stock"],kind="stable")
    x = x.assign(t=m.days.get_indexer(x.day),j=m.ids.get_indexer(x.stock))
    last,keep = {},[]
    for r in x.itertuples():
        keep.append(r.t-last.get(r.stock,-99)>SAME)
        if keep[-1]:
            last[r.stock] = r.t
    x = x[keep].reset_index(drop=True)
    return x.assign(month=x.day.dt.strftime("%Y-%m"),part=np.where(x.shown<CUT,"9 月以前","10 月以後"))


# ---------- 1. which days ----------

def market_days(x, index):
    """The market on every day he bought, ranked among the ten trading days before and after: 0 weakest, 100 strongest."""
    c = index.close
    a = pd.DataFrame(dict(low=index.low/c.shift()-1,close=c/c.shift()-1,before5=c.shift()/c.shift(6)-1,season=(c/c.rolling(60).mean()-1).shift()))
    rows = []
    for day,g in x.groupby("day"):
        if day not in a.index:
            continue
        i = a.index.get_loc(day)
        near = a.iloc[max(0,i-AROUND):i+AROUND+1].drop(day)
        rows.append(dict(day=day,month=day.strftime("%Y-%m"),part=g.part.iloc[0],stocks=" ".join(g.stock),others=len(near),
                         **{k:100*a[k].iloc[i] for k in a},**{"place_"+k:100*((near[k]<a[k].iloc[i]).mean()+.5*(near[k]==a[k].iloc[i]).mean()) for k in a}))
    return pd.DataFrame(rows)


def by_month(v, month):
    """Mean and 95% range, all events of one month counting as one draw."""
    mean,se,low,high = s.interval(v,month) if len(v) else [np.nan]*4
    return dict(mean=mean,se=se,low=low,high=high,n=len(v),months=pd.Series(month).nunique())


def market_summary(d):
    rows = []
    for k,label in MARKET.items():
        for part in ("全部","9 月以前","10 月以後"):
            x = d if part=="全部" else d[d.part==part]
            rows.append(dict(key=k,label=label,part=part,value=x[k].median(),**by_month(x["place_"+k],x.month)))
    return pd.DataFrame(rows)


# ---------- 2. which stocks ----------

def known(m, f):
    """Every trait as it was known before the open: row t holds prices up to the day before and chips published the evening before."""
    old = r39.CACHE
    r39.CACHE = CACHE
    try:
        t = r39.describe([],m,f)
    finally:
        r39.CACHE = old
    raw = pd.read_csv(s.CACHE/"prices.csv",usecols=["stock_id","trade_date","adj_high"],dtype={"stock_id":str},parse_dates=["trade_date"])
    raw = raw[raw.adj_high.gt(0) & raw.stock_id.isin(m.ids)].assign(j=lambda q: m.ids.get_indexer(q.stock_id))
    top = pd.DataFrame(r39.daily(m,raw,"adj_high")).rolling(60,min_periods=40).max().to_numpy()
    last = m.last
    t |= dict(r1=m.day,r5=last/r39.later(last,5)-1,r20=f.r20,top60=last/top-1)
    return {k:t[k] if k in CHIPS else r39.later(t[k]) for k in TRAITS}


def pools(x, m, f):
    """All stocks of the same side he could have bought that morning, and the hundred of nearest turnover."""
    side,rows = m.group=="非電子",[]
    for r in x.itertuples():
        t = r.t-1
        if t<0 or not f.ready[t,r.j]:
            rows.append(((),()))
            continue
        ok = f.ready[t] & (side==side[r.j]) & ~np.isin(np.arange(len(m.ids)),x.j[x.t==r.t])
        every = np.flatnonzero(ok)
        far = np.abs(np.log(f.amt20[t,every]/f.amt20[t,r.j]))
        rows.append((tuple(every),tuple(every[np.argsort(far,kind="stable")[:NEAR]])))
    return x.assign(others=[a for a,_ in rows],near=[b for _,b in rows],size=[len(a) for a,_ in rows])


def places(x, traits, pool):
    y = [SimpleNamespace(t=r.t,j=r.j,others=getattr(r,pool)) for r in x.itertuples()]
    return pd.DataFrame({k:[r39.place(a,r) for r in y] for k,a in traits.items()},index=x.index)


def stock_summary(x, traits):
    """Rank of his purchases among all stocks and among those of like turnover; both halves have to agree."""
    x = x[x["size"]>=r39.LEAST]
    every,near = places(x,traits,"others"),places(x,traits,"near")
    cut = x.day.iloc[len(x)//2]
    rows = []
    for k,(label,said,claim) in TRAITS.items():
        v,on = every[k],every[k].notna()
        a = by_month(v[on],x.month[on])
        b = by_month(near[k][near[k].notna()],x.month[near[k].notna()])
        y = [SimpleNamespace(t=r.t,j=r.j,others=r.others) for r in x.itertuples()]
        own,rest = r39.usual(pd.DataFrame([vars(q) for q in y]),traits[k],k in r39.AVERAGED)
        rows.append(dict(key=k,label=label,said=said,claim=claim,own=own,rest=rest,place=a["mean"],low=a["low"],high=a["high"],events=a["n"],
                         p=r39.tail((a["mean"]-50)/a["se"],a["months"]-1),early=v[on & (x.day<cut)].mean(),late=v[on & (x.day>=cut)].mean(),
                         near=b["mean"],near_low=b["low"],near_high=b["high"],near_p=r39.tail((b["mean"]-50)/b["se"],b["months"]-1)))
    d = pd.DataFrame(rows)
    side = np.sign(d.place-50)
    d["found"] = r39.discoveries(d.p) & (np.sign(d.early-50)==side) & (np.sign(d.late-50)==side)
    d["beyond"] = d.found & r39.discoveries(d.near_p) & (np.sign(d.near-50)==side)
    return d,every.join(near.add_prefix("near_"))


# ---------- 3. what followed ----------

def banned(x, m, t):
    """Stocks he told members to buy within twenty trading days are never used as look-alikes."""
    return m.ids.isin(x.stock[(x.t-t).abs()<=GAP])


def viewer(x, m, f):
    """Bought at the open after the slip was first shown, with five look-alikes of that evening."""
    rows = []
    for r in x.itertuples():
        t = m.days.searchsorted(r.shown,side="right")-1
        q = dict(stock=r.stock,name=r.name,bought=r.day,day=r.shown,part=r.part,t=t,j=r.j,peers=())
        if t+1>=len(m.days):
            q["status"] = "no next day"
        elif not f.ready[t,r.j]:
            q["status"] = "too new or thin"
        elif not m.buyable[t+1,r.j]:
            q["status"] = "cannot buy"
        else:
            q["peers"] = tuple(s.look_alikes(m,f,t,r.j,banned(x,m,t)))
            q["status"] = "ok" if len(q["peers"])>=s.LEAST else "few look-alikes"
        rows.append(q)
    return pd.DataFrame(rows)


def member(x, m, f, h):
    """Bought at the close of the day he said so; look-alikes chosen with what was known the day before."""
    rows = []
    for r in x.itertuples():
        t = r.t-1
        if t<0 or r.t+h>=len(m.days) or not f.ready[t,r.j] or not np.isfinite(m.c[r.t,r.j]):
            continue
        peers = s.look_alikes(m,f,t,r.j,banned(x,m,r.t))
        peers = peers[np.isfinite(m.c[r.t,peers])]
        if len(peers)<s.LEAST:
            continue
        gross = lambda j: 100*(m.last[r.t+h,j]/m.c[r.t,j]-1)
        rows.append(dict(stock=r.stock,name=r.name,day=r.day,month=r.month,part=r.part,gross=gross(r.j),peer=gross(peers).mean(),
                         etf=gross(m.etf),same_day=100*(m.c[r.t,r.j]/m.last[t,r.j]-1),same_day_peer=(100*(m.c[r.t,peers]/m.last[t,peers]-1)).mean()))
    return pd.DataFrame(rows).assign(gap=lambda q: q.gross-q.peer)


def follow_up(x, m, f):
    """Gap to the look-alikes after every holding period, both ways of buying."""
    e,rows = viewer(x,m,f),[]
    for h in SPANS:
        for way,y in (("觀眾跟得到的",s.outcomes(e,m,h)),("會員買的",member(x,m,f,h))):
            for part in ("全部","9 月以前","10 月以後"):
                z = y if part=="全部" else y[y.part==part]
                if len(z):
                    a = by_month(z.gap,z.month)
                    rows.append(dict(way=way,days=h,part=part,events=len(z),own=z.gross.mean(),peer=z.peer.mean(),etf=z.etf.mean(),gap=a["mean"],
                                     low=a["low"],high=a["high"],median=z.gap.median(),better=100*(z.gap>0).mean(),won=100*(z.gross>0).mean()))
    return e,pd.DataFrame(rows)


def shown_gain(x, m, raw):
    """How far each purchase stood when the slip was first shown: from the price he wrote, else from the middle of that day."""
    rows = []
    for r in x.itertuples():
        i = m.days.searchsorted(r.shown,side="right")-1
        b = raw.loc[(r.stock,r.day)]
        paid = r.price if np.isfinite(r.price) else (b.high+b.low)/2
        rows.append(100*(m.last[i,r.j]/(paid*b.adj_close/b.close)-1))
    return np.array(rows)


# ---------- 4. his necklines ----------

def turning(high, low, n=SWING):
    """Highs and lows that no day within n days on either side goes beyond."""
    out = []
    for k in range(n,len(high)):
        a,z = k-n,min(len(high),k+n+1)
        if high[k]>=np.max(high[a:z]):
            out.append(high[k])
        if low[k]<=np.min(low[a:z]):
            out.append(low[k])
    return np.array(out)


def necklines(labels, raw, draws=400, seed=49):
    """Distance from each neckline he labelled to the nearest turning point, against random levels as far from the price.
    Labels used to find this definition carry found=1 and never count as evidence for it, nor do labels first shown from October on.
    A label read from a chart adjusted for dividends and rights (adjusted=1) is compared with prices adjusted to the last day of that chart."""
    rng,rows = np.random.default_rng(seed),[]
    for r in labels.itertuples():
        b = raw.loc[r.stock]
        b = b[b.index<=r.upto].iloc[-BACK:]
        k = b.adj_close/b.close
        k = k/k.iloc[-1] if r.adjusted else 1
        v,now = turning((b.high*k).to_numpy(),(b.low*k).to_numpy()),b.close.iloc[-1]
        wide = abs(np.log(r.level/now))+.1
        luck = now*np.exp(rng.uniform(-wide,wide,draws))
        rows.append(dict(stock=r.stock,level=r.level,upto=r.upto,shown=r.shown,part="找規律用" if r.found else "驗證用" if r.shown<CUT else "10 月以後",close=now,nearest=v[np.abs(v/r.level-1).argmin()],
                         miss=100*np.abs(v/r.level-1).min(),luck=100*(np.abs(v[None,:]/luck[:,None]-1).min(axis=1)<=TOUCH).mean()))
    return pd.DataFrame(rows).assign(hit=lambda q: q.miss.round(9)<=100*TOUCH)           # 297 against 300 is one percent, not a hair more


# ---------- everything ----------

def verdict(days, stocks, after, necks):
    low = days[days.key=="low"].set_index("part")
    a = after[(after.way=="觀眾跟得到的") & (after.days==HOLD) & (after.part=="全部")].iloc[0]
    n = necks[necks.part=="驗證用"]
    return pd.DataFrame([("days","專挑大盤下跌的日子買",low.loc["全部","mean"],low.loc["全部","high"]<50 and (low.drop("全部")["mean"]<50).all()),
                         ("stocks","有明顯的挑股條件",stocks.beyond.sum(),stocks.beyond.any()),
                         ("after","照扣訊單買有優勢",a.gap,a.low>0),
                         ("necklines","頸線可以寫成程式",100*n.hit.mean(),n.hit.mean()>=.6 and 100*n.hit.mean()>=2*n.luck.mean())],
                        columns=["key","question","value","passed"])


def setup():
    m = s.market()
    return m,s.traits(m)


def raw_prices(stocks):
    cols = ["stock_id","trade_date","high","low","close","adj_close"]
    x = pd.concat([pd.read_csv(p,usecols=cols,dtype={"stock_id":str},parse_dates=["trade_date"]) for p in (CACHE/"prices_before.csv",s.CACHE/"prices.csv")])
    x = x[x.stock_id.isin(stocks) & x[cols[2:]].gt(0).all(axis=1)]
    return x.drop_duplicates(["stock_id","trade_date"],keep="last").set_index(["stock_id","trade_date"]).sort_index()


def run():
    m,f = setup()
    slips = read("slips",parse_dates=["day","shown"])
    labels = read("necklines",parse_dates=["upto","shown"])
    index = pd.read_csv(OUT/"taiex.csv",parse_dates=["day"],encoding="utf-8-sig").set_index("day")
    raw = raw_prices(set(slips.stock) | set(labels.stock))
    x = pools(purchases(slips,m),m,f)
    d = market_days(x,index)
    save(d,"days")
    a = market_summary(d)
    save(a,"days_summary")
    b,p = stock_summary(x,known(m,f))
    save(b,"stocks_summary")
    e,c = follow_up(x,m,f)
    save(c,"after")
    x["gain"] = shown_gain(x,m,raw)
    save(x.drop(columns=["others","near","t","j"]).join(p.add_prefix("place_")),"purchases")
    long = [s.outcomes(e,m,h).set_index(["stock","bought"])[["gross","peer","etf","gap"]].add_suffix(f"_{h}") for h in SPANS]
    save(e.drop(columns=["t","j","peers"]).join(pd.concat(long,axis=1),on=["stock","bought"]),"viewer")
    save(pd.concat([member(x,m,f,h).assign(days=h) for h in SPANS]),"member")
    n = necklines(labels,raw)
    save(n,"necklines_checked")
    v = verdict(a,b,c,n)
    save(v,"verdict")
    return a,b,c,n,v


if __name__=="__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check",action="store_true",help="list the purchases only, nothing about what followed")
    if ap.parse_args().check:
        m,f = setup()
        x = pools(purchases(read("slips",parse_dates=["day","shown"]),m),m,f)
        print(len(x),"purchases,",x.stock.nunique(),"stocks,",x.day.nunique(),"days;",x.part.value_counts().to_dict(),"; pool",x["size"].median())
    else:
        for t in run():
            print(t.round(2).to_string(index=False),"\n")
