"""Round 42 standalone report. Every figure comes from the saved tables."""
import numpy as np
import pandas as pd
from research_lin_round21_html import MD,STYLE,table
from research_lin_round40_html import CSS,pct,pp
import research_lin_round42 as n

REPORT = n.OUT.parent/"lin_round42_20261224"
TONE = dict(days="#2a78d6",official="#c8792b",etf="#6f8583")
NAME = dict(days="甲、固定抱 20 天",official="乙、照正式策略賣",etf="0050 含息")
LO,HI = -12,60                                                             # yearly percent shown in the range chart
EXTRA = """.wide .row{grid-template-columns:104px 1fr 66px 86px 62px}.wide .row u{left:auto;background:#d5dfdc}.wide .row u.zero{background:#8fa9a4}.wide h4{margin:16px 0 2px;font-size:15px}
.mark.c{background:#6f8583;border-radius:2px;width:4px;height:20px;top:5px;margin-left:-2px}.wide .head b{font-size:13px;color:#526c6e}
.plot{position:relative;height:270px;margin:18px 118px 34px 34px;font-size:13px}.plot svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}.plot path{fill:none;stroke-width:2;vector-effect:non-scaling-stroke;stroke-linejoin:round}
.plot span{position:absolute;white-space:nowrap;color:#526c6e}.plot hr{position:absolute;left:0;right:0;margin:0;border:0;border-top:1px solid #d5dfdc}.plot .x{top:100%;margin-top:6px;transform:translateX(-50%)}
.plot .y{right:100%;margin-right:8px;transform:translateY(-50%)}.plot .end{left:100%;margin-left:10px;transform:translateY(-50%);color:inherit;line-height:1.3}.plot .end em{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px}
@media(max-width:600px){.wide .row{grid-template-columns:1fr 60px 78px 56px}.wide .row i{grid-area:2/1/3/5}.wide .head i{display:none}.plot{margin-right:96px}.scroll table{min-width:0}.scroll th,.scroll td{white-space:normal;padding:10px 6px}}"""


def curves(c):
    """What one dollar put in at the start of 2017 became, week by week on a log scale."""
    q = c[c.key==n.FULL].pivot(index="day",columns="way",values="equity")
    week = q.groupby(q.index.to_period("W")).tail(1)
    top,low = np.log(10),np.log(.7)
    y = lambda v: 100*(top-np.log(v))/(top-low)
    x = lambda d: 100*(d-q.index[0]).days/(q.index[-1]-q.index[0]).days
    assert .7<q.min().min() and q.max().max()<10
    out = [f'<hr style="top:{y(v):.1f}%"><span class="y" style="top:{y(v):.1f}%">{v}</span>' for v in (1,2,4,8)]
    out += [f'<span class="x" style="left:{x(pd.Timestamp(k,1,2)):.1f}%">{k}</span>' for k in range(2018,2027,2)]
    line = lambda w: "M"+"L".join(f"{x(d):.2f} {y(v):.2f}" for d,v in week[w].items())
    out.append('<svg viewBox="0 0 100 100" preserveAspectRatio="none">'+"".join(f'<path d="{line(w)}" stroke="{TONE[w]}"></path>' for w in ("etf","official","days"))+"</svg>")
    out += [f'<span class="end" style="top:{y(q[w].iloc[-1]):.1f}%"><em style="background:{TONE[w]}"></em>{t}<br><b>{q[w].iloc[-1]:.1f} 倍</b></span>' for w,t in (("etf","0050"),("days","甲"),("official","乙"))]
    return f'<figure class="plot" role="img" aria-label="2017 年投入一元，到 2026 年底甲 {q.days.iloc[-1]:.1f} 倍、乙 {q.official.iloc[-1]:.1f} 倍、0050 {q.etf.iloc[-1]:.1f} 倍">{"".join(out)}</figure>'


def ranges(a):
    """His account, the middle 95% of the random accounts and 0050 in every period."""
    at = lambda v: f"{100*(v-LO)/(HI-LO):.1f}%"
    grid = "".join(f'<u{" class=zero" if not v else ""} style="left:{at(v)}"></u>' for v in (0,20,40))
    out = [f'<p class="key"><span><em style="background:{TONE["days"]}"></em>他的口味</span><span><em class="r"></em>隨機帳戶的中間 95%</span><span><em style="background:{TONE["etf"]};border-radius:2px;width:4px;height:16px"></em>0050</span></p>',
           '<div class="row head"><span></span><i>'+"".join(f'<small style="left:{at(v)}">{v}%</small>' for v in (0,20,40))+"</i><b>他的口味</b><b>隨機中位數</b><b>0050</b></div>"]
    for w in n.WAYS:
        out.append(f"<h4>{NAME[w]}</h4>")
        for s in (n.FULL,*n.PERIODS):
            q,name = a.loc[(w,"main",s)],s.replace("-","–")
            assert LO<min(q.low,q.cagr) and max(q.high,q.etf)<HI
            out.append(f'<div class="row" title="{NAME[w]}，{name}：每年 {pct(q.cagr)}，隨機帳戶中間 95% 為 {pct(q.low)} 至 {pct(q.high)}，0050 {pct(q.etf)}"><span>{name}</span><i>{grid}<s style="left:{at(q.low)};width:{100*(q.high-q.low)/(HI-LO):.1f}%"></s>'
                       f'<em class="mark c" style="left:{at(q.etf)}"></em><em class="mark" style="left:{at(q.cagr)};background:{TONE["days"]}"></em></i><b>{pct(q.cagr)}</b><b>{pct(q.middle)}</b><b>{pct(q.etf)}</b></div>')
    return f'<figure class="rows wide" role="img" aria-label="兩種賣法在各時期的年化報酬，和隨機帳戶、0050 比">{"".join(out)}</figure>'


def render():
    a,v,years,without,curve,months,touched,season = (n.read(k,**q) for k,q in (("accounts",{}),("verdict",{}),("years",{}),("without",{}),("curve",dict(parse_dates=["day"])),("missing_months",dict(dtype=str)),("touched",{}),("season",{})))
    a = a.set_index(["way","setting","segment"]).sort_index()
    v = v.set_index("way")
    x,y = a.loc[("days","main",n.FULL)],a.loc[("official","main",n.FULL)]
    assert not v.passed.any() and not v[["taste","etf","risk","settings"]].any().any()
    over = lambda w,cells: sum(a.cagr[(w,*c)]>a.etf[(w,*c)] for c in cells)
    three = lambda w: over(w,[("main",s) for s in n.PERIODS])
    other = lambda w: over(w,[(s,n.FULL) for s in n.SETTINGS])
    assert three("days")==three("official")==other("days")==other("official")==0
    gates = table(["過關標準","甲、固定抱 20 天","乙、照正式策略賣"],
                  [["贏過至少 97.5% 的隨機帳戶",f"沒過，{x.beat:.0f}%",f"沒過，{y.beat:.0f}%"],["三個時期每年報酬都比 0050 高","沒過，三個都輸","沒過，三個都輸"],
                   ["最大回檔不比 0050 深",f"沒過，{pct(x.mdd)}",f"沒過，{pct(y.mdd)}"],["改五格、二十格、開盤漲停不買，仍比 0050 高","沒過，三種都輸","沒過，三種都輸"]])
    tested = a[(a.index.get_level_values("setting")!="clean") & (a.index.get_level_values("segment")==n.FULL)]
    better = (tested.average>tested.average_middle).sum()
    d = curve[(curve.key==n.FULL) & (curve.way=="days")].set_index("day").equity
    low = (d/d.cummax()-1).idxmin()
    top = d[:low].idxmax()
    back = d[low:][d[low:]>=d[top]].index[0]
    old = lambda k,q: pd.read_csv(n.OUT.parent/k/"seeds.csv").query(f"segment==@n.FULL and {q}")[["cagr","mdd"]].median()
    e2,base = old("lin_round36","variant=='E2'"),old("lin_round32","variant=='Layer' and mode=='regular' and slots==10")
    season = season.set_index(["period","above"]).net
    free = a.loc[("official","nomarket",n.FULL)]
    drop = without[without.segment==n.FULL].set_index("way")
    clean = a.xs(("clean",n.FULL),level=("setting","segment"))
    hit = touched.groupby("pool")[["trades","touched"]].sum()
    picks = pd.read_csv(n.OUT.parent/"lin_round41"/"daily.csv",encoding="utf-8-sig").query("order=='taste'")

    start = f"""# 第四十二輪｜照強哥的方式追大漲股，放進帳戶輸給 0050

2026 年 12 月 24 日・電子股 2012 至 2026 年・十格帳戶，已扣成本・不是投資建議

**不值得拿來取代 0050，這條線索到此結束。** 2017–26 年固定抱 20 天，每年賺 {pct(x.cagr)}，0050 是 {pct(x.etf)}；途中最多跌掉 {abs(x.mdd):.1f}%，0050 是 {abs(x.etf_mdd):.1f}%。四項標準一項都沒過，正式策略不變。

- **換成正式策略的賣法更差。** 每年只剩 {pct(y.cagr)}，最多跌掉 {abs(y.mdd):.1f}%。隨機挑的帳戶也從 {pct(x.middle)} 掉到 {pct(y.middle)}，拿掉大盤條件又回到 {pct(free.middle)}，可見主要是大盤條件不適合追大漲股。
- **資金有限時，他的眼光幾乎看不出來。** 和 1,000 個隨機挑大漲股的帳戶比，他只贏過 {x.beat:.0f}%。
- **運氣的影響比挑法大。** 規則完全相同，只換隨機挑到的股票，每年報酬就散在 {x.low:.0f}% 到 {x.high:.0f}% 之間（中間 95%）。

## 一、怎麼做

[第 41 輪](lin_round41_20261224.md)發現，他那種大漲股單筆平均比其他大漲股好一點。這一輪看放進資金有限的帳戶後還剩多少：

1. **買**：至少 8 檔電子股大漲的日子，照他的口味取前三檔，隔天開盤買。
2. **帳戶**：分成十格，每格放總資產的十分之一，沒有空位就跳過。
3. **賣，兩種分開測**：甲固定抱 20 個交易日。乙照正式策略：加權在季線上才買，比買價跌 20% 停損，從高點回落 15% 賣出，加權和電子股都跌破季線就全部賣掉。
4. **對照**：同一天隨機挑三檔的 1,000 個帳戶，以及 0050 含息。

規則和過關標準都在算報酬之前寫定並先提交。

## 二、2017 年投入 1 元，後來變成多少

"""
    middle = f"""
甲從 {top.year} 年 {top.month} 月的高點往下跌，到 {back.year} 年 {back.month} 月才回到原點，整整五年。同樣 2017–26 年，正式策略是每年 {pct(e2.cagr)}、最大回檔 {pct(e2.mdd)}，研究基準是 {pct(base.cagr)}、{pct(base.mdd)}。

## 三、每個時期都比一次

"""
    rest = f"""
{gates}

2024–26 年看起來賺很多，但那段時間 0050 每年漲 {pct(a.etf[("days","main","2024-26")])}，還是沒有贏。

## 四、單筆比較好，帳戶為什麼看不出來

- **買得到的只有三分之一。** 大漲日常常擠在一起，2017–26 年模型點了 2,721 次名，十格帳戶抱 20 天只買得下 {x.entries:,.0f} 次。買到哪些，有很大成分是剛好有沒有空位。
- **差距太小，會被運氣蓋過。** 本輪試過的 {len(tested)} 種設定裡，有 {better} 種他的每筆平均比隨機好，方向和第 41 輪相同。但甲的十格帳戶每筆平均剛好是 {pct(x.average,2)} 對 {pct(x.average_middle,2)}，沒看到好處。
- **季線條件幫倒忙（看完結果才查）。** 加權在季線下的大漲日，所有大漲股 20 日後平均賺 {pct(season[("all",False)])}，季線上只有 {pct(season[("all",True)])}。不過只有 2017–23 年明顯，2024–26 年相反，所以不當成新規則。

## 五、結果可不可靠

- **名單**：和第 41 輪存檔的 {len(picks):,} 天逐日相同。3,549 筆單筆報酬裡，只有 10 筆因為原訂賣出日一價跌停或沒有價格而不同。
- **重算**：另外寫一套最直白的帳戶程式，重算 24 個帳戶，筆數、報酬和回檔都相同。
- **共用程式**：帳戶引擎這輪多了「每個帳戶各有名單」的功能，12 組舊帳戶重算後完全相同。
- **換做法**：甲改抱 10 天每年 {pct(a.cagr[("days","hold10",n.FULL)])}、抱 60 天 {pct(a.cagr[("days","hold60",n.FULL)])}、每天只買一檔 {pct(a.cagr[("days","single",n.FULL)])}；乙不看大盤 {pct(a.cagr[("official","nomarket",n.FULL)])}、每天只買一檔 {pct(a.cagr[("official","single",n.FULL)])}。都輸 0050。
- **少數股票**：拿掉帳戶裡賺最多的五檔，甲剩 {pct(drop.cagr.days)}，乙剩 {pct(drop.cagr.official)}。
- **資料有缺漏（看完結果才發現）**：研究資料裡有 {len(months)} 個「股票月」整個月沒有日線，分布在 {months.stock.nunique()} 檔股票。抽查 5 個，實際上都有交易，是當初下載時存成了別的月份。影響最大的是大毅：原本該在 2018 年 5 月 9 日賣，約賺 49%，因為缺了整個月，拖到 6 月 1 日才賣，帳上變成賺 144%。把這類交易全部拿掉，甲 {pct(clean.cagr.days)}、乙 {pct(clean.cagr.official)}，結論不變。正式策略 {hit.trades.E2:,} 筆只有 {hit.touched.E2} 筆碰到，研究基準 {hit.trades.Q:,} 筆有 {hit.touched.Q} 筆。

## 六、限制與下一步

1. 帳戶只走出一條路徑。沒過關代表沒有理由採用，不代表證明它比 0050 差。
2. 模型只看得到公開條件，口味又是從 2025 年後的點名學來的，不等於他本人的操作。
3. 假設隔天能用開盤價買到。剛大漲的股票實際滑價可能更大。
4. **下一步：把缺的資料補回來。** 每一輪都有同一個限制：資料庫沒有已經下市的股票，成績可能虛胖。第 43 輪用公開資料補上已下市的電子股和這次發現的缺漏月份，看研究基準每年 {pct(base.cagr)} 還剩多少。這比再換一種規則更能決定成績能不能信。

[事前設計](lin_round42/design.md) · [上一輪](lin_round41_20261224.md) · [全部設定](lin_round42/accounts.csv) · [買了哪些](lin_round42/bought.csv) · [逐年](lin_round42/years.csv) · [每日資產](lin_round42/curve.csv) · [季線上下](lin_round42/season.csv) · [缺漏月份](lin_round42/missing_months.csv)

於 backend 目錄重現，約三十秒，需要前幾輪留在 `.local` 的快取。

    python -X utf8 research_lin_round42.py
    python -X utf8 research_lin_round42_html.py
    python -X utf8 -m unittest tests.test_research_lin_round42
"""
    REPORT.with_suffix(".md").write_text(start+middle.lstrip("\n")+rest.lstrip("\n"),encoding="utf8")
    body = (MD.render(start)+curves(curve)+MD.render(middle)+ranges(a)+MD.render(rest)).replace("<table",'<div class="scroll"><table').replace("</table>","</table></div>")
    REPORT.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 42｜追大漲股放進帳戶</title><style>'
        +STYLE+CSS+EXTRA+"</style><body><main>"+body+"</main></body></html>",encoding="utf8")


if __name__=="__main__":
    render()
