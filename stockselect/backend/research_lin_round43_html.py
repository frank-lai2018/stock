"""Round 43 standalone report. Every figure comes from the saved tables."""
import pandas as pd
from research_lin_round21_html import MD,STYLE,table
from research_lin_round40_html import CSS,pct
import research_lin_round43 as n

REPORT = n.OUT.parent/"lin_round43_20261224"
NEW,OLD,ETF = "#2a78d6","#c8792b","#6f8583"
LO,HI = 0,50                                                               # yearly percent shown in the period chart
STEP = dict(original="原資料",months="第一步 修股價",companies="第二步 補缺的公司",labels="第三步 用當時的產業別",revenue="第四步 改正營收（補齊後）")
EXTRA = """.wide .row{grid-template-columns:92px 1fr 70px 70px 70px}.wide .row u{left:auto;background:#d5dfdc}.wide .head b{font-size:13px;color:#526c6e}
.mark.c{background:#6f8583;border-radius:2px;width:4px;height:20px;top:5px;margin-left:-2px}.wide .row s{top:13px;height:4px}
.years{display:flex;align-items:flex-end;gap:6px;height:236px;margin:14px 0 26px;font-size:13px;color:#526c6e}.years div{flex:1;display:flex;flex-direction:column;justify-content:flex-end;height:100%;text-align:center}
.years b{font-weight:400;color:#17363b}.years i{display:block;border-radius:0 0 2px 2px;background:#d5dfdc}.years u{display:block;border-radius:4px 4px 0 0;background:#c8792b;margin-bottom:2px}.years span{margin-top:4px}
@media(max-width:600px){.wide .row{grid-template-columns:1fr 60px 60px 60px}.wide .row i{grid-area:2/1/3/5}.wide .head i{display:none}.years{gap:3px;font-size:10px}.scroll table{min-width:0}.scroll th,.scroll td{white-space:normal;padding:10px 6px}}"""


def moves(s):
    """The baseline before and after, and 0050, in every period."""
    at = lambda v: f"{100*(v-LO)/(HI-LO):.1f}%"
    ticks = (0,10,20,30,40)
    grid = "".join(f'<u style="left:{at(v)}"></u>' for v in ticks)
    out = [f'<p class="key"><span><em style="background:{NEW}"></em>補齊後</span><span><em class="b" style="background:{OLD}"></em>原本</span><span><em style="background:{ETF};border-radius:2px;width:4px;height:16px"></em>0050 含息</span></p>',
           '<div class="row head"><span></span><i>'+"".join(f'<small style="left:{at(v)}">{v}%</small>' for v in ticks)+"</i><b>補齊後</b><b>原本</b><b>0050</b></div>"]
    for seg in (n.FULL,*n.PERIODS):
        a,b,name = s.loc[("Q","original",seg)],s.loc[("Q","revenue",seg)],seg.replace("-","–")
        lo,hi = sorted((a.cagr,b.cagr))
        assert LO<=min(lo,a.etf) and max(hi,a.etf)<HI
        out.append(f'<div class="row" title="{name}：原本每年 {pct(a.cagr)}，補齊後 {pct(b.cagr)}，0050 {pct(a.etf)}"><span>{name}</span><i>{grid}<s style="left:{at(lo)};width:{100*(hi-lo)/(HI-LO):.1f}%"></s>'
                   f'<em class="mark c" style="left:{at(a.etf)}"></em><em class="mark b" style="left:{at(a.cagr)};background:{OLD}"></em><em class="mark" style="left:{at(b.cagr)};background:{NEW}"></em></i><b>{pct(b.cagr)}</b><b>{pct(a.cagr)}</b><b>{pct(a.etf)}</b></div>')
    return f'<figure class="rows wide" role="img" aria-label="研究基準在各時期的年化報酬：補齊前、補齊後和 0050">{"".join(out)}</figure>'


def years(c):
    """Official electronics companies by year, and the part the research data did not have."""
    out = ['<p class="key"><span><em class="r" style="background:#c8792b"></em>研究資料少掉的公司</span><span><em class="r"></em>原本就有的</span></p><figure class="years" role="img" '
           f'aria-label="研究資料少掉的電子股，從 {c.year.iloc[0]} 年的 {c.share.iloc[0]:.0f}% 降到 {c.year.iloc[-1]} 年的 {c.share.iloc[-1]:.0f}%">']
    top = c.official.max()
    for x in c.itertuples():
        out.append(f'<div title="{x.year} 年：官方 {x.official} 檔，少 {x.gone} 檔"><b>{x.share:.0f}%</b><u style="height:{76*x.gone/top:.1f}%"></u><i style="height:{76*x.before/top:.1f}%"></i><span>{x.year%100:02d}</span></div>')
    return "".join(out)+"</figure>"


def points(v):
    return f"{abs(v):.1f} 點"


def render():
    s,v,lucky,st,c,ex,fl,mv,tr,first,src,mk,rp,old = (n.read(k,**q) for k,q in (("steps",{}),("verdict",{}),("luck",{}),("settings",{}),("coverage",{}),("exit_days",{}),("flips",{}),("movers",dict(dtype={"stock":str})),
        ("missing_trades",dict(dtype={"stock":str})),("first_completion",{}),("sources",{}),("market",{}),("repairs",{}),("reproduced",{})))
    s = s.set_index(["rule","step","segment"]).sort_index()
    v,rp,lucky = v.iloc[0],rp.set_index("kind"),lucky.set_index("segment")
    st,first = st.set_index(["rule","setting","segment"]),first.set_index(["rule","step","segment"])
    c = c.assign(gone=c.official-c.before,share=100*(c.official-c.before)/c.official)
    last,full = n.STEPS[-1],n.FULL
    q = lambda seg,step=last,rule="Q": s.loc[(rule,step,seg)]
    a,b = q(full,"original"),q(full)
    assert v.grade=="understated" and v.beats_etf_2017_26_after and v.beats_etf_2012_16_after and v.shallower_after and v.wide30_before and not v.wide30_after and not v.bias_shown
    wide = {k: s.loc[("Wide30",last,k)].cagr-q(k).cagr for k in n.PERIODS}
    was = {k: s.loc[("Wide30","original",k)].cagr-q(k,"original").cagr for k in n.PERIODS}
    assert wide["2012-16"]<0<min(wide["2017-23"],wide["2024-26"])
    others = [st.loc[("Q",k,full)].cagr for k in ("slots5","slots20","exclude5","worthless","assumed")]
    assert min(others)>b.etf
    e = lambda seg,step=last: s.loc[("E2",step,seg)]
    day = fl[(fl.day=="2017-09-26")].set_index("step")
    assert list(day.sell)==[True,False,True] and day.gap_before.months>0>day.gap_after.months
    span = {k: ex[ex.segment==k].cagr.agg(["min","max"]) for k in (full,"2017-23")}
    big = mv[(mv.account==full)&(mv.step==last)].set_index("name")
    gone = tr[tr.origin=="absent"].groupby("account").ret.agg(["size","mean"])
    assert not (tr.reason=="delisted").any()
    same = src[["days","same"]].sum()
    assert same.days==same.same and (old.path_gap==0).all() and (old.account_gap==0).all()
    left = c[c.year>=2012].assign(rest=c.official-c.after)
    cand = lambda key,step: int(mk[(mk.account==key)&(mk.step==step)].Q_candidates.iloc[0])
    seg4 = (*n.PERIODS,full)
    ladder = table(["每年報酬",*(k.replace("-","–") for k in seg4),"最大回檔"],
                   [[STEP[k],*(pct(q(x,k).cagr) for x in seg4),pct(q(full,k).mdd)] for k in n.STEPS]+[["0050 含息",*(pct(q(x).etf) for x in seg4),pct(b.etf_mdd)]])
    claims = table(["原本成立的說法","補齊後","數字"],
                   [["2017–26 年研究基準贏過 0050","仍成立",f"{pct(b.cagr)} 對 {pct(b.etf)}"],["2012–16 年研究基準贏過 0050","仍成立，但領先不多",f'{pct(q("2012-16").cagr)} 對 {pct(q("2012-16").etf)}'],
                    ["2017–26 年最大回檔比 0050 淺","仍成立",f"{pct(b.mdd)} 對 {pct(b.etf_mdd)}"],
                    ["「三成後放寬」三個時期都贏研究基準","不再成立",f'2012–16 年 {pct(s.loc[("Wide30",last,"2012-16")].cagr)} 對 {pct(q("2012-16").cagr)}']])
    faults = table(["缺了什麼","數量","怎麼補"],
                   [["資料庫完全沒有的公司",f"{rp.companies.absent} 檔，其中 {rp.companies.absent-rp.companies.listed} 檔已下市","交易所逐月檔案找名單，公開資料補股價"],["轉上市或改類別之前的股價整段沒有",f"{rp.companies.late} 檔、{rp.months.late:,.0f} 個股票月","公開資料補股價"],
                    ["中間缺一整個月",f"{rp.companies.gap} 檔、{rp.months.gap:.0f} 個股票月","公開資料補股價，真的停牌就不補"],["用今天的產業別回頭選股","80 檔後來改了類別","改看當時官方檔案的類別"],
                    ["2013 年營收年增拿兩種算法相比","約八成公司受影響","改用同一份官方檔案裡的去年同月"],["減資後股價沒還原",f"{rp.months.reductions:.0f} 次","用官方參考價還原"]])

    start = f"""# 第四十三輪｜把缺的公司和資料補回去，研究基準沒有虛胖

2026 年 12 月 24 日・電子股 2012 至 2026 年・十格帳戶，已扣成本・不是投資建議

**研究基準可以繼續當起點。** 補回下市公司和缺漏資料後，2017–26 年每年賺 {pct(b.cagr)}，原本是 {pct(a.cagr)}，0050 是 {pct(b.etf)}；途中最多跌掉 {abs(b.mdd):.1f}%，0050 是 {abs(b.etf_mdd):.1f}%。正式策略不變。

- **多出來的 {points(b.cagr-a.cagr)}別當真。** 主要是 2024–26 年多買到兩三檔大漲股，不是規則變好。照事前標準，結論是「沒有虛胖，原資料略為低估」。
- **「三成後放寬」不再三個時期都領先。** 2012–16 年從贏研究基準 {points(was["2012-16"])}變成輸 {points(wide["2012-16"])}，另外兩段仍然領先。它繼續留在前瞻紀錄，不升級。
- **最脆弱的是「大盤轉弱就全部賣掉」。** 補資料讓出場日差了幾天，每年報酬就差 1 點以上。下一輪研究這個。

## 一、原本缺了什麼

交易所和櫃買中心每個月都公布營收彙總表，舊檔案保留了後來下市的公司。逐年和研究資料比對，2012 年少了 {c.share.iloc[0]:.0f}% 的電子股，之後逐年減少：

"""
    middle = f"""
{faults}

補完後每年只剩 {int(left.rest.min())} 到 {int(left.rest.max())} 檔對不上，都是當時停牌、剛下市或正要上市。

## 二、補完以後，每個時期都比一次

"""
    rest = f"""
{ladder}

這張表由上往下累加，每一步都重新產生訊號、大盤條件和交易。數字是 1,000 種買進順序的中位數，最大回檔看 2017–26 年。

## 三、少了下市公司，有沒有讓成績變好看

**看不出來。** 下市公司的交易確實比較差，但帳戶很少買到：

- **2017–26 年**：符合條件的只有 {gone["size"][full]} 筆，平均賠 {pct(abs(100*gone["mean"][full]))}，帳戶大約買到 {b.absent:.0f} 筆。2012–16 年有 {gone["size"]["2012-16"]} 筆，平均賠 {pct(abs(100*gone["mean"]["2012-16"]))}，大約買到 {q("2012-16").absent:.0f} 筆。
- **沒有一筆抱到下市**，都在那之前就依規則賣掉，所以假設下市一律賠光，結果也不會變。
- **對照組**：把下市公司拿掉，每年是 {pct(lucky.real[full])}；隨機拿掉同樣多的公司，中位數是 {pct(lucky["median"][full])}。真實結果只贏過 {lucky.beaten[full]:.0f}% 的隨機組，事前門檻是 97.5%。

## 四、原本的四個說法還成不成立

{claims}

2012–16 年「三成後放寬」只輸 {points(wide["2012-16"])}，等於平手。它在 2017–23 年仍領先 {points(wide["2017-23"])}，2024–26 年領先 {points(wide["2024-26"])}。

**正式策略 E2** 只從今天的 AI 公司名單選股，下市公司本來就選不到，這輪量不出名單的偏差。修好股價、大盤條件和營收後，2017–26 年從每年 {pct(e(full,"original").cagr)} 變成 {pct(e(full).cagr)}，仍高於 0050；2012–16 年從 {pct(e("2012-16","original").cagr)} 變成 {pct(e("2012-16").cagr)}。

## 五、為什麼每一步忽高忽低

這一節是看完結果才查的，只用來找下一輪題目。

- **大盤出場條件差一點點就翻盤。** 2017 年 9 月 26 日加權已經在季線下，電子股指數和自己的季線只差 {abs(day.gap_before.months):.2f}%。原資料算出來在季線上，續抱；修完股價變成低 {abs(day.gap_after.months):.2f}%，全部賣掉；補回下市公司變成高 {day.gap_after.companies:.2f}%，又續抱；改用當時的產業別再變成低 {abs(day.gap_after.labels):.2f}%，又賣掉。隔天指數就站回季線。
- **這一天影響很大。** 修完股價那一步，研究基準有 {day.Q_moved.months:.0f} 筆交易因此提早賣，平均報酬從 {pct(day.Q_before.months)} 變成 {pct(day.Q_after.months)}；正式策略有 {day.E2_moved.months:.0f} 筆，從 {pct(day.E2_before.months)} 變成 {pct(day.E2_after.months)}。
- **換幾天就差 1 點以上。** 同一份補齊的資料，只換上各步驟算出的出場日，最多差 {int(ex.different_days.max())} 天，2017–26 年每年就在 {pct(span[full]["min"])} 到 {pct(span[full]["max"])} 之間。
- **2024–26 年變高主要靠兩檔股票。** 凌航單筆賺 {100*big.ret_after["凌航"]:.0f}%，它剛上市，資料庫沒有去年同月營收，官方檔案有。青雲賺 {100*big.ret_after["青雲"]:.0f}%，買到它的帳戶從 {100*big.taken_before["青雲"]:.0f}% 增加到 {100*big.taken_after["青雲"]:.0f}%。

## 六、結果可不可靠

- **重現舊結果**：用新程式從原資料重建，研究基準 {cand("2012-16","original")+cand(full,"original"):,} 筆交易、三成後放寬和正式策略都和存檔逐筆相同，{int(old.accounts.sum()):,} 個舊帳戶的報酬和回檔也相同。
- **股價**：公開資料和資料庫共同有的 {int(same.days):,} 個股票日，價格全部一致。另外抽查 22 個股票月，和交易所自己的成交表沒有差異。
- **重算**：另外寫一套最直白的程式，補齊後的 {cand("2012-16",last)+cand(full,last):,} 筆交易、分層、出場日和帳戶都相同。
- **換做法**：2017–26 年改五格每年 {pct(others[0])}、二十格 {pct(others[1])}，拿掉以前賺最多的五檔剩 {pct(others[2])}，都高於 0050。
- **資料補了兩次。** 第一次補完是每年 {pct(first.cagr[("Q",last,full)])}，寫報告前再核對名單，才發現還有 {rp.companies.late} 檔公司缺了早年股價，補上後是 {pct(b.cagr)}。2012–16 年則從 {pct(first.cagr[("Q",last,"2012-16")])} 變成 {pct(q("2012-16").cagr)}。結論以第二次為準，規則和標準沒有改。

## 七、哪些舊結論要打折

1. **第 26、32 輪「三成後放寬三期都領先」**：改成兩期領先、一期打平。
2. **2012–16 年用到營收年增的比較**：2013 年起公布的是合併營收，資料庫拿它去比前一年的個別營收，憑空多出成長。改正後，研究基準在那段期間的交易從 {cand("2012-16","labels"):,} 筆減為 {cand("2012-16",last):,} 筆。
3. **正式策略的歷史成績**：以後引用第四節補齊後的數字。
4. **第 41、42 輪「追大漲股輸 0050」**：差距很大，研判不受影響，這輪沒有重跑。

## 八、限制與下一步

1. 六檔已下市的外國公司查不到每月營收，主要結果裡不會買到。假設它們每個月都符合條件，每年是 {pct(others[4])}。
2. 2012 年 5 月以前，下市公司沒有外資買賣資料，一律排在最後順位。
3. 這輪只補研究用的檔案，資料庫沒有動，每晚名單也沒有改變。
4. **下一步：替大盤出場條件加一點緩衝。** 例如連續兩天跌破才賣，或跌破超過 1% 才賣，看能不能少賣錯，又不會在大跌時逃太慢。以後各輪都用補齊後的資料。

[事前設計與補充](lin_round43/design.md) · [上一輪](lin_round42_20261224.md) · [各步結果](lin_round43/steps.csv) · [第一次補完的結果](lin_round43/first_completion.csv) · [其他設定](lin_round43/settings.csv) · [隨機對照](lin_round43/luck.csv) · [補回公司的交易](lin_round43/missing_trades.csv) · [出場日變動](lin_round43/flips.csv) · [影響最大的交易](lin_round43/movers.csv) · [減資清單](lin_round43/reductions.csv)

於 backend 目錄重現，約四分鐘，需要 `.local` 裡的快取和已下載的公開資料。

    python -X utf8 research_lin_round43.py --workers 4
    python -X utf8 research_lin_round43_html.py
    python -X utf8 -m unittest tests.test_research_lin_round43
"""
    REPORT.with_suffix(".md").write_text(start+middle.lstrip("\n")+rest.lstrip("\n"),encoding="utf8")
    body = (MD.render(start)+years(c)+MD.render(middle)+moves(s)+MD.render(rest)).replace("<table",'<div class="scroll"><table').replace("</table>","</table></div>")
    REPORT.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 43｜補回缺的公司和資料</title><style>'
        +STYLE+CSS+EXTRA+"</style><body><main>"+body+"</main></body></html>",encoding="utf8")


if __name__=="__main__":
    render()
