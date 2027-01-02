"""Round 28 offline HTML and Markdown."""
import pandas as pd
from research_lin_round21_html import MD,STYLE,picker,table
from research_lin_round24_html import fmt
import research_lin_round28 as s
from research_lin_round28_results import read
from research_lin_round28_sim import CUTOFF

REPORT=s.OUT.parent/"lin_round28_20261222"
NAMES=dict(Layer="原 15% 不變",Wide10="一成全部放寬",Once="一次判斷（對照）",Monthly="每月依營收重設",
           Sticky="失格收緊不放回",Restore="合格才放寬",Neutral="失格回 15%",Exit="失格即賣",
           Exit2="連兩月失格即賣",Slow="年增減速收緊",Down="連兩月月減收緊",Peak="低於前高八成收緊",
           Foreign="外資轉賣收緊",Margin="融資暴增收緊",Joint="雙警示收緊",Fail2="連兩月失格收緊",
           JointExit="雙警示即賣")
RULE_TEXT=dict(Once="不再改變。首次淨賺一成時已依營收決定：合格 20%、失格 10%、未知維持 15%",
               Monthly="合格改 20%，失格改 10%",Sticky="失格改 10%，之後不再放寬",
               Restore="合格改 20%，失格不動",Neutral="合格改 20%，失格改 15%",
               Exit="失格就在下一個可賣日開盤賣出",Exit2="連續兩個月失格就賣出",
               Slow="單月年增率比前月少 20 個百分點以上，改 10%",Down="營收連兩個月月減，改 10%",
               Peak="營收不到前 12 個月最高的八成，改 10%",
               Foreign="更新日前五個交易日外資合計賣超，再前五日買超或持平，改 10%",
               Margin="融資餘額比 20 個交易日前多兩成以上，同期股價未漲，改 10%",
               Joint="業績警示（失格、減速、連降、低於前高任一）與籌碼警示（外資轉賣、融資暴增任一）同時成立，改 10%",
               Fail2="連續兩個月失格，改 10%",JointExit="同上雙警示成立就賣出")
FLAGS=dict(Fail="營收失格",Slow="年增率減速",Down="連兩月月減",Peak="低於前高八成",Foreign="外資轉賣",
           Margin="融資暴增",Joint="業績＋籌碼雙警示",Fail2="連兩月失格")
STATE=dict(warn="警示方向穩定 ✓",mixed="不一致",reverse="反向",small="樣本少")
CHECKS=dict(gain="全期未領先",beat="勝出不足 75%",risk="回檔惡化",periods="分期落後",opening="開盤壓測落後",
            exclude5="剔除五檔落後",slots5="五檔落後",slots20="二十檔落後",delay21="延到 21 日落後",
            delay1="延到次月落後",through2025="截至 2025 落後")
SEG=lambda x:x.replace("-","–")
SCENARIOS=[("2017–26",("regular",10,s.FULL)),*[(SEG(p),("regular",10,p)) for p in s.PERIODS],
           ("截至 2025",("regular",10,CUTOFF[0])),("開盤壓測",("opening",10,s.FULL)),("剔除五檔",("exclude5",10,s.FULL)),
           ("五檔帳戶",("regular",5,s.FULL)),("二十檔帳戶",("regular",20,s.FULL)),
           ("延到 21 日",("delay21",10,s.FULL)),("延到次月 1 日",("delay1",10,s.FULL))]
OUTCOME=dict(loss="最後虧損",small="賺 0–50%",half="賺 50–100%",double="翻倍以上")


def d(x):
    return fmt(x,True)


def n(x):
    return f"{int(x):,}"


def sg(x):
    return f"{x:+.2f}".replace("-","−")


def pick(mode="regular",slots=10,seg=s.FULL):
    a=read("accounts")
    return a[(a["mode"]==mode)&(a.slots==slots)&(a.segment==seg)].set_index("variant")


def contrasts(sample="dedup",seg=s.ALL,source="contrasts"):
    c=read(source)
    if "sample" in c:
        c=c[c["sample"]==sample]
    return c[c.segment==seg].set_index("test")


def facts():
    m=pick()
    new=m.loc[list(s.NEW)]
    best,worst=new.gain.idxmax(),new.gain.idxmin()
    e=read("event_rates")
    base=e[(e["sample"]=="dedup")&(e.segment==s.ALL)].set_index("group")
    c=contrasts()
    w=contrasts(source="width20")
    years=read("annual")
    year=years[(years.key==s.FULL)].set_index(["variant","year"])
    t=read("trades").set_index(["key","variant"])
    o=read("outcomes").set_index("outcome")
    ov=read("overlap").set_index(["variant","group"])
    seg=lambda v,p:pick(seg=p).at[v,"gain"]
    return dict(once=m.at["Once","cagr"],once_mdd=m.at["Once","mdd"],layer=m.at["Layer","cagr"],
                best=NAMES[best],best_gain=new.at[best,"gain"],best_beat=new.at[best,"beat"],
                worst=NAMES[worst],worst_gain=-new.at[worst,"gain"],lost=int((new.gain<0).sum()),
                n=base.at["all","n"],stocks=base.at["all","stocks"],loss=base.at["all","loss"],
                mean60=base.at["all","mean60"],median60=base.at["all","median60"],big=base.at["all","big"],
                w10=base.at["width10","n"],w10_loss=base.at["width10","loss"],w20_loss=base.at["width20","loss"],
                slow_diff=c.at["Slow","diff"],slow_same=c.at["Slow","same"],slow_mean=-c.at["Slow","mean60"],
                slow_big=c.at["Slow","big"],fail_yes=c.at["Fail","loss_yes"],fail_no=c.at["Fail","loss_no"],
                fail_big_yes=c.at["Fail","big_yes"],fail_big_no=c.at["Fail","big_no"],
                fw_yes=w.at["Fail","loss_yes"],fw_no=w.at["Fail","loss_no"],
                fw_mid=contrasts(seg="2017-23",source="width20").at["Fail","diff"],
                margin=c.at["Margin","n"],
                slow_full=-m.at["Slow","gain"],slow_old=seg("Slow","2012-16"),slow_mid=seg("Slow","2017-23"),
                slow_new=-seg("Slow","2024-26"),slow_2025=seg("Slow",CUTOFF[0]),
                slow_risk=pick(seg=CUTOFF[0]).at["Slow","risk"],slow_2026=-year.at[("Slow",2026),"gain"],
                monthly_old=seg("Monthly","2012-16"),exit_old=seg("Exit","2012-16"),
                tc=t.at[(s.FULL,"Slow"),"changed"],tb=t.at[(s.FULL,"Slow"),"better"],tw=t.at[(s.FULL,"Slow"),"worse"],
                t50=t.at[(s.FULL,"Slow"),"cut50"],t100=t.at[(s.FULL,"Slow"),"cut100"],
                td=-t.at[(s.FULL,"Slow"),"delta"],down_td=-t.at[(s.FULL,"Down"),"delta"],
                down_new=ov.at[("Down","new"),"entries"],down_new_avg=ov.at[("Down","new"),"altavg"],
                down_lost=ov.at[("Down","lost"),"entries"],down_lost_avg=ov.at[("Down","lost"),"baseavg"],dbl=o.at["double","n"],lossn=o.at["loss","n"],
                dbl_slow=o.at["double","Slow"],loss_slow=o.at["loss","Slow"],
                dbl_for=o.at["double","Foreign"],loss_for=o.at["loss","Foreign"])


def rules():
    rows=[[NAMES[v],RULE_TEXT[v]] for v in ("Once",*s.NEW)]
    return table(["規則","之後每次有新營收月份時"],rows).replace("---: |",":--- |")


def events(sample="dedup",seg=s.ALL,source="contrasts"):
    c=contrasts(sample,seg,source)
    status=read("direction").set_index("test").direction
    rows=[]
    for f,label in FLAGS.items():
        x=c.loc[f]
        if x.n==0:
            rows.append([label,f"0 / {n(x.control)}",*["—"]*7])
            continue
        rows.append([label,f"{n(x.n)} / {n(x.control)}",fmt(x.loss_yes),fmt(x.loss_no),d(x["diff"]),
                     d(x.same),d(x.mean60),d(x.big),
                     STATE[status[f]] if (sample,seg,source)==("dedup",s.ALL,"contrasts") else "—"])
    return table(["警示","警示 / 無警示","警示組跌一成","無警示組","差","同月差","60 日均值差","漲逾三成率差","判定"],rows)


def accounts(mode="regular",slots=10,seg=s.FULL):
    m=pick(mode,slots,seg)
    ver=read("verdict").set_index("variant")
    main=(mode,slots,seg)==("regular",10,s.FULL)
    rows=[]
    for v in s.RULES:
        x=m.loc[v]
        tail=[]
        if main:
            tail=["基準" if v=="Once" else "前輪對照" if v in s.REFS else
                  f"{len(ver.at[v,'failed'].split('|'))} / 11 項未過"]
        rows.append([NAMES[v],fmt(x.cagr),fmt(x.mdd),*(["—"]*3 if v=="Once" else [d(x.gain),f"{x.beat:.1f}%",d(x.risk)]),
                     d(x.gainLayer) if v!="Layer" else "—",*tail])
    head=["方案","年化","最大回檔","對一次判斷","勝出","回檔改善","對原 15%"]
    return table(head+(["門檻"] if main else []),rows)


def stress():
    rows=[]
    for v in s.NEW:
        rows.append([NAMES[v],*[d(pick(*case).at[v,"gain"]) for _,case in SCENARIOS]])
    return table(["相對一次判斷",*[label for label,_ in SCENARIOS]],rows)


def mechanism():
    t=read("trades")
    rows=[]
    for x in t[t.key==s.FULL].itertuples():
        rows.append([NAMES[x.variant],n(x.changed),n(x.earlier),f"{n(x.better)} / {n(x.worse)}",d(x.delta),
                     n(x.cut50),n(x.cut100),n(x.spared)])
    return table(["2017–26 逐筆","改變出場","較早出場","變好 / 變差","每筆平均差","砍到五成股","其中翻倍","救回虧損"],rows)


def outcomes():
    o=read("outcomes")
    keys=["Slow","Foreign","Peak","Fail","Down","Joint"]
    rows=[[OUTCOME[x.outcome],n(x.n),fmt(x.final),*[fmt(getattr(x,k)) for k in keys]] for x in o.itertuples()]
    return table(["一次判斷最後結果","筆數","平均報酬",*[FLAGS[k] for k in keys]],rows)


def annual_table():
    a=read("annual")
    keys=["Monthly","Exit","Slow","Down","Foreign","Wide10"]
    q=a.pivot(index="year",columns="variant",values="gain")
    return table(["年度",*[NAMES[k] for k in keys]],[[int(y),*[d(r[k]) for k in keys]] for y,r in q.iterrows()])


def chart():
    a=read("annual")
    panels=[]
    keys=("Monthly","Exit","Slow","Down","Foreign")
    for v in keys:
        body="<h3>"+NAMES[v]+"｜每年報酬相對一次判斷</h3>"
        for b in a[a.variant==v].itertuples():
            val=max(min(b.gain,24.5),-24.5)
            color="#047265" if b.gain>0 else "#b04b30"
            body+=(f'<div class="bar"><div>{b.year}</div><span><b style="left:{50+min(val,0)*2:.2f}%;'
                   f'width:{abs(val)*2:.2f}%;background:{color}"></b></span><strong>{d(b.gain)}</strong></div>')
        panels.append(body+"<small>200 組配對差中位數，單位為百分點，中線為零，右側代表新規則較好。"
                      "2012–16 與 2017–26 為兩個獨立帳戶，2026 年只到 12 月 18 日。</small>")
    return picker("chart",[NAMES[k] for k in keys],panels)


def intro(f):
    return f"""# 獲利一成後，逐月追蹤營收能提早下車嗎？

強哥選股研究・第二十八輪　｜　2026-12-22　｜　電子九業，快照至 2026-12-18

**維持「首次獲利一成時判斷一次營收」，不改成逐月重判。** [事前設定](lin_round28/design.md)的十四種逐月規則都沒通過門檻。2017–26 十檔帳戶中，表現最好的「{f['best']}」只比一次判斷多 {f['best_gain']:.2f} 點，200 組中僅 {f['best_beat']:.1f}% 勝出，等同雜訊。「{f['worst']}」最差，少 {f['worst_gain']:.2f} 點。營收轉弱或籌碼轉壞的警示，在最後翻倍和最後虧損的股票身上出現得差不多一樣頻繁，提早收緊會一起砍掉大贏家。

## 一、這輪測什麼？

[第二十七輪](lin_round27_20261222.html)事後補測發現：股票首次收盤淨賺一成時，若最新營收仍合格，就把移動停利放寬為最高收盤回落 20%；不合格則收緊為 10%。這樣做，十檔帳戶 2017–26 年化 {f['once']:.2f}%，比原本固定 15% 的 {f['layer']:.2f}% 多出不少。這輪把它稱為「一次判斷」，當作對照組。

這輪要問的是：之後每個月新營收公布時，如果營收轉弱、外資轉賣或融資暴增，能不能提早認出主升段結束？反過來，營收重新合格時，是否應該再放寬？

「合格」沿用前輪定義：單月營收年增為正，且近三月合計年增至少 20%。不合格以下稱為「失格」。各規則在首次淨賺一成時都和一次判斷相同，差別只在之後的新營收月份。

{rules()}

- **營收時點**：月營收依法須在次月 10 日前公布，但兩份歷史快照的可得日全填 10 日，無法還原各公司實際公告日。主測沿用前輪做法，每月 16 日起才使用前一個月的營收。延遲測試把達標後的更新日延到 21 日起，或再下個月 1 日起。例如 1 月營收分別在 2 月 16 日、2 月 21 日、3 月 1 日起使用。
- **執行方式**：只在新月份切換後的第一個交易日收盤更新。若當天收盤就觸發，在下一個可賣日開盤賣出。已排定的賣單不會取消；同一天先換新的回落幅度，再判斷是否觸發。最高收盤基準、20% 硬停損和大盤雙破季線退出都不變。
- **籌碼資料**：外資和融資只用更新日之前的資料。

## 二、新營收公布後，亮警示的股票比較容易跌嗎？

每筆交易首次淨賺一成後，取之後第一個新營收月份當作一個事件。同一檔股票、同一個營收月份只留最早的那次原始突破，並要求更新後有完整 60 個交易日，共 {n(f['n'])} 筆、{n(f['stocks'])} 檔。報酬從更新後下一個可賣日開盤起算，之後沿用一次判斷的停利直到出場，出場後持有現金。

整體來看，{f['loss']:.2f}% 的事件在第 20 個交易日時已比起點跌了一成以上。60 日平均報酬 {sg(f['mean60'])}%，但中位數 {sg(f['median60'])}%；{f['big']:.2f}% 漲逾三成。這仍是少數大漲撐起平均的分布。

"""


def event_note(f):
    return f"""
- 判定標準：三個時期警示組與無警示組各至少 20 筆、同月比較至少 20 個月，且三期、全期與同月的「跌一成率差」都為正，才算警示方向穩定。差與同月差為警示組減無警示組的百分點。
- 只有**年增率減速**通過方向檢查，全期跌一成的比率多 {f['slow_diff']:.2f} 點，同月比較多 {f['slow_same']:.2f} 點。但它 60 日平均報酬只低 {f['slow_mean']:.2f} 點，漲逾三成的比率反而高 {f['slow_big']:.2f} 點。減速股之後仍常大漲。
- **營收失格**的短期跌一成比率反而較低，{f['fail_yes']:.2f}% 對 {f['fail_no']:.2f}%。這有一部分是比較基礎不同：首次達標時就失格的 {n(f['w10'])} 筆已改用 10% 停利，20 日內較難跌滿一成（{f['w10_loss']:.2f}% 對 20% 組的 {f['w20_loss']:.2f}%）。只看已放寬至 20% 的交易，失格組跌一成率為 {f['fw_yes']:.2f}% 對 {f['fw_no']:.2f}%，2017–23 年差為 {sg(f['fw_mid'])} 點，方向不一致；這是看過結果後的檢查。失格比較明確的影響是之後大漲較少：漲逾三成 {f['fail_big_yes']:.2f}% 對 {f['fail_big_no']:.2f}%。
- 「連兩月失格」在第一次更新時只會出現在首次達標就失格的 10% 組，因此無法和 20% 組公平比較。融資暴增全期只有 {n(f['margin'])} 筆。

"""


def account_note(f):
    return f"""## 三、放進帳戶：沒有一條規則勝過一次判斷

沿用前輪的三層排序、十檔帳戶和同樣 200 組固定排序，2012–16 為獨立帳戶，2017–26 連續回測。對照組逐序號重現前輪結果。差額先按相同序號相減再取中位數，正值代表新規則較好；勝出指嚴格領先一次判斷的比例。

"""


def account_after(f):
    return f"""
過關條件：2017–26 年化差中位數為正、至少 75% 勝出、回檔不惡化、三個時期都不落後、開盤壓測領先。另需剔除五檔贏家、五檔與二十檔帳戶、兩種延後時點、截至 2025 年底都不落後，才算穩健。十四種規則中 {f['lost']} 種全期落後，沒有一種通過主要門檻。

{stress()}

- **{f['best']}**是唯一全期中位數為正的規則（{sg(f['best_gain'])} 點），但只有 {f['best_beat']:.1f}% 勝出，2024–26 年、二十檔帳戶和兩種延後時點都落後。
- **年增減速收緊**在 2012–16、2017–23 年分別領先 {f['slow_old']:.2f}、{f['slow_mid']:.2f} 點，截至 2025 年底仍領先 {f['slow_2025']:.2f} 點，回檔改善 {f['slow_risk']:.2f} 點。但 2026 年單年報酬落後 {f['slow_2026']:.2f} 點，2024–26 年落後 {f['slow_new']:.2f} 點，全期轉為落後 {f['slow_full']:.2f} 點，開盤壓測與延後時點也都落後。這是看過結果的觀察，依事前規定不改門檻，也不列為新候選。
- 大多數收緊規則在 2012–16 年較好，例如每月重設 {sg(f['monthly_old'])}、失格即賣 {sg(f['exit_old'])} 點；2017–26 年則較差。遇到 2024–26 年這種主升段時，越早收緊越吃虧。

## 四、為什麼收緊反而吃虧？

下表比較每筆交易本身的出場改變，不含帳戶因提早出場而改買其他股票的影響。「砍到五成股」指一次判斷原本賺五成以上、新規則賺得較少的交易。

{mechanism()}

以年增減速收緊為例，2017–26 年改變了 {n(f['tc'])} 筆交易的出場，其中 {n(f['tb'])} 筆變好、{n(f['tw'])} 筆變差。但變差的交易包括 {n(f['t50'])} 筆原本可賺五成以上的股票，其中 {n(f['t100'])} 筆原本會翻倍。被改變的交易平均每筆反而少賺 {f['td']:.2f} 點。收緊停利讓多數被改變的交易少虧一點，但被砍到的大贏家損失更大，把這些改善全部抵銷。

帳戶結果通常比逐筆溫和，因為提早出場的資金可以改買其他突破股。例如連兩月月減收緊逐筆平均少 {f['down_td']:.2f} 點，但每組帳戶平均多買到 {f['down_new']:.2f} 筆一次判斷沒買的交易，平均淨賺 {f['down_new_avg']:.2f}%；同時少買 {f['down_lost']:.2f} 筆，平均淨賺 {f['down_lost_avg']:.2f}%。全期帳戶因此與一次判斷大致持平。

事後按每筆交易最後結果分組，看第一次新營收公布時各警示亮起的比例：

{outcomes()}

最後翻倍的 {n(f['dbl'])} 筆中，有 {f['dbl_slow']:.1f}% 在第一次更新時出現年增率減速；最後虧損的 {n(f['lossn'])} 筆則是 {f['loss_slow']:.1f}%。外資轉賣在翻倍股中反而更常見，為 {f['dbl_for']:.1f}% 對 {f['loss_for']:.1f}%。在第一次更新時，這些警示無法區分大贏家和失敗者。

## 五、每年相對一次判斷

"""


CLOSING="""
## 六、各情境的完整帳戶

各情境都列出全部 17 種方案。對原 15% 欄為相對前輪原三層的配對差。截至 2025 取自 2017–26 連續帳戶，只算到 2025 年底的權益，不使用之後的價格。

"""


def ending(f):
    return f"""
## 結論與下一步

- **正式 E2 不變**。前瞻追蹤沿用第二十七輪建議，同時記錄原 15%、一成全部放寬和一次判斷三種停利，不必再加記逐月重判。
- 股票淨賺一成、營收也通過檢查之後，月營收的起伏或外資進出，對出場時機沒有可用的增量資訊。唯一方向穩定的年增率減速，用來收緊停利仍輸一次判斷。移動停利本身已在處理轉弱，額外收緊在 2017–26 年多半提早砍掉主升段。
- 一次判斷本身是第二十七輪看過結果後挑出的方案。本輪各規則和它共用首次達標時的判斷，比較的是之後逐月更新的增量效果，但一次判斷 {f['once']:.2f}% 的年化仍可能高估。

**第二十九輪建議：大盤恐慌與融資去槓桿。** 直播索引中強哥最常提的大盤擇時規則還沒測：恐慌殺盤（大量跌停、連跌多日）後的報復性反彈、融資大幅去槓桿才落底，以及恐慌日先用兩成資金建底倉。可檢驗這些訊號能否改善目前的雙破季線退出與重新進場時點。

## 解讀範圍

- 研究依[既有直播索引](lin_round13/rules_catalog.md)中營收創高、融資暴增等說法延伸，未重新分析新影片。門檻與規則組合為研究設定，不代表強哥的原始操作，也沒有變更正式 E2。
- 歷史快照至 2026-12-18，所有研究重複使用相同行情，存在分類、存續與事後選擇偏差。200 組排序共享同一市場路徑，不能當作獨立樣本或未來勝率。十四種規則與多項壓力測試未做多重檢定校正。
- 月營收可得日按每月 16 日起推定，實際公告多半更早；本輪只測了更晚的時點。融資餘額可能調帳，參見[證交所融資融券說明](https://www.twse.com.tw/zh/trading/margin/mi-margn.html)。
- 事件報酬以下一可賣日開盤為起點，含雙邊各 0.1% 滑價但不重收 0.6% 稅費；第 20 日前已出場者以賣價計。帳戶單邊滑價 0.1%、來回稅費 0.6%。開盤壓測只用開盤與昨收，漲幅達 9% 不買、跌幅達 9% 不賣。剔除[第二十一輪五檔贏家](lin_round21/excluded.csv)後重跑帳戶。

## 資料與重現

[事前設計](lin_round28/design.md) · [首次更新事件](lin_round28/updates.csv) · [事件分布](lin_round28/event_rates.csv) · [警示比較](lin_round28/contrasts.csv) · [方向判定](lin_round28/direction.csv) · [帳戶](lin_round28/accounts.csv) · [逐組帳戶](lin_round28/seeds.csv) · [門檻](lin_round28/verdict.csv)

[年度](lin_round28/annual.csv) · [逐組年度](lin_round28/annual_seeds.csv) · [逐筆改變](lin_round28/trades.csv) · [成交差異](lin_round28/overlap.csv) · [20% 組事後檢查](lin_round28/width20.csv) · [依最後結果分組](lin_round28/outcomes.csv)

從 backend 目錄使用第二十七輪快取依序執行。事件檔的 future20、future60、mark 為百分比，yoy 與 growth 為年增百分比，警示欄 1 為成立、0 為不成立、空白為未知。

    python -X utf8 research_lin_round28.py
    python -X utf8 research_lin_round28_sim.py
    python -X utf8 research_lin_round28_results.py
    python -X utf8 research_lin_round28_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round28.py"
"""


def render():
    f=facts()
    head=intro(f)+events()+"\n"+event_note(f)
    labels=["2012–16","2017–23","2024–26","未去重","同股 60 日不重複","僅 20% 停利（事後）"]
    cards=[events(seg=p) for p in s.PERIODS]+[events("all"),events("spaced"),events(source="width20")]
    cards=["### "+t+"\n\n"+c for t,c in zip(labels,cards)]
    ui,css=picker("events",labels,[MD.render(c) for c in cards])
    mid=account_note(f)+accounts()+"\n"+account_after(f)
    chart_ui,chart_css=chart()
    css+=chart_css
    scenario_cards=["### "+t+"\n\n"+accounts(*case) for t,case in SCENARIOS]
    scen_ui,scen_css=picker("scenarios",[t for t,_ in SCENARIOS],[MD.render(c) for c in scenario_cards])
    css+=scen_css
    end=ending(f)
    body=(MD.render(head)+"<p>其他時期與口徑：</p>"+ui+MD.render(mid)+chart_ui+MD.render(CLOSING)+scen_ui+MD.render(end))
    text=(head+"\n".join(cards)+"\n\n"+mid+annual_table()+"\n"+CLOSING+"\n\n".join(scenario_cards)+"\n"+end)
    REPORT.with_suffix(".md").write_text(text,encoding="utf8")
    body=body.replace("<table>",'<div class="scroll"><table>').replace("</table>","</table></div>")
    style=STYLE+css+"""
    .bar{grid-template-columns:56px 1fr 65px}
    .bar span{background:linear-gradient(90deg,transparent 49.85%,#637d7a 49.85%,#637d7a 50.15%,transparent 50.15%)}
    aside{margin:22px 0}small{color:#47645f}
    @media(max-width:540px){main{padding:14px 4%}.bar{grid-template-columns:46px 1fr 55px;gap:6px;font-size:13px}aside{padding:9px}}
    """
    html=('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
          '<meta name="viewport" content="width=device-width,initial-scale=1">'
          '<title>強哥研究 28｜逐月營收追蹤與提早出場</title><style>'+style+
          '</style></head><body><main>'+body+'</main></body></html>')
    REPORT.with_suffix(".html").write_text(html,encoding="utf8")


if __name__=="__main__":
    render()
