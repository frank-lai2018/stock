"""Round 50. 強哥 never shows a losing sale; the only hint is a stock that suddenly drops out of the tags in his stream titles.
What had happened to the stock by then, was it weaker afterwards, and does buying on his slips and selling on the missing tag work?
Questions and gates were fixed first in research/lin_round50/design.md. Offline: titles, slips and price snapshots."""
from concurrent.futures import ProcessPoolExecutor
import argparse
import re
import numpy as np
import pandas as pd
import research_lin_round38 as s
import research_lin_round39 as r39
import research_lin_round49 as r49

OUT = s.ROOT/"research"/"lin_round50"
START = pd.Timestamp("2025-07-01")                                          # from here on there is a stream almost every trading day
WINDOW, LEAST = 5, 3                                                        # steady: tagged last time and in three of the last five streams
BREAK = 3                                                                   # this many streams without the tag end a run
SKIP, SILENT = 2, 10                                                        # a known sale shows when the tag is missing ten times running from the third stream on
HOLD, SPANS, GAP = 20, (5,10,20,40), 20
TOP, FULL = "2330", 95                                                      # tagged almost every day; a title this long has no room left
DRAWS, SEED = 10_000, 50
TRAITS = dict(r1="當天漲跌",r5="近 5 日漲跌",r20="近 20 日漲跌",ma5="離 5 日均線",bias="離 20 日均線",top60="離 60 日最高價",
              broke="收盤跌破前 10 日最低價",gain="開始標到今晚的漲跌",fall="開始標以來從最高收盤跌多少",age="已經標了幾場",
              volume="當天成交量是平常幾倍",foreign5="近 5 日外資買超占成交量",trust5="近 5 日投信買超占成交量",margin20="近 20 日融資增加幅度")
SHARES = ("broke",)                                                         # yes or no: shown as a share, not as a median
# From here on: only used by the explanations that were added after the results had been seen.
EARLIER = ("r1","r5","r20","ma5","bias","top60")
MOVES = ((-9,-.05,"跌 5% 以上"),(-.05,-.03,"跌 3–5%"),(-.03,-.01,"跌 1–3%"),(-.01,.01,"漲跌 1% 以內"),(.01,.03,"漲 1–3%"),(.03,.05,"漲 3–5%"),(.05,.095,"漲 5% 以上"),(.095,9,"漲停"))
AWAY = ((1,2,"1、2 場後就標回來"),(3,10,"3 到 10 場後標回來"),(11,10**6,"超過 10 場沒再標"))


def save(df, name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT/(name+".csv"),dtype={"stock":str},encoding="utf-8-sig",**q)


# ---------- the tags ----------

def tagged(shows, titles, names):
    """Streams by stocks: tagged or not. A stock of the last five titles that this title still names in plain text counts as tagged."""
    sure = pd.DataFrame(False,index=range(len(shows)),columns=sorted({k for w in shows for k in w.stocks}))
    for i,w in enumerate(shows):
        sure.loc[i,w.stocks] = True
    calls = {}
    for name,sid in {**names,**s.ALIASES}.items():
        calls.setdefault(sid,[]).append(name)
    full,plain = sure.copy(),[]
    for i,w in enumerate(shows):
        text = re.sub(r"[#＃]\s*[^\s#＃]+"," ",titles[w.video])
        for sid in sure.columns[sure.iloc[max(0,i-WINDOW):i].any() & ~sure.iloc[i]]:
            if any(n in text for n in calls.get(sid,[])):
                full.loc[i,sid] = True
                plain.append((i,sid))
    return full,plain


def began(v, i):
    """First stream of the run of tags that was still going in stream i-1."""
    first,empty = i-1,0
    for k in range(i-1,-1,-1):
        empty = 0 if v[k] else empty+1
        if empty>=BREAK:
            break
        first = k if v[k] else first
    return first


def day_of(m, show):
    """Last trading day up to the stream."""
    return m.days.searchsorted(show.day,side="right")-1


def lists(tags, shows, m, f, window=WINDOW, least=LEAST, misses=1):
    """Every steadily tagged stock on every evening, and whether the title left it out. With misses above one, the evening is
    the one on which it has been left out that many times in a row, next to the stocks still tagged on that evening."""
    v,rows = tags.to_numpy(),[]
    j = m.ids.get_indexer(tags.columns)
    steady = lambda i: v[i-1] & (v[i-window:i].sum(axis=0)>=least)
    for i in range(window+misses-1,len(shows)):
        t = day_of(m,shows[i])
        if shows[i].day<START:
            continue
        first = i-misses+1
        out = steady(first) & ~v[first:i+1].any(axis=0)
        for k in np.flatnonzero(out | (steady(i) & v[i])):
            if j[k]>=0 and f.ready[t,j[k]]:
                a = began(v[:,k],first if out[k] else i)
                path = m.last[day_of(m,shows[a]):t+1,j[k]]
                rows.append(dict(stream=i,day=shows[i].day,t=t,stock=tags.columns[k],name=m.name.iloc[j[k]],j=j[k],gone=bool(out[k]),
                                 gain=path[-1]/path[0]-1,fall=path[-1]/np.nanmax(path)-1,age=int(v[a:i,k].sum())))
    return pd.DataFrame(rows).assign(month=lambda q: q.day.dt.strftime("%Y-%m"))


# ---------- 1. what had happened ----------

def tonight(m, f):
    """Traits as known on the evening of day t: prices up to that close, chips published up to the day before."""
    old = r39.CACHE
    r39.CACHE = r49.CACHE
    try:
        t = r39.describe([],m,f)
    finally:
        r39.CACHE = old
    raw = pd.read_csv(s.CACHE/"prices.csv",usecols=["stock_id","trade_date","adj_high","adj_low"],dtype={"stock_id":str},parse_dates=["trade_date"])
    raw = raw[raw.adj_high.gt(0) & raw.adj_low.gt(0) & raw.stock_id.isin(m.ids)].assign(j=lambda q: m.ids.get_indexer(q.stock_id))
    high,low = (pd.DataFrame(r39.daily(m,raw,c)) for c in ("adj_high","adj_low"))
    last,floor = pd.DataFrame(m.last),low.rolling(10,min_periods=8).min().shift()
    own = dict(r1=m.day,r5=last/last.shift(5)-1,r20=f.r20,ma5=last/last.rolling(5).mean()-1,bias=t["bias"],
               top60=last/high.rolling(60,min_periods=40).max()-1,broke=np.where(floor.notna(),last<floor,np.nan),
               **{k:t[k] for k in ("volume","foreign5","trust5","margin20")})
    return {k:np.asarray(a,float) for k,a in own.items()}


def described(x, traits):
    return x.assign(**{k:a[x.t.to_numpy(),x.j.to_numpy()] for k,a in traits.items()})


def place(v):
    """Where each value stands among the others: 0 lowest, 50 the middle, 100 highest."""
    v = np.asarray(v,float)
    ok,out = np.isfinite(v),np.full(len(v),np.nan)
    if ok.sum()>1:
        w = v[ok]
        out[ok] = 100*((w<w[:,None]).sum(axis=1)+.5*((w==w[:,None]).sum(axis=1)-1))/(len(w)-1)
    return out


def split(x):
    """Evenings on which one steady stock was left out and another one kept."""
    g = x.groupby("stream").gone
    return x[g.transform("any") & ~g.transform("all")].reset_index(drop=True)


def lottery(p, gone, stream, draws=DRAWS, seed=SEED):
    """Mean place of the stocks left out, and of as many drawn at random from the list of every evening."""
    rng,total,count = np.random.default_rng(seed),np.zeros((draws,p.shape[1])),np.zeros((draws,p.shape[1]))
    for i in np.unique(stream):
        q = p[stream==i]
        q = q[rng.random((draws,len(q))).argsort(axis=1)[:,:gone[stream==i].sum()]]
        total += np.nansum(q,axis=1)
        count += np.isfinite(q).sum(axis=1)
    return np.nanmean(p[gone],axis=0),total/np.maximum(count,1)


def ranked(x, draws=DRAWS, keys=tuple(TRAITS)):
    """Places of the stocks left out, with the range that luck gives each trait and all of them together."""
    x = split(x)
    p = np.column_stack([x.groupby("stream")[k].transform(place) for k in keys])
    gone,stream = x.gone.to_numpy(),x.stream.to_numpy()
    own,luck = lottery(p,gone,stream,draws)
    mean,sd = luck.mean(axis=0),luck.std(axis=0,ddof=1)
    sd = np.where(sd>0,sd,np.inf)
    low,high = np.quantile(luck,(.025,.975),axis=0)
    limit = np.quantile(np.abs((luck-mean)/sd).max(axis=1),.95)
    return x,p,pd.DataFrame(dict(key=list(keys),place=own,luck=mean,low=low,high=high,z=(own-mean)/sd,limit=limit,
                                 wide_low=mean-limit*sd,wide_high=mean+limit*sd,events=np.isfinite(p[gone]).sum(axis=0)))


def exits(x, draws=DRAWS):
    """All traits: his whole list, the list without 台積電, and both halves."""
    y,p,a = ranked(x,draws)
    _,_,b = ranked(x[x.stock!=TOP],draws)
    gone = y.gone.to_numpy()
    days = y.day[gone]
    early = y.day.to_numpy()<days.iloc[len(days)//2]
    rows = []
    for n,(k,label) in enumerate(TRAITS.items()):
        mid = "mean" if k in SHARES else "median"
        v = y.groupby("gone")[k].agg(mid)
        rows.append(dict(key=k,label=label,own=v[True],rest=v[False],early=np.nanmean(p[gone & early,n]),late=np.nanmean(p[gone & ~early,n])))
    d = pd.DataFrame(rows).merge(a,on="key").merge(b[["key","place","low","high"]].rename(columns=lambda c: c if c=="key" else "without_"+c),on="key")
    side = np.sign(d.place-d.luck)
    d["firm"] = d.z.abs()>d.limit
    d["alone"] = np.where(side>0,d.without_place>d.without_high,d.without_place<d.without_low)
    d["halves"] = (np.sign(d.early-50)==side) & (np.sign(d.late-50)==side)
    d["found"] = d.firm & d.alone & d.halves
    return d,y.join(pd.DataFrame(p,columns=["place_"+k for k in TRAITS]))


# ---------- added after the results: is it a sale, or was the stock only weak that day? ----------

def by_move(x):
    """How often a steady stock was left out, by its own move on that day."""
    rows = []
    for low,high,label in MOVES:
        g = x[(x.r1>=low) & (x.r1<high)]
        rows.append(dict(move=label,times=len(g),gone=int(g.gone.sum()),share=100*g.gone.mean()))
    return pd.DataFrame(rows)


def evening_before(x, traits, draws=DRAWS):
    """The same comparison with the prices of the trading day before."""
    old = x.assign(**{k:traits[k][x.t.to_numpy()-1,x.j.to_numpy()] for k in EARLIER})
    return pd.concat([ranked(y,draws,EARLIER)[2].assign(when=w) for w,y in (("當晚",x),("前一個交易日",old))])


def away(x, tags):
    """After how many streams the tag of a stock left out came back; 11 stands for more than ten, 0 for not known yet."""
    out = []
    for r in x.itertuples():
        later = tags[r.stock].to_numpy()[r.stream+1:]
        again = np.flatnonzero(later[:10])
        out.append(0 if not r.gone else int(again[0])+1 if len(again) else 11 if len(later)>=10 else 0)
    return np.array(out)


def crowded(x, tags, room):
    """Was the title nearly full that evening, and did it carry a name that the title before did not?"""
    v = tags.to_numpy()
    fresh = np.r_[False,(v[1:] & ~v[:-1]).any(axis=1)]
    return x.assign(full=x.stream.isin(room),fresh=fresh[x.stream])


def lasting(x, tags, draws=DRAWS):
    """Were stocks that soon returned, hence hardly sold, any less weak that day than those that stayed away?"""
    k,rows = away(x,tags),[]
    for low,high,label in AWAY:
        on = (k>=low) & (k<=high)
        y,p,d = ranked(x[(~x.gone | on) & x.stream.isin(x.stream[on])],draws,("r1","top60"))
        d = d.set_index("key").loc["r1"]
        rows.append(dict(group=label,events=int(on.sum()),compared=int(y.gone.sum()),place=d.place,low=d.low,high=d.high,r1=x.r1[on].median(),down=100*(x.r1[on]<0).mean(),top60=x.top60[on].median()))
    return pd.DataFrame(rows)


def comings(tags, shows, m):
    """The move of the day for tags that stay, return within twenty streams, or are new."""
    v,j,rows = tags.to_numpy(),m.ids.get_indexer(tags.columns),[]
    for i,w in enumerate(shows):
        if w.day<START:
            continue
        t = day_of(m,w)
        for k in np.flatnonzero(v[i] & (j>=0)):
            rows.append(("照樣標著" if v[i-1,k] else "標回來" if v[max(0,i-GAP):i,k].any() else "新出現",m.day[t,j[k]]))
    d = pd.DataFrame(rows,columns=["kind","r1"]).dropna()
    g = d.groupby("kind",sort=False).r1
    return pd.DataFrame(dict(times=g.size(),r1=g.median(),up=100*g.apply(lambda q: (q>0).mean()),limit=100*g.apply(lambda q: (q>=.095).mean()))).reset_index()


# ---------- 2. what followed ----------

def known_names(tags, m, i):
    """Stocks of tonight's title and the twenty before it are never used as look-alikes."""
    return m.ids.isin(tags.columns[tags.iloc[max(0,i-GAP):i+1].any()])


def span(m, a, b, j):
    """Gross percent from the open of day a to the first open on or after day b."""
    return 100*(m.exit[b,j]/m.o[a,j]-1)


def afterwards(x, tags, shows, m, f, h=HOLD, back=False):
    """From the next open: the stock left out, its five look-alikes, the stocks still tagged that evening and 0050.
    With back=True the holding ends early, at the open after the tag returned."""
    rows = []
    for i,g in x.groupby("stream"):
        t = g.t.iloc[0]
        if t+1+h>=len(m.days):
            continue
        ban,stay = known_names(tags,m,i),g.j[~g.gone].to_numpy()
        stay = stay[np.isfinite(m.o[t+1,stay])]
        for r in g[g.gone].itertuples():
            peers = s.look_alikes(m,f,t,r.j,ban)
            if not np.isfinite(m.o[t+1,r.j]) or len(peers)<s.LEAST:
                continue
            end = t+1+h
            if back:
                again = np.flatnonzero(tags[r.stock].to_numpy()[i+1:])
                end = min(end,day_of(m,shows[i+1+again[0]])+1) if len(again) else end
            rows.append(dict(stream=i,day=r.day,month=r.month,stock=r.stock,name=r.name,days=end-t-1,own=span(m,t+1,end,r.j),
                             peer=span(m,t+1,end,peers).mean(),stay=span(m,t+1,end,stay).mean() if len(stay) else np.nan,etf=span(m,t+1,end,m.etf),
                             peers=" ".join(m.ids[peers]),stays=" ".join(m.ids[stay])))
    d = pd.DataFrame(rows)
    return d.assign(gap=d.own-d.peer,gap_stay=d.own-d.stay)


def after_line(d, way, h):
    a,on = r49.by_month(d.gap,d.month),d.gap_stay.notna()
    b = r49.by_month(d.gap_stay[on],d.month[on])
    return dict(way=way,days=h,events=len(d),stocks=d.stock.nunique(),months=a["months"],own=d.own.mean(),median=d.own.median(),peer=d.peer.mean(),stay=d.stay.mean(),
                etf=d.etf.mean(),gap=a["mean"],low=a["low"],high=a["high"],weaker=100*(d.gap<0).mean(),
                stay_events=b["n"],gap_stay=b["mean"],stay_low=b["low"],stay_high=b["high"],stay_weaker=100*(d.gap_stay[on]<0).mean())


def follow_up(x, tags, shows, m, f, room):
    """The main case, and the other readings of the same hint that only explain it."""
    main = afterwards(x,tags,shows,m,f)
    rows = [after_line(main,"主要算法",HOLD)]
    rows += [after_line(afterwards(x,tags,shows,m,f,h),f"改看 {h} 日",h) for h in SPANS if h!=HOLD]
    rows += [after_line(afterwards(x,tags,shows,m,f,back=True),"到再標回來為止，最多 20 日",HOLD),
             after_line(afterwards(lists(tags,shows,m,f,misses=BREAK),tags,shows,m,f),"連缺 3 場才算",HOLD),
             after_line(main[~main.stream.isin(room)],"拿掉標題快寫滿的晚上",HOLD)]
    rows += [after_line(afterwards(lists(tags,shows,m,f,w,k),tags,shows,m,f),label,HOLD)
             for w,k,label in ((5,4,"前 5 場有 4 場標"),(10,5,"前 10 場有 5 場標"),(1,1,"前一場有標就算"))]
    return main,pd.DataFrame(rows)


# ---------- 3. bought on the slip, sold on the missing tag ----------

def left_out(v, i, misses=1):
    """First stream after i that completes this many titles in a row without the stock, or None."""
    empty = 0
    for k in range(i+1,len(v)):
        empty = 0 if v[k] else empty+1
        if empty>=misses:
            return k
    return None


def whole(x, tags, shows, m, f, misses=1, member=False):
    """One round trip per purchase. Viewers pay the open after the slip was first shown, members the close of the day he wrote it;
    both sell at the open after the title has left the stock out. What is still tagged at the end is valued at the last close."""
    days,rows,none = pd.DatetimeIndex([w.day for w in shows]),[],np.zeros(len(shows),bool)
    for r in x.itertuples():
        t = r.t-1 if member else m.days.searchsorted(r.shown,side="right")-1                # the evening on which look-alikes are chosen
        start = r.day if member else r.shown
        i = days.searchsorted(start)                                                      # that evening's stream, or the next one
        q = dict(stock=r.stock,name=r.name,bought=r.day,shown=r.shown,month=start.strftime("%Y-%m"),part=r.part)
        price = m.c[r.t] if member else m.o[t+1] if t+1<len(m.days) else None
        if price is None or i>=len(shows):
            rows.append(q | dict(status="no next day"))
            continue
        if t<0 or not f.ready[t,r.j] or not np.isfinite(price[r.j]) or not (member or m.buyable[t+1,r.j]):
            rows.append(q | dict(status="cannot buy"))
            continue
        peers = s.look_alikes(m,f,t,r.j,known_names(tags,m,i-1 if member else i))
        peers = peers[np.isfinite(price[peers])]
        enough = len(peers)>=s.LEAST                                                      # too few look-alikes: the trade is listed, but not compared
        k = left_out(tags[r.stock].to_numpy() if r.stock in tags else none,i,misses)
        end = day_of(m,shows[k])+1 if k is not None else len(m.days)
        done = end<len(m.days)
        value = m.exit[end] if done else m.last[-1]
        gross = lambda j: 100*(value[j]/price[j]-1)
        own,peer = gross(r.j),gross(peers).mean() if enough else np.nan
        rows.append(q | dict(status="ok" if enough else "few look-alikes",sold=m.days[end] if done else pd.NaT,done=done,
                             days=min(end,len(m.days)-1)-(r.t if member else t+1),own=own,net=100*s.net(own/100),peer=peer,etf=gross(m.etf),gap=own-peer,peers=" ".join(m.ids[peers])))
    return pd.DataFrame(rows)


def whole_line(d, way):
    every,d = d[d.status.isin(["ok","few look-alikes"])],d[d.status=="ok"]
    a = r49.by_month(d.gap,d.month)
    return dict(way=way,trades=len(d),open=int((~d.done.astype(bool)).sum()),days=d.days.median(),own=d.own.mean(),median=d.own.median(),net=d.net.mean(),
                won=100*(d.net>0).mean(),peer=d.peer.mean(),etf=d.etf.mean(),gap=a["mean"],low=a["low"],high=a["high"],months=a["months"],over_etf=(d.net-d.etf).mean(),
                every=len(every),every_own=every.own.mean(),every_net=every.net.mean())


# ---------- how far the hint can be trusted ----------

def silent(v, i):
    """No tag in ten streams running, from two streams after stream i on; None while there are not that many yet."""
    later = v[i+SKIP:i+SKIP+SILENT]
    return not later.any() if len(later)==SILENT else None


def fading(tags):
    """How often any stock tagged in the last three streams falls silent like that, with or without a sale."""
    v = tags.to_numpy()
    out = [silent(v[:,k],i) for i in range(BREAK,len(v)-SKIP-SILENT+1) for k in np.flatnonzero(v[i-BREAK:i].any(axis=0))]
    return pd.DataFrame([dict(times=len(out),silent=100*np.mean(out))])


def proof(tags, shows, slips, holds):
    """Tags on the evenings when he was known to hold (between buying and a later sale or 'keep holding'), and after known sales."""
    days,rows = pd.DatetimeIndex([w.day for w in shows]),[]
    what = dict(buy="買",add="加碼",half="賣一半",out="出清")
    e = pd.concat([slips.assign(what=slips.act.map(what))[["day","stock","name","what"]],holds.assign(what="續抱")[["day","stock","name","what"]]])
    for (sid,name),g in e.sort_values(["day"],kind="stable").groupby(["stock","name"],sort=False):
        v,bought = tags[sid].to_numpy() if sid in tags else np.zeros(len(shows),bool),None
        for r in g.itertuples():
            i = days.searchsorted(r.day)
            q = dict(stock=sid,name=name,day=r.day,what=r.what)
            if r.what in ("買","加碼"):
                bought = bought or r.day
                continue
            if bought is not None:
                a = days.searchsorted(bought)
                between = "".join("#" if t else "." for t in v[a:i])
                q |= dict(bought=bought,held=(r.day-bought).days,tags=between,streams=len(between),with_tag=between.count("#"),
                          longest=max((len(z) for z in re.findall(r"\.+",between)),default=0))
            q |= dict(before="".join("#" if t else "." for t in v[max(0,i-5):i]),after="".join("#" if t else "." for t in v[i:i+SKIP+SILENT]),silent=silent(v,i))
            rows.append(q)
            bought = None if r.what=="出清" else bought
    return pd.DataFrame(rows)


# ---------- everything ----------

def verdict(e, a, w):
    a,w = a.iloc[0],w.iloc[0]
    return pd.DataFrame([("exits","看得出他的出場條件",int(e.found.sum()),bool(e.found.any())),
                         ("after","不標了是有用的賣出訊號",a.gap,bool(a.high<0 and a.stay_high<0)),
                         ("whole","扣訊單買、不標就賣有優勢",w.gap,bool(w.low>0))],columns=["key","question","value","passed"])


def setup():
    shows,m,f = s.setup()
    names = {re.sub(r"[-*].*$","",n).strip():k for k,n in m.name.dropna().items()}
    titles = pd.read_csv(s.OUT/"titles.csv",dtype=str,encoding="utf-8-sig").set_index("video").title
    tags,plain = tagged(shows,titles,names)
    room = [i for i,w in enumerate(shows) if len(titles[w.video])>=FULL]
    return shows,m,f,tags,plain,room


def part_exits():
    shows,m,f,tags,_,room = setup()
    traits = tonight(m,f)
    x = described(lists(tags,shows,m,f),traits)
    e,y = exits(x)
    save(e,"exits_summary")
    save(crowded(x.assign(away=away(x,tags)),tags,room).merge(y[["stream","stock"]+["place_"+k for k in TRAITS]],on=["stream","stock"],how="left").drop(columns=["t","j"]),"lists")
    save(by_move(x),"extra_moves")
    save(evening_before(x,traits),"extra_before")
    save(lasting(x,tags),"extra_lasting")
    save(comings(tags,shows,m),"extra_comings")
    return e


def part_after():
    shows,m,f,tags,_,room = setup()
    d,a = follow_up(lists(tags,shows,m,f),tags,shows,m,f,room)
    save(d,"after")
    save(a,"after_summary")
    return a


def part_whole():
    shows,m,f,tags,_,_ = setup()
    slips = r49.read("slips",parse_dates=["day","shown"])
    p = r49.purchases(slips,m)
    ways = {"觀眾：少標一場就賣":{},"觀眾：連缺 3 場才賣":dict(misses=BREAK),"會員：少標一場就賣":dict(member=True)}
    done = {n:whole(p,tags,shows,m,f,**q) for n,q in ways.items()}
    save(pd.concat([t.assign(way=n) for n,t in done.items()]),"whole")
    w = pd.DataFrame([whole_line(t,n) for n,t in done.items()])
    save(w,"whole_summary")
    save(proof(tags,shows,slips,read("holds",parse_dates=["day"])),"proof")
    save(fading(tags),"extra_fading")
    return w


def run():
    """The three questions do not depend on each other and run side by side."""
    with ProcessPoolExecutor(3) as pool:
        e,a,w = (q.result() for q in [pool.submit(p) for p in (part_exits,part_after,part_whole)])
    v = verdict(e,a,w)
    save(v,"verdict")
    return e,a,w,v


if __name__=="__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check",action="store_true",help="count the events only, nothing about the stocks")
    if ap.parse_args().check:
        shows,m,f,tags,plain,room = setup()
        x = lists(tags,shows,m,f)
        y = split(x)
        print(len(shows),"streams; named in plain text only:",[(str(shows[i].day.date()),m.name.get(k)) for i,k in plain])
        print("left out:",int(x.gone.sum()),"times,",x.stock[x.gone].nunique(),"stocks; on evenings with another one kept:",int(y.gone.sum()),"times on",y.stream.nunique(),"evenings;",
              "with twenty days after:",int((x.gone & (x.t+1+HOLD<len(m.days))).sum()),"; full titles",len(room))
    else:
        for t in run():
            print(t.round(2).to_string(index=False),"\n")
