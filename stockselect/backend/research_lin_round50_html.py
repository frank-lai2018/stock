"""Round 50. Generate Markdown and a self-contained page from the saved results."""
from html import escape
import numpy as np
import pandas as pd
import research_lin_round39_html as old
import research_lin_round50 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS, point

REPORT = q.OUT.parent/"lin_round50_20261224"
TEAL,GRAY = "#0f8a6b","#8b9a98"
WIDE = 40                                                                    # the bar chart runs from zero to this many percent
MORE = """td:nth-child(2),th:nth-child(2){text-align:right!important}.rows{padding:16px 20px}.row{grid-template-columns:230px 1fr 40px}
.moves .row{grid-template-columns:110px 1fr}.moves .row i{height:30px}.moves .row s{left:0;top:5px;height:20px;opacity:1;border-radius:0 4px 4px 0;background:#0f8a6b}.moves .row:hover s{background:#0b6b53}
.moves .row em{all:unset;position:absolute;top:0;line-height:30px;margin-left:8px;font-weight:700;color:#17363b}.moves .row u{background:#8fa9a4}
.luck{background:#dfe8e6}.row i .luck{top:0;bottom:0;height:auto;border-radius:0;opacity:1;background:#dbe6e3}
.words td{white-space:normal}.words td:nth-child(2),.words th:nth-child(2){text-align:center!important}.words td:nth-child(n+3),.words th:nth-child(n+3){text-align:left!important}
.words td:first-child{min-width:190px}.words td:nth-child(n+3){min-width:260px}
.tags td:nth-child(n+2),.tags th:nth-child(n+2){text-align:left!important}.t1,.t0{display:inline-block;width:11px;height:11px;margin-right:4px;border:1px solid #0f8a6b;border-radius:2px;background:#0f8a6b}.t0{background:white;border-color:#a9bab6}
@media(max-width:600px){.row{grid-template-columns:1fr 40px}.moves .row{grid-template-columns:88px 1fr;font-size:14px;column-gap:8px}.moves .row i{grid-area:auto}.words td:first-child{min-width:112px}.words td:nth-child(n+3){min-width:210px}}"""
UNIT = dict(age=lambda v: f"{v:.0f} 場",volume=lambda v: f"{v:.2f} 倍",broke=lambda v: f"{100*v:.0f}%")


def show(k, v):
    return UNIT.get(k,lambda z: f"{100*z:+.1f}%".replace("-","−"))(v)


def bars(d):
    """How often a stock was left out, by its move on that day; one bar per group with the share at its end."""
    rows = [f'<div class="row" title="{escape(r.move)}：{r.times} 次裡 {r.gone} 次沒標"><span>{escape(r.move)}</span><i><u style="left:0"></u><s style="width:{100*r.share/WIDE:.1f}%"></s>'
            f'<em style="left:{100*r.share/WIDE:.1f}%">{r.share:.0f}%</em></i></div>' for r in d.itertuples()]
    return ('<figure class="rows moves" role="img" aria-label="依當天漲跌分組，固定有標的股票當晚沒標的比例"><figcaption>當天下跌的，比較容易被拿掉</figcaption>'
            f'<p>原本固定有標的股票，當晚標題沒標的比例。依當天漲跌分組，共 {d.times.sum():,} 次。</p>{"".join(rows)}</figure>')


def dots(e):
    """Average place of the stocks left out within his own list; the grey band is what drawing lots would give."""
    out = []
    for name,on,tone in (("看得出差別",e.found,TEAL),("看不出差別",~e.found,GRAY)):
        out.append(f'<h4><em style="background:{tone}"></em>{name}</h4>')
        for r in e[on].assign(far=lambda x: -(x.place-50).abs()).sort_values("far",kind="stable").itertuples():
            out.append(old.row(r.label,f'<s class="luck" style="left:{r.wide_low:.0f}%;width:{round(r.wide_high)-round(r.wide_low)}%"></s><u style="left:50%"></u>'
                               f'<em style="left:{r.place:.1f}%;border-color:{tone};background:{tone}"></em>',f"{r.place:.0f}",
                               f"{r.label}：平均名次 {r.place:.0f}；抽籤的範圍是 {r.wide_low:.0f} 至 {r.wide_high:.0f}"))
    out.append(old.row("",'<small style="left:4%">最低 0</small><small style="left:50%">50 和名單裡其他股票一樣</small><small style="left:95%">最高 100</small>',""))
    return ('<figure class="rows" role="img" aria-label="不標的那檔在他自己名單裡的平均名次"><figcaption>不標的那檔，在他當晚的名單裡排第幾？</figcaption>'
            f'<p>圓點是平均名次。灰色區塊是隨便抽一檔也會出現的範圍，圓點在灰色外面才算有差別。</p>{"".join(out)}</figure>')


def traits(e):
    e = e.assign(o=~e.found,far=-(e.place-50).abs()).sort_values(["o","far"],kind="stable")
    return table(["比較項目","不標的","還在標的","名次","抽籤的範圍","拿掉台積電","前半","後半","有差別"],
                 [[r.label,show(r.key,r.own),show(r.key,r.rest),f"{r.place:.0f}",f"{r.wide_low:.0f} 至 {r.wide_high:.0f}",f"{r.without_place:.0f}",f"{r.early:.0f}",f"{r.late:.0f}","✓" if r.found else ""] for r in e.itertuples()])


def groups(d):
    return table(["不標之後","次數","當天下跌的比例","當天漲跌中位數","離 60 日高點","當天漲跌名次"],
                 [[r.group,r.events,f"{r.down:.0f}%",show("r1",r.r1),show("top60",r.top60),f"{r.place:.0f}"] for r in d.itertuples()])


def squares(v):
    return "".join({"#":"■",".":"□"}[c] for c in v)


def sales(p):
    """Every sale he showed, with the tags of the five streams before and the twelve from that evening on."""
    p = p[p.what!="續抱"].sort_values("day")
    return table(["賣出日","股票","賣法","前 5 場","當晚起 12 場","之後不再標"],
                 [[str(r.day)[:10],f"{r.name} {r.stock}",r.what,squares(r.before),squares(r.after),"還太近" if pd.isna(r.silent) else "是" if r.silent in (True,"True") else "否"] for r in p.itertuples(index=False)])


def after(a):
    return table(["算法","次數","不標的","同類股","相差","95% 範圍","還在標的","相差","95% 範圍","0050"],
                 [[r.way,r.events,point(r.own)+"%",point(r.peer)+"%",point(r.gap),f"{point(r.low)} 至 {point(r.high)}",point(r.stay)+"%",point(r.gap_stay),f"{point(r.stay_low)} 至 {point(r.stay_high)}",point(r.etf)+"%"] for r in a.itertuples()])


def trades(w):
    return table(["做法","筆數","抱幾個交易日","每筆","扣成本後","賺錢的比例","同類股","相差","95% 範圍","0050"],
                 [[r.way,r.trades,f"{r.days:.0f} 日",point(r.own)+"%",point(r.net)+"%",f"{r.won:.0f}%",point(r.peer)+"%",point(r.gap),f"{point(r.low)} 至 {point(r.high)}",point(r.etf)+"%"] for r in w.itertuples()])


COMMANDS = """在 backend 目錄執行，須先備妥第三十八與四十九輪本機快取。

    python -X utf8 research_lin_round50.py
    python -X utf8 research_lin_round50_audit.py
    python -X utf8 research_lin_round50_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round50.py"
"""


def render(to=REPORT):
    e,x,a,w,v,p,moves,before,groups_,comes,fade = (q.read(k) for k in ("exits_summary","lists","after_summary","whole_summary","verdict","proof","extra_moves","extra_before","extra_lasting","extra_comings","extra_fading"))
    v,t,comes = v.set_index("key"),e.set_index("key"),comes.set_index("kind")
    last = before[before.when=="前一個交易日"].set_index("key")
    gone,main,view,club = x[x.gone],a.iloc[0],w.iloc[0],w.iloc[2]
    back = a.set_index("way").loc["到再標回來為止，最多 20 日"]
    weak,strong = moves.iloc[:2],moves.iloc[-1]
    down = 100*weak.gone.sum()/weak.times.sum()
    next_,five = 100*(gone.away==1).mean(),100*gone.away.between(1,5).mean()
    sold,half = (p[(p.what==k) & p.silent.notna()].silent.astype(str)=="True" for k in ("出清","賣一半"))
    held = p[(p.held<=60) & (p.streams>0)]
    y = q.split(x)
    lowest = y.groupby("stream").r1.transform("min")==y.r1
    luck = (1/y.groupby("stream").r1.transform("size"))[y.gone]
    slips = pd.read_csv(q.r49.OUT/"after.csv",encoding="utf-8-sig")
    keep = slips[(slips.way=="觀眾跟得到的") & (slips.part=="全部") & (slips.days==q.HOLD)].iloc[0]
    # what the sentences below say
    assert v.passed.to_dict()==dict(exits=True,after=False,whole=False)
    assert set(t.index[t.found])=={"r1","r5","r20","ma5","bias","top60","gain","fall","age"} and (t.place[t.found]<50).all() and t.place["r1"]==t.place.min()
    assert moves.share.iloc[:3].min()>moves.share.iloc[4:].max() and (np.diff(moves.share.iloc[2:])<0).all() and moves.share.max()<WIDE
    assert (last.z.abs()<last.limit)[["r1","r5","r20","ma5","bias"]].all() and abs(last.z["top60"])>last.limit["top60"]
    assert main.low<0<main.high and main.stay_low<0<main.stay_high and abs(main.gap)<1 and abs(main.gap_stay)<1 and a.high.min()>0
    assert view.low<0<view.high and view.net<0<view.etf and club.low<0<club.net and view.own<keep.own
    assert groups_.high.max()>groups_.place.max() and (groups_.place<groups_.low).all() and groups_.place.max()-groups_.place.min()<10
    assert sold.all() and len(sold)==3 and abs(100*half.mean()-fade.silent[0])<10 and held.longest.max()==3
    assert comes.r1["標回來"]>.04 and abs(t.own["broke"]-t.rest["broke"])<.02
    pct = lambda z: f"{z:.0f}%"
    one = lambda z: f"{z:.1f}%".replace("-","−")
    asked = dict(exits=("看得出他什麼時候會拿掉標籤？","至少一項明顯和還在標的股票不同，拿掉台積電、前後兩半都成立",f"{len(e)} 項裡有 {e.found.sum()} 項"),
                 after=("不標之後，股票比較弱？",f"之後 {q.HOLD} 個交易日，比同類股、比還在標的股票都低，兩個 95% 範圍都整段低於零",
                        f"比同類股 {point(main.gap)} 點（{point(main.low)} 至 {point(main.high)}）；比還在標的 {point(main.gap_stay)} 點（{point(main.stay_low)} 至 {point(main.stay_high)}）"),
                 whole=("扣訊單買、不標就賣，有優勢？","和同類股的差距，95% 範圍整段大於零",f"{point(view.gap)} 點（{point(view.low)} 至 {point(view.high)}）"))
    start = f"""# 第五十輪｜標題突然不標某檔股票，是他賣掉了嗎？

2026 年 12 月 24 日 · 295 場直播的標題 · {len(gone)} 次「不標了」、{gone.stock.nunique()} 檔股票 · 三個問題在看股價前寫定 · 不是投資建議

**不一定。他拿掉的多半是當天下跌的股票，跟著賣也沒有比較好。** 使用者提供線索：強哥不會秀停損單，只會暗示；標題原本固定標某檔股票，有一天突然不標了，就是加碼單賣掉或已經出清。這輪檢查這個暗示準不準，能不能當賣點。正式策略和每晚追蹤都沒有改。

- **當天下跌的，比較容易被拿掉。** 當天跌 3% 以上的，每 100 次有 {down:.0f} 次被拿掉；漲停的只有 {strong.share:.0f} 次。
- **拿掉之後沒有比較弱。** 從隔天開盤起 {q.HOLD} 個交易日，平均漲 {main.own:.1f}%；條件最像的股票漲 {main.peer:.1f}%，還在標的漲 {main.stay:.1f}%。
- **照扣訊單買、不標就賣，扣成本後平均每筆賠 {abs(view.net):.1f}%。** {view.trades} 筆只有 {pct(view.won)} 賺錢，0050 在同一段日子平均漲 {view.etf:.1f}%。
- **真的出清，標籤會消失；反過來不成立。** 已知三次「獲利出清」，之後都不再標。但不標的股票，有 {pct(next_)} 下一場就標回來，{pct(five)} 在五場內標回來。

**看到他不標，不必急著跟著賣。**

## 一、三個問題的答案

{table(["問題","通過","結果","事前訂的標準"],[[asked[k][0],"✓" if v.loc[k,"passed"] else "✗",asked[k][2],asked[k][1]] for k in asked])}

## 二、他拿掉的是什麼樣的股票？

「固定有標」是指前一場有標，而且前五場至少三場有標。這種股票今晚沒標，就算一次「不標了」。

"""
    second = f"""
上面的比例是看到結果後才加的。事前寫定的比法是：每晚把固定有標的股票排在一起，看不標的那檔排第幾。

"""
    third = f"""
- **差別最大的是當天漲跌。** 不標的那檔，當天漲跌的中位數是 {show("r1",t.own["r1"])}，還在標的是 {show("r1",t.rest["r1"])}。它有 {pct(100*lowest[y.gone].mean())} 是當晚名單裡最弱的一檔；隨便抽只會有 {pct(100*luck.mean())}。
- **離高點比較遠，也漲得比較少。** 不標的離 60 日最高價 {show("top60",t.own["top60"])}，還在標的 {show("top60",t.rest["top60"])}；從開始標到當晚漲 {show("gain",t.own["gain"])}，還在標的漲 {show("gain",t.rest["gain"])}。
- **前一天幾乎看不出來。** 用前一個交易日的收盤重算，漲跌和均線位置都回到抽籤範圍，只剩離高點較遠還有差別。他是當天轉弱才拿掉。
- **不是等跌破低點才拿掉。** 不標的那晚，只有 {show("broke",t.own["broke"])} 跌破前 10 日最低價，還在標的也有 {show("broke",t.rest["broke"])}。
- **成交量、外資、投信、融資都看不出差別。**

{traits(e)}

名次 0 最低、100 最高，50 代表和名單裡其他股票一樣。跌破低點列的是比例，其他是中位數。

## 三、這是賣掉了，還是只是那天比較弱？

這一節都是看到結果後才補的，只作說明。證據偏向後者：

**很快標回來的，和很久不標的，當天一樣弱。** 一、兩場後就標回來的，比較不可能是真的賣掉。如果「不標」主要代表賣出，這兩種應該不一樣，但看起來差不多：

{groups(groups_)}

**漲了就放回來。** 標回來的那天，股票的漲幅中位數是 {show("r1",comes.r1["標回來"])}，{pct(comes.limit["標回來"])} 收在漲停附近。

**已知的賣出，只有出清看得出來。** 他秀過 {(p.what!="續抱").sum()} 次賣出簡訊。以「賣出後第三場起，連續十場都不再標」來看，出清 {len(sold)} 次全部符合；賣一半 {len(half)} 次只有 {half.sum()} 次，占 {pct(100*half.mean())}，和標過的股票平常自然消失的 {pct(fade.silent[0])} 沒有差別。

{sales(p)}

■ 有標，□ 沒標。

**確定還抱著的時候，也會少標。** 從買進到他後來又說「持股續抱」或賣出，兩個月內的有 {len(held)} 段、共 {held.streams.sum():.0f} 場直播，其中 {pct(100*(1-held.with_tag.sum()/held.streams.sum()))} 沒標，最長連缺 {held.longest.max():.0f} 場。所以少標一、兩場，看不出他賣了沒有。

## 四、不標之後，股價怎麼走？

{after(a)}

從隔天開盤算起，不扣成本。「同類股」是當晚條件最像的五檔，「還在標的」是同一晚固定有標、照樣有標的股票。有些晚上沒有這種股票可比（主要算法少 {main.events-main.stay_events:.0f} 次），所以這一欄不能直接和「不標的」相減。第一列是事前寫定的算法，其他只作說明。

- **換算法也一樣。** 十種算法裡，沒有一種能說不標之後明顯比同類股弱。
- **賣了等他標回來再買，平均少賺 {back.own:.1f}%。** 從不標的隔天賣出，等到標回來的隔天（最多等 {q.HOLD} 個交易日），股票平均漲了 {back.own:.1f}%，而且還要多付一次交易成本。
- **差距小的分不出來。** 只有 {main.months} 個月、{main.events} 次，大約要差 4 到 6 個百分點才看得出來。

## 五、扣訊單買、不標就賣

扣訊單第一次秀出來的隔天開盤買，之後第一場沒標它的直播，隔天開盤賣。

{trades(w)}

- **平均不如固定抱 {q.HOLD} 日。** 同一批單子不看標題、固定抱 {q.HOLD} 個交易日，不扣成本平均賺 {keep.own:.1f}%；不標就賣是 {one(view.own)}。
- **會員那一列只能當上限。** 會員在買進當天收盤買。他秀出來的單子 95% 當時已經在賺，虧錢的多半看不到。
- **有 {view.every-view.trades} 筆沒有對照。** 秀出來那晚漲停，找不到三檔同樣漲停的同類股。加回去共 {view.every} 筆，扣成本後平均每筆 {point(view.every_net)}%，結論不變。
- **還有 {view.open} 筆到最後都還在標，** 用最後一天收盤價結算。

[第三十八輪](lin_round38_20261223.md)已經算過單看標題的做法：進標題就買、離開標題就賣，輸給 0050。這輪改用扣訊單的買點，結果還是一樣。

## 六、資料和限制

- **標題是給觀眾看的，不是帳本。** 拿掉標籤的晚上，{pct(100*gone.fresh.mean())} 同時有新名字出現，也可能只是換成當天的話題股。
- **不是標題放不下。** 標題上限 100 字，拿掉標籤的晚上只有 {pct(100*gone.full.mean())} 接近寫滿。
- **真正的賣出紀錄太少。** 他只秀過 {(p.what!="續抱").sum()} 次賣出，而且全部是獲利了結，沒辦法直接算「不標」有幾成是真的賣掉。
- **只有一年半，而且多頭居多。** 空頭時他拿掉標籤，後面的走勢可能不同。
- **設計檔裡的 29% 和 55%** 用的是比較嚴的「固定有標」；這份報告的 {pct(next_)} 和 {pct(five)} 用的是正式定義。
- **核對。** 另寫一套程式，直接從標題和每日股價重算次數、名次、兩種差距和整套報酬，結果一致。

**下一步：把他的進場和出場寫成規則，放到更長的歷史檢驗。** 第四十九輪找到他買的是漲勢強、成交大、創新高的股票；這輪看到股票當天下跌、低於 5 日線時，他比較容易不再提。第五十一輪會把兩邊寫成固定規則，用 2012 到 2024 年的資料看有沒有用。

"""
    links = """[事前設計](lin_round50/design.md) · [上一輪](lin_round49_20261224.md) · [三項判定](lin_round50/verdict.csv) · [每晚的名單](lin_round50/lists.csv) · [名次](lin_round50/exits_summary.csv) · [不標之後](lin_round50/after.csv) · [整套買賣](lin_round50/whole.csv) · [已知的買賣和標籤](lin_round50/proof.csv) · [核對結果](lin_round50/audit.csv)

"""
    to.with_suffix(".md").write_text(start+moves_table(moves)+second+third+links+COMMANDS,encoding="utf8",newline="\n")
    body = MD.render(start)+bars(moves)+MD.render(second)+dots(e)+MD.render(third+links+COMMANDS)
    body = body.replace("<table>",'<div class="scroll words"><table>',1).replace("<table>",'<div class="scroll"><table>').replace('words"><div class="scroll">','words">').replace("</table>","</table></div>")
    mark = body.index("賣出日")
    cut = body.rindex('<div class="scroll">',0,mark)
    body = body[:cut]+'<div class="scroll tags">'+body[cut+len('<div class="scroll">'):]
    body = body.replace("■",'<b class="t1" role="img" aria-label="有標"></b>').replace("□",'<b class="t0" role="img" aria-label="沒標"></b>')
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 50｜標題不標了，是賣掉了嗎</title><style>'
        +STYLE+old.CSS+CSS+MORE+"</style></head><body><main>"+body+"</main></body></html>",encoding="utf8",newline="\n")


def moves_table(d):
    """The bar chart as a table, for the Markdown version."""
    return table(["當天漲跌","次數","沒標","比例"],[[r.move,r.times,r.gone,f"{r.share:.0f}%"] for r in d.itertuples()])+"\n"


if __name__=="__main__":
    render()
