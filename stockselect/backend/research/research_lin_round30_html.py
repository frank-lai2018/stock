"""Round 30 offline HTML and Markdown."""
import pandas as pd
from research_lin_round21_html import MD,STYLE,picker,table
from research_lin_round24_html import fmt
import research_lin_round30 as s
from research_lin_round28_sim import CUTOFF
from research_lin_round30_sim import RULES,BASE

REPORT=s.OUT.parent/"lin_round30_20261222"
NAMES=dict(Layer="原排序",StrongFirst="拉回最強先買",WeakLast="拉回最弱後買",DropWeak="拉回最弱不買",
           HeldFirst="型態沒破先買",Once="一次判斷（原排序）",OnceStrongFirst="一次判斷＋拉回最強先買",
           OnceWeakLast="一次判斷＋拉回最弱後買",OnceDropWeak="一次判斷＋拉回最弱不買",OnceHeldFirst="一次判斷＋型態沒破先買")
CHECKS=dict(gain="全期未領先",beat="勝出不足 75%",risk="回檔惡化",periods="分期落後",opening="開盤壓測落後",
            exclude5="剔除五檔落後",slots5="五檔落後",slots20="二十檔落後",through2025="截至 2025 落後",
            once="一次判斷帳戶落後")
SEG=lambda x:x.replace("-","–")
SCENARIOS=[("2017–26",("regular",10,s.FULL)),*[(SEG(p),("regular",10,p)) for p in s.PERIODS],
           ("截至 2025",("regular",10,CUTOFF[0])),("開盤壓測",("opening",10,s.FULL)),("剔除五檔",("exclude5",10,s.FULL)),
           ("五檔帳戶",("regular",5,s.FULL)),("二十檔帳戶",("regular",20,s.FULL))]
QUINT={1:"最弱 20%",2:"次弱",3:"中間",4:"次強",5:"最強 20%"}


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
    e=read("event_summary").set_index("segment")
    ep=read("episodes")
    m=pick()
    seg=lambda v,p:pick(seg=p).at[v,"gain"]
    p=read("profile").set_index(["horizon","segment","quint"]).excess
    split=read("trade_split").set_index(["quint","held"])
    ts=read("trade_summary").set_index("segment")
    cov=read("coverage").set_index("key")
    a=read("annual").set_index(["variant","year"]).gain
    return dict(eps=[int(e.at[x,"episodes"]) for x in (*s.PERIODS,s.ALL)],stocks=ep.stocks.median(),
                spread=[e.at[x,"spread20"] for x in s.PERIODS],spread_up=e.at[s.ALL,"spread20_up"],
                spread_all=e.at[s.ALL,"spread20"],control=[e.at[x,"controlled20"] for x in s.PERIODS],
                held=[e.at[x,"held20"] for x in s.PERIODS],held_up=e.at[s.ALL,"held20_up"],
                q=[p[(20,s.ALL,k)] for k in range(1,6)],
                share=ts.at[s.ALL,"share"],t_q1=ts.at[s.ALL,"q1"],t_q5=ts.at[s.ALL,"q5"],
                t_mid=[ts.at[s.ALL,f"q{k}"] for k in (2,3,4)],
                v_ret=split.at[(1,0.),"ret"],v_n=split.at[(1,0.),"trades"],h_ret=split.at[(1,1.),"ret"],
                h_n=split.at[(1,1.),"trades"],v_big=split.at[(1,0.),"big"],v_loss=split.at[(1,0.),"loss"],
                big_max=split.big.max(),st=read("quint_stats").set_index("quint"),
                strong=m.at["StrongFirst","gain"],strong_beat=m.at["StrongFirst","beat"],
                strong_old=seg("StrongFirst","2012-16"),strong_cut=seg("StrongFirst",CUTOFF[0]),
                strong_once=m.at["OnceStrongFirst","gain"],
                weak=m.at["WeakLast","gain"],drop=m.at["DropWeak","gain"],drop_new=seg("DropWeak","2024-26"),
                held_acc=m.at["HeldFirst","gain"],held_risk=m.at["HeldFirst","risk"],held_new=seg("HeldFirst","2024-26"),
                known=cov.at[s.FULL,"known"],trades=cov.at[s.FULL,"trades"],n_strong=cov.at[s.FULL,"strong"],
                n_weak=cov.at[s.FULL,"weak"],
                held26=a[("HeldFirst",2026)],drop25=a[("DropWeak",2025)],drop26=a[("DropWeak",2026)],
                strong26=a[("StrongFirst",2026)],strong25=a[("StrongFirst",2025)])


def event_table():
    e=read("event_summary")
    rows=[]
    for r in e.itertuples():
        rows.append([SEG(r.segment),n(r.episodes),d(r.spread20),f"{r.spread20_up:.1f}%",d(r.controlled20),
                     d(r.spread60),d(r.controlled60),d(r.held20),f"{r.held20_up:.1f}%",d(r.held60)])
    return table(["時期","拉回次數","20 日強減弱","為正事件","控制動能","60 日強減弱","60 日控制動能",
                  "20 日型態沒破差","為正事件","60 日型態沒破差"],rows)


def profile_table():
    p=read("profile")
    st=read("quint_stats").set_index("quint")
    rows=[]
    for k in range(1,6):
        g=p[p.quint==k].set_index(["horizon","segment"]).excess
        rows.append([QUINT[k],*[d(g[(20,x)]) for x in (*s.PERIODS,s.ALL)],d(g[(60,s.ALL)]),
                     f"{st.at[k,'std20']:.2f}",fmt(st.at[k,'big20']),fmt(st.at[k,'held'])])
    return table(["拉回三日強弱","20 日 2012–16","20 日 2017–23","20 日 2024–26","20 日全部","60 日全部",
                  "20 日離散度","20 日超額 ≥10%","型態沒破比例"],rows)


def trade_table():
    ts=read("trade_summary")
    rows=[]
    for r in ts.itertuples():
        rows.append([SEG(r.segment),n(r.trades),f"{r.share:.1f}%",*[fmt(getattr(r,f"q{k}")) for k in range(1,6)],
                     d(r.spread),d(r.held_gap)])
    return table(["時期","突破筆數","有拉回資訊","最弱 20%","次弱","中間","次強","最強 20%","強減弱","型態沒破差"],rows)


def split_table():
    sp=read("trade_split")
    rows=[]
    for k in range(1,6):
        g=sp[sp.quint==k].set_index("held")
        rows.append([QUINT[k],n(g.at[1.,"trades"]),fmt(g.at[1.,"ret"]),fmt(g.at[1.,"big"]),
                     n(g.at[0.,"trades"]),fmt(g.at[0.,"ret"]),fmt(g.at[0.,"big"])])
    return table(["拉回三日強弱","型態沒破筆數","平均淨報酬","賺五成以上","跌破前低筆數","平均淨報酬","賺五成以上"],rows)


def accounts(mode="regular",slots=10,seg=s.FULL):
    m=pick(mode,slots,seg)
    ver=read("verdict").set_index("variant")
    main=(mode,slots,seg)==("regular",10,s.FULL)
    rows=[]
    for v in RULES:
        x=m.loc[v]
        base=v in ("Layer","Once")
        cells=[NAMES[v],fmt(x.cagr),fmt(x.mdd),*(["—"]*3 if base else [d(x.gain),f"{x.beat:.1f}%",d(x.risk)]),
               f"{x.changed:g}"]
        if main:
            if v in ver.index:
                fails=[CHECKS[k] for k in ver.at[v,"failed"].split("|") if k]
                cells.append("、".join(fails[:2])+("等" if len(fails)>2 else ""))
            else:
                cells.append("基準" if v=="Layer" else "對照" if v=="Once" else "相對一次判斷")
        rows.append(cells)
    head=["方案","年化","最大回檔","對原排序","勝出","回檔改善","改買筆數"]
    return table(head+(["未過原因"] if main else []),rows)


def stress():
    rows=[[NAMES[v],*[d(pick(*case).at[v,"gain"]) for _,case in SCENARIOS],d(pick().at["Once"+v,"gain"])]
          for v in BASE[1:]]
    return table(["相對原排序",*[label for label,_ in SCENARIOS],"一次判斷帳戶"],rows)


def annual_table():
    a=read("annual")
    keys=list(BASE[1:])
    q=a.pivot(index="year",columns="variant",values="gain")
    return table(["年度",*[NAMES[k] for k in keys]],[[int(y),*[d(r[k]) for k in keys]] for y,r in q.iterrows()])


def chart():
    a=read("annual")
    panels=[]
    keys=BASE[1:]
    for v in keys:
        body="<h3>"+NAMES[v]+"｜每年報酬相對原排序</h3>"
        for b in a[a.variant==v].itertuples():
            val=max(min(b.gain,24.5),-24.5)
            color="#047265" if b.gain>0 else "#b04b30"
            body+=(f'<div class="bar"><div>{b.year}</div><span><b style="left:{50+min(val,0)*2:.2f}%;'
                   f'width:{abs(val)*2:.2f}%;background:{color}"></b></span><strong>{d(b.gain)}</strong></div>')
        panels.append(body+"<small>200 組配對差中位數，單位為百分點，中線為零，右側代表新排序較好。"
                      "2012–16 與 2017–26 為兩個獨立帳戶，2026 年只到 12 月 18 日。</small>")
    return picker("chart",[NAMES[k] for k in keys],panels)


def intro(f):
    e=f["eps"]
    return f"""# 大盤拉回三天看出的強勢股，會領漲嗎？

強哥選股研究・第三十輪　｜　2026-12-22　｜　電子九業，快照至 2026-12-18

**不採用。** 強哥說多頭中大盤拉回時，「這三根 K 棒就看得出強勢股」。按[事前設計](lin_round30/design.md)檢驗 2012–26 年 {e[3]} 次拉回：拉回三天最強的股票，之後 20 日沒有穩定領先，2017–23 年反而落後。強弱兩端都比中間好，比較像是股性波動大，而不是強弱。把它放進週線突破的排序，四種做法都沒有過關；把拉回時跌最兇或跌破前低的突破股往後排，在 2025–26 年代價很大。

## 一、強哥怎麼說，這輪怎麼量

2026-11-09 直播：「只要頸線沒破，趨勢就是多頭……拉回的時候，這三天、這三根 K 棒就看得出強勢股。」11-06 也說要找型態沒有被破壞的股票。[第十三輪](lin_round13_20261221.html)只看大盤破頸線 11 次，用「守住自己低點」二分，未過。這輪改看多頭中的一般拉回：

- **拉回**：加權指數連續 3 日收低、累計跌至少 2%，且拉回前加權在 60 日均線之上。事件研究只取前 20 個交易日沒有其他拉回者，避免重疊：共 {e[3]} 次（2012–16 {e[0]} 次、2017–23 {e[1]} 次、2024–26 {e[2]} 次）。
- **股票**：電子九業、20 日平均成交金額至少 2,000 萬，每次約 {f['stocks']:.0f} 檔。拉回三天的漲跌幅在同一次事件內排名，分五組。
- **型態沒破**：拉回三天的最低價沒有跌破前 20 日最低價。
- 之後報酬從拉回次日開盤起算，看 20、60 日，減去同一次事件全部股票的平均，得到超額報酬。「控制動能」是在拉回前 60 日漲幅相近的股票裡比較強弱。

## 二、拉回三天最強的股票，之後有領漲嗎？

{event_table()}

- 拉回最強 20% 減最弱 20% 的 20 日超額，三期為 {sg(f['spread'][0])}、{sg(f['spread'][1])}、{sg(f['spread'][2])} 點，只有 {f['spread_up']:.0f}% 的拉回為正。控制原本動能後，2017–23 年仍為 {sg(f['control'][1])}。依事前標準，「強勢股領漲」不成立。
- 60 日的差三期都是正的，但只作描述。

各組的平均超額呈 U 形，兩端都比中間好：

{profile_table()}

- 20 日全期看，最強組 {sg(f['q'][4])}、最弱組 {sg(f['q'][0])}，中間組 {sg(f['q'][2])}。拉回時漲跌幅大的股票，之後的波動也大：兩端的 20 日離散度為 {f['st'].at[1,'std20']:.2f}、{f['st'].at[5,'std20']:.2f}，中間三組約 {f['st'].loc[[2,3,4],'std20'].min():.1f}–{f['st'].loc[[2,3,4],'std20'].max():.1f}；之後 20 日超額達 10% 的比例也較高。兩端的平均是被少數大漲拉高的。
- **型態沒破**的股票之後 20 日比跌破者多 {sg(f['held'][0])}、{sg(f['held'][1])}、{sg(f['held'][2])} 點，{f['held_up']:.0f}% 的拉回為正，是本輪最一致的描述性結果。不過它沒有控制動能，也沒有和沒拉回的日子比較，可能只是一般的趨勢效果。

## 三、放到週線突破交易

每筆突破取訊號日前 60 個交易日內最近一次拉回，看該股當時的強弱。約 {f['share']:.1f}% 的突破有拉回資訊。下表是原帳戶出場規則下的平均淨報酬：

{trade_table()}

- 突破股同樣呈 U 形：最弱組 {fmt(f['t_q1'])}、最強組 {fmt(f['t_q5'])}，中間三組只有 {fmt(f['t_mid'][0])}、{fmt(f['t_mid'][1])}、{fmt(f['t_mid'][2])}。

{split_table()}

- 拉回時跌最兇、又跌破前 20 日低點，之後仍能創 12 週新高的突破股，平均淨賺 {fmt(f['v_ret'])}（{n(f['v_n'])} 筆），是所有分組最高；同樣跌最兇但型態沒破的只賺 {fmt(f['h_ret'])}。這群 V 形反轉股有 {fmt(f['v_big'])} 最後賺五成以上，也是各組最高，但虧損比例 {fmt(f['v_loss'])} 和其他組差不多，報酬來自少數大漲的股票。

"""


def middle(f):
    return f"""
## 四、帳戶排序：同一層內調整先後

原排序是三層（外資連買與營收創高），同一層內隨機。各方案只在同一層內加減一級，不跨層，沒有拉回資訊的候選不變。2017–26 年 {n(f['trades'])} 筆突破中 {n(f['known'])} 筆有拉回資訊，其中最強組 {n(f['n_strong'])} 筆、最弱組 {n(f['n_weak'])} 筆。

{accounts()}

過關條件同前幾輪：2017–26 年配對年化差中位數為正、至少 75% 勝出、回檔不惡化、三個時期都不落後、開盤壓測領先；另需剔除五檔、五檔與二十檔帳戶、截至 2025 年底、一次判斷帳戶都不落後。沒有方案通過。

{stress()}

- **拉回最強先買**多 {f['strong']:.2f} 點，但只有 {f['strong_beat']:.1f}% 勝出，2012–16 年 {sg(f['strong_old'])}、截至 2025 年底 {sg(f['strong_cut'])}，好處主要來自 2026 年（{sg(f['strong26'])}），2025 年則是 {sg(f['strong25'])}。用在一次判斷帳戶上多 {f['strong_once']:.2f} 點。
- **拉回最弱後買**少 {-f['weak']:.2f} 點；**最弱不買**少 {-f['drop']:.2f} 點，2024–26 年少 {-f['drop_new']:.2f} 點。
- **型態沒破先買**少 {-f['held_acc']:.2f} 點，回檔惡化 {-f['held_risk']:.2f} 點，2024–26 年少 {-f['held_new']:.2f} 點。一般股票裡有用的「型態沒破」，在突破股裡反而會把 V 形反轉的領漲股往後排。

## 五、每年相對原排序

"""


CLOSING="""
## 六、各情境的完整帳戶

改買筆數是每組帳戶中，買進名單和原排序不同的筆數中位數。截至 2025 取自 2017–26 連續帳戶，只算到 2025 年底的權益。

"""


def ending(f):
    return f"""
## 結論與下一步

- **正式 E2 不變**，突破股排序維持三層加隨機。拉回三天的強弱主要反映股性，強弱兩端都比中間好；用它挑先後，在 2025–26 年會錯過波動大的領漲股。
- 「型態沒破」在一般股票有一致的描述性優勢，但沒有控制動能、沒有和非拉回期間比較，也沒有單獨放進帳戶驗證，還不能當成規則；拿來排突破股的先後則明顯有害。
- 這輪再次看到：2024–26 年的 AI 多頭裡，跌得兇、反彈也兇的股票才是主角。任何偏好「穩」的排序，都要特別檢查這段期間。

**第三十一輪建議：K 線反轉型態。** 直播索引中「一紅吃三黑（王者歸來）」與「低檔島狀反轉」仍未測。可在個股與大盤兩個層次檢驗它們是不是有效的落底與進場訊號。

## 解讀範圍

- 直播原文來自自動字幕（英文轉寫）。拉回定義、2% 門檻與五等分是研究設定；強哥看的是盤中 K 棒與型態，本研究用日線收盤近似。
- 事件研究未扣成本，用的是同一事件內的相對報酬；60 日窗口彼此可能重疊。拉回次數只有 {f['eps'][3]} 次，2024–26 年只有 {f['eps'][2]} 次。股票池只含目前仍掛牌的電子股。
- 排序測試沿用前輪成本、成交遮罩與 200 組固定排序；開盤壓測只用開盤與昨收，漲幅達 9% 不買、跌幅達 9% 不賣。剔除[第二十一輪五檔贏家](lin_round21/excluded.csv)後重跑帳戶。多項變體未做多重檢定校正。

## 資料與重現

[事前設計](lin_round30/design.md) · [拉回事件](lin_round30/pullbacks.csv) · [逐股逐事件](lin_round30/stocks.csv) · [逐事件差](lin_round30/episodes.csv) · [事件摘要](lin_round30/event_summary.csv) · [強弱五組](lin_round30/profile.csv) · [強弱五組統計](lin_round30/quint_stats.csv)

[突破交易](lin_round30/trades.csv) · [突破摘要](lin_round30/trade_summary.csv) · [強弱與型態](lin_round30/trade_split.csv) · [帳戶](lin_round30/accounts.csv) · [逐組帳戶](lin_round30/seeds.csv) · [門檻](lin_round30/verdict.csv) · [年度](lin_round30/annual.csv) · [逐組年度](lin_round30/annual_seeds.csv) · [涵蓋率](lin_round30/coverage.csv)

從 backend 目錄使用第二十八、二十九輪的輸出與快取依序執行。stocks.csv 的 rs3、mom 為比例，f20、f60 與交易報酬為百分比。

    python -X utf8 research_lin_round30.py
    python -X utf8 research_lin_round30_sim.py
    python -X utf8 research_lin_round30_results.py
    python -X utf8 research_lin_round30_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round30.py"
"""


def render():
    f=facts()
    head=intro(f)
    mid=middle(f)
    chart_ui,css=chart()
    cards=["### "+t+"\n\n"+accounts(*case) for t,case in SCENARIOS]
    ui,more=picker("scenarios",[t for t,_ in SCENARIOS],[MD.render(c) for c in cards])
    css+=more
    end=ending(f)
    body=MD.render(head+mid)+chart_ui+MD.render(CLOSING)+ui+MD.render(end)
    text=head+mid+annual_table()+"\n"+CLOSING+"\n\n".join(cards)+"\n"+end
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
          '<title>強哥研究 30｜拉回三天的強勢股</title><style>'+style+
          '</style></head><body><main>'+body+'</main></body></html>')
    REPORT.with_suffix(".html").write_text(html,encoding="utf8")


if __name__=="__main__":
    render()
