"""Offline reports. Tables only require tracked research CSVs."""
import pandas as pd
from research_lin_round21_html import MD, STYLE, picker, table
from research_lin_round23 import OUT,FULL,ALL,PERIODS

REPORT=OUT.parent/"lin_round23_20261222"
RULE=dict(Layer="原三層排序",First="首破優先",Second="第二次優先",Repeat="連續創高優先",
          Base60="整理至少 60 日優先",Fresh="新多頭未發散優先",Moderate="溫和量優先",
          Burst="爆量優先",LateMA="發散多頭排後",LateHot="過熱排後",LateBurst="爆量排後",
          DropHot="直接排除過熱")
GROUPS={
    "stage":("過去 12 週的突破次數",{"first":"首破","second":"第二次","later":"第三次以上"}),
    "sequence":("是否連續突破",{"first":"首破","repeat":"前週也突破","restart":"間隔後再突破"}),
    "range_days":("符合整理的最長窗口",{"0":"不足 20 日","20":"20 日","40":"40 日","60":"60 日","120":"120 日"}),
    "ma_state":("均線排列",{"fresh":"新多頭未發散","fresh_wide":"新多頭發散","old":"原多頭未發散",
                           "old_wide":"原多頭發散","other":"未多頭排列"}),
    "volume_band":("突破日量比",{"dry":"低於 1 倍","moderate":"1 至未滿 2 倍",
                               "strong":"2 至未滿 3 倍","burst":"至少 3 倍"}),
    "heat":("過熱分數",{str(i):str(i)+" 分" for i in range(5)}),
    "flow_return":("突破前 20 日漲幅與外資前三日淨額",{"high_sell":"漲 ≥30% 且淨賣","high_other":"漲 ≥30% 且未淨賣",
                                                   "low_sell":"漲 <30% 且淨賣","low_other":"漲 <30% 且未淨賣"}),
    "calendar_stage":("排除整週休市影響的敏感度",{"first":"首破","second":"第二次","later":"第三次以上"})}


def read(name):
    return pd.read_csv(OUT/(name+".csv"))


def account_table(seg=FULL,mode="regular"):
    x=read("accounts")
    x=x[(x.segment==seg)&(x["mode"]==mode)]
    rows=[]
    for t in x.itertuples():
        detail=[f"{t.gain:+.2f}",f"{t.risk:+.2f}",f"{t.beat:.1f}%"] if t.variant!="Layer" else ["—"]*3
        rows.append([RULE[t.variant],f"{t.cagr:.2f}%",f"{t.mdd:.2f}%",f"{t.sharpe:.2f}",f"{t.entries:g}",*detail])
    return table(["同層選股規則","年化","最大回檔","夏普","進場筆數","年化差","回檔改善","勝出"],rows)


def event_table(key,seg=ALL):
    x=read("events")
    title,names=GROUPS[key]
    block=x[(x.segment==seg)&(x.feature==key)].set_index("group")
    rows=[]
    for k,name in {**names,"unknown":"資料不全"}.items():
        if k not in block.index:
            continue
        v=block.loc[k]
        rows.append([name,int(v.n),f"{v.fast_loss:.2f}%",f"{v.hit50:.2f}%",f"{v.hit100:.2f}%",
                     f"{v.mean120:+.2f}%",*([f"{v.clean_loss:.2f}%",f"{v.clean_hit:.2f}%"] if v.clean_n else ["?","?"])])
    return "### "+title+"\n\n"+table(["分組","訊號數","短期失利","達 50%","翻倍","平均淨報酬","去重失利","去重達 50%"],rows)


def chart(feature,metric):
    t=read("events")
    _,names=GROUPS[feature]
    d=t[(t.segment==ALL)&(t.feature==feature)].set_index("group")
    bars=[]
    for k,label in names.items():
        v=d.loc[k,metric]
        color="#b8512c" if metric=="fast_loss" else "#00776c"
        bars.append(f'<div class="bar"><span class="lab">{label}</span><span><b style="width:{v*2.5:.2f}%;'
                    f'background:{color}"></b></span><strong>{v:.2f}%</strong></div>')
    return "".join(bars)


INTRO="""# 週線突破後，哪些股票容易快速回落？

強哥選股研究・第二十三輪　｜　2026-12-22　｜　電子九業，歷史快照截至 2026-12-18

**保留原三層排序。** 本輪 11 種改法都未通過[事前門檻](lin_round23/design.md)。最接近的是同層內把爆量股排到後面，2017–26 年化由 29.14% 升至 30.35%，但 2012–16 落後 0.36 個百分點。建議只列前瞻比較，不改正式 E2。

## 過熱警示能辨認短期風險，不能直接判定行情結束

以下四項各計一分，全部資料齊備才評分。漲幅和外資只取到週三或訊號前一個交易日，均線及成交量使用週四收盤資料。

1. 突破前 20 個交易日股價已漲至少 30%。
2. 5 日線高於 20 日線、20 日線高於 60 日線，且 5 日線比 60 日線高至少 20%。
3. 週四成交量達此前 20 個交易日均量的 3 倍。
4. 突破前三個交易日外資合計淨賣超。

| 過熱分數 | 訊號數 | 20 日虧損至少 10% | 120 日賺至少 50% | 120 日翻倍 |
|---|---:|---:|---:|---:|
| 0–1 分 | 2,278 | 15.19% | 5.53% | 1.14% |
| 2–4 分 | 1,525 | 29.18% | 6.03% | 1.97% |

兩分以上的短期失利率多 13.99 點。分三期仍分別多 10.88、13.96、12.09 點。只比較同一訊號日、同一選股優先層的股票，差距縮至 7.51 點。剔除同股 120 日內重複訊號後，差距為 14.61 點。73 筆缺值未分組。

高分組仍有 92 筆結算賺至少 50%，其中 30 筆翻倍。若將它們全部排除，歷史帳戶也會錯失部分大贏家。這兩種結果可以出現在同一批股票，沒有理由把過熱分數直接當成末升段標記。

## 為什麼剔除過熱股反而落後？

2017–26 年 2,997 筆候選中，剔除過熱會刪去 1,354 筆。事後另做隨機比較，在每個日期與排序層內，隨機保留與剔除過熱後一樣多的股票，再按原序買進。

| 帳戶 | 年化 | 最大回檔 | 進場筆數 | 完整窗口內達 50%／翻倍筆數 |
|---|---:|---:|---:|---:|
| 原三層排序 | 29.14% | −27.41% | 470 | 29／12 |
| 同層內過熱排後 | 29.62% | −28.52% | 458 | — |
| 直接剔除過熱 | 22.88% | −29.02% | 398 | 24／8 |
| 同日同層等量隨機剔除 | 23.27% | −26.27% | 423 | 26／9 |

兩種剔除方式對基準的配對年化差都約 −6.10 點。直接剔除過熱對隨機剔除僅差 −0.19 點，46% 排序勝出。縮小候選池已有相近的績效損失。此對照固定候選數，實際進場及持倉仍會不同。表內筆數為各自中位數，達標統計只用分期內有完整觀察窗口的買進。

## 盤整久、首破、多頭剛形成，各自代表什麼？

- **整理時間長，短期失利與大波段都較少。** 至少 60 日整理組的短期失利率為 13.46%，較短組為 25.30%。但達 50% 的比率也由 6.40% 降至 4.51%，兩項差距在三期、同日同層及去重比較都同方向。四個固定窗口中，以符合 20 日但未達 40 日者的 50% 命中率最高，為 7.89%，不可據此認定最佳天數。
- **首破的優勢有限。** 首破與第三次以上突破的短期失利率分別為 18.44% 和 23.23%。略過市場整週休市造成的資料缺口後，兩者為 18.64% 和 23.20%。但同股去重後，首破與所有非首破的失利率差僅 −0.47 點。帳戶優先首破使最大回檔中位數擴至 −32.93%。
- **多頭發散伴隨兩種結果。** 多頭已超過十日者，未發散與發散的短期失利率為 13.52% 和 28.78%，同時達 50% 的比率由 5.24% 增至 6.55%。剛形成且未發散的 50% 命中率為 5.06%，沒有較高。
- **急漲後外資方向的區別主要在上漲幅度。** 前 20 日已漲至少 30% 時，前三日外資淨賣與未淨賣組的短期失利率均約 29%，50% 命中率則為 5.11% 與 7.55%。這是分組觀察，未做額外因果推論。

## 爆量股應該排在後面嗎？

爆量組短期失利率 24.30%，其餘組 19.88%。按同日同層比較，爆量組仍高 5.49 點。量比 1 至未滿 2 倍者的 50% 命中率為 6.25%，其餘訊號 5.42%。最大成交量和最佳帳戶表現並未同時出現。

| 同層內將量比 ≥3 倍者排後 | 基準年化 | 調整後年化 | 配對年化差 | 配對回檔改善 | 勝出 |
|---|---:|---:|---:|---:|---:|
| 2012–16 | 11.73% | 11.31% | −0.36 | +0.23 | 39.5% |
| 2017–23 | 24.87% | 25.50% | +0.56 | +0.42 | 65.0% |
| 2024–26 | 39.26% | 42.40% | +3.03 | +2.21 | 78.0% |
| 2017–26 | 29.14% | 30.35% | +1.33 | +1.47 | 77.5% |
| 開盤壓測 | 29.78% | 31.21% | +1.41 | +1.37 | 82.0% |
| 剔除前輪五檔大贏家 | 23.14% | 24.59% | +1.48 | +1.49 | 78.0% |

2017–26 配對年化差的第 5 至 95 百分位為 −1.31 至 +3.95 點。事後把爆量門檻改成 2.5、3、3.5、4 倍，差額依序為 +0.92、+1.33、+0.36、−0.38 點。四種門檻在早期都落後。對門檻與年份的依賴，是暫不調整排序的原因。
"""

NOTES="""## 設計、資料與限制

本輪從[第十三輪直播索引](lin_round13/rules_catalog.md)關於盤整、乖離與量價的紀錄延伸，未重新核聽影片。各門檻均為研究假設。沿用[第二十二輪](lin_round22_20261222.md)電子九業 Q，週四收盤突破前 12 個完整曆週高點且當週收紅，通過均線、成交額、營收成長及控盤四選二。三層排序先買營收超過此前 24 個月最高且外資連買三日者，再買其他外資連買三日者，最後為其餘合格股。外資方向用本機歷史淨買股數，參考[證交所三大法人交易日報](https://www.twse.com.tw/zh/trading/foreign/t86.html)。

**事件。** 4,248 筆訊號中，3,876 筆有分期內完整的 120 個交易日，含 222 筆達 50%、57 筆翻倍。第 20 日及第 120 日均按成本後結算，提早出場者持現，未賣出按收盤估值。短期失利採第 20 日虧損至少 10%，不計持有期間曾碰到門檻的次數。去重保留各期同股首筆，跳過 120 日內的重疊窗口。同日同層先算兩組皆存在的層內差，接著層等權、日期等權。事件統計不受帳戶空位限制。

**突破與整理。** 過去 12 曆週各週四僅按當時價格是否突破各自前 12 週高點計數，不要求過去也通過營收。前 24 週週高不全時列缺值，764 筆因此無法分類。事後只容許市場整週休市並保持原曆週邊界，缺值降為 50 筆。整理以突破週開始前的 20、40、60、120 交易日收盤最高與最低之比不超過 1.30 衡量，取符合的最長窗口，不能當作精確盤整天數。多頭排列連續十日以內稱新形成。量比取週四當日股數除以先前 20 日平均，未用週五數據。

**帳戶。** 最多十檔，每格昨收權益一成，現金不到半格不買，同股不重複持有，賣出名額與現金隔日釋放。次日開盤進場，保留買價下方 20% 硬停損、最高收盤回落 15%、加權及等權科技雙破季線出場。滑價單邊 0.1%、來回稅費 0.6%。舊成交判定涉及次日全日量價，另以只看有效開盤和昨收、開高達 9% 不買及開低達 9% 緩賣壓測。2012–16 獨立，2017–26 連續且 2024 年承接持股。現金不生息，未模擬實際排隊。

**判準。** 各方案對同口徑原三層排序逐種子相減後取中位數，單位為百分點，回檔改善為正代表跌幅縮小。各自績效中位數相減可能不同。升級須全段年化差正且至少 75% 排序勝出、回檔差非負、三期年化差均非負、開盤壓測年化差正。200 組種子使用相同歷史，勝出率不能當成未來獲利機率。分組方向一致只表示符合事前檢查，不代表統計顯著。樣本已反覆使用，可能有存續、分類和資料修訂偏差。

### 重現與檔案

在 backend 依序執行。完整重算需要前輪本機快取，僅重建報告可直接執行第三行。

```text
python -X utf8 research_lin_round23.py
python -X utf8 research_lin_round23_diagnostics.py
python -X utf8 research_lin_round23_html.py
python -X utf8 -m unittest discover -s tests -p "test_research_lin_round23.py"
```

[逐筆](lin_round23/episodes.csv) · [事件](lin_round23/events.csv) · [同日同層比較](lin_round23/contrasts.csv) · [事件方向](lin_round23/event_verdict.csv) · [帳戶](lin_round23/accounts.csv) · [種子](lin_round23/seeds.csv) · [帳戶判定](lin_round23/verdict.csv) · [追加診斷](lin_round23/diagnostics.csv)
"""


def render():
    caption = "每欄為 200 組排序中位數。差值為逐種子配對後的中位數，單位為百分點。回檔改善為正代表跌幅縮小。"
    event_note = "短期失利指第 20 日虧損至少 10%。達 50%、翻倍和平均淨報酬均按第 120 日結算。"
    md = "\n\n".join([INTRO,"## 帳戶全表（2017–26）",caption,account_table(),
                       "## 事件全表（2012–26）",event_note,*[event_table(k) for k in GROUPS],NOTES])
    REPORT.with_suffix(".md").write_text(md,encoding="utf-8")
    style = STYLE + """
.bar{grid-template-columns:minmax(95px,145px) 1fr 68px}
.bar .lab{background:none;font-size:14px;height:auto}
.bar span:not(.lab){background:#deebe9}
.bar span b{left:0}
aside{margin:18px 0}
@media print{section{break-inside:avoid}section h3{margin-top:15px}}
"""
    charts=[]
    for key in ("heat","range_days","volume_band","stage"):
        charts.append("<h3>"+GROUPS[key][0]+"｜20 日虧損至少 10%</h3>"+chart(key,"fast_loss")+
                      "<h3>120 日賺至少 50%</h3>"+chart(key,"hit50")+
                      "<small>兩圖採同一尺度，橫軸為 0% 至 40%。不列缺值。</small>")
    toggle,css=picker("plot",["過熱分數","整理長度","突破量比","突破次數"],charts)
    style += css
    body=MD.render(INTRO).replace("<h2>為什麼剔除",toggle+"<h2>為什麼剔除")
    labels=[FULL,*PERIODS,"開盤壓測","剔除五檔"]
    cards=[MD.render("### "+seg+"\n\n"+account_table(seg)) for seg in labels[:4]]
    cards += [MD.render("### "+label+"（2017–26）\n\n"+account_table(FULL,mode))
              for label,mode in zip(labels[4:],("opening","exclude5"))]
    toggle,css=picker("acc",labels,cards)
    body+="<h2>帳戶比較</h2><p>"+caption+"</p>"+toggle
    style += css
    periods=[ALL,*PERIODS]
    views=[MD.render("\n\n".join([f"### 事件期間 {seg}",*[event_table(k,seg) for k in GROUPS]])) for seg in periods]
    toggle,css=picker("ev",periods,views)
    style += css
    body+="<h2>事件比較</h2><p>"+event_note+"</p>"+toggle+MD.render(NOTES)
    body=body.replace("<table>",'<div class="scroll"><table>').replace("</table>","</table></div>")
    html=('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
          '<meta name="viewport" content="width=device-width, initial-scale=1">'
          '<title>強哥研究 23｜突破階段與過熱風險</title><style>'+style+
          '</style></head><body><main>'+body+'</main></body></html>')
    REPORT.with_suffix(".html").write_text(html,encoding="utf8")


if __name__=="__main__":
    render()
