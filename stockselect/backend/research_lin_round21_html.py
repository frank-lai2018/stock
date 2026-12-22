"""Offline HTML and Markdown for the December 22 Round 21 snapshot."""
import pandas as pd
from markdown_it import MarkdownIt
from research_lin_round21 import OUT, FULL, PERIODS

REPORT = OUT.parent / "lin_round21_20261222"
NAMES = dict(Q="營收＋突破＋控盤", H12="營收破前 12 月高", H24="營收破前 24 月高",
             HR="營收破資料期高", G3="連三月年增正", ACC="三月年增加速",
             F3="外資連買三日", T3="投信連買三日", FT5="外資、投信五日皆買超",
             OWN="外資持股升 1 點", MD="前日融資急減後漲", only_H12="只買 12 月新高",
             only_H24="只買 24 月新高")
POOLS = {"tech":"電子九業", "market":"跨產業"}
MD = MarkdownIt().enable("table")


def load(name):
    return pd.read_csv(OUT / (name + ".csv"))


def table(header, rows):
    def line(items):
        return "| " + " | ".join(map(str,items)) + " |"
    return "\n".join([line(header), line(["---"] + ["---:"]*(len(header)-1)), *map(line,rows)])


def accounts(pool, period=FULL, mode="regular"):
    d = load("accounts")
    block = d[(d.pool == pool) & (d.segment == period) & (d["mode"] == mode)]
    return table(["方案", "年化", "最大回檔", "夏普", "進場筆數", "年化差", "回檔改善", "勝出"],
                 [[x.variant+" "+NAMES[x.variant], f"{x.cagr:.2f}%", f"{x.mdd:.2f}%", f"{x.sharpe:.2f}",
                   f"{x.entries:g}", *([f"{x.gain:+.2f}",f"{x.risk:+.2f}",f"{x.beat:.1f}%"]
                                      if x.variant != "Q" else ["—"]*3)] for x in block.itertuples()])


def events(pool, period="2012-26"):
    d = load("events")
    block = d[(d.pool == pool) & (d.segment == period)]
    return table(["條件", "符合／對照筆數", "達 50%", "對照", "差額", "同日差", "去重差", "達 100%", "對照"],
                 [[x.signal+" "+NAMES[x.signal],f"{x.n:,}／{x.control:,}",f"{x.hit50:.2f}%",f"{x.ref50:.2f}%",
                   f"{x.gap:+.2f}", f"{x.date_gap:+.2f}", f"{x.distinct_gap:+.2f}",
                   f"{x.hit100:.2f}%", f"{x.ref100:.2f}%"] for x in block.itertuples()])


def joint():
    x = load("joint")
    return table(["條件", "筆數", "達 50% 筆數", "達 50%", "達 100%", "去重後達 50%"],
                 [[["兩項皆無","僅外資連買","僅營收創高","兩項皆有"][2*t.H24+t.F3],
                   t.n,t.n50,f"{t.hit50:.2f}%",f"{t.hit100:.2f}%",f"{t.first_hit50:.2f}%"]
                  for t in x[x.segment=="2012-26"].itertuples()])


def annual():
    x = load("annual").pivot(index="year",columns="variant",values="total")
    return table(["年度","電子 Q","F3 優先","只買 H24"],
                 [[y,*[f"{row[k]:+.2f}%" for k in ("Q","F3","only_H24")]] for y,row in x.iterrows()])


def narrative():
    return """# 週線突破後，哪些股票值得排前面？

強哥選股研究・第 21 輪　｜　2026-12-22　｜　歷史快照截至 2026-12-18

**電子股同日出現多檔合格訊號時，優先買進突破前外資已連買三個交易日的股票（F3），是唯一通過本輪事前帳戶門檻的方案。** 其餘合格股票仍可買。建議列入前瞻對照，正式 E2 維持原狀。

## 為什麼優先追蹤 F3？

2017–26 電子九業十檔帳戶的年化中位數由 22.48% 升至 **26.62%**，最大回檔由 −28.15% 縮至 −27.20%，夏普由 1.08 升至 1.25。依 200 組相同排序配對，年化差中位數 +4.14 個百分點，180 組勝出。第 5 至 95 百分位為 −0.42 至 +9.03 點，有些排序仍會落後。

| 電子股帳戶 | 2012–16 年化差 | 2017–23 | 2024–26 | 2017–26 | 開盤壓測差 |
|---|---:|---:|---:|---:|---:|
| 外資連買三日優先 | +1.48 | +2.60 | +7.58 | +4.14 | +4.34 |
| 營收破前 24 個月高點優先 | −1.30 | +3.95 | +7.29 | +4.95 | +5.50 |
| 只買營收破前 24 個月高點 | −5.12 | +1.13 | +21.59 | +7.40 | +7.80 |

F3 三期年化都改善，分期風險仍有差異。2012–16 與 2024–26 的配對最大回檔分別擴大 0.45 和 0.83 點。2024–26 年化 36.46%，仍低於[前輪 0050 含息](lin_round12/benchmark.csv)的 42.23%。

**營收突破前 24 個月高點（H24）分期差異很大。** 只買 H24 在電子與跨產業的全段年化分別為 29.67%、28.47%，但早期各落後 5.12、1.89 點，全段配對最大回檔各擴大 0.33、2.99 點，兩池都沒通過。只買電子 H24 在 2023 年僅賺 5.62%，基準為 51.63%。2025 年卻賺 90.82%，基準為 43.23%。

## 大波段和帳戶績效分開檢查

完整觀察 120 個交易日的電子股訊號共 3,876 筆，跨產業 6,411 筆，兩池有重疊。下表比較各條件與同一 Q 池內可判定但未符合者。達標指扣成本後的結算報酬。持有期間短暫碰到目標、後來回落的股票不算達標。

- 電子 F3 共 1,038 筆，73 筆達 50%，21 筆翻倍。50% 命中率為 7.03%，對照 5.23%。早期命中率差 −0.28 點，未通過事件判準。
- 電子 H24 共 1,288 筆，90 筆達 50%，23 筆翻倍。全期 50% 命中率高出 1.83 點，但早期差 −0.15 點。電子池沒有單項通過三期事件門檻。
- 跨產業 H12、H24 和成長加速 ACC 通過事件判準，其中 H24 三期差為 +1.02、+0.87、+3.39 點。ACC 優先的帳戶年化差卻為 −0.85 點。訊號平均品質和資金有限時的實際買進結果可能不同。
- 融資急減後轉強 MD 在 313 筆中僅 18 筆達 50%，相較其他當天收漲的候選僅多 0.05 點，同日差為 −0.37 點。融資門檻尚缺乏支持。

## 事後追查一｜結果是否靠少數大贏家？

從電子 Q 候選按 2017–26 每檔最大已結束交易淨報酬排序，移除前五檔的全部訊號，基準及實驗組一起重新交易。另逐一扣掉各曆年的對數報酬和對應天數，這項計算沿用原持倉。兩項診斷都不參與事前判準。

| 電子股方案 | 剔除五檔後年化 | 對同步剔除基準差 | 配對勝出 | 逐一扣掉任一年後的年化差 |
|---|---:|---:|---:|---:|
| Q 基準 | 19.19% | — | — | — |
| F3 優先 | 21.63% | +2.23 | 84% | +3.27 至 +5.58 |
| 只買 H24 | 24.11% | +5.20 | 93.5% | +4.22 至 +13.01 |

F3 優勢在排除五檔後縮小，但仍為正。[剔除清單](lin_round21/excluded.csv)依事後績效選取，只能衡量集中風險。

## 事後追查二｜把營收創高和外資連買放在一起

下表只用兩項皆有資料的電子股，統計 2012–26 三段完整窗口。去重時先對整池保留同股首筆，120 個交易日內其餘訊號不再計入。

""" + joint() + """

兩項皆有的 334 筆來自 227 檔股票，其中 34 筆達 50%、11 筆翻倍。分三期的 50% 命中率為 6.06%、4.96%、22.34%，最近一期貢獻 21 筆，合計結果明顯受近期行情影響。

| 電子股組合，2017–26 | 年化 | 最大回檔 | 進場筆數中位數 | 對 Q 年化差 |
|---|---:|---:|---:|---:|
| 兩項皆符合者優先，其他 Q 仍可買 | 27.67% | −27.94% | 477.5 | +5.38 |
| 僅買兩項皆符合者 | 15.57% | −23.30% | 211 | −6.97 |
| 限 H24，再讓 F3 優先 | 29.83% | −28.30% | 368 | +7.36 |

兩項皆有者優先，相較單用 F3 的配對增量為 +1.37 點，只有 69% 排序勝出，早期差 −0.31 點。限 H24 再按 F3 排序，相對只買 H24 的配對增量僅 +0.23 點。這些組合是看過單項結果後追加的探索，不能當作獨立驗證。

## 完整比較

各方案均以同池 Q 為基準。除「只買」外，所有條件都只調整同日優先順序。年化、回檔、夏普和筆數各取 200 組中位數。年化差、回檔改善均逐種子相減後取中位數，單位為百分點。回檔改善為正代表跌幅縮小。勝出率僅描述同一段行情的排序變動。

"""


def notes():
    return """## 研究方法與資料限制

1. **入場基準**　沿用[第二十輪 Q](lin_round20_20261222.md)。週四收盤突破前十二個完整曆週最高價、當週收紅、站上 50 日線、二十日均成交額至少兩千萬元，加權站上 60 日線。單月營收年增正且三月合計年增至少 20%。帶量飽滿紅 K、漲放跌縮、低點墊高、大盤跌時相對抗跌四項至少兩項。不使用 AI 題材名單。
2. **營收時間**　每月 16 日起用前月，之前用前兩月，要求資料可得日不晚於次月 15 日。H12、H24 嚴格超越前 12、24 個完整月份。HR 自 2010 年起各股首個有效月以來至少 24 個月無缺漏，無法代表上市以來新高。G3 每月年增連續三個月為正。ACC 比較最近與前一組不重疊三個月的合計年增率。快照的可得日期可能為規則推估，未還原每次更正。
3. **籌碼時間**　只用電子股，資料最晚到訊號前一交易日。F3、T3 為外資、投信各自連買三日，週四訊號逢正常交易週看週一至週三。FT5 兩者各自五日合計正。OWN 為外資持股比率二十日增加至少 1 點。[證交所持股統計](https://wwwc.twse.com.tw/zh/trading/foreign/mi-qfiis.html)指出持股變化也受非集中市場交易影響，與[法人淨買超](https://www.twse.com.tw/zh/trading/foreign/t86.html)分開衡量。本機集保分級僅 25 週，無法長期驗證大戶集中。MD 為前日融資餘額單日減至少 5% 且訊號日收漲。依[融資餘額說明](https://www.twse.com.tw/zh/trading/margin/mi-margn.html)，仍有調帳風險。
4. **帳戶**　十格，每格昨收權益一成，現金不足半格不買，同股不重複持有，賣出資金及名額隔日釋放。次日開盤買進，硬停損 20%、最高收盤回落 15%、加權和等權科技雙破季線退出，滑價每邊 0.1%、來回稅費 0.6%。基準用次日全日量價判斷成交，可能帶入當天資訊。壓測只看有效開盤與昨收，開高達 9% 不買、開低達 9% 暫緩賣，未重建委託簿。2017–26 連續運行，2024 年切段時承接原持股。
5. **事件**　買進日算第一日，提早離場後保留淨值至第 120 日，未賣按當日收盤扣成本。各期末空間不足者一律排除，含提前賣出者。缺值不進正反對照，排序仍可候補。MD 事件限訊號日上漲者。同日差先算每天兩組命中率差，再對兩組同時存在的日期等權。去重差按同股 120 日內首筆比較。事件是訊號統計，未受帳戶持股名額限制。
6. **解讀**　[事前設計](lin_round21/design.md)區分事件與帳戶門檻。依[直播規則索引](lin_round13/rules_catalog.md)與本機語音辨識片段延伸，門檻為研究者量化假設。兩池重疊，歷史重複使用，存在存續、分類、資料修訂及多重比較偏差。沒有新增樣本外證據。

### 重現與查核

在 backend 依序執行以下指令。重新計算需前輪本機快取、H 槽 Fundamentals 和 Chips 原始快照。只重建報告可直接執行第四行。

```text
python -X utf8 research_lin_round21.py
python -X utf8 research_lin_round21_stress.py
python -X utf8 research_lin_round21_joint.py
python -X utf8 research_lin_round21_html.py
python -X utf8 -m unittest discover -s tests -p "test_research_lin_round21.py"
```

[逐筆訊號](lin_round21/episodes.csv) · [事件](lin_round21/events.csv) · [事件判準](lin_round21/event_verdict.csv) · [帳戶](lin_round21/accounts.csv) · [帳戶判準](lin_round21/account_verdict.csv) · [種子](lin_round21/seeds.csv) · [壓測](lin_round21/stress.csv) · [組合事件](lin_round21/joint.csv) · [組合帳戶](lin_round21/exploratory_accounts.csv)
"""


def picker(key, labels, panels):
    buttons, cards, css = [], [], []
    for i, (label, panel) in enumerate(zip(labels, panels)):
        ident = f"{key}{i}"
        buttons.append(f'<input id="{ident}" type="radio" name="{key}" {"checked" if not i else ""}>'
                       f'<label for="{ident}">{label}</label>')
        cards.append(f'<section id="view{ident}">{panel}</section>')
        css.append(f'#{ident}:checked ~ #view{ident}{{display:block}}')
    return "<aside>"+"".join(buttons+cards)+"</aside>", "".join(css)


def plot():
    data = load("annual")
    cards = []
    for v in ("F3", "only_H24"):
        bars = []
        for x in data[data.variant==v].itertuples():
            w = abs(x.paired)
            left = 50 - w if x.paired < 0 else 50
            color = "#bf562c" if x.paired < 0 else "#02746a"
            bars.append(f'<div class="bar">{x.year}<span><b style="left:{left}%;width:{w}%;'
                        f'background:{color}"></b></span><strong>{x.paired:+.2f}</strong></div>')
        cards.append("".join(bars))
    return picker("chart", ["外資連買三日優先","只買營收破前 24 月高點"], cards)


STYLE = """
*{box-sizing:border-box}body{margin:0;color:#183338;background:#e9f1ef;font:17px/1.8 system-ui,"Microsoft JhengHei",sans-serif}
main{max-width:1120px;margin:auto;background:white;padding:36px 5% 88px;border-top:6px solid #08685e}
h1{font-size:clamp(26px,4vw,38px);line-height:1.4}h1+p{color:#536969;font-size:15px}
h2{font-size:23px;margin:42px 0 16px;padding-top:18px;border-top:1px solid #bccfcc}h3{font-size:19px}
a,strong{color:#006157}li{margin-bottom:14px}pre,.scroll{overflow:auto}pre{background:#edf3f2;padding:16px}
table{width:100%;border-collapse:collapse;white-space:nowrap;font-size:15px;font-variant-numeric:tabular-nums}
td,th{padding:8px 10px;border-bottom:1px solid #dfebe7;text-align:right}th{background:#163c43;color:white}
td:first-child,th:first-child{position:sticky;left:0;text-align:left}td:first-child{background:white}
tr:hover td{background:#e0f4ef}aside{padding:16px;background:#f3f7f6}section{display:none;margin-top:14px}
input{position:absolute;opacity:0}label{display:inline-block;cursor:pointer;margin:3px;padding:6px 12px;border-radius:5px;border:1px solid #8bb2ac;font-size:15px}
input:checked+label{background:#046359;color:white}input:focus-visible+label{outline:3px solid #dab33b}
.bar{display:grid;grid-template-columns:50px 1fr 76px;gap:10px;align-items:center;font-size:15px;font-variant-numeric:tabular-nums}
.bar strong{text-align:right;color:#17363b}.bar span{height:22px;position:relative;background:linear-gradient(90deg,transparent 49.9%,#95b0aa 50%,transparent 50.1%)}
.bar b{position:absolute;top:4px;height:14px}
@media print{main{padding:0}table{font-size:10px}td,th{padding:4px}label,input{display:none}section{display:block}aside{padding:0}}
"""


def render():
    intro, end = narrative(), notes()
    main = intro
    for p, label in POOLS.items():
        main += f"### {label}帳戶（2017–26）\n\n{accounts(p)}\n\n### {label}事件（2012–26）\n\n{events(p)}\n\n"
    more = "## 電子股年度報酬中位數\n\n" + annual() + "\n\n"
    REPORT.with_suffix(".md").write_text(main + more + end, encoding="utf-8")
    charts, css = plot()
    body = MD.render(intro)
    for p, label in POOLS.items():
        choices = [FULL, *PERIODS, "開盤壓測"]
        tables = [MD.render(f"### {label}帳戶・{seg}\n\n" +
                            (accounts(p, FULL, "opening") if seg == choices[-1] else accounts(p, seg)))
                  for seg in choices]
        switch, style = picker(p+"acc", choices, tables)
        body += f"<h3>{label}｜帳戶</h3>" + switch
        css += style
        periods = ["2012-26", *PERIODS]
        views = [MD.render(f"### {label}事件・{seg}\n\n" + events(p, seg)) for seg in periods]
        switch, style = picker(p+"ev", periods, views)
        body += f"<h3>{label}｜120 日結算命中率</h3>" + switch
        css += style
    body += "<h2>各年相對電子 Q 的報酬差</h2><p>逐種子配對中位數，單位為百分點。中線為零，左側落後，右側領先。</p>"
    body += charts + MD.render(more + end)
    body = body.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")
    html = ('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>強哥研究 21｜營收創高與外資連買</title><style>' + STYLE + css +
            '</style></head><body><main>' + body + '</main></body></html>')
    REPORT.with_suffix(".html").write_text(html, encoding="utf-8")


if __name__ == "__main__":
    render()
