"""Round 26 offline tabs and Markdown."""
import pandas as pd
from research_lin_round21_html import MD,STYLE,picker,table
from research_lin_round24_html import fmt
import research_lin_round26 as s

REPORT=s.OUT.parent/"lin_round26_20261222"
NAMES=dict(Layer="原三層",HalfOnly="只買半格",HalfHold="半格補足・同賣",HalfWeak="半格補足・先賣",
           PyrHold="金字塔・同賣",PyrWeak="金字塔・先賣",CashHold="餘款・同賣",CashWeak="餘款・先賣",
           EarlyWeak="餘款 5%・先賣",LateWeak="餘款 20%・先賣",F3Weak="餘款連買・先賣",
           FirstWeak="餘款優先加碼・先賣",TimeWeak="餘款第五日後・先賣")


def read(name):
    return pd.read_csv(s.OUT/(name+".csv"))


def diff(v):
    return fmt(v,True)


def accounts(mode,slots,seg):
    a=read("accounts")
    a=a[(a["mode"]==mode)&(a.slots==slots)&(a.segment==seg)]
    rows=[]
    for x in a.itertuples():
        rows.append([NAMES[x.variant],NAMES[x.ref],fmt(x.cagr),fmt(x.mdd),f"{x.sharpe:.2f}",
                     *([diff(x.gain),diff(x.risk),f"{x.beat:.1f}%",diff(x.p05),diff(x.p95)] if x.variant!=x.ref else ["—"]*5)])
    return table(["方案","對照","年化","最大回檔","夏普","年化差","回檔改善","勝出","差 P5","差 P95"],rows)


def funding():
    a=read("funding")
    a=a[a.key==s.FULL].set_index("variant")
    rows=[]
    for v in s.RULES:
        b=a.loc[v]
        rows.append([NAMES[v],fmt(b.exposure),*[f"{b[k]:.1f}" for k in ("entries","adds","missed","early")],
                     *[diff(b[k]) for k in ("add_points","core_gap","gap")]])
    return table(["方案","投入","底倉筆","加碼筆","缺錢筆","先賣筆","加碼貢獻","底倉差","合計差"],rows)


def sensitivity(seg):
    a=read("sensitivity")
    a=a[a.segment==seg].set_index(["group","pct"])
    rows=[]
    for pct in [8,10,12,15]:
        x=a.loc[("all",pct)]
        rows.append([f"{pct}%",int(x.n),int(x.early),fmt(x.hold),fmt(x.sold),diff(x.delta),
                     diff(a.at[("clean",pct),"delta"]),diff(a.at[("ex5",pct),"delta"]),
                     f"{int(x.hold100)} → {int(x.sell100)}"])
    return table(["回落","筆數","提早退出","同賣","先賣","差","去重差","剔除五檔差","翻倍筆數"],rows)


def graph():
    a=read("sensitivity")
    a=a[(a.group=="all")&(a.segment==s.FULL)]
    html="<figure><h3>加碼單獲利至少 50% 的筆數</h3>"
    for name,value in [("跟底倉同賣",a.hold50.iloc[0])]+[(f"回落 {v.pct}% 先賣",v.sell50) for v in a.itertuples()]:
        color="#a24c33" if value<60 else "#097269"
        html+=f'<div class="bar"><div>{name}</div><span><b style="left:0;width:{value}%;background:{color}"></b></span><strong>{value} 筆</strong></div>'
    return html+"<small>2017–26 年同一批 1,431 筆機會。橫軸 0 至 100 筆。較寬的門檻為事後補測。</small></figure>"


INTRO="""# 獲利後再加碼，轉弱該先賣哪一筆？

強哥選股研究・第二十六輪　｜　2026-12-22　｜　電子九業，歷史快照截至 2026-12-18

**保留原三層排序與原出場規則。** 測試十二種變動，沒有一種通過[事前門檻](lin_round26/design.md)。獲利後追加的部位本身可以賺錢，但帳戶要付出兩種代價。先留錢會少吃到起漲段，動用餘款則可能錯過下一檔合格股。

## 轉弱先賣，多數時候賣得更好，總平均卻下降

選出 2017–26 年底倉按收盤估算淨賺至少一成，次日開盤可加碼的 1,431 筆機會。以加碼成交價重新計算，平均加碼前底倉已漲 13.03%，這段漲幅沒有計入加碼績效。比較同一筆加碼隨底倉出場，以及從加碼後最高價基準回落 8% 先賣，底倉維持原防線。

| 加碼單結果 | 筆數 | 先賣相對同賣的平均差 |
| --- | ---: | ---: |
| 先賣較好 | 845 | +7.08 點 |
| 先賣較差 | 419 | −25.43 點 |
| 報酬相同 | 167 | 0 點 |
| 全部 | 1,431 | **−3.27 點** |

先賣改善的 845 筆，平均攤到全部機會增加 4.18 點，賣差的 419 筆拉低 7.45 點。加碼單平均淨報酬由 4.36% 降至 1.09%。有 1,272 筆提早賣出，其中 8 筆和同賣報酬相同。

**大波段是關鍵。** 跟底倉同賣有 86 筆加碼單賺至少五成，其中 20 筆翻倍。回落 8% 先賣後剩下 27 筆，沒有翻倍。事後按底倉最終報酬拆分，未達五成的 1,258 筆，先賣平均改善 2.09 點。達五成的 173 筆，先賣平均損失 42.23 點。分類用到了出場結果，不能在加碼當下據此判斷。

以 3680 的 2019-07-19 加碼機會為例，若 9 月 3 日先賣，這筆淨賺 28.38%。若隨底倉等到 12 月 24 日退出，則為 184.12%。這是同一筆訊號的假設比較，沒有假定每個帳戶當天都有足夠現金。

## 半格留錢與動用餘款，各有什麼代價？

十檔帳戶以一格約占前日權益一成計。同賣指加碼單跟底倉退出。先賣指加碼單另加 8% 回落防線，觸發後下一個可賣開盤退出。各自先與原策略配對，再取 200 組中位數。

| 2017–26 | 年化 | 最大回檔 | 年化差 | 回檔改善 | 平均投入 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 原三層 | 29.14% | −27.41% | — | — | 61.31% |
| 先買半格，賺一成補足，同賣 | 22.70% | −21.08% | −6.43 | +6.65 | 44.66% |
| 先買半格，賺一成補足，先賣 | 19.41% | −17.38% | −9.58 | +9.88 | 38.33% |
| 六成、兩成半、一成半，同賣 | 23.42% | −21.48% | −5.74 | +5.88 | 46.53% |
| 六成、兩成半、一成半，先賣 | 20.73% | −19.35% | −8.31 | +8.07 | 42.24% |
| 原額買進，餘款加碼，同賣 | 26.72% | −27.91% | −2.26 | −0.45 | 61.83% |
| 原額買進，餘款加碼，先賣 | 26.59% | −27.10% | −2.33 | 約 0 | 61.48% |

**同一種資金配置下，先賣的代價有多大？** 半格補足的先賣方案比同賣年化少 3.18 點，最大回檔改善 3.62 點。金字塔加碼年化少 2.57 點，回檔改善 2.29 點。改用餘款時，先賣會釋放現金，年化差縮至 −0.10 點，回檔改善 0.53 點。

## 平均有近四成現金，為什麼加碼時常沒錢？

以餘款加碼、跟底倉同賣為例。每組平均有 202.64 次可嘗試加碼，只成交 47.40 次，其餘 155.24 次無法籌足原底倉金額的一半。日均現金比例無法代表訊號當天的可用現金。

- 按 200 組各訊號的次數加權，實際有錢加碼的部分，跟底倉退出平均淨賺 4.56%。因現金不足跳過的部分，若能加碼則平均淨賺 7.88%。後者為假設報酬。
- 每組平均少買原帳戶的 24.83 筆底倉，這些底倉平均淨賺 14.64%。另外新買 11.23 筆，平均淨賺 3.99%。按同股同訊號日辨認，後續資金、持股與成交順序都會改變。
- 加碼部位本身平均貢獻年化 +0.73 點，底倉部分相對原帳戶減少 3.06 點，合計平均差 −2.33 點。上表的 −2.26 點為中位數。

"""
FUND_NOTE="""

表內為 200 組的平均值。投入以在市部位按淨變現價估值除以當日權益，再對各日平均，排除預留現金。加碼貢獻將每日加碼損益按前日權益換成報酬，以當日對數報酬與簡單報酬比值分攤，再按全段對數成長轉年化。底倉差是整體年化差扣除加碼貢獻，包含持股更替及資金比重變化。這項分攤無法單獨證明因果。

## 事後檢查一｜回落門檻放寬之後

以下只重算同一批獲利一成後可加碼的訊號，未重跑其他門檻的資金帳戶。去重保留每股最早加碼，原底倉結束前不重複。剔除五檔移除[第二十一輪名單](lin_round21/excluded.csv)。15% 仍偶爾先賣，原因是加碼防線會納入加碼開盤價，底倉的最高價基準採原開盤與後續收盤。

"""
SCALED="""

## 事後檢查二｜把原策略的資金投入調低後再比

將每組原帳戶每日報酬乘以「分批方案平均投入 ÷ 原帳戶平均投入」，剩餘持現，逐日複利。各期權重取該組完整模擬期，2017 年後兩段共用 2017–26 權重。比例由事後資料估算，無法事前執行，也沒有逐日對齊風險。此處只檢查少投入資金能解釋多少差距。

| 2017–26 | 原報酬縮放比例 | 縮放對照年化 | 分批年化 | 配對差 | 2012–16 配對差 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 半格補足，同賣 | 72.8% | 20.98% | 22.70% | +1.68 | −0.97 |
| 半格補足，先賣 | 62.5% | 17.96% | 19.41% | +1.51 | −1.01 |
| 金字塔，同賣 | 75.9% | 21.90% | 23.42% | +1.45 | −0.72 |
| 金字塔，先賣 | 68.9% | 19.83% | 20.73% | +0.90 | −0.77 |

分批確實降低了平均持股比重。2017–26 與調低投入後的原策略相比仍有些優勢，但 2012–16 全部反轉。若目標是降低回檔，值得用事前固定的低部位基準另做追蹤。

## 全部帳戶與壓力測試

原策略以十檔為主。配對差為同序號的方案減對照，單位是百分點。回檔改善為正代表跌幅縮小。P5、P95 是配對年化差的第 5、95 百分位，反映選股排序的變化。先賣方案另與相同配置的同賣方案直接配對。五檔、二十檔、開盤壓測、剔除五檔均用 2017–26 年。

"""

NOTES="""

## 規則、假設與資料來源

1. 依[第十三輪直播索引](lin_round13/rules_catalog.md)的底倉與加碼描述延伸。本輪未重看影片，測試對象是所有電子九業 Q 突破，沒有恐慌日或爆量限制。數值為研究假設。延續[第二十五輪](lin_round25_20261222.html)三層排序，優先選突破前外資連買三日且月營收超越前 24 個月者，再排其餘連買股，再排其餘 Q。底倉保留 20% 硬停損、從底倉開盤及後續最高收盤回落 15% 與大盤雙破季線出場。
2. 底倉收盤按可變現淨值首次達指定獲利，次日開盤才加碼，只嘗試一次。加碼後以加碼開盤及後續最高收盤為基準，收盤回落 8% 時下一個可賣開盤出掉該筆，最晚與底倉一起賣。任何底倉已排定開盤出場或開盤觸及停損的訊號都不得加碼。盤中才觸及硬停損則當日新加部位也按同價退出。
3. 半格組先買五成，獲利一成補五成。金字塔先買六成，獲利一成加兩成半，第一筆成交後再以底倉淨賺兩成加一成半，兩筆獨立計算。上述組合預留款或加碼先出場的款項鎖到原底倉退出。餘款組原額進場，達一成才用可用現金加原本金的一半，未足額則取消。預設新股優先，餘款連買組限突破前外資連買三日，優先加碼組改為舊股優先。第五日後組不要求獲利，改為持有五個交易日後隔日開盤嘗試。
4. 成本採各筆來回 0.6% 及單邊滑價 0.1%，賣出款隔日可用，無借款。原成交遮罩使用全日行情，開盤壓測改用開盤漲幅小於 9% 可買、跌幅小於 9% 可賣。實際撮合可參考[證交所交易制度](https://www.twse.com.tw/zh/products/system/trading.html)，這裡未模擬委託排隊、整張限制、同日買賣資格或額外市場衝擊。
5. 2012–16 獨立，2017–26 連續且於 2024 年切段。事件按原底倉訊號分期，持有至該模擬終點仍未退出者以最後淨值估算。帳戶分段則依每日權益。原門檻要求連續段年化配對差正、至少 75% 排序勝出、回檔不惡化、三段均不落後、開盤壓測差正。穩健要求加上剔除五檔差正及五檔、二十檔均不落後。200 組共用同一段行情，並非 200 個獨立市場樣本。歷史反覆使用，仍有存續、分類與資料修訂風險。未修改正式 E2。

## 資料與重現

[事前設計](lin_round26/design.md) · [帳戶](lin_round26/accounts.csv) · [逐組結果](lin_round26/seeds.csv) · [判斷門檻](lin_round26/verdict.csv) · [加碼機會](lin_round26/orders.csv) · [事件摘要](lin_round26/events.csv) · [帳戶資金](lin_round26/funding.csv) · [逐組資金](lin_round26/activity.csv) · [持股差異](lin_round26/overlap.csv)

[回落門檻逐筆](lin_round26/trails.csv) · [敏感度](lin_round26/sensitivity.csv) · [投入比例對照](lin_round26/scaled.csv) · [對照逐組](lin_round26/scaled_seeds.csv)

在 backend 使用原行情和前輪快取依序執行。逐筆報酬按百分比，差額為百分點。activity 的 add_net、winner_net、early_gain 為原始本金倍數，exposure 為百分比。orders 的 cash 與 missed 等欄位為 200 組中的次數，同一訊號可在不同組分別成交及跳過。

    python -X utf8 research_lin_round26.py
    python -X utf8 research_lin_round26_sim.py
    python -X utf8 research_lin_round26_results.py
    python -X utf8 research_lin_round26_diagnostics.py
    python -X utf8 research_lin_round26_scaled.py
    python -X utf8 research_lin_round26_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round26.py"
"""


def render():
    first=INTRO+funding()+FUND_NOTE
    body=MD.render(first).replace("<h2>半格留錢",graph()+"<h2>半格留錢")
    labels=[s.FULL,*s.PERIODS,s.ALL]
    blocks=["### "+p+"\n\n"+sensitivity(p) for p in labels]
    ui,css=picker("sensitivity",labels,[MD.render(x) for x in blocks])
    body+=ui+MD.render(SCALED)
    md=first+"\n\n".join(blocks)+SCALED
    labels=[s.FULL,*s.PERIODS,"開盤壓測","剔除五檔","五檔帳戶","二十檔帳戶"]
    values=[accounts("regular",10,p) for p in labels[:4]]+[accounts(m,10,s.FULL) for m in ("opening","exclude5")]
    values+=[accounts("regular",n,s.FULL) for n in (5,20)]
    blocks=["### "+p+"\n\n"+d for p,d in zip(labels,values)]
    ui,extra=picker("accounts",labels,[MD.render(x) for x in blocks])
    body+=ui+MD.render(NOTES)
    md+="\n\n".join(blocks)+NOTES
    REPORT.with_suffix(".md").write_text(md,encoding="utf8")
    body=body.replace("<table>",'<div class="scroll"><table>').replace("</table>","</table></div>")
    style=STYLE+css+extra+"""
    .bar{grid-template-columns:145px 1fr 66px}.bar span{background:#dcebe7}
    aside,figure{margin:22px 0}figure{padding:12px 20px 16px;background:#f3f7f6;border-left:4px solid #03675f}
    figure h3{margin:2px 0 12px}small{color:#47645f}
    @media(max-width:540px){main{padding:14px 4%}.bar{grid-template-columns:109px 1fr 45px;gap:6px;font-size:13px}aside,figure{padding:9px}}
    """
    html=('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
          '<meta name="viewport" content="width=device-width,initial-scale=1">'
          '<title>強哥研究 26｜底倉與獲利加碼</title><style>'+style+
          '</style></head><body><main>'+body+'</main></body></html>')
    REPORT.with_suffix(".html").write_text(html,encoding="utf8")


if __name__=="__main__":
    render()
