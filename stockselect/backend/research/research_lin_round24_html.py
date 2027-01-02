"""Offline report for the explosive-volume study."""
import pandas as pd
from research_lin_round21_html import MD, STYLE, picker, table
from research_lin_round24 import OUT, FULL, PERIODS, ALL, NOW, LATER, RULES

REPORT=OUT.parent/"lin_round24_20261222"
NAMES=dict(Layer="原三層",LateBurst="爆量排後",EarlyA="長紅優先",EarlyB="外資大買優先",
           EarlyAB="長紅兼大買優先",LateS="長上影排後",LateD="外資大賣排後",LateN="滯漲排後",
           LateH="高漲幅重複爆量排後",LateW="任一警示排後",ExceptA="爆量排後，長紅例外",
           Wait="等三日",WaitK="等守價",WaitKV="等守價縮量",ExitF="收破退出",ExitP="停滯退出")
FLAGS=dict(A="長紅收高",S="長上影",B="外資大買",D="外資大賣",N="滯漲",L="低漲幅首次",H="高漲幅重複",
           W="任一警示",AB="長紅兼大買",K="三日守價",V="三日縮量",KV="守價兼縮量",P="三日停滯",
           U="價漲量縮",F="第三日收破")
GROUPS=dict(top="長紅收最高",strong="長紅近高",shadow="長上影",other="其他日 K",flat="零振幅",
            buy="外資大買",sell="外資大賣",middle="外資中間",missing="資料不明",
            high_first="高漲幅首次",high_repeat="高漲幅重複",low_first="低漲幅首次",low_repeat="低漲幅重複",
            K0V0="失守且未縮量",K0V1="失守但縮量",K1V0="守價未縮量",K1V1="守價兼縮量",all="全體")
MODES={"regular":"原口徑","opening":"開盤壓測","exclude5":"剔除五檔"}


def load(name):
    return pd.read_csv(OUT/(name+".csv"))


def fmt(value,delta=False):
    if pd.isna(value):
        return "—"
    if delta:
        return f"{value:+.2f}" if abs(value)>=.005 else "≈0"
    return f"{value:.2f}%"


def account(seg,mode):
    x=load("accounts")
    d=x[(x.segment==seg)&(x["mode"]==mode)].set_index("variant")
    rows=[]
    for k in RULES:
        a=d.loc[k]
        rows.append([k+" "+NAMES[k],fmt(a.cagr),fmt(a.mdd),f"{a.sharpe:.2f}",f"{a.entries:g}",
                     *([fmt(a.gain,True),fmt(a.risk,True),f"{a.beat:.1f}%"] if k!="Layer" else ["—"]*3),
                     fmt(a.gain_late,True) if k!="LateBurst" else "—"])
    return table(["方案","年化","最大回檔","夏普","成交","年化差","回檔改善","勝出","對排後年化差"],rows)


def event(seg,clock):
    data=load("events")
    selected=data[(data.segment==seg)&(data.clock==clock)]
    delay=clock=="delay"
    rows=[]
    for a in selected.itertuples():
        name=GROUPS[a.group] if a.test not in FLAGS else a.test+" "+FLAGS[a.test]+(" ✓" if a.group=="yes" else " 未符合")
        rows.append([name,a.n,a.stocks,*([fmt(a.observed)] if delay else []),fmt(a.loss),fmt(a.hit),
                     fmt(a.double),fmt(a.avg),fmt(a.med),*([fmt(a.same_end_gap,True)] if delay else [])])
    return table(["分組","筆數","檔數",*(["確認前"] if delay else []),"失利率","大波段率","翻倍率",
                  "平均","中位",*(["同終點差"] if delay else [])],rows)


def directions():
    x=load("contrasts").set_index(["test","segment"])
    gates=load("event_verdict").set_index("test")
    labs=dict(higher="偏高",lower="偏低",mixed="不一致",small="樣本小")
    rows=[]
    for k in NOW+LATER:
        g=x.loc[k]
        a=g.loc[ALL]
        rows.append([k+" "+FLAGS[k],*[fmt(g.at[p,"gap_loss"],True) for p in PERIODS],
                     fmt(a.gap_loss,True),fmt(a.clean_loss,True),fmt(a.date_loss,True),int(a.days),
                     labs[gates.at[k,"loss"]],labs[gates.at[k,"hit"]]])
    return table(["條件",*PERIODS,"全期","去重","同日","配對日","失利率","大波段率"],rows)


def reserve():
    d=load("reserve")
    return table(["口徑","保留年化","最大回檔","對等三日","勝等三日","對原策略","勝原策略","對原回檔改善"],
                 [[MODES[a.mode]+" "+a.segment,fmt(a.cagr),fmt(a.mdd),fmt(a.gainWait,True),
                   fmt(a.winWait),fmt(a.gainLayer,True),fmt(a.winLayer),fmt(a.riskLayer,True)]
                  for a in d.sort_values(["mode","segment"],ascending=[False,True]).itertuples()])


def attribution():
    d=load("attribution").groupby(["burst","shared"]).mean()
    rows=[]
    for k in [(True,True),(True,False),(False,True),(False,False)]:
        a=d.loc[k]
        rows.append([("爆量" if k[0] else "非爆量")+("・共同" if k[1] else "・各自獨有"),
                     f"{a.Layer:.2f}",f"{a.Wait:.2f}",f"{a.Layer_50:.2f}",f"{a.Wait_50:.2f}",f"{a.gain:+.3f}"])
    return table(["訊號","原成交","等三日成交","原賺 ≥50%","等三日賺 ≥50%","年化差貢獻"],rows)


INTRO="""# 爆量突破後，等三天再買會更好嗎？

強哥選股研究・第二十四輪　｜　2026-12-22　｜　電子九業，行情截至 2026-12-18

**維持原三層排序，先不加三日等待規則。** 2017–26 年十檔帳戶的年化中位數從 29.14% 降至 25.40%。等到守價兼縮量才買，進一步降至 23.33%。逐筆追查顯示，關鍵在等待期間原有資金可能已買入其他股票。

| 2017–26 十檔帳戶 | 年化 | 最大回檔 | 對原配對年化差 | 勝出率 |
| --- | ---: | ---: | ---: | ---: |
| 原三層排序 | 29.14% | −27.41% | — | — |
| 同層爆量排後，仍隔日買 | 30.35% | −25.50% | +1.33 | 77.5% |
| 等三日 | 25.40% | −26.60% | −3.68 | 4.0% |
| 等三日守價兼縮量 | 23.33% | −25.97% | −5.66 | 0.5% |
| 先保留資金再等三日（事後補測） | 29.28% | −25.09% | +0.29 | 63.0% |

[事前設計](lin_round24/design.md)的 15 種變動都未通過全部門檻。爆量排後只差早期 2012–16 年落後 0.36 點。保留資金是看到案例後才增加的對照，單獨列示。正式 E2 維持原設定。

## 一根爆量長紅，反而更常在二十天後虧一成

週四突破時，成交量達此前 20 日均量三倍才列入。2012–26 年共 1,052 次，963 次具備分期內完整的 120 個交易日。次日開盤進場後，234 次在第 20 日淨虧至少 10%，49 次在第 120 日淨賺至少 50%，其中 16 次翻倍。提前出場後持有現金，這些門檻都看結算結果。

| 突破當天 | 筆數 | 20 日失利率 | 120 日大波段率 | 120 日平均 |
| --- | ---: | ---: | ---: | ---: |
| 長紅收高 | 374 | 29.14% | 3.48% | 1.50% |
| 其中長紅收最高 | 255 | 28.24% | 2.35% | −0.30% |
| 長上影 | 336 | 19.94% | 6.25% | 6.62% |
| 其他有振幅日 K | 251 | 22.71% | 5.98% | 2.84% |
| 外資淨買占量至少一成 | 152 | 17.11% | 7.24% | 8.34% |

長紅收高要求實體漲幅至少為昨收的 4%，收在當日全距上緣 20%。長上影要求上影至少占全距三分之一。兩種比較各以不具該特徵的有振幅爆量股為對照，排除兩筆零振幅。外資與 K 棒可重疊。

- 長紅收高相較其餘組的失利率高 8.02 點，同日比較仍高 5.47 點。長上影則低 6.62 點，同日低 2.77 點。兩者的短期方向跨三期一致，長線大波段率都沒有通過一致性門檻。
- 外資大買組雖然表現突出，早期只有 26 筆。帳戶在同層優先買它，配對年化差為 −0.42 點。僅憑上影線或淨買占比，無法判定特定人的交易意圖。

## 守價也縮量，短線風險改善多少？

突破線取先前 12 個完整週的最高價。三天每天收盤均不低於線視為守價，三日均量不超過突破日六成視為縮量。第四日開盤重新進場，重新計算停損與移動停利。下表把等待期間的毛報酬分開。

| 三日型態 | 筆數 | 等待期漲跌 | 後續失利率 | 後續大波段率 | 後續 120 日平均 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 守價且縮量 | 403 | +0.11% | 18.61% | 3.97% | 3.71% |
| 守價未縮量 | 307 | +4.48% | 25.41% | 5.86% | 3.58% |
| 失守但縮量 | 175 | −4.98% | 21.71% | 4.57% | 2.43% |
| 失守且未縮量 | 48 | −5.47% | 16.67% | 6.25% | 6.14% |

守價兼縮量比其他 530 筆的失利率低 4.79 點，同日差縮至 −1.59 點。三期差從 −7.79、−4.91 縮至 −0.06 點，近期幾乎消失。單看價漲量縮的 184 筆，等待期已先漲 4.45%，確認後大波段率只有 3.26%。

## 為何同一批股票等三天差不多，帳戶卻輸了？

對齊同一結算日，原策略追蹤 120 日，等三日只計 117 日。2012–26 年兩邊皆能進場且有完整觀察期的 933 筆，平均淨報酬為 3.57% 與 3.55%，以未四捨五入的數值相減為 −0.03 點。只看 2017–26 年 709 筆，反而由 3.43% 升至 3.73%。這是所有配對候選等權的結果。

實際帳戶最多十檔，原策略每組平均買入 122.81 筆爆量訊號，等三日買入 120.93 筆，共同買到的只有 55.94 筆。以下以同股同一週四判斷是否共同成交。獨有列分別統計各帳戶單獨成交的訊號。

"""

DETAIL="""

表中筆數為每組平均，賺至少五成採帳戶實際完整交易或期末估值，持有日數不限 120 日。逐日將各筆損益除以前日權益，按當日對數報酬與簡單報酬的比值分攤，再按每對帳戶的年化差等比例轉回百分點。四列加總為配對年化差的**平均 −3.62 點**，主表的**中位數為 −3.68 點**。共同非爆量訊號也可能因資金比重不同而有貢獻差。

**3680 的例子**　2019-07-11 發出訊號。原策略 200 組皆在 7 月 12 日買進，12 月 24 日出場，單筆淨報酬約 221.71%。等三日到 7 月 17 日時，200 組開盤前都已有十檔。後來 38 組到 10 月 25 日才進場，其餘 162 組到 12 月 6 日才進場。該股歷年合計貢獻差 −2.44 點。兩邊剔除前輪五檔贏家後重跑，等三日落後的中位數縮至 0.73 點。重新分配資金會改變後續持股，剔除結果與單股歸因不能直接相減。

## 事後補測｜先留一格，等到第四日再買

依[補測設計](lin_round24/reserve_design.md)，原本輪到爆量股時先鎖住該格和原金額，三天持現。第四日符合原等待條件才買，未成交也要等當天結束才釋放。這樣 3680 的首次訊號恢復 200 組全數成交。

"""

FOLLOW="""

保留資金比直接等待多 3.76 點，200 組中有 193 組勝出。不過，與原策略相比只領先 0.29 點，早期更落後 1.03 點。保留資金改善了等待時名額被占用的問題，延後買進本身的優勢仍不穩定。下一步適合以新訊號並列追蹤三種帳戶，記錄被占用的名額與最後成交日。

"""

ACC_NOTE="""## 各方案的十檔帳戶

以原三層 Layer 為對照。年化、最大回檔、夏普與成交筆數取 200 組中位數。差額先以相同序號相減再取中位數，單位為百分點，回檔改善為正代表跌幅縮小。最後一欄改與爆量排後比較。勝出率只表示同級排序的敏感度。

"""
EV_NOTE="""失利率看買入後第 20 日淨虧至少一成，大波段率看第 120 日淨賺至少五成。平均和中位採各自 120 日。確認前取兩個買入開盤間的毛報酬，同終點差取等三日 117 日減原 120 日的平均淨報酬差。各組只用已知值比較，分類與旗標間有重疊。

"""
CHECK="""## 三期方向是否一致

每格為符合減未符合的失利率差，單位為百分點。去重指分期內同股相隔至少 120 個交易日，同日差只在兩側均有訊號的日期計算，再對日期等權。各期兩側都至少 30 筆、配對日至少 30 天，三期原始差、全期去重差和同日差五者同向才標示偏高或偏低。最後一欄獨立檢查大波段率。這是描述性篩選，未做多重檢定校正。

"""
NOTES="""

## 口徑與限制

- 使用[第十三輪直播索引](lin_round13/rules_catalog.md)中的長紅、上影線與位置觀察，未重新核對新影片。數值門檻由本研究設定。沿用[第二十輪](lin_round20/design.md)電子九業週四突破、單月營收年增為正、近三月合計年增至少兩成、四項控盤品質至少兩項。依[第二十二輪](lin_round22/design.md)先選前 3 日外資連買且月營收超過前 24 個月高點者，其次其餘連買股，最後其餘合格股。同層才調整爆量股次序。
- 外資淨買占量達 10% 為大買，低至 −10% 為大賣。爆量滯漲指收盤不高於昨收。高漲幅指截至前日 20 日報酬至少 30%，重複指此前 20 日出現過至少三倍量。警示為長上影、大賣、滯漲、高漲幅重複任一。資料口徑參見[證交所報表索引](https://www.twse.com.tw/zh/report-index.html)及[櫃買中心法人交易明細](https://www.tpex.org.tw/zh-tw/mainboard/trading/major-institutional/detail/day.html)。訊號日外資假設盤後可得，歷史快照未記錄首次發布時間。
- 三日停滯指三次收盤皆不超過訊號收盤。收破指第三日收盤低於突破線。兩種提前退出都等下一可賣開盤，原防線先觸發時照原規則。價漲量縮要求第三日收高於訊號收盤且三日縮量。所有延後方案限原先隔日可買者，還須三天資料完整、第三日大盤未雙破季線且第四日可買。2017–26 年 797 筆爆量中 779 筆可延後，事件再限分期內完整窗口，帳戶不以此挑樣本。
- 單邊滑價 0.1%，來回稅費 0.6%。虧損 20%、最高收盤回落 15% 或加權與等權科技雙破季線依原規則退出。原可成交判定使用當日行情，開盤壓測只以開盤與昨收判斷，買入要求漲幅低於 9%，賣出要求跌幅小於 9%。剔除名單取[第二十一輪五檔](lin_round21/excluded.csv)，屬事後敏感度。
- 2012–16 獨立，2017–26 連續持倉，2024 年切段。升級要求全段配對年化差正、至少 75% 勝出、回檔差不負、三段年化差都不負及開盤壓測年化差正。歷史快照反覆用於研究，可能有存續、分類與資料修訂偏差。所有數字都是歷史模擬，未取得獨立樣本驗證。

## 資料與重現

[逐筆事件](lin_round24/episodes.csv) · [事件統計](lin_round24/events.csv) · [條件差額](lin_round24/contrasts.csv) · [方向判定](lin_round24/event_verdict.csv) · [帳戶摘要](lin_round24/accounts.csv) · [逐組帳戶](lin_round24/seeds.csv) · [升級門檻](lin_round24/verdict.csv)

[四組損益貢獻](lin_round24/attribution.csv) · [各股年化貢獻差](lin_round24/by_stock.csv) · [3680 逐次成交](lin_round24/trace_3680.csv) · [保留名額](lin_round24/reserve.csv) · [保留名額逐組](lin_round24/reserve_seeds.csv)

使用 backend 的原行情及前輪本機快取，依次執行以下指令。逐筆事件報酬採小數，彙總表為百分比或百分點。

    python -X utf8 research_lin_round24.py
    python -X utf8 research_lin_round24_diagnostics.py
    python -X utf8 research_lin_round24_reserve.py
    python -X utf8 research_lin_round24_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round24.py"
"""


def bars():
    d=load("accounts")
    x=d[(d.segment==FULL)&(d["mode"]=="regular")].set_index("variant")
    items=[(NAMES[k],x.at[k,"gain"]) for k in ("LateBurst","Wait","WaitK","WaitKV","ExitF","ExitP")]
    items.append(("保留名額（補測）",load("reserve").query("mode=='regular' and segment==@FULL").gainLayer.item()))
    html="<figure><h3>2017–26 配對年化差｜百分點</h3>"
    for name,v in items:
        color="#a0452f" if v<0 else "#027869"
        html+=f'<div class="bar"><div>{name}</div><span><b style="left:{50+min(v,0)*8}%;width:{abs(v)*8}%;background:{color}"></b></span><strong>{v:+.2f}</strong></div>'
    return html+"<small>中央為原三層，左側落後，右側領先。</small></figure>"


def render():
    intro=INTRO+attribution()+DETAIL+reserve()+FOLLOW
    labels=[FULL,*PERIODS,"開盤壓測","剔除五檔"]
    blocks=["### "+MODES[m]+" "+p+"\n\n"+account(p,m) for p,m in
            [*((p,"regular") for p in labels[:4]),(FULL,"opening"),(FULL,"exclude5")]]
    md=intro+ACC_NOTE+"\n\n".join(blocks)
    body=MD.render(intro).replace("<h2>一根爆量",bars()+"<h2>一根爆量")+MD.render(ACC_NOTE)
    buttons,css=picker("account",labels,[MD.render(b) for b in blocks])
    body+=buttons
    for key,title in [("now","隔日開盤進場"),("delay","第四日開盤進場")]:
        text="\n\n## "+title+"\n\n"+EV_NOTE
        periods=[ALL,*PERIODS]
        blocks=["### "+p+"\n\n"+event(p,key) for p in periods]
        md+=text+"\n\n".join(blocks)
        buttons,extra=picker(key,periods,[MD.render(b) for b in blocks])
        css+=extra
        body+=MD.render(text)+buttons
    tail="\n\n"+CHECK+directions()+NOTES
    REPORT.with_suffix(".md").write_text(md+tail,encoding="utf8")
    body+=MD.render(tail)
    body=body.replace("<table>",'<div class="scroll"><table>').replace("</table>","</table></div>")
    style=STYLE+css+"""
    .bar{grid-template-columns:minmax(100px,146px) 1fr 60px}
    figure{margin:20px 0;padding:12px 18px;background:#f1f7f5;border-left:4px solid #087467}
    figure h3{margin:0 0 12px}small{color:#43635f}aside{margin-bottom:30px}
    @media(max-width:540px){main{padding:18px 4%}.bar{font-size:13px;grid-template-columns:105px 1fr 44px}aside{padding:7px}}
    """
    html=('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
          '<meta name="viewport" content="width=device-width,initial-scale=1">'
          '<title>強哥研究 24｜爆量突破後的三天</title><style>'+style+
          '</style></head><body><main>'+body+'</main></body></html>')
    REPORT.with_suffix(".html").write_text(html,encoding="utf8")


if __name__=="__main__":
    render()
