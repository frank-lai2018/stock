"""Round 27 offline HTML and Markdown."""
import pandas as pd
from research_lin_round21_html import MD,STYLE,picker,table
from research_lin_round24_html import fmt
import research_lin_round27 as s
from research_lin_round27_results import read

REPORT=s.OUT.parent/"lin_round27_20261222"
LABELS=dict(Wide="全部放寬",Tight="全部收緊",Run="高分放寬",Guard="低分收緊",Split="高低分分流",
            Revenue="營收合格放寬",RevenueSplit="營收分流",Fresh="換月且合格",Calendar="只看換月")
FLAGS=dict(R="營收合格",H="營收創高",F="外資連買",M="融資減少",T="均線多頭",B="同業同步",
           Fast="十日內達標",Ext="二十日乖離大",Strong="五項至少三分")
STATE=dict(higher="較高",lower="較低",mixed="不一致",small="樣本少")


def name(v):
    if v=="Layer":
        return "原三層"
    if v=="Always":
        return "進場即放寬"
    return v[-2:]+"%・"+LABELS[v[:-2]]


def diff(x):
    return fmt(x,True)


def flags(p):
    e=read("events")
    e=e[(e.level==p)&(e.segment==s.ALL)].set_index(["test","group"])
    c=read("contrasts")
    g=c[(c.level==p)&(c.segment==s.ALL)].set_index("test")
    st=read("direction")
    st=st[st.level==p].set_index("test")
    rows=[]
    for k in FLAGS:
        a,b=e.loc[(k,"yes")],e.loc[(k,"no")]
        z=g.loc[k]
        status=STATE[st.at[k,"direction"]]+(" ✓" if st.at[k,"follow"] else "")
        rows.append([FLAGS[k],f"{int(a.n)} / {int(b.n)}",fmt(a.hit50),fmt(b.hit50),diff(z["diff"]),
                     diff(z["same"]),diff(z.clean),diff(z.delta),status])
    scores=[]
    for k in ["0","1","2","3","4","5","missing"]:
        a=e.loc[("score",k)]
        scores.append([k if k!="missing" else "缺資料",int(a.n),fmt(a.hit50),fmt(a.hit100),
                       fmt(a.loss),fmt(a.remaining),fmt(a["median"])])
    return ("### 首次淨賺 "+str(p)+"%\n\n"+
            table(["條件","符合 / 對照","符合五成率","對照五成率","差","同月差","去重差","續抱差","方向"],rows)
            +"\n\n### 同一門檻的五項評分\n\n"+
            table(["分數","筆數","五成率","翻倍率","不再獲利","續抱平均","續抱中位"],scores))


def accounts(mode,slots,seg):
    x=read("accounts")
    a=x[(x["mode"]==mode)&(x.slots==slots)&(x.segment==seg)]
    rows=[]
    for b in a.itertuples():
        rows.append([name(b.variant),fmt(b.cagr),fmt(b.mdd),f"{b.sharpe:.2f}",f"{b.entries:g}",fmt(b.exposure),
                     *([diff(b.gain),diff(b.risk),f"{b.beat:.1f}%",diff(b.gainWide),diff(b.gainTight)]
                       if b.variant!="Layer" else ["—"]*5)])
    return table(["方案","年化","最大回檔","夏普","進場","投入","年化差","回檔改善","勝出","對全放寬","對全收緊"],rows)


def extra(mode,slots,seg):
    x=read("extra_accounts")
    a=x[(x["mode"]==mode)&(x.slots==slots)&(x.segment==seg)]
    rows=[]
    for b in a.itertuples():
        rows.append([name(b.variant),fmt(b.cagr),fmt(b.mdd),diff(b.gain),diff(b.risk),
                     f"{b.beat:.1f}%",diff(b.gainWide),diff(b.gainCalendar)])
    return table(["補測方案","年化","最大回檔","年化差","回檔改善","勝出","對全放寬","對只看換月"],rows)


def annual():
    a=read("annual").pivot(index="year",columns="variant",values="gain")
    return table(["年度","進場即放寬","一成全放寬","三成評分分流","一成換月合格","一成營收分流"],
                 [[int(year),*[diff(row[k]) for k in ["Always","Wide10","Split30","Fresh10","RevenueSplit10"]]]
                  for year,row in a.iterrows()])


def chart():
    a=read("annual")
    panels=[]
    for v in ("Wide10","RevenueSplit10","Fresh10","Split30"):
        body="<h3>"+name(v)+"｜年度報酬配對差</h3>"
        for b in a[a.variant==v].itertuples():
            val=b.gain
            color="#047265" if val>0 else "#b04b30"
            body+=f'<div class="bar"><div>{b.year}</div><span><b style="left:{32+min(val,0)*1.93}%;width:{abs(val)*1.93}%;background:{color}"></b></span><strong>{diff(val)}</strong></div>'
        panels.append(body+"<small>單位為百分點，中央偏左直線為零，右側領先原策略。2026 年只到 12 月 18 日。</small>")
    return picker("chart",["一成全放寬","一成營收分流","一成換月合格","三成評分分流"],panels)


INTRO="""# 獲利一成後，還有多少波段可抱？

強哥選股研究・第二十七輪　｜　2026-12-22　｜　電子九業，快照至 2026-12-18

**維持原 15% 移動停利。** 首次獲利達一成後，把最高收盤回落幅度放寬至兩成，2017–26 十檔帳戶年化由 29.14% 升至 32.98%。但 2012–16 年落後 1.49 個百分點。十五種[事前設定](lin_round27/design.md)的變動都未通過全部門檻。營收分流是看過結果才加測的假設，適合前瞻記錄。

## 一、達標越高，剩餘漲幅未必越大

每筆底倉在收盤估算的淨報酬第一次達標時記一次。最後是否賺到五成、翻倍、賺兩倍，均以原進場成本和原出場防線結算。續抱價差以達標後次交易日開盤為起點，計算繼續持有到原出場的價格變化。

| 2012–26 首次達標 | 次數 | 最終賺 ≥50% | 最終翻倍 | 最終賺 ≥200% | 最終不再獲利 | 續抱平均 | 續抱中位 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10% | 2,030 | 11.43% | 3.05% | 0.25% | 23.74% | +4.66% | −3.02% |
| 20% | 1,307 | 17.75% | 4.74% | 0.38% | 3.60% | +4.52% | −3.51% |
| 30% | 899 | 25.81% | 6.90% | 0.56% | 0.22% | +4.20% | −3.41% |

三列最終都包含同樣的 232 筆獲利五成、62 筆翻倍和 5 筆獲利兩倍的交易。達標門檻提高時，留下的分母變小，這些交易不能重複相加。達標當下還沒有一筆淨賺五成。一成組有一筆隔日不可賣，續抱樣本為 2,029 筆。平均為正而中位數為負，顯示少數大漲的影響很大。

## 二、哪一項訊號最能區分大波段？

**營收持續合格**是唯一在三個獲利門檻都通過方向檢查的單項條件。合格指最新可用單月營收年增為正，近三月合計年增至少 20%。全期即時分類與實際換月後的效果有別。

| 獲利達標 | 合格 / 不合格 | 合格五成率 | 不合格五成率 | 五成率差 | 續抱均值差 | 同月五成率差 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 10% | 1,838 / 192 | 11.97% | 6.25% | +5.72 | +3.61 | +4.85 |
| 20% | 1,164 / 143 | 18.21% | 13.99% | +4.23 | +2.05 | +5.24 |
| 30% | 793 / 106 | 26.48% | 20.75% | +5.73 | +2.40 | +8.15 |

外資連買、融資減少、同業同步轉強在三個獲利點都未通過跨期方向檢查。均線多頭太常見，未符合組太少。五項合計至少三分僅在獲利三成時通過，五成率 27.35% 對 21.78%，但續抱平均差只有 1.53 點。

### 事後檢查｜拿掉仍在沿用進場營收的訊號

原始入選就要求營收合格。2,030 筆一成訊號中，843 筆達標時還沒有換月份，這些股票達標只花中位 5 日。若只看已有新月份的 1,187 筆，合格與不合格組達標中位數分別為 19、34 日。下表再按三個時期與五個達標速度區間比較，用不合格組人數加權。

| 達標 | 換月後合格 / 不合格 | 換月後五成率差 | 同期同速度差 | 換月後續抱差 | 同期同速度差 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 10% | 995 / 192 | +3.70 | +2.49 | +2.45 | +0.99 |
| 20% | 821 / 143 | +3.31 | +1.16 | +1.93 | +0.34 |
| 30% | 646 / 106 | +6.18 | +4.48 | +2.47 | +1.64 |

三成組有 5 筆找不到同層對照。分層後一成組的續抱差在 2024–26 年為 −3.96 點。營收條件能幫助辨認部分大波段，實際剩餘報酬的優勢較小且會變動。

## 三、帳戶驗證｜放寬與收緊的代價

原策略從最高收盤基準回落 15% 觸發移動停利。各方案只在首次達標收盤決定一次，保留進場以來的高點。放寬指改為 20%，收緊改為 10%，底倉 20% 硬停損及雙破季線不動。分數採營收合格、外資連買、融資下降、均線多頭和同業同步各一分，三分以上為高分。缺項不評分，評分方案維持 15%。

| 2017–26 十檔 | 年化 | 最大回檔 | 對原年化差 | 勝出率 | 主要未過原因 |
| --- | ---: | ---: | ---: | ---: | --- |
| 原三層 | 29.14% | −27.41% | — | — | 基準 |
| 一成後全部放寬 | 32.98% | −26.70% | +4.00 | 98.5% | 早期落後 1.49 點 |
| 一成後全部收緊 | 27.11% | −25.57% | −1.92 | 16.5% | 年化下降 |
| 一成後高分放寬、低分收緊 | 32.49% | −26.39% | +3.45 | 96.0% | 早期落後 1.06 點 |
| 三成後全部放寬 | 31.36% | −29.52% | +2.54 | 94.0% | 配對回檔擴大 1.94 點 |
| 三成後高分放寬、低分收緊 | 31.77% | −29.27% | +2.64 | 96.0% | 配對回檔擴大 1.55 點 |

一成後分流比全部放寬少 0.44 點。到三成才分流則比全部放寬多 0.26 點。五項評分沒有穩定超過單純放寬。

一成後全部放寬，原口徑每組進場中位數由 470 減至 408 筆。按每組平均，兩邊共同買到 382.96 筆，單筆平均淨報酬由 7.97% 升至 9.29%，翻倍筆數由 11.28 增至 12.82。原帳戶獨有的 87.40 筆平均淨賺 0.92%，新方案獨有的 25.88 筆平均淨賺 5.38%。持有時間改變會影響後續成交，帳戶差額也包含這些變動。

## 四、事後補測｜再次確認營收，還是只要等時間過去？

依[補測說明](lin_round27/supplement.md)另跑以下對照。換月只看首次達標當天，之後不再回頭改規則。營收分流為合格者放寬至 20%，不合格者收緊至 10%。各差額均為相對原策略的配對年化差。

| 方案 | 2017–26 年化 | 最大回檔 | 2012–16 差 | 2017–26 差 | 截至 2025 年底差 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 從進場即放寬 | 29.32% | −28.05% | −1.31 | +0.24 | −2.25 |
| 一成後全部放寬 | 32.98% | −26.70% | −1.49 | +4.00 | +0.90 |
| 一成後只要換月就放寬 | 31.02% | −25.44% | 見補測表 | +1.92 | −0.13 |
| 一成後換月且營收合格才放寬 | 31.00% | −25.44% | +0.55 | +1.96 | −0.15 |
| 一成後營收合格才放寬 | 33.32% | −26.70% | −0.88 | +4.36 | +1.09 |
| 一成後營收分流 | 34.80% | −26.64% | −0.32 | +5.60 | +2.81 |

- **一成換月且營收合格**相對只看換月的配對優勢只有 0.07 點，200 組僅 52% 勝出。這個對照顯示，不能把整段 1.96 點都歸功於新營收。
- **一成營收分流**勝過原帳戶的比例為 99.5%，相對一成全部放寬多 1.67 點。開盤壓測與剔除五檔後相對原策略仍領先 4.85、6.67 點。五檔和二十檔帳戶分別領先 4.17、2.72 點。但 2012–16 仍落後，且 2026 單年配對報酬差達 +33.49 點。截到 2025 年底仍領先，優勢縮小約一半。
- 這些補測使用了已看過的結果。若進行前瞻比較，應同時記錄原 15%、一成全部放寬及一成營收分流，保留每次達標時實際可見的營收月份。

"""

FLAG_NOTE="""## 五、逐項比較

各項均以已知且不符合者為對照。五成率差、同月差、去重差及續抱差均為符合減對照的百分點。每期兩側各至少 30 筆、同達標月兩側並存至少 30 個月，三期五成率差和全期同月等權、同股去重差同向才列較高或較低。✓ 表示全期續抱價差也同向。去重取最早達標者至原出場結束。標示為描述性檢查，未做多重檢定校正。

"""
ACC_NOTE="""## 六、各期間與壓力測試

先列事前策略，之後為補測對照。各期取 200 組中位數。年化差與回檔改善先依相同序號相減再取中位數，正值為改善。勝出為年化嚴格領先原策略的比例，代表同層排序的敏感度。對全放寬、全收緊及只看換月欄皆配對同一獲利門檻。壓測與不同檔數均取 2017–26 年。

"""
NOTES="""

## 解讀範圍

- 依[既有直播索引](lin_round13/rules_catalog.md)中的營收創高與融資說法及[第二十六輪](lin_round26_20261222.html)的加碼結果延伸。未重新分析新影片，數值與組合是研究設定。沿用電子九業 Q 的週四突破、營收、品質過濾，先排外資連買三日且營收創 24 個月高者，再排其餘連買者，最後其餘 Q。沒有變更正式 E2。
- 收盤淨變現值已扣滑價與稅費。原最高價基準含買進開盤和歷次收盤，觸發後等下一可賣開盤，已排定賣出不取消。硬停損以買進成本八成計，跳空按開盤，不能賣則順延。續抱價差用原出場價或期末估值相對達標次日可賣開盤，為已持有股票的價格變化，不會重收一次買進成本。逐筆事件按原訊號分期，帳戶則按每日權益切段，2012–16 獨立、2017–26 連續，年度不重置持股。
- 月營收以歷史快照的可得日篩選，16 日起用前月，之前用前兩月，要求各月可得日不晚於次月 15 日。創高採最新月嚴格高於此前 24 個月。外資連買取達標日前三個交易日。融資採前一日對 20 個交易日前的變化，餘額可能調帳，參見[證交所融資融券說明](https://www.twse.com.tw/zh/trading/margin/mi-margn.html)。沒有歷次修訂的完整發布紀錄。
- 均線多頭為 5 日線高於 20 日線、20 日線高於 60 日線且高於五日前。同業同步要求排除自身後同產業至少十檔有完整資料，至少 60% 站上 20 日線。二十日乖離大為股價至少高於 20 日線兩成。十日內含進場日。換月補測的達標速度分 1–10、11–20、21–40、41–60、61 日以上。
- 單邊滑價 0.1%，來回稅費 0.6%。原口徑沿用全日行情判定能否成交，開盤壓測只用開盤與昨收，漲幅達 9% 不買、跌幅達 9% 不賣。剔除[第二十一輪五檔贏家](lin_round21/excluded.csv)後重跑帳戶。升級須連續段配對年化差正、至少 75% 排序勝出、回檔不惡化、三段都不落後、開盤壓測領先。另要求剔除五檔後領先及五檔、二十檔都不落後。
- 所有研究重複使用相同行情，存在分類、存續與事後選擇偏差。200 組共享市場路徑，無法當作獨立樣本或未來勝率。

## 資料與重現

[逐筆達標](lin_round27/checkpoints.csv) · [事件](lin_round27/events.csv) · [條件差](lin_round27/contrasts.csv) · [方向檢查](lin_round27/direction.csv) · [帳戶](lin_round27/accounts.csv) · [逐組帳戶](lin_round27/seeds.csv) · [未過門檻](lin_round27/verdict.csv) · [成交差異](lin_round27/overlap.csv)

[換月分層](lin_round27/updated.csv) · [補測帳戶](lin_round27/extra_accounts.csv) · [補測逐組](lin_round27/extra_seeds.csv) · [年度](lin_round27/annual.csv) · [截至 2025](lin_round27/through2025.csv) · [截至 2025 逐組](lin_round27/through2025_seeds.csv)

從 backend 目錄使用前輪本機資料和快取依序執行。逐筆 marked、final、remaining、wide、tight 以百分比呈現，breadth 為比例，hit 欄位為事件旗標。

    python -X utf8 research_lin_round27.py
    python -X utf8 research_lin_round27_sim.py
    python -X utf8 research_lin_round27_results.py
    python -X utf8 research_lin_round27_extra.py
    python -X utf8 research_lin_round27_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round27.py"
"""


def render():
    ui,css=chart()
    text=INTRO+"\n年度報酬差（百分點）\n\n"+annual()+"\n\n"+FLAG_NOTE
    body=MD.render(INTRO)+ui+MD.render(FLAG_NOTE)
    labels=[f"{p}%" for p in s.LEVELS]
    cards=[flags(p) for p in s.LEVELS]
    ui,buttons=picker("flags",labels,[MD.render(x) for x in cards])
    css+=buttons
    body+=ui+MD.render(ACC_NOTE)
    text+="\n\n".join(cards)+"\n\n"+ACC_NOTE
    labels=[s.FULL,*s.PERIODS,"開盤壓測","剔除五檔","五檔帳戶","二十檔帳戶"]
    groups=[("regular",10,p) for p in labels[:4]]+[(m,10,s.FULL) for m in ("opening","exclude5")]+[("regular",n,s.FULL) for n in (5,20)]
    cards=["### "+title+"｜事前方案\n\n"+accounts(*case)+"\n\n### "+title+"｜事後補測\n\n"+extra(*case)
           for title,case in zip(labels,groups)]
    ui,buttons=picker("accounts",labels,[MD.render(x) for x in cards])
    css+=buttons
    body+=ui+MD.render(NOTES)
    text+="\n\n".join(cards)+NOTES
    REPORT.with_suffix(".md").write_text(text,encoding="utf8")
    body=body.replace("<table>",'<div class="scroll"><table>').replace("</table>","</table></div>")
    style=STYLE+css+"""
    .bar{grid-template-columns:56px 1fr 65px}
    .bar span{background:linear-gradient(90deg,transparent 31.85%,#637d7a 31.85%,#637d7a 32.15%,transparent 32.15%)}
    aside{margin:22px 0}small{color:#47645f}
    @media(max-width:540px){main{padding:14px 4%}.bar{grid-template-columns:46px 1fr 55px;gap:6px;font-size:13px}aside{padding:9px}}
    """
    html=('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
          '<meta name="viewport" content="width=device-width,initial-scale=1">'
          '<title>強哥研究 27｜獲利達標後的續抱條件</title><style>'+style+
          '</style></head><body><main>'+body+'</main></body></html>')
    REPORT.with_suffix(".html").write_text(html,encoding="utf8")


if __name__=="__main__":
    render()
