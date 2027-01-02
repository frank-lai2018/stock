"""Round 39. Which of the day's strong stocks does 強哥 name? What he says against what he does.
Traits, pools and gates were fixed first in research/lin_round39/design.md. No price after the naming is used."""
import sys as _sys; from pathlib import Path as _Path; [_sys.path.insert(0, _p) for _p in (str(_Path(__file__).resolve().parents[1]), str(_Path(__file__).resolve().parent)) if _p not in _sys.path]
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import argparse
import os
import numpy as np
import pandas as pd
import research_lin_round38 as s
from research_lin_ai import AI_BROAD_16, load_l3_themes

OUT, CACHE = s.ROOT/"research"/"lin_round39", s.ROOT/".local"/"lin_round39"
TABLES = dict(
    revenue="SELECT stock_id,revenue_month,revenue,yoy_pct,available_date FROM monthly_revenue WHERE revenue_month>='2023-01-01'",
    quarter="SELECT stock_id,period_date,available_date,eps,gross_margin,op_margin FROM fundamentals_quarterly WHERE period_date>='2024-01-01'",
    inst="SELECT stock_id,trade_date,foreign_net,trust_net FROM inst_trades WHERE trade_date>='2025-05-01'",
    margin="SELECT stock_id,trade_date,margin_balance FROM margin_trading WHERE trade_date>='2025-05-01'",
    holding="SELECT stock_id,trade_date,foreign_ratio,shares_issued FROM shareholding WHERE trade_date>='2025-05-01'",
    etf="SELECT etf_id,as_of,trim(code) AS stock_id FROM etf_holding WHERE kind='stock' AND weight>0")
NEAR, LEAST = 20, 5              # pool size on ordinary days, and the fewest other stocks accepted
# key: (label, what he says, direction he claims; 0 when he makes no claim)
SAID = dict(
    done=("收盤創 60 日新高","只買型態已完成、突破的",1),
    tight=("大漲前 60 日的震盪幅度","盤整越久，突破後越會衝",-1),
    bias=("離 20 日均線多遠","漲太多、乖離大不要追",-1),
    gap=("留下上升缺口","上升缺口是支撐",1),
    profit=("最近一季賺錢","必須獲利",1),
    rev_high=("月營收創 24 個月新高","月營收創新高",1),
    rev_yoy=("月營收年增率","營收要成長",1),
    margins=("毛利率與營益率都高於去年同季","毛利率、營益率持續上升",1),
    price=("股價高低","偏好高價股",1),
    foreign_own=("外資持股比例","籌碼集中、法人持有",1),
    etfs=("幾檔主動 ETF 持有","籌碼集中、ETF 持有",1),
    margin20=("近 20 日融資增加幅度","融資暴增是籌碼亂",-1),
    foreign5=("近 5 日外資買超占成交量","法人站在買方",1),
    trust5=("近 5 日投信買超占成交量","法人站在買方",1),
    ai=("屬於 AI 供應鏈題材","看好 AI 供應鏈",1),
    volume=("當天成交量是平常幾倍","又說不要看量，又講帶量長紅",0),
    amount=("平常的成交金額","沒有特別說",0),
    cap=("公司市值","沒有特別說",0),
    crowd=("同產業當天大漲的比例","沒有特別說",0),
    again=("以前就點過名","沒有特別說",0))
BINARY = ("done","gap","profit","rev_high","margins","ai","again")
AVERAGED = (*BINARY,"etfs","trust5")                                       # shown as means, most stocks have none
MATCHED = ("bias",)              # ordinary days are matched on the recent rise, so this one cannot be repeated there
FALSE, SHARE = .05, .6           # false discoveries allowed; the first 60% of the strong namings train the guess
RIDGE = (.3,1.,3.,10.,30.)


def save(df, name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT/(name+".csv"),dtype={"stock":str},encoding="utf-8-sig",**q)


# ---------- data ----------

def fetch(env_file=None):
    """Read-only copies of the tables; rows may be revised at the source later, so the copy is what the round uses."""
    from app import db
    if env_file:
        from dotenv import dotenv_values
        db.DATABASE_URL = dotenv_values(env_file).get("DATABASE_URL") or db.DATABASE_URL
    def one(q):
        name,sql = q
        CACHE.mkdir(parents=True,exist_ok=True)
        part = CACHE/(name+".part")
        with db._cursor() as cur,part.open("wb") as h:
            cur.copy_expert(f"COPY ({sql}) TO STDOUT WITH CSV HEADER",h)
        os.replace(part,CACHE/(name+".csv"))
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(one,TABLES.items()))


def table(name, m, dates):
    x = pd.read_csv(CACHE/(name+".csv"),dtype={"stock_id":str},parse_dates=dates)
    x["stock_id"] = x.stock_id.str.strip()
    return x[x.stock_id.isin(m.ids)].assign(j=lambda q: m.ids.get_indexer(q.stock_id))


def daily(m, x, col, date="trade_date"):
    """(days, stocks) with the published value of that day."""
    i = m.days.get_indexer(x[date])
    a = np.full((len(m.days),len(m.ids)),np.nan)
    a[i[i>=0],x.j.to_numpy()[i>=0]] = x[col].to_numpy(float)[i>=0]
    return a


def released(m, x, col):
    """(days, stocks) with the latest value already published on that day."""
    x = x.sort_values("available_date",kind="stable")
    i = m.days.searchsorted(x.available_date)
    a = np.full((len(m.days),len(m.ids)),np.nan)
    a[i[i<len(m.days)],x.j.to_numpy()[i<len(m.days)]] = x[col].to_numpy(float)[i<len(m.days)]
    return pd.DataFrame(a).ffill().to_numpy()


def later(a, days=1):
    """Values as known days earlier: chip data of a day is published after the stream."""
    return np.vstack([np.full((days,a.shape[1]),np.nan),a[:-days]])


def describe(shows, m, f):
    """One (days, stocks) array for every trait, using only what was public when the stream went on air."""
    raw = pd.read_csv(s.CACHE/"prices.csv",dtype={"stock_id":str},parse_dates=["trade_date"])
    raw = raw[raw[["open","high","low","close","volume"]].gt(0).all(axis=1) & raw.stock_id.isin(m.ids)].assign(j=lambda q: m.ids.get_indexer(q.stock_id))
    high,low,close,volume = (daily(m,raw,c) for c in ("high","low","close","volume"))
    last,known = pd.DataFrame(m.last),pd.DataFrame(m.c)
    t = {}
    before = known.shift(1).rolling(60,min_periods=40).max().to_numpy()
    t["done"] = np.where(np.isfinite(before),m.c>before,np.nan)
    old = known.shift(5).rolling(60,min_periods=40)
    t["tight"] = (old.max()/old.min()-1).to_numpy()
    t["bias"] = (last/last.rolling(20).mean()-1).to_numpy()
    t["gap"] = np.where(np.isfinite(low) & np.isfinite(later(high)),low>later(high),np.nan)
    t["price"] = close
    usual = pd.DataFrame(volume).shift(1).rolling(20,min_periods=15).mean().to_numpy()
    t["volume"] = volume/usual
    t["amount"] = f.amt20
    flow = pd.DataFrame(volume).fillna(0).rolling(5).sum().to_numpy()

    q = table("quarter",m,["period_date","available_date"])
    old = q[["j","period_date","gross_margin","op_margin"]].assign(period_date=q.period_date+pd.offsets.QuarterEnd(4))
    q = q.merge(old,on=["j","period_date"],how="left",suffixes=("","_old"))
    q["profit"] = np.where(q.eps.notna(),q.eps>0,np.nan)
    both = q[["gross_margin","op_margin","gross_margin_old","op_margin_old"]].notna().all(axis=1)
    q["margins"] = np.where(both,(q.gross_margin>q.gross_margin_old) & (q.op_margin>q.op_margin_old),np.nan)
    v = table("revenue",m,["revenue_month","available_date"]).sort_values(["j","revenue_month"])
    top = v.groupby("j").revenue.transform(lambda r: r.shift(1).rolling(23,min_periods=23).max())
    v["rev_high"] = np.where(top.notna(),v.revenue>top,np.nan)
    v["rev_yoy"] = v.yoy_pct
    for x,cols in ((q,("profit","margins")),(v,("rev_high","rev_yoy"))):
        for c in cols:
            t[c] = released(m,x,c)

    x = table("inst",m,["trade_date"])
    for c,k in (("foreign_net","foreign5"),("trust_net","trust5")):
        t[k] = later(pd.DataFrame(daily(m,x,c)).rolling(5,min_periods=4).sum().to_numpy()/np.where(flow>0,flow,np.nan))
    debt = pd.DataFrame(daily(m,table("margin",m,["trade_date"]),"margin_balance")).ffill(limit=5)
    t["margin20"] = later((debt/debt.shift(20).where(lambda d: d>0)-1).to_numpy())
    x = table("holding",m,["trade_date"])
    t["foreign_own"] = later(pd.DataFrame(daily(m,x,"foreign_ratio")).ffill(limit=5).to_numpy())
    t["cap"] = later(pd.DataFrame(daily(m,x,"shares_issued")).ffill(limit=5).to_numpy())*close
    x,own = table("etf",m,["as_of"]),np.zeros((len(m.days),len(m.ids)))
    for _,g in x.groupby("etf_id"):
        seen = np.unique(m.days.searchsorted(g.as_of))
        now = np.zeros_like(own)
        now[m.days.searchsorted(g.as_of).clip(max=len(m.days)-1),g.j] = 1
        lastseen = np.full(len(m.days),-1)
        lastseen[seen[seen<len(m.days)]] = seen[seen<len(m.days)]
        lastseen = np.maximum.accumulate(lastseen)
        own += np.where(lastseen[:,None]>=0,now[np.maximum(lastseen,0)],0)
    t["etfs"] = later(own)

    full,_,_ = load_l3_themes()
    t["ai"] = np.tile(m.ids.isin(set().union(*(full.get(c,set()) for c in AI_BROAD_16))).astype(float),(len(m.days),1))
    strong = np.full(own.shape,np.nan)
    for g in np.unique(m.group):
        on = np.flatnonzero(m.group==g)
        count,up = f.ready[:,on].sum(axis=1),(f.ready[:,on] & f.hot[:,on]).sum(axis=1)
        strong[:,on] = ((up[:,None]-(f.ready[:,on] & f.hot[:,on]))/np.maximum(count-1,1)[:,None])           # the stock itself is left out
    t["crowd"] = strong
    t["again"] = np.zeros_like(own)
    for i,q in enumerate(shows):                                           # named before; the pools leave out the last 20 streams
        old = {n for w in shows[:i] for n in w.stocks}
        t["again"][m.days.searchsorted(q.day,side="right")-1] = m.ids.isin(old)
    return {k:np.asarray(t[k],float) for k in SAID}


# ---------- pools ----------

def pools(shows, m, f, near=NEAR):
    """Every new naming with the other stocks he could have named that day.

    strong: he named it on a day it rose 9% or more; the pool is every other such stock of the same side.
    ordinary: it rose less; the pool is the nearest stocks by day and 20-day return.
    """
    side,rows = m.group=="非電子",[]
    for i,sid,first in s.newly_named(shows):
        t = m.days.searchsorted(shows[i].day,side="right")-1
        j = m.ids.get_loc(sid) if sid in m.ids else -1
        if j<0 or not f.ready[t,j]:
            continue
        recent = {n for k in range(max(0,i-s.GAP),i+1) for n in shows[k].stocks}
        ok = f.ready[t] & (side==side[j]) & (f.hot[t]==f.hot[t,j]) & ~m.ids.isin(recent)
        pool = np.flatnonzero(ok)
        if not f.hot[t,j]:
            far = ((f.z[t,pool][:,:2]-f.z[t,j,:2])**2).sum(axis=1)
            pool = pool[np.argsort(far,kind="stable")[:near]]
        rows.append(dict(stream=i,day=shows[i].day,t=t,j=j,stock=sid,name=m.name.iloc[j],first=first,kind="strong" if f.hot[t,j] else "ordinary",
                         group=m.group[j],others=tuple(pool),size=len(pool)))
    return pd.DataFrame(rows)


# ---------- comparison ----------

def place(a, r):
    """Where the named stock stands among the others of its pool: 0 lowest, 50 the same as the others, 100 highest."""
    v,o = a[r.t,r.j],a[r.t,list(r.others)]
    o = o[np.isfinite(o)]
    return 100*((o<v).sum()+.5*(o==v).sum())/len(o) if np.isfinite(v) and len(o)>=LEAST else np.nan


def places(p, t):
    return pd.DataFrame({k:[place(a,r) for r in p.itertuples()] for k,a in t.items()},index=p.index)


def usual(p, a, average):
    """The named stocks and the others in the trait's own unit."""
    mine,rest = [],[]
    for r in p.itertuples():
        o = a[r.t,list(r.others)]
        if np.isfinite(a[r.t,r.j]) and np.isfinite(o).sum()>=LEAST:
            mine.append(a[r.t,r.j])
            rest.append(np.nanmean(o) if average else np.nanmedian(o))
    return (np.mean(mine),np.mean(rest)) if average else (np.median(mine),np.median(rest))


def tail(t, df):
    """Two-sided p value of Student's t."""
    x = np.linspace(0,1,20001)[:-1]                                        # x/(1-x) covers zero to infinity
    y = x/(1-x)
    density = (1+y*y/df)**(-(df+1)/2)/(1-x)**2
    area = np.concatenate([[0.],np.cumsum((density[1:]+density[:-1])/2)])
    return float(1-np.interp(abs(t)/(1+abs(t)),x,area/area[-1]))


def discoveries(p, rate=FALSE):
    """Benjamini-Hochberg: which p values survive when this many traits are tried at once."""
    p = np.asarray(p,float)
    order = np.argsort(p,kind="stable")
    ok = p[order]<=rate*np.arange(1,len(p)+1)/len(p)
    keep = np.zeros(len(p),bool)
    if ok.any():
        keep[order[:np.flatnonzero(ok)[-1]+1]] = True
    return keep


def compare(p, t):
    """All traits: strong days decide, both halves and the ordinary days have to point the same way."""
    p = p[p["size"]>=LEAST]
    c,rows = places(p,t),[]
    strong = p.kind=="strong"
    cut = p[strong].day.iloc[int(strong.sum()*.5)]
    for k,(label,said,claim) in SAID.items():
        x = c[k]
        on = strong & x.notna()
        month = p.day.dt.strftime("%Y-%m")
        mean,se,low,high = s.interval(x[on],month[on])
        other = ~strong & x.notna()
        m2,_,l2,h2 = s.interval(x[other],month[other])
        named,others = usual(p[strong],t[k],k in AVERAGED)
        rows.append(dict(key=k,label=label,said=said,claim=claim,events=int(on.sum()),named=named,others=others,place=mean,low=low,high=high,
                         p=tail((mean-50)/se,month[on].nunique()-1),early=x[on & (p.day<cut)].mean(),late=x[on & (p.day>=cut)].mean(),
                         ordinary=m2,ordinary_low=l2,ordinary_high=h2,ordinary_events=int(other.sum())))
    d = pd.DataFrame(rows)
    d["found"] = discoveries(d.p)
    side = np.sign(d.place-50)
    d["steady"] = (np.sign(d.early-50)==side) & (np.sign(d.late-50)==side) & (d.key.isin(MATCHED) | (np.sign(d.ordinary-50)==side))
    sure = d.found & d.steady
    d["result"] = np.where(~sure,"看不出來",np.where(d.claim==0,"沒說但有差",np.where(side==d.claim,"說到做到","和說的相反")))
    return d


# ---------- can the choice be guessed? ----------

def choices(p, t):
    """One matrix per naming: traits as ranks from -1 to 1 inside the pool, the named stock in the first row."""
    sets = []
    for r in p.itertuples():
        v = pd.DataFrame({k:a[r.t,[r.j,*r.others]] for k,a in t.items()})
        n = v.notna().sum()
        rank = (v.rank()-1)/(n-1).where(n>1)*2-1
        sets.append(rank.fillna(0).to_numpy())
    return sets


def fit(sets, ridge):
    """Conditional logit with a ridge penalty: which weights make the named stocks stand out in their own pools."""
    w = np.zeros(sets[0].shape[1])
    for _ in range(50):
        g,h = -ridge*w,ridge*np.eye(len(w))
        for x in sets:
            q = np.exp(x@w-(x@w).max())
            q /= q.sum()
            mean = q@x
            g = g+x[0]-mean
            h = h+(x*q[:,None]).T@x-np.outer(mean,mean)
        step = np.linalg.solve(h,g)
        w = w+step
        if np.abs(step).max()<1e-9:
            break
    return w


def spread(sets, w, month):
    """Standard errors of an unpenalised fit when all namings of one month count as a single draw."""
    k,parts,h = len(w),{},np.zeros((len(w),len(w)))
    for x,u in zip(sets,month):
        q = np.exp(x@w-(x@w).max())
        q /= q.sum()
        mean = q@x
        h += (x*q[:,None]).T@x-np.outer(mean,mean)
        parts[u] = parts.get(u,np.zeros(k))+x[0]-mean
    n = len(parts)
    middle = sum(np.outer(v,v) for v in parts.values())*n/(n-1)
    inside = np.linalg.inv(h)
    return np.sqrt(np.diag(inside@middle@inside)),n


def beyond_size(p, t, kind="strong"):
    """Does a trait still matter between stocks of the same turnover and market value? Added after the first results."""
    p = p[(p.kind==kind) & (p["size"]>=LEAST)]
    sets,month,keys = choices(p,t),p.day.dt.strftime("%Y-%m").to_numpy(),list(SAID)
    size,rows = [keys.index("amount"),keys.index("cap")],[]
    for i,k in enumerate(keys):
        cols = [i]+[c for c in size if c!=i]
        part = [x[:,cols] for x in sets]
        w = fit(part,1e-6)
        se,n = spread(part,w,month)
        rows.append(dict(kind=kind,key=k,label=SAID[k][0],claim=SAID[k][2],events=len(p),weight=w[0],low=w[0]-s.T975[n-1]*se[0],high=w[0]+s.T975[n-1]*se[0],p=tail(w[0]/se[0],n-1)))
    d = pd.DataFrame(rows)
    d["found"] = discoveries(d.p)
    return d


def likelihood(sets, w):
    return np.mean([x[0]@w-np.log(np.exp(x@w-(x@w).max()).sum())-(x@w).max() for x in sets])


def tune(sets, month):
    """Penalty with the best guess for months left out, training events only."""
    month = np.asarray(month)
    def left_out(ridge):
        return np.mean([likelihood([x for x,q in zip(sets,month) if q==u],fit([x for x,q in zip(sets,month) if q!=u],ridge))*(month==u).sum() for u in np.unique(month)])
    return max(RIDGE,key=left_out)


def hits(sets, score, top=3):
    """Standing of the named stock by the score, whether it is in the top places, and what luck alone would give."""
    rows = []
    for x in sets:
        v = score(x)
        above,same = (v[1:]>v[0]+1e-12).sum(),(np.abs(v[1:]-v[0])<=1e-12).sum()
        n = len(v)-1
        rows.append((100*(1-(above+same/2)/n),np.clip((top-above)/(same+1),0,1),min(1,top/(n+1))))
    return pd.DataFrame(rows,columns=["place","hit","luck"])


def guess(p, t, m):
    p = p[(p.kind=="strong") & (p["size"]>=LEAST)]
    sets,month = choices(p,t),p.day.dt.strftime("%Y-%m").to_numpy()
    cut = int(len(p)*SHARE)
    while p.day.iloc[cut]==p.day.iloc[cut-1]:
        cut += 1                                                           # keep one stream on one side
    ridge = tune(sets[:cut],month[:cut])
    w = fit(sets[:cut],ridge)
    amount = list(SAID).index("amount")
    rows,test = [],sets[cut:]
    for name,score in (("全部條件",lambda x: x@w),("只看成交金額",lambda x: x[:,amount])):
        h = hits(test,score)
        mean,se,low,high = s.interval(h.place,month[cut:])
        rows.append(dict(way=name,events=len(test),since=str(p.day.iloc[cut].date()),place=mean,low=low,high=high,hit=100*h.hit.mean(),luck=100*h.luck.mean()))
    tests = []
    for r,x in zip(p.iloc[cut:].itertuples(),test):
        v = x@w
        best = np.array([r.j,*r.others])[np.argsort(-v,kind="stable")[:3]]
        tests.append(dict(day=r.day,stock=r.stock,name=r.name,pool=len(v),position=1+int((v[1:]>v[0]).sum()),best="、".join(m.name.iloc[best])))
    whole = fit(sets,ridge)
    weights = pd.DataFrame(dict(key=list(SAID),label=[q[0] for q in SAID.values()],early=w,all=whole)).sort_values("all",key=np.abs,ascending=False)
    return pd.DataFrame(rows),weights,ridge,pd.DataFrame(tests)


def run():
    shows,m,f = s.setup()
    t,p = describe(shows,m,f),pools(shows,m,f)
    c = compare(p,t)
    save(c,"traits")
    g,w,ridge,tests = guess(p,t,m)
    save(tests,"tests")
    save(g.assign(ridge=ridge),"guess")
    save(w,"weights")
    save(pd.concat([beyond_size(p,t),beyond_size(p,t,"ordinary")]),"beyond")
    day = p.drop(columns=["t","j","others"]).join(places(p,t).add_prefix("place_")).join(pd.DataFrame({k:a[p.t,p.j] for k,a in t.items()},index=p.index))
    save(day,"namings")
    strong = p[p.kind=="strong"].drop_duplicates("stream")
    side = m.group!="非電子"
    save(pd.DataFrame([dict(named=100*(p[p.kind=="strong"].group!="非電子").mean(),
                            strong=100*np.mean([side[f.ready[r.t] & f.hot[r.t]].mean() for r in strong.itertuples()]),
                            market=100*np.mean([side[f.ready[r.t]].mean() for r in strong.itertuples()]))]),"side")
    return c,g,w


if __name__=="__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch",action="store_true",help="copy the tables from the database first (read-only)")
    ap.add_argument("--env-file")
    ap.add_argument("--check",action="store_true",help="pool sizes and coverage only, no comparison")
    a = ap.parse_args()
    if a.fetch:
        fetch(a.env_file)
    elif a.check:
        shows,m,f = s.setup()
        p = pools(shows,m,f)
        print(p[p["size"]>=LEAST].kind.value_counts().to_dict(),p.groupby("kind")["size"].median().to_dict())
    else:
        run()
