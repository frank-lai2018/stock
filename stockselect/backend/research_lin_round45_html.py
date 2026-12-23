"""Round 45 standalone report. Every figure comes from the saved tables."""
import pandas as pd
from research_lin_round21_html import MD,STYLE,table
from research_lin_round40_html import CSS,pct
from research_lin_round44_html import ETF,EXTRA,WITH,WITHOUT,growth,points,signed
import research_lin_round45 as n

REPORT = n.OUT.parent/"lin_round45_20261224"
KEEP = "#0f8a6b"
NAME = dict(neck="跌破低點（強哥）",line="跌破季線",loss="賠錢",gain20="賺不到兩成",behind="比電子股弱",sold="外資在賣")
RULE = dict(Q="研究基準",E2="正式策略")
LOTS = """.lots{margin:18px 0 30px;font-size:15px}.lots p{margin:18px 0 26px;font-weight:700;color:#17363b}.lots div{display:grid;grid-template-columns:172px 1fr 60px;column-gap:14px;align-items:center}.lots b{font-weight:400;text-align:right;color:#17363b}
.lots i{position:relative;display:block;height:34px;font-style:normal}.lots i *{position:absolute}.lots s{top:12px;height:10px;border-radius:4px;background:#d5dfdc}.lots u{top:0;bottom:0;width:2px;margin-left:-1px;background:#2a78d6}
.lots em{top:11px;width:12px;height:12px;margin-left:-6px;border-radius:50%;background:#0f8a6b;box-shadow:0 0 0 2px #fff}.lots small{bottom:100%;transform:translateX(-50%);white-space:nowrap;color:#17363b;font-size:13px;line-height:20px}
.growth{margin-right:128px}.scroll{margin:0 0 26px}
@media(max-width:600px){.lots div{grid-template-columns:112px 1fr 46px;column-gap:8px;font-size:13px}.growth{margin-right:108px}.scroll th:last-child{min-width:36px}}"""


def lots(v,band):
    """The real choice against 200 draws by lot, with selling everything as the line to beat."""
    lo,hi = 21.,32.5
    at = lambda x: 100*(x-lo)/(hi-lo)
    assert lo<min(band.low.min(),v.real.min()) and max(band.high.max(),v.real.max(),v.everything.max())<hi
    out = ['<p class="key"><span><em class="r"></em>用抽籤決定留誰（200 次裡中間九成）</span><span><em style="background:#0f8a6b"></em>照這種分法留</span><span><em class="r" style="width:2px;height:16px;border-radius:0;vertical-align:-3px;background:#2a78d6"></em>全部賣掉</span></p>',
           f'<figure class="lots" role="img" aria-label="2017 至 2026 年每年報酬。{"；".join(f"{RULE[x.rule]}{NAME[x.way]} {pct(x.real)}，贏過 {x.beaten:.0f}% 的抽籤" for x in v.itertuples())}">']
    for rule,rows in v.groupby("rule",sort=False):
        out.append(f"<p>{RULE[rule]}</p>")
        for k,x in enumerate(rows.itertuples()):
            b = band.loc[(rule,x.way)]
            top = f'<small style="left:{at(x.everything):.1f}%">全部賣掉 {pct(x.everything)}</small>' if k==0 else ""
            out.append(f'<div title="{NAME[x.way]}：{pct(x.real)}；抽籤 {pct(b.low)} 到 {pct(b.high)}，中間值 {pct(x.drawn)}"><span>{NAME[x.way]}</span><i><u style="left:{at(x.everything):.1f}%"></u>{top}<s style="left:{at(b.low):.1f}%;width:{at(b.high)-at(b.low):.1f}%"></s><em style="left:{at(x.real):.1f}%"></em></i><b>{pct(x.real)}</b></div>')
    return "".join(out)+"</figure>"


def render():
    s,v,e,cut,draw,rep = (n.read(k) for k in ("accounts","verdict","strong_or_weak","split","draws","reproduced"))
    curve = n.read("curve_2017-26",parse_dates=["day"])[["day","Q_now","Q_neck","Q_none"]].merge(n.p.read("curve_2017-26",parse_dates=["day"])[["day","etf"]],on="day",validate="1:1")
    full,P = n.FULL,n.PERIODS
    s = s.set_index(["rule","setting","way","segment"]).sort_index()
    q = lambda way,rule="Q",seg=full,setting="main": s.loc[(rule,setting,way,seg)]
    split = cut.set_index(["rule","way","step","segment"]).change
    e,g = e.set_index(["rule","way"]),v.set_index(["rule","way"])
    band = draw[(draw.set>=0)&(draw.segment==full)].groupby(["rule","way"]).cagr.quantile([.05,.95]).unstack().set_axis(["low","high"],axis=1)
    g["count"] = g[["returns","drawdown","single","sharp"]].sum(axis=1)
    a,k,off = (q(w) for w in ("now","neck","none"))
    a2,k2 = q("now","E2"),q("neck","E2")
    x,x2,near = e.loc[("Q","neck")],e.loc[("E2","neck")],g.loc[("E2","gain20")]
    # what the sentences below say
    assert not v.passed.any() and v["sharp"].sum()==0 and g["count"].max()==1 and g.loc[("Q","neck"),"count"]==g.loc[("E2","neck"),"count"]==0 and near["count"]==1 and near.returns
    assert round(a2.cagr,1)==round(k2.cagr,1) and k.change_now<0 and all(q(w,"Q").change_now<.005 for w in NAME)
    assert x.better_60<x.spells_60/2 and x2.better_60<x2.spells_60/2 and x.gap_20>0>x.gap_60 and x2.gap_20<0 and x2.gap_60<0
    assert abs(split[("Q","neck","sale",full)]-split[("Q","now","sale",full)])<.1 and split[("Q","neck","reuse",full)]<.55*split[("Q","now","reuse",full)]
    assert q("neck",seg="2012-16").change_now>0>max(q("neck",seg=t).change_now for t in ("2017-23","2024-26"))
    assert all(q("gain20","E2",t).change_now>0 for t in P) and near.worst_change<0 and near.drawn>near.everything and [t for t in P if q("gain20","E2",t).mdd_change_now<-1]==["2012-16"]
    assert max(g.loc[(r,"sold"),"beaten"] for r in RULE)<5 and rep.path_gap.max()<1e-12 and rep.account_gap.max()<1e-9
    five = {(r,c): q("neck",r,full,f"slots{c}").change_now for r in RULE for c in (5,20)}
    assert max(five[("Q",c)] for c in (5,20))<0<min(five[("E2",c)] for c in (5,20))
    held = n.read("aftermath").query("rule=='Q' and way=='gain20'")
    assert .75<held.weak.sum()/(held.weak+held.strong).sum()<.85
    # round 46 found that he reads the low of the day; this report took the lows from closing prices
    low = [pd.read_csv(n.OUT.parent/"lin_round46"/f"{k}.csv",encoding="utf-8-sig") for k in ("accounts","verdict","strong_or_weak")]
    low = [x[x.way=="low"].set_index("rule") for x in (low[0][(low[0].setting=="main")&(low[0].segment==full)],*low[1:])]
    fixed,test,then = low
    lead = pd.read_csv(n.OUT.parent/"lin_round46"/"leaders.csv",encoding="utf-8-sig").query("way=='low' and horizon==20").gap
    assert (test[["returns","drawdown","single","sharp"]].sum(axis=1)==1).all() and not test.passed.any() and test.beaten.Q>95>test.beaten.E2>90 and then.better_60.Q>.6*then.spells_60.Q and fixed.change_now.Q<0
    span = lambda t: t.replace("-","–")
    two = lambda x,y: f"{abs(x):.1f} 和 {points(y)}"
    compare = lambda r: table([RULE[r],"全賣","留強賣弱","都不賣","回檔：全賣","回檔：留強賣弱","回檔：都不賣"],[[span(t),*(pct(q(w,r,t).cagr) for w in ("now","neck","none")),*(pct(q(w,r,t).mdd) for w in ("now","neck","none"))] for t in (*P,full)])
    kinds = lambda r: table([f"{RULE[r]}：什麼樣的股票賣掉",*(span(t) for t in (*P,full)),"通過幾項"],[[NAME[w],*(signed(q(w,r,t).change_now) for t in (*P,full)),g.loc[(r,w),"count"]] for w in NAME])

    start = f"""# 第四十五輪｜大盤轉弱時只賣弱的、留強的：沒有比全部賣掉好

2026 年 12 月 24 日・電子股 2012 至 2026 年・十格帳戶，已扣成本・不是投資建議

**大盤轉弱時照舊全部賣掉，研究基準和正式策略都不改。** 強哥常說，大盤跌破頸線時，自己低點沒破的股票比較強，會先領漲下一波。照這個說法留強賣弱，研究基準 2017–26 年每年賺 {pct(k.cagr)}，全部賣掉是 {pct(a.cagr)}。正式策略兩種做法都是 {pct(k2.cagr)}，但留強賣弱的最大回檔深 {points(k2.mdd_change_now)}。

**更正（[第四十六輪](lin_round46_20261224.md)補查）：** 這份報告用收盤價找低點，但強哥看的是盤中最低點。改用盤中最低點重算，研究基準每年 {pct(fixed.cagr.Q)}，正式策略 {pct(fixed.cagr.E2)}，兩套都還是只過四項標準中的一項，所以照舊全部賣掉。但原本說「留下的股票沒有比抽籤好」是錯的：照他的畫法，研究基準贏過 {test.beaten.Q:.1f}% 的抽籤，正式策略贏過 {test.beaten.E2:.1f}%。

以下都是原本用收盤價找低點的結果：

- **沒破低點的股票，後來沒有比較會漲。** 大盤轉弱後 60 個交易日，研究基準 {x.spells_60:.0f} 次裡只贏 {x.better_60:.0f} 次，正式策略 {x2.spells_60:.0f} 次裡只贏 {x2.better_60:.0f} 次。
- **比用抽籤決定留誰還差。** 研究基準照強哥的方法，只贏過 {g.loc[("Q","neck"),"beaten"]:.0f}% 的抽籤結果；正式策略贏過 {g.loc[("E2","neck"),"beaten"]:.0f}%。
- **另外五種分法也沒過關。** 最接近的是正式策略「賺不到兩成就賣」，每年多 {points(q("gain20","E2").change_now)}，但四項標準只過一項。

## 一、留強賣弱和全部賣掉，差多少

- **大盤轉弱**：加權和電子股指數收盤都在 60 日均線（季線）下。買進和其他賣出規則都不變。
- **弱**：跌破自己的低點。先找加權在 120 到 20 個交易日前收盤最低的那天，再看個股在那天前後三天內的最低收盤。之後只要收在那個價位或以下，隔天就賣，其他繼續抱。

研究基準一塊錢從 2017 年放到 2026 年 12 月 18 日，會變成幾倍。帳戶看 1,000 種買進順序的中位數：

"""
    second = f"""
{compare("Q")}

{compare("E2")}

上表是各自的中位數；文中說「多幾點、少幾點」，是同一種買進順序相減後的中位數，所以和直接相減會差一點。

- **研究基準只有最早那五年比較好。** 2012–16 年每年多 {points(q("neck",seg="2012-16").change_now)}，之後兩段每年少 {two(q("neck",seg="2017-23").change_now,q("neck",seg="2024-26").change_now)}。
- **正式策略有好有壞。** 2017–23 年報酬少 {points(q("neck","E2","2017-23").change_now)}，最大回檔卻深了 {points(q("neck","E2","2017-23").mdd_change_now)}。

## 二、為什麼留強沒有用

- **賣掉的代價一樣，換股的好處少一半。** 這一點是看過結果後補查的。研究基準全部賣掉時，賣掉本身每年少 {points(split[("Q","now","sale",full)])}，空出來的錢買新股票多賺 {points(split[("Q","now","reuse",full)])}。留強賣弱時，賣掉也少 {points(split[("Q","neck","sale",full)])}，換股只多賺 {points(split[("Q","neck","reuse",full)])}，因為留下的股票占住位子，十年少買了 {a.entries-k.entries:.0f} 筆。
- **「強」只撐一個月。** 20 個交易日後，研究基準沒破低點的平均漲 {pct(x.strong_20)}，破低點的漲 {pct(x.weak_20)}。60 個交易日後反過來，{pct(x.strong_60)} 對 {pct(x.weak_60)}。正式策略則是兩個時間點都輸。
- **換一種分法，也沒有比抽籤準。** 下圖每次轉弱都賣同樣多檔、同樣的日子，只是賣哪幾檔改用抽的。圓點要落在灰色範圍右邊之外，才算分得出強弱，12 個點沒有一個做到。

"""
    rest = f"""
- **外資在買的也不用特別留。** 「外資在賣就賣」在研究基準只贏過 {g.loc[("Q","sold"),"beaten"]:.1f}% 的抽籤，正式策略也只有 {g.loc[("E2","sold"),"beaten"]:.1f}%。

## 三、六種分法的成績

表中數字是比全部賣掉每年多賺或少賺幾點：

{kinds("Q")}

{kinds("E2")}

四項標準是：三段報酬都不能輸；最大回檔不能深超過 1 點；把任何一次轉弱改回全部賣掉後仍不輸；要贏過 95% 的抽籤結果。

- **研究基準靠換股賺錢，留得多就吃虧。** 只有「賺不到兩成就賣」和全部賣掉差不多，因為它轉弱第一天就會賣掉大約八成的股票。
- **正式策略少賣會多賺，但主要不是因為挑得準。** 用抽籤賣同樣多檔，每年也有 {pct(near.drawn)}，全部賣掉是 {pct(near.everything)}。它的 AI 名單是事後挑的，本來就是後來大漲的公司，抱久一點當然好看。
- **「賺不到兩成就賣」差一點，仍不列候選。** 它在 2012–16 年回檔深 {points(q("gain20","E2","2012-16").mdd_change_now)}；把 2023 年 5 月 11 日那次改回全部賣掉，就變成每年少 {points(near.worst_change)}；也只贏過 {near.beaten:.1f}% 的抽籤。這輪一共比了 12 組，有一組接近過關並不稀奇。

## 四、和強哥說的比一比

- **他的說法**：[12 月 1 日](https://www.youtube.com/watch?v=-E9cHDS6Grg&t=1378s)和 [12 月 2 日](https://www.youtube.com/watch?v=huHxIloi7RE&t=1614s)的直播都拿實際股票說明：大盤破了 7 月底的頸線，這些股票卻沒破自己那時的低點，所以比大盤強，會先漲。以上是自動翻譯字幕的意思，不是逐字。
- **同一個說法已經測了三種用法，都沒過。** [第十三輪](lin_round13_20261221.md)拿來挑股票買，11 次只贏 6 次，改用盤中最低點重算也是 {len(lead)} 次只贏 {(lead>0).sum()} 次；[第三十輪](lin_round30_20261222.md)看大盤拉回三天的強勢股，沒有領漲；這一輪用來決定留誰。改用盤中最低點後，留下的股票比抽籤好，但帳戶還是沒過關。
- **測不到的部分**：他沒有講低點要看多久以前，範圍是我們訂的。他可能還看盤中走勢和分點，程式沒有這些。

## 五、結果可不可靠

- **重現舊結果**：「全部賣掉」和「都不賣」的帳戶，和第四十四輪完全相同；八種做法的每一筆交易，也和逐日模擬相同。
- **獨立重算抓到一個錯，已經修正。** 2012–16 年有兩檔股票中途下市，抽籤時被當成還在手上。上面的四項判定只用 2017–26 年的抽籤，沒有受影響。修正後兩個程式完全一致。
- **換帳戶格數**：改成五格或二十格，研究基準的留強賣弱仍然輸，每年少 {two(five[("Q",5)],five[("Q",20)])}；正式策略變成多 {two(five[("E2",5)],five[("E2",20)])}。

## 六、限制與下一步

1. 真正的樣本是 92 次轉弱，很多次靠得很近，不是 92 次獨立的機會。
2. 歷史已經看過很多次，要靠之後的前瞻紀錄確認。每晚名單和正式策略都沒有改。
3. 事前設計裡的筆數表有小誤差：當時把「剛好等於低點」算成沒破，也沒有排除下市股。本報告的結果都照設計的文字定義重算。
4. **下一步：改測強哥自己的大盤規則。** 他說大盤頸線是多頭的最後防線，[跌破後反彈都是賣點](https://www.youtube.com/watch?v=kN9oUD5bpSk&t=201s)，[破頸線就一定要跑](https://www.youtube.com/watch?v=7w9q4gPdaQE&t=330s)。我們一直用季線代替，沒有直接測過。研究基準贏過 0050 的部分，幾乎都來自大盤轉弱就出場，所以下一輪比較「破頸線出場」和「破季線出場」。

[事前設計](lin_round45/design.md) · [上一輪](lin_round44_20261224.md) · [全部帳戶](lin_round45/accounts.csv) · [四項檢查](lin_round45/verdict.csv) · [抽籤結果](lin_round45/draws.csv) · [逐次改回全賣](lin_round45/single.csv) · [轉弱後漲跌](lin_round45/strong_or_weak.csv) · [好處拆解](lin_round45/split.csv)

於 backend 目錄重現，約六分鐘，需要第四十三、四十四輪在 `.local` 裡的快取。

    python -X utf8 research_lin_round45.py --workers 6
    python -X utf8 research_lin_round45_html.py
    python -X utf8 -m unittest tests.test_research_lin_round45
"""
    text = start+second.lstrip("\n")+rest.lstrip("\n")
    REPORT.with_suffix(".md").write_text(text,encoding="utf8")
    lines = (("etf",ETF,"0050"),("Q_none",WITHOUT,"都不賣"),("Q_neck",KEEP,"留強賣弱"),("Q_now",WITH,"全部賣掉"))
    body = (MD.render(start)+growth(curve,lines)+MD.render(second)+lots(v,band)+MD.render(rest)).replace("<table",'<div class="scroll"><table').replace("</table>","</table></div>")
    REPORT.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 45｜大盤轉弱時只賣弱的</title><style>'
        +STYLE+CSS+EXTRA+LOTS+"</style><body><main>"+body+"</main></body></html>",encoding="utf8")


if __name__=="__main__":
    render()
