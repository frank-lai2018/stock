"""Round 35 standalone report, trading-day OHLC from the frozen research snapshot."""
import numpy as np
import pandas as pd
from research_lin_round21_html import MD,STYLE,table
import research_lin_round35 as s

REPORT = s.OUT.parent/"lin_round35_20261223"
LABEL = dict(E2="正式 E2",volume="量比至少 1",normal="量比 1 至未滿 3",no_burst="排除爆量",
             ma20="站上 20 日線",ma60="站上 60 日線",retest="等回測守住",cap10="上限 10%",
             cap20="上限 20%",cap30="上限 30%")
LABEL["break"]="突破即買"
REASONS = {"mark":"持有中","stop":"停損","target":"停利","time":"到期"}


def accounts(a,seg):
    data = a[a.segment==seg].set_index("variant")
    rows = []
    for v in s.RULES:
        d = data.loc[v]
        diffs = [f"{d.gain:+.2f}",f"{d.risk:+.2f}",f"{d.win:.1f}%"] if v!="E2" else ["—"]*3
        rows.append([LABEL[v],f"{d.cagr:.2f}%",f"{d.mdd:.2f}%",*diffs,f"{d.e1:g}",f"{d.displaced:g}"])
    b = pd.read_csv(s.r.r11.OUT/"benchmark.csv").set_index("segment").loc[seg]
    rows.append(["0050 含息",f"{b.cagr:.2f}%",f"{b.mdd:.2f}%"]+["—"]*5)
    return table(["方案","年化","最大回檔","年化差","回檔改善","排序勝出","底部成交","未買到 E2"],rows)


def toggles(name,panels):
    nav,body,css = [],[],[]
    for i,(title,html) in enumerate(panels):
        key = name+str(i)
        checked = " checked" if i==0 else ""
        nav.append(f'<input id="{key}" type="radio" name="{name}"{checked}><label for="{key}">{title}</label>')
        body.append(f'<section class="{key}"><strong>{title}</strong>{html}</section>')
        css.append(f'#{key}:checked~.{key}{{display:block}}')
    return "<aside>"+"".join(nav+body)+"</aside>","".join(css)


def candles(b,row):
    lo,hi = row.k-4,min(len(b),row.retest_i+17)
    o,h,l,c = [b[v].iloc[lo:hi,row.j].to_numpy() for v in "ohlc"]
    bottom,top = min(l.min(),row.neck)*.98,max(h.max(),row.neck)*1.02
    x = lambda j: 72+735*j/(len(c)-1)
    y = lambda v: 48+218*(top-v)/(top-bottom)
    parts = [f'<svg viewBox="0 0 860 314" role="img" aria-label="{row.stock} 還原日線與頸線">']
    for val in np.linspace(bottom,top,5):
        parts.append(f'<path d="M60 {y(val)} H825" stroke="#d3dfdb"/><text x="52" y="{y(val)+5}" text-anchor="end">{val:.1f}</text>')
    yy = y(row.neck)
    parts.append(f'<path d="M60 {yy} H825" stroke="#8c640d" stroke-width="2" stroke-dasharray="6 4"/>')
    for i in range(len(c)):
        xx = x(i)
        color = "#b64339" if c[i]>=o[i] else "#00816a"
        date = b.index[lo+i].strftime("%m/%d")
        parts.append(f'<g><title>{date}　開 {o[i]:.2f}　高 {h[i]:.2f}　低 {l[i]:.2f}　收 {c[i]:.2f}</title>'
                     f'<path d="M{xx} {y(l[i])} V{y(h[i])}" stroke="{color}" stroke-width="2"/>'
                     f'<rect x="{xx-7}" width="14" y="{y(max(o[i],c[i]))}" height="{max(2,abs(y(o[i])-y(c[i])))}" fill="{color}"/></g>')
        if i%4==0 or (i==len(c)-1 and i%4>=2):
            parts.append(f'<text x="{xx}" y="291" text-anchor="middle">{date}</text>')
    for k,label in [(row.k,"突破"),(row.retest_i,"守住頸線")]:
        xx = x(k-lo)
        parts.append(f'<text x="{xx}" y="23" text-anchor="middle" font-weight="700">{label}</text>'
                     f'<path d="M{xx} 29 V{y(h[k-lo])-5}" stroke="#163c43" stroke-dasharray="3 3"/>')
    parts.append("</svg>")
    return (f'<p>虛線為頸線 {row.neck:.2f} 元。標示的是訊號日，交易以隔日開盤模擬。紅色為收盤不低於開盤，綠色為收低。</p>'
            '<div class="scroll">'+"".join(parts)+'</div>')


def render():
    a,w,g,x,tr,audit = map(s.read,["accounts","waiting","groups","events","recent","audit"])
    full = a[a.segment=="2017-26"].set_index("variant")
    best = full.loc["retest"]
    cases = audit[audit.segment=="2017-26"].set_index("variant")
    years = ["2017-26",*s.r.P]
    ui,css = toggles("period",[(p.replace("-","–"),MD.render(accounts(a,p))) for p in years])
    b,_ = s.f.data.load("new")
    charts,css2 = toggles("case",[(row.stock+" "+tr[tr.stock==row.stock].name.iloc[0],candles(b,row))
                                 for row in x[x.higher & x.day.ge("2026-01-01")].itertuples()])
    t = table(["股票","進場方式","進場日","出場或估值日","狀態","淨報酬"],
              [[z.stock+" "+z.name,LABEL[z.method],z.entry,z.end,REASONS[z.reason],f"{z.net:+.2f}%"] for z in tr.itertuples()])
    checks = []
    for suffix,name in [("","全部保留"),("_no2355","移除敬鵬"),("_no3715","移除定穎投控"),("_old","兩筆都移除")]:
        d,e = cases.loc["break"+suffix],cases.loc["retest"+suffix]
        checks.append([name,f"{d.cagr:.2f}%",f"{e.cagr:.2f}%",f"{e.vs_break:+.2f}",f"{e.gain:+.2f}"])
    sensitivity = table(["2017–26 重跑","突破即買","等回測","回測對突破差","回測對 E2 差"],checks)
    wait = table(["期間","完整筆數","突破日數","回測成交","突破即買","等回測","差額"],
                 [[r.period.replace("all","全期").replace("-","–"),r.n,r.days,r.bought,
                   f"{r.direct_day:+.2f}%",f"{r.wait_day:+.2f}%",f"{r.gain_day:+.2f}"] for r in w[w.pool=="higher"].itertuples()])
    desc = {"thin":"縮量，低於 1 倍","normal":"1 至未滿 3 倍","burst":"爆量，至少 3 倍",
            "below":"兩線皆未站上","only20":"站上 20 日線，未過季線","above60":"站上 60 日季線"}
    group = g[g.period=="all"].set_index(["pool","group"])
    groups = []
    for k,name in desc.items():
        d,e = group.loc[("higher",k)],group.loc[("all",k)]
        groups.append([name,int(d.n),f"{d.direct_day:+.2f}%",f"{d.win_day:.1f}%",int(e.n),f"{e.direct_day:+.2f}%"])
    split = table(["突破當日","主樣本筆數","主樣本報酬","主樣本勝率","全部筆數","全部報酬"],groups)
    start = f"""# 突破後等回測，優勢來自哪裡？

強哥選股研究・第三十五輪　｜　2026-12-23　｜　歷史快照至 2026-12-18

**等回測是唯一通過本輪完整帳戶門檻的方案，但移除敬鵬或定穎投控任何一筆，對突破即買的優勢就消失。** 2017–26 年十檔帳戶年化中位數為 {best.cagr:.2f}%，突破即買為 {full.loc['break','cagr']:.2f}%，正式 E2 為 {full.loc['E2','cagr']:.2f}%。保留為前瞻觀察項目，正式 E2 和每晚追蹤維持原狀。

沿用第三十四輪的底部候選。右腳形成當天，等權科技收盤低於此前 60 日最低收盤，個股右腳高於左腳。等到 E1 訊號出現後，20 個交易日內收盤突破頸線，才比較隔日開盤買或等回測。以下差額均為百分點，帳戶差先按相同排序逐組相減再取中位數。

## 一、兩筆交易就能改變結論

最近一期只有以下三筆符合主條件的突破。全表為歷史模擬，估值包含滑價與稅費。

{t}

敬鵬延後三個交易日進場，原本會在 11 月 20 日停損，改為 12 月 1 日停利。定穎投控直接買的部位到資料截止日仍在持有，+4.09% 是帳面值。這兩筆都沒有走完事前要求的 81 日觀察期，帳戶按日估值，單筆事件檢驗則排除兩筆。

"""
    mid = f"""
### 拿掉這兩筆後再比較

下面是看過初步結果後才做的檢查。每次只移除對應的底部機會，兩種進場方式同步移除，正式 E2 訊號保留。

{sensitivity}

只算到 2025 年底，等回測相對突破即買的配對年化差為 −0.71 點。完整帳戶相對 E2 有改善，但新增的「等回測」步驟能否持續增值，仍要靠後續訊號驗證。

## 二、每次突破都等回測，容易漏掉什麼？

突破後 20 個交易日內，第一次低點不高於頸線的 103% 且收盤守住頸線，下一交易日開盤買。若先跌破右腳、收盤低於頸線 97% 或缺價就取消。逾時持現。所有突破均列入分母，先在同一突破日內平均，再跨日等權。

{wait}

主樣本共有 63 筆突破，60 筆有完整觀察期。等回測少賺 1.17 點，按突破年份分塊重抽 5,000 次，中間 95% 的差值範圍為 −2.88 至 +0.61 點。最近一期僅有一個完整突破日。三期方向及樣本量沒有通過事前穩定性檢查。

- 逐筆看，48 筆成功回測並成交者，直接買平均 +4.87%，等回測 +4.95%。只看這些股票會漏掉另外 12 筆。
- 8 筆在等待中失效，直接買平均 +0.27%。另有 4 筆逾時，直接買平均 **+19.60%**，全發生於 2012–16 年。等待的主要代價是錯過這些漲幅。
- 放寬至全部 E1，207 筆完整事件中，等回測相對突破即買的日等權差只有 +0.01 點。保留每檔同日第一筆後剩 205 筆，差距仍約 +0.01 點。全部 E1 包含主樣本，不能當作獨立驗證。

## 三、突破需要帶量或大盤轉強嗎？

量比為突破日成交股數除以前 20 個交易日均量。指數採等權科技，均線含突破日。下表按突破日等權，採突破即買。前三列按量分組，後三列按指數位置分組。同一股票在兩種分類各計一次。

{split}

**沒有足夠證據要求帶量。** 主樣本縮量只有兩筆，無法用它的高報酬判定縮量較好。一般放量比爆量的日等權報酬高，但剔除爆量後，帳戶年化由 25.02% 降至 24.63%。

**兩條均線都未站上時，平均報酬最低。** 不同組的突破日期不同，可能反映市場環境。只准站上季線時買入，2017–26 年只剩兩筆底部成交，2024–26 一筆都沒有。這條件通過相對 E2 的數值門檻，卻沒有勝過原突破。表中的季線組包含所有站上季線者，帳戶的 20 日線條件則單獨判斷。

## 四、十檔帳戶與資金限制

基準為第十一輪正式 E2，其他列均在 E2 上加入底部訊號。E2 同日優先。比較欄均相對 E2，回檔改善為正代表回檔變淺。排序勝出為 200 組排序中年化較高的比例。未買到 E2 是原帳戶買到、加底部股後沒有買到的 E2 筆數，不扣掉另買到的機會。

"""
    end = f"""
- **等回測**相對 E2 全段配對年化多 {best.gain:.2f} 點，200 組排序全數領先。最大回檔的配對差中位數為零，其中 91 組較深、100 組持平、9 組較淺。各自最大回檔中位數分別為 −24.83% 和 −24.32%，與配對差的計算順序不同。
- **對突破即買**，等回測的配對年化多 {best.b_gain:.2f} 點、回檔改善 {best.b_risk:.2f} 點，{best.b_win:.0f}% 排序勝出。2012–16、2017–23 兩期的年化差卻分別為 −0.19、−0.87 點，2024–26 才轉為 +2.63 點。十檔帳戶受進場時間與共用資金影響，和固定觀察期的逐筆報酬不能直接對比。
- **限制底部資金**確實減少了沒買到的 E2 交易，但三個上限的年化皆低於原突破。三組各有 197／200 組排序的最大回檔起訖日和深度與原突破相同，最常見的低點仍是 2026-12-08。限制持倉沒有解決這次最大回檔。

## 五、驗證與下一步

1. 沿用電子九業、右側底部 E1 與 AI 硬體週線突破 E2。E1 採正負 20% 停利停損、最長 60 日，E2 採雙破季線清倉與 15% 移動停利。單邊滑價 0.1%、來回稅費 0.6%。一字鎖死不買，鎖跌停延後賣。事件以突破日分期，當期須有完整 81 個後續交易日，提早出場持現。
2. 十檔帳戶每格為前日權益十分之一，少於半格不買，當天賣出的資金隔日才用。資金上限扣除前一日尚持有的底部股淨值及當天已分配金額，漲價超限不強賣。2012–16 獨立，2017–26 連續並切段。原 E2 和突破即買各 800 組分期結果已與上輪核對。
3. 相對 E2 須有正的全段配對年化差、至少 75% 排序勝出、回檔不加深、三期年化皆不落後。另須相對原突破全段配對年化差正且回檔不加深。200 組排序共用同一段行情，歷史有存續偏差、題材名單偏差及重複檢驗問題。
4. 下一步在新的突破日同步記錄突破價與頸線。若 20 日內沒有回測，保留原突破交易的後續報酬；若回測成功，配對比較兩條出場路徑。這能同時衡量延後進場的好處和錯過強股的成本。

[事前設計](lin_round35/design.md) · [上一輪](lin_round34_20261223.md) · [直播索引](lin_round13/rules_catalog.md) · [突破事件](lin_round35/events.csv) · [回測結果](lin_round35/waiting.csv) · [分組](lin_round35/groups.csv)

[各期帳戶](lin_round35/accounts.csv) · [逐組排序](lin_round35/seeds.csv) · [門檻](lin_round35/verdict.csv) · [移除交易重跑](lin_round35/audit.csv) · [近期交易](lin_round35/recent.csv)

於 backend 目錄使用研究快照、第十一輪快取與第三十四輪輸出重現。

    python -X utf8 research_lin_round35.py
    python -X utf8 research_lin_round35_results.py
    python -X utf8 research_lin_round35_html.py
    python -X utf8 -m unittest tests.test_research_lin_round35
"""
    text = start+mid+"### 2017–26\n\n"+accounts(a,"2017-26")+"\n"+end
    text += "\n## 附表・分期帳戶\n"+"".join("\n### "+p.replace("-","–")+"\n\n"+accounts(a,p)+"\n" for p in s.r.P)
    REPORT.with_suffix(".md").write_text(text,encoding="utf8")
    body = MD.render(start)+charts+MD.render(mid)+ui+MD.render(end)
    body = body.replace("<table>",'<div class="scroll"><table>').replace("</table>","</table></div>")
    style = STYLE+css+css2+"svg{font:15px system-ui;fill:#1b4042;min-width:640px;width:100%}aside{margin:20px 0}strong{font-weight:700}"
    html = ('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>強哥研究 35｜突破後等回測</title><style>'+style+
            '</style><body><main>'+body+'</main></body></html>')
    REPORT.with_suffix(".html").write_text(html, encoding="utf8")


if __name__=="__main__":
    render()
