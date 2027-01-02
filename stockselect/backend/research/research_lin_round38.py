"""Round 38. Did the stocks 強哥 named in his stream titles beat look-alikes he did not name?
Events, controls and gates were fixed first in research/lin_round38/design.md."""
import sys as _sys; from pathlib import Path as _Path; [_sys.path.insert(0, _p) for _p in (str(_Path(__file__).resolve().parents[1]), str(_Path(__file__).resolve().parent)) if _p not in _sys.path]
from datetime import datetime, time
from pathlib import Path
from types import SimpleNamespace
import argparse
import os
import re
import numpy as np
import pandas as pd
from app.services.lin import lin_stream_replay, lin_streams
from app.strategies.decision_center import ROUND_TRIP_COST
from app.strategies.execution import SLIPPAGE
from research_lin_ai import TECH_INDUSTRIES

ROOT = Path(__file__).resolve().parents[1]
OUT, CACHE = ROOT/"research"/"lin_round38", ROOT/".local"/"lin_round38"
GAP = 20                        # newly named: absent from the 20 streams before
PEERS, LEAST = 5, 3             # look-alikes per named stock, and the fewest accepted
HOLD, SPANS = 20, (5,10,20,40,60)
FLOOR, SEEN = 20e6, 55          # 20-day average turnover, bars needed in the last 60 days
HOT = .09                       # a day this strong counts as limit-up; such stocks are only compared with each other
TRAITS = ("r1","r20","vol60","amt20")
DRAWS, SEED = 10_000, 38
HALVES = (("2025-下","2025-07-01"),("2026-上","2026-01-01"),("2026-下","2026-07-01"))
T975 = dict(zip(range(1,31),(12.706,4.303,3.182,2.776,2.571,2.447,2.365,2.306,2.262,2.228,2.201,2.179,2.160,2.145,2.131,2.120,
                             2.110,2.101,2.093,2.086,2.080,2.074,2.069,2.064,2.060,2.056,2.052,2.048,2.045,2.042)))
ALIASES = {"世界先進":"5347","騰輝":"6672","定穎":"3715","昇陽半":"8028","中華資":"7765","麗台":"2465","台績電":"2330",
           "大銀微":"4576","聯均":"3450","精誠科":"6191","達興材":"5234","京元電":"2449","立積電":"6770","華星光光":"4979",
           "十詮":"4967","竹陞科":"6739","富士達":"6805","巨友科":"8227","智源":"3035","一銓":"2486","再度命中群創":"3481"}
# Both streams mean 東捷資訊: a 6697 card on 12/15, "2468 ... 6697" spoken at 23:22 on 11/16.
EPISODES = {("zFIHwoGrQM8","東捷"):"6697",("k2d8q2Evv4A","東捷"):"6697"}
NOISE = {"AI","再度命中"}


def save(df, name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT/(name+".csv"),dtype={"stock":str},encoding="utf-8-sig",**q)


# ---------- titles ----------

def parse(title):
    """(date, hashtags) of one stream title."""
    day = re.search(r"(20\d\d)/(\d{1,2})/(\d{1,2})",title)
    tags = [t for t in re.findall(r"[#＃]\s*([^\s#＃]+)",title) if t not in NOISE]
    return pd.Timestamp(*map(int,day.groups())),list(dict.fromkeys(tags))


def codes(video, tags, names):
    """Stock codes behind the hashtags; anything unknown is returned as well, never guessed."""
    found,unknown = [],[]
    for t in tags:
        sid = EPISODES.get((video,t)) or ALIASES.get(t) or names.get(re.sub(r"-?(KY|ky)$","",t).rstrip("*"))
        (found if sid else unknown).append(sid or t)
    return list(dict.fromkeys(found)),unknown


def streams(names):
    """All streams in broadcast order with the codes named in each title."""
    raw,rows = pd.read_csv(OUT/"titles.csv",dtype=str,encoding="utf-8-sig"),[]
    for q in raw.itertuples():
        day,tags = parse(q.title)
        found,unknown = codes(q.video,tags,names)
        rows.append(SimpleNamespace(video=q.video,day=day,stocks=found,unknown=unknown))
    return sorted(rows,key=lambda s: s.day)


def newly_named(shows, gap=GAP):
    """(stream number, stock, first ever?) whenever a stock was absent from the previous gap streams."""
    last,rows = {},[]
    for i,s in enumerate(shows):
        for sid in s.stocks:
            if i>=gap and i-last.get(sid,-10**9)>gap:
                rows.append((i,sid,sid not in last))
            last[sid] = i
    return rows


# ---------- prices ----------

def fetch(env_file=None):
    """Read-only price snapshot. Adjusted prices move with later dividends, so a new copy will differ slightly."""
    from app import db
    if env_file:
        from dotenv import dotenv_values
        db.DATABASE_URL = dotenv_values(env_file).get("DATABASE_URL") or db.DATABASE_URL
    CACHE.mkdir(parents=True,exist_ok=True)
    for name,sql in dict(
            stocks="SELECT stock_id,name,market,industry,list_date FROM stock WHERE security_type='stock' ORDER BY stock_id",
            calendar="SELECT trade_date FROM market_index WHERE index_id='TWSE' AND trade_date>='2024-12-01' ORDER BY trade_date",
            prices="""SELECT p.stock_id,p.trade_date,p.open,p.high,p.low,p.close,p.adj_open,p.adj_high,p.adj_low,p.adj_close,p.volume,p.amount
                      FROM price_daily p JOIN stock s USING(stock_id) WHERE (s.security_type='stock' OR p.stock_id='0050')
                      AND p.trade_date>='2024-12-01' ORDER BY p.stock_id,p.trade_date""").items():
        part = CACHE/(name+".part")
        with db._cursor() as cur,part.open("wb") as h:
            cur.copy_expert(f"COPY ({sql}) TO STDOUT WITH CSV HEADER",h)
        os.replace(part,CACHE/(name+".csv"))
    (CACHE/"arrays.npz").unlink(missing_ok=True)


def market():
    """Daily arrays (days, stocks) of the frozen snapshot; bars without a trade are missing."""
    path = CACHE/"arrays.npz"
    info = pd.read_csv(CACHE/"stocks.csv",dtype=str).set_index("stock_id")
    if not path.exists():
        days = pd.DatetimeIndex(pd.read_csv(CACHE/"calendar.csv",parse_dates=["trade_date"]).trade_date)
        raw = pd.read_csv(CACHE/"prices.csv",dtype={"stock_id":str},parse_dates=["trade_date"])
        cols = ["open","high","low","close","adj_open","adj_high","adj_low","adj_close","volume","amount"]
        raw = raw[raw[cols].gt(0).all(axis=1) & raw.trade_date.isin(days)]
        ids = pd.Index(sorted(raw.stock_id.unique()))
        i,j = days.get_indexer(raw.trade_date),ids.get_indexer(raw.stock_id)
        grid = {}
        for c in ("high","low","adj_open","adj_close","amount"):
            grid[c] = np.full((len(days),len(ids)),np.nan)
            grid[c][i,j] = raw[c].to_numpy()
        np.savez(path,days=days.to_numpy(),ids=ids.to_numpy(str),**grid)
    z = np.load(path)
    return prepare(pd.DatetimeIndex(z["days"]),pd.Index(z["ids"].astype(str)),z,info.name,info.industry)


def prepare(days, ids, z, name, industry):
    """Everything the test needs from the raw daily arrays (days, stocks)."""
    m = SimpleNamespace(days=days,ids=ids,o=z["adj_open"],c=z["adj_close"],amount=z["amount"])
    m.last = pd.DataFrame(m.c).ffill().to_numpy()                          # last known close
    before = np.vstack([np.full(m.c.shape[1],np.nan),m.last[:-1]])
    m.day = m.last/before-1
    flat = z["high"]-z["low"]<=1e-4
    m.buyable = np.isfinite(m.o) & ~(flat & (m.c/before-1>=.095))           # one-price limit-up cannot be bought
    m.easy = m.buyable & ~(m.o/before-1>=.095)                             # stricter: no buy when it opens at the limit
    m.exit = pd.DataFrame(m.o).bfill(limit=10).fillna(pd.DataFrame(m.last)).to_numpy()   # first open on or after the day
    m.name = name.reindex(m.ids)
    ind = industry.reindex(m.ids)
    m.group = np.where(ind.isin(TECH_INDUSTRIES),ind,"非電子")
    m.etf = m.ids.get_loc("0050")
    m.stock = np.arange(len(m.ids))!=m.etf
    return m


def traits(m):
    """What the matching sees at each close: day and 20-day return, 60-day volatility, 20-day average turnover."""
    day,amount = pd.DataFrame(m.day),pd.DataFrame(m.amount).fillna(0)
    f = dict(r1=m.day,r20=m.last/np.vstack([np.full((20,m.c.shape[1]),np.nan),m.last[:-20]])-1,
             vol60=day.rolling(60).std().to_numpy(),amt20=amount.rolling(20).mean().to_numpy())
    bars = pd.DataFrame(np.isfinite(m.c)).rolling(60).sum().to_numpy()
    ready = np.isfinite(m.c) & (bars>=SEEN) & (f["amt20"]>=FLOOR) & m.stock & np.isfinite(np.stack(list(f.values()))).all(axis=0)
    x = np.stack([f["r1"],f["r20"],np.log(f["vol60"]),np.log(np.maximum(f["amt20"],1))],axis=2)
    x = np.where(ready[:,:,None],x,np.nan)
    f["top60"] = m.last/pd.DataFrame(m.c).rolling(60,min_periods=1).max().to_numpy()-1
    f["high"] = f["top60"]>-1e-9
    return SimpleNamespace(ready=ready,x=x,z=x/np.nanstd(x,axis=1,keepdims=True),hot=m.day>=HOT,**f)      # in units of that day's spread


def look_alikes(m, f, t, j, banned, count=PEERS, fill="buyable", pool="tech"):
    """The nearest unnamed stocks on the same day, nearest first. Limit-up stocks only meet limit-up stocks."""
    side = m.group if pool=="industry" else m.group=="非電子"
    ok = f.ready[t] & getattr(m,fill)[t+1] & (side==side[j]) & (f.hot[t]==f.hot[t,j]) & ~banned
    ok[j] = False
    near = np.flatnonzero(ok)
    far = ((f.z[t,near]-f.z[t,j])**2).sum(axis=1)
    return near[np.argsort(far,kind="stable")[:count]]


def events(shows, m, f, gap=GAP, fill="buyable", count=PEERS, pool="tech"):
    """One row per newly named stock with its look-alikes; prices after the signal day are not used except whether
    the next open can be bought at all."""
    rows = []
    for i,sid,first in newly_named(shows,gap):
        day = shows[i].day
        t = m.days.searchsorted(day,side="right")-1                        # last trading day up to the stream
        j = m.ids.get_loc(sid) if sid in m.ids else -1
        q = dict(stream=i,video=shows[i].video,day=day,t=t,stock=sid,name=m.name.get(sid),first=first,j=j,peers=())
        if t+1>=len(m.days):
            q["status"] = "no next day"
        elif j<0 or not f.ready[t,j]:
            q["status"] = "too new or thin"
        elif not getattr(m,fill)[t+1,j]:
            q["status"] = "cannot buy"
        else:
            named = {s for k in range(max(0,i-gap),i+1) for s in shows[k].stocks}
            q["peers"] = tuple(look_alikes(m,f,t,j,m.ids.isin(named),count,fill,pool))
            q["status"] = "ok" if len(q["peers"])>=LEAST else "few look-alikes"
        rows.append(q)
    return pd.DataFrame(rows)


def balance(e, m, f):
    """Named stocks against their look-alikes on the day, before anything that happens later."""
    x,rows = e[e.status=="ok"],[]
    for k in (*TRAITS,"top60","high","hot"):
        a = getattr(f,k).astype(float)
        mine = a[x.t,x.j]
        other = np.array([a[t,list(p)].mean() for t,p in zip(x.t,x.peers)])
        usual = np.array([a[t,f.ready[t]].mean() for t in x.t])
        log = np.log if k in ("vol60","amt20") else (lambda v: v)
        gap = log(mine)-np.array([log(a[t,list(p)]).mean() for t,p in zip(x.t,x.peers)])
        mid = np.mean if k in ("high","hot") else np.median
        rows.append(dict(trait=k,named=mid(mine),peers=mid(other),market=mid(usual),gap_sd=gap.mean()/log(mine).std()))
    return pd.DataFrame(rows)


# ---------- after the signal ----------

def ahead(m, t, j, h):
    """Gross return from the open after day t to the open h days later."""
    return m.exit[np.add(t,1+h),j]/m.o[np.add(t,1),j]-1


def net(gross):
    return (1+gross)*(1-SLIPPAGE)/(1+SLIPPAGE)-1-ROUND_TRIP_COST


def outcomes(e, m, h):
    """Percent returns of every event with a full window: named stock, its look-alikes and 0050."""
    x = e[(e.status=="ok") & (e.t+1+h<len(m.days))].copy()
    own = ahead(m,x.t.to_numpy(),x.j.to_numpy(),h)
    x["gross"],x["net"] = 100*own,100*net(own)
    x["peer"] = [100*ahead(m,t,np.array(p),h).mean() for t,p in zip(x.t,x.peers)]
    x["etf"] = 100*ahead(m,x.t.to_numpy(),m.etf,h)
    x["gap"] = x.gross-x.peer
    x["month"] = x.day.dt.strftime("%Y-%m")
    x["half"] = np.select([x.day>=pd.Timestamp(a) for _,a in HALVES[::-1]],[n for n,_ in HALVES[::-1]],"before")
    return x


def interval(v, month):
    """Mean with a 95% range that treats all events of one calendar month as a single draw."""
    v = np.asarray(v,float)
    groups = pd.Series(v-v.mean()).groupby(np.asarray(month)).sum()
    n = len(groups)
    if n<3:
        return v.mean(),np.nan,np.nan,np.nan
    se = np.sqrt((groups**2).sum()*n/(n-1))/len(v)
    return v.mean(),se,v.mean()-T975[n-1]*se,v.mean()+T975[n-1]*se


def chance(x, m, h, draws=DRAWS, seed=SEED):
    """How often a random member of each group (named stock and look-alikes) does at least as well as the named one."""
    rng,total = np.random.default_rng(seed),np.zeros(draws)
    for t,j,p in zip(x.t,x.j,x.peers):
        v = 100*ahead(m,t,np.array((j,*p)),h)
        pick = rng.integers(0,len(v),draws)
        total += v[pick]-(v.sum()-v[pick])/(len(v)-1)
    total /= len(x)
    return total,(1+(total>=x.gap.mean()-1e-9).sum())/(1+draws)


def drop_best(x, count=5):
    """Mean gap without the stocks that contributed most to it."""
    best = x.groupby("stock").gap.sum().sort_values(ascending=False).index[:count]
    return x[~x.stock.isin(best)].gap.mean(),list(best)


def adjusted(x, m, f, h):
    """Gap left after removing what the remaining trait differences would explain, fitted on the look-alikes only."""
    traits_,ys = [],[]
    for t,p in zip(x.t,x.peers):
        p = np.array(p)
        v,z = 100*ahead(m,t,p,h),f.z[t,p]
        traits_.append(z-z.mean(axis=0))
        ys.append(v-v.mean())
    slope = np.linalg.lstsq(np.vstack(traits_),np.concatenate(ys),rcond=None)[0]
    diff = np.array([f.z[t,j]-f.z[t,list(p)].mean(axis=0) for t,j,p in zip(x.t,x.j,x.peers)])
    return x.gap.to_numpy()-diff@slope


def calendar_time(x, m, h):
    """Daily difference between holding every live named stock and every live look-alike group, equal weights."""
    T = len(m.days)
    named,peer,live = np.zeros(T),np.zeros(T),np.zeros(T)
    def daily(t, j):
        price = np.vstack([m.o[t+1,j],m.last[t+1:t+h+1,j],m.exit[t+1+h,j]])
        return price[1:]/price[:-1]-1
    for t,j,p in zip(x.t,x.j,x.peers):
        span = slice(t+1,t+h+2)
        named[span] += daily(t,np.array([j]))[:,0]
        peer[span] += daily(t,np.array(p)).mean(axis=1)
        live[span] += 1
    on = live>0
    d = 100*(named[on]-peer[on])/live[on]
    return d.mean()*h,d.std(ddof=1)/np.sqrt(len(d))*h,int(on.sum())


def paths(e, m, before=20, after=60):
    """Average price path around the naming, with the first price a follower can pay as 100."""
    x = e[(e.status=="ok") & (e.t+1+after<len(m.days))]
    k = np.arange(-before,after+1)
    def one(t, j):
        return 100*m.last[t+k][:,j]/m.o[t+1,j]
    named = np.array([one(t,j) for t,j in zip(x.t,x.j)])
    peer = np.array([one(t,np.array(p)).mean(axis=1) for t,p in zip(x.t,x.peers)])
    etf = np.array([one(t,m.etf) for t in x.t])
    return pd.DataFrame(dict(day=k,named=named.mean(axis=0),peer=peer.mean(axis=0),etf=etf.mean(axis=0),events=len(x)))


# ---------- following every title ----------

def follow(shows, m, fees=True):
    """Hold all stocks of the latest title in equal weights from the next open; returns daily values and the turnover."""
    T,value,weight,held = len(m.days),1.,np.zeros(0),np.zeros(0,int)
    curve,turn = np.full(T,np.nan),0.
    starts = [m.days.searchsorted(s.day,side="right") for s in shows]
    for n,(s,a) in enumerate(zip(shows,starts)):
        if a>=T:
            break
        end = next((b for b in starts[n+1:] if b>a),T)
        if n+1<len(starts) and starts[n+1]==a:
            continue                                                       # a later title replaces this one before the open
        want = m.ids.get_indexer(s.stocks)
        want = np.array([j for j in want if j>=0 and (m.buyable[a,j] or j in held)],int)
        if not len(want):
            continue
        old,new = dict(zip(held,weight)),{j:1/len(want) for j in want}
        moves = np.array([new.get(j,0)-old.get(j,0) for j in {*old,*new}])
        if fees:
            value *= 1-SLIPPAGE*np.abs(moves).sum()-ROUND_TRIP_COST*-moves[moves<0].sum()
        turn += np.abs(moves).sum()/2
        base = m.exit[a,want]
        curve[a:end] = value*(m.last[a:end][:,want]/base).mean(axis=1)
        if end<T:
            grown = m.exit[end,want]/base/len(want)
            value,held,weight = value*grown.sum(),want,grown/grown.sum()
    return curve,turn


def summary(curve, days):
    """Total, yearly return and deepest fall in percent for one curve that starts at 1."""
    on = np.flatnonzero(np.isfinite(curve))
    v = np.r_[1.,curve[on]]
    years = (days[on[-1]]-days[on[0]]).days/365.25
    return dict(start=str(days[on[0]].date()),end=str(days[on[-1]].date()),total=100*(v[-1]-1),
                cagr=100*(v[-1]**(1/years)-1),mdd=100*(v/np.maximum.accumulate(v)-1).min())


class NoPatterns(dict):
    """The old title replay also looks for chart patterns; they are not needed here."""
    def __contains__(self, key):
        return True

    def __getitem__(self, key):
        return []


def replay(shows, until=None):
    """The first report's rule: buy a stock when it enters the titles, sell once it is gone for one or two streams."""
    ids = {sid for s in shows for sid in s.stocks}
    raw = pd.read_csv(CACHE/"prices.csv",dtype={"stock_id":str})
    raw = raw[raw.stock_id.isin(ids) & raw[["open","high","low","close","adj_open","adj_high","adj_low","adj_close"]].gt(0).all(axis=1)]
    days = [d.date() for d in pd.to_datetime(pd.read_csv(CACHE/"calendar.csv").trade_date)]
    days = [d for d in days if until is None or d<=until]
    prices = {}
    for q in raw.itertuples():
        d = pd.Timestamp(q.trade_date).date()
        prices.setdefault(q.stock_id,{})[d] = dict(trade_date=d,raw_open=q.open,raw_high=q.high,raw_low=q.low,raw_close=q.close,
            open=q.adj_open,high=q.adj_high,low=q.adj_low,close=q.adj_close,volume=q.volume,amount=q.amount)
    aired = {s.video:s.published for s in lin_streams.seed()}
    old = [dict(day=s.day.date(),video=s.video,stocks=sorted(s.stocks),
                published=aired.get(s.video,datetime.combine(s.day.date(),time(21),lin_streams.TZ))) for s in shows]
    return [lin_stream_replay.compare(old,prices,days,n,NoPatterns()) for n in (1,2)]


def setup():
    m = market()
    names = {re.sub(r"[-*].*$","",n).strip():s for s,n in m.name.dropna().items()}
    shows = streams(names)
    return shows,m,traits(m)


def line(x, m, h):
    mean,se,low,high = interval(x.gap,x.month)
    return dict(days=h,events=len(x),stocks=x.stock.nunique(),named=x.gross.mean(),peer=x.peer.mean(),etf=x.etf.mean(),gap=mean,se=se,low=low,high=high,
                chance=chance(x,m,h)[1],beat=100*(x.gap>0).mean(),median=x.gap.median(),net=x.net.mean(),net_median=x.net.median(),
                win=100*(x.net>0).mean(),over_etf=(x.net-x.etf).mean())


def run():
    shows,m,f = setup()
    e = events(shows,m,f)
    save(balance(e,m,f),"balance")
    results = {h:outcomes(e,m,h) for h in SPANS}
    horizons = pd.DataFrame([line(results[h],m,h) for h in SPANS])
    save(horizons,"horizons")

    table = e.drop(columns=["t","j"]).assign(peers=["|".join(m.ids[list(p)]) for p in e.peers],
                                              r1=np.where(e.j>=0,100*m.day[e.t,e.j],np.nan),r20=np.where(e.j>=0,100*f.r20[e.t,e.j],np.nan))
    for h in SPANS:
        table = table.join(results[h][["gross","net","peer","etf","gap"]].add_suffix(f"_{h}"))
    save(table,"events")

    x,rows = results[HOLD],[]
    cuts = [("half",n,x.half==n) for n,_ in HALVES]
    cuts += [("first","第一次出現",x["first"]),("first","隔 20 場以上再出現",~x["first"])]
    hot = f.hot[x.t,x.j]
    cuts += [("hot","點名當天漲 9% 以上",hot),("hot","當天沒漲這麼多",~hot)]
    for kind,name,on in cuts:
        rows.append(dict(kind=kind,name=name,**line(x[on],m,HOLD)))
    save(pd.DataFrame(rows),"splits")

    ways = {"主設定":{},"只跟同產業比":dict(pool="industry"),"3 檔對照":dict(count=3),"10 檔對照":dict(count=10),
            "間隔 10 場":dict(gap=10),"間隔 40 場":dict(gap=40),"開盤就漲停的不買":dict(fill="easy")}
    rows = [dict(way=n,**line(outcomes(events(shows,m,f,**q),m,HOLD),m,HOLD)) for n,q in ways.items()]
    y = x.assign(gap=adjusted(x,m,f,HOLD))
    mean,se,low,high = interval(y.gap,y.month)
    rows.append(dict(way="扣掉剩餘差異",days=HOLD,events=len(y),stocks=y.stock.nunique(),gap=mean,se=se,low=low,high=high,median=y.gap.median(),beat=100*(y.gap>0).mean()))
    mean,se,n = calendar_time(x,m,HOLD)
    rows.append(dict(way="每日持股組合",days=HOLD,events=len(x),stocks=x.stock.nunique(),gap=mean,se=se,low=mean-1.96*se,high=mean+1.96*se))
    save(pd.DataFrame(rows),"ways")

    share = x.groupby(["stock","name"]).agg(events=("gap","size"),gap=("gap","sum")).reset_index().sort_values("gap",ascending=False)
    share["points"] = share.gap/len(x)
    save(share,"share")

    save(paths(e,m),"paths")
    rows = []
    for since,part in (("全部",shows),("2025/07 起",[q for q in shows if q.day>=pd.Timestamp(HALVES[0][1])])):
        (curve,turn),(free,_) = follow(part,m),follow(part,m,fees=False)
        on = np.isfinite(curve)
        etf = np.where(on,m.last[:,m.etf]/m.o[np.flatnonzero(on)[0],m.etf],np.nan)
        if part is shows:
            save(pd.DataFrame(dict(day=m.days[on],titles=curve[on],free=free[on],etf=etf[on])),"follow")
        rows += [dict(since=since,who=n,streams=len(part),turnover=k,**summary(v,m.days)) for n,v,k in (("titles",curve,turn),("free",free,turn),("0050",etf,0.))]
    save(pd.DataFrame(rows),"accounts")

    known = {q.video for q in lin_streams.seed()}
    trades,rows = [],[]
    for name,part,until in (("前 13 場重現",[q for q in shows if q.video in known],pd.Timestamp("2026-12-18").date()),("全部 295 場",shows,None)):
        for c in replay(part,until):
            t = pd.DataFrame(c["rows"])
            t = t[t.net.notna()].copy()
            a,b = (m.days.get_indexer(pd.to_datetime(t[k])) for k in ("entry","exit"))
            t["etf"] = 100*(m.o[b,m.etf]/m.o[a,m.etf]-1)
            rows.append(dict(sample=name,gone=c["threshold"],trades=len(t),win=100*(t.net>0).mean(),net=t.net.mean(),median=t.net.median(),etf=t.etf.mean(),
                             days=np.median([(b-a).days for a,b in zip(t.entry,t.exit)])))
            trades.append(t.assign(sample=name,gone=c["threshold"])[["sample","gone","stock","start","entry","exit","buy","sell","net","etf"]])
    save(pd.DataFrame(rows),"replay")
    save(pd.concat(trades),"replay_trades")

    main = horizons.set_index("days").loc[HOLD]
    halves = [q for q in read("splits").itertuples() if q.kind=="half"]
    rest,best = drop_best(x)
    gates = [("1","平均差距的 95% 範圍下緣","高於 0",main.low,main.gap>0 and main.low>0),
             ("2","隨機挑一檔也能做到","不高於 5%",100*main.chance,main.chance<=.05),
             ("3","三個半年中最差的平均差距","高於 0",min(q.gap for q in halves),min(q.gap for q in halves)>0),
             ("4","拿掉貢獻最大五檔後的平均差距","高於 0",rest,rest>0),
             ("5","扣成本後贏過同期 0050","高於 0",main.over_etf,main.over_etf>0)]
    save(pd.DataFrame(gates,columns=["no","test","need","value","passed"]),"verdict")
    return horizons


if __name__=="__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch",action="store_true",help="copy the prices from the database first (read-only)")
    ap.add_argument("--env-file")
    ap.add_argument("--check",action="store_true",help="events and matching only, no returns after the signal")
    a = ap.parse_args()
    if a.fetch:
        fetch(a.env_file)
    elif a.check:
        shows,m,f = setup()
        e = events(shows,m,f)
        print("streams",len(shows),shows[0].day.date(),shows[-1].day.date(),"unknown",sorted({u for s in shows for u in s.unknown}))
        print(e.status.value_counts().to_string())
        print(balance(e,m,f).round(4).to_string())
    else:
        run()
