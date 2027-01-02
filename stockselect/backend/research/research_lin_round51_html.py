"""Round 51. Generate Markdown and a self-contained page from the saved results."""
import numpy as np
import pandas as pd
import research_lin_round39_html as old
import research_lin_round51 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS, point

REPORT = q.OUT.parent/"lin_round51_20261224"
BLUE,ORANGE,GRAY = "#2a78d6","#c8792b","#6f8583"
NAMES = {"2012–16":"2012–16","2017–23":"2017–23","2024–25":"2024–2025/05","2017–25":"2017–2025/06"}
MORE = """td:nth-child(2),th:nth-child(2){text-align:right!important}.rows{padding:16px 20px}.rows figcaption+p{margin-bottom:14px}
.row{grid-template-columns:190px 1fr 62px}.row s{background:#2a78d6}.row i em{border-color:#2a78d6;background:#2a78d6}.row u{background:#d5dfdc}.row u.zero{background:#5d7f79}
.row.off s{background:#6f8583}.row.off i em{border-color:#6f8583;background:white}.row b{font-variant-numeric:tabular-nums}.head b{font-size:13px;color:#526c6e}
.traits .row{grid-template-columns:190px 58px 1fr 56px}.traits .row span+b{text-align:center}
.words td{white-space:normal}.words td:nth-child(2),.words th:nth-child(2){text-align:center!important}.words td:nth-child(n+3),.words th:nth-child(n+3){text-align:left!important}
.words td:first-child{min-width:190px}.words td:nth-child(n+3){min-width:260px}
.plot{position:relative;height:290px;margin:18px 128px 40px 40px;font-size:13px}.plot svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}.plot path{fill:none;stroke-width:2;vector-effect:non-scaling-stroke;stroke-linejoin:round}
.plot span{position:absolute;white-space:nowrap;color:#526c6e}.plot hr{position:absolute;left:0;right:0;margin:0;border:0;border-top:1px solid #d5dfdc}.plot .x{top:100%;margin-top:6px;transform:translateX(-50%)}
.plot .y{right:100%;margin-right:8px;transform:translateY(-50%)}.plot .end{left:100%;margin-left:10px;transform:translateY(-50%);color:#17363b;line-height:1.3}.plot .end em{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px}
@media(max-width:600px){.row{grid-template-columns:1fr 62px}.traits .row{grid-template-columns:1fr 44px 56px}.traits .row i{grid-area:2/1/3/4}.head i:empty,.head span:empty,.head b:empty{display:none!important}.traits .head b{grid-row:1;grid-column:2}.traits .head b:last-child{grid-column:3}.words td:first-child{min-width:112px}.words td:nth-child(n+3){min-width:210px}.plot{margin-right:112px;margin-left:40px}}"""


def axis(low, high, marks):
    at = lambda v: f"{100*(v-low)/(high-low):.1f}%"
    grid = "".join(f'<u{" class=zero" if not v else ""} style="left:{at(v)}"></u>' for v in marks)
    return at,grid,"".join(f'<small style="left:{at(v)}">{v:+d}</small>'.replace("+0","0").replace("-","−") for v in marks)


def span(at, grid, r):
    return f'{grid}<s style="left:{at(r.low)};width:calc({at(r.high)} - {at(r.low)})"></s><em style="left:{at(r.value)}"></em>'


def periods(t):
    """Points his kind of stock gained over all candidates, by period; the time the model was learned from is set apart."""
    at,grid,ticks = axis(-2,7,(0,2,4,6))
    main,late = t[t.way=="main"],t[(t.way=="learned") & (t.period=="全部")]
    assert -2<min(main.low.min(),late.low.min()) and max(main.high.max(),late.high.max())<7
    rows = []
    for r in pd.concat([main,late]).itertuples():
        name = "13 年合計" if r.period=="全部" and r.way=="main" else NAMES.get(r.period,"2025/06 以後（不算數）")
        rows.append(f'<div class="row{" off" if r.way=="learned" else ""}" title="{name}：多 {point(r.value)} 點，範圍 {point(r.low)} 至 {point(r.high)}"><span>{name}</span><i>{span(at,grid,r)}</i><b>{point(r.value)}</b></div>')
    return ('<figure class="rows" role="img" aria-label="他那種股票比全部候選股多漲幾點，依時期"><figcaption>他那種股票，比其他電子股多漲幾點？</figcaption>'
            '<p>隔天開盤買、抱 20 個交易日。圓點是平均，橫條是 97.5% 範圍；碰到 0 就分不出是不是運氣。空心那列是規則學習的期間。</p>'
            f'{"".join(rows)}<div class="row head"><span></span><i>{ticks}</i><b></b></div></figure>')


def looks(t):
    """What he looks for next to what helped since 2012."""
    at,grid,ticks = axis(-1,2,(-1,0,1))
    assert -1<t.low.min() and t.high.max()<2
    rows = [f'<div class="row" title="{r.label}：他買的平均排第 {r.place:.0f}；最高的一成長期多 {point(r.value)} 點，範圍 {point(r.low)} 至 {point(r.high)}"><span>{r.label}</span><b>{r.place:.0f}</b><i>{span(at,grid,r)}</i><b>{point(r.value)}</b></div>'
            for r in t.sort_values("place",ascending=False).itertuples()]
    return ('<figure class="rows traits" role="img" aria-label="他買進時看重的條件，和這些條件長期有沒有用"><figcaption>他看重的條件，長期有用嗎？</figcaption>'
            '<p>「他買的」是他買進的股票在當晚全部電子股裡平均排第幾，100 最高、50 沒有偏好。右邊是 2012 年起，每晚該條件最高的一成（是非題取「是」的），20 日比其他候選股多漲幾點。</p>'
            f'<div class="row head"><span></span><b>他買的</b><i></i><b>多幾點</b></div>{"".join(rows)}<div class="row head"><span></span><b></b><i>{ticks}</i><b></b></div></figure>')


def looks_table(t):
    return table(["條件","他買的排第幾","長期多幾點","97.5% 範圍","三個時期同方向"],
                 [[r.label,f"{r.place:.0f}",point(r.value),f"{point(r.low)} 至 {point(r.high)}","是" if r.agree else "否"] for r in t.sort_values("place",ascending=False).itertuples()])


def grid_table(c):
    v = c.set_index(["size","far"]).value
    return table(["成交金額","離 20 日線近或在下面","中間","離 20 日線最遠"],[[name,*[point(v[(a,b)]) for b in (1,2,3)]] for a,name in ((1,"最小的三分之一"),(2,"中間"),(3,"最大的三分之一"))])


def sales(s):
    s = s[s.period=="全部"]
    return table(["隔天開盤賣的條件","碰到的比例","平均第幾天碰到","原股續抱","換股（扣成本）","相差","97.5% 範圍"],
                 [[r.label,f"{r.share:.0f}%",f"{r.after:.1f}",point(r.stay)+"%",point(r.new)+"%",point(r.value),f"{point(r.low)} 至 {point(r.high)}"] for r in s.itertuples()])


def money(t):
    at = lambda who,way,p,c: t.loc[(who,way,"main",p),c]
    pc = lambda v: f"{v:.1f}%".replace("-","−")
    return table(["時期","他的口味，抱 20 日","他的口味，跌破就賣","隨便挑，抱 20 日","0050","他的口味最大回檔","0050 最大回檔"],
                 [[NAMES[p].replace("2025/05","2025/06"),*[pc(at(a,b,p,"cagr")) for a,b in (("taste","hold"),("taste","cut"),("even","hold"))],pc(at("taste","hold",p,"etf_cagr")),pc(at("taste","hold",p,"mdd")),pc(at("taste","hold",p,"etf_mdd"))] for p in (*q.PERIODS,q.WHOLE)])


def curves(c):
    """What one dollar became since 2017, week by week on a log scale: the middle of 1,000 accounts, and 0050."""
    c = c[(c.key==q.KEYS[1]) & (c.setting=="main") & (c.who=="taste")]
    v = c.pivot(index="day",columns="way",values="middle").assign(etf=c[c.way=="hold"].set_index("day").etf)
    week = v.groupby(v.index.to_period("W")).tail(1)
    top,low = np.log(5),np.log(.1)
    y = lambda k: 100*(top-np.log(k))/(top-low)
    x = lambda d: 100*(d-v.index[0]).days/(v.index[-1]-v.index[0]).days
    assert .1<v.min().min() and v.max().max()<5
    tone = dict(etf=GRAY,hold=BLUE,cut=ORANGE)
    out = [f'<hr style="top:{y(k):.1f}%"><span class="y" style="top:{y(k):.1f}%">{k:g}</span>' for k in (.125,.25,.5,1,2,4)]
    out += [f'<span class="x" style="left:{x(pd.Timestamp(k,1,2)):.1f}%">{k}</span>' for k in range(2018,2026,2)]
    line = lambda w: "M"+"L".join(f"{x(d):.2f} {y(k):.2f}" for d,k in week[w].items())
    out.append('<svg viewBox="0 0 100 100" preserveAspectRatio="none">'+"".join(f'<path d="{line(w)}" stroke="{tone[w]}"></path>' for w in tone)+"</svg>")
    label = dict(etf="0050",hold="抱滿 20 日",cut="跌破就賣")
    last = v.iloc[-1]
    out += [f'<span class="end" style="top:{y(last[w]):.1f}%"><em style="background:{tone[w]}"></em>{t}<br><b>{last[w]:.2f} 元</b></span>' for w,t in label.items()]
    return ('<figure><figcaption>2017 年投入 1 元，到 2025 年 6 月變成多少</figcaption><p>照他的口味買的 1,000 個帳戶取中間值，已扣成本。縱軸每一格是兩倍。</p>'
            f'<div class="plot" role="img" aria-label="0050 {last.etf:.2f} 元，抱滿 20 日 {last.hold:.2f} 元，跌破就賣 {last.cut:.2f} 元">{"".join(out)}</div></figure>'),last


COMMANDS = """在 backend 目錄執行，須先備妥第四十三輪本機快取。

    python -X utf8 research_lin_round51.py --learn
    python -X utf8 research_lin_round51.py
    python -X utf8 research_lin_round51_audit.py
    python -X utf8 research_lin_round51_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round51.py"
"""


def render(to=REPORT):
    t,more,s,a,v,best,looks_,half,corner,found,drop,last20,audit = (q.read(k) for k in ("taste","taste_more","switch","accounts_summary","verdict","extra_stretches","extra_traits","extra_halves","extra_corners","found","dropped","tonight","audit"))
    v,best,a = v.set_index("key"),best.iloc[0],a.set_index(["who","way","setting","stretch"])
    main,late = t[t.way=="main"].set_index("period"),t[(t.way=="learned") & (t.period=="全部")].iloc[0]
    one,cut,five = main.loc["全部"],s[(s.how==q.MAIN) & (s.period=="全部")].iloc[0],half.set_index("after").loc[5]
    side = t[(t.period=="全部") & t.way.str.match("hold|first")]
    look = looks_.set_index("key")
    cell = corner.set_index(["size","far"])
    after_etf = more[(more.what=="扣成本後減 0050") & (more.period=="全部")].iloc[0]
    hold,sell,luck = (a.loc[(w,k,"main",q.WHOLE)] for w,k in (("taste","hold"),("taste","cut"),("even","hold")))
    recent,rand = a.loc[("taste","hold","learned","學習期")],a.loc[("even","hold","learned","學習期")]
    years = (pd.Timestamp("2025-06-26")-pd.Timestamp("2016-12-30")).days/365.25
    cost = 100*((1-q.SLIP)/(1+q.SLIP)-1-q.COST)
    fresh = 100*((1+cut.new/100+q.COST)*(1+q.SLIP)/(1-q.SLIP)-1)
    top = lambda k: 100*(found.position<=k).mean()
    # what the sentences below say
    assert not v.passed.any() and v.answer.tolist()==["分不出來","比較差","沒過","沒過"]
    assert not v.loc[["account_hold","account_cut"],["etf","risk","settings"]].eq(True).any().any()
    assert main.value["2012–16"]<0<main.value["2017–23"]<main.value["2024–25"] and one.own_net<one.etf and after_etf.high<0
    assert ((side.low<0) & (side.high>0)).all() and sorted(side.way)==["first10","first20","first3","hold10","hold40","hold5","hold60"]
    assert s[s.period=="全部"].high.max()<0 and len(s[s.period=="全部"])==7 and five.high<0 and abs(five.value)<abs(cost)
    assert looks_.p.min()*len(looks_)>.1 and looks_.own_net.max()<looks_.etf.min() and look.place.idxmax()=="amount"
    assert (look.value[["amount","foreign5","r1","volume"]].abs()<.1).all() and (look.value[["r20","rev_high","bias","done","top60"]]>.35).all() and look.agree[["r20","rev_high","bias","done","top60"]].all()
    assert cell.value[(1,3)]>cell.value[(2,3)]>cell.value[(3,3)] and (cell.low[[(1,3),(2,3),(3,3)]]<0).all()
    assert best.as_good==0 and best.best<late.value and recent.cagr<recent.etf_cagr and late.low<0
    assert audit.same.all() and last20.name.tolist()[:4]==["盟立","世芯-KY","力旺","穩懋"] and last20.tagged.tolist()[:4]==[False,True,True,True] and late.own_net>late.etf and 500<found["pool"].mean()-1<600
    pct = lambda z,k=1: f"{z:.{k}f}%".replace("-","−")
    asked = [("他會買的那種股票，之後比較會漲？",v.loc["taste"],f"多 {one.value:.2f} 點（{point(one.low)} 至 {point(one.high)}），三個時期一負兩正","97.5% 範圍整段大於零，三個時期都是正的"),
             ("跌破買進價就換股，比抱滿 20 日好？",v.loc["cut"],f"每次少 {abs(cut.value):.2f} 點（{point(cut.low)} 至 {point(cut.high)}），三個時期都比較差","同上"),
             ("放進帳戶，抱滿 20 日贏 0050？",v.loc["account_hold"],f"2017–2025/06 每年 {pct(hold.cagr)}，0050 是 {pct(hold.etf_cagr)}","三個時期都贏 0050；最大回檔不比 0050 深；換三種設定仍贏；也都贏過隨便挑"),
             ("放進帳戶，跌破就賣贏 0050？",v.loc["account_cut"],f"2017–2025/06 每年 {pct(sell.cagr)}","同上")]
    start = f"""# 第五十一輪｜照強哥的買法買 13 年，會贏嗎？

2026 年 12 月 24 日 · 電子股 2012 年到 2025 年 5 月 · {one.days:,} 個交易日 · 三個問題在看股價前寫定 · 不是投資建議

**不會。** 他買進前一晚的股票長什麼樣，可以寫成規則。拿到他開始秀單子之前的 13 年去試，挑到的股票和隨便一檔電子股差不多，扣成本後輸 0050。

- **挑股沒有優勢。** 抱 20 個交易日，他那種股票平均漲 {one.own:.2f}%，同一天全部候選股平均 {one.rest:.2f}%，只多 {one.value:.2f} 個百分點，分不出是不是運氣。
- **放進帳戶輸 0050。** 2017 年到 2025 年 6 月，照他的口味買每年賺 {pct(hold.cagr)}，0050 是 {pct(hold.etf_cagr)}；途中最多跌掉 {abs(hold.mdd):.0f}%，0050 是 {abs(hold.etf_mdd):.0f}%。
- **跌破買進價就賣，更差。** 每換一次股平均少賺 {abs(cut.value):.2f} 個百分點。將近九成的買進會碰到這條線，平均第 {cut.after:.1f} 天就碰到。
- **最近一年半特別適合他。** 2025 年 6 月底以後，他那種股票 20 日比其他電子股多漲 {late.value:.1f} 個百分點；在那之前的 13 年，同樣長的時間最多只有 {best.best:.1f}。

**「像強哥會買的」不能單獨當成買進理由。**

## 一、三個問題的答案

{table(["問題","通過","結果","事前訂的標準"],[[name,"✓" if r.passed else "✗",result,rule] for name,r,result,rule in asked])}

## 二、他的買法寫成什麼規則？

**買什麼。** 用他 {len(found)} 筆扣訊單，每一筆都回到買進前一晚，看他為什麼挑這檔、不挑另外平均五百多檔電子股。學到的重點依序是：成交金額大、離 20 日線遠、外資近五日買超、當天上漲、月營收創兩年新高。規則只看得到這類公開資料。

**像不像他。** 拿沒學過的月份考它，他真正買的股票有 {pct(top(20),0)} 排在前 20 名，亂猜只有 {pct(100*20/found["pool"].mean(),0)}。以資料最後一天（12 月 18 日）為例，規則認為他最可能買的前四檔是盟立、世芯-KY、力旺、穩懋，後三檔都是他最近十場直播標過的。這只說明規則像他，不是推薦。

**什麼時候賣。** 第五十輪裡，他超過十場沒再標的股票，最明顯的共同點是「比第一次標的時候低」：{pct(drop.gone[0],0)} 是這樣，照樣標著的只有 {pct(drop.kept[0],0)}。所以寫成「收盤低於買進價，隔天開盤賣」。這是最像他不再提的樣子，不等於他真的賣了。

## 三、他那種股票，之後比較會漲嗎？

"""
    second = f"""
- **三個時期沒有一致。** 2012–16 還比其他電子股少 {abs(main.value["2012–16"]):.2f} 點。
- **扣掉成本就輸 0050。** 平均剩 {one.own_net:.2f}%，0050 在同樣的 20 個交易日平均漲 {one.etf:.2f}%。
- **換挑法、換天數也一樣。** 改成每晚只挑分數最高的 3、10 或 20 檔，或改抱 5、10、40、60 日，範圍全都碰到零。

### 為什麼合起來沒用？

"""
    third = f"""
這一節只作說明。11 個條件拆開看是事前就列好的；和他的偏好並排，以及最後的三乘三表格，是看過結果後補的。

- **他最看重的成交金額，長期沒有幫助。** 成交金額最大的一成，之後和其他電子股差不多；外資買超最多的一成也是。
- **有一點幫助的是漲勢和營收。** 近 20 日漲最多、月營收創兩年新高、離 20 日線最遠、創 60 日新高、最接近 60 日高點，三個時期都比較好，多 {look.value[["r20","rev_high","bias","done","top60"]].min():.1f} 到 {look.value.max():.1f} 點。但一次看 11 個條件，這種差距還不夠明確；最好的一個扣成本後 {looks_.own_net.max():.2f}%，也沒有贏過 0050 的 {looks_.etf.max():.2f}%。
- **漲勢的好處偏在冷門股，他挑的是熱門股。** 把候選股依成交金額和離 20 日線的距離各分三份，下表是 20 日比全部候選股多幾點。離 20 日線遠的，成交金額小的多 {cell.value[(1,3)]:.2f} 點，成交金額大的只多 {cell.value[(3,3)]:.2f} 點。這幾格的範圍也都碰到零，只能算傾向。

{grid_table(corner)}

## 四、跌破買進價就賣，比較好嗎？

{sales(s)}

「相差」是賣掉後改買那一晚他會買的新股票，減去原股續抱，都算到原本的第 20 日。第一列是事前寫定的規則，其他六種只作說明。

- **換到的股票沒有比較好。** 新買的平均漲 {fresh:.2f}%，原股續抱漲 {cut.stay:.2f}%。換股要多付一趟約 {abs(cost):.1f}% 的成本，所以每換一次就虧一次。
- **賠錢的後來確實弱一點，但不夠付成本。** 買進後第五天收盤低於買進價的，之後到第 20 日平均漲 {five.under:.2f}%，高於買進價的漲 {five.over:.2f}%，只差 {abs(five.value):.2f} 點。（看過結果後補的。）
- **放寬到跌 5%、跌 10% 才賣，一樣吃虧。**
- **這不是說停損沒用。** 這裡只測他這種熱門股、抱 20 日的情形。正式策略的停損和從高點回落賣出，是另外的規則，不受影響。

## 五、放進帳戶

"""
    picture,end = curves(q.read("curves",parse_dates=["day"]))
    fourth = f"""
十格帳戶，每格約總資產的十分之一，每晚依規則算出的機率抽籤補股。1,000 個帳戶取中間值，下表是每年報酬：

{money(a)}

- **1,000 個帳戶裡，只有 {hold.beat*10:.0f} 個贏過 0050。** 這是 2017 年到 2025 年 6 月，抱滿 20 日的結果。
- **比隨便挑好一點，但差得不多。** 隨便挑電子股每年 {pct(luck.cagr)}。
- **成本是大頭。** 每 20 個交易日換一次股，一年約 {hold.trades/years:.0f} 筆，光成本每年就吃掉約 {hold.trades/years*abs(cost)/q.SLOTS:.0f}%；跌破就賣一年約 {sell.trades/years:.0f} 筆，約 {sell.trades/years*abs(cost)/q.SLOTS:.0f}%。
- 改成五格、二十格，或開盤漲停就不買，結論都一樣。

## 六、那他這一年半的好成績呢？

2025 年 6 月底以後的 {late.days} 個交易日，他那種股票抱 20 日平均漲 {late.own:.1f}%，其他電子股 {late.rest:.1f}%，0050 {late.etf:.1f}%。往前 13 年拿同樣長的時間一段一段比，{best.stretches:,} 段裡沒有一段這麼好，最好的是 {str(best.since)[:4]} 年初到 {str(best.until)[:4]} 年 {int(str(best.until)[5:7])} 月的 {best.best:.1f} 點。

有兩個可能，目前分不開：

- **行情剛好適合他。** 成交大、漲得兇的股票，這段時間特別會漲。
- **規則本來就偏向會漲的。** 它是從他秀出來的單子學的，那些單子 95% 當時已經在賺。所以這段不能當證據，也沒算進上面的判定。

即使在這段最有利的時間，照規則買的帳戶也沒贏：換算成每年 {pct(recent.cagr,0)}，0050 是 {pct(recent.etf_cagr,0)}。單筆扣成本後平均仍比 0050 多 {late.own_net-late.etf:.1f} 點，但股價起伏大，複利算下來反而落後。

## 七、資料和限制

- **口味是從大多頭學的。** 更早的年代他未必這樣買，那時也沒有單子可以核對。
- **只有公開條件。** 投信、融資、AI 題材和主動 ETF，早年沒有資料，或名單是事後才知道的，所以沒放進規則。他如果有別的消息來源，這裡看不到。
- **只有電子股。** 他 119 筆買進裡有 8 筆是非電子股；另外 2 筆剛換發股票、停牌過，也沒有納入。
- **資料含後來下市的公司。** 停牌或一價跌停時，順延到下一個賣得掉的開盤。
- **先確認程式再看結果。** 把機率隨機發給其他股票 200 次，差距平均 {format(q.read("luck").gap.mean(),".3f").replace("-","−")} 點，最大 {q.read("luck").gap.abs().max():.2f} 點。
- **核對。** 另寫一套程式從頭重算，{len(audit)} 項全部相符；帳戶用另一批抽籤，只要求接近。

**這條線到此結束。** 照設計，三題都沒過就不換權重、門檻或天數重試，正式策略也不改。

**下一步：把第三十三到五十一輪收成一份總整理。** 上次總整理是第三十二輪。之後又多了標題、扣訊單、大盤轉弱、頸線和這輪的長期檢驗，該合成一張表：他怎麼說、他怎麼做、哪些有用。

"""
    links = """[事前設計](lin_round51/design.md) · [上一輪](lin_round50_20261224.md) · [判定](lin_round51/verdict.csv) · [各種挑法](lin_round51/taste.csv) · [各種賣法](lin_round51/switch.csv) · [帳戶](lin_round51/accounts_summary.csv) · [規則權重](lin_round51/weights.csv) · [最後一天的前 20 檔](lin_round51/tonight.csv) · [核對結果](lin_round51/audit.csv)

"""
    first = table(["時期","他那種股票","全部候選股","多幾點","97.5% 範圍","扣成本後","0050"],
                  [["13 年合計" if p=="全部" else NAMES[p],point(r.own)+"%",point(r.rest)+"%",point(r.value),f"{point(r.low)} 至 {point(r.high)}",point(r.own_net)+"%",point(r.etf)+"%"] for p,r in main.iterrows()])+"\n"
    to.with_suffix(".md").write_text(start+first+second+looks_table(looks_)+"\n"+third+fourth+links+COMMANDS,encoding="utf8",newline="\n")
    body = MD.render(start)+periods(t)+MD.render(first+second)+looks(looks_)+MD.render(third)+picture+MD.render(fourth+links+COMMANDS)
    body = body.replace("<table>",'<div class="scroll words"><table>',1).replace("<table>",'<div class="scroll"><table>').replace('words"><div class="scroll">','words">').replace("</table>","</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 51｜照他的買法買 13 年</title><style>'
        +STYLE+old.CSS+CSS+MORE+"</style></head><body><main>"+body+"</main></body></html>",encoding="utf8",newline="\n")
    return end


if __name__=="__main__":
    render()
