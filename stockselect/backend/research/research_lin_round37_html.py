"""Round 37 standalone report. Every figure comes from the saved tables or the frozen price snapshot."""
from types import SimpleNamespace
import pandas as pd
from research_lin_round21_html import MD,STYLE,table
from research_lin_round35_html import toggles
from research_lin_round36_html import candles,link,zero
import research_lin_round37 as s

REPORT = s.OUT.parent/"lin_round37_20261223"
FULL,P,MAIN = s.FULL,s.P,s.MAIN
POOL = dict(E1="E1 突破",others="其他突破")
REAL,CHANCE,INK = "#c8792b","#7fa7a0","#163c43"
SPLIT = [FULL,*P]
dash = lambda q: q.replace("-","–")
pct = lambda v,n=2: f"{zero(v,n)}%"


def pick(a, segment=FULL, **q):
    want = dict(dict(pool="E1",fill="open",slots=10,drop=0,segment=segment),**q)
    for k,v in want.items():
        a = a[a[k]==v]
    return a.set_index("variant")


def verdict(v):
    d = v.set_index(["question","test"])
    show = lambda q,t: d.loc[(q,t)]
    share = lambda q: f"{100*q:.1f}%"
    rows = [("1 拉回有沒有資訊","E1 帳戶，隨機少買也能做到","不高於 5%",share(show(1,"few").value),(1,"few")),
            ("","E1 帳戶，隨機晚買也能做到","不高於 5%",share(show(1,"late").value),(1,"late")),
            ("2 換一批突破還成立嗎","其他突破，隨機少買也能做到","不高於 5%",share(show(2,"few").value),(2,"few")),
            ("","其他突破，隨機晚買也能做到","不高於 5%",share(show(2,"late").value),(2,"late")),
            ("","比同一天其他突破股多賺","高於 0",zero(show(2,"same_day").value)+" 點",(2,"same_day")),
            ("3 換設定還成立嗎","15 組鄰近設定達標","至少 12 組",f"{show(3,'neighbours').value:.0f} 組",(3,"neighbours")),
            ("","五檔、二十檔帳戶達標","2 種都要",f"{show(3,'slots').value:.0f} 種",(3,"slots")),
            ("","三種買進阻礙達標","3 種都要",f"{show(3,'fills').value:.0f} 種",(3,"fills")),
            ("4 是不是靠少數股票","拿掉任何一檔，最差的領先","高於 0",zero(show(4,"each").value)+" 點",(4,"each")),
            ("","拿掉貢獻最大五檔的領先","高於 0",zero(show(4,"top5").value)+" 點",(4,"top5"))]
    return table(["問題","檢驗","門檻","結果","過關"],[[*q[:4],"✓" if d.loc[q[4],"passed"] else "✗"] for q in rows])


def single(t):
    d,rows = t[t.period=="all"].set_index("pool"),[]
    for pool in POOL:
        q = d.loc[pool]
        for m,name in (("few","隨機少買"),("late","隨機晚買")):
            rows.append([f"{POOL[pool]}（{q.bought:.0f} 筆）",pct(q["mean"]),name,pct(q[m]),f"{q[m+'_low']:+.2f}% 至 {q[m+'_high']:+.2f}%",f"{100*q[m+'_p']:.1f}%"])
    return table(["每筆平均淨報酬","等拉回買","對照","對照平均","對照的 95% 範圍","對照也能做到"],rows)


def segments(c):
    d,rows = c[c.variant==MAIN].set_index(["segment","mode"]),[]
    for q in SPLIT:
        few,late = d.loc[(q,"few")],d.loc[(q,"late")]
        rows.append([dash(q),zero(few.actual),zero(few.control),zero(late.control),f"{100*few.p:.1f}%",f"{100*late.p:.1f}%"])
    return table(["對 E2 的年化差","等拉回買","隨機少買平均","隨機晚買平均","隨機少買也能做到","隨機晚買也能做到"],rows)


def grid(a, segment):
    t = pick(a,segment)
    return [(band,[t.loc[f"b{band}d{d}"] for d in (10,15,20,30)]) for band in (2,3,4,5)]


def grid_table(a, segment):
    return table(["拉回範圍＼最多等","10 日","15 日","20 日","30 日"],
                 [[f"{band}%",*(zero(q.gain) for q in cells)] for band,cells in grid(a,segment)])


def heat(a, segment):
    """Same table with a colour scale around zero; the frozen rule is outlined."""
    def cell(band,d,q):
        w = min(1.,abs(q.gain)/3.4)
        end = (0,129,106) if q.gain>=0 else (200,121,43)
        tone = [round(255+(c-255)*w) for c in end]
        ink = "#fff" if w>.62 else INK
        line = f";outline:3px solid {INK};outline-offset:-3px" if (band,d)==(3,20) else ""
        return (f'<td style="background:rgb({tone[0]},{tone[1]},{tone[2]});color:{ink};text-align:center{line}" '
                f'title="{q.win:.0f}% 的排序勝過 E2">{zero(q.gain)}</td>')
    rows = "".join(f"<tr><td>{band}%</td>"+"".join(cell(band,d,q) for d,q in zip((10,15,20,30),cells))+"</tr>"
                   for band,cells in grid(a,segment))
    return ('<table class="heat"><thead><tr><th>拉回範圍＼最多等</th>'+"".join(f'<th style="text-align:center">{d} 日</th>' for d in (10,15,20,30))
            +f"</tr></thead><tbody>{rows}</tbody></table>")


def ranges(t):
    """Real rule as a dot over the 95% range of each random control."""
    d = t[t.period=="all"].set_index("pool")
    left,right,lo,hi = 250,740,-4.,7.
    at = lambda v: left+(right-left)*(v-lo)/(hi-lo)
    parts,y = [],54
    for pool in POOL:
        q,top = d.loc[pool],y
        parts.append(f'<text x="8" y="{y+13}" font-weight="700">{POOL[pool]}</text><text x="8" y="{y+35}" fill="#536969">{q.bought:.0f} 筆拉回買進</text>')
        x = at(q["mean"])
        parts.append(f'<path d="M{x:.1f} {y+14}V{y+92}" stroke="{REAL}" stroke-width="2" stroke-dasharray="4 4"/>')
        for n,m in enumerate(s.MODES):
            yy,a,b = y+38+30*n,at(q[m+"_low"]),at(q[m+"_high"])
            name = dict(few="隨機少買",late="隨機晚買")[m]
            parts.append(f'<g><title>{name}：平均 {q[m]:+.2f}%，95% 範圍 {q[m+"_low"]:+.2f}% 至 {q[m+"_high"]:+.2f}%</title>'
                         f'<rect x="{a:.1f}" y="{yy}" width="{b-a:.1f}" height="16" rx="4" fill="{CHANCE}" fill-opacity=".55"/>'
                         f'<path d="M{at(q[m]):.1f} {yy-2}V{yy+18}" stroke="{INK}" stroke-width="2.5"/>'
                         f'<text x="{(a if pool=="E1" else b)+(-10 if pool=="E1" else 10):.1f}" y="{yy+13}" text-anchor="{"end" if pool=="E1" else "start"}">{name} {q[m]:+.2f}%</text></g>')
        parts.append(f'<g><title>等拉回買：平均 {q["mean"]:+.2f}%</title><circle cx="{x:.1f}" cy="{y+9}" r="8" fill="{REAL}"/>'
                     f'<text x="{x+15:.1f}" y="{y+14}" font-weight="700">等拉回買 {q["mean"]:+.2f}%</text></g>')
        y = top+128
    axis = "".join(f'<path d="M{at(v):.1f} 40V{y-24}" stroke="{"#8fa9a4" if v==0 else "#e3ebe8"}"/>'
                   f'<text x="{at(v):.1f}" y="{y-4}" text-anchor="middle" fill="#536969" font-size="13">{"0" if v==0 else f"{v:+d}"}%</text>' for v in range(-4,8,2))
    key = (f'<circle cx="16" cy="15" r="7" fill="{REAL}"/><text x="30" y="20">等拉回買的平均</text>'
           f'<rect x="168" y="8" width="26" height="14" rx="4" fill="{CHANCE}" fill-opacity=".55"/><path d="M181 6V24" stroke="{INK}" stroke-width="2.5"/>'
           '<text x="202" y="20">隨機做法的 95% 範圍與平均</text>')
    return (f'<div class="scroll"><svg viewBox="0 0 860 {y+6}" role="img" aria-label="等拉回買與兩種隨機做法的每筆平均淨報酬">'
            +axis+key+"".join(parts)+"</svg></div>")


def markets(t):
    d,rows = t.set_index(["period","pool"]),[]
    for q in ["all",*P]:
        a,b = d.loc[(q,"E1")],d.loc[(q,"others")]
        rows.append(["全部" if q=="all" else dash(q),f"{pct(a.breakout)}（{a.breakouts:.0f}）",f"{pct(b.breakout)}（{b.breakouts:,.0f}）",
                     zero(a.breakout-b.breakout),pct(a["mean"]),pct(b["mean"])])
    return table(["每筆平均淨報酬","E1 突破隔天買","其他突破隔天買","相差","E1 等拉回買","其他突破等拉回買"],rows)


def market_bars(t):
    d = t.set_index(["period","pool"])
    left,right,lo,hi = 330,800,-4.,6.
    at = lambda v: left+(right-left)*(v-lo)/(hi-lo)
    parts,y = [],44
    for q in P:
        parts.append(f'<text x="8" y="{y+26}" font-weight="700">{dash(q)}</text>')
        for pool,color in (("E1","#00816a"),("others",REAL)):
            v,z,a = d.loc[(q,pool)].breakout,at(d.loc[(q,pool)].breakout),at(0)
            r = 4 if v>=0 else -4
            shape = f"M{a} {y}H{z-r:.1f}Q{z:.1f} {y} {z:.1f} {y+4}V{y+13}Q{z:.1f} {y+17} {z-r:.1f} {y+17}H{a}Z"
            end = f'<text x="{z+8:.1f}" y="{y+14}">' if v>=0 else f'<text x="{z-8:.1f}" y="{y+14}" text-anchor="end">'
            label = "大盤先跌逾一成（E1）" if pool=="E1" else "大盤沒有大跌（其他）"
            parts.append(f'<g><title>{dash(q)} {label}：{v:+.2f}%</title><path d="{shape}" fill="{color}"/>{end}{v:+.2f}%</text></g>')
            y += 21
        y += 18
    axis = "".join(f'<path d="M{at(v):.1f} 34V{y-8}" stroke="{"#8fa9a4" if v==0 else "#e3ebe8"}"/>'
                   f'<text x="{at(v):.1f}" y="{y+10}" text-anchor="middle" fill="#536969" font-size="13">{"0" if v==0 else f"{v:+d}"}%</text>' for v in range(-4,7,2))
    key = "".join(f'<rect x="{u}" y="8" width="13" height="13" rx="3" fill="{c}"/><text x="{u+19}" y="20">{n}</text>'
                  for u,c,n in [(8,"#00816a","大盤先跌逾一成（E1）"),(210,REAL,"大盤沒有大跌（其他突破）")])
    return (f'<div class="scroll"><svg viewBox="0 0 860 {y+18}" role="img" aria-label="大盤先跌與沒跌時，突破隔天買的平均淨報酬">'
            +axis+key+"".join(parts)+"</svg></div>")


def far(d):
    name = lambda q: "低於頸線" if q.low<-1e9 else "高出 10% 以上" if q.high>1e9 else f"高出 {q.low:.0f}–{q.high:.0f}%"
    t = {k:g.reset_index(drop=True) for k,g in d.groupby("pool")}
    return table(["買進前一天收盤","E1 突破","其他突破"],
                 [[name(a),f"{pct(a['mean'])}（{a.breakouts:.0f}）",f"{pct(b['mean'])}（{b.breakouts:,.0f}）"]
                  for (_,a),(_,b) in zip(t["E1"].iterrows(),t["others"].iterrows())])


def stress(a):
    rows = []
    for name,q in [("主設定，十檔",{}),("五檔帳戶",dict(slots=5)),("二十檔帳戶",dict(slots=20)),("開盤漲停視為買不到",dict(fill="limit")),
                   ("買價多付 0.5%",dict(fill="dear")),("改在隔天收盤買",dict(fill="late"))]:
        d = {seg:pick(a,seg,**q).loc[MAIN] for seg in SPLIT}
        rows.append([name,*(zero(d[seg].gain) for seg in SPLIT),f"{d[FULL].win:.1f}%",zero(d[FULL].risk)])
    return table(["對同檔數 E2 的年化差",*map(dash,SPLIT),"2017–26 排序勝出","2017–26 回檔差"],rows)


def accounts(a, segment):
    names = [("E2","正式 E2"),("full","E1 突破隔天買足"),(MAIN,"E1 等拉回買足"),("fail95","跌破 5% 才放棄"),("fail100","收盤跌破頸線就放棄"),
             ("leave5","先離開 5% 才算拉回")]
    t,rows = pick(a,segment),[]
    for v,name in names:
        d = t.loc[v]
        rows.append([name,f"{d.cagr:.2f}%",f"{d.mdd:.2f}%",*([zero(d.gain),f"{d.win:.1f}%",zero(d.risk)] if v!="E2" else ["—"]*3),f"{d.e1:g}",f"{d.displaced:g}"])
    w = pick(a,segment,pool="others")
    for v,name in (("full","其他突破隔天買足"),(MAIN,"其他突破等拉回買足")):
        d = w.loc[v]
        rows.append([name,f"{d.cagr:.2f}%",f"{d.mdd:.2f}%",zero(d.gain),f"{d.win:.1f}%",zero(d.risk),f"{d.e1:g}",f"{d.displaced:g}"])
    b = pd.read_csv(s.r.r11.OUT/"benchmark.csv").set_index("segment").loc[segment]
    rows.append(["0050 含息",f"{b.cagr:.2f}%",f"{b.mdd:.2f}%"]+["—"]*5)
    return table(["帳戶","年化","最大回檔","對 E2 年化差","排序勝出","回檔差","底部成交","未買到 E2"],rows)


def cases(x):
    chosen = [("3376","2025-06-19","一起漲：早買晚買都停利","E1 突破，屬於 2025 年 5 至 7 月那波反彈。"),
              ("2352","2022-07-15","一起跌：等拉回也沒用","E1 突破，屬於 2022 年夏天那波反彈，拉回守住後續跌。"),
              ("3596","2026-05-11","大盤沒大跌的突破","等了 13 個交易日才拉回守住，買進後走弱。")]
    out = []
    for stock,day,tag,note in chosen:
        q = x[(x.stock==stock)&(x.day==day)].iloc[0]
        row = SimpleNamespace(stock=stock,name=q["name"],day=day,period=q.period,neck=q.neck,floor=q.floor,either="held")
        out.append((f"{stock} {q['name']}｜{tag}",candles(row,note)))
    return toggles("case",out)


def render():
    v,t,c,a,x,d,far_same,e,need,near = map(s.read,["verdict","single","controls","accounts","breakouts","distance","chasing","rebounds","needed","recent"])
    before = s.p.read("accounts").query("pool=='all' and exit=='fixed' and funding=='reserve' and segment=='2024-26'").set_index(["variant","omit"]).gain
    year = lambda variant,omit: before[(variant,omit)]
    one = t[t.period=="all"].set_index("pool")
    e1,other = one.loc["E1"],one.loc["others"]
    real = c[c.variant==MAIN].set_index(["segment","mode"])
    main,wide = pick(a).loc[MAIN],pick(a,pool="others")
    wave = near[near.signal.between("2025-05-01","2025-07-31")]
    wave_mean = e[e.start.str[:4].eq("2025")].iloc[0]
    last = near[near.signal.ge("2026")&near.bought.gt(50)]
    summer = e[e.start.str[:4].eq("2022")].sort_values("buys").iloc[-2]
    seen = s.p.read("forward")
    pulls = x[(x.pool=="E1")&(x.wait>0)]
    chase = far_same.set_index("pool")
    top = d[d.low>=10].set_index("pool")
    e1_need = need[need.pool=="E1"].trades
    per_year = len(pulls)/15
    question = v.groupby("question").question_passed.first()
    assert question.to_dict()=={1:True,2:False,3:False,4:True}
    assert e.buys.sum()==e1.bought==134 and len(wave)==wave_mean.buys and (wave.held[wave.bought<50]>=10).all()
    assert last.reason.isin(["target","stop"]).all() and not last.mature.any() and set(near.bought.round())<={0.,100.}
    assert real.loc[("2017-23","few"),"control"]>real.loc[("2017-23","few"),"actual"]
    assert (v[v.question==1].value>.05/22).all() and chase.loc["others","ci_low"]<0<chase.loc["others","ci_high"]
    assert (d.loc[d.groupby("pool")["mean"].idxmin(),"low"]>=10).all() and e1_need.min()/per_year>100
    assert seen.breakout.notna().sum()==7 and seen.pullback.isna().all() and len(seen)==90
    start = f"""# 突破後等拉回再買，真的比較好嗎？

強哥選股研究・第三十七輪　｜　2026-12-23　｜　歷史快照至 2026-12-18

**看不出來，這條線索放掉。** 上輪注意到，全部 E1 突破只等拉回才買，2017–26 年化比正式 E2 高 {main.gain:.2f} 點。這輪先寫定四題檢驗再計算，只過兩題。最關鍵的一題是換到另外 {other.breakouts:,.0f} 次突破：拉回才買平均虧 {-other['mean']:.2f}%，隨機挑同樣筆數、突破隔天就買平均虧 {-other.few:.2f}%，分不出高下。正式 E2 與每晚追蹤都不變。

強哥說突破後拉回頸線是{link("建議加碼做波段的位置","add")}。頻道最新直播仍是 12/17，上輪已經讀過，這輪沒有新的說法，定義完全沿用上輪。

- **E1 突破**：大盤先跌逾一成時出現的右側底部，之後收盤站上頸線，共 {(x.pool=="E1").sum()} 次。大盤指流動科技股等權指數，跌幅從 60 日高點算起。
- **其他突破**：同樣的型態與突破，但大盤沒有跌這麼多，共 {(x.pool=="others").sum():,} 次。從沒用這個拉回定義驗過，當作獨立樣本。
- **拉回**：突破後先有一天收盤高出頸線 3% 以上，之後最低價回到 3% 以內、收盤仍守住頸線，隔天開盤買。最多等 20 個交易日，收盤比頸線低 3% 以上或跌破右腳就放棄。
- **隨機少買**：同一年隨機抽同樣筆數的突破，突破隔天就買。
- **隨機晚買**：同一年、同樣筆數、同樣等待天數，隨機分給當時還沒失效的突破，不管有沒有拉回。

後兩組是這輪的重點。等拉回一定會買得比較少、比較晚，拉回這個條件要真的有用，就得贏過只是少買或晚買。

## 一、四題只過兩題

"""
    second = f"""
「隨機也能做到」是隨機做法的成績不輸給等拉回的比例，越低代表拉回越不像運氣。帳戶抽 {s.DRAWS['account']} 次，單筆抽 {s.DRAWS['trade']:,} 次。事前已寫明，前兩題只要有一題沒過，就放掉這條線索。

## 二、換一批突破，好處就不見了

"""
    third = f"""
- **不是樣本不夠大。** E1 的拉回買比隨機少買多賺 {e1['mean']-e1.few:.2f} 點。其他突破如果也有這個好處，平均應該在 {other.few+e1['mean']-e1.few:.2f}% 左右，會高過隨機範圍的上緣 {other.few_high:.2f}%。實際是 {other['mean']:.2f}%，落在範圍中間。
- **同一天比，也沒有比較好。** 拉回股比同一天還能買的其他突破股平均少賺 {-other.same_gap:.2f} 點，95% 範圍 {other.same_low:+.2f} 至 {other.same_high:+.2f}。
- **同一檔股票，早買晚買差不多。** 後來有拉回的 E1 股票，突破隔天就買平均賺 {e1.same_stocks:.2f}%，等拉回是 {e1['mean']:.2f}%。其他突破是 {other.same_stocks:.2f}% 與 {other['mean']:.2f}%。
- **E1 自己的單筆證據也不足。** 隨機少買與隨機晚買各有 {100*e1.few_p:.1f}% 與 {100*e1.late_p:.1f}% 的機會做到一樣好。

"""
    fourth = f"""
## 三、E1 帳戶為什麼會領先

第 1 題看的是十檔帳戶，E1 的拉回買確實贏過多數隨機做法。拆開來看，原因和拉回本身關係不大。

{segments(c)}

隨機做法只跑 {s.QUICK} 組排序，等拉回也用同樣 {s.QUICK} 組，所以和 200 組的 {main.gain:+.2f} 點略有出入。

- **2017–23 年不用等拉回。** 隨機少買平均就領先 E2 {real.loc[('2017-23','few'),'control']:.2f} 點，比等拉回的 {real.loc[('2017-23','few'),'actual']:.2f} 點還多。
- **2024–26 年贏過隨機，主要是因為 2025 年剛好沒買到。** {wave.signal.min().replace('-','/')} 至 {wave.signal.max()[5:].replace('-','/')} 有 {len(wave)} 次拉回，其中 {(wave.held>=10).sum()} 次出現時十個名額都已經滿了，帳戶只買到 {(wave.bought>50).sum()} 筆，沒有擠掉 E2。突破就買會搶走這些名額：2024–26 年落後 E2 {-year('full','none'):.2f} 點，拿掉 2025 年的突破後只落後 {-year('full','2025'):.2f} 點。
- **2024–26 年贏過 E2，靠的是 2026 年的 {len(last)} 筆。** 其中 {(last.net>0).sum()} 筆停利、{(last.net<0).sum()} 筆停損。拿掉 2026 年的訊號，領先 {year('wait','none'):.2f} 點就變成落後 {-year('wait','2026'):.2f} 點。
- **{e1.bought:.0f} 筆拉回買進只來自 {len(e)} 波反彈。** 訊號相隔超過 40 個交易日才算另一波。同一波常一起漲跌，2025 年那波 {wave_mean.buys:.0f} 筆平均賺 {wave_mean['mean']:.2f}%，2022 年夏天那波 {summer.buys:.0f} 筆平均虧 {-summer['mean']:.2f}%，所以不能當成 {e1.bought:.0f} 次獨立驗證。
- **線索是從 22 種組合裡挑出來的。** 把這點算進去，門檻要從 5% 降到 0.23%，第 1 題的 {100*real.loc[(FULL,'few'),'p']:.1f}% 和 {100*real.loc[(FULL,'late'),'p']:.1f}% 都達不到。

## 四、3% 剛好是最好的一格

下表是 E1 等拉回對 E2 的年化差，單位是百分點。列是離開與拉回共用的範圍，欄是最多等幾天。

"""
    fifth = f"""
- **範圍改成 5%，領先就消失。** 15 組鄰近設定有 {v.set_index('test').value['neighbours']:.0f} 組達標，沒達標的 4 組全是 5%。
- **2024–26 年只有 3% 這一列領先超過 1 點**，2% 和 4% 都不到 0.8 點。

{stress(a)}

檔數、買進阻礙和少數股票這幾項有過關。拿掉任何一檔後至少還領先 {v.set_index('test').value['each']:.2f} 點，拿掉貢獻最大的五檔剩 {v.set_index('test').value['top5']:.2f} 點。不過五檔帳戶 2012–16 年落後 {-pick(a,'2012-16',slots=5).loc[MAIN,'gain']:.2f} 點，回檔也更深。

## 五、有差的是大盤，不是拉回

"""
    sixth = f"""
- **同樣突破頸線，大盤先跌逾一成的平均賺 {e1.breakout:.2f}%，其他時候平均虧 {-other.breakout:.2f}%**，三個期間都差 4 點以上。E1 的大盤條件本來就是早期從同一段歷史挑出來的，所以這是再次確認，不是新證據。
- **在其他突破上等拉回，只是少虧。** 放進十檔帳戶，2017–26 年化落後 E2 的幅度從 {-wide.loc['full','gain']:.2f} 點縮到 {-wide.loc[MAIN,'gain']:.2f} 點。每筆並沒有變好，差別在底部成交從 {wide.loc['full','e1']:g} 筆減到 {wide.loc[MAIN,'e1']:g} 筆。

另外看突破後每個還沒失效的日子，依收盤離頸線多遠分組。括號內是突破次數。

{far(d)}

離頸線一成以上才買，兩批樣本都是最差的一組。但這還不能當成選股條件。改成同一天和離頸線不到 6% 的突破股比，E1 仍差 {-chase.loc['E1','gap']:.1f} 點，其他突破只差 {-chase.loc['others','gap']:.1f} 點，95% 範圍 {chase.loc['others','ci_low']:+.2f} 至 {chase.loc['others','ci_high']:+.2f}，分不出是個股追太高，還是那段時間整個市場都不好。這項同日比較是看完結果後補查的。

## 六、等前瞻名單，也等不到答案

E1 十五年來有 {len(pulls)} 次拉回，平均一年 {per_year:.1f} 次。單筆報酬的標準差是 {e1.sd:.0f} 點，要確認 {need[need.pool=="E1"].gap.min():.1f} 至 {need[need.pool=="E1"].gap.max():.1f} 點的差距，以單邊 5% 誤差、八成把握估算，需要約 {round(e1_need.min(),-2):,.0f} 至 {round(e1_need.max(),-2):,.0f} 筆，得累積一百年以上。截至 12/22，{len(seen)} 筆 E1 前瞻登錄有 {seen.breakout.notna().sum()} 檔突破頸線，還沒有一檔完成拉回，和上輪相同。

所以能用的是歷史上另一批突破，而它的答案是沒有。

## 七、方法、限制與下一步

1. 成本與出場沿用上輪：訊號隔天開盤買，單邊滑價 0.1%、來回稅費 0.6%，成本正負 20% 停利停損，最長 60 日。單筆比較只用突破後有完整 81 個交易日的樣本，E1 有 {e1.breakouts:.0f} 次、其他突破有 {other.breakouts:,.0f} 次。
2. 帳戶先買正式 E2，也就是 AI 硬體股的週線突破，有空位才買底部突破。E2、突破買足、等拉回各 800 組分期結果都逐組重現上輪。關鍵的單筆數字另用舊的模擬程式重算，結果相同。
3. 規則、對照組與門檻都在計算報酬前寫定。看完結果才補的有反彈分波、2024–26 年實際買到哪些，以及離頸線一成以上的同日比較，都不影響過關與否。
4. 其他突破出現在大盤沒有大跌的時候。拉回有可能只在大跌後有用，這輪無法完全排除，但 E1 的 2017–23 年 {t[(t.pool=="E1")&(t.period=="2017-23")].bought.iloc[0]:.0f} 筆拉回買平均 {pct(t[(t.pool=="E1")&(t.period=="2017-23")]["mean"].iloc[0])}，也低於隨機少買的 {pct(t[(t.pool=="E1")&(t.period=="2017-23")].few.iloc[0])}。
5. 同一段歷史已反覆使用多輪，股票池有存續與題材名單偏差。
6. **E1 的買點研究建議到此為止。** 第三十五至三十七輪試過突破買、等回測、分批、等拉回，沒有一種可靠勝出。下一步建議改做第三十二輪列好的[前瞻清單](lin_round32/forward_checklist.md)，先把「電子九業 Q＋三層排序」和「三成後放寬停利」加進每晚登錄。這會改到每晚排程，需要先經你同意。

[事前設計](lin_round37/design.md) · [上一輪](lin_round36_20261223.md) · [門檻](lin_round37/verdict.csv) · [單筆比較](lin_round37/single.csv) · [帳戶對照](lin_round37/controls.csv) · [全部帳戶](lin_round37/accounts.csv) · [逐筆突破](lin_round37/breakouts.csv)

[反彈分波](lin_round37/rebounds.csv) · [近期實際買到](lin_round37/recent.csv) · [離頸線距離](lin_round37/distance.csv) · [同日比較](lin_round37/chasing.csv) · [隨機抽樣](lin_round37/draws.csv) · [所需筆數](lin_round37/needed.csv) · [個股貢獻](lin_round37/share.csv) · [逐組排序](lin_round37/seeds.csv)

於 backend 目錄使用研究快照、第十一輪快取與第三十四至三十六輪輸出重現，四個程序約兩分鐘。

    python -X utf8 research_lin_round37.py --workers 4
    python -X utf8 research_lin_round37_results.py
    python -X utf8 research_lin_round37_html.py
    python -X utf8 -m unittest tests.test_research_lin_round37
"""
    appendix = "\n## 附表・分期帳戶\n\n「未買到 E2」是名額或資金被佔而錯過的正式 E2 筆數。\n"+"".join(f"\n### {dash(q)}\n\n"+accounts(a,q)+"\n" for q in SPLIT)
    grids = "".join(f"### {dash(q)}\n\n{grid_table(a,q)}\n\n" for q in (FULL,"2024-26"))
    REPORT.with_suffix(".md").write_text(start+verdict(v)+"\n"+second+single(t)+"\n"+third+fourth+grids+fifth+markets(t)+"\n"+sixth+appendix,encoding="utf8")
    heats,css = toggles("grid",[(dash(q),heat(a,q)) for q in SPLIT])
    charts,css2 = cases(x)
    periods,css3 = toggles("period",[(dash(q),MD.render(accounts(a,q))) for q in SPLIT])
    body = (MD.render(start+verdict(v)+"\n"+second)+ranges(t)+MD.render(single(t)+"\n"+third+"### 三個實例\n\n第 1 筆是突破隔天買，第 2 筆是拉回才買。")+charts
            +MD.render(fourth)+heats+MD.render(fifth)+market_bars(t)+MD.render(markets(t)+"\n"+sixth)
            +MD.render("## 附表・分期帳戶\n\n「未買到 E2」是名額或資金被佔而錯過的正式 E2 筆數。")+periods)
    body = body.replace("<table",'<div class="scroll"><table').replace("</table>","</table></div>")
    style = STYLE+css+css2+css3+("svg{font:15px system-ui,\"Microsoft JhengHei\",sans-serif;fill:#1b4042;min-width:640px;width:100%}"
                                 "aside{margin:20px 0}strong{font-weight:700}.heat{table-layout:fixed;min-width:460px}.heat td{font-size:16px;padding:12px 8px}")
    REPORT.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 37｜突破後等拉回再買</title><style>'
        +style+"</style><body><main>"+body+"</main></body></html>",encoding="utf8")


if __name__=="__main__":
    render()
