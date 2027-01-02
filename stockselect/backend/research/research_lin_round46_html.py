"""Round 46 standalone report. Every figure comes from the saved tables."""
import pandas as pd
from research_lin_round21_html import MD,STYLE,table
from research_lin_round40_html import CSS,pct
from research_lin_round44_html import ETF,EXTRA,WITH,WITHOUT,growth,points,signed
from research_lin_round45_html import KEEP,RULE
import research_lin_round46 as n

REPORT = n.OUT.parent/"lin_round46_20261224"
NAME = dict(neck="破頸線就賣（主要）",bounce="破頸線後等反彈再賣",regain="站回頸線才再買",switch="買賣都看頸線")
MORE = """.growth{margin-right:128px}.scroll{margin:0 0 26px}.pair{display:grid;grid-template-columns:1fr 1fr;gap:28px}.pair>div{min-width:0}.pair p{margin:0;font-weight:700;color:#17363b}
.growth.market{height:360px;margin:18px 118px 44px 58px}.growth .bar{stroke:#cbd8d4;stroke-width:3;stroke-linejoin:miter}.growth .from{stroke-dasharray:5 5}.growth .dot{width:12px;height:12px;margin:-6px;border-radius:50%;box-shadow:0 0 0 2px #fff}
.growth .tag{transform:translate(-100%,-50%);padding-right:14px;color:#17363b;font-size:14px;line-height:20px;text-align:right}.growth .tag .m{display:none}.growth .low{transform:translateX(-50%);padding-top:8px;color:#17363b;font-size:14px}
@media(max-width:800px){.pair{grid-template-columns:1fr;gap:0}}
@media(max-width:600px){.growth{margin-right:108px}.growth.market{height:300px;margin:18px 92px 40px 46px}.growth .tag{font-size:12px;line-height:17px;padding-right:9px}.growth .tag .m{display:inline}.growth .low{font-size:12px}.scroll th:last-child{min-width:34px}}"""


def number(v):
    return f"{v:,.0f}"


def market(x,left,right):
    """TAIEX in the second half of 2026 with both lines, and the days on which either rule left."""
    x = x.assign(season=x.close.rolling(60,min_periods=40).mean(),neck=n.neckline(x.low))
    x = x[x.day>="2026-07-01"].reset_index(drop=True)
    lo,hi = 34500.,50500.
    assert lo<x.low.min() and x.high.max()<hi and lo<x.season.min()
    px = lambda k: 100*k/(len(x)-1)
    y = lambda v: 100*(hi-v)/(hi-lo)
    at = lambda day: int(x.index[x.day==pd.Timestamp(day)][0])
    base = at("2026-07-29")
    start = int(x.index[x.neck==x.low[base]][0])                               # from here on the low of July 29 is the neckline
    assert x.low[base]==x.neck[at(right.day)] and x.close[at(left.day)]==left.close and x.close[at(right.day)]==right.close
    path = lambda v,first=0: "M"+"L".join(f"{px(k):.2f},{y(v[k]):.2f}" for k in range(first,len(x)))
    steps = f"M{px(start):.2f},{y(x.neck[start]):.2f}"+"".join(f"H{px(k):.2f}V{y(x.neck[k]):.2f}" for k in range(start+1,len(x)))
    grid = "".join(f'<line x1="0" x2="100" y1="{y(v):.2f}" y2="{y(v):.2f}"/>' for v in range(35000,50001,5000))
    days = "".join(f"M{px(k):.2f},{y(x.high[k]):.2f}V{y(x.low[k]):.2f}" for k in range(len(x)))
    out = [f'<p class="key"><span><em class="r" style="width:4px;height:16px;border-radius:0;vertical-align:-3px;background:#cbd8d4"></em>當天最高到最低</span></p><figure class="growth market" role="img" aria-label="2026 年 7 月到 12 月的加權指數。季線規則 {left.day.month} 月 {left.day.day} 日出場，收 {number(left.close)} 點；頸線規則 {right.day.month} 月 {right.day.day} 日出場，收 {number(right.close)} 點">'
           f'<svg viewBox="0 0 100 100" preserveAspectRatio="none">{grid}<path class="bar" d="{days}"/><path class="from" stroke="{KEEP}" d="M{px(base):.2f},{y(x.low[base]):.2f}H{px(start):.2f}"/>',
           "".join(f'<path stroke="{colour}" d="{d}"/>' for colour,d in ((WITH,path(x.season)),(KEEP,steps),("#183338",path(x.close)))),"</svg>"]
    out += [f'<span class="y" style="top:{y(v):.1f}%">{number(v)}</span>' for v in range(35000,50001,5000)]
    first = x[x.day.dt.month.ne(x.day.dt.month.shift())]
    out += [f'<span class="x" style="left:{px(k):.1f}%">{d.month} 月</span>' for k,d in first.day.items()]
    out += [f'<span class="end" style="top:{y(v.iloc[-1]):.1f}%"><em style="background:{colour}"></em>{name}</span>' for v,colour,name in ((x.season,WITH,"季線"),(x.close,"#183338","加權指數"),(x.neck,KEEP,"頸線"))]
    out += [f'<span class="dot" style="left:{px(at(e.day)):.1f}%;top:{y(e.close):.1f}%;background:{colour}"></span><span class="tag" style="left:{px(at(e.day)):.1f}%;top:{y(e.close)+down:.1f}%">{name}<br class="m"> {e.day.month}/{e.day.day} 出場<br>收 {number(e.close)}</span>' for e,colour,name,down in ((left,WITH,"季線規則",9),(right,KEEP,"頸線規則",8))]
    out.append(f'<span class="dot" style="left:{px(base):.1f}%;top:{y(x.low[base]):.1f}%;background:{KEEP}"></span><span class="low" style="left:{px(base):.1f}%;top:{y(x.low[base]):.1f}%">7/29 盤中最低 {number(x.low[base])}</span>')
    return "".join(out)+"</figure>"


def render():
    s,v,one,b,etf,cut,state,later,rep = (n.read(k) for k in ("accounts","verdict","single","breaks","fund","split","states","strong_or_weak","reproduced"))
    taiex = n.read("taiex",parse_dates=["day"])
    curve = n.read("curve_2017-26",parse_dates=["day"]).merge(n.p.read("curve_2017-26",parse_dates=["day"])[["day","etf"]],on="day",validate="1:1")
    past,alarms = (pd.read_csv(n.q45.OUT/f"{k}.csv",encoding="utf-8-sig") for k in ("verdict","aftermath"))
    full,P = n.FULL,n.PERIODS
    s = s.set_index(["rule","setting","way","segment"]).sort_index()
    q = lambda way,rule="Q",seg=full,setting="main": s.loc[(rule,setting,way,seg)]
    split = cut[cut.segment==full].set_index(["rule","way","step"]).change
    g,old = v.set_index(["rule","way"]),past.set_index(["rule","way"])
    g["count"] = g[["returns","drawdown","single","sharp"]].sum(axis=1)
    state = state[state.segment=="2012-26"].set_index(["rule","state"])
    later = later.set_index("rule")
    lead = n.read("leaders").query("way=='low' and horizon==20").gap
    fund = etf[etf.segment==full].set_index("way").cagr
    b = b.assign(day=pd.to_datetime(b.day),season_day=pd.to_datetime(b.season_day))
    alone = b.assign(group=b.season_day.fillna(b.day)).drop_duplicates("group")      # breaks within one spell of the season-line rule count once
    before = alone.dropna(subset=["season_day"])
    now = alone.iloc[-1]
    left,right = pd.Series(dict(day=now.season_day,close=now.season_close)),pd.Series(dict(day=now.day,close=now.close))
    alarms = len(alarms[["account","start"]].drop_duplicates())
    lower = {h: (int((alone[f"after_{h}"].dropna()<0).sum()),int(alone[f"after_{h}"].notna().sum())) for h in (20,60)}
    usual = {h: 100*(taiex.close.shift(-h)/taiex.close-1)[taiex.day>="2012-01-01"].dropna().lt(0).mean() for h in (20,60)}
    a,k,a2,k2 = q("now"),q("neck"),q("now","E2"),q("neck","E2")
    few = lambda r: state.loc[(r,"held")]
    signals = {r: n.read("states").query("rule==@r and state=='above' and segment in ['2017-23','2024-26']").trades.sum() for r in RULE}
    other = {r: [q(w,r).change_now for w in n.DRAWN] for r in RULE}
    size = {(r,c): q("neck",r,full,f"slots{c}").change_now for r in RULE for c in (5,20)}
    # what the sentences below say
    assert not v.passed.any() and g.loc[("Q","neck"),"count"]==0 and g.loc[("E2","neck"),"count"]==3 and not g.loc[("E2","neck"),"drawdown"]
    assert [t for t in P if q("neck","E2",t).mdd_change_now<-1]==["2012-16","2017-23"] and all(q("neck","E2",t).change_now>0 for t in P) and k.change_now<0
    assert q("neck",seg="2012-16").change_now>0>max(q("neck",seg=t).change_now for t in ("2017-23","2024-26"))
    assert len(alone)==10 and len(before)==9 and alarms==92 and before.earlier.min()==1 and before.earlier.max()==39 and lower=={20:(8,10),60:(4,9)}
    assert all(q("neck",r).change_none>1 for r in RULE) and all(q("bounce",r).cagr<q("neck",r).cagr for r in RULE) and all(q("switch",r).mdd<q("neck",r).mdd-5 and q("switch",r).cagr<q("neck",r).cagr for r in RULE)
    assert all(few("Q")["mean"]<state.loc[("Q","above"),"mean"] and x<0 for x in other["Q"]) and min(other["E2"])>0 and size[("Q",5)]<0 and size[("Q",20)]<0 and min(size[("E2",c)] for c in (5,20))>0
    assert [(r,t) for r in RULE for t in P if q("neck",r,t).change_none<0]==[("E2","2012-16")]
    assert fund["none"]>fund["neck"]>fund["now"] and signals["E2"]<.5*signals["Q"]
    assert g.loc[("Q","low"),"count"]==g.loc[("E2","low"),"count"]==1 and g.loc[("Q","low"),"beaten"]>95>g.loc[("E2","low"),"beaten"]>90 and q("low").change_now<0
    assert later.better_60.Q>.6*later.spells_60.Q and later.better_60.E2<.5*later.spells_60.E2
    assert (len(lead),(lead>0).sum())==(10,6) and 0<lead.mean()<.5
    assert g.loc[("E2","neck"),"worst_spell"]=="2023-08-10" and 0<g.loc[("E2","neck"),"worst_change"]<.3*k2.change_now
    assert rep.path_gap.max()<1e-12 and rep.account_gap.max()<1e-9
    span = lambda t: t.replace("-","–")
    date = lambda d: f"{d.year}/{d.month}/{d.day}"
    change = lambda x: "—" if pd.isna(x) else signed(x)
    periods = lambda r: table([RULE[r],"看季線","看頸線","都不賣","回檔：看季線","回檔：看頸線","回檔：都不賣"],[[span(t),*(pct(q(w,r,t).cagr) for w in ("now","neck","none")),*(pct(q(w,r,t).mdd) for w in ("now","neck","none"))] for t in (*P,full)])
    parts = table(["和都不賣比，每年差幾點","賣掉本身","空出來的錢買新股票"],[[f"{RULE[r]}・{name}",*(signed(split[(r,w,t)]) for t in ("sale","reuse"))] for r in RULE for w,name in (("now","看季線"),("neck","看頸線"))])
    history = table(["跌破頸線","加權收盤","季線規則早幾天賣","20 天後","60 天後","120 天後"],[[date(x.day),number(x.close),"沒有先賣" if pd.isna(x.earlier) else f"{x.earlier:.0f}",*(change(x[f"after_{h}"]) for h in (20,60,120))] for _,x in alone.iterrows()])
    ways = table(["和看季線比，差幾點","研究基準：每年","最大回檔","過幾項","正式策略：每年","最大回檔","過幾項"],[[NAME[w],*(c for r in RULE for c in (signed(q(w,r).change_now),signed(q(w,r).mdd_change_now),g.loc[(r,w),"count"]))] for w in NAME])
    again = table(["大盤轉弱時","研究基準：每年","最大回檔","贏過抽籤","正式策略：每年","最大回檔","贏過抽籤"],[
        ["全部賣掉",*(c for r in RULE for c in (pct(q("now",r).cagr),pct(q("now",r).mdd),"—"))],
        ["留強賣弱，用收盤找低點（上一輪）",*(c for r in RULE for c in (pct(earlier(r).cagr),pct(earlier(r).mdd),f'{old.loc[(r,"neck"),"beaten"]:.1f}%'))],
        ["留強賣弱，用盤中最低（這次）",*(c for r in RULE for c in (pct(q("low",r).cagr),pct(q("low",r).mdd),f'{g.loc[(r,"low"),"beaten"]:.1f}%'))]])

    start = f"""# 第四十六輪｜大盤破頸線才出場：研究基準變差，正式策略多賺但沒過關

2026 年 12 月 24 日・電子股 2012 至 2026 年・十格帳戶，已扣成本・不是投資建議

**兩套規則都先不改，大盤轉弱照舊看季線。** 強哥說，大盤頸線沒破就是多頭，破了一定要跑。我們一直用季線代替頸線，這輪第一次直接測他的規則：等加權指數收盤跌破頸線，才把股票全部賣掉。2017–26 年的結果，兩套規則剛好相反：

- **研究基準變差。** 每年賺 {pct(k.cagr)}，看季線是 {pct(a.cagr)}。最大回檔 {pct(k.mdd)}，看季線是 {pct(a.mdd)}。
- **正式策略多賺，但風險沒過關。** 每年賺 {pct(k2.cagr)}，看季線是 {pct(a2.cagr)}，三個時期都比較高。四項標準過了三項，沒過的是回檔：事前訂好每個時期最多只能深 1 點，結果 2012–16 年深 {points(q("neck","E2","2012-16").mdd_change_now)}，2017–23 年深 {points(q("neck","E2","2017-23").mdd_change_now)}。
- **上一輪有一句話要更正。** 照強哥的方法挑出來留的股票，其實比抽籤好，見第五節。但帳戶成績還是沒過關，做法不變。

## 一、頸線怎麼畫，和季線差在哪

- **頸線**：120 到 20 個交易日前，加權指數盤中最低的那一點。收盤跌到它下面才算破；盤中跌破、收盤站回不算。
- **為什麼這樣畫**：他反覆說的 39,384，就是 7 月 29 日的盤中最低點。11 月 6 日盤中跌到 37,837、收 39,701，他在 11 月 9 日仍說頸線沒破。往前看多久，他沒有說，是我們訂的。
- **季線規則（現行）**：加權和電子股指數都收在 60 日均線下，隔天全部賣掉。
- 買進條件兩邊一樣：加權要在季線上。

今年下半年就是一個例子：

"""
    second = f"""
季線規則 {left.day.month} 月 {left.day.day} 日就出場，加權收 {number(left.close)} 點。頸線到 {right.day.month} 月 {right.day.day} 日才破，收 {number(right.close)} 點，晚了 {now.earlier:.0f} 個交易日，低了 {100*(1-right.close/left.close):.0f}%。

過去也多半如此。2012 年以來跌破頸線 {len(alone)} 次（同一波連續跌破只算一次），其中 {len(before)} 次季線規則早就先賣了，早 {before.earlier.min():.0f} 到 {before.earlier.max():.0f} 個交易日。反過來，季線規則一共賣過 {alarms} 次，另外 {alarms-len(before)} 次頸線都沒破。

## 二、為什麼兩套規則相反

一塊錢從 2017 年放到 2026 年 12 月 18 日，會變成幾倍。帳戶看 1,000 種買進順序的中位數：

"""
    third = f"""
{parts}

- **研究基準靠換股賺錢，早點賣比較好。** 看季線雖然常賣錯，但錢很快空出來，買新股票每年多賺 {points(split[("Q","now","reuse")])}。改看頸線，換股只多賺 {points(split[("Q","neck","reuse")])}。
- **正式策略賣錯的代價大，換股又補不回來。** 看季線時，賣掉本身每年少 {points(split[("E2","now","sale")])}，換股只補回 {points(split[("E2","now","reuse")])}。它可買的訊號，不到研究基準的一半。
- **所以正式策略多賺的部分，不能太相信。** 它的 AI 名單是事後挑的，本來就是後來大漲的公司，抱久一點當然好看。好處也很集中：只要把 2023 年 8 月那一次改回看季線，每年多賺的就從 {points(k2.change_now)}剩下 {points(g.loc[("E2","neck"),"worst_change"])}。

三個時期分開看：

{periods("Q")}

{periods("E2")}

以上是各自的中位數。文中說「多幾點、少幾點」，是同一種買進順序相減後的中位數，和直接相減會差一點。

## 三、強哥的三句話，對了多少

以下是自動翻譯字幕的意思，不是逐字。

1. **[跌破頸線一定要跑](https://www.youtube.com/watch?v=7w9q4gPdaQE&t=330s)：比不跑好。** 和大盤再差都不賣比，2017–26 年研究基準每年多 {points(k.change_none)}，正式策略多 {points(k2.change_none)}；只有正式策略在 2012–16 年少 {points(q("neck","E2","2012-16").change_none)}。但不能排除運氣：把賣出日期一起隨便移動 200 次，研究基準的真實日期只贏過 {g.loc[("Q","neck"),"beaten"]:.1f}%，正式策略贏過 {g.loc[("E2","neck"),"beaten"]:.1f}%。
2. **[跌破後，反彈都要賣](https://www.youtube.com/watch?v=kN9oUD5bpSk&t=201s)：一個月內說得通，三個月後看不出來。** {lower[20][1]} 次跌破，20 個交易日後有 {lower[20][0]} 次更低，平常只有 {usual[20]:.0f}% 的機會更低。60 個交易日後，{lower[60][1]} 次裡剩 {lower[60][0]} 次更低。特地等反彈再賣，也沒有比隔天就賣好。
3. **[頸線沒破就是多頭](https://www.youtube.com/watch?v=DA4u90lqfjQ&t=545s)：不能拿來當買進理由。** 季線下、頸線沒破時買的股票，研究基準平均每筆賺 {pct(few("Q")["mean"])}，在季線上買是 {pct(state.loc[("Q","above"),"mean"])}。帳戶如果這種時候也照買，最大回檔會變成 {pct(q("switch").mdd)}；正式策略也會變成 {pct(q("switch","E2").mdd)}。

每次跌破頸線之後，加權指數漲跌幾 %（天數都是交易日）：

{history}

## 四、換別的做法，也都沒過關

{ways}

- **頸線換別種畫法**：改用收盤最低點，或改看 60 到 10 天前、120 到 10 天前，研究基準都是每年少 {abs(max(other["Q"])):.1f} 到 {points(min(other["Q"]))}，正式策略都是多 {min(other["E2"]):.1f} 到 {points(max(other["E2"]))}。
- **帳戶改成五格或二十格**：研究基準每年少 {abs(size[("Q",5)]):.1f} 和 {points(size[("Q",20)])}，正式策略多 {size[("E2",5)]:.1f} 和 {points(size[("E2",20)])}。
- **直接買賣 0050**：兩種規則都不如一直抱著。含息每年 {pct(fund["none"])}，看頸線剩 {pct(fund["neck"])}，看季線剩 {pct(fund["now"])}。

四項標準是：三個時期報酬都不能輸；每個時期的回檔不能深超過 1 點；把任何一次改回看季線後仍不輸；真實的賣出日期要贏過 95% 的隨機日期。

## 五、更正第四十五輪

[上一輪](lin_round45_20261224.md)說，照強哥的方法留下「自己低點沒破」的股票，沒有比抽籤好。**這句話要改。** 當時用收盤價找低點，但他看的是盤中最低點。改用盤中最低點重算，2017–26 年是：

{again}

- **不能再說「沒有比抽籤好」。** 換成他的畫法，研究基準留下的股票贏過 {g.loc[("Q","low"),"beaten"]:.1f}% 的抽籤，正式策略贏過 {g.loc[("E2","low"),"beaten"]:.1f}%。
- **但也還不能說有用。** 大盤轉弱 60 個交易日後，研究基準留下的股票 {later.spells_60.Q:.0f} 次裡有 {later.better_60.Q:.0f} 次漲得比較多，正式策略 {later.spells_60.E2:.0f} 次只有 {later.better_60.E2:.0f} 次。[第十三輪](lin_round13_20261221.md)的「大盤破頸線時，買守住低點的電子股」也用他的畫法重算：20 個交易日後，{len(lead)} 次只贏 {(lead>0).sum()} 次，平均多 {points(lead.mean())}。這兩項是看過結果後才補查的。
- **做法不變。** 研究基準留強賣弱仍比全部賣掉每年少 {points(q("low").change_now)}；正式策略多 {points(q("low","E2").change_now)}，但 2017–23 年回檔深 {points(q("low","E2","2017-23").mdd_change_now)}。兩套都只過四項標準中的一項。

## 六、結果可不可靠

- **重現舊結果**：「看季線」和「都不賣」的帳戶，和第四十四輪完全相同。每種做法、每筆交易，也都和逐日模擬相同。
- **獨立重算**：另寫一個最直白的程式重算交易、帳戶和移動日期，結果一致。
- **大盤資料**：加權指數的最高、最低價，抽查 126 天都和證交所相同。
- **樣本很少**：15 年只有 {len(alone)} 次跌破，一兩次就能改變結論。
- **他看圖畫線，不一定照固定天數。** 程式只能模仿一部分。歷史也已經看過很多次，任何改進都要靠之後的前瞻紀錄確認。

## 七、下一步

**第四十七輪：正式策略多賺的 {points(k2.change_now)}，是頸線規則好，還是名單事後挑的？** 做法是換成事前就能選出來、和 AI 名單差不多大的名單，重做同樣的比較。大部分名單都是看頸線比較好，這條規則才值得進前瞻紀錄；只有 AI 名單比較好，就放掉。

[事前設計](lin_round46/design.md) · [上一輪](lin_round45_20261224.md) · [全部帳戶](lin_round46/accounts.csv) · [四項檢查](lin_round46/verdict.csv) · [移動日期](lin_round46/sets.csv) · [逐次改回看季線](lin_round46/single.csv) · [每次跌破](lin_round46/breaks.csv) · [買進時的大盤狀態](lin_round46/states.csv) · [好處拆解](lin_round46/split.csv) · [重查第十三輪](lin_round46/leaders.csv)

於 backend 目錄重現，約六分鐘，需要第四十三到四十五輪在 `.local` 裡的快取。

    python -X utf8 research_lin_round46.py --workers 6
    python -X utf8 research_lin_round46_html.py
    python -X utf8 -m unittest tests.test_research_lin_round46
"""
    text = start+second.lstrip("\n")+third.lstrip("\n")
    REPORT.with_suffix(".md").write_text(text,encoding="utf8")
    lines = lambda r,*keys: tuple(dict(etf=("etf",ETF,"0050"),none=(f"{r}_none",WITHOUT,"都不賣"),neck=(f"{r}_neck",KEEP,"看頸線"),now=(f"{r}_now",WITH,"看季線"))[w] for w in keys)
    pair = f'<div class="pair"><div><p>研究基準</p>{growth(curve,lines("Q","etf","none","neck","now"))}</div><div><p>正式策略</p>{growth(curve,lines("E2","etf","now","none","neck"))}</div></div>'
    body = (MD.render(start)+market(taiex,left,right)+MD.render(second)+pair+MD.render(third)).replace("<table",'<div class="scroll"><table').replace("</table>","</table></div>")
    REPORT.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 46｜大盤破頸線才出場</title><style>'
        +STYLE+CSS+EXTRA+MORE+"</style><body><main>"+body+"</main></body></html>",encoding="utf8")


def earlier(rule):
    """Round 45's own account, with the lows taken from closing prices."""
    s = pd.read_csv(n.q45.OUT/"accounts.csv",encoding="utf-8-sig")
    return s[(s.rule==rule)&(s.setting=="main")&(s.way=="neck")&(s.segment==n.FULL)].iloc[0]


if __name__=="__main__":
    render()
