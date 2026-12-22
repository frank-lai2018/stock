"""Round 32 offline HTML and Markdown: synthesis of rounds 1-31, persistence, combined accounts, forward checklist."""
import re
import pandas as pd
from research_lin_round21_html import MD,STYLE,picker,table
from research_lin_round24_html import fmt
import research_lin_round32 as s
from research_lin_round32_sim import RULES,COMBOS

REPORT=s.OUT.parent/"lin_round32_20261222"
EXIT=dict(Layer="15% 移動停利",Wide10="一成後放寬",Wide30="三成後放寬",Once="一次判斷")
SEG=lambda x:x.replace("-","–")
SEGS=[*s.PERIODS,s.FULL,s.CUTOFF[0]]
SEGNAME=dict(zip(SEGS,[*map(SEG,s.PERIODS),"2017–26","截至 2025"]))
CHECKS=dict(gain="全期未領先",beat="勝出不足 75%",risk="回檔惡化",periods="分期落後",opening="開盤壓測落後",
            exclude5="剔除五檔落後",slots5="五檔落後",slots20="二十檔落後",through2025="截至 2025 落後")
FACTOR=dict(Wide30="三成後放寬",Wide10="一成後放寬",Once="一次判斷",Burst="同層爆量排後",Panic="恐慌底倉 120 日")

ROUNDS=[
    ("第一至七輪","AI 名單、產業與營收成長、頸線、大盤開關、雙引擎帳戶","鎖定 AI 硬體供應鏈較好；雙引擎放進帳戶，2017 年後輸 0050，底部引擎降為觀察","背景"),
    ("第八輪","延後底部進場","三個門檻都未過","未通過"),
    ("第九輪","限制底部股、擴大 AI 題材","17 個方案都未過","未通過"),
    ("第十輪","加權與等權科技雙破季線清倉","年化 16.37% → 19.26%，通過全部判準","已採用"),
    ("第十一輪","收盤高點回落 15% 移動停利","年化 23.75%，通過全部判準","已採用"),
    ("第十二輪","穩健性","移動停利通用；贏 0050 依賴 AI 名單與少數飆股","限制說明"),
    ("第十三輪","逐字稿四條個股規則","只有「不追高」逐筆成立","部分成立"),
    ("第十四輪","不追高放進帳戶","硬性排除傷報酬；乖離小先買差一點","候選"),
    ("第十五輪","K 棒強弱延續","17 種日 K 型態都未過","未通過"),
    ("第十六輪","突破後等回測","六種組合都未過","未通過"),
    ("第十七輪","先買三成、回測加碼","年化大降","未通過"),
    ("第十八輪","跌破後站回","不加 K 棒停損","未通過"),
    ("第十九輪","攻擊 K 後的控盤與二次發動","兩個主要股票池未同時過關","未通過"),
    ("第二十輪","拿掉 AI 名單（電子九業 Q）","營收＋週線突破＋控盤條件，值得前瞻追蹤","研究基準"),
    ("第二十一輪","外資連買三日優先","唯一通過帳戶門檻","研究基準"),
    ("第二十二輪","三層排序","回檔判準壓線、複核後通過；2017–26 十檔 29.14%，之後各輪的比較基準","研究基準"),
    ("第二十三輪","快速回落的特徵","同層爆量排後最接近","候選"),
    ("第二十四輪","爆量後等三天","變差","未通過"),
    ("第二十五輪","爆量先買幾成、保留名額","爆量長上影照常買、其餘保留名額最接近","候選"),
    ("第二十六輪","獲利加碼","十二種都未過","未通過"),
    ("第二十七輪","獲利後放寬停利","一成全放寬 +4.00、事後一次判斷 +5.60，2012–16 落後","候選"),
    ("第二十八輪","逐月營收再判斷","十四種都未過","未通過"),
    ("第二十九輪","恐慌底倉、融資去槓桿","持有 120 日最接近，2012–16 落後","候選"),
    ("第三十輪","拉回三天的強勢股","U 形，反映股性","未通過"),
    ("第三十一輪","K 線反轉型態","三種型態都沒有穩定預測力","未通過"),
]

CHECKLIST=[
    ("研究基準：電子九業 Q＋三層排序","每週四所有 Q 合格突破、層級（外資連買三日、營收創 24 個月高）、爆量旗標、乖離；用固定亂數排序跑十檔模擬帳戶",
     "對現行 AI 名單 E2 與 0050 含息比較年化、最大回檔","每季；滿 12 個月且至少 50 筆已出場再決定"),
    ("出場分支：15%、三成後放寬、一成後放寬、一次判斷","每筆模擬持股首次收盤淨賺一成、三成的日期，當時可用的最新營收月份與是否合格；四條停利線各自的出場日與價格",
     "同一批交易四種出場的淨報酬差，特別看大贏家是否抱住、回檔多深","每筆出場時更新，每季彙總"),
    ("同層爆量排後","突破日的量比、同日候選數、兩種排序各自買進的名單","兩種排序的模擬帳戶差","每季"),
    ("恐慌底倉 120 日","每日全市場跌停家數、加權連跌日數與累計跌幅、恐慌旗標；底倉的買進、賣出日與 0050 價格",
     "底倉報酬對同期 0050，以及對股票進場的現金排擠","每次事件後 120 個交易日"),
    ("共同基準：0050 含息","每日收盤","所有模擬帳戶的共同對照","每月"),
]


FAMILY=dict(RevenueSplit="營收分流",Revenue="營收合格才放寬",Wide="全部放寬",Tight="全部收緊",Run="高分放寬",
            Guard="低分收緊",Split="高低分分流",Fresh="換月且合格才放寬",Calendar="只要換月就放寬")


def rule_name(v):
    m=re.match(r"^(RevenueSplit|Revenue|Wide|Tight|Run|Guard|Split|Fresh|Calendar)(10|20|30)$",v)
    if not m:
        return "進場即放寬" if v=="Always" else v
    text=f"獲利 {m.group(2)}% 後{FAMILY[m.group(1)]}"
    return text+("（一次判斷）" if v=="RevenueSplit10" else "")


def d(x):
    return fmt(x,True)


def sg(x):
    return f"{x:+.2f}".replace("-","−")


def pct(x):
    return f"{x:.2f}%".replace("-","−")


def n(x):
    return f"{int(x):,}"


def name(v):
    e,*rest=v.split("+")
    extra={"Burst":"爆量排後","Panic":"恐慌底倉"}
    return "＋".join([EXIT[e],*[extra[x] for x in rest]])


def read(x,**kw):
    return s.read(x,**kw)


def pick(mode="regular",slots=10,seg=s.FULL):
    a=read("accounts")
    return a[(a["mode"]==mode)&(a.slots==slots)&(a.segment==seg)].set_index("variant")


def facts():
    p=read("persistence").iloc[0]
    g=read("rule_gains")
    b=read("bench_0050").set_index("segment")
    m=pick()
    ver=read("verdict").set_index("variant")
    eff=read("effects")
    wide30=eff[(eff.factor=="Wide30")&(eff.segment=="2012-16")]
    best=m.drop("Layer").gain.idxmax()
    close=[v for v in ver.index if ver.at[v,"failed"]=="risk"]
    return dict(rules=int(p.rules),posthoc=int(p.posthoc),rho_mid=p.rho_mid,rho_old=p.rho_old,lead=int(p.lead),
                lead_old=p.lead_old,lag_old=p.lag_old,mid_lead=int(p.mid_lead),mid_new=p.mid_new,mid_lag_new=p.mid_lag_new,all3=int(p.all_three),
                rounds=g["round"].nunique(),b=b,layer=m.loc["Layer"],best=best,best_row=m.loc[best],
                best_old=pick(seg="2012-16").at[best,"gain"],best_new=pick(seg="2024-26").at[best,"gain"],
                close=close,w30_min=wide30.gain.min(),w30_max=wide30.gain.max(),
                layer_new=pick(seg="2024-26").at["Layer","cagr"],layer_old=pick(seg="2012-16").at["Layer","cagr"])


def rounds_table():
    return table(["輪次","狀態","主題","結論"],[[r[0],r[3],r[1],r[2]] for r in ROUNDS]).replace("| --- | ---: | ---: | ---: |","| --- | :--- | :--- | :--- |")


def persistence_table(f):
    rows=[["2017–23 領先 → 2024–26 也領先",n(f["mid_lead"]),pct(f["mid_new"]),pct(f["mid_lag_new"]),f"{f['rho_mid']:.2f}"],
          ["2017–26 領先 → 2012–16 也領先",n(f["lead"]),pct(f["lead_old"]),pct(f["lag_old"]),f"{f['rho_old']:.2f}"]]
    return table(["檢查","前段領先的規則數","其中後段也領先","前段未領先者後段領先","Spearman 相關"],rows)


def top_table():
    t=read("top10")
    rows=[[f"第{int(r['round'])}輪",rule_name(r.variant)+("（事後）" if r.posthoc else ""),d(r["g2012-16"]),d(r["g2017-23"]),d(r["g2024-26"]),
           d(r["g2017-26"])] for _,r in t.iterrows()]
    return table(["輪次","規則","2012–16","2017–23","2024–26","2017–26"],rows).replace("| --- | ---: |","| --- | :--- |",1)


def all3_table():
    g=read("rule_gains")
    a=g[(g["g2012-16"]>s.EPS)&(g["g2017-23"]>s.EPS)&(g["g2024-26"]>s.EPS)].sort_values("g2017-26",ascending=False)
    rows=[[f"第{int(r['round'])}輪",rule_name(r.variant)+("（事後）" if r.posthoc else ""),d(r["g2012-16"]),d(r["g2017-23"]),d(r["g2024-26"]),
           d(r["g2017-26"])] for _,r in a.iterrows()]
    return table(["輪次","規則","2012–16","2017–23","2024–26","2017–26"],rows).replace("| --- | ---: |","| --- | :--- |",1)


def combo_table():
    a=read("accounts")
    a=a[(a["mode"]=="regular")&(a.slots==10)]
    ver=read("verdict").set_index("variant")
    rows=[]
    for v in RULES:
        g=a[a.variant==v].set_index("segment")
        fails="基準" if v=="Layer" else "、".join(CHECKS[k] for k in ver.at[v,"failed"].split("|") if k)
        rows.append([name(v),pct(g.at[s.FULL,"cagr"]),pct(g.at[s.FULL,"mdd"]),
                     *(["—"]*5 if v=="Layer" else [d(g.at[x,"gain"]) for x in (*s.PERIODS,s.FULL)]+[f"{g.at[s.FULL,'beat']:.1f}%"]),
                     fails])
    return table(["組合","2017–26 年化","最大回檔","2012–16","2017–23","2024–26","2017–26","勝出","未過的門檻"],rows)


def effect_table():
    e=read("effects")
    rows=[]
    for factor,label in FACTOR.items():
        g=e[e.factor==factor]
        rows.append([label,*[f"{sg(g[g.segment==x].gain.mean())}（{sg(g[g.segment==x].gain.min())} 至 {sg(g[g.segment==x].gain.max())}）"
                             for x in (*s.PERIODS,s.FULL)]])
    return table(["因子（其他因子固定）","2012–16","2017–23","2024–26","2017–26"],rows)


def bench_table(f):
    a=read("accounts")
    a=a[(a["mode"]=="regular")&(a.slots==10)]
    b=f["b"]
    rows=[["0050 含息",*[f"{pct(b.at[x,'cagr'])}／{pct(b.at[x,'mdd'])}" for x in SEGS]]]
    for v in ("Layer","Wide30+Burst","Once",f["best"]):
        g=a[a.variant==v].set_index("segment")
        rows.append([name(v),*[f"{pct(g.at[x,'cagr'])}／{pct(g.at[x,'mdd'])}" for x in SEGS]])
    return table(["年化／最大回檔",*[SEGNAME[x] for x in SEGS]],rows)


def annual_table():
    a=read("annual")
    keys=["Wide30","Wide30+Burst","Once",f_best()]
    q=a.pivot(index="year",columns="variant",values="gain")
    return table(["年度",*[name(k) for k in keys]],[[int(y),*[d(r[k]) for k in keys]] for y,r in q.iterrows()])


def f_best():
    m=pick()
    return m.drop("Layer").gain.idxmax()


def checklist_table():
    return table(["項目","每天或每週要記錄","怎麼比較","何時檢討"],[list(r) for r in CHECKLIST]).replace("---: |",":--- |")


def chart():
    a=read("annual")
    keys=("Wide30","Wide30+Burst","Once",f_best())
    panels=[]
    for v in keys:
        body="<h3>"+name(v)+"｜每年報酬相對三層排序</h3>"
        for b in a[a.variant==v].itertuples():
            val=max(min(b.gain,24.5),-24.5)
            color="#047265" if b.gain>0 else "#b04b30"
            body+=(f'<div class="bar"><div>{b.year}</div><span><b style="left:{50+min(val,0)*2:.2f}%;'
                   f'width:{abs(val)*2:.2f}%;background:{color}"></b></span><strong>{d(b.gain)}</strong></div>')
        panels.append(body+"<small>200 組配對差中位數，單位為百分點，超過 ±24.5 的長條截斷。2012–16 與 2017–26 為兩個獨立帳戶，2026 年只到 12 月 18 日。</small>")
    return picker("chart",[name(k) for k in keys],panels)


def intro(f):
    L,B=f["layer"],f["b"]
    return f"""# 三十一輪總整理：哪些規則經得起跨期檢驗？

強哥選股研究・第三十二輪　｜　2026-12-22　｜　電子九業與 0050，快照至 2026-12-18

**正式 E2 從第十一輪後沒有改過：AI 硬體週線突破，加上雙破季線清倉與 15% 移動停利。** 第二十二輪確立三層排序後，第二十三到三十一輪測過的規則沒有一個通過全部門檻。把第二十二到三十一輪共 {n(f['rules'])} 個規則放在一起看，在 2017–26 年領先的規則，到 2012–16 年只有 {f['lead_old']:.1f}% 仍然領先，比沒領先的規則（{f['lag_old']:.1f}%）還低。唯一在三個時期、各種搭配下都領先的是「獲利三成後放寬停利」，幅度不大，且最大回檔略深。各候選的好處大多集中在 2017、2020、2026 這幾個趨勢大年，需要前瞻資料來驗證。

## 一、三十一輪做了什麼

{rounds_table()}

現在的研究基準是「電子九業 Q 合格突破＋三層排序＋15% 移動停利＋雙破季線」，2017–26 年十檔帳戶年化 {pct(L.cagr)}、最大回檔 {pct(L.mdd)}；同期 0050 含息 {pct(B.at[s.FULL,'cagr'])}、{pct(B.at[s.FULL,'mdd'])}。不過 2024–26 年基準只有 {pct(f['layer_new'])}，落後 0050 的 {pct(B.at['2024-26','cagr'])}。

## 二、在一段期間勝出，換一段期間還勝出嗎？

把第二十二到三十一輪 {n(f['rules'])} 個規則（含 {n(f['posthoc'])} 個事後補測）各時期的配對年化差放在一起。三層排序在這十輪的 200 組結果逐組相同，可以直接比較。

{persistence_table(f)}

- 同一個連續帳戶內，2017–23 年領先的規則，2024–26 年有 {f['mid_new']:.1f}% 仍領先，比未領先者高，延續性中等（相關 {f['rho_mid']:.2f}）。
- 換到獨立的 2012–16 年，相關只剩 {f['rho_old']:.2f}。2017–26 年領先的 {n(f['lead'])} 個規則中，只有 {f['lead_old']:.1f}% 在 2012–16 年也領先。依事前判準，**單一時期的勝出不易延續**。
- 2017–26 年前十名全是第二十七輪「獲利後放寬停利」家族，主要靠 2024–26 年：

{top_table()}

三個時期都領先的規則只有 {n(f['all3'])} 個，也全部是這個家族，而且多數是「獲利三成後」的版本：

{all3_table()}

"""


def middle(f):
    r=f["best_row"]
    return f"""
## 三、把候選放在同一個帳戶

出場（15%、一成後放寬、三成後放寬、一次判斷）× 排序（三層、同層爆量排後）× 大盤（不加、恐慌底倉 120 日），共 16 個帳戶。每個單一元件都逐組重現原輪結果。差額相對三層排序。

{combo_table()}

- 最高的是「{name(f['best'])}」：2017–26 年化 {pct(r.cagr)}、最大回檔 {pct(r.mdd)}，但 2012–16 年少 {-f['best_old']:.2f} 點，好處主要在 2024–26 年（{sg(f['best_new'])}）。
- 最接近全部過關的是{'、'.join('「'+name(v)+'」' for v in f['close'])}：三個時期、壓力測試與截至 2025 年底都領先，只差最大回檔略深。

其他因子固定時，各因子的平均配對差（括號為最小至最大）：

{effect_table()}

- **三成後放寬**是唯一在三個時期、每種搭配都為正的因子，2012–16 年 {sg(f['w30_min'])} 至 {sg(f['w30_max'])}。
- 一次判斷、一成後放寬、爆量排後與恐慌底倉，好處都集中在 2024–26 年，2012–16 年多半落後。

和 0050 含息比較（年化／最大回檔）：

{bench_table(f)}

## 四、好處集中在哪幾年

"""


def ending(f):
    return f"""
## 五、前瞻追蹤清單

目前每晚的前瞻追蹤仍是第十一輪的 AI 名單 E2（雙破季線、15% 移動停利）加上底部觀察名單。第二十輪後的研究基準與所有候選都還沒有前瞻紀錄。建議補記下列項目（另見[清單檔](lin_round32/forward_checklist.md)）：

{checklist_table()}

## 結論與下一步

- **正式 E2 不變。** 三十一輪下來，通過檢驗並寫進正式規則的只有雙破季線清倉與 15% 移動停利；外資連買優先與三層排序通過帳戶門檻，但只作為研究基準。
- 歷史回測已經用到極限。同一段行情反覆測了上百個規則，在 2017–26 年勝出的，到 2012–16 年延續的比例反而比較低；看起來最好的組合，好處也集中在少數趨勢大年。
- 最值得前瞻追蹤的是「三成後放寬停利」：三個時期都領先、搭配任何因子都成立，代價是最大回檔略深。其次是一次判斷與同層爆量排後，它們在 2024–26 年很強，但需要新資料證明不是只靠這段 AI 多頭。
- 下一步建議把第五節的清單實作進每晚的前瞻追蹤，讓之後每週的真實訊號來驗證。這需要修改桌面主 checkout 的 research_lin_forward.py 與 nightly 工作，動手前會先跟你確認。

## 解讀範圍

- 總覽表依各輪報告開頭的結論整理，細節以各輪報告為準。跨期分析只含第二十二至三十一輪的原口徑十檔帳戶；同名規則只取第一次出現，以一次判斷為基礎的規則相對一次判斷。
- 組合帳戶的元件都是看過歷史結果後挑出的，屬於樣本內結果，不代表未來報酬。200 組排序共享同一市場路徑，不是獨立樣本；多項比較未做多重檢定校正。
- 研究資料只含目前仍掛牌的股票，有存續偏差；成本為每邊滑價 0.1%、來回稅費 0.6%。

## 資料與重現

[事前設計](lin_round32/design.md) · [前瞻清單](lin_round32/forward_checklist.md) · [各規則跨期差](lin_round32/rule_gains.csv) · [延續統計](lin_round32/persistence.csv) · [前十名](lin_round32/top10.csv) · [三層排序核對](lin_round32/layer_check.csv) · [0050 基準](lin_round32/bench_0050.csv)

[組合帳戶](lin_round32/accounts.csv) · [逐組帳戶](lin_round32/seeds.csv) · [門檻](lin_round32/verdict.csv) · [因子效果](lin_round32/effects.csv) · [年度](lin_round32/annual.csv) · [逐組年度](lin_round32/annual_seeds.csv)

從 backend 目錄使用第二十二至三十一輪的輸出與快取依序執行。

    python -X utf8 research_lin_round32.py
    python -X utf8 research_lin_round32_sim.py
    python -X utf8 research_lin_round32_results.py
    python -X utf8 research_lin_round32_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round32.py"
"""


def checklist_file():
    text="# 強哥研究前瞻追蹤清單（第三十二輪）\n\n2026-12-22。依[第三十二輪報告](../lin_round32_20261222.md)整理，尚未實作。\n\n"+checklist_table()
    text+="\n\n- 所有項目都在訊號日收盤後、隔日開盤前登錄，沿用現行前瞻追蹤的 genuine 判定與 append-only 規則。\n"
    text+="- 模擬帳戶沿用研究成本：每邊滑價 0.1%、來回稅費 0.6%；股票一格為前日權益除以十。\n"
    text+="- 檢討時只比較同一段前瞻期間的配對差，不再用歷史回測改門檻。\n"
    (s.OUT/"forward_checklist.md").write_text(text,encoding="utf8")


def render():
    f=facts()
    head=intro(f)
    mid=middle(f)
    chart_ui,css=chart()
    end=ending(f)
    body=MD.render(head+mid)+chart_ui+MD.render(end)
    text=head+mid+annual_table()+"\n"+end
    REPORT.with_suffix(".md").write_text(text,encoding="utf8")
    checklist_file()
    body=body.replace("<table>",'<div class="scroll"><table>').replace("</table>","</table></div>")
    style=STYLE+css+"""
    .bar{grid-template-columns:56px 1fr 65px}
    .bar span{background:linear-gradient(90deg,transparent 49.85%,#637d7a 49.85%,#637d7a 50.15%,transparent 50.15%)}
    aside{margin:22px 0}small{color:#47645f}
    @media(max-width:540px){main{padding:14px 4%}.bar{grid-template-columns:46px 1fr 55px;gap:6px;font-size:13px}aside{padding:9px}}
    """
    html=('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
          '<meta name="viewport" content="width=device-width,initial-scale=1">'
          '<title>強哥研究 32｜三十一輪總整理</title><style>'+style+
          '</style></head><body><main>'+body+'</main></body></html>')
    REPORT.with_suffix(".html").write_text(html,encoding="utf8")


if __name__=="__main__":
    render()
