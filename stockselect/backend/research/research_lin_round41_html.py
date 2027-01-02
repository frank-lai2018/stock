"""Round 41 standalone report. Every figure comes from the saved tables."""
from research_lin_round21_html import MD,STYLE,table
from research_lin_round40_html import CSS,pct,pp,span
import research_lin_round41 as n

REPORT = n.OUT.parent/"lin_round41_20261224"
TONE = dict(taste="#2a78d6",bias="#c8792b")
TITLE = dict(taste="照他的口味挑三檔",bias="挑離 20 日線最遠的三檔")
SPAN = 4                                                                   # percentage points shown on each side
EXTRA = """.rows h4{margin:14px 0 2px;font-size:15px}.rows h4 em{display:inline-block;width:12px;height:12px;margin-right:8px;border-radius:50%}.rows h4 .b{border-radius:1px;transform:rotate(45deg) scale(.9)}
.one .row{grid-template-columns:130px 1fr 60px}@media(max-width:600px){.one .row{grid-template-columns:1fr 60px}}"""


def figure(q):
    at = lambda v: f"{50+50*v/SPAN:.1f}%"
    out = ['<div class="row"><span></span><i><small style="left:50%">和其他大漲股一樣</small><small style="left:88%">比較會漲 →</small></i><b>差距</b></div>']
    for o in n.MAIN:
        shape = "" if o=="taste" else "b"
        out.append(f'<h4><em class="{shape}" style="background:{TONE[o]}"></em>{TITLE[o]}</h4>')
        for k in ("all",*n.PERIODS):
            x,name = q.loc[(o,k)],"2012–26 全部" if k=="all" else k.replace("-","–")
            assert max(abs(x.low),abs(x.high))<SPAN
            out.append(f'<div class="row" title="{TITLE[o]}，{name}：{pp(x.gap,2)} 點，範圍 {span(x.low,x.high)}，{x["days"]:,.0f} 天"><span>{name}</span><i><s style="left:{at(x.low)};width:{50*(x.high-x.low)/SPAN:.1f}%;background:{TONE[o]};opacity:.28"></s><u></u>'
                       f'<em class="mark {shape}" style="left:{at(x.gap)};background:{TONE[o]}"></em></i><b>{pp(x.gap)}</b></div>')
    return f'<figure class="rows one" role="img" aria-label="兩種挑法和其他大漲股的 20 日報酬差距">{"".join(out)}</figure>'


def render():
    g,v,years,etf,extra,luck,real = (n.read(k) for k in ("gaps","verdict","years","etf","carried","random","real"))
    main = g[(g.top==n.TOP) & (g.hold==n.HOLD) & (g.fill=="buyable")].set_index(["order","period"])
    a,b = main.loc[("taste","all")],main.loc[("bias","all")]
    e = etf[etf.order=="taste"].set_index(["who","period"])
    v,extra = v.set_index("order").result,extra.set_index("order")
    assert v.taste=="比較會漲" and v.bias=="分不出來" and e.high[("rest","all")]<0<e.high[("picked","all")]
    y = years[years.order=="taste"]
    used = real[real.used]
    own = used[used.named.notna()]
    money = table(["隔天開盤買、抱 20 個交易日","2012–26",*(p.replace("-","–") for p in n.PERIODS)],
                  [[name,*(pct(main.loc[("taste",k)][c]) for k in ("all",*n.PERIODS))] for name,c in (("模型替他挑的三檔，扣成本","picked_net"),("其他大漲股，扣成本","rest_net"),("同期 0050 含息","etf"))]
                  +[[name,*(f"{pp(e.gap[(who,k)])}（{pp(e.low[(who,k)])} 至 {pp(e.high[(who,k)])}）" for k in ("all",*n.PERIODS))] for name,who in (("他那種減 0050","picked"),("其他大漲股減 0050","rest"))])
    single = table(["只看一項，取最高的三檔","比其他大漲股多","97.5% 範圍","三個時期"],
                   [[n.ORDERS[o],f"{pp(main.gap[(o,'all')],2)} 點",span(main.low[(o,"all")],main.high[(o,"all")]),"、".join(pp(main.gap[(o,k)]) for k in n.PERIODS)] for o in ("bias","done","amount","foreign5")])
    ways = g[(g.period=="all") & (g.order=="taste") & ~((g.top==n.TOP) & (g.hold==n.HOLD) & (g.fill=="buyable"))]
    label = lambda q: f"每天挑 {q.top} 檔" if q.top!=n.TOP else f"改抱 {q.hold} 天" if q.hold!=n.HOLD else "開盤就漲停的不買"
    other = "、".join(f"{label(q)} {pp(q.gap)}" for q in ways.itertuples())

    start = f"""# 第四十一輪｜強哥那種大漲股，只比其他大漲股好一點，沒有贏 0050

2026 年 12 月 24 日・電子股 2012 至 2026 年・{a["days"]:,.0f} 個有很多股票大漲的日子・不是投資建議

**他挑大漲股的眼光有一點用：隔天買進抱 20 個交易日，平均比其他大漲股多賺 {a.gap:.1f} 個百分點，剛好過關。** 但扣成本後平均賺 {pct(a.picked_net)}，同期 0050 是 {pct(a.etf)}，還是沒有贏。正式策略不變。

- **一般的大漲股，隔天追進去明顯輸給 0050。** 平均少 {abs(e.gap[("rest","all")]):.1f} 個百分點（95% 範圍 {span(e.low[("rest","all")],e.high[("rest","all")])}）。他那種少 {abs(e.gap[("picked","all")]):.1f} 個百分點，和 0050 分不出高下。
- **贏在少數大漲的股票。** 模型挑中的股票，只有 {extra.above.taste:.0f}% 贏過當天其他大漲股的平均，多數其實是輸的。
- **「漲太多不要追」，在大漲股裡沒有得到支持。** 離 20 日線最遠的三檔反而多賺 {b.gap:.1f} 個百分點，只差一點沒過關。

## 一、怎麼做

[第 38 輪](lin_round38_20261223.md)照他的標題買，只有兩百多次點名，分不出是不是運氣。[第 39 輪](lin_round39_20261223.md)知道他怎麼挑之後，就能讓模型回到 2012 年替他挑：

1. 每天找出漲幅接近漲停的電子股，至少 8 檔才算。
2. 照他的口味排名，取前三檔。口味就是成交金額大、離 20 日線遠、創 60 日新高、外資買超。
3. 隔天開盤買，20 個交易日後開盤賣，和同一天其他大漲股的平均比。

規則、權重和過關標準都在算報酬之前寫定並先提交。過關要兩件事都成立：範圍整段在 0 以上，而且三個時期都為正。

## 二、之後有沒有比較會漲

數字是 20 個交易日的報酬，比同一天其他大漲股多幾個百分點。橫條是 97.5% 範圍，因為一次問兩個問題，所以用比平常嚴的標準。

"""
    rest = f"""
- **照他的口味挑：過關，但壓在線上。** 差距 {pp(a.gap,2)} 點，範圍 {span(a.low,a.high)}，三個時期都為正。{len(y)} 年裡有 {(y.gap>0).sum()} 年為正。
- **離 20 日線最遠：沒過關。** 差距 {pp(b.gap,2)} 點，範圍 {span(b.low,b.high)}，2012–16 年也沒有比較好。

## 三、和 0050 比

{money}

括號是 95% 範圍。他那種在 2017–23 年曾經領先 0050，另外兩個時期都落後。

## 四、哪一項條件有用

{single}

只有「離 20 日線遠」和「創新高」看起來有幫助，但單看一項都沒有過關。外資買超多的，之後沒有比較好。這裡沒有另外設過關標準，只供參考。

## 五、結果可不可靠

- **模型像不像他**：在他真的點名的 {len(used)} 個大漲股案例裡，模型挑三檔有 {100*used.hit.mean():.0f}% 包含他點名的那一檔。
- **程式有沒有偏**：每天改成隨機挑三檔，做 {len(luck)} 次，平均差距只有 {pp(luck.gap.mean(),2)} 點。另外寫一套程式重算，每天的結果都相同。
- **換做法**：照他的口味，{other}，方向都相同。
- **是不是靠幾檔股票**（看完結果才補）：拿掉貢獻最大的五檔，差距還有 {pp(extra.without_five.taste,2)} 點。
- **他真的點名的呢**：2025 年 7 月以後可以比的 {len(own)} 次，20 日後他點名的平均漲 {pct(own.named.mean())}，模型同一天挑的漲 {pct(own.model.mean())}，其他大漲股漲 {pct(own.rest.mean())}。順序一致，但次數太少，分不出是不是運氣。

## 六、限制與下一步

1. 模型只看得到公開條件，不能回答他有沒有看到別人看不到的東西。
2. 口味是從 2025 年後的點名學來的，早年他會怎麼挑，無法確認。
3. 資料庫只有目前還掛牌的股票，已經下市的沒算進來。
4. 「漲太多不要追」這裡只驗大漲隔天買、固定抱 20 天。[第 13 輪](lin_round13_20261221.md)驗的是週線突破、用移動停利出場，那時離均線近的比較穩，兩者不衝突。
5. **下一步：照事前約定，把他那種挑法放進帳戶。** 第 42 輪用十格帳戶從 2012 年跑到 2026 年，和 0050、隨機挑大漲股比。平均報酬已經落後 0050，預期不容易過關，跑完就能替「照他的方式追大漲股」下結論。

[事前設計](lin_round41/design.md) · [上一輪](lin_round40_20261224.md) · [全部比較](lin_round41/gaps.csv) · [每天挑了誰](lin_round41/daily.csv) · [逐年](lin_round41/years.csv) · [和 0050 比](lin_round41/etf.csv) · [他真的點名的](lin_round41/real.csv) · [隨機對照](lin_round41/random.csv)

於 backend 目錄重現，約三十秒，需要前幾輪留在 `.local` 的快取。

    python -X utf8 research_lin_round41.py
    python -X utf8 research_lin_round41_html.py
    python -X utf8 -m unittest tests.test_research_lin_round41
"""
    REPORT.with_suffix(".md").write_text(start+rest.lstrip("\n"),encoding="utf8")
    body = (MD.render(start)+figure(main)+MD.render(rest)).replace("<table",'<div class="scroll"><table').replace("</table>","</table></div>")
    REPORT.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 41｜他那種大漲股之後會漲嗎</title><style>'
        +STYLE+CSS+EXTRA+"</style><body><main>"+body+"</main></body></html>",encoding="utf8")


if __name__=="__main__":
    render()
