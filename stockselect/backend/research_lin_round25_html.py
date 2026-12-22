"""Build a standalone local report and Markdown copy from round 25 exports."""
import pandas as pd
import research_lin_round25 as s
from research_lin_round21_html import MD, STYLE, picker, table
from research_lin_round24_html import fmt

REPORT=s.OUT.parent/"lin_round25_20261222"
LABELS=dict(Layer="原三層",Wait="等三天，不留位",Reserve="全留位",LateBurst="爆量排後",
            OnlyA="僅長紅留位",OtherA="除長紅外留位",OnlyS="僅長上影留位",OtherS="除長上影外留位",
            OnlyF3="僅外資連買留位",OtherF3="除外資連買外留位",OnlyTop="僅最高層留位",
            OtherTop="除最高層外留位",LateReserve="排後且留位",Part20="先買兩成",Part50="先買一半",
            PartK="兩成後守價才補",PartKV="兩成後守價縮量才補")
GROUPS=dict(All="全部爆量",OnlyA="長紅",OtherA="其餘非長紅",OnlyS="長上影",OtherS="其餘非長上影",
            OnlyF3="外資連買",OtherF3="其餘未確認連買",OnlyTop="最高層",OtherTop="其餘層")


def read(name):
    return pd.read_csv(s.OUT/(name+".csv"))


def diff(x):
    return fmt(x,True)


def accounts(mode,slots,seg):
    d=read("accounts")
    y=d[(d["mode"]==mode)&(d.slots==slots)&(d.segment==seg)]
    rows=[]
    for a in y.itertuples():
        rows.append([LABELS[a.variant],fmt(a.cagr),fmt(a.mdd),f"{a.sharpe:.2f}",
                     *([diff(a.gainLayer),diff(a.riskLayer),f"{a.beatLayer:.1f}%"] if a.variant!="Layer" else ["—"]*3),
                     diff(a.gainReserve) if a.variant!="Reserve" else "—",
                     diff(a.gainLateBurst) if a.variant!="LateBurst" else "—"])
    return table(["方案","年化","最大回檔","夏普","對原年化差","回檔改善","勝出","對全留位","對排後"],rows)


def events(seg):
    d=read("events")
    rows=[]
    for a in d[d.segment==seg].itertuples():
        rows.append([GROUPS[a.group],a.n,a.used,fmt(a.immediate),fmt(a.delay),diff(a.avg),
                     diff(a.median),diff(a.day),diff(a.clean),diff(a.selected)])
    return table(["爆量條件","筆數","曾入選","隔日買","第四日買","均差","中位差","按日","去重","成交加權"],rows)


def stability():
    d=read("accounts")
    x=d.set_index(["mode","slots","segment","variant"])
    gate=read("verdict").set_index("variant")
    reasons=dict(gain="年化",beat="勝率",risk="回檔",periods="分期",opening="開盤",exclude5="剔除",
                 slots5="五檔",slots20="二十檔")
    rows=[]
    for v in s.RULES[1:]:
        def get(mode="regular",slots=10,seg=s.FULL):
            return diff(x.at[(mode,slots,seg,v),"gainLayer"])
        failed=gate.at[v,"failed"]
        rows.append([LABELS[v],*[get(seg=p) for p in s.PERIODS],get(),get("opening"),get("exclude5"),
                     get(slots=5),get(slots=20),"、".join(reasons[a] for a in failed.split("|")) if pd.notna(failed) else "通過"])
    return table(["方案",*s.PERIODS,"2017-26","開盤","剔除","五檔","二十檔","未過項目"],rows)


def chart():
    d=read("accounts")
    d=d[(d["mode"]=="regular")&(d.segment==s.FULL)]
    panels=[]
    for slots in (10,5,20):
        panel=f"<h3>{slots} 檔｜相對同檔數原策略的配對年化差</h3>"
        for a in d[(d.slots==slots)&d.variant.isin(["Wait","Reserve","OnlyA","OnlyS","OtherS","Part20","PartKV","LateReserve"])].itertuples():
            v=a.gainLayer
            color="#087264" if v>0 else "#b65531"
            panel+=f'<div class="bar"><div>{LABELS[a.variant]}</div><span><b style="left:{80+min(v,0)*7}%;width:{abs(v)*7}%;background:{color}"></b></span><strong>{diff(v)}</strong></div>'
        panels.append(panel+"<small>每圖同尺度，直線代表零。向左落後，向右領先。單位為百分點。</small>")
    return picker("capacity",["十檔","五檔","二十檔"],panels)


INTRO="""# 爆量突破要先買幾成？名額留給誰？

強哥選股研究・第二十五輪　｜　2026-12-22　｜　電子九業，歷史資料至 2026-12-18

**保留原三層排序。** 四個對照和十三種新做法中，沒有任何變動通過[事前門檻](lin_round25/design.md)。最值得前瞻追蹤的是「爆量長上影照常買，其餘爆量股先保留名額，等三個交易日再買」。它在 2017–26 年的 200 組排序中贏了 184 組，往前看 2012–16 年卻落後 0.81 個百分點。

本輪的「留位」指該股已輪到買入時，先預留該格及原金額。等三天後，第四日開盤符合既定成交與大盤條件才買。沒有留位時，這筆資金在等待期間可用於別檔。所有時間與門檻都是研究設定。

## 一、名額越少，等待的代價越大

| 2017–26 | 原年化 | 不留位年化 | 不留位配對差 | 留位配對差 | 原帳戶必買訊號數 | 不留位仍成交 | 留位仍成交 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 五檔 | 25.34% | 14.85% | −10.04 | +0.55 | 25 | 48.74% | 100.00% |
| 十檔 | 29.14% | 25.40% | −3.68 | +0.29 | 67 | 68.20% | 99.66% |
| 二十檔 | 21.14% | 19.41% | −1.69 | +0.40 | 154 | 87.23% | 99.74% |

「必買」只指原策略在 200 組中都買到，且第四日仍符合延後交易條件的爆量訊號。以這些訊號乘 200 為分母，計算各方案同一訊號的實際入選率。十檔情境下有 18 筆從 200 組都買到，變成不留位後 200 組都買不到。不同檔數的分母和部位大小不同。這項[事後追查](lin_round25/retention.csv)解釋了名額的作用，不能用來預先選出必買股。

## 二、長上影與長紅，哪一種適合等？

| 2017–26 十檔 | 年化 | 最大回檔 | 配對年化差 | 配對勝出 | 2012–16 差 | 2017–23 差 | 2024–26 差 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 原三層 | 29.14% | −27.41% | — | — | — | — | — |
| 僅長紅留位 | 30.09% | −27.18% | +1.00 | 89.5% | −0.58 | +1.54 | −0.31 |
| 僅長上影留位 | 28.06% | −26.92% | −0.96 | 1.0% | −0.22 | −1.34 | +0.05 |
| 長上影照買，其餘爆量留位 | 30.16% | −25.34% | +1.14 | 92.0% | −0.81 | +1.20 | +1.22 |
| 爆量同層排後且留位 | 30.56% | −24.56% | +1.42 | 79.5% | −1.37 | +0.38 | +4.03 |

- **長上影照買，其餘爆量留位**的配對回檔改善 2.04 點。開盤壓測與剔除五檔大贏家後年化差仍有 +1.23、+1.29 點。五檔與二十檔差為 +1.60、+0.96 點。唯一沒過的是早期分段。把它列為追蹤候選的理由是跨檔數方向相同，最近兩段都領先。
- 年化最高的「排後且留位」在五檔時落後 1.85 點。同一層排到後面，可能根本排不到可保留的名額。只有長紅留位雖在十檔全段領先，最近一段已轉負。
- 外資在突破前連買三日的 220 筆爆量訊號，等三日的同終點淨報酬平均差為 −0.37 點。三期各為 −1.18、−0.014、−0.31 點，是唯一通過單筆方向門檻的分組，但中期差距近零。十檔只讓這組等待，配對年化差為 −0.09 點。

## 三、分批能否取代整筆等待？

先買兩成或一半，剩餘資金在第四日投入。兩筆獨立計價、各自停損停利，先退出的一筆留在同一格持現，直到另一筆也結束。兩成指單一持股額度的 20%，十檔且足額時約占帳戶 2%。

| 2017–26 十檔 | 年化 | 最大回檔 | 對原年化差 | 對全留位年化差 | 勝原策略 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 全留位 | 29.28% | −25.09% | +0.29 | — | 63.0% |
| 先買兩成 | 29.39% | −25.27% | +0.32 | +0.04 | 69.0% |
| 先買一半 | 29.38% | −25.76% | +0.36 | +0.07 | 70.0% |
| 先買兩成，守價才補 | 27.78% | −25.83% | −1.28 | −1.62 | 1.0% |
| 先買兩成，守價且縮量才補 | 25.20% | −24.22% | −3.79 | −4.14 | 0.0% |

分批比全留位多出的年化不到 0.1 點。若第二筆還要求三日守價且縮量，配對回檔改善 3.47 點，但 200 組沒有一組年化勝過原策略。條件未通過時，未用餘額依設計鎖在同一格，資金使用率也會受影響。

## 四、長紅延後買的優勢，來自買得更便宜嗎？

**事後拆解。** 在 368 筆能以兩種方式買入、同日結算的爆量長紅中，延後的平均淨報酬高 0.69 點。按原先防線在第四日開盤時是否已退出拆分，差距很大。

| 原進場路徑 | 筆數 | 延後買平均差 |
| --- | ---: | ---: |
| 第四日開盤後仍持有 | 348 | −0.23 |
| 第四日開盤或之前已退出 | 20 | +16.73 |

348 筆仍在場者中，52.87% 確實能以較低開盤價買到。但若固定原出場價或期末估值，換買價的平均效果為 −0.52 點，重設防線再加 0.29 點。這個固定出場對照使用事後資訊，只用來拆解差異。

另外 20 筆有 13 筆觸發移動停利、4 筆大盤退出、3 筆停損。以 3362 在 2021-01-28 的訊號為例，原先淨虧 13.04%，第四日重設買價及防線後，同終點淨賺 186.44%。該訊號在原十檔帳戶 200 組裡一次也沒成交。

按股票合計對單筆差額的貢獻，事後剔除正貢獻最大的 3362 與 2451，長紅組平均差降到 −0.16 點。只剔除負貢獻最大的兩檔則為 +1.03 點，兩端各剔除兩檔為 +0.17 點。這是在事件表刪列，與事前指定五檔後重跑帳戶是兩種檢驗。詳見[長紅逐筆](lin_round25/long_red.csv)與[單股敏感度](lin_round25/long_red_influence.csv)。

"""
STRESS="""## 五、分段與壓力測試

所有差額單位為百分點。按相同序號計算各方案年化減去相同檔數原策略，再取中位數。開盤壓測、剔除五檔贏家、五檔與二十檔帳戶均為 2017–26 年。長上影照買、其餘爆量留位與單純同層排後相比，十檔配對年化差僅 −0.02 點，主要差別在持股檔數縮減後的表現。

"""
ACCOUNT="""## 六、完整帳戶

年化、最大回檔及夏普為 200 組中位數，差額為配對後的中位數，兩者可能因排序不同而無法直接相減。回檔改善為正代表跌幅縮小。勝出只計嚴格領先原策略的比例。對全留位及對排後兩欄均為配對年化差。

"""
EVENT="""## 七、相同股票、相同結算日

以原策略 120 日和延後 117 日比較同終點淨報酬。早出後持現，只取兩邊可買且各分期都有完整窗口的訊號。曾入選為原三層十檔帳戶至少買到一次的訊號數。按日指先算同日平均再對日期等權。去重為同股 120 日不重複，成交加權依原帳戶每筆選中次數加權。每組均差等於第四日買減隔日買。分組互有重疊。各期至少 30 筆，三期均差及全期按日、去重、成交加權六者同號才標記方向一致。

"""
NOTES="""

## 研究設定與限制

- 概念源自[既有直播索引](lin_round13/rules_catalog.md)的底倉加碼與型態完成，未另行核對新影片。本輪把底倉做法套用在爆量突破，沒有恐慌日限制。所有量化門檻是研究假設。
- 延續[第二十四輪](lin_round24_20261222.html)電子九業 Q。週四突破先前 12 個完整週高點，套用加權季線、個股均線、流動性、營收與控盤品質等原條件。先排訊號前 3 日外資連買且月營收創 24 個月高者，再排其餘連買股，最後其餘合格股。外資未確認連買含缺值。分類及歷史存續偏差可能存在。資料欄位可參照[證交所](https://www.twse.com.tw/zh/report-index.html)及[櫃買中心](https://www.tpex.org.tw/zh-tw/mainboard/trading/major-institutional/detail/day.html)。
- 爆量要求週四量達前 20 日均量三倍。長紅要求收開差至少為昨收 4%，收盤位於當日全距最高兩成。長上影要求上影至少占全距三分之一。零振幅歸入其餘。選擇性留位都只動爆量股。守價要求連三收不低於突破線，縮量要求三日均量不超過訊號日六成。
- 所有方案限原本次日可買集合。第四日買入另須報價完整、第三日加權與等權科技未同時跌破季線、第四日能成交。原始可成交判定使用當日行情，壓測改以相對昨收開盤漲幅小於 9% 才可買、跌幅小於 9% 才可賣。單邊滑價 0.1%，來回稅費 0.6%。虧損 20%、最高收盤回落 15% 或雙破季線按既有規則退出。分批首筆先退仍可獨立啟動第二筆，資金鎖定可能拖累週轉。
- 2012–16 獨立，2017–26 連續並在 2024 年切段。原門檻為配對年化差正、勝出至少 75%、回檔不惡化、三段不落後及開盤壓測年化差正。另要求剔除[前輪五檔](lin_round21/excluded.csv)後仍領先，五檔與二十檔均不落後。歷史重複使用，多組比較未作顯著性校正。200 組排序共用同一段行情，勝出比例不能當作未來獲利機率。正式 E2 未改動。

## 資料與重跑

[事前研究設計](lin_round25/design.md) · [帳戶](lin_round25/accounts.csv) · [逐組結果](lin_round25/seeds.csv) · [各門檻](lin_round25/verdict.csv) · [同終點配對](lin_round25/pairs.csv) · [事件](lin_round25/events.csv) · [方向判斷](lin_round25/direction.csv) · [出場拆解](lin_round25/decomposition.csv)

從 backend 使用前輪原始本機快取依序執行。逐筆表的 now_common、d117、obs_return 為小數，差額及摘要以百分點或百分比呈現。

    python -X utf8 research_lin_round25.py
    python -X utf8 research_lin_round25_results.py
    python -X utf8 research_lin_round25_diagnostics.py
    python -X utf8 research_lin_round25_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round25.py"
"""


def render():
    visual,css=chart()
    text=INTRO+STRESS+stability()
    body=MD.render(text).replace("<h2>二、",visual+"<h2>二、")
    acc_labels=[s.FULL,*s.PERIODS,"開盤壓測","剔除五檔","五檔帳戶","二十檔帳戶"]
    data=[accounts("regular",10,p) for p in acc_labels[:4]]
    data+=[accounts(m,10,s.FULL) for m in ("opening","exclude5")]
    data+=[accounts("regular",slots,s.FULL) for slots in (5,20)]
    periods=[s.ALL,s.FULL,*s.PERIODS]
    for name,note,labels,content in [("acc",ACCOUNT,acc_labels,data),("event",EVENT,periods,[events(p) for p in periods])]:
        blocks=["### "+label+"\n\n"+value for label,value in zip(labels,content)]
        buttons,extra=picker(name,labels,[MD.render(b) for b in blocks])
        css+=extra
        body+=MD.render(note)+buttons
        text+="\n\n"+note+"\n\n".join(blocks)
    REPORT.with_suffix(".md").write_text(text+NOTES,encoding="utf8")
    body+=MD.render(NOTES)
    body=body.replace("<table>",'<div class="scroll"><table>').replace("</table>","</table></div>")
    style=STYLE+css+"""
    .bar{grid-template-columns:154px 1fr 65px}
    .bar span{background:linear-gradient(90deg,transparent 79.85%,#647f7c 79.85%,#647f7c 80.15%,transparent 80.15%)}
    aside{margin:20px 0}small{color:#486761}
    @media(max-width:600px){main{padding:14px 4%}aside{padding:8px}.bar{font-size:13px;grid-template-columns:116px 1fr 46px;gap:5px}}
    """
    html=('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
          '<meta name="viewport" content="width=device-width,initial-scale=1">'
          '<title>強哥研究 25｜爆量股先買幾成</title><style>'+style+
          '</style></head><body><main>'+body+'</main></body></html>')
    REPORT.with_suffix(".html").write_text(html,encoding="utf8")


if __name__=="__main__":
    render()
