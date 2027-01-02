"""Round 40 standalone report. Every figure comes from the saved tables."""
from research_lin_round21_html import MD,STYLE,table
import research_lin_round40 as n

REPORT = n.OUT.parent/"lin_round40_20261224"
A,B = "#2a78d6","#c8792b"
SPAN = 13                                                                  # percentage points shown on each side
SETTINGS = (("2017–26 十格","regular",10,n.FULL),("2012–16","regular",10,"2012-16"),("2017–23","regular",10,"2017-23"),("2024–26","regular",10,"2024-26"),
            ("改用開盤價買賣","opening",10,n.FULL),("剔除五檔大贏家","exclude5",10,n.FULL),("只有五格","regular",5,n.FULL),("改成二十格","regular",20,n.FULL))
GATES = (("single","單筆：前半減後半的 95% 範圍在 0 以上"),("beat","帳戶：贏過 97.5% 的隨機順序"),("periods","三個時期都高於隨機中位數"),("risk","最大回檔沒有變深"),
         ("reversed","倒過來排會變差"),("settings","換四種設定仍高於隨機中位數"))
CSS = """.rows{margin:20px 0;font-size:15px}.row{display:grid;grid-template-columns:130px 1fr 76px 76px;align-items:center;column-gap:14px}.row i{position:relative;display:block;height:30px;font-style:normal}
.row b{font-weight:400;text-align:right;white-space:nowrap}.row i *{position:absolute;box-sizing:border-box}.row u{left:50%;top:0;bottom:0;width:1px;background:#8fa9a4}.row s{top:10px;height:10px;border-radius:4px;background:#d5dfdc}
.mark{top:9px;width:12px;height:12px;margin-left:-6px;border-radius:50%;box-shadow:0 0 0 2px #fff}.mark.b{border-radius:1px;transform:rotate(45deg) scale(.9)}.row small{top:5px;transform:translateX(-50%);white-space:nowrap;color:#526c6e;font-size:13px}
.key{margin:0 0 6px;font-size:14px}.key span{margin-right:22px;white-space:nowrap}.key em{display:inline-block;width:12px;height:12px;margin-right:8px;vertical-align:-1px;border-radius:50%}.key .b{border-radius:1px;transform:rotate(45deg) scale(.9)}.key .r{border-radius:4px;width:26px;height:10px;background:#d5dfdc}
@media(max-width:600px){.row{grid-template-columns:1fr 70px 70px}.row i{grid-area:2/1/3/4}}"""


def pp(v, d=1):
    """Signed number; whatever rounds to zero carries no sign."""
    s = f"{v:+.{d}f}"
    return (s[1:] if float(s)==0 else s).replace("-","−")


pct = lambda v,d=1: pp(v,d).lstrip("+")+"%"
span = lambda lo,hi: f"{pp(lo,2)} 至 {pp(hi,2)}"


def figure(a):
    at = lambda v: f"{50+50*v/SPAN:.1f}%"
    out = [f'<p class="key"><span><em style="background:{A}"></em>先買成交金額大的</span><span><em class="b" style="background:{B}"></em>照他的口味排</span><span><em class="r"></em>隨機順序的中間 95%</span></p>',
           '<div class="row"><span></span><i><small style="left:50%">和隨機順序的中位數一樣</small></i><b>成交金額</b><b>口味</b></div>']
    for name,*key in SETTINGS:
        x,y = (a.loc[(o,*key)] for o in n.MAIN)
        assert max(x.high-x.middle,x.middle-x.low)<SPAN
        p,q = x.cagr-x.middle,y.cagr-y.middle
        out.append(f'<div class="row" title="{name}：成交金額 {pct(x.cagr)}、口味 {pct(y.cagr)}，隨機中位數 {pct(x.middle)}"><span>{name}</span><i><s style="left:{at(x.low-x.middle)};width:{50*(x.high-x.low)/SPAN:.1f}%"></s><u></u>'
                   f'<em class="mark" style="left:{at(p)};background:{A}"></em><em class="mark b" style="left:{at(q)};background:{B}"></em></i><b>{pp(p)}</b><b>{pp(q)}</b></div>')
    return f'<figure class="rows" role="img" aria-label="兩種順序的年化報酬，和隨機順序中位數相差幾個百分點">{"".join(out)}</figure>'


def render():
    acc,one,groups,v = (n.read(k) for k in ("accounts","singles","groups","verdict"))
    a = acc[acc.pool=="Q"].set_index(["order","mode","slots","segment"])
    e = acc[(acc.pool=="E2") & (acc.segment==n.FULL)].set_index("order")
    s,es = (one[(one.pool==p) & (one.period=="all")].set_index("order") for p in ("Q","E2"))
    x,y = (a.loc[(o,"regular",10,n.FULL)] for o in n.MAIN)
    v = v.set_index("order")
    assert not v.passed.any() and not v.single.any() and (s.high>0).all()
    three = lambda o: "、".join(pct(a.loc[(o,"regular",10,p)].cagr) for p in n.PERIODS)
    middle = "、".join(pct(a.loc[("amount","regular",10,p)].middle) for p in n.PERIODS)
    shown = dict(single=lambda o: f"{pp(s.gap[o],2)} 點（{span(s.low[o],s.high[o])}）",beat=lambda o: f"贏過 {a.loc[(o,'regular',10,n.FULL)].beat:.0f}%",periods=lambda o: three(o),
                 risk=lambda o: pct(a.loc[(o,"regular",10,n.FULL)].mdd),reversed=lambda o: pct(a.loc[(o+"_reversed","regular",10,n.FULL)].cagr),
                 settings=lambda o: f"{sum(a.loc[(o,m,k,q)].cagr>a.loc[(o,m,k,q)].middle for _,m,k,q in SETTINGS[4:])}／4 種")
    gates = table(["過關標準","先買成交金額大的","照他的口味排"],[[label,*(f"{'✓' if v.loc[o,k] else '✗'} {shown[k](o)}" for o in n.MAIN)] for k,label in GATES])
    third = groups[(groups.pool=="Q") & (groups.order=="amount")].set_index("part")
    size = table(["當天合格股照成交金額分三組","筆數","平常成交金額","平均淨報酬","賺錢比例","賺 50% 以上"],
                 [[t,f"{g.trades:,.0f}",f"{g.amount:.1f} 億",pct(g.ret),pct(g.win,0),pct(g.hit50)] for t,g in (("最大的三分之一",third.loc["high"]),("中間",third.loc["middle"]),("最小的三分之一",third.loc["low"]))])

    start = f"""# 第四十輪｜同一週太多檔合格，先買熱門的也沒有比較好

2026 年 12 月 24 日・研究版（電子九業突破股）{third.trades.sum():,.0f} 筆・2012 至 2026 年・不是投資建議

**先買成交金額大的，成績和隨便挑差不多；照強哥的口味排，看起來還差一些。** 現行排序和正式策略都不變，這條線索到此結束。

- **成交金額大的先買**：2017–26 年化 {pct(x.cagr)}，隨機順序的中位數是 {pct(x.middle)}。只贏過 {x.beat:.0f}% 的隨機順序，過關要 97.5%。
- **照他的口味排**：年化 {pct(y.cagr)}，只贏過 {y.beat:.0f}% 的隨機順序。最大回檔 {pct(y.mdd)}，隨機順序是 {pct(y.mdd_middle)}。
- **一筆一筆比也一樣**：同一天的合格股裡，成交金額大的一半平均比小的一半{"多" if s.gap.amount>0 else "少"}賺 {abs(s.gap.amount):.2f} 個百分點，95% 範圍 {span(s.low.amount,s.high.amount)}，分不出高下。

## 一、為什麼測這個

[上一輪](lin_round39_20261223.md)發現，很多股票同一天大漲時，強哥點名的多半是成交金額最大的那幾檔。研究版每週四約有 8 至 9 檔合格，帳戶只有十格，先買誰就會影響成績。

目前只分三層：外資連買三天又營收創高的先買，再來是外資連買三天的，最後是其他。同一層裡沒有先後，所以拿兩種順序來試：

- **成交金額**：近 20 日平均成交金額大的先買。
- **他的口味**：成交金額、離 20 日線多遠、有沒有創 60 日新高、近 5 日外資買超，照上一輪學到的比重加起來。只看這四項挑三檔，就有 62% 會包含他點名的那一檔。

兩種都和 1,000 種隨機順序比。順序、權重和過關標準都在算報酬之前寫定並先提交。

## 二、和隨機順序差多少

數字是年化報酬和隨機中位數的差，單位是百分點。灰色是隨機順序的中間 95%，落在裡面就分不出是實力還是運氣。

"""
    rest = f"""
## 三、過關檢查

{gates}

三個時期依序是 2012–16、2017–23、2024–26，隨機中位數分別是 {middle}。最大回檔的隨機中位數是 {pct(x.mdd_middle)}。

## 四、成交金額大的股票，報酬並沒有比較高

{size}

最熱門的三分之一，平均報酬和大漲的比例反而最低。不過照前面的單筆比較，這個差距分不出是不是運氣，**不能反過來說該買冷門的**。成交金額小的股票，實際買賣的價差也會比這裡假設的 0.1% 大。

**正式策略的名單也照做了一次，一樣沒有比較好。** 先買成交金額大的，2017–26 年化 {pct(e.cagr.amount)}，隨機順序是 {pct(e.middle.amount)}。單筆差 {pp(es.gap.amount,2)} 點，95% 範圍 {span(es.low.amount,es.high.amount)}。

## 五、怎麼解讀

- **成交金額大，能說明強哥會講誰，不能說明誰會漲比較多。**
- 同一層裡先買哪一檔，目前看不出差別，不用為了成交金額或熱門程度調整順序。
- 這個方法只看得出夠大的差距。帳戶要多贏約 {x.high-x.middle:.0f} 個百分點、單筆要差約 {s.detect.amount:.0f} 個百分點才分得出來，更小的好處無法排除。
- 他的口味是從 2025 年後的點名學來的，早年他會怎麼挑，沒有資料可以確認。

**下一步：回頭解決第 38 輪沒有答案的問題。** 那時照標題買比同類股多賺 1.72 個百分點，但只有 227 次點名，分不出是不是運氣。現在知道他怎麼挑，可以讓模型從 2012 年起，每天在大漲股裡替他點名，用十幾年的資料看這種股票之後有沒有比較會漲。

[事前設計](lin_round40/design.md) · [上一輪](lin_round39_20261223.md) · [帳戶比較](lin_round40/accounts.csv) · [單筆比較](lin_round40/singles.csv) · [分三組](lin_round40/groups.csv) · [過關檢查](lin_round40/verdict.csv)

於 backend 目錄重現，約二十秒，需要前幾輪留在 `.local` 的快取。

    python -X utf8 research_lin_round40.py
    python -X utf8 research_lin_round40_html.py
    python -X utf8 -m unittest tests.test_research_lin_round40
"""
    REPORT.with_suffix(".md").write_text(start+rest.lstrip("\n"),encoding="utf8")
    body = (MD.render(start)+figure(a)+MD.render(rest)).replace("<table",'<div class="scroll"><table').replace("</table>","</table></div>")
    REPORT.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 40｜先買熱門的有沒有比較好</title><style>'
        +STYLE+CSS+"</style><body><main>"+body+"</main></body></html>",encoding="utf8")


if __name__=="__main__":
    render()
