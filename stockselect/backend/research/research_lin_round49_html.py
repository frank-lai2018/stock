"""Round 49. Generate Markdown and a self-contained page from the saved results."""
import re
import numpy as np
import pandas as pd
import research_lin_round39_html as old
import research_lin_round49 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS, point

REPORT = q.OUT.parent/"lin_round49_20261224"
GROUPS = ("他真的有在看","成交金額相近的股票也差不多","看不出來")
TONE = dict(zip(GROUPS,("#0f8a6b","#2a78d6","#8b9a98")))
LOW,HIGH = 0,100
SHOW = {k:lambda v,f=f: f(v).replace("-","−") for k,f in {**old.SHOW,**dict.fromkeys(("r1","r5","r20","top60"),lambda v: point(100*v)+"%")}.items()}
LABELS = dict(tight="前 60 日震盪幅度（不含最近 5 日）",volume="前一天成交量是平常幾倍",crowd="同產業前一天大漲的比例")      # all known the day before
MORE = """td:nth-child(2),th:nth-child(2){text-align:right!important}.rows{padding:16px 20px}.row{grid-template-columns:250px 1fr 40px}.five{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;align-items:end;height:190px;margin-top:14px}
.five div{display:flex;flex-direction:column;justify-content:flex-end;height:100%;text-align:center;font-size:14px}.five i{display:block;background:#087568;border-radius:4px 4px 0 0}
details{margin:18px 0}summary{cursor:pointer;color:#006157;font-weight:700}
.words td:nth-child(2){white-space:normal;min-width:300px}.words td:nth-child(2),.words th:nth-child(2){text-align:left!important}
.wide td:nth-child(3),.wide th:nth-child(3),.wide td:nth-child(2),.wide th:nth-child(2){text-align:left!important}
@media(max-width:600px){.row{grid-template-columns:1fr 40px}.words td:nth-child(2){min-width:220px}.five{gap:5px}.five div{font-size:12px}}"""


def kind(s):
    return np.where(s.beyond,GROUPS[0],np.where(s.found,GROUPS[1],GROUPS[2]))


def ordered(s):
    return s.assign(group=kind(s)).assign(o=lambda x: x.group.map(GROUPS.index),far=lambda x: -(x.place-50).abs()).sort_values(["o","far"],kind="stable")


def dots(s):
    """Average standing of what he bought for every trait: 50 means the same as the other stocks of that morning."""
    at = lambda v: f"{100*(v-LOW)/(HIGH-LOW):.1f}%"
    out = []
    for g in GROUPS:
        on = ordered(s)[lambda x: x.group==g]
        if len(on):
            out.append(f'<h4><em style="background:{TONE[g]}"></em>{g}</h4>')
        for r in on.itertuples():
            out.append(old.row(r.label,f'<u style="left:{at(50)}"></u><s style="left:{at(r.low)};width:{(r.high-r.low):.1f}%;background:{TONE[g]}"></s>'
                               f'<em style="left:{at(r.place)};border-color:{TONE[g]};background:{TONE[g] if r.beyond else "white"}"></em>',f"{r.place:.0f}",
                               f"{r.label}：平均名次 {r.place:.0f}，95% 範圍 {r.low:.0f} 至 {r.high:.0f}；和成交金額相近的股票比是 {r.near:.0f}"))
    out.append(old.row("",f'<small style="left:{at(50)}">50 和其他股票一樣</small><small style="left:{at(93)}">最高 100</small>',""))
    return f'<figure class="rows" role="img" aria-label="買進前一天，他買的股票在同一天所有股票裡的平均名次">{"".join(out)}</figure>'


def fifths(d):
    """How his buying days spread over the five parts of the three weeks around them, by that day's low."""
    n = np.histogram(d.place_low,[0,20,40,60,80,100.001])[0]
    top = n.max()
    names = ("最弱的五分之一","偏弱","中間","偏強","最強的五分之一")
    return n,('<figure role="img" aria-label="買進日當天的最低點，在前後三週裡的強弱分布"><figcaption>買進那天，盤中跌得比前後三週的其他日子深嗎？</figcaption>'
              f'<p>把買進日和前後各十個交易日放在一起，照「當天最低點比前一天收盤低多少」排序。如果他不挑日子，每一格應該差不多，都是 {len(d)/5:.0f} 天左右。</p>'
              '<div class="five">'+"".join(f'<div><b>{k} 天</b><i style="height:{120*k/top:.0f}px"></i>{w}</div>' for k,w in zip(n,names))+"</div></figure>")


def traits(s):
    return table(["條件","他買的","同一天其他股票","名次","95% 範圍","成交金額相近時","判斷"],
                 [[r.label,SHOW[r.key](r.own),SHOW[r.key](r.rest),f"{r.place:.0f}",f"{r.low:.0f} 至 {r.high:.0f}",f"{r.near:.0f}",r.group] for r in ordered(s).itertuples()])


def market(a):
    a = a.set_index(["key","part"])
    unit = lambda v: point(v)+"%"
    return table(["大盤","買進日的中位數","平均名次","95% 範圍","2026 年 9 月以前","2026 年 10 月以後"],
                 [[label,unit(a.loc[(k,"全部"),"value"]),f'{a.loc[(k,"全部"),"mean"]:.0f}',f'{a.loc[(k,"全部"),"low"]:.0f} 至 {a.loc[(k,"全部"),"high"]:.0f}',
                   f'{a.loc[(k,"9 月以前"),"mean"]:.0f}',f'{a.loc[(k,"10 月以後"),"mean"]:.0f}'] for k,label in q.MARKET.items()])


def after(c, way):
    x = c[(c.way==way) & (c.part=="全部")]
    return table(["抱幾個交易日","筆數","他買的","最像的五檔","相差","95% 範圍","贏過的比例","0050"],
                 [[f"{r.days} 日",r.events,point(r.own)+"%",point(r.peer)+"%",point(r.gap),f"{point(r.low)} 至 {point(r.high)}",f"{r.better:.0f}%",point(r.etf)+"%"] for r in x.itertuples()])


def every(x, e):
    """The full list, newest first."""
    back = e.set_index(["stock","bought"])
    rows = []
    for r in x.sort_values(["day","stock"],ascending=[False,True]).itertuples():
        g = back.loc[(r.stock,r.day)]
        price = "" if pd.isna(r.price) else f" {r.price:g} 元"
        rows.append([r.day,f"{r.name} {r.stock}",("加碼" if r.act=="add" else "買進")+price,r.clock if isinstance(r.clock,str) else "—",r.grade if isinstance(r.grade,str) else "—",
                     r.shown,r.how,point(r.gain)+"%",point(g.gross_20)+"%" if pd.notna(g.gross_20) else "未滿",point(g.gap_20) if pd.notna(g.gap_20) else "—"])
    return table(["買進日","股票","做法","時間","會員","第一次秀出","日期根據","秀出時賺賠","之後 20 日","比相似股多"],rows)


def that_day(x):
    """Added after the verdict: what each stock did on the day he bought it, against the last close before, dividends and rights taken out."""
    b = pd.read_csv(q.s.CACHE/"prices.csv",usecols=["stock_id","trade_date","adj_open","adj_high","adj_low","adj_close"],dtype={"stock_id":str},parse_dates=["trade_date"])
    b = b[b.stock_id.isin(x.stock) & b.adj_close.gt(0)].sort_values(["stock_id","trade_date"])
    before = b.groupby("stock_id").adj_close.shift()
    b = b.assign(middle=(b.adj_high+b.adj_low)/2,**{k:100*(b["adj_"+k]/before-1) for k in ("open","high","low","close")}).set_index(["stock_id","trade_date"])
    return x.join(b[["middle","open","high","low","close"]],on=["stock","day"])


def beside(x):
    """Added after the verdict: his purchases next to the five look-alikes of the same day, all measured from the middle of that day.
    won: ahead when the slip was first shown; down, up: touched the limit that day; full: closed at the upper limit."""
    m,f = q.setup()
    x = x.assign(t=m.days.get_indexer(x.day),j=m.ids.get_indexer(x.stock))
    rows = []
    for r in x.itertuples():
        if f.ready[r.t-1,r.j]:
            then = m.days.searchsorted(r.shown,side="right")-1
            rows += [dict(his=k==r.j,stock=m.ids[k],day=r.day,then=m.last[then,k]) for k in (r.j,*q.s.look_alikes(m,f,r.t-1,r.j,q.banned(x,m,r.t)))]
    d = that_day(pd.DataFrame(rows)).dropna(subset=["close"])
    return 100*d.assign(won=d.then>d.middle,down=d.low<=-9.5,up=d.high>=9.5,full=d.close>=9.5).groupby("his")[["won","down","up","full"]].mean()


def stopped(x, limit=.10, days=q.HOLD):
    """Added after the verdict: purchases that fell ten percent below their cost, his own stop, within twenty trading days after.
    Cost is the price he wrote, else the middle of the day. Returns how many did, and how many had the full twenty days."""
    b = pd.read_csv(q.s.CACHE/"prices.csv",usecols=["stock_id","trade_date","low","high","close","adj_low","adj_close"],dtype={"stock_id":str},parse_dates=["trade_date"])
    b = {k:g.set_index("trade_date").sort_index() for k,g in b[b.stock_id.isin(x.stock) & b.adj_low.gt(0)].groupby("stock_id")}
    hit = full = 0
    for r in x.itertuples():
        g = b[r.stock]
        i = g.index.get_loc(r.day)
        now,later = g.iloc[i],g.iloc[i+1:i+1+days]
        cost = (r.price if np.isfinite(r.price) else (now.high+now.low)/2)*now.adj_close/now.close
        if len(later)==days:
            full += 1
            hit += bool((later.adj_low<=(1-limit)*cost).any())
    return hit,full


def hours(x):
    """When he wrote the time on the slip: before 9:15, until 10:30, later."""
    t = x.clock.dropna().astype(str).str.extract(r"(\d{1,2}):(\d\d)").astype(float)
    m = 60*t[0]+t[1]
    return len(m),int((m<9*60+15).sum()),int(((m>=9*60+15) & (m<=10*60+30)).sum()),int((m>10*60+30).sum())


def link(words, video, second):
    return f"[{words}](https://www.youtube.com/watch?v={video}&t={second}s)"


SAID = f"""- **買在跌停板。** 2026 年 5 月 6 日{link("發給大家的訊息","SAeQS3Ynw80",895)}寫著：「我習慣跌停的時候買股票」，並舉旺宏、華星光為例，「都買在跌停板本波最低點」。
- **不然就買在突破頸線之前。** 2026 年 6 月 24 日{link("節目","qDmtbVAi328",650)}裡他說，自己不是買在跌停板，就是買在起漲前、頸線突破前。這兩個點都沒買到，看到訊號出來才用市價買。
- **開盤就買。** 2025 年 10 月 9 日{link("節目","FZtSgFvpeig",1560)}裡，他談景碩的買進時間：「就是在開盤，絕對不是拉上來」，也不是漲停才去追。"""


def titled(x):
    """Added after the design: when a stream title named each stock, in trading days from the purchase, within twenty days on either side."""
    info = pd.read_csv(q.s.CACHE/"stocks.csv",dtype=str)
    names = {re.sub(r"[-*].*$","",n).strip():k for k,n in zip(info.stock_id,info.name) if isinstance(n,str)}
    days = pd.DatetimeIndex(pd.read_csv(q.s.CACHE/"calendar.csv",parse_dates=["trade_date"]).trade_date)
    at = lambda d: days.searchsorted(d,side="right")-1
    told = {}
    for show in q.s.streams(names):
        for sid in show.stocks:
            told.setdefault(sid,[]).append(at(show.day))
    away = [[k-at(r.day) for k in told.get(r.stock,()) if abs(k-at(r.day))<=20] for r in x.itertuples()]
    return x.assign(before=[any(k<0 for k in a) for a in away],named=[min((k for k in a if k>=0),default=np.nan) for a in away])


def firm(x, d, e):
    """Added after the design: questions 1 and 3 again without the purchases whose date rests on a quote alone."""
    sure = x[x.how!="只有旁邊的盤中報價"]
    days = d[d.day.isin(sure.day)]
    v = e.merge(sure[["stock","day"]],left_on=["stock","bought"],right_on=["stock","day"],suffixes=("","_")).dropna(subset=["gap_20"])
    return q.by_month(days.place_low,days.month),q.by_month(v.gap_20,v.day.dt.strftime("%Y-%m"))


def source(x, slips, streams, undated):
    """How the slips were read, in numbers."""
    how = x.how.value_counts()
    buys = slips[slips.act.isin(["buy","add"])]
    lost = (undated.act=="buy").sum()
    assert streams.slides.notna().all()
    return f"""- **來源。** {len(streams)} 場直播全部讀完，從 {streams.day.min().replace("-","/")} 到 {streams.day.max().replace("-","/")}。每場只取關鍵畫面，相同的合併後剩 {streams.slides.sum():,.0f} 張，用文字辨識找出可能的扣訊單，再逐張用眼睛確認。夾在圖表裡的小簡訊常被讀壞，所以又用殘缺的文字和簡訊旁的金色圓形標誌，把所有畫面再找一遍。
- **筆數。** 找到 {len(buys)} 次買進或加碼。同一檔五個交易日內重複買只算第一次，剩 {len(x)} 筆、{x.stock.nunique()} 檔、{x.day.nunique()} 個買進日。另有 {lost} 次找不到可靠的日期，沒有拿來算。
- **日期怎麼確認。** {how["圖上寫的日期"]} 筆圖上就寫了日期，{how["訊息或他當場說的"]} 筆是訊息或他當場說的，{how["只有旁邊的盤中報價"]} 筆只能靠旁邊的盤中報價推算。
- **報價那天不一定是買進那天。** 他常拿隔天漲停的畫面配昨天的扣訊單，所以沒寫日期的，都再聽一次他當時怎麼說。圖上手寫的日期偶爾也會寫錯，就用股價和節目日期更正。
- **核對。** 另寫一套程式，直接從每日股價重算筆數、十一項價格條件、兩種買法的報酬和每條頸線，結果一致。"""


LIMITS = """- **只看得到他願意秀的單子。** 賺錢的比較容易出現，虧錢的多半看不到。「他買什麼樣的股票」描述的也只是他秀出來的這些。
- **會員分好幾級。** 簡訊標頭有特、尊、親、股、法人班，各級收到的單子和時間不同，沒有人會全部收到。
- **只有一年半，而且多頭居多。** 第一張扣訊單出現在 2025 年 6 月底，9 月起才固定秀。
- **2026 年 10 月以後的單子，訂標準前就看過股價。** 所以分成兩段報告；10 月以後只有十幾筆，參考就好。
- **可能還有漏掉的。** 畫面太小或一閃而過的簡訊，文字和圖形都可能找不到。"""

COMMANDS = """在 backend 目錄執行，須先備妥第三十八、三十九與四十九輪本機快取。

    python -X utf8 research_lin_round49.py
    python -X utf8 research_lin_round49_audit.py
    python -X utf8 research_lin_round49_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round49*.py"
"""


def render():
    a,s,c,n,v = (q.read(k) for k in ("days_summary","stocks_summary","after","necklines_checked","verdict"))
    s["label"] = [LABELS.get(k,w) for k,w in zip(s.key,s.label)]
    slips,streams,undated = (q.read(k) for k in ("slips","streams","undated"))
    x,d,e = (q.read(k,parse_dates=w) for k,w in (("purchases",["day","shown"]),("days",["day"]),("viewer",["bought","day"])))
    v,t = v.set_index("key"),s.set_index("key")
    low = a.set_index(["key","part"]).loc["low"]
    view,club = (c[(c.way==w) & (c.part=="全部")].set_index("days") for w in ("觀眾跟得到的","會員買的"))
    held,far = n[n.part=="驗證用"],view.loc[q.HOLD]
    his,like = (beside(x).loc[k] for k in (True,False))
    early,late,rest = hours(x)[1:]
    told = titled(x)
    same,following,never = (told.named==0).sum(),(told.named==1).sum(),told.named.isna().sum()
    sold = slips[slips.act.isin(["half","out"])]
    hit,full = stopped(x)
    sure_day,sure = firm(x,d,e)
    count,spread = fifths(d)
    have = lambda *k: set(k)
    # what the sentences below say
    assert v.passed.to_dict()==dict(days=False,stocks=True,after=False,necklines=False)
    assert set(t.index[t.beyond])==have("done","bias","gap","rev_high","margin20","foreign5","trust5","ai","volume","amount","r1","r5","r20","top60")
    assert set(t.index[t.found & ~t.beyond])==have("tight","rev_yoy","price","foreign_own","etfs","cap") and set(t.index[~t.found])==have("profit","margins","crowd")
    assert (t.place[t.beyond]>50).all() and t.place["tight"]>50 and t.place["amount"]==t.place.max()
    assert low.loc["全部","high"]>50>low.loc["全部","mean"] and count.max()<2*count.min()
    assert far.gap<0<far.high and far.own<far.etf<far.peer and (view.gap[[5,10,20,40]]<0).all() and abs(view.gap[60])<.5
    assert club.low[5]>0>club.low[q.HOLD] and club.gap[q.HOLD]>0 and sure["mean"]<0<sure["high"]
    assert 100*held.hit.mean()<60<100*(held.hit.sum()+1)/len(held) and (held.miss.round(6)==1).sum()==1
    assert his.down<like.down and his.won>90 and his.full>3*like.full and sure_day["high"]>50 and same+following>.8*len(x)
    share = lambda z: f"{z:.0f}%"
    w = lambda k,col: SHOW[k](t.loc[k,col])
    result = dict(days=("買進當天的大盤最低點，平均名次的 95% 範圍都低於 50，前後兩段也都低於 50",f"名次 {low.loc['全部','mean']:.0f}（{low.loc['全部','low']:.0f} 至 {low.loc['全部','high']:.0f}）"),
                  stocks=("至少一項條件明顯偏離 50、前後兩半方向相同，和成交金額相近的股票比也成立",f"{len(s)} 項裡有 {s.beyond.sum()} 項"),
                  after=(f"隔天開盤跟買、抱 {q.HOLD} 個交易日，和相似股票的差距 95% 範圍都大於零",f"{point(far.gap)} 點（{point(far.low)} 至 {point(far.high)}）"),
                  necklines=("至少 60% 落在前波高低點 1% 以內，而且是隨機價位的兩倍以上",f"{100*held.hit.mean():.0f}%（{len(held)} 條中 {held.hit.sum()} 條），隨機 {held.luck.mean():.0f}%"))
    asked = dict(days="專挑大盤下跌的日子買？",stocks="有明顯的挑股條件？",after="觀眾照著買有優勢？",necklines="頸線可以寫成程式？")
    first,last = x.day.min(),x.day.max()
    start = f"""# 第四十九輪｜強哥叫會員買的，到底是什麼樣的股票？

2026 年 12 月 24 日 · {len(streams)} 場直播秀出的扣訊單 · {len(x)} 筆買進、{x.stock.nunique()} 檔股票（{first:%Y/%m/%d} 到 {last:%Y/%m/%d}）· 四個問題在計算報酬前寫定 · 不是投資建議

**他買的是已經漲上來、成交很大的熱門股，觀眾照著買沒有比較好。** 扣訊單是他發給會員的買賣簡訊，節目裡會秀出來。這輪改用真正叫會員買的日期，取代前幾輪用的直播標題。正式策略和每晚追蹤都不變。

- **買進前一天就已經很強。** 他買的股票前 20 日漲了 {100*t.own["r20"]:.0f}%，同一天其他股票只漲 {100*t.rest["r20"]:.0f}%；比 20 日均線高 {100*t.own["bias"]:.0f}%，其他股票高 {100*t.rest["bias"]:.0f}%（都是中位數）。這和他說的「漲太多、乖離大不要追」相反。
- **觀眾隔天跟著買，{q.HOLD} 個交易日後平均賺 {far.own:.1f}%。** 條件最像的五檔賺 {far.peer:.1f}%，0050 賺 {far.etf:.1f}%。比相似股票少 {abs(far.gap):.1f} 點，但 95% 範圍從少 {abs(far.low):.1f} 點到多 {far.high:.1f} 點，還不能說一定比較差。
- **秀出來的幾乎都是贏的單子。** 第一次秀出來時，{share(his.won)} 已經在賺；同一天條件相似的股票，用同樣算法只有 {share(like.won)}。所以扣訊單不能當成他的勝率。
- **沒看過停損單。** {len(streams)} 場裡找到 {len(sold)} 張賣出簡訊，全部是獲利了結。

## 一、四個問題的答案

{table(["問題","事前訂的標準","結果","通過"],[[asked[k],*result[k],"✓" if v.loc[k,"passed"] else "✗"] for k in asked])}

## 二、他買什麼樣的股票？

把那天早上買得到的同類股票，照每項條件由低到高排，看他買的那檔排在哪裡：0 最低，100 最高，50 代表和其他股票一樣。只用買進前一天就知道的資料。圓點是平均名次，橫條是 95% 範圍。

"""
    second = f"""
- **最明顯的是成交金額。** 他買的股票平常每天成交 {w("amount","own")}元，其他股票是 {w("amount","rest")}元。這一項沒辦法再和「成交金額相近的」比，所以真正多過一關的是 {s.beyond.sum()-1} 項。
- **漲勢都偏強。** 前 1、5、20 日的漲幅、離 20 日均線和離 60 日高點，五項都明顯偏高。
- **說到做到的。** 創 60 日新高、上升缺口、月營收創新高、外資和投信買超、AI 題材。
- **和說的相反的。** 他說漲太多、乖離大不要追，買的卻是乖離偏大的。他說融資暴增是籌碼亂，買的股票前 20 日融資增加 {100*t.own["margin20"]:.0f}%，其他股票幾乎沒增加。
- **只是大型熱門股都有的。** 股價高、外資持股多、主動 ETF 持有、市值大、營收年增率高、震盪幅度大。和成交金額相近的股票比，就看不出差別。
- **看不出來的。** 最近一季有沒有賺錢、毛利率與營益率、同產業有沒有一起大漲。

這和[第三十九輪](lin_round39_20261223.md)從標題看到的一致：他喜歡成交金額大、漲得多、創新高、外資在買的股票。

{traits(s)}

有沒有創新高這類是非題、ETF 檔數和投信買超，列的是平均；其他是中位數。

## 三、他挑什麼日子買？

"""
    third = f"""
{market(a)}

名次的算法和上面一樣，只是改成和前後三週的其他日子比。兩段是照第一次秀出來的日期分的。

他自己的說法有三種：

{SAID}

對照扣訊單，只有「開盤就買」大致符合：

- **買在跌停的不多。** 買進當天碰過跌停的有 {share(his.down)}，條件相似的股票是 {share(like.down)}，沒有比較多。
- **看得到時間的 {early+late+rest} 張簡訊，{early} 張在 9:15 以前。** 另外 {late} 張在 10:30 以前，{rest} 張更晚。
- **買進當天收在漲停的有 {share(his.full)}，相似股票只有 {share(like.full)}。** 他會挑漲停的單子來秀，所以這個比例不能當成選股能力。

## 四、買了之後呢？

**觀眾跟得到的：** 第一次在節目秀出來，隔天開盤買。這時還不知道後來漲跌，不受他挑著秀影響。

{after(c,"觀眾跟得到的")}

**會員買的：** 買進當天收盤價買。因為秀出來的幾乎都是贏的，只能當成上限。

{after(c,"會員買的")}

單位是百分點，不扣成本，兩邊相同。「最像的五檔」是同一天、同一類，而且前一日漲跌、前 20 日漲幅、波動和成交金額最接近的股票。

- **會員的優勢集中在頭幾天。** 抱 5 日比相似股票多 {club.gap[5]:.1f} 點，抱 {q.HOLD} 日只剩 {club.gap[q.HOLD]:.1f} 點，範圍也包含零。
- **去掉只靠報價推日期的，結論一樣。** 觀眾抱 {q.HOLD} 日仍少 {abs(sure["mean"]):.1f} 點（{point(sure["low"])} 至 {point(sure["high"])}）。
- **照他自己的停損，三筆就有一筆該出場。** 他的圖卡都寫「停損設 10%」。已滿 {q.HOLD} 個交易日的 {full} 筆裡，有 {hit} 筆曾跌破成本 10%，但節目沒有秀過停損單。

## 五、他的頸線畫在哪裡？

他常在 K 線圖上標出頸線價位。{len(held)} 條驗證用的頸線裡，{held.hit.sum()} 條落在前波高點或低點的 1% 以內，占 {100*held.hit.mean():.0f}%；隨機價位只有 {held.luck.mean():.0f}%。方向很清楚，但差一條才到 60% 的標準，所以算沒過。

其中一條剛好差 1.00%，原本因為小數誤差沒算進去，看到結果後才更正。不管算不算，都沒過標準。

## 六、標題和真正的買進日差多少？

{len(x)} 筆裡，{same} 筆當天的標題就點名，{following} 筆是下一個交易日，合計 {share(100*(same+following)/len(x))}；只有 {never} 筆在 20 個交易日內都沒點名。所以[第三十八輪](lin_round38_20261223.md)到第四十二輪把標題當成他的選股日，多半只差一天以內，影響不大。

另外有 {told.before.sum()} 筆在買進前 20 個交易日內，標題就已經提過。

第三到六節裡，和相似股票比漲停跌停、簡訊時間、停損和標題的部分，都是看過結果後才補算的，只作說明。

## 七、資料怎麼來，有哪些限制？

{source(x,slips,streams,undated)}
{LIMITS}

**下一步：檢查標題的標籤能不能當賣出訊號。** 使用者補充，他不會秀停損單，只會暗示：標題原本一直標 #某股票，有一天突然不標了，就代表加碼單賣掉或已經出清。先只對日期，三次「獲利出清」之後，標籤確實都消失了。單看標題買賣，[第三十八輪](lin_round38_20261223.md)已經算過，輸給 0050；所以[第五十輪](lin_round50_20261224.md)改問不標之後股票是不是真的比較弱，以及扣訊單買、不標就賣有沒有用。之後再把這輪找到的進場條件寫成規則，用 2012–2024 年檢驗。

"""
    links = """[事前設計](lin_round49/design.md) · [上一輪](lin_round48_20261224.md) · [四項判定](lin_round49/verdict.csv) · [扣訊單](lin_round49/slips.csv) · [沒有日期的](lin_round49/undated.csv) · [每筆買進](lin_round49/purchases.csv) · [買進日的大盤](lin_round49/days.csv) · [大盤統計](lin_round49/days_summary.csv) · [挑股條件](lin_round49/stocks_summary.csv) · [之後的報酬](lin_round49/after.csv) · [觀眾逐筆](lin_round49/viewer.csv) · [會員逐筆](lin_round49/member.csv) · [頸線](lin_round49/necklines.csv) · [頸線檢查](lin_round49/necklines_checked.csv) · [讀過的直播](lin_round49/streams.csv) · [獨立核對](lin_round49/audit.csv)

"""
    REPORT.with_suffix(".md").write_text(start+second+third+links+COMMANDS,encoding="utf8",newline="\n")
    listed = every(q.read("purchases"),q.read("viewer"))
    body = (MD.render(start)+dots(s)+MD.render(second)+spread+MD.render(third)+f'<details class="wide"><summary>打開全部 {len(x)} 筆買進</summary>{MD.render(listed)}</details>'
            +MD.render(links+COMMANDS))
    body = body.replace("<table>",'<div class="scroll words"><table>',1).replace("<table>",'<div class="scroll"><table>').replace('words"><div class="scroll">','words">').replace("</table>","</table></div>")
    REPORT.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 49｜他叫會員買的是什麼股票</title><style>'
        +STYLE+old.CSS+CSS+MORE+"</style></head><body><main>"+body+"</main></body></html>",encoding="utf8",newline="\n")


if __name__=="__main__":
    render()
