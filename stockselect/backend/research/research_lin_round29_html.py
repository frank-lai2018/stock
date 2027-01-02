"""Round 29 offline HTML and Markdown."""
import numpy as np
import pandas as pd
from research_lin_round21_html import MD,STYLE,picker,table
from research_lin_round24_html import fmt
import research_lin_round29 as s
from research_lin_round28_sim import CUTOFF
from research_lin_round29_sim import RULES

REPORT=s.OUT.parent/"lin_round29_20261222"
NAMES=dict(Layer="原帳戶（不加底倉）",Panic="恐慌日買底倉",L100="百檔跌停買底倉",Streak="連跌買底倉",
           Delever="融資去槓桿買底倉",Confirm="恐慌後去槓桿確認",Dip="加權回檔一成（對照）",Random="亂數時點（對照）",
           Panic20="恐慌底倉持有 20 日",Panic120="恐慌底倉持有 120 日",PanicClose="恐慌日尾盤買",
           HoldPanic="恐慌時暫停退出",Once="一次判斷（不加底倉）",OncePanic="一次判斷＋恐慌底倉")
SIGNAL=dict(PANIC="恐慌（百檔跌停或連跌）",L100="百檔跌停",STK="連跌 5 日且跌 5%",DLV="融資去槓桿",
            CONFIRM="恐慌後去槓桿確認",DIP="加權回檔一成（對照）")
CHECKS=dict(gain="全期未領先",beat="勝出不足 75%",risk="回檔惡化",periods="分期落後",opening="開盤壓測落後",
            exclude5="剔除五檔落後",slots5="五檔落後",slots20="二十檔落後",through2025="截至 2025 落後",
            once="一次判斷帳戶落後")
SEG=lambda x:x.replace("-","–")
SCENARIOS=[("2017–26",("regular",10,s.FULL)),*[(SEG(p),("regular",10,p)) for p in s.PERIODS],
           ("截至 2025",("regular",10,CUTOFF[0])),("開盤壓測",("opening",10,s.FULL)),("剔除五檔",("exclude5",10,s.FULL)),
           ("五檔帳戶",("regular",5,s.FULL)),("二十檔帳戶",("regular",20,s.FULL))]
TESTED=[v for v in RULES if v not in ("Layer","Once","OncePanic")]


def d(x):
    return fmt(x,True)


def sg(x):
    return f"{x:+.2f}".replace("-","−")


def n(x):
    return f"{int(x):,}"


def pct(x):
    return f"{x:.2f}%".replace("-","−")


def read(name,**kw):
    return s.read(name,**kw)


def pick(mode="regular",slots=10,seg=s.FULL):
    a=read("accounts")
    return a[(a["mode"]==mode)&(a.slots==slots)&(a.segment==seg)].set_index("variant")


def facts():
    m=pick()
    seg=lambda v,p:pick(seg=p).at[v,"gain"]
    x=read("market",parse_dates=["day"])
    x=x[x.day>=s.START]
    q=read("margin_check",parse_dates=["day"]).sort_values("day")
    z=q.dropna(subset=["official","margin"])

    def dlv(ch,day,total):
        roll=np.expm1(np.log1p(ch.fillna(0)).rolling(10).sum())
        return (roll<=total+s.EPS)&((ch<=day+s.EPS).rolling(10).sum()>=2)
    off,prx=dlv(q.official,*s.OFFICIAL_CUT),dlv(q.margin,s.DAY_CUT,s.TOTAL_CUT)
    e=read("event_summary").set_index(["signal","segment"])
    o=read("overlay").set_index(["key","variant"])
    top=x.loc[x.down.idxmax()]
    return dict(l100=int(x.L100.sum()),top=n(top.down),top_day=top.day.strftime("%Y-%m-%d"),
                corr=z[["official","margin"]].corr().iloc[0,1],off=int(off.sum()),hit=int((off&prx).sum()),
                extra=int((prx&~off).sum()),
                p_n=e.at[("PANIC",s.ALL),"n"],p_r60=e.at[("PANIC",s.ALL),"r60"],p_base=e.at[("PANIC",s.ALL),"base60"],
                p_x=[e.at[("PANIC",p),"excess60"] for p in s.PERIODS],p_x20=[e.at[("PANIC",p),"excess20"] for p in s.PERIODS],
                p_worst=e.at[("PANIC",s.ALL),"worst"],p_up=e.at[("PANIC",s.ALL),"up60"],
                dlv_x=e.at[("DLV",s.ALL),"excess60"],dip_x=e.at[("DIP",s.ALL),"excess60"],
                panic=m.at["Panic","gain"],beat=m.at["Panic","beat"],risk=m.at["Panic","risk"],
                old=seg("Panic","2012-16"),old_beat=pick(seg="2012-16").at["Panic","beat"],
                mid=seg("Panic","2017-23"),new=seg("Panic","2024-26"),
                vs_dip=m.at["Panic","gainDip"],vs_rand=m.at["Panic","gainRandom"],rand_beat=m.at["Panic","beatRandom"],
                rand=m.at["Random","gain"],delever=m.at["Delever","gain"],confirm=m.at["Confirm","gain"],
                p120=m.at["Panic120","gain"],p120_beat=m.at["Panic120","beat"],p120_old=seg("Panic120","2012-16"),
                p120_risk=m.at["Panic120","risk"],
                hold=m.at["HoldPanic","gain"],hold_mdd=m.at["HoldPanic","mdd"],layer_mdd=m.at["Layer","mdd"],
                hold_old=seg("HoldPanic","2012-16"),hold_new=seg("HoldPanic","2024-26"),
                once_panic=m.at["OncePanic","gain"],once_beat=m.at["OncePanic","beat"],
                bases=o.at[(s.FULL,"Panic"),"bases"],base_ret=o.at[(s.FULL,"Panic"),"ret"],
                old_bases=o.at[("2012-16","Panic"),"bases"],old_ret=o.at[("2012-16","Panic"),"ret"],
                fewer=m.at["Panic","fewer"],layer=m.at["Layer","cagr"],panic_exp=m.at["Panic","base_exposure"],
                dip_bases=m.at["Dip","bases"],dip_exp=m.at["Dip","base_exposure"],
                rand_bases=m.at["Random","bases"],rand_exp=m.at["Random","base_exposure"],**crowd_facts())


def crowd_facts():
    import research_lin_neck_data as nd
    names=nd.stock_names()
    c=read("crowd").set_index("year")
    p=read("positions",parse_dates=["day","sold"])
    p=p[(p.variant=="Panic")&(p.day.dt.year==2025)].iloc[0]
    t=read("crowd_trades",dtype={"stock":str},parse_dates=["day"])
    w=t[(t.day>=p.day)&(t.day<=p.sold)]
    top=w.groupby("day").accounts.sum().idxmax()
    best=w[w.day==top].sort_values("ret",ascending=False).head(3)
    a=read("annual").set_index(["variant","year"])
    return dict(c_lost=c.at[2025,"lost"],c_lost_ret=c.at[2025,"lost_ret"],c_new_ret=c.at[2025,"new_ret"],
                c_names="、".join(f"{names.get(x,x)}（{x}，+{r:.1f}%）" for x,r in zip(best.stock,best.ret)),
                c_day=f"{top.month} 月 {top.day} 日",b_day=f"{p.day.month} 月 {p.day.day} 日",
                b_sold=f"{p.sold.month} 月 {p.sold.day} 日",b_ret=p.ret,y2025=-a.at[("Panic",2025),"gain"])


def signal_table():
    x=read("market",parse_dates=["day"])
    x=x[x.day>=s.START]
    rows=[]
    for f,label in SIGNAL.items():
        idx=s.episodes(read("market")[f])
        days=pd.to_datetime(read("market").day.iloc[idx])
        days=days[days>=s.START]
        by=pd.Series([s.segment(t) for t in days]).value_counts()
        rows.append([label,n(x[f].sum()),*[n(by.get(p,0)) for p in s.PERIODS],n(len(days))])
    return table(["訊號","成立天數","2012–16 段","2017–23 段","2024–26 段","合計段數"],rows)


def event_table(seg=s.ALL):
    e=read("event_summary")
    rows=[]
    for f,label in SIGNAL.items():
        x=e[(e.signal==f)&(e.segment==seg)].iloc[0]
        rows.append([label,n(x.n),fmt(x.r20),fmt(x.r60),fmt(x.median60),fmt(x.up60),fmt(x.worst),
                     d(x.excess20),d(x.excess60)])
    return table(["訊號","段數","20 日","60 日","60 日中位","60 日上漲比例","60 日內最差","20 日超額","60 日超額"],rows)


def excess_table():
    e=read("event_summary").set_index(["signal","segment"])
    v=read("rebound").set_index("signal")
    rows=[[label,*[d(e.at[(f,p),"excess60"]) for p in s.PERIODS],d(e.at[(f,s.ALL),"median_excess60"]),
           "一致 ✓" if v.at[f,"rebound"] else "不一致"] for f,label in SIGNAL.items()]
    return table(["60 日超額","2012–16","2017–23","2024–26","各段中位數","方向"],rows)


def episode_table():
    ev=read("events",parse_dates=["day"])
    ev=ev[ev.signal=="PANIC"]
    rows=[[r.day.strftime("%Y-%m-%d"),n(r.down),n(r.run),fmt(r.fall),fmt(r.dd60),fmt(r.margin10),
           fmt(r.r20),fmt(r.r60),fmt(r.worst)] for r in ev.itertuples()]
    return table(["恐慌日","跌停家數","連跌日數","連跌累計","距 60 日高","融資 10 日","20 日","60 日","60 日內最差"],rows)


def accounts(mode="regular",slots=10,seg=s.FULL):
    m=pick(mode,slots,seg)
    ver=read("verdict").set_index("variant")
    main=(mode,slots,seg)==("regular",10,s.FULL)
    rows=[]
    for v in RULES:
        x=m.loc[v]
        base=v in ("Layer","Once")
        cells=[NAMES[v]+("（差額對一次判斷）" if v=="OncePanic" else ""),fmt(x.cagr),fmt(x.mdd),*(["—"]*3 if base else [d(x.gain),f"{x.beat:.1f}%",d(x.risk)])]
        cells+=["—" if base or v=="OncePanic" or pd.isna(x.gainDip) else d(x.gainDip),
                "—" if base or v=="OncePanic" or pd.isna(x.gainRandom) else d(x.gainRandom),
                f"{x.bases:g}",fmt(x.base_exposure)]
        if main:
            if v in ver.index:
                fails=[CHECKS[k] for k in ver.at[v,"failed"].split("|") if k]
                cells.append("、".join(fails[:2])+("等" if len(fails)>2 else ""))
            else:
                cells.append("基準" if v=="Layer" else "對照" if v=="Once" else "相對一次判斷")
        rows.append(cells)
    head=["方案","年化","最大回檔","對原帳戶","勝出","回檔改善","對回檔一成","對亂數時點","底倉次數","平均底倉"]
    return table(head+(["未過原因"] if main else []),rows)


def stress():
    rows=[[NAMES[v],*[d(pick(*case).at[v,"gain"]) for _,case in SCENARIOS]] for v in TESTED]
    return table(["相對原帳戶",*[label for label,_ in SCENARIOS]],rows)


def position_table():
    p=read("positions",parse_dates=["day","sold"])
    p=p[p.variant=="Panic"].sort_values("day")
    last=read("market",parse_dates=["day"]).day.max()
    rows=[[r.day.strftime("%Y-%m-%d"),"期末未賣" if r.sold==last else r.sold.strftime("%Y-%m-%d"),
           f"{int(r.accounts)} / 200",fmt(100*r.size),fmt(r.ret)] for r in p.itertuples()]
    return table(["底倉買進","賣出","買到的帳戶","占權益","0050 淨報酬"],rows)


def annual_table():
    a=read("annual")
    keys=["Panic","Panic120","Dip","Random","Delever","HoldPanic"]
    q=a.pivot(index="year",columns="variant",values="gain")
    return table(["年度",*[NAMES[k] for k in keys]],[[int(y),*[d(r[k]) for k in keys]] for y,r in q.iterrows()])


def chart():
    a=read("annual")
    keys=("Panic","Panic120","Dip","Delever","HoldPanic")
    panels=[]
    for v in keys:
        body="<h3>"+NAMES[v]+"｜每年報酬相對原帳戶</h3>"
        for b in a[a.variant==v].itertuples():
            val=max(min(b.gain,24.5),-24.5)
            color="#047265" if b.gain>0 else "#b04b30"
            body+=(f'<div class="bar"><div>{b.year}</div><span><b style="left:{50+min(val,0)*2:.2f}%;'
                   f'width:{abs(val)*2:.2f}%;background:{color}"></b></span><strong>{d(b.gain)}</strong></div>')
        panels.append(body+"<small>200 組配對差中位數，單位為百分點，中線為零，右側代表加入規則後較好。"
                      "2012–16 與 2017–26 為兩個獨立帳戶，2026 年只到 12 月 18 日。</small>")
    return picker("chart",[NAMES[k] for k in keys],panels)


def intro(f):
    return f"""# 恐慌殺盤時，該用兩成資金買底倉嗎？

強哥選股研究・第二十九輪　｜　2026-12-22　｜　全市場與電子九業，快照至 2026-12-18

**不採用。** 強哥在 2026 年 10、11 月直播說：恐慌殺盤會有報復性反彈，融資要去槓桿約 300 億才會落底，恐慌日可用兩成資金建底倉。用 2012–26 年全市場資料按[事前設計](lin_round29/design.md)檢驗，恐慌日之後 0050 沒有穩定的超額報酬。在現行十檔帳戶外加兩成 0050 底倉，2017–26 年只多 {f['panic']:.2f} 點，2012–16 年反而少 {-f['old']:.2f} 點。效果和「加權回檔一成就買」差不多，融資去槓桿訊號最差。恐慌時不賣則讓最大回檔惡化。

## 一、強哥怎麼說，這輪怎麼量

本輪重讀[直播索引](lin_round13/rules_catalog.md)中三條還沒測過的大盤規則：

- **2026-11-06**：「恐慌殺盤會有報復性反彈」，不必買在最低點；超跌時「資金允許的話，在今天大跌時配置兩成資金」。
- **2026-11-09**：急速連續殺盤後一定有反彈，舉連跌十一天為例。
- **2026-10-30**：融資要去槓桿，「今天至少 100 億、下週再 100 億，短線要約 300 億」才有支撐。

[第六輪](lin_regime_20261220.html)曾用電子股融資配對指數當引擎一的抄底開關，未過；[第二十六輪](lin_round26_20261222.html)測的是個股底倉與加碼，不限恐慌日。這輪改用全市場資料：

{signal_table()}

- **百檔跌停**：上市、上櫃、創新板普通股，收盤跌幅達漲跌幅限制的 95%（2015 年 6 月前為 7%，之後為 10%）的家數至少 100。2012 年起共 {f['l100']} 天，最多是 {f['top_day']} 的 {f['top']} 家。資料只含目前仍掛牌的股票，早期家數偏低。
- **連跌**：加權指數連續至少 5 日收低，且累計跌至少 5%。
- **融資去槓桿**：由個股融資張數乘前日成交均價重建全市場融資變化。2025–26 年與官方上市＋上櫃融資金額的每日相關係數為 {f['corr']:.3f}。強哥的 100 億、300 億約為 2026-10-30 上市融資的 1.6%、4.8%，換算成近似序列後，近 10 日累計減 3.3% 且其中兩天單日減 1.3% 才成立。2025–26 年官方數字的 {f['off']} 個去槓桿日，近似序列抓到 {f['hit']} 個，另多 {f['extra']} 天。
- 同一訊號間隔超過 20 個交易日才算新的一段。訊號都在當天收盤後才知道。

## 二、恐慌日之後，0050 真的會報復性反彈嗎？

每段訊號在次一交易日開盤買 0050（還原價），看第 20、60 個交易日收盤的報酬，以及 60 日內最差的收盤。「超額」是減去同期任意一天同樣買法的平均報酬。

{event_table()}

分三個時期看 60 日超額，沒有一種訊號三期同向：

{excess_table()}

- 恐慌日之後 60 日，0050 平均漲 {f['p_r60']:.2f}%，任意一天買進平均也有 {f['p_base']:.2f}%。分期看，2012–16、2017–23 年反而少 {-f['p_x'][0]:.2f}、{-f['p_x'][1]:.2f} 點，只有 2024–26 年多 {f['p_x'][2]:.2f} 點。
- 20 日超額三期都是負的（{sg(f['p_x20'][0])}、{sg(f['p_x20'][1])}、{sg(f['p_x20'][2])}），看不到短期的報復性反彈。買進後 60 日內平均還會再跌到 {sg(f['p_worst'])}%。
- 融資去槓桿全期 60 日超額 {sg(f['dlv_x'])} 點，是六種訊號中最差的；普通的加權回檔一成反而是 {sg(f['dip_x'])} 點。去槓桿通常發生在下跌途中，不是底部。

每一次恐慌：

{episode_table()}

"""


def middle(f):
    return f"""
## 三、放進帳戶：外加兩成 0050 底倉

在現行十檔帳戶外，訊號次日開盤用前日權益兩成（現金不足就用剩餘現金，低於一成放棄）買 0050，持有 60 個交易日，同時只有一筆。底倉不占股票格數，但和股票共用現金。對照組逐序號重現前輪結果。

{accounts()}

過關條件：2017–26 年配對年化差中位數為正、至少 75% 勝出、回檔不惡化、三個時期都不落後、開盤壓測領先；另需剔除五檔、五檔與二十檔帳戶、截至 2025 年底、一次判斷帳戶都不落後。沒有方案通過主要門檻。

{stress()}

- **恐慌日買底倉** 2017–26 年多 {f['panic']:.2f} 點，200 組中 {f['beat']:.1f}% 勝出，回檔改善 {f['risk']:.2f} 點；但 2012–16 年少 {-f['old']:.2f} 點，只有 {f['old_beat']:.1f}% 勝出，2017–23 年也少 {-f['mid']:.2f} 點，全部好處來自 2024–26 年（{sg(f['new'])}）。
- 它比普通回檔一成只多 {f['vs_dip']:.2f} 點。回檔一成組的底倉次數與曝險（中位數 {f['dip_bases']:g} 次、平均占權益 {f['dip_exp']:.2f}%）和恐慌組（{f['bases']:g} 次、{f['panic_exp']:.2f}%）相近，跌停家數或連跌天數本身沒有額外幫助。亂數時點組少 {f['vs_rand']:.2f} 點，但它常遇到現金不足，只買到 {f['rand_bases']:g} 次、平均占權益 {f['rand_exp']:.2f}%，曝險約只有一半，差距不能全算成時點效果。
- **融資去槓桿**少 {-f['delever']:.2f} 點，**恐慌後再等去槓桿確認**也少 {-f['confirm']:.2f} 點，等去槓桿只會更晚、更差。
- **持有 120 日**多 {f['p120']:.2f} 點、{f['p120_beat']:.1f}% 勝出、回檔改善 {f['p120_risk']:.2f} 點，除了 2012–16 年，其他時期與壓力測試都領先；但 2012–16 年少 {-f['p120_old']:.2f} 點，200 組沒有一組勝出，依事前規定不採用。
- **恐慌時暫停雙破季線退出**少 {-f['hold']:.2f} 點，最大回檔由 {pct(f['layer_mdd'])} 惡化到 {pct(f['hold_mdd'])}。2012–16 年多 {f['hold_old']:.2f} 點，2024–26 年少 {-f['hold_new']:.2f} 點，恐慌後繼續殺的情況代價較大。
- 同一底倉加在第二十七輪的一次判斷帳戶上，只多 {f['once_panic']:.2f} 點、{f['once_beat']:.1f}% 勝出。

## 四、為什麼兩成底倉幫不上忙？

2017–26 年每個帳戶平均買了 {f['bases']:g} 次底倉，0050 每次平均淨賺 {f['base_ret']:.2f}%；2012–16 年買了 {f['old_bases']:g} 次，平均只賺 {f['old_ret']:.2f}%。下表是主方案每一次底倉：

{position_table()}

- 恐慌日常常不是最低點。2012 年 3 月、2018 年 10 月、2020 年 1 月底與 2026 年 11 月的底倉都賠錢；2020 年 1 月底那筆買在疫情崩跌之前。
- 底倉會占用現金，擠掉之後的突破股。2017–26 年每組帳戶比原帳戶少買約 {f['fewer']:g} 筆股票。以 2025 年為例，{f['b_day']}買的底倉到 {f['b_sold']}才賣，{f['c_day']}一批突破股進場時現金不夠，錯過的包括{f['c_names']}。全年每個帳戶平均換掉 {f['c_lost']:.1f} 筆交易，錯過的平均賺 {f['c_lost_ret']:.2f}%，改買到的只賺 {f['c_new_ret']:.2f}%。這筆底倉本身賺 {f['b_ret']:.2f}%，當年帳戶仍少 {f['y2025']:.2f} 點。
- 2024–26 年的好處主要來自 2026 年 3 月那筆底倉（+37.46%），屬於少數事件。

## 五、每年相對原帳戶

"""


CLOSING="""
## 六、各情境的完整帳戶

各情境列出全部方案。對回檔一成、對亂數時點兩欄為相對兩個對照方案的配對差，不列入過關條件。截至 2025 取自 2017–26 連續帳戶，只算到 2025 年底的權益。

"""


def ending(f):
    return f"""
## 結論與下一步

- **正式 E2 不變**，雙破季線退出照舊。恐慌日用兩成資金買 0050，長期只和「大跌一成就買」相當，且 2012–16 年明顯落後；融資去槓桿 300 億不是好的落底訊號。
- 強哥說的「恐慌後有反彈」在 2024–26 年的 AI 多頭成立，放到 2012–23 年就不穩。這和前幾輪的發現一致：只看近年，很容易高估大跌後加碼的效果。
- 若仍想照做，比較合理的是把它當成「大跌後提高大盤曝險」，持有較久（120 日的版本最接近過關），並接受 2012–16 年這種盤整年會落後。

**第三十輪建議：回檔時的抗跌強勢股。** 強哥同場也說「拉回時，這三根 K 棒就看出誰是強勢股」。可以在本輪找出的恐慌與回檔段中，比較回檔期間相對抗跌的電子股，之後是否領漲，並檢驗能否改善週線突破的排序。

## 解讀範圍

- 引用的直播原文來自自動字幕（英文轉寫），數字門檻是本研究依原話換算，不代表強哥的完整操作。強哥實際是在恐慌日盤中買超跌權值股或科技 ETF，本研究用 0050 與次日開盤近似，另測了收盤買進。
- 歷史快照至 2026-12-18。恐慌段落只有 22 段，結果高度集中在少數事件；200 組排序共享同一市場路徑，不是獨立樣本。多項變體未做多重檢定校正。
- 全市場資料只含目前仍掛牌的股票。融資近似序列以張數與成交均價計算，與官方融資金額的幅度不同，已用 2025–26 年資料換算門檻。2026-07-03 之後的個股融資改用每日證交所與櫃買檔。0050 在 2025-06-11 至 06-17 因分割停止交易，期間不買賣。
- 成本同個股：每邊滑價 0.1%、來回稅費 0.6%，對 ETF 偏保守。開盤壓測只用開盤與昨收，漲幅達 9% 不買、跌幅達 9% 不賣。剔除[第二十一輪五檔贏家](lin_round21/excluded.csv)後重跑帳戶。

## 資料與重現

[事前設計](lin_round29/design.md) · [每日大盤訊號](lin_round29/market.csv) · [融資核對](lin_round29/margin_check.csv) · [事件](lin_round29/events.csv) · [事件摘要](lin_round29/event_summary.csv) · [反彈判定](lin_round29/rebound.csv) · [同期基準](lin_round29/baseline.csv)

[帳戶](lin_round29/accounts.csv) · [逐組帳戶](lin_round29/seeds.csv) · [門檻](lin_round29/verdict.csv) · [年度](lin_round29/annual.csv) · [逐組年度](lin_round29/annual_seeds.csv) · [底倉明細](lin_round29/positions.csv) · [底倉摘要](lin_round29/overlay.csv) · [逐組底倉](lin_round29/bases.csv)

從 backend 目錄使用第二十七、二十八輪快取依序執行。market.csv 的 fall、dd60、margin、margin10 為比例，事件檔的報酬欄為百分比。

    python -X utf8 research_lin_round29.py
    python -X utf8 research_lin_round29.py events
    python -X utf8 research_lin_round29_sim.py
    python -X utf8 research_lin_round29_results.py
    python -X utf8 research_lin_round29_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round29.py"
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
    body=(MD.render(head)+"<p>各時期的事件報酬：</p>"+eui+MD.render(mid)+chart_ui+MD.render(CLOSING)+ui+MD.render(end))
    text=head+"\n".join(period_cards)+"\n"+mid+annual_table()+"\n"+CLOSING+"\n\n".join(cards)+"\n"+end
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
          '<title>強哥研究 29｜恐慌殺盤與兩成底倉</title><style>'+style+
          '</style></head><body><main>'+body+'</main></body></html>')
    REPORT.with_suffix(".html").write_text(html,encoding="utf8")


if __name__=="__main__":
    render()
