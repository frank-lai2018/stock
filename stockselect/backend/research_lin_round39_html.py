"""Round 39 standalone report. Every figure comes from the saved tables."""
import pandas as pd
from research_lin_round21_html import MD,STYLE,table
import research_lin_round39 as n

REPORT = n.OUT.parent/"lin_round39_20261223"
ORDER = ("沒說但有差","和說的相反","說到做到","看不出來")
TONE = dict(zip(ORDER,("#2a78d6","#c8792b","#0f8a6b","#8b9a98")))
LOW,HIGH = 35,95
CSS = """.rows{margin:20px 0;font-size:15px}.rows h4{margin:14px 0 2px;font-size:15px}.rows h4 em{display:inline-block;width:10px;height:10px;margin-right:8px}
.row{display:grid;grid-template-columns:230px 1fr 40px;align-items:center;column-gap:16px}.row i{position:relative;display:block;height:28px;font-style:normal}.row b{font-weight:400;text-align:right}
.row i *{position:absolute;box-sizing:border-box}.row u{top:0;bottom:0;width:1px;background:#8fa9a4}.row s{top:9px;height:10px;border-radius:4px;opacity:.28}
.row i em{top:8px;width:12px;height:12px;margin-left:-6px;border:2.5px solid;border-radius:50%}.row small{top:4px;transform:translateX(-50%);white-space:nowrap;color:#526c6e;font-size:13px}
td:nth-child(2),th:nth-child(2){text-align:left!important}@media(max-width:600px){.row{grid-template-columns:1fr 40px}.row i{grid-area:2/1/3/3}}"""
pc = lambda v: f"{100*v:.1f}%"
SHOW = dict({k:lambda v: f"{100*v:.0f}%" for k in n.BINARY},tight=pc,bias=pc,margin20=pc,foreign5=pc,trust5=lambda v: f"{100*v:.2f}%",crowd=pc,
            rev_yoy=lambda v: f"{v:.1f}%",foreign_own=lambda v: f"{v:.1f}%",price=lambda v: f"{v:.0f} 元",etfs=lambda v: f"{v:.1f} 檔",
            volume=lambda v: f"{v:.1f} 倍",amount=lambda v: f"{v/1e8:.1f} 億",cap=lambda v: f"{v/1e8:,.0f} 億")


def ordered(c):
    return c.assign(o=c.result.map(ORDER.index),far=-(c.place-50).abs()).sort_values(["o","far"],kind="stable")


def row(label, inside, value, tip=""):
    return f'<div class="row" title="{tip}"><span>{label}</span><i>{inside}</i><b>{value}</b></div>'


def dots(c, still):
    """Standing of the named stock for every trait, grouped by what the comparison says about his words."""
    at = lambda v: f"{100*(v-LOW)/(HIGH-LOW):.1f}%"
    wide = lambda v: f"{100*v/(HIGH-LOW):.1f}%"
    parts = []
    for g in ORDER:
        parts.append(f'<h4><em style="background:{TONE[g]}"></em>{g}</h4>')
        for q in ordered(c)[lambda x: x.result==g].itertuples():
            kept = still[q.key]
            parts.append(row(q.label,f'<u style="left:{at(50)}"></u><s style="left:{at(q.low)};width:{wide(q.high-q.low)};background:{TONE[g]}"></s>'
                             f'<em style="left:{at(q.place)};border-color:{TONE[g]};background:{TONE[g] if kept else "white"}"></em>',f"{q.place:.0f}",
                             f'{q.label}：平均名次 {q.place:.0f}，95% 範圍 {q.low:.0f} 至 {q.high:.0f}{"，扣掉規模後還有差" if kept else ""}'))
    parts.append(row("",f'<small style="left:{at(50)}">50 和其他股票一樣</small><small style="left:{at(90)}">90</small>',""))
    return f'<figure class="rows" role="img" aria-label="二十項條件中，點名股在同一天大漲股票裡的平均名次">{"".join(parts)}</figure>'


def bars(rows):
    """Share of namings found among the first three guesses."""
    return ('<figure class="rows" role="img" aria-label="前三名猜中的比例">'
            +"".join(row(name,f'<s style="left:0;width:{v:.1f}%;background:{tone};opacity:1;top:4px;height:20px"></s>',f"{v:.0f}%") for name,v,tone in rows)+"</figure>")


def traits(c, still):
    return table(["條件","他怎麼說","點名股","同一天其他大漲股","名次","95% 範圍","判斷","扣掉規模後"],
                 [[q.label,q.said,SHOW[q.key](q.named),SHOW[q.key](q.others),f"{q.place:.0f}",f"{q.low:.0f} 至 {q.high:.0f}",q.result,"還有差" if still[q.key] else "—" if q.result=="看不出來" else "不明顯"]
                  for q in ordered(c).itertuples()])


def recent(t):
    return table(["日期","點名股","當天可比的檔數","模型排第幾","模型的前三名"],
                 [[q.day.replace("-","/"),f"{q.name} {q.stock}",q.pool-1,f"第 {q.position}",q.best] for q in t.tail(10).itertuples()])


def render():
    c,g,b,t,side = (n.read(k) for k in ("traits","guess","beyond","tests","side"))
    c["key"] = c.key.astype(str)
    still = b[b.kind=="strong"].set_index("key").found.to_dict()
    d,every,amount = c.set_index("key"),g.iloc[0],g.iloc[1]
    first,luck = 100*(t.position==1).mean(),100*(1/t.pool).mean()
    named = n.read("namings")
    others = named[named.kind=="strong"]["size"].median()
    kept = [q.label for q in ordered(c).itertuples() if still[q.key]]
    assert set(d.index[d.result=="和說的相反"])=={"bias"} and every.low>50
    assert {k for k,v in still.items() if v}=={"done","bias","foreign5","amount"}
    assert set(d.index[d.result=="說到做到"])=={"done","rev_high","rev_yoy","price","foreign_own","etfs","foreign5","ai"}
    v = lambda k,w: SHOW[k](d.loc[k,w])

    start = f"""# 第三十九輪｜強哥到底怎麼挑股票：當天最熱門、已經漲最多的那幾檔

2026 年 12 月 23 日・直播標題 295 場・大漲日點名 {d.events.max()} 次、平常日 {d.ordinary_events.max()} 次・只看點名當時的資料，不看之後的報酬・不是投資建議

**一堆股票同時大漲時，強哥標題點名的多半是成交金額最大、已經漲最多、又創新高的熱門股。** 用直播當時查得到的資料挑三檔，六成以上會包含他點名的那一檔。正式策略不變。

- **猜得到他會點名誰。** 用前六成的點名學出條件，再猜後面 {every.events:.0f} 次：前三名猜中 {every.hit:.0f}%，亂猜只有 {every.luck:.0f}%。光看成交金額一項，也有 {amount.hit:.0f}%。
- **「漲太多不要追」，和他點名的相反。** 點名股比 20 日均線高 {v("bias","named")}，同一天其他大漲股只高 {v("bias","others")}。
- **買創新高、跟著外資，說到做到。** {v("done","named")} 的點名股創 60 日新高，其他大漲股是 {v("done","others")}。
- **股價高、外資持股多、ETF 持有、AI 題材，多半是大型熱門股附帶的。** 和成交金額、市值一樣大的股票比，就看不出差別。

## 一、怎麼比

同一天有一堆股票大漲，他點名的是哪幾檔？拿點名股和其他人選逐項比，就能看出他真正在意什麼，再對照他說過的規則。

- **大漲日**：點名當天漲 9% 以上。和同一天也漲 9% 以上、最近 20 場沒被點名的所有同類股票比；要比的股票數，中位數是 {others:.0f} 檔。
- **平常日**：點名當天沒漲這麼多。和當天漲幅、前 20 日漲幅最接近的 20 檔比，用來重複驗證。
- **名次**：0 是最低，100 是最高，50 代表和其他股票一樣。

一項條件要在大漲日明顯偏離 50、前後兩半方向相同、平常日方向也相同，才算他真的有在看。條件和判斷方式都在看差異之前寫定並先提交。

## 二、二十項條件，一次看完

圓點是點名股的平均名次，橫條是 95% 範圍。實心代表扣掉成交金額和市值之後還有差，空心代表不明顯。

"""
    second = f"""
{traits(c,still)}

有沒有創新高這類是非題，以及 ETF 檔數和投信買超，列的是平均；其他是中位數。

「扣掉規模後」是看完結果才補的檢查：把成交金額和市值放在一起比，看這項條件還有沒有差。

- **還有差的只剩四項**：{"、".join(kept)}。
- **營收的證據變弱**。點名股有 {v("rev_high","named")} 的月營收創 24 個月新高，其他大漲股 {v("rev_high","others")}，扣掉規模後就在分得出和分不出之間。
- **他也偏好電子股**。大漲日點名有 {side.named[0]:.0f}% 是電子業，同一天所有大漲股裡是 {side.strong[0]:.0f}%。

## 三、猜不猜得到他會點名誰

用前六成的點名學出二十項條件的權重，再猜 {str(every.since).replace("-","/")} 以後的 {every.events:.0f} 次。下面是前三名猜中的比例。

"""
    third = f"""
真正被點名的那檔，平均排在候選股的前 {100-every.place:.0f}%（95% 範圍是前 {100-every.high:.0f}% 至前 {100-every.low:.0f}%）。第一名就猜中的有 {first:.0f}%，亂猜是 {luck:.0f}%。

最近十次大漲日點名：

{recent(t)}

候選股只有當天大漲、而且最近 20 場沒被點名的同類股票。模型不是在預測股票會不會漲，只是在猜他會點名誰。

## 四、這對選股有什麼用

- **他挑的條件，大家都看得到。** 成交金額、創新高、外資買超都是公開資料。這可能就是[上一輪](lin_round38_20261223.md)照著點名買，和同類股分不出高下的原因。
- **研究版已經用了其中幾項。** 週線突破、營收成長、外資連買都在裡面。
- **成交金額是他最明顯的條件，我們還沒拿它決定先買哪一檔。** [第 22 輪](lin_round22_20261222.md)只回看過翻倍股：和同一天的其他股票比，成交金額用平均算比較小、用中位數算比較大，看不出方向。

## 五、限制與下一步

1. **標題點名不等於叫人買進。** 他可能是挑觀眾最熟的熱門股來講，這同樣會讓成交金額大的股票比較常出現。
2. AI 題材名單是事後整理的，這一項的證據比較弱。
3. 只看得到有資料的條件。大戶持股要到 2026/07 才有資料，訂單和合約負債沒有資料。
4. 點名只涵蓋約一年半，而且多數時候是多頭。
5. **下一步：把「先買成交金額大的」放回研究版檢驗。** 同一週有太多股票合格時，現在是用外資和營收決定先後。第 40 輪用 2012 到 2026 年的帳戶比較，改成先買成交金額大的，三個期間是不是都比較好。

[事前設計](lin_round39/design.md) · [上一輪](lin_round38_20261223.md) · [二十項條件](lin_round39/traits.csv) · [扣掉規模後](lin_round39/beyond.csv) · [逐次點名](lin_round39/namings.csv) · [猜中比例](lin_round39/guess.csv) · [逐次猜測](lin_round39/tests.csv) · [權重](lin_round39/weights.csv)

於 backend 目錄重現，約二十秒。資料快照在 `.local/lin_round38` 與 `.local/lin_round39`，沒有放進版本庫；沒有快照時，兩支程式都先加 `--fetch --env-file <.env 路徑>` 從資料庫唯讀匯出。

    python -X utf8 research_lin_round39.py
    python -X utf8 research_lin_round39_html.py
    python -X utf8 -m unittest tests.test_research_lin_round39
"""
    REPORT.with_suffix(".md").write_text(start+second+third,encoding="utf8")
    body = (MD.render(start)+dots(c,still)+MD.render(second)+bars([("二十項條件",every.hit,"#2a78d6"),("只看成交金額",amount.hit,"#2a78d6"),("亂猜",every.luck,"#8b9a98")])+MD.render(third))
    body = body.replace("<table",'<div class="scroll"><table').replace("</table>","</table></div>")
    REPORT.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 39｜他到底怎麼挑股票</title><style>'
        +STYLE+CSS+"</style><body><main>"+body+"</main></body></html>",encoding="utf8")


if __name__=="__main__":
    render()
