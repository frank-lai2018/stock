"""Round 44 standalone report. Every figure comes from the saved tables."""
import numpy as np
import pandas as pd
from research_lin_round21_html import MD,STYLE,table
from research_lin_round40_html import CSS,pct
import research_lin_round44 as n

REPORT = n.OUT.parent/"lin_round44_20261224"
WITH,WITHOUT,ETF = "#2a78d6","#c8792b","#6f8583"
NAME = dict(two="連兩天才賣（主要）",three="連三天才賣",deep1="跌破 1% 才賣",deep2="跌破 2% 才賣",half="第一天先賣一半",drop10="電子股跌一成才賣")
EXTRA = """.growth{position:relative;height:300px;margin:18px 112px 40px 44px}.growth svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}.growth path{fill:none;stroke-width:2;vector-effect:non-scaling-stroke;stroke-linejoin:round}
.growth line{stroke:#d5dfdc;vector-effect:non-scaling-stroke}.growth span{position:absolute;font-size:13px;line-height:18px;color:#526c6e;white-space:nowrap}.growth .y{right:100%;padding-right:8px;transform:translateY(-50%)}.growth .x{top:100%;padding-top:4px;transform:translateX(-50%)}
.growth .end{left:100%;padding-left:8px;transform:translateY(-50%);color:#183338;font-size:14px}.growth .end em{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px}
.steps .row{grid-template-columns:236px 1fr 64px}.steps .row i em{left:0;top:6px;height:18px;border-radius:0 4px 4px 0}.steps p{margin:16px 0 2px;font-size:14px;color:#526c6e}
.diff{display:flex;gap:6px;height:290px;margin:14px 0 26px;font-size:13px;color:#526c6e}.diff div{flex:1;position:relative;text-align:center}.diff i{position:absolute;left:0;right:0}.diff b{position:absolute;left:-6px;right:-6px;font-weight:400;color:#17363b;line-height:18px}.diff span{position:absolute;left:0;right:0;bottom:0}
.diff u{position:absolute;left:-3px;right:-3px;height:1px;background:#8fa9a4}
@media(max-width:600px){.growth{height:240px;margin:18px 100px 40px 36px}.growth .end{font-size:12px;padding-left:4px}.growth .end em{margin-right:4px}.growth .x,.growth .y{font-size:12px}.steps .row{grid-template-columns:1fr 60px}.steps .row i{grid-area:2/1/3/3}.diff{gap:2px;font-size:10px}.diff b{font-size:10px}.scroll table{min-width:0}.scroll table{font-size:13px}.scroll th{white-space:normal;padding:8px 4px}.scroll td{padding:10px 4px}}"""


def points(v):
    return f"{abs(v):.1f} 點"


def signed(v):
    return f"{v:+.1f}".replace("-","−") if round(v,1) else "0.0"


def growth(c,lines=(("etf",ETF,"0050"),("none",WITHOUT,"沒有"),("now",WITH,"有規則"))):
    """One unit of money in the median account, on a log scale, week by week. The lines are given from the lowest end to the highest."""
    lo,hi = np.log(.8),np.log(20)
    x = c.groupby(c.day.dt.to_period("W")).tail(1).reset_index(drop=True)
    px = 100*(x.day-c.day.iloc[0]).dt.days/(c.day.iloc[-1]-c.day.iloc[0]).days
    y = lambda v: 100*(hi-np.log(v))/(hi-lo)
    keys = [k for k,_,_ in lines]
    assert np.exp(lo)<x[keys].min().min() and x[keys].max().max()<np.exp(hi) and c[keys].iloc[-1].is_monotonic_increasing
    grid = "".join(f'<line x1="0" x2="100" y1="{y(v):.2f}" y2="{y(v):.2f}"/>' for v in (1,2,5,10,20))
    out = [f'<figure class="growth" role="img" aria-label="一塊錢從 2017 年放到 2026 年：{"，".join(f"{name} {c[k].iloc[-1]:.1f} 倍" for k,_,name in lines[::-1])}"><svg viewBox="0 0 100 100" preserveAspectRatio="none">{grid}']
    out += [f'<path stroke="{colour}" d="M'+"L".join(f"{a:.2f},{y(b):.2f}" for a,b in zip(px,x[k]))+'"/>' for k,colour,_ in lines]
    out.append("</svg>"+"".join(f'<span class="y" style="top:{y(v):.1f}%">{v} 倍</span>' for v in (1,2,5,10,20)))
    first = [c.day[c.day.dt.year==t].iloc[0] for t in range(2017,2027,3)]
    out.append("".join(f'<span class="x" style="left:{100*(d-c.day.iloc[0]).days/(c.day.iloc[-1]-c.day.iloc[0]).days:.1f}%">{d.year}</span>' for d in first))
    place = 200.
    for k,colour,name in lines:                                              # from the lowest line up, at least 7% apart
        place = min(place-7,y(c[k].iloc[-1]))
        out.append(f'<span class="end" style="top:{place:.1f}%"><em style="background:{colour}"></em>{name} {c[k].iloc[-1]:.1f} 倍</span>')
    return "".join(out)+"</figure>"


def bars(groups):
    """Yearly returns side by side."""
    top = 1.12*max(v for _,rows in groups for _,v,_ in rows)
    out = []
    for title,rows in groups:
        out.append(f"<p>{title}</p>")
        out += [f'<div class="row"><span>{name}</span><i><em style="width:{100*v/top:.1f}%;background:{colour}"></em></i><b>{pct(v)}</b></div>' for name,v,colour in rows]
    return f'<figure class="rows steps" role="img" aria-label="{"；".join(f"{name}每年 {pct(v)}" for _,rows in groups for name,v,_ in rows)}">{"".join(out)}</figure>'


def by_year(y):
    """Yearly difference between having the rule and not having it."""
    up,down = y.change.max(),-y.change.min()
    unit = 76/(up+down)                                                     # percent of the height per point; the rest is for the labels
    zero = 7+up*unit
    out = [f'<p class="key"><span><em class="r" style="background:{WITH}"></em>有規則的那年多賺</span><span><em class="r" style="background:{WITHOUT}"></em>少賺</span>　單位：點</p>'
           f'<figure class="diff" role="img" aria-label="每一年有沒有這條規則的差別，{int((y.change>0).sum())} 年比較好，{int((y.change<0).sum())} 年比較差">']
    for x in y.itertuples():
        h = abs(x.change)*unit
        box = f"top:{zero-h:.1f}%;height:{h:.1f}%;border-radius:4px 4px 0 0;background:{WITH}" if x.change>0 else f"top:{zero:.1f}%;height:{h:.1f}%;border-radius:0 0 4px 4px;background:{WITHOUT}"
        text = f"bottom:{100-zero+h:.1f}%" if x.change>0 else f"top:{zero+h:.1f}%"
        out.append(f'<div title="{x.year} 年：有規則 {pct(x.now)}，沒有 {pct(x.none)}"><u style="top:{zero:.1f}%"></u><i style="{box}"></i><b style="{text}">{f"{x.change:+.0f}".replace("-","−") if abs(x.change)>=.5 else "0"}</b><span>{x.year%100:02d}</span></div>')
    return "".join(out)+"</figure>"


def render():
    s,useful,v,e,one,shaky,dates,split,years,fund,bought,cal,rep = (n.read(k) for k in ("accounts","useful","verdict","spells","single","noise","dates","split","years","fund","bought","calendars","reproduced"))
    curve = n.read("curve_2017-26",parse_dates=["day"])
    full,P = n.FULL,n.PERIODS
    s = s.set_index(["rule","setting","way","segment"]).sort_index()
    q = lambda way,seg=full,rule="Q",setting="main": s.loc[(rule,setting,way,seg)]
    a,b,u = q("now"),q("none"),useful.iloc[0]
    assert u.answer=="useful" and u.timing and u.dates_beaten==100 and not v.passed.any() and not v.returns.any()
    early = q("now","2012-16")
    assert early.change_none<0 and all(q("now",k).mdd_change_none>0 for k in P)
    v = v.set_index("way")
    two,recent = v.loc["two"],q("two","2024-26")
    assert not (two.returns or two.drawdown or two.single or two.steady) and two.worst_spell=="2017-09-26"
    split,fund = split.set_index(["rule","step","segment"]),fund.set_index(["way","segment"])
    sale,reuse = split.loc[("Q","sale",full)],split.loc[("Q","reuse",full)]
    assert abs(sale.cagr-reuse.cagr_before)<1e-9 and abs(reuse.cagr-a.cagr)<1e-9
    x = dates[(dates.segment==full)&(dates.set>=0)]
    old = dates[(dates.segment=="2012-16")]
    beat_early = 100*(old[old.set>=0].cagr<old[old.set<0].cagr.iloc[0]).mean()
    e = e.assign(edge=e.sold-e.ignored,short=e.days<=5)
    h = e[e.held>0]
    count = lambda t: (int((t.edge>0).sum()),int((t.edge<0).sum()))
    right,wrong = count(h)
    mean = lambda t,c: np.average(t[c],weights=t.held)
    recent_h = h[h.account==full]
    yq,ye = years[years.rule=="Q"],years[years.rule=="E2"]
    best,worst = yq.loc[yq.change.idxmax()],yq.nsmallest(2,"change").sort_values("year")
    plain = one[(one.way=="two")&(one.segment==full)&one.spell.isna()].change.iloc[0]
    assert plain>0>two.worst_change
    one = one[(one.way=="now")&(one.segment==full)&one.spell.notna()]
    shake = shaky[(shaky.set>=0)&(shaky.segment==full)&(shaky.way=="now")].cagr.quantile([.05,.95])
    ex = bought[bought.spell=="2020-10-30"]
    got = lambda t,r: 100*(ex[t]*ex[r]).sum()/ex[t].sum()
    spell = e[e.start=="2020-10-30"].iloc[0]
    now = e[e.start=="2026-10-30"].iloc[0]
    assert now.open_at_end and spell.edge<0
    late = curve[curve.day>="2026-10-30"].set_index("day").taiex
    assert str(late.idxmin().date())=="2026-11-20" and str(late.index[-1].date())=="2026-12-18"
    rebound = 100*(late.iloc[-1]/late.min()-1)
    top = ex.assign(gain=(ex.taken-ex.taken_ignored)*ex.ret).nlargest(3,"gain")
    trades = int(rep[rep.way=="now"].trades.sum())
    k = lambda seg: seg.replace("-","–")
    seg4 = (*P,full)
    main = table(["","有規則","沒有","0050","回檔：有規則","回檔：沒有","回檔：0050"],[[k(g),pct(q("now",g).cagr),pct(q("none",g).cagr),pct(q("now",g).etf),pct(q("now",g).mdd),pct(q("none",g).mdd),pct(q("now",g).etf_mdd)] for g in seg4])
    ways = table(["什麼時候賣",*(k(g) for g in P),"通過幾項"],[[NAME[w],*(signed(q(w,g).change_now) for g in P),int(v.loc[w,["returns","drawdown","single","steady"]].sum())] for w in v.index])
    official = table(["正式策略","有規則","沒有","回檔：有規則","回檔：沒有"],[[k(g),pct(q("now",g,"E2").cagr),pct(q("none",g,"E2").cagr),pct(q("now",g,"E2").mdd),pct(q("none",g,"E2").mdd)] for g in seg4])
    o = q("now",full,"E2")
    fixed = split.loc[("E2","fixed",full)]
    assert o.change_none<0<fixed.change and all(q("now",g,"E2").change_none<0 for g in P) and q("now","2024-26","E2").mdd_change_none<0
    assert all(split.loc[("E2","both",g)].candidates<.5*split.loc[("Q","both",g)].candidates for g in ("2012-16",full))
    assert x.cagr.median()<b.cagr and x.cagr.max()<dates[(dates.segment==full)&(dates.set<0)].cagr.iloc[0]
    slots = [q("now",full,"Q",f"slots{c}").change_none for c in (5,20)]
    w30 = q("now",full,"Wide30").change_none

    start = f"""# 第四十四輪｜大盤轉弱就全部賣掉：有用，因為轉強時有錢買新股票

2026 年 12 月 24 日・電子股 2012 至 2026 年・十格帳戶，已扣成本・不是投資建議

**研究基準繼續用這條規則，而且不用多等一天。** 規則是加權和電子股指數收盤都在自己的 60 日均線（季線）下，隔天開盤全部賣掉。2017–26 年有它每年賺 {pct(a.cagr)}，沒有只賺 {pct(b.cagr)}；途中最多跌掉 {pct(abs(a.mdd))}，沒有是 {pct(abs(b.mdd))}。

- **好處來自換股，不是躲過下跌。** 賣掉後把錢放著，每年反而少 {points(sale.change)}；等大盤轉強、拿去買新突破的股票，才多賺 {points(reuse.change)}。
- **多等一天沒有比較好。** 2024–26 年每年少 {points(recent.change_now)}，最大回檔深 {points(recent.mdd_change_now)}。另外五種寫法也都沒過關。
- **正式策略剛好相反。** 有這條規則每年少 {points(o.change_none)}，換到最大回檔淺 {points(o.mdd_change_none)}。這輪先不改，下一輪另外測。

## 一、有和沒有，差多少

一塊錢從 2017 年放到 2026 年 12 月 18 日會變成幾倍。帳戶看 1,000 種買進順序的中位數：

"""
    second = f"""
{main}

上表是各自的中位數；文中說「多幾點、少幾點」，是同一種買進順序相減後的中位數，所以和直接相減會差一點。

- **照事前標準算「有用」。** 三個時期的最大回檔都變淺 {min(q("now",g).mdd_change_none for g in P):.1f} 到 {points(max(q("now",g).mdd_change_none for g in P))}，2017–26 年報酬也比較高。
- **沒有它，研究基準就和 0050 差不多。** 2017–26 年是每年 {pct(b.cagr)} 對 {pct(b.etf)}，最大回檔也差不多。贏過 0050 的部分，幾乎都要靠這條規則。
- **2017 年以後不像運氣。** 把整份賣出日期一起移到別的日子，隨機做 200 次，沒有一次贏過真實日期。
- **2012–16 年沒有幫上忙。** 那五年每年少賺 {points(early.change_none)}，也只贏過 {beat_early:.0f}% 的隨機日期。

## 二、為什麼賣掉反而多賺

這一節和下一節是看過結果後補查的，用來說明原因，不影響上面的判定。

"""
    third = f"""
- **賣的時機並不準。** 92 次轉弱裡，有 {len(h)} 次手上有股票要賣，{right} 次賣對、{wrong} 次賣錯。2017–26 年賣掉的股票平均賺 {pct(mean(recent_h,"sold"))}，只要不理那一次，平均會賺 {pct(mean(recent_h,"ignored"))}。
- **要換在大盤走弱的時候。** 隨機挑日子全部賣掉再買新的，每年只有 {pct(x.cagr.median())}，比一直抱著的 {pct(b.cagr)} 還差。
- **空出來的錢才是重點。** 2020 年 10 月 30 日那次，賣掉的股票平均賠 {pct(abs(spell.sold))}，留著會賺 {pct(spell.ignored)}，看起來賣錯了。但接下來 60 個交易日，帳戶平均買進 {ex.taken.sum():.0f} 筆新股票，平均賺 {pct(got("taken","ret"))}，其中{"、".join(f"{r.name.strip('*')} {100*r.ret:.0f}%" for r in top[["name","ret"]].itertuples(index=False))}。沒賣的話只有空位買 {ex.taken_ignored.sum():.0f} 筆，平均賺 {pct(got("taken_ignored","ret_ignored"))}。
- **這條規則不適合 0050。** 0050 沒有新股票可以換，照做常常賣低買高，每年從 {pct(fund.cagr[("none",full)])} 掉到 {pct(fund.cagr[("now",full)])}，最大回檔也沒有變淺多少。
- **格子越多，好處越小。** 改成五格每年多 {points(slots[0])}，十格多 {points(a.change_none)}，二十格只多 {points(slots[1])}。

## 三、不是每年都有用

"""
    rest = f"""
15 年裡有 {int((yq.change>0).sum())} 年比較好、{int((yq.change<0).sum())} 年比較差。最差的是 {worst.year.iloc[0]} 和 {worst.year.iloc[1]} 年，大盤短暫跌破季線又漲回去，賣掉就少賺了 {abs(worst.change.iloc[0]):.0f} 到 {abs(worst.change).iloc[1]:.0f} 點。最好的是 {int(best.year)} 年，多 {best.change:.0f} 點。

## 四、要不要多等一天

表中數字是比現行規則每年多賺或少賺幾點。事前訂了四項標準，全過才算候選：

{ways}

四項標準是：三段報酬都不能輸；最大回檔不能深超過 1 點；把任何一次轉弱改回現行做法後仍不輸；電子股指數隨機少算一成公司時，結果不能變得更不穩。

- **最近三年跌得快，晚一點賣就差很多。** 所有寫法在 2024–26 年都輸現行規則，少 {min(-q(w,"2024-26").change_now for w in v.index):.1f} 到 {points(max(-q(w,"2024-26").change_now for w in v.index))}。
- **多等一天只靠一次事件撐著。** 用 100 種買進順序檢查，2017–26 年每年多 {points(plain)}；只要把 2017 年 9 月 26 日那次改回隔天就賣，就變成少 {points(two.worst_change)}。
- **假警報當下分不出來。** 五個交易日內就解除的有 {len(h[h.short])} 次，{count(h[h.short])[1]} 次賣錯；拖更久的有 {len(h[~h.short])} 次，{count(h[~h.short])[0]} 次賣對。多等幾天或要求跌更深，都沒能穩定分出這兩種。

## 五、正式策略為什麼相反

{official}

照同一套標準，正式策略算「沒有用」：三段報酬都比較低，2024–26 年連回檔都沒有變淺。

- **當初通過時，賣法不一樣。** 第十輪加進這條規則時，股票漲 20% 就停利。用那個賣法，2017–26 年它每年多 {points(fixed.change)}。第十一輪改成讓大漲股續抱，卻沒有重新檢查，現在變成少 {points(o.change_none)}。
- **可能的原因有兩個。** 正式策略可以換的新股票不到研究基準的一半；而且它的 AI 名單是事後挑的，本來就是後來大漲的公司，抱著不賣當然好看。
- **所以不能只憑這張表就拿掉。** 這輪的標準是替研究基準訂的，正式策略要另外訂標準再測。

## 六、和強哥說的比一比

這條規則是我們加的，強哥沒有這樣教。

- **他的說法**：[11 月 3 日直播](https://www.youtube.com/watch?v=kN9oUD5bpSk&t=1124s)說「不要殺低」；[11 月 27 日直播](https://www.youtube.com/watch?v=7w9q4gPdaQE&t=569s)回顧說，前一個星期五恐慌時他叫大家不要賣，要站在買方。以上是自動翻譯字幕的意思，不是逐字。
- **這一次規則比較有利。** 10 月 30 日轉弱，11 月 2 日開盤賣掉，平均賠 {pct(abs(now.sold))}；如果留著，到 12 月 18 日平均賠 {pct(abs(now.ignored))}。
- **兩者不一定衝突。** 規則在轉弱第一天就賣，不是等到恐慌才賣。加權從 11 月 20 日的低點到 12 月 18 日漲了 {rebound:.1f}%，那天叫大家別賣，到目前為止是對的。
- **目前照規則是空手。** 到 12 月 18 日大盤還在季線下，要等轉強才會再買。

## 七、結果可不可靠

- **重現舊結果**：現行規則的 6,000 個帳戶和第四十三輪完全相同；八種做法的每一筆交易，也和逐日模擬相同。
- **獨立重算**：另外寫一套最直白的程式，用同一份股價表重算選股、賣出和帳戶，八種做法全部一致。
- **換一點資料**：電子股指數隨機少算一成公司，做 200 次，有規則的帳戶每年大多在 {pct(shake.iloc[0])} 到 {pct(shake.iloc[1])} 之間。
- **拿掉任何一次轉弱**：每年最多少 {points(one.change.min())}，仍然遠高於沒有規則的 {pct(b.cagr)}。
- **換規則**：「三成後放寬」加上它，2017–26 年每年多 {points(w30)}，方向相同。

## 八、限制與下一步

1. 真正的樣本是 92 次轉弱、15 個年度，不是幾千筆交易。好處主要來自 {int((yq.change>10).sum())} 個年份，下一個十年不一定一樣。
2. 歷史已經看過很多次，要靠之後的前瞻紀錄確認。每晚名單和正式策略都沒有改。
3. 用收盤價判斷、隔天開盤賣出；遇到跌停賣不掉，就順延到能賣的那天。
4. **下一步：大盤轉弱時只賣弱的、留強的。** 全部賣掉會連大漲股一起賣，這是它最大的代價，正式策略尤其明顯。下一輪比較「全賣」「只賣賠錢的」「只賣跌破自己均線的」，研究基準和正式策略都測。

[事前設計](lin_round44/design.md) · [上一輪](lin_round43_20261224.md) · [全部帳戶](lin_round44/accounts.csv) · [四項檢查](lin_round44/verdict.csv) · [92 次轉弱](lin_round44/spells.csv) · [隨機日期](lin_round44/dates.csv) · [好處拆解](lin_round44/split.csv) · [逐年差別](lin_round44/years.csv) · [套在 0050](lin_round44/fund.csv)

於 backend 目錄重現，約四分鐘，需要第四十三輪在 `.local` 裡的快取。

    python -X utf8 research_lin_round44.py --workers 6
    python -X utf8 research_lin_round44_html.py
    python -X utf8 -m unittest tests.test_research_lin_round44
"""
    text = start+second.lstrip("\n")+third.lstrip("\n")+rest.lstrip("\n")
    REPORT.with_suffix(".md").write_text(text,encoding="utf8")
    groups = [("研究基準，2017–26 年每年報酬",[("一直抱，不看大盤",b.cagr,WITHOUT),("轉弱就賣，錢先放著",sale.cagr,"#9bb0ab"),("轉弱就賣，錢拿去買新的",a.cagr,WITH)]),
              ("同一條規則用在 0050",[("0050 一直抱",fund.cagr[("none",full)],WITHOUT),("0050 轉弱賣、轉強買回",fund.cagr[("now",full)],WITH)])]
    body = (MD.render(start)+growth(curve)+MD.render(second)+bars(groups)+MD.render(third)+by_year(yq)+MD.render(rest)).replace("<table",'<div class="scroll"><table').replace("</table>","</table></div>")
    REPORT.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 44｜大盤轉弱就全部賣掉</title><style>'
        +STYLE+CSS+EXTRA+"</style><body><main>"+body+"</main></body></html>",encoding="utf8")


if __name__=="__main__":
    render()
