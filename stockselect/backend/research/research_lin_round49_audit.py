"""Round 49, worked out a second time straight from the daily files, stock by stock and day by day.
Uses none of the study's functions; only its saved tables are read, to be compared."""
from math import log, sqrt
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT, PRICES, MORE = ROOT/"research"/"lin_round49", ROOT/".local"/"lin_round38", ROOT/".local"/"lin_round49"
TECH = ("半導體業","電腦及週邊設備業","光電業","通信網路業","電子零組件業","電子通路業","資訊服務業","其他電子業","數位雲端")
T975 = {2:4.303,3:3.182,4:2.776,5:2.571,6:2.447,7:2.365,8:2.306,9:2.262,10:2.228,11:2.201,12:2.179,13:2.160,14:2.145,15:2.131,16:2.120,
        17:2.110,18:2.101,19:2.093,20:2.086,21:2.080,22:2.074}


def table(name):
    return pd.read_csv(OUT/(name+".csv"),dtype={"stock":str},encoding="utf-8-sig")


def load():
    days = pd.read_csv(PRICES/"calendar.csv").trade_date.tolist()
    at = {d:i for i,d in enumerate(days)}
    info = pd.read_csv(PRICES/"stocks.csv",dtype=str).set_index("stock_id")
    raw = pd.read_csv(PRICES/"prices.csv",dtype={"stock_id":str})
    cols = [c for c in raw.columns if c not in ("stock_id","trade_date")]
    raw = raw[(raw[cols]>0).all(axis=1) & raw.trade_date.isin(at)]
    bars = {}
    for sid,g in raw.groupby("stock_id"):
        a = {c:np.full(len(days),np.nan) for c in cols}
        i = g.trade_date.map(at).to_numpy()
        for c in cols:
            a[c][i] = g[c].to_numpy()
        last,seen = np.nan,[]
        for v in a["adj_close"]:
            last = v if v==v else last
            seen.append(last)
        a["last"] = np.array(seen)
        bars[sid] = a
    return days,at,info,bars


class Market:
    """What could be known of each stock at one close, computed only when asked for."""
    def __init__(self, days, info, bars):
        self.days,self.info,self.bars,self.memo = days,info,bars,{}
        self.side = {s:info.industry.get(s) in TECH for s in bars}

    def known(self, sid, t):
        if (sid,t) not in self.memo:
            self.memo[sid,t] = self._known(self.bars[sid],t)
        return self.memo[sid,t]

    def _known(self, a, t):
        """None unless the stock can be matched that evening."""
        if t<60 or np.isnan(a["adj_close"][t]) or np.isfinite(a["adj_close"][t-59:t+1]).sum()<55:
            return None
        paid = sum(v for v in a["amount"][t-19:t+1] if v==v)/20
        last = a["last"]
        if paid<20e6 or np.isnan(last[t-60]):
            return None
        moves = [last[k]/last[k-1]-1 for k in range(t-59,t+1)]
        mean = sum(moves)/60
        vol = sqrt(sum((v-mean)**2 for v in moves)/59)
        r1 = last[t]/last[t-1]-1
        return dict(r1=r1,r20=last[t]/last[t-20]-1,vol=vol,paid=paid,hot=r1>=.09) if vol>0 else None

    def traits(self, sid, t):
        """The traits that need prices only."""
        a = self.bars[sid]
        last,c = a["last"],a["adj_close"]
        some = lambda x,least: [v for v in x if v==v] if np.isfinite(x).sum()>=least else None
        before,high,old = some(c[max(0,t-60):t],40),some(a["adj_high"][max(0,t-59):t+1],40),some(c[max(0,t-64):t-4],40)
        vols = some(a["volume"][t-20:t],15)
        k = self.known(sid,t)
        return dict(r1=k["r1"],r5=last[t]/last[t-5]-1,r20=k["r20"],top60=last[t]/max(high)-1 if high else np.nan,
                    done=float(c[t]>max(before)) if before else np.nan,tight=max(old)/min(old)-1 if old else np.nan,
                    bias=last[t]/(sum(last[t-19:t+1])/20)-1,price=a["close"][t],amount=k["paid"],
                    gap=float(a["low"][t]>a["high"][t-1]) if a["high"][t-1]==a["high"][t-1] else np.nan,
                    volume=a["volume"][t]/(sum(vols)/len(vols)) if vols else np.nan)

    def can_buy(self, sid, t):
        a = self.bars[sid]
        if np.isnan(a["adj_open"][t]):
            return False
        return not (a["high"][t]-a["low"][t]<=1e-4 and a["adj_close"][t]/a["last"][t-1]-1>=.095)

    def nearest(self, sid, t, enter, away):
        """The five closest stocks of the same side by four numbers, each measured in that day's spread over all matchable stocks."""
        pool = {q:self.known(q,t) for q in self.bars if q!="0050"}
        pool = {q:v for q,v in pool.items() if v}
        point = lambda v: (v["r1"],v["r20"],log(v["vol"]),log(max(v["paid"],1)))
        spread = [np.std([point(v)[k] for v in pool.values()]) for k in range(4)]
        me = pool[sid]
        far = []
        for q in sorted(pool):
            v = pool[q]
            if q==sid or q in away or self.side[q]!=self.side[sid] or v["hot"]!=me["hot"] or not self.can_buy(q,enter):
                continue
            far.append((sum(((x-y)/s)**2 for x,y,s in zip(point(v),point(me),spread)),q))
        return [q for _,q in sorted(far)[:5]]


def rank(mine, others):
    others = [v for v in others if v==v]
    if mine!=mine or len(others)<5:
        return np.nan
    return 100*(sum(v<mine for v in others)+.5*sum(v==mine for v in others))/len(others)


def by_month(v, month):
    """Mean and range with each month as one draw, from the definition."""
    v,groups = list(v),{}
    mean = sum(v)/len(v)
    for x,m in zip(v,month):
        groups[m] = groups.get(m,0)+x-mean
    n = len(groups)
    se = sqrt(sum(g*g for g in groups.values())*n/(n-1))/len(v)
    return mean,mean-T975[n-1]*se,mean+T975[n-1]*se


def run():
    days,at,info,bars = load()
    m = Market(days,info,bars)
    rows = []
    note = lambda what,n,worst,limit=1e-6: rows.append(dict(check=what,compared=n,worst=worst,ok=bool(n) and worst<=limit))

    # which purchases count
    slips = table("slips")
    slips = slips[slips.act.isin(["buy","add"]) & slips.day.isin(at) & slips.stock.isin(bars)].sort_values(["day","stock"],kind="stable")
    last,kept = {},[]
    for r in slips.itertuples():
        t = at[r.day]
        if t-last.get(r.stock,-99)>5:
            kept.append((r.day,r.stock,r.shown,r.price))
            last[r.stock] = t
    x = table("purchases")
    note("purchases that count",len(kept),abs(len(kept)-len(x))+sum(a[:3]!=(b.day,b.stock,b.shown) for a,b in zip(kept,x.itertuples())))

    # 1. the market on those days
    i = pd.read_csv(OUT/"taiex.csv",encoding="utf-8-sig")
    where = {d:k for k,d in enumerate(i.day)}
    low,close = i.low.tolist(),i.close.tolist()
    def view(k):
        return dict(low=low[k]/close[k-1]-1,close=close[k]/close[k-1]-1,before5=close[k-1]/close[k-6]-1,season=close[k-1]/(sum(close[k-60:k])/60)-1)
    d,worst,places = table("days"),0,{}
    for r in d.itertuples():
        k = where[r.day]
        me,near = view(k),[view(q) for q in range(max(0,k-10),min(len(close),k+11)) if q!=k]
        for key in me:
            p = 100*(sum(v[key]<me[key] for v in near)+.5*sum(v[key]==me[key] for v in near))/len(near)
            places.setdefault(key,[]).append(p)
            worst = max(worst,abs(p-getattr(r,"place_"+key)),abs(100*me[key]-getattr(r,key)))
    note("market on each buying day",len(d),worst)
    a = table("days_summary").set_index(["key","part"])
    worst = 0
    for key,v in places.items():
        for part in ("全部","9 月以前","10 月以後"):
            on = [part=="全部" or q==part for q in d.part]
            got = by_month([q for q,o in zip(v,on) if o],[q for q,o in zip(d.month,on) if o])
            worst = max(worst,*(abs(g-w) for g,w in zip(got,a.loc[(key,part),["mean","low","high"]]) if w==w))
    note("averages and ranges of question 1",len(a),worst,1e-3)

    # 2. the stocks he bought
    bought = {}
    for day,sid,_,_ in kept:
        bought.setdefault(day,set()).add(sid)
    worst,done,size = 0,0,0
    for r,(day,sid,_,_) in zip(x.itertuples(),kept):
        t = at[day]-1
        if m.known(sid,t) is None:
            size = max(size,abs(r.size))
            continue
        pool = [q for q in bars if q!="0050" and q not in bought[day] and m.side[q]==m.side[sid] and m.known(q,t)]
        size = max(size,abs(len(pool)-r.size))
        near = sorted(pool,key=lambda q: abs(log(m.known(q,t)["paid"]/m.known(sid,t)["paid"])))[:100]
        mine,rest = m.traits(sid,t),{q:m.traits(q,t) for q in pool}
        for key in mine:
            for prefix,who in (("place_",pool),("place_near_",near)):
                got,want = rank(mine[key],[rest[q][key] for q in who]),getattr(r,prefix+key)
                if got==got or want==want:
                    done += 1
                    worst = max(worst,abs(got-want) if got==got and want==want else 999)
    note("stocks he could have bought instead",len(x),size)
    note("rank of eleven price traits, both pools",done,worst)
    b = table("stocks_summary").set_index("key")
    worst = 0
    for key in ("r1","r5","r20","top60","done","tight","bias","price","amount","gap","volume"):
        for prefix,cols in (("place_",("place","low","high")),("place_near_",("near","near_low","near_high"))):
            on = x[prefix+key].notna()
            worst = max(worst,*(abs(g-w) for g,w in zip(by_month(x[prefix+key][on],x.month[on]),b.loc[key,list(cols)])))
    note("averages and ranges of question 2",22,worst,1e-3)

    # 3. what followed
    e = table("viewer").set_index(["stock","bought"])
    f = table("member")
    f = f[f.days==20].set_index(["stock","day"])
    worst,done,both,seen = 0,0,0,{"觀眾跟得到的":[],"會員買的":[]}
    def leave(a, t):
        """The first open within ten days after the planned one, else the last known close."""
        for k in range(t,min(t+11,len(days))):
            if np.isfinite(a["adj_open"][k]):
                return a["adj_open"][k]
        return a["last"][t]
    for day,sid,shown,price in kept:
        away = lambda t: {s for d2,s,_,_ in kept if abs(at[d2]-t)<=20}
        t = max(k for k,q in enumerate(days) if q<=shown)
        r = e.loc[(sid,day)]
        if t+21<len(days) and m.known(sid,t) and m.can_buy(sid,t+1):
            peers = m.nearest(sid,t,t+1,away(t))
            gain = lambda q: 100*(leave(bars[q],t+21)/bars[q]["adj_open"][t+1]-1)
            if len(peers)>=3:
                own,other = gain(sid),sum(gain(q) for q in peers)/len(peers)
                worst = max(worst,abs(own-r.gross_20),abs(other-r.peer_20))
                done += 1
                seen["觀眾跟得到的"].append((own-other,shown[:7]))
        t = at[day]-1
        if t+21<len(days) and m.known(sid,t) and np.isfinite(bars[sid]["adj_close"][t+1]):
            peers = [q for q in m.nearest(sid,t,t+1,away(t+1)) if np.isfinite(bars[q]["adj_close"][t+1])]
            gain = lambda q: 100*(bars[q]["last"][t+21]/bars[q]["adj_close"][t+1]-1)
            if len(peers)>=3:
                own,other = gain(sid),sum(gain(q) for q in peers)/len(peers)
                q = f.loc[(sid,day)]
                worst = max(worst,abs(own-q.gross),abs(other-q.peer))
                both += 1
                seen["會員買的"].append((own-other,day[:7]))
    note("viewers' return after 20 days, with look-alikes",done,worst+abs(done-e.gross_20.notna().sum()))
    note("members' return after 20 days, with look-alikes",both,worst+abs(both-len(f)))
    c = table("after")
    c = c[(c.days==20) & (c.part=="全部")].set_index("way")
    note("averages and ranges of question 3",2,max(abs(g-w) for way,v in seen.items() for g,w in zip(by_month(*zip(*v)),c.loc[way,["gap","low","high"]])),1e-3)

    # 4. his necklines
    lines,labels = table("necklines_checked"),table("necklines")
    old = pd.concat([pd.read_csv(p,usecols=["stock_id","trade_date","high","low","close","adj_close"],dtype={"stock_id":str})
                     for p in (MORE/"prices_before.csv",PRICES/"prices.csv")])
    old = old[old.stock_id.isin(labels.stock)].drop_duplicates(["stock_id","trade_date"],keep="last").sort_values(["stock_id","trade_date"])
    worst = 0
    for r,q in zip(labels.itertuples(),lines.itertuples()):
        g = old[(old.stock_id==r.stock) & (old.trade_date<=r.upto) & (old.high>0) & (old.low>0) & (old.close>0) & (old.adj_close>0)].tail(250)
        k = g.adj_close/g.close
        k = (k/k.iloc[-1] if r.adjusted else k*0+1).tolist()
        high,low_ = [v*w for v,w in zip(g.high,k)],[v*w for v,w in zip(g.low,k)]
        turns = []
        for n in range(5,len(g)):
            around = range(n-5,min(len(g),n+6))
            turns += [high[n]]*all(high[n]>=high[z] for z in around)+[low_[n]]*all(low_[n]<=low_[z] for z in around)
        worst = max(worst,abs(min(100*abs(v/r.level-1) for v in turns)-q.miss)+(q.stock!=r.stock)+(q.level!=r.level))
    note("distance of every neckline to a turning point",len(labels),worst)
    held = lines[lines.part=="驗證用"]
    v = table("verdict").set_index("key").value
    note("share of held-out necklines on a turning point",len(held),abs(100*(held.miss<=1+1e-9).mean()-v["necklines"]))
    out = pd.DataFrame(rows)
    out.to_csv(OUT/"audit.csv",index=False,encoding="utf-8-sig")
    return out


if __name__=="__main__":
    d = run()
    print(d.to_string(index=False))
    raise SystemExit(0 if d.ok.all() else 1)
