"""Independent check of round 50: everything is recomputed from the raw titles, slips and daily bars without importing the
round 50 program or the helpers of earlier rounds. The lottery is replaced by its exact mean and spread."""
from pathlib import Path
import re
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
R,PRICES = ROOT/"research",ROOT/".local"/"lin_round38"
OUT = R/"lin_round50"
T975 = {13:2.160,14:2.145,15:2.131,16:2.120,17:2.110,18:2.101,19:2.093}
TECH = {"半導體業","電腦及週邊設備業","光電業","通信網路業","電子零組件業","電子通路業","資訊服務業","其他電子業","數位雲端"}


def bars():
    x = pd.read_csv(PRICES/"prices.csv",dtype={"stock_id":str},parse_dates=["trade_date"])
    price = ["open","high","low","close","adj_open","adj_high","adj_low","adj_close","volume","amount"]
    x = x[(x[price]>0).all(axis=1)]
    cal = pd.DatetimeIndex(pd.read_csv(PRICES/"calendar.csv",parse_dates=["trade_date"]).trade_date)
    x = x[x.trade_date.isin(cal)]
    return {c:x.pivot(index="trade_date",columns="stock_id",values=c).reindex(cal) for c in ("open","high","low","adj_open","adj_low","adj_close","amount")},cal


def tag_table(info):
    """Hashtags by hand-written rules: strip KY endings, then the official short name or one of the known spellings."""
    source = (R/"research_lin_round38.py").read_text(encoding="utf-8")                       # only the table of spellings, as text
    other = dict(re.findall(r'"([^"]+)":"(\d{4})"',source[source.index("ALIASES = {"):source.index("# Both streams mean")]))
    short = {re.split(r"[-*]",n)[0].strip():k for k,n in info.name.dropna().items()}
    t = pd.read_csv(R/"lin_round38"/"titles.csv",dtype=str,encoding="utf-8-sig")
    t["day"] = [pd.Timestamp("-".join(re.search(r"(\d{4})/(\d+)/(\d+)",q).groups())) for q in t.title]
    t = t.sort_values("day").reset_index(drop=True)
    tags,text = [],[]
    for q in t.itertuples():
        own = set()
        for w in re.findall(r"[#＃]\s*([^\s#＃]+)",q.title):
            if w in ("AI","再度命中"):
                continue
            k = "6697" if w=="東捷" and q.video in ("zFIHwoGrQM8","k2d8q2Evv4A") else other.get(w) or short[re.sub(r"-?(KY|ky)$","",w).rstrip("*")]
            own.add(k)
        tags.append(own)
        text.append(re.sub(r"[#＃]\s*[^\s#＃]+"," ",q.title))
    spell = {}
    for n,k in {**short,**other}.items():
        spell.setdefault(k,set()).add(n)
    seen = [set(a) for a in tags]
    for i,q in enumerate(text):
        for k in set().union(*tags[max(0,i-5):i])-tags[i]:
            if any(n in q for n in spell[k]):
                seen[i].add(k)
    return list(t.day),seen


def by_month(v, month):
    v,month = np.asarray(v,float),np.asarray(month)
    parts = np.array([(v[month==k]-v.mean()).sum() for k in np.unique(month)])
    n = len(parts)
    se = np.sqrt((parts**2).sum()*n/(n-1))/len(v)
    return v.mean(),v.mean()-T975[n-1]*se,v.mean()+T975[n-1]*se


def main():
    info = pd.read_csv(PRICES/"stocks.csv",dtype=str).set_index("stock_id")
    p,cal = bars()
    close,opened = p["adj_close"],p["adj_open"]
    last = close.ffill()
    move = last/last.shift()-1
    days,seen = tag_table(info)
    at = [cal.searchsorted(d,side="right")-1 for d in days]
    ids = close.columns
    tech = pd.Series(ids.map(info.industry).isin(TECH),index=ids)
    turnover = p["amount"].fillna(0).rolling(20).mean()
    look = dict(r1=move,r20=last/last.shift(20)-1,vol=np.log(move.rolling(60).std()),amt=np.log(turnover.clip(lower=1)))
    fit = close.notna() & (close.notna().rolling(60).sum()>=55) & (turnover>=20e6)
    fit["0050"] = False
    for a in look.values():
        fit &= np.isfinite(a)
    flat = (p["high"]-p["low"]<=1e-4) & (close/last.shift()-1>=.095)
    can = opened.notna() & ~flat
    first_open = opened.bfill(limit=10).fillna(last)

    def alike(t, sid, ban):
        day = cal[t]
        ok = fit.loc[day] & can.iloc[t+1] & (tech==tech[sid]) & ((move.loc[day]>=.09)==(move.loc[day,sid]>=.09))
        ok[[k for k in ban if k in ids]+[sid]] = False
        far = 0
        for a in look.values():
            v = a.loc[day]
            far = far+((v-v[sid])/v[fit.loc[day]].std(ddof=0))**2
        return list(far[ok].sort_values(kind="stable").index[:5])

    # evenings with steadily tagged stocks
    rows = []
    for i in range(5,len(days)):
        if days[i]<pd.Timestamp(2025,7,1):
            continue
        for sid in sorted(seen[i-1]):
            if sum(sid in q for q in seen[i-5:i])>=3 and sid in ids and fit.iloc[at[i]][sid]:
                rows.append((i,sid,sid not in seen[i]))
    x = pd.DataFrame(rows,columns=["i","sid","gone"])
    x["r1"] = [move.iloc[at[i]][k] for i,k in zip(x.i,x.sid)]
    x["ma5"] = [last.iloc[at[i]][k]/last[k].iloc[at[i]-4:at[i]+1].mean()-1 for i,k in zip(x.i,x.sid)]
    x["broke"] = [float(last.iloc[at[i]][k]<p["adj_low"][k].iloc[at[i]-10:at[i]].min()) for i,k in zip(x.i,x.sid)]

    def exact(key, drop=None):
        """Mean place, and its z value from the exact mean and variance of drawing without replacement."""
        total = count = spread = 0
        for _,g in x[x.sid!=drop].groupby("i"):
            n,k = len(g),int(g.gone.sum())
            if 0<k<n:
                pl = 100*(g[key].rank()-1)/(n-1)
                total += pl[g.gone].sum()
                count += k
                spread += k*(n-k)/(n-1)*pl.var(ddof=0)
        return total/count,(total/count-50)/(np.sqrt(spread)/count),count

    # what followed
    after = []
    for i,g in x.groupby("i"):
        t = at[i]
        if t+21>=len(cal) or not g.gone.any():
            continue
        gain = lambda k: 100*(first_open[k].iloc[t+21]/opened[k].iloc[t+1]-1)
        ban = set().union(*seen[max(0,i-20):i+1])
        kept = [k for k in g.sid[~g.gone] if np.isfinite(opened[k].iloc[t+1])]
        for sid in g.sid[g.gone]:
            peers = alike(t,sid,ban)
            if len(peers)>=3 and np.isfinite(opened[sid].iloc[t+1]):
                after.append((days[i].strftime("%Y-%m"),gain(sid),np.mean([gain(k) for k in peers]),np.mean([gain(k) for k in kept]) if kept else np.nan,gain("0050")))
    after = pd.DataFrame(after,columns=["month","own","peer","stay","etf"])

    # bought on the slip, sold on the missing tag
    slips = pd.read_csv(R/"lin_round49"/"slips.csv",dtype={"stock":str},encoding="utf-8-sig",parse_dates=["day","shown"])
    buys = slips[slips.act.isin(["buy","add"]) & slips.day.isin(cal)].sort_values(["day","stock"],kind="stable")
    newest,trades = {},[]
    for r in buys.itertuples():
        t = cal.get_loc(r.day)
        fresh = t-newest.get(r.stock,-99)>5
        if not fresh:
            continue
        newest[r.stock] = t
        t = cal.searchsorted(r.shown,side="right")-1
        i = int(np.searchsorted(np.array(days,"datetime64[ns]"),np.datetime64(r.shown)))
        if t+1>=len(cal) or i>=len(days) or not fit.iloc[t][r.stock] or not can.iloc[t+1][r.stock]:
            continue
        peers = alike(t,r.stock,set().union(*seen[max(0,i-20):i+1]))
        gone = next((k for k in range(i+1,len(days)) if r.stock not in seen[k]),None)
        end = at[gone]+1 if gone is not None else len(cal)
        out = first_open.iloc[end] if end<len(cal) else last.iloc[-1]
        gain = lambda k: 100*(out[k]/opened[k].iloc[t+1]-1)
        own = gain(r.stock)
        trades.append((r.shown.strftime("%Y-%m"),own,np.mean([gain(k) for k in peers]) if len(peers)>=3 else np.nan,gain("0050"),100*((1+own/100)*.999/1.001-1-.006)))
    trades = pd.DataFrame(trades,columns=["month","own","peer","etf","net"])
    every,trades = trades,trades.dropna()                                                       # fewer than three look-alikes: no comparison

    read = lambda k: pd.read_csv(OUT/(k+".csv"),encoding="utf-8-sig")
    e,a,w = read("exits_summary").set_index("key"),read("after_summary").iloc[0],read("whole_summary").iloc[0]
    g = by_month(after.own-after.peer,after.month)
    on = after.stay.notna()
    h = by_month((after.own-after.stay)[on],after.month[on])
    q = by_month(trades.own-trades.peer,trades.month)
    checks = [("不標了的次數",x.gone.sum(),read("lists").gone.sum(),0)]
    for k in ("r1","ma5","broke"):
        mean,z,count = exact(k)
        checks += [(f"{k} 平均名次",mean,e.place[k],1e-6),(f"{k} 離抽籤平均幾倍",z,e.z[k],.25),(f"{k} 次數",count,e.events[k],0)]
    checks.append(("r1 拿掉台積電的名次",exact("r1","2330")[0],e.without_place["r1"],1e-6))
    checks += [(f"之後 20 日 {n}",u,v,1e-6) for n,u,v in (("次數",len(after),a.events),("自己",after.own.mean(),a.own),("同類股",after.peer.mean(),a.peer),("還在標的",after.stay.mean(),a.stay),
                ("0050",after.etf.mean(),a.etf),("差距",g[0],a.gap),("差距下緣",g[1],a.low),("差距上緣",g[2],a.high),("對還在標的差距",h[0],a.gap_stay),("對還在標的下緣",h[1],a.stay_low),("對還在標的上緣",h[2],a.stay_high))]
    checks += [(f"整套 {n}",u,v,1e-6) for n,u,v in (("筆數",len(trades),w.trades),("每筆",trades.own.mean(),w.own),("扣成本",trades.net.mean(),w.net),("同類股",trades.peer.mean(),w.peer),
                ("0050",trades.etf.mean(),w.etf),("差距",q[0],w.gap),("差距下緣",q[1],w.low),("差距上緣",q[2],w.high),("連同沒有對照的筆數",len(every),w.every),("連同沒有對照的扣成本",every.net.mean(),w.every_net))]
    d = pd.DataFrame([dict(check=n,audit=float(u),program=float(v),same=bool(abs(float(u)-float(v))<=tol)) for n,u,v,tol in checks])
    d.to_csv(OUT/"audit.csv",index=False,encoding="utf-8-sig",float_format="%.8f")
    print(d.round(3).to_string(index=False))
    print("all the same" if d.same.all() else "DIFFERENT")


if __name__=="__main__":
    main()
