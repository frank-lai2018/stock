"""Round 31 offline HTML and Markdown."""
import pandas as pd
from research_lin_round21_html import MD,STYLE,picker,table
from research_lin_round24_html import fmt
import research_lin_round31 as s
from research_lin_round28_sim import CUTOFF
from research_lin_round31_sim import RULES,BASE

REPORT=s.OUT.parent/"lin_round31_20261222"
NAMES=dict(Layer="原帳戶",AddR3B="加入一紅吃三黑進場",ExitBear="持股空方型態就賣",ExitBear10="獲利一成後空方型態才賣",
           MarketBear="0050 空方型態全部出場",Once="一次判斷（原規則）",OnceAddR3B="一次判斷＋一紅吃三黑進場",
           OnceExitBear="一次判斷＋空方型態就賣",OnceExitBear10="一次判斷＋獲利一成後空方才賣",
           OnceMarketBear="一次判斷＋0050 空方全出")
PAT=dict(R3B="一紅吃三黑",R3B_ctl="連三黑但沒被吃（對照）",ISL="低檔島狀反轉",ISL_ctl="低檔跳空但非島狀（對照）",
         BEAR="空方型態（兩黑夾一紅）",BEAR_ctl="黑紅黑但沒跌破（對照）")
CHECKS=dict(gain="全期未領先",beat="勝出不足 75%",risk="回檔惡化",periods="分期落後",opening="開盤壓測落後",
            exclude5="剔除五檔落後",slots5="五檔落後",slots20="二十檔落後",through2025="截至 2025 落後",
            once="一次判斷帳戶落後")
GROUP=dict(revenue_ok="營收合格",revenue_fail="營收不合格",down20="距 60 日高點跌逾兩成（事後）",
           not_down20="其餘（事後）")
SEG=lambda x:x.replace("-","–")
SCENARIOS=[("2017–26",("regular",10,s.FULL)),*[(SEG(p),("regular",10,p)) for p in s.PERIODS],
           ("截至 2025",("regular",10,CUTOFF[0])),("開盤壓測",("opening",10,s.FULL)),("剔除五檔",("exclude5",10,s.FULL)),
           ("五檔帳戶",("regular",5,s.FULL)),("二十檔帳戶",("regular",20,s.FULL))]


def d(x):
    return fmt(x,True)


def sg(x):
    return f"{x:+.2f}".replace("-","−")


def n(x):
    return f"{int(x):,}"


def read(name,**kw):
    return s.read(name,**kw)


def pick(mode="regular",slots=10,seg=s.FULL):
    a=read("accounts")
    return a[(a["mode"]==mode)&(a.slots==slots)&(a.segment==seg)].set_index("variant")


def facts():
    e=read("event_summary").set_index(["pattern","segment"])
    m=pick()
    seg=lambda v,p:pick(seg=p).at[v,"gain"]
    me=read("market_events",parse_dates=["day"])
    inp=pd.read_pickle(s.CACHE/f"inputs_{s.FULL}_regular.pkl")
    dates,t0,t,*_=pd.read_pickle(s.s28.CACHE/f"{s.FULL}_regular_16.pkl")
    br=read("r3b_breakdown").set_index(["group","segment"])
    r3=me[me.pattern=="R3B"].iloc[0]
    sd=read("signal_day").set_index("pattern")
    return dict(day_up=sd.at["R3B","mean"],day_ctl=sd.at["R3B_ctl","mean"],crash=sd.at["ISL_crash_years","events"],
                crash_share=sd.at["ISL_crash_years","mean"],r3b=[e.at[("R3B",p),"x20"] for p in s.PERIODS],r3b_n=e.at[("R3B",s.ALL),"events"],
                r3b_ctl=[e.at[("R3B_ctl",p),"x20"] for p in s.PERIODS],r3b_up=e.at[("R3B",s.ALL),"up20"],
                r3b_60=e.at[("R3B",s.ALL),"x60"],
                isl=[e.at[("ISL",p),"x20"] for p in s.PERIODS],isl_n=e.at[("ISL",s.ALL),"events"],
                bear=[e.at[("BEAR",p),"x20"] for p in s.PERIODS],bear_n=e.at[("BEAR",s.ALL),"events"],
                bear_all=e.at[("BEAR",s.ALL),"x20"],
                m_bear=me[me.pattern=="BEAR"].groupby("segment").excess20.mean().reindex(list(s.PERIODS)).tolist(),
                m_bear_n=int((me.pattern=="BEAR").sum()),m_bear_days=int(me[me.pattern=="BEAR"].signals.iat[0]),
                m_isl=me[me.pattern=="ISL"].groupby("segment").excess20.mean().reindex(list(s.PERIODS)).tolist(),
                m_isl_n=int((me.pattern=="ISL").sum()),r3_day=r3.day.strftime("%Y-%m-%d"),r3_x20=r3.excess20,
                rev_ok=[br.at[("revenue_ok",p),"x20"] for p in s.PERIODS],
                deep=[br.at[("down20",p),"x20"] for p in s.PERIODS],deep_n=br.at[("down20",s.ALL),"events"],
                add=m.at["AddR3B","gain"],add_n=m.at["AddR3B","extra"],add_beat=m.at["AddR3B","beat"],
                eb=m.at["ExitBear","gain"],eb_mdd=m.at["ExitBear","mdd"],eb_entries=m.at["ExitBear","entries"],
                eb_exp=m.at["ExitBear","exposure"],layer_entries=m.at["Layer","entries"],layer_exp=m.at["Layer","exposure"],
                layer_mdd=m.at["Layer","mdd"],eb10=m.at["ExitBear10","gain"],eb10_risk=m.at["ExitBear10","risk"],
                eb10_new=seg("ExitBear10","2024-26"),mb=m.at["MarketBear","gain"],mb_new=seg("MarketBear","2024-26"),
                mb_new_beat=pick(seg="2024-26").at["MarketBear","beat"],mb_mid=seg("MarketBear","2017-23"),
                mb_old=seg("MarketBear","2012-16"),
                changed_eb=inp[("Layer","ExitBear")][1],changed_eb10=inp[("Layer","ExitBear10")][1],
                changed_mb=inp[("Layer","MarketBear")][1],trades=len(t))


def event_table(seg=s.ALL):
    e=read("event_summary")
    rows=[]
    for name,label in PAT.items():
        x=e[(e.pattern==name)&(e.segment==seg)].iloc[0]
        rows.append([label,n(x.events),n(x.days),d(x.x5),d(x.x20),d(x.x60),fmt(x.up20)])
    return table(["型態","事件","事件日","5 日超額","20 日超額","60 日超額","事件日 20 日為正"],rows)


def verdict_table():
    v=read("verdict_events")
    rows=[[PAT[r["pattern"]],*[d(r[f"x20_{p}"]) for p in s.PERIODS],*[d(r[f"gap20_{p}"]) for p in s.PERIODS],
           "有效 ✓" if r["works"] else "不成立"] for _,r in v.iterrows()]
    return table(["型態","20 日 2012–16","20 日 2017–23","20 日 2024–26","減對照 2012–16","減對照 2017–23","減對照 2024–26","判定"],rows)


def market_table():
    me=read("market_events",parse_dates=["day"])
    rows=[]
    for name in ("ISL","BEAR","R3B"):
        g=me[me.pattern==name]
        for p in s.PERIODS:
            q=g[g.segment==p]
            rows.append([PAT[name],SEG(p),n(len(q)),d(q.excess20.mean()) if len(q) else "—",
                         d(q.excess60.mean()) if q.excess60.notna().any() else "—"])
    return table(["0050 型態","時期","段數","20 日超額","60 日超額"],rows)


def breakdown_table():
    br=read("r3b_breakdown")
    rows=[]
    for g,label in GROUP.items():
        x=br[br.group==g].set_index("segment")
        rows.append([label,n(x.at[s.ALL,"events"]),*[d(x.at[p,"x20"]) for p in s.PERIODS],d(x.at[s.ALL,"x60"])])
    return table(["一紅吃三黑分組","事件","20 日 2012–16","20 日 2017–23","20 日 2024–26","60 日全部"],rows)


def accounts(mode="regular",slots=10,seg=s.FULL):
    m=pick(mode,slots,seg)
    ver=read("verdict").set_index("variant")
    main=(mode,slots,seg)==("regular",10,s.FULL)
    rows=[]
    for v in RULES:
        x=m.loc[v]
        base=v in ("Layer","Once")
        cells=[NAMES[v],fmt(x.cagr),fmt(x.mdd),*(["—"]*3 if base else [d(x.gain),f"{x.beat:.1f}%",d(x.risk)]),
               f"{x.entries:g}",fmt(x.exposure)]
        if main:
            if v in ver.index:
                fails=[CHECKS[k] for k in ver.at[v,"failed"].split("|") if k]
                cells.append("、".join(fails[:2])+("等" if len(fails)>2 else ""))
            else:
                cells.append("基準" if v=="Layer" else "對照" if v=="Once" else "相對一次判斷")
        rows.append(cells)
    head=["方案","年化","最大回檔","對原規則","勝出","回檔改善","進場筆數","平均投入"]
    return table(head+(["未過原因"] if main else []),rows)


def stress():
    rows=[[NAMES[v],*[d(pick(*case).at[v,"gain"]) for _,case in SCENARIOS],d(pick().at["Once"+v,"gain"])]
          for v in BASE[1:]]
    return table(["相對原帳戶",*[label for label,_ in SCENARIOS],"一次判斷帳戶"],rows)


def annual_table():
    a=read("annual")
    keys=list(BASE[1:])
    q=a.pivot(index="year",columns="variant",values="gain")
    return table(["年度",*[NAMES[k] for k in keys]],[[int(y),*[d(r[k]) for k in keys]] for y,r in q.iterrows()])


def chart():
    a=read("annual")
    panels=[]
    for v in BASE[1:]:
        body="<h3>"+NAMES[v]+"｜每年報酬相對原帳戶</h3>"
        for b in a[a.variant==v].itertuples():
            val=max(min(b.gain,24.5),-24.5)
            color="#047265" if b.gain>0 else "#b04b30"
            body+=(f'<div class="bar"><div>{b.year}</div><span><b style="left:{50+min(val,0)*2:.2f}%;'
                   f'width:{abs(val)*2:.2f}%;background:{color}"></b></span><strong>{d(b.gain)}</strong></div>')
        panels.append(body+"<small>200 組配對差中位數，單位為百分點，中線為零，右側代表新規則較好。"
                      "2012–16 與 2017–26 為兩個獨立帳戶，2026 年只到 12 月 18 日。</small>")
    return picker("chart",[NAMES[k] for k in BASE[1:]],panels)


def intro(f):
    return f"""# 一紅吃三黑、島狀反轉與空方型態，K 線反轉訊號有用嗎？

強哥選股研究・第三十一輪　｜　2026-12-22　｜　電子九業與 0050，快照至 2026-12-18

**不採用。** 強哥常用三種 K 線判斷轉折：一紅吃三黑（王者歸來）、低檔島狀反轉（底部浮現）、兩黑夾一紅（空方型態）。按[事前設計](lin_round31/design.md)檢驗 2012–26 年電子股與 0050，三種型態都沒有穩定的預測力。一紅吃三黑之後三個時期反而都比同日其他股票差。把它們放進帳戶，四種用法都讓年化少 2.7 到 7.2 點。

## 一、強哥怎麼說，這輪怎麼量

- **一紅吃三黑（王者歸來）**：2026-12-11 用台積電、聯發科說明「一紅吃三黑、王者歸來，然後就噴出」；10-06 也列出大盤 4/1 的一紅吃三黑。
- **低檔島狀反轉**：12-14、12-16 用在大盤，「多頭反攻、底部浮現」。
- **兩黑夾一紅、空頭吞噬**：12-07 用在大盤，稱為空方型態。

本研究的日線定義（收盤後成立）：

- **一紅吃三黑**：前三天都是黑 K、收盤逐日走低；當天紅 K 開在前一天收盤以下，收在三根黑 K 的最高開盤價以上，實體吃掉三根黑 K。對照組是同樣連三黑、當天沒有吃掉的情況。
- **低檔島狀反轉**：先向下跳空，1 到 10 天後再向上跳空，留下的「島」包含 60 日最低價。對照組是同樣剛創 60 日低後向上跳空、但沒有形成島的情況。
- **空方型態**：黑、紅、黑三根，最後一根黑 K 收盤同時跌破第一根黑 K 的收盤與紅 K 的開盤。對照組是黑紅黑但沒有同時跌破。
- 個股用 20 日平均成交金額至少 2,000 萬的電子股；同一股票同一型態 20 個交易日內只算第一次。報酬從次日開盤起算，減去同日全部電子股的平均，得到超額報酬。加權指數只有收盤價，大盤 K 棒改用 0050。

## 二、個股：型態之後的表現

{event_table()}

{verdict_table()}

- **一紅吃三黑**（{n(f['r3b_n'])} 次）之後 20 日超額三期為 {sg(f['r3b'][0])}、{sg(f['r3b'][1])}、{sg(f['r3b'][2])}，三期都比對照組差，只有 {f['r3b_up']:.0f}% 的事件日為正，60 日平均 {sg(f['r3b_60'])}。吃掉三根黑 K 的那根紅 K 當天平均就漲了 {f['day_up']:.2f}%（對照組 {f['day_ctl']:.2f}%），隔天開盤才買，常遇到短線回吐。
- **低檔島狀反轉**（{n(f['isl_n'])} 次）三期為 {sg(f['isl'][0])}、{sg(f['isl'][1])}、{sg(f['isl'][2])}，方向不一致；其中 {n(f['crash'])} 次（{f['crash_share']:.0f}%）發生在 2020、2025、2026 年的全市場崩跌。
- **空方型態**（{n(f['bear_n'])} 次）三期為 {sg(f['bear'][0])}、{sg(f['bear'][1])}、{sg(f['bear'][2])}，全期 {sg(f['bear_all'])}，幾乎等於沒有訊號。這個型態在個股很常見，平均每檔每年出現好幾次。

一紅吃三黑的分組（營收分組為事前設定，跌深分組為事後檢查）：

{breakdown_table()}

- 營收合格的一紅吃三黑三期仍為 {sg(f['rev_ok'][0])}、{sg(f['rev_ok'][1])}、{sg(f['rev_ok'][2])}。
- 事後只看「已從 60 日高點跌逾兩成」的低檔一紅吃三黑（{n(f['deep_n'])} 次），三期為 {sg(f['deep'][0])}、{sg(f['deep'][1])}、{sg(f['deep'][2])}，也不穩定。

## 三、大盤：0050 的 K 線型態

{market_table()}

- 0050 的空方型態 2012 年起共 {n(f['m_bear_days'])} 天、{n(f['m_bear_n'])} 段，之後 20 日相對同期平均三期為 {sg(f['m_bear'][0])}、{sg(f['m_bear'][1])}、{sg(f['m_bear'][2])}，沒有預警效果。
- 低檔島狀反轉 {n(f['m_isl_n'])} 段，2017–23、2024–26 年之後 20 日反而比平均差 {-f['m_isl'][1]:.2f}、{-f['m_isl'][2]:.2f} 點。
- 0050 的一紅吃三黑只出現在 {f['r3_day']}，之後 20 日比平均差 {-f['r3_x20']:.2f} 點（隨後遇到 2025 年 4 月的大跌），樣本只有一次，不能作結論。

"""


def middle(f):
    return f"""
## 四、放進帳戶

{accounts()}

過關條件同前幾輪；另需剔除五檔、五檔與二十檔帳戶、截至 2025 年底、一次判斷帳戶都不落後。沒有方案通過，而且全部明顯變差。

{stress()}

- **加入一紅吃三黑進場**：營收合格、非雙破季線時，次日開盤買進，排在原突破之後。每組帳戶多買約 {f['add_n']:g} 筆，年化少 {-f['add']:.2f} 點，只有 {f['add_beat']:.1f}% 勝出，三期都落後。
- **持股出現空方型態就賣**：2017–26 年 {n(f['trades'])} 筆突破中有 {n(f['changed_eb'])} 筆提早出場。帳戶進場由 {f['layer_entries']:g} 筆增加到 {f['eb_entries']:g} 筆，平均投入從 {fmt(f['layer_exp'])} 降到 {fmt(f['eb_exp'])}，年化少 {-f['eb']:.2f} 點，最大回檔也從 {fmt(f['layer_mdd']).replace('-','−')} 惡化到 {fmt(f['eb_mdd']).replace('-','−')}。
- **獲利一成後才用空方型態出場**：改變 {n(f['changed_eb10'])} 筆，回檔改善 {f['eb10_risk']:.2f} 點，但年化少 {-f['eb10']:.2f} 點，2024–26 年少 {-f['eb10_new']:.2f} 點，砍掉了主升段。
- **0050 空方型態全部出場**：改變 {n(f['changed_mb'])} 筆，2024–26 年多 {f['mb_new']:.2f} 點（{f['mb_new_beat']:.1f}% 勝出），但 2012–16、2017–23 年少 {-f['mb_old']:.2f}、{-f['mb_mid']:.2f} 點，全期少 {-f['mb']:.2f} 點。

## 五、每年相對原帳戶

"""


CLOSING="""
## 六、各情境的完整帳戶

各情境列出全部方案。截至 2025 取自 2017–26 連續帳戶，只算到 2025 年底的權益。

"""


def ending(f):
    return f"""
## 結論與下一步

- **正式 E2 不變。** 三種 K 線型態都不適合寫成機械規則：一紅吃三黑之後反而偏弱，島狀反轉方向不一致，空方型態在個股和 0050 都沒有預警效果。拿空方型態當出場訊號，會大幅提高換手並砍掉主升段。
- 直播中的例子是個別股票、個別時點；同樣的型態放到全部電子股和 15 年資料，平均起來沒有優勢。直播索引中「K 線型態」這一類的規則，到這輪已大致測完。

**第三十二輪建議：總整理與前瞻追蹤清單。** 三十一輪下來，通過或接近通過的只有少數：15% 移動停利、三層排序、一次判斷（獲利一成時依營收分流）、乖離小先買、恐慌底倉持有 120 日等。下一輪可把這些候選整理成同一套規則，在同一個帳戶裡比較組合效果，並寫成前瞻追蹤要記錄的清單，讓之後的真實資料來驗證。

## 解讀範圍

- 直播原文來自自動字幕（英文轉寫），型態的精確定義是本研究依常見說法設定；強哥看的是盤中與型態位置，本研究用日線收盤近似。
- 個股事件研究未扣成本，用同日相對報酬；事件可能集中在少數崩跌日。股票池只含目前仍掛牌的電子股。0050 的 K 棒和加權指數不完全相同。
- 帳戶沿用前輪成本、成交遮罩與 200 組固定排序；開盤壓測只用開盤與昨收，漲幅達 9% 不買、跌幅達 9% 不賣。剔除[第二十一輪五檔贏家](lin_round21/excluded.csv)後重跑帳戶。多項變體未做多重檢定校正。

## 資料與重現

[事前設計](lin_round31/design.md) · [個股事件](lin_round31/events.csv) · [事件摘要](lin_round31/event_summary.csv) · [事件判定](lin_round31/verdict_events.csv) · [一紅吃三黑分組](lin_round31/r3b_breakdown.csv) · [訊號當天漲幅](lin_round31/signal_day.csv) · [0050 型態](lin_round31/market_events.csv)

[帳戶](lin_round31/accounts.csv) · [逐組帳戶](lin_round31/seeds.csv) · [門檻](lin_round31/verdict.csv) · [年度](lin_round31/annual.csv) · [逐組年度](lin_round31/annual_seeds.csv)

從 backend 目錄使用第二十七至三十輪的輸出與快取依序執行。事件檔的 r、x 欄為百分比。

    python -X utf8 research_lin_round31.py
    python -X utf8 research_lin_round31_sim.py
    python -X utf8 research_lin_round31_results.py
    python -X utf8 research_lin_round31_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round31.py"
"""


def render():
    f=facts()
    head=intro(f)
    mid=middle(f)
    chart_ui,css=chart()
    cards=["### "+t+"\n\n"+accounts(*case) for t,case in SCENARIOS]
    ui,more=picker("scenarios",[t for t,_ in SCENARIOS],[MD.render(c) for c in cards])
    css+=more
    period_cards=["### "+SEG(p)+"\n\n"+event_table(p) for p in s.PERIODS]
    eui,ecss=picker("events",[SEG(p) for p in s.PERIODS],[MD.render(c) for c in period_cards])
    css+=ecss
    end=ending(f)
    first,second=head.split("## 三、",1)
    second="## 三、"+second
    body=(MD.render(first)+"<p>各時期的個股事件：</p>"+eui+MD.render(second+mid)+chart_ui+MD.render(CLOSING)+ui
          +MD.render(end))
    text=first+"\n".join(period_cards)+"\n\n"+second+mid+annual_table()+"\n"+CLOSING+"\n\n".join(cards)+"\n"+end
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
          '<title>強哥研究 31｜K 線反轉型態</title><style>'+style+
          '</style></head><body><main>'+body+'</main></body></html>')
    REPORT.with_suffix(".html").write_text(html,encoding="utf8")


if __name__=="__main__":
    render()
