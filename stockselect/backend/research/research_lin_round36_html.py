"""Round 36 standalone report. Every figure comes from the saved tables or the frozen price snapshot."""
import numpy as np
import pandas as pd
from research_lin_round21_html import MD,STYLE,table
from research_lin_round35_html import toggles
import research_lin_round36 as s

REPORT = s.OUT.parent/"lin_round36_20261223"
FULL,P = s.r.FULL,s.r.P
LABEL = dict(E2="正式 E2",full="突破買足",wait="等拉回買足",base="只買半格",half="半半，拉回補",third="三七，拉回補",
             either="半半，續強也補",cut="半半，先砍加碼單",wait_loose="等回測買足",half_loose="半半，回測補",
             third_loose="三七，回測補",either_loose="半半，回測或續強補")
ORDER = ["E2","full","wait","base",*s.MAIN]
PATH = dict(away="一直沒拉回",pullback="拉回守住",failed="跌破頸線逾 3%",near="貼著頸線走",missing="期間缺價")
REASON = dict(stop="停損",gap_stop="跳空停損",target="停利",gap_target="跳空停利",time="到期",open="持有中",bear_exit="先砍加碼單")
STATE = dict(away="已離開頸線，等拉回",near="剛突破，仍貼近頸線",waiting="還在頸線下",pullback="拉回守住",broken="已失效")
FIRST,SECOND,INK = "#00816a","#c8792b","#163c43"
TALK = dict(add=("LFDXETOs4rY",1952),chase=("4M-WlVG-qsg",1431),trim=("x6Z0OI2vD6A",55),neck=("7w9q4gPdaQE",330))


def link(text, key):
    video,sec = TALK[key]
    return f"[{text}](https://www.youtube.com/watch?v={video}&t={sec}s)"


def pick(a, pool="higher", how="fixed", funding="reserve", omit="none", segment=FULL):
    t = a[(a.pool==pool)&(a.exit==how)&(a.funding==funding)&(a.omit==omit)&(a.segment==segment)]
    return t.set_index("variant")


def zero(v, digits=2):
    """Signed text without a negative zero."""
    return f"{0. if abs(v)<.5*10**-digits else v:+.{digits}f}"


def accounts(a, segment):
    t,rows = pick(a,segment=segment),[]
    for v in ORDER:
        d = t.loc[v]
        e2 = [zero(d.gain),zero(d.risk)] if v!="E2" else ["—"]*2
        full = [zero(d.f_gain),f"{d.f_win:.1f}%"] if v not in ("E2","full") else ["—"]*2
        rows.append([LABEL[v],f"{d.cagr:.2f}%",f"{d.mdd:.2f}%",*e2,*full,f"{d.e1:g}",f"{d.adds:g}",f"{d.displaced:g}"])
    b = pd.read_csv(s.r.r11.OUT/"benchmark.csv").set_index("segment").loc[segment]
    rows.append(["0050 含息",f"{b.cagr:.2f}%",f"{b.mdd:.2f}%"]+["—"]*7)
    return table(["買法","年化","最大回檔","對 E2 年化差","對 E2 回檔","對買足年化差","勝過買足","底部成交","補碼成交","未買到 E2"],rows)


def verdict(v, a):
    mark = lambda ok: "✓" if ok else "✗"
    t,rows = v.set_index("variant"),[]
    for name in s.MAIN:
        d = t.loc[name]
        gains = [pick(a,segment=q).loc[name,"gain"] for q in P]
        why = [] if d.e2_gain and d.e2_win else ["年化"]
        why += [] if d.e2_risk else ["回檔加深"]
        why += [q.replace("-","–")+" 落後" for q,g in zip(P,gains) if g < -s.EPS]
        rows.append([LABEL[name],"✓" if not why else "✗ "+"、".join(why),mark(d.full_gain),mark(d.full_risk),
                     mark(d.no_two),mark(d.wide),"通過" if d.passed else "未過"])
    return table(["買法","對 E2 四項","年化高於買足","回檔不比買足深","移除兩檔仍勝買足","放寬樣本仍勝買足","結果"],rows)


def path_table(x):
    m,rows = x[x.higher & x.mature_fixed],[]
    for kind in PATH:
        g = m[m.path==kind]
        pull,chase,cut = (g[f"{v}_fixed_add"].dropna() for v in ("half","either","cut"))
        chase = g.loc[g.either.eq("strong"),"either_fixed_add"].dropna()
        show = lambda q: f"{q.mean():+.2f}%（{len(q)}）" if len(q) else "—"
        rows.append([PATH[kind],len(g),f"{g.full_fixed.mean():+.2f}%",show(pull),show(chase),show(cut)])
    return table(["突破後走勢","筆數","突破買的第一筆","拉回才買","續強追買","拉回買，跌破先砍"],rows)


def bars(x):
    """First lot against every kind of second lot by hindsight path; each bar carries its value and count."""
    m = x[x.higher & x.mature_fixed]
    data = []
    for kind in ("away","pullback","failed"):
        g = m[m.path==kind]
        later = [("拉回才買",g.half_fixed_add),("拉回才買，跌破先砍",g.cut_fixed_add),
                 ("續強才追",g.loc[g.either.eq("strong"),"either_fixed_add"])]
        data.append((kind,len(g),[("突破買的第一筆",g.full_fixed.mean(),FIRST)]
                     +[(f"{name}（{q.count()} 筆）",q.mean(),SECOND) for name,q in later if q.count()]))
    rest = len(m)-sum(n for _,n,_ in data)
    left,right,lo,hi = 330,810,-6.,12.
    at = lambda v: left+(right-left)*(v-lo)/(hi-lo)
    parts,y = [],44
    for kind,n,lots in data:
        parts.append(f'<text x="8" y="{y+13}" font-weight="700">{PATH[kind]}（{n} 筆）</text>')
        y += 27
        for name,v,color in lots:
            a,z,r = at(0),at(v),4
            if v>=0:
                shape = f"M{a} {y}H{z-r}Q{z} {y} {z} {y+r}V{y+16-r}Q{z} {y+16} {z-r} {y+16}H{a}Z"
            else:
                shape = f"M{a} {y}H{z+r}Q{z} {y} {z} {y+r}V{y+16-r}Q{z} {y+16} {z+r} {y+16}H{a}Z"
            tip = f'<text x="{z+7}" y="{y+13}">' if v>=0 else f'<text x="{z-7}" y="{y+13}" text-anchor="end">'
            parts.append(f'<g><title>{PATH[kind]}：{name}平均淨報酬 {v:+.2f}%</title><rect x="0" y="{y-4}" width="860" height="24" fill="none" pointer-events="all"/>'
                         f'<text x="28" y="{y+13}" fill="#536969">{name}</text><path d="{shape}" fill="{color}"/>{tip}{v:+.2f}%</text></g>')
            y += 24
        y += 14
    grid = "".join(f'<path d="M{at(v)} 34V{y-8}" stroke="{"#8fa9a4" if v==0 else "#dfe8e5"}"/>'
                   f'<text x="{at(v)}" y="{y+10}" text-anchor="middle" fill="#536969" font-size="13">{v:+d}%</text>'.replace("+0%","0%")
                   for v in (-5,0,5,10))
    key = "".join(f'<rect x="{u}" y="8" width="13" height="13" rx="3" fill="{c}"/><text x="{u+19}" y="20">{n}</text>'
                  for u,c,n in [(8,FIRST,"第一筆"),(96,SECOND,"第二筆（補碼）")])
    return (f'<div class="scroll"><svg viewBox="0 0 860 {y+18}" role="img" aria-label="依突破後走勢比較第一筆與補碼的平均淨報酬">'
            +key+grid+"".join(parts)+f"</svg></div><p>長條是平均淨報酬。另有 {rest} 筆走勢歸不進這三類，列在下表。</p>")


def candles(row, note):
    """Raw path of one breakout. Numbered circles are lots: filled when bought, hollow when sold."""
    key = "2012-16" if row.period=="2012-16" else FULL
    b,_,_ = s.load(key)
    j,k = b.c.columns.get_loc(row.stock),b.index.get_loc(pd.Timestamp(row.day))
    q = s.plan(s.f.g.market_arrays(b),b.c.ffill().to_numpy(),b.l.to_numpy(),b.c.to_numpy(),k,j,row.neck,row.floor,
               "either","fixed")
    lots = [z for z in (q["first"],q["second"]) if z]
    lo,hi = k-4,min(len(b),max(z["exit"] for z in lots)+4)
    o,h,l,c = (b[v].iloc[lo:hi,j].to_numpy() for v in "ohlc")
    bottom,top = min(np.nanmin(l),row.neck)*.95,max(np.nanmax(h),row.neck)*1.05
    step = 735/(len(c)-1)
    x = lambda i: 72+step*(i-lo)
    y = lambda v: 48+236*(top-v)/(top-bottom)
    wide = min(14,max(3,step*.62))
    parts = [f'<svg viewBox="0 0 860 334" role="img" aria-label="{row.stock} {row.name} 還原日線、頸線與買賣點">']
    for v in np.linspace(bottom,top,5):
        parts.append(f'<path d="M60 {y(v):.1f}H825" stroke="#e1eae7"/><text x="52" y="{y(v)+5:.1f}" text-anchor="end">{v:.1f}</text>')
    parts.append(f'<path d="M60 {y(row.neck):.1f}H825" stroke="#8c640d" stroke-width="1.5" stroke-dasharray="6 4"/>')
    every = max(1,round(len(c)/8))
    for n in range(len(c)):
        i = lo+n
        date = b.index[i].strftime("%m/%d")
        if n%every==0 and n+every/2<len(c) or n==len(c)-1:
            parts.append(f'<text x="{x(i):.1f}" y="311" text-anchor="middle">{date}</text>')
        if not np.isfinite([o[n],h[n],l[n],c[n]]).all():
            continue
        color = "#b64339" if c[n]>=o[n] else "#00816a"
        parts.append(f'<g><title>{date}　開 {o[n]:.2f}　高 {h[n]:.2f}　低 {l[n]:.2f}　收 {c[n]:.2f}</title>'
                     f'<path d="M{x(i):.1f} {y(l[n]):.1f}V{y(h[n]):.1f}" stroke="{color}" stroke-width="1.5"/>'
                     f'<rect x="{x(i)-wide/2:.1f}" width="{wide:.1f}" y="{y(max(o[n],c[n])):.1f}" '
                     f'height="{max(2,abs(y(o[n])-y(c[n]))):.1f}" fill="{color}"/></g>')
    signals = [(k,"突破")]+([(q["second"]["entry"]-1,"續強" if row.either=="strong" else "拉回守住")] if q["second"] else [])
    for i,text in signals:
        parts.append(f'<text x="{x(i):.1f}" y="22" text-anchor="middle" font-weight="700">{text}</text>'
                     f'<path d="M{x(i):.1f} 28V{y(h[i-lo])-4:.1f}" stroke="{INK}" stroke-dasharray="3 3"/>')
    for n,z in enumerate(lots,1):
        ends = [(z["entry"],True)]+([(z["exit"],False)] if z["reason"]!="open" else [])
        for i,buying in ends:
            yy = min(286,y(l[i-lo])+17) if buying else max(40,y(h[i-lo])-17)
            parts.append(f'<g><title>第 {n} 筆{"買進" if buying else "賣出"} {b.index[i].strftime("%Y/%m/%d")}</title>'
                         f'<circle cx="{x(i):.1f}" cy="{yy:.1f}" r="10" fill="{INK if buying else "#fff"}" stroke="{INK if not buying else "#fff"}" stroke-width="2"/>'
                         f'<text x="{x(i):.1f}" y="{yy+5:.1f}" text-anchor="middle" font-size="13" font-weight="700" '
                         f'fill="{"#fff" if buying else INK}">{n}</text></g>')
    parts.append("</svg>")
    trades = "；".join(f'第 {n} 筆 {b.index[z["entry"]].strftime("%m/%d")} 買、{b.index[z["exit"]].strftime("%m/%d")} '
                      f'{REASON[z["reason"]]} {100*(z["path"][-1]-1):+.2f}%' for n,z in enumerate(lots,1))
    return (f'<p>{note}{trades}。虛線是頸線 {row.neck:.2f} 元，圓圈數字代表第幾筆，實心買進、空心賣出。</p>'
            '<div class="scroll">'+"".join(parts)+"</div>")


def cases(x):
    chosen = [("2317","2012-01-18","追高補碼虧損","突破後一路沒拉回，滿五日才確認續強，補碼買在更高的位置。"),
              ("3481","2012-11-28","追高補碼獲利","同樣沒拉回，這次補碼後繼續漲到停利。"),
              ("2355","2026-11-12","拉回守住","突破後拉回頸線附近守住，第一筆先被停損，第二筆停利。"),
              ("2474","2025-05-14","跌破頸線","突破三天後收盤跌破頸線 3% 以上，不再補碼。")]
    out = []
    for stock,day,tag,note in chosen:
        row = x[(x.stock==stock)&(x.day==day)&x.higher].iloc[0]
        out.append((f"{stock} {row['name']}｜{tag}",candles(row,note)))
    return toggles("case",out)


def definitions(a, x):
    m,rows = x[x.higher],[]
    for name,v,col in [("上輪回測：回到頸線 3% 內就算","wait_loose","loose_days"),("本輪拉回：先離開 3% 再回來","wait","wait_days")]:
        d,cut = pick(a).loc[v],pick(a,omit="old").loc[v]
        days = m[col].dropna()
        rows.append([name,f"{len(days)}／{len(m)}",f"{(days==1).sum()}（{100*(days==1).mean():.0f}%）",f"{d.cagr:.2f}%",
                     zero(d.f_gain),zero(cut.f_gain)])
    return table(["「等到再買足」的定義","等到筆數","隔天就觸發","年化","對突破買足","移除兩檔後"],rows)


def losses(t):
    d,rows = t[(t.pool=="higher")&(t.exit=="fixed")&(t.period=="all")].set_index("variant"),[]
    for v in ["full","wait","base",*s.MAIN]:
        q = d.loc[v]
        rows.append([LABEL[v],f"{q.day_mean:+.2f}%",*(["—"]*2 if v=="full" else [zero(q.gap),f"{q.low:+.2f} 至 {q.high:+.2f}"]),
                     f"{q.loss15:.1f}%",f"{q.worst:.2f}%",f"{q.used:.0f}%"])
    return table(["買法","平均淨報酬","對買足差","95% 範圍","虧損逾 15%","最差一成平均","平均投入"],rows)


def sensitivity(a):
    sets = [pick(a),pick(a,omit="old"),pick(a,pool="all"),pick(a,how="run"),pick(a,funding="free")]
    loose = lambda t,v: zero(t.loc[v,"f_gain"]) if v in t.index else "—"
    names = s.MAIN+["half_loose","third_loose","either_loose"]
    return table(["對突破買足的年化差","主設定","移除敬鵬與定穎投控","全部 E1 突破","讓獲利跑","不預留補碼款"],
                 [[LABEL[v],*(loose(t,v) for t in sets)] for v in names])


def wide(a):
    rows = []
    for q in [*P,FULL]:
        t = pick(a,pool="all",segment=q)
        d = t.loc["wait"]
        rows.append([q.replace("-","–"),*(f"{t.loc[v,'cagr']:.2f}%" for v in ("E2","full","wait")),zero(d.gain),f"{d.win:.1f}%",
                     zero(d.risk),f"{d.e1:g}",f"{d.displaced:g}／{t.loc['full','displaced']:g}"])
    return table(["期間","正式 E2","突破買足","只等拉回","拉回對 E2","排序勝出","回檔差","底部成交","未買到 E2（拉回／買足）"],rows)


def names(y):
    d = y[y.breakout.notna()].sort_values("to_neck",ascending=False)
    return table(["股票","登錄日","登錄動作","突破日","頸線","12/22 收盤","距頸線","狀態"],
                 [[q.stock+" "+q.name,q.signal[5:].replace("-","/"),"買進" if q.action=="buy" else "跳過",q.breakout[5:].replace("-","/"),
                   f"{q.neck:,.2f}",f"{q.close:,.2f}",f"{q.to_neck:+.2f}%",STATE[q.state]]
                  for q in d.rename(columns={"name":"title"}).assign(name=d.name).itertuples(index=False)])


def render():
    a,v,t,x,z,y = map(s.read,["accounts","verdict","plans","events","second","forward"])
    main,old,every = pick(a),pick(a,omit="old"),pick(a,pool="all")
    gaps = main.loc[s.MAIN,"f_gain"]
    ev = t[(t.pool=="higher")&(t.exit=="fixed")&(t.period=="all")].set_index("variant")
    m = x[x.higher & x.mature_fixed]
    away = m[m.path=="away"]
    chase = away.loc[away.either.eq("strong"),"either_fixed_add"]
    strong = m[m.either.eq("strong") & m.either_fixed_add.notna()]
    pull,far_pull = (q[q.half_fixed_add.notna()] for q in (m,x[x.mature_fixed]))
    sold = m[m.cut_fixed_sold.eq(True)]
    adds = m.cut_fixed_add.notna().sum()
    less = a[(a.pool=="all")&(a.omit=="old")&(a.variant=="wait")].set_index("segment")
    last = pick(a,pool="all",segment="2024-26").loc["wait"]
    years = a[(a.pool=="all")&(a.variant=="wait")&(a.segment==FULL)&a.omit.str.fullmatch(r"\d{4}")]
    big = t[(t.exit=="run")&(t.period=="all")&(t.variant=="full")].set_index("pool")
    late = y.state.eq("waiting").sum()
    free = pick(a,funding="free")
    assert v.passed.sum()==0 and (main.loc[s.MAIN,"f_win"]==0).all() and len(chase)==len(away)
    assert ((free.cagr-main.cagr).abs().loc[s.MAIN]<.01).all() and (free.adds==main.adds.reindex(free.index)).all()
    assert every.cagr.idxmax()=="wait" and ev.loc[s.MAIN,"loss15"].idxmin()=="cut"
    assert (pick(a,omit="no2355").loc[s.MAIN,"f_risk"].abs()<s.EPS).all()
    start = f"""# 突破後分批買，能兼顧噴出和拉回嗎？

強哥選股研究・第三十六輪　｜　2026-12-23　｜　歷史快照至 2026-12-18，前瞻名單至 12/22

**不能。四種分批買法的年化都低於突破隔天一次買足，也都沒有通過事前門檻。** 2017–26 年十檔帳戶，突破買足的年化中位數是 {main.loc['full','cagr']:.2f}%，分批落在 {main.loc[s.MAIN,'cagr'].min():.2f}% 至 {main.loc[s.MAIN,'cagr'].max():.2f}%。突破買足上輪也沒過門檻，正式 E2 與每晚追蹤都維持不變。

這輪重讀 10 月以來 38 場直播字幕，把強哥的說法改寫成可以檢驗的規則。他說突破後拉回頸線是{link("建議加碼做波段的位置","add")}，{link("連四天漲停的股票不要追","chase")}，股票不夠強就{link("先賣加碼單、留底倉","trim")}，{link("跌破頸線要跳出來","neck")}。買幾成、等幾天、跌多少才算破，他沒有給數字，都是研究設定。

- **拉回**：突破後先有一天收盤高出頸線 3% 以上，之後最低價回到 3% 以內、收盤仍守住頸線。
- **續強**：突破滿五個交易日還沒拉回，收盤又創突破以來新高。
- **失效**：收盤跌破頸線超過 3%，或跌破右腳低點，不再補碼。突破後最多等 20 個交易日。

底部候選沿用上輪，取自 E1 右側底部訊號：右腳形成當天等權科技創 60 日新低，個股右腳卻高於左腳，共 {len(x[x.higher])} 筆突破。帳戶每天先買正式 E2，也就是 AI 硬體股的週線突破，有空位才買底部突破。

## 一、十檔帳戶，分批都輸給買足

半半是突破買五成、拉回補五成，三七是先買三成、拉回補七成。差額單位都是百分點，先用同一組排序相減，再取 200 組的中位數。回檔差為負代表跌得更深。

"""
    after = f"""
- **四種分批對買足的年化差是 {gaps.max():+.2f} 至 {gaps.min():+.2f} 點**，200 組排序沒有一組勝出。
- **資金少用了，名額沒有省。** 先買三成或五成，一樣佔掉一檔的位置。因為名額或資金被佔而沒買到的 E2，買足是 {main.loc['full','displaced']:g} 筆，分批都是 {main.loc['half','displaced']:g} 筆。
- **最大回檔的改善只來自敬鵬。** 半半的配對回檔比買足淺 {main.loc['half','f_risk']:.2f} 點，拿掉敬鵬這一筆後差距歸零。

{verdict(v,a)}

兩檔指上輪左右結論的敬鵬與定穎投控。放寬樣本是改用全部 E1 突破，共 {len(x)} 筆。

## 二、補碼的錢，平均輸給第一筆

把 {len(m)} 筆有完整觀察期的突破，依事後走勢分類。分批的平均報酬是兩筆的加權平均，沒補到的部分算零。所以補碼要比第一筆更賺，分批才可能贏過買足。

"""
    detail = f"""
括號內是補碼成交筆數。走勢分類用到事後資料，突破當天無法得知。

- **直接噴出的股票，要靠第一筆賺。** {len(away)} 筆一直沒拉回，突破就買平均賺 {away.full_fixed.mean():.2f}%，等續強才追平均虧 {-chase.mean():.2f}%。全部 {len(strong)} 筆續強追買合計也是虧 {-strong.either_fixed_add.mean():.2f}%，同樣股票突破就買賺 {strong.full_fixed.mean():.2f}%。這和強哥「不要追」的方向一致，也代表事後追補救不了一開始買太少。
- **拉回買沒有比較划算。** {len(pull)} 筆拉回守住的股票，突破就買平均賺 {pull.full_fixed.mean():.2f}%，拉回才買賺 {pull.half_fixed_add.mean():.2f}%。放寬到全部 E1 突破則相反，第六節再談。
- **假突破平均沒有賠錢。** {len(m[m.path=='failed'])} 筆跌破頸線逾 3% 的突破，照原停損停利持有仍平均賺 {m[m.path=='failed'].full_fixed.mean():.2f}%，少買並沒有省到虧損。

"""
    third = f"""
## 三、分批換到的是較小的單筆虧損

以下按突破日等權，未投入的部分以零報酬計。95% 範圍是按突破年份重抽 5,000 次的結果。

{losses(t)}

**四種分批裡，先砍加碼單最能擋住大虧。** 虧損逾 15% 的比例從 {ev.loc['full','loss15']:.1f}% 降到 {ev.loc['cut','loss15']:.1f}%，代價是 {adds} 筆補碼中有 {len(sold)} 筆提早賣出，平均 {sold.cut_fixed_add.mean():.2f}%。這 {len(sold)} 筆若照原規則抱著，平均是 {sold.half_fixed_add.mean():.2f}%，其中 {(sold.half_fixed_add>0).sum()} 筆最後會賺錢。

## 四、更正上一輪的「等回測」

上輪唯一過關的是「等回測守住」。這次檢查觸發日期，發現突破當天收盤的中位數只比頸線高 {x[x.higher].above.median():.1f}%，本來就在回測範圍內，所以多數隔天就觸發，實際上只是**多等一天**。

{definitions(a,x)}

改成先離開、再回來的真正拉回，主樣本就輸給突破買足。上輪的「等回測」不能再當成等拉回有效的證據，之後觀察建議改用本輪的拉回定義。

## 五、換個條件，結論一樣嗎？

{sensitivity(a)}

- **回測版的分批略勝買足，靠的仍是兩檔股票。** 移除敬鵬與定穎投控後，三種都由正轉負。
- **放寬到全部 E1 突破**，半半與三七略勝買足，但買足在這個樣本只有 {every.loc['full','cagr']:.2f}%，三者都低於正式 E2 的 {every.loc['E2','cagr']:.2f}%。
- **讓獲利跑**是取消兩成停利，改用高點回落 15% 出場。底部突破很少變成大波段，主樣本 {int(big.loc['higher','n'])} 筆在 120 日內沒有一筆淨賺五成，全部 {int(big.loc['all','n'])} 筆也只有 {big.loc['all','big']:.1f}%。
- **補碼款要不要先留著，幾乎沒有差別。** 兩種做法的補碼筆數相同，年化差距不到 0.01 點。

## 六、意外發現：全部 E1 突破，只等真正拉回

「等拉回買足」原本只是對照組。在主樣本它比買足差，放寬到全部 E1 突破後，2017–26 年的年化卻是各種買法中最高的。

{wide(a)}

- **它佔的名額少，單筆報酬也沒變差。** 底部成交 {every.loc['wait','e1']:g} 筆，比買足少 {every.loc['full','e1']-every.loc['wait','e1']:g} 筆，同時少擠掉 {every.loc['full','displaced']-every.loc['wait','displaced']:g} 筆 E2。{len(far_pull)} 筆拉回守住的突破，拉回才買平均賺 {far_pull.half_fixed_add.mean():.2f}%，同樣股票突破就買是 {far_pull.full_fixed.mean():.2f}%。
- **全期領先不靠單一年份，近期領先則有一半以上靠兩檔股票。** 逐一拿掉每個觸發年份，2017–26 年對 E2 仍領先 {years.gain.min():.2f} 至 {years.gain.max():.2f} 點，拿掉敬鵬與定穎投控也領先 {less.gain[FULL]:.2f} 點。但 2024–26 年移除這兩檔後，領先從 {last.gain:.2f} 縮到 {less.gain['2024-26']:.2f} 點，只有 {less.win['2024-26']:.0f}% 的排序勝出。
- **還不能採用。** 這是看完結果才注意到的對照組，2012–16 年落後 E2 {-pick(a,pool='all',segment='2012-16').loc['wait','gain']:.2f} 點，也和主樣本的結論相反。需要另外事先寫定條件，再檢驗一次。

## 七、前瞻名單走到哪裡了？

截至 12/22 收盤，90 筆 E1 前瞻登錄有 {len(y)-late} 檔收盤突破頸線，其餘 {late} 檔還在頸線下。{len(y)-late} 檔都不屬於主樣本，目前沒有任何一檔完成拉回。這裡只記錄狀態，不是買進建議。

{names(y)}

## 八、方法、限制與下一步

1. 成本、出場與帳戶沿用上輪。每筆各自以成本正負 20% 停利停損，最長 60 日，單邊滑價 0.1%、來回稅費 0.6%。訊號隔天開盤買，買不到不補追。主出場需有突破後完整 81 個交易日，讓獲利跑需 121 日。
2. 一檔佔一格，總額在第一筆進場時固定為前日權益的十分之一。補碼款先保留，取消後隔天釋出。第一筆在補碼前已出場就不補。正式 E2、突破買足和上輪等回測各 800 組分期結果，都已逐組重現上輪。
3. 事前門檻有三組。對 E2 須年化較高、至少 75% 排序勝出、回檔不加深、三個分期都不落後。對突破買足須年化較高且回檔不加深。移除兩檔和放寬樣本後，仍須勝過買足。
4. 最近一期主樣本只有三筆突破，其中一筆有完整觀察期。200 組排序共用同一段行情，股票池也有存續與題材名單偏差，這批歷史資料已反覆使用多輪。直播字幕是中文口語的自動英譯，可能有誤。
5. 下一輪建議專門檢驗「全部 E1 突破，只等真正拉回」：先寫定條件，再看 3% 與 20 日附近的設定、五檔與二十檔帳戶、開盤買不到的情況，並把 12/22 起的前瞻名單納入對照。

[事前設計](lin_round36/design.md) · [上一輪](lin_round35_20261223.md) · [直播索引](lin_round13/rules_catalog.md) · [逐筆突破](lin_round36/events.csv) · [單筆分布](lin_round36/plans.csv) · [走勢分類](lin_round36/paths.csv) · [補碼明細](lin_round36/second.csv)

[帳戶彙總](lin_round36/accounts.csv) · [逐組排序](lin_round36/seeds.csv) · [門檻](lin_round36/verdict.csv) · [近期交易](lin_round36/recent.csv) · [前瞻狀態](lin_round36/forward.csv)

於 backend 目錄使用研究快照、第十一輪快取與第三十四、三十五輪輸出重現。前瞻狀態需另外指定桌面主目錄，只會讀取。

    python -X utf8 research_lin_round36.py
    python -X utf8 research_lin_round36_results.py
    python -X utf8 research_lin_round36_forward.py --forward-root <桌面主目錄>/stockselect/backend
    python -X utf8 research_lin_round36_html.py
    python -X utf8 -m unittest tests.test_research_lin_round36
"""
    appendix = "\n## 附表・分期帳戶\n"+"".join(f"\n### {q.replace('-','–')}\n\n"+accounts(a,q)+"\n" for q in P)
    REPORT.with_suffix(".md").write_text(start+"### 2017–26\n\n"+accounts(a,FULL)+"\n"+after+path_table(x)+"\n"+detail+third+appendix,
                                         encoding="utf8")
    periods,css = toggles("period",[(q.replace("-","–"),MD.render(accounts(a,q))) for q in [FULL,*P]])
    charts,css2 = cases(x)
    body = MD.render(start)+periods+MD.render(after)+bars(x)+MD.render(path_table(x)+"\n"+detail+"\n### 四種走勢的實例\n")+charts+MD.render(third)
    body = body.replace("<table>",'<div class="scroll"><table>').replace("</table>","</table></div>")
    style = STYLE+css+css2+("svg{font:15px system-ui,\"Microsoft JhengHei\",sans-serif;fill:#1b4042;min-width:640px;width:100%}"
                            "aside{margin:20px 0}strong{font-weight:700}")
    REPORT.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 36｜突破後分批買</title><style>'
        +style+"</style><body><main>"+body+"</main></body></html>",encoding="utf8")


if __name__=="__main__":
    render()
