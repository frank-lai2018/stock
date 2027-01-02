"""Render offline Markdown and interactive HTML from the frozen Round 22 CSVs."""
import pandas as pd
from research_lin_round21_html import MD, STYLE, picker, table
from research_lin_round22 import OUT, PERIODS, FULL, ALL

REPORT = OUT.parent/"lin_round22_20261222"
LABELS = dict(Q="原始候選", F2="外資連買 2 日", F3="外資連買 3 日", F5="外資連買 5 日",
              F10="外資連買 10 日", V5="連買 3 日且占比 ≥5%", V10="連買 3 日且占比 ≥10%",
              Vrank="連買 3 日再按占比排序", HL="營收創高且低乖離", HF="營收創高且連買 3 日",
              HFL="雙條件再限低乖離", Layer="三層排序", LayerL="三層再優先低乖離",
              D1="連買窗口提前一天", R3="同日等量隨機優先")
FIELDS = dict(F3="連買三日比例", H24="營收創高比例", HF="兩者兼具比例", ext_pct="突破當天 50 日乖離",
              amount20="20 日均額（百萬元）", ret20="20 日報酬",ret60="60 日報酬",dd20="20 日最大回檔",
              dd60="60 日最大回檔",sd20="20 日日報酬標準差",sd60="60 日日報酬標準差",
              net20="20 日外資淨買占比",net60="60 日外資淨買占比",buy20="20 日買超日比例",buy60="60 日買超日比例")


def load(name):
    return pd.read_csv(OUT/(name+".csv"))


def signed(x):
    return f"{x:+.2f}" if abs(x)>=.005 else "0.00"


def accounts(seg, mode="regular"):
    d = load("accounts")
    block = d[(d.segment==seg)&(d["mode"]==mode)]
    return table(["同日優先條件","年化","最大回檔","夏普","對 Q 年化差","對 F3 年化差","對 F3 回檔改善","勝 F3"],
                 [[f"{x.variant} {LABELS[x.variant]}",f"{x.cagr:.2f}%",f"{x.mdd:.2f}%",f"{x.sharpe:.2f}",
                   signed(x.gain_Q), *([signed(x.gain_F3),signed(x.risk_F3),f"{x.beat_F3:.1f}%"]
                                       if x.variant!="F3" else ["—"]*3)] for x in block.itertuples()])


def events(seg):
    d = load("events")
    x = d[d.segment==seg].set_index(["test","group"])
    labels = [(k,"yes",LABELS[k]) for k in ("F2","F3","F5","F10","HF","HFL")]
    labels += [("ratio",k,n) for k,n in [("low","F3 占比 <5%"),("mid","F3 占比 5% 至未滿 10%"),
                                          ("high","F3 占比 ≥10%")]]
    labels += [("HF_ext","low","雙條件，乖離 ≤20%"), ("HF_ext","high","雙條件，乖離 >20%")]
    rows = []
    for k, group, name in [("Q","all","全部 Q"),*labels]:
        v = x.loc[(k,group)]
        rows.append([name,int(v.n),int(v.n50),f"{v.hit50:.2f}%",int(v.n100),f"{v.hit100:.2f}%",
                     int(v.clean_n),f"{v.clean50:.2f}%"])
    return table(["條件","筆數","達 50%","比率","翻倍","比率","去重筆數","去重達 50%"],rows)


def profiles(seg):
    d = load("matched")
    return table(["特徵","同日數","翻倍組","未翻倍組","差","按年重抽中間 95%","去重差"],
                 [[FIELDS[x.feature], x.days,f"{x.case:.2f}",f"{x.control:.2f}",signed(x.delta),
                   f"{signed(x.p025)} 至 {signed(x.p975)}", signed(x.clean_delta)]
                  for x in d[d.segment==seg].itertuples()])


def annual():
    return table(["年度","外資連買三日 F3","三層排序","配對報酬差"],
                 [[x.year,f"{x.F3:.2f}%",f"{x.Layer:.2f}%",signed(x.gain)] for x in load("annual").itertuples()])


INTRO = """# 週線突破時，先買哪一檔？

強哥選股研究・第 22 輪　｜　2026-12-22　｜　電子九業歷史快照截至 2026-12-18

**最值得做前瞻對照的是三層排序（Layer）。** 當同日出現多檔合格股票，先買外資已連買三日且營收突破前 24 個月高點者，再買其他外資連買三日者，最後由其餘候選補位。各層內沿用相同亂數決定先後。這是研究假設，未修改正式 E2。

| 2017–26 十檔帳戶 | 年化 | 最大回檔 | 夏普 | 對 F3 配對年化差 |
|---|---:|---:|---:|---:|
| 原始營收與控盤候選 Q | 22.48% | −28.15% | 1.08 | −4.14 |
| 外資連買三日優先 F3 | 26.62% | −27.20% | 1.25 | — |
| 僅將兩項兼具者排前 HF | 27.67% | −27.94% | 1.27 | +1.37 |
| **三層排序 Layer** | **29.14%** | **−27.41%** | **1.34** | **+2.54** |

HF 與 Layer 都先買雙條件股，差別在第二順位。保留外資連買者的第二順位後，對 HF 的配對年化差為 +1.30 點，78.5% 排序勝出。對 F3 則為 180／200 組勝出，配對年化差第 5 至 95 百分位為 −0.71 至 +5.54 點。

## 分期檢查與風險

| 期間 | F3 年化 | 分層年化 | 配對年化差 | 配對回檔改善 | 勝出比例 |
|---|---:|---:|---:|---:|---:|
| 2012–16 | 10.90% | 11.73% | +0.77 | −0.10 | 76.0% |
| 2017–23 | 22.86% | 24.87% | +2.03 | +0.64 | 85.0% |
| 2024–26 | 36.46% | 39.26% | +3.63 | −0.37 | 72.5% |
| 2017–26 | 26.62% | 29.14% | +2.54 | 0.00 | 90.0% |
| 2017–26 開盤壓測 | 26.58% | 29.78% | +3.26 | −0.06 | 96.5% |

各欄取 200 組的中位數。配對差先在同一隨機種子內相減，再取中位數，單位為百分點。回檔改善為正代表跌幅縮小。勝出比例反映同日候選排序的影響，無法當成未來獲利機率。2024–26 分層年化仍低於[前輪 0050 含息](lin_round12/benchmark.csv)的 42.23%。

**回檔判準剛好壓線。** [原始浮點結果](lin_round22/raw_risk.csv)顯示分層對 F3 的配對回檔差為 −5.33 × 10⁻¹⁵ 點，因此[原始判定](lin_round22/verdict.csv)未通過。以 60 位十進位精度獨立重算 200 組，對極接近零的 11 組再從最近一次空手起，以原交易路徑的精確分數重建高點與谷底，確認 11 組完全相等。其餘 92 組改善、97 組惡化，中位數為零。依[原定非負門檻](lin_round22/design.md)，[複核後通過](lin_round22/layer_audit.csv)。配對差平均仍是 −0.16 點，各自回檔中位數也擴大 0.21 點，沒有降低風險的證據。

**事後壓力測試。** 依前輪[五檔大贏家清單](lin_round21/excluded.csv)同步剔除並重跑交易後，分層與 F3 年化分別為 23.14% 和 21.63%，配對差 +1.63 點，87.5% 勝出。另逐一扣掉一個曆年對數報酬和天數、保留原跨年持倉，優勢介於 +1.10 至 +3.11 點，扣掉 2019 年最小。這兩項並未納入事前判準。

## 外資買多久、買多少？

- 前 2、3、5 日連買優先在三個時期及開盤壓測均領先 Q，符合事前穩定區間定義。全段以三日最高，早期則兩日較強。延長到十日後，全段對 Q 的配對年化優勢只剩 0.40 點。
- F3 對同日等量隨機優先 R3 多 4.35 點，86.5% 勝出。把三日窗口再往前挪一天 D1，年化降到 24.07%。接近突破當下的交易行為值得追蹤。
- 在 F3 內，外資三日淨買占比由不足 5%、5% 至未滿 10%、至少 10%，達 50% 的比例依序為 6.27%、6.84%、7.50%。但改用占比排序的帳戶年化只有 24.94%，比 F3 少 1.55 點。占比愈大愈優先沒有改善帳戶。
- 將雙條件股按距 50 日均線的乖離分組，20% 以內者有 11／154 筆達 50%，超過 20% 者有 23／180 筆。優先低乖離的 LayerL 比 Layer 少 1.01 點，對 F3 勝出率為 74.5%，未達 75% 門檻。此結果只適用於已通過 Q 的突破股，不能推論追高普遍有利。

## 先有營收創高，還是外資先買？

本機兩份營收快照的可得日一律是次月 10 日，缺乏逐公司真實公告時間。只能比較策略開始使用新月份資料的前後。以營收月次月 16 日或之後首個交易日為切換點，前後各五個交易日內檢查有無連買三日，後窗含切換日且須在突破前結束。

| 連買出現位置 | 訊號數 | 達 50% | 翻倍 |
|---|---:|---:|---:|
| 兩側都沒有 | 398 | 6.03% | 2.01% |
| 僅切換前 | 183 | 7.10% | 1.64% |
| 僅切換後 | 195 | 7.18% | 3.08% |
| 前後都有 | 143 | 6.99% | 0.00% |

1,288 筆創高事件中，322 筆觀察時間不足、47 筆資料不全。再限兩種切點都能判定的 902 筆，16 日切換時僅前／僅後達標率為 7.26%／7.33%，移至 11 日則為 7.23%／6.22%。方向會改變，無法判斷真實公告前後哪種較佳。
"""

PROFILE = """## 從翻倍訊號回看突破前的特徵

3,876 筆完整事件中，57 筆在扣成本、依規則出場或持有至第 120 日後翻倍，來自 34 檔股票。先在同日各取翻倍與未翻倍組平均，再讓各日等權。特徵缺漏時只比較當天兩側都有資料的日期。除均額以新台幣百萬元表示，其餘單位為 %，差為百分點。

**最明顯的差別是雙條件同時出現。** 在有完整雙條件資料的 40 個配對日，翻倍組有 16.67% 具備雙條件，未翻倍組為 7.96%。這是回看特徵的比例。反過來，當時的 334 筆雙條件訊號中有 11 筆翻倍，命中率為 3.29%。兩個分母不可互換。

前 20／60 日漲幅、回檔、波動及外資淨買占量的年度重抽差值範圍都跨越零。另有一項[事後敏感度檢查](lin_round22/amount_check.csv)，同日按平均成交額比較時翻倍組較小，改按日內中位數再做日等權，方向翻轉。暫不採用低成交額條件。重抽以整個訊號年為單位、固定種子 5,000 次，未做多重比較校正，不能作為因果證據。
"""

NOTES = """## 樣本、規則與重現

沿用[第二十一輪](lin_round21_20261222.md)及[直播索引](lin_round13/rules_catalog.md)。未另核聽新影片。這套門檻是研究代理。Q 先篩單月營收年增為正、三月合計年增至少 20%、加權站上季線、二十日均額至少 2,000 萬元、個股站上 50 日均線、週四紅週 K 突破前十二個完整週高點，並符合四項控盤品質中的至少兩項。H24 要求可用月份營收嚴格高於前 24 個月。研究不使用 AI 名單，仍可能有分類、存續與資料修訂偏差。

籌碼與前期量價最晚取突破前一交易日，乖離採突破收盤。F3 在正常交易週看週一至週三。占比為同三日外資淨買股數合計除以成交股數合計。[證交所三大法人報表](https://www.twse.com.tw/zh/trading/foreign/t86.html)以股計，包含鉅額等交易。若單日淨額絕對值超過成交量，整窗占比視為不明，保留原買賣方向。Vrank 在 F3 內分三檔，V5、V10 僅將達門檻者優先。所有排序均保留其餘 Q，沒有強制排除。

十檔帳戶，每格昨收權益一成，現金不足半格不買，同股不重複，賣出資金與空位隔日可用。次日開盤買入，買價下方 20% 硬停損、最高收盤回落 15% 及加權與等權科技雙破季線出場。單邊滑價 0.1%、來回稅費 0.6%。舊成交判定用到次日全日量價，壓測僅用有效開盤與昨收，開高達 9% 不買、開低達 9% 暫緩賣出。未模擬真實排隊。2012–16 獨立運行，2017–26 連續運行。

4,248 筆 Q 中僅保留分期內觀察期完整者作事件統計，含提早賣出的部位。買進日為第一日，提早賣出後保留現金，其餘按第 120 日收盤扣成本。去重保留同股首筆並略過隨後重疊窗口。連買天數為至少該天數，彼此有重疊。歷史已反覆使用，研究沒有新增獨立樣本外資料。

在 backend 執行下列指令。完整重算需前輪本機快取，重建報告只需第三行與研究 CSV。

```text
python -X utf8 research_lin_round22.py
python -X utf8 research_lin_round22_stress.py
python -X utf8 research_lin_round22_html.py
python -X utf8 -m unittest discover -s tests -p "test_research_lin_round22.py"
```

[帳戶](lin_round22/accounts.csv) · [種子](lin_round22/seeds.csv) · [事件](lin_round22/events.csv) · [逐筆](lin_round22/episodes.csv) · [同日配對](lin_round22/matched.csv) · [精度複核](lin_round22/precision.csv) · [年度壓測](lin_round22/stress.csv)
"""


def render():
    title = "## 十檔帳戶比較（2017–26）"
    event_title = "## 120 日事件比較（2012–26）"
    annual_title = "## 逐年報酬與配對差"
    md = "\n\n".join([INTRO,title,accounts(FULL),event_title,events(ALL),PROFILE,
                         profiles(ALL),annual_title,annual(),NOTES])
    REPORT.with_suffix(".md").write_text(md,encoding="utf-8")
    panels = {}
    css = STYLE
    for key, choices, view in [("acc",[FULL,*PERIODS,"開盤壓測"],accounts),
                               ("ev",[ALL,*PERIODS],events),("match",[ALL,*PERIODS],profiles)]:
        cards = [MD.render("### "+label+"\n\n"+(view(FULL,"opening") if label=="開盤壓測" else view(label)))
                 for label in choices]
        panels[key],extra = picker(key,choices,cards)
        css += extra
    d = load("annual")
    bars = []
    for row in d.itertuples():
        color = "#006e64" if row.gain >= 0 else "#ac4a24"
        bars.append(f'<div class="bar">{row.year}<span><b style="background:{color};'
                    f'left:{50+min(0,row.gain)*2.5}%;width:{abs(row.gain)*2.5}%"></b></span>'
                    f'<strong>{signed(row.gain)}</strong></div>')
    body = (MD.render(INTRO)+"<h2>十檔帳戶比較</h2>"+panels["acc"]+"<h2>120 日事件比較</h2>"
            +panels["ev"]+MD.render(PROFILE)+panels["match"]+MD.render(annual_title)
            +"<p>三層排序對 F3 的年度配對報酬差，中央為零，右側為領先。單位為百分點。</p>"
            +"".join(bars)+MD.render(annual()+"\n\n"+NOTES))
    body = body.replace("<table>",'<div class="scroll"><table>').replace("</table>","</table></div>")
    html = ('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>強哥研究 22｜外資連買與營收創高的排序</title><style>'+css+
            '</style></head><body><main>'+body+'</main></body></html>')
    REPORT.with_suffix(".html").write_text(html, encoding="utf-8")


if __name__=="__main__":
    render()
