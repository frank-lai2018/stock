"""Round 76. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round39_html as old
import research_lin_round76 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, signed

REPORT = q.OUT.parent / "lin_round76_20261226"
GATES = {"比前一晚的名單好": "比前一晚的名單好，而且不是碰巧", "抓得到一半": "20 檔抓得到一半", "每一季都穩定": "五季每季至少抓到三分之一", "新股票也抓得到": "從沒標過的，至少抓到三分之一"}
SHOWN = ("evening", "learned", "simple")

COMMANDS = """在 backend 目錄執行，須先備妥第七十四輪的本機資料。

    python -X utf8 research_lin_round76.py --workers 4
    python -X utf8 research_lin_round76_audit.py
    python -X utf8 research_lin_round76_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round76.py"
"""


def picture(f):
    """Share of his purchases on the list of the evening and on the two of the morning."""
    bars = "".join(f'<div class="earn"><span>{q.WAY_LABELS[w]}</span><i{"" if w == "learned" else " class=plain"}><b style="width:{1.4 * f.top20["全部", w]:.1f}%"></b><em>{num(f.top20["全部", w], 0)}%</em></i></div>' for w in SHOWN)
    return ('<figure role="img" aria-label="前一晚和早上 9 點的 20 檔名單，各抓到幾成的扣訊單買進"><figcaption>看了開盤價再列 20 檔，有多抓到嗎？</figcaption>'
            f'<p>2025 年 10 月到 2026 年 12 月，{int(f.events["全部", "learned"])} 筆扣訊單買進。</p>{bars}</figure>')


def plain(x):
    """A gain with its sign; nothing at all has none."""
    return "0.0%" if abs(x) < .05 else f"{signed(x)}%"


def gate_rows(v):
    def cell(way, gate):
        r = v.loc[(way, gate)]
        value = f"{'多' if r.value > 0 else '少'} {num(abs(r.value))} 點，碰巧的機會 {num(r.other, 0)}%" if gate == "比前一晚的名單好" else f"{num(r.value)}%"
        return f"{value}，{'過' if r.passed else '沒過'}"
    return [[title, *[cell(way, gate) for way in q.JUDGED]] for gate, title in GATES.items()]


def render(to=REPORT):
    o, f, v, b, x, back, audit, same = (q.read(n) for n in ("opened_summary", "found", "verdict", "bought", "swapped", "forgetful", "audit", "same_as_before"))
    o, f, v, b = o.set_index("part"), f.set_index(["part", "way"]), v.set_index(["way", "gate"]), b.set_index(["quarter", "way"])
    top, new, every, whole = f.top20, o.loc["從沒標過"], o.loc["全部"], b.loc["全部"]
    count = lambda way: round(top["全部", way] * f.events["全部", way] / 100)

    # every sentence below is checked here against the saved tables
    assert not v.passed.any() and count("learned") - count("evening") == 2 and top["全部", "simple"] < top["全部", "evening"] - 10
    assert new.below < 7 and new.gap > 1.5 and new.beaten > 90 and o.below["近 20 場標過"] > 40 and every.limit == 2
    assert top["從沒標過", "learned"] < 25 and top["近 20 場標過", "learned"] < top["近 20 場標過", "evening"] and top["更早標過", "learned"] > top["更早標過", "evening"]
    assert x.learned.mean() < top["全部", "evening"] and abs(top["日期有根據的", "learned"] - top["日期有根據的", "evening"]) < .1
    assert whole.d0["learned"] < whole.d0["etf"] and whole.d20["learned"] < whole.d20["evening"] and b.d20["2026Q4", "learned"] < b.d20["2026Q4", "every"] - 5
    assert whole.hot["learned"] > whole.hot["evening"] + 4 and all(whole.d0[w] < 0 for w in SHOWN)
    assert back.gap.max() == 0 and back.pool_same.all() and same.events[0] == same.same[0] and audit.same.all()
    r74, r75 = (next(q.OUT.parent.glob(f"lin_round{k}_2026*.md")).name for k in (74, 75))
    start = f"""# 第七十六輪｜早上看了開盤價，也只多抓到兩筆

2026 年 12 月 26 日 · {int(f.events["全部", "learned"])} 筆扣訊單買進，2025 年 10 月到 2026 年 12 月 · 標準在計算前寫定 · 不是投資建議

**開盤價幫不上大忙。前一晚的 20 檔名單抓到 {top["全部", "evening"]:.0f}%，把當天開盤價加進去是 {top["全部", "learned"]:.0f}%，只多 2 筆，分不出是不是碰巧。維持前一晚的名單，早上不用重排。**

- **他買的新股票，開盤多半已經偏強。** 從沒標過的 {int(new.purchases)} 筆，{100 - new.below:.0f}% 開在平盤或平盤以上，一半高開 {num(new.gap)}% 以上，贏過當天 {new.beaten:.0f}% 的候選股。
- **但開高的股票太多，光看開盤認不出是哪一檔。** 從沒標過的，抓到的比例從 {top["從沒標過", "evening"]:.0f}% 變成 {top["從沒標過", "learned"]:.0f}%，還是不到四分之一。
- **「名單裡誰開最高就買誰」更差。** 只抓到 {top["全部", "simple"]:.0f}%。他回頭買的老股票，常常是開低時買的。

"""
    first = f"""## 一、他買的股票，那天怎麼開？

{table(["買進的股票", "筆數", "開盤漲跌（中位數）", "贏過幾成候選股", "開在平盤以下", "開高 3% 以上"], [[k, str(int(o.purchases[k])), f"{signed(o.gap[k])}%", f"{o.beaten[k]:.0f}%", f"{o.below[k]:.0f}%", f"{o.over3[k]:.0f}%"] for k in ("全部", *q.GROUPS)])}

- **新股票買強，老股票買回檔。** 近 20 場標過的老股票，{o.below["近 20 場標過"]:.0f}% 開在平盤以下；從沒標過的只有 {new.below:.0f}%。
- **開盤就漲停、買不到的很少。** {int(every.purchases)} 筆裡只有 {int(every.limit)} 筆。
- **這些數字偏樂觀。** 扣訊單是他挑過才秀的，買了沒漲的可能沒秀。

## 二、加上開盤價，抓得到更多嗎？

{table(["20 檔裡有沒有", "前一晚的名單", "甲：加上開盤一起學", "乙：50 檔裡開最高的 20 檔"], [[f"{k}（{int(f.events[k, 'learned'])} 筆）", *[f"{top[k, w]:.0f}%" for w in SHOWN]] for k in ("全部", *q.GROUPS)])}

{table(["事前標準", "甲", "乙"], gate_rows(v))}

- **多的兩筆不可靠。** 前一晚名單抓到 {count("evening")} 筆，甲抓到 {count("learned")} 筆。新股票多抓幾筆，老股票就少抓幾筆。
- **開盤不是完全沒用。** 把開盤漲跌換成同一檔股票別天的，重學 20 次，平均只抓到 {x.learned.mean():.0f}%，比前一晚的名單還差；真的開盤價是 {top["全部", "learned"]:.0f}%。只是幫助太小，不值得每天早上重排。
- **日期比較可靠的那 {int(f.events["日期有根據的", "learned"])} 筆**，兩份名單都是 {top["日期有根據的", "learned"]:.0f}%，完全沒有差別。

## 三、開盤照名單買，會怎樣？

隔天開盤買進，不扣成本；開盤就漲停的不算。

{table(["名單", "當天漲 9% 以上的", "抱到當天收盤", "抱 5 天", "抱 20 天"], [[label, f"{whole.hot[w]:.0f}%", *[plain(whole[c][w]) for c in ("d0", "d5", "d20")]] for w, label in (*q.WAY_LABELS.items(), ("every", "全部候選股"), ("etf", "0050"))])}

- **追開高的，漲停比較多，錢沒有比較多。** 甲名單每 100 檔有 {whole.hot["learned"]:.0f} 檔當天漲 9% 以上，前一晚的名單是 {whole.hot["evening"]:.0f} 檔；但抱到收盤平均是賠的，抱 20 天也比較少。
- **最近一季全部都賠，名單賠得更多。** 抱 20 天，甲名單平均 {signed(b.d20["2026Q4", "learned"])}%，全部候選股 {signed(b.d20["2026Q4", "every"])}%，0050 {signed(b.d20["2026Q4", "etf"])}%。

## 四、找他的股票，做到這裡

- **老股票找得到。** 近 20 場標過的，前一晚的 20 檔抓到 {top["近 20 場標過", "evening"]:.0f}%；更早標過的 {top["更早標過", "evening"]:.0f}%。
- **新股票找不到。** 股價、籌碼、營收、節目畫面、開盤價都試過了，最多兩成。他挑新股票的理由不在這些資料裡，或是條件一樣的股票太多。這幾種資料不再重測。
- **做法固定不改。** 12 月 25 日以後新秀出來的買進滿 20 筆，再考一次。
- **下一步看出場。** 他只跟會員說什麼時候賣，節目上只有暗示；接著整理他賣出前後在節目上說了什麼、畫面有什麼變化。

## 五、猜測和限制

- **猜對的。** 他買的股票多半開高；從沒標過的抓不到三分之一。**沒猜到的。** 原本猜甲有五成五、乙有五成，兩個都沒到。
- **限制。** 沒有逐分鐘資料，開盤後怎麼走看不到。「開盤價」是當天第一筆成交，冷門股可能晚於 9 點。
- **改過一個錯。** 第一次跑的時候，開盤條件和前一晚的「上升缺口」用了同一個名字，權重互相蓋掉，甲算成 48%；改名重跑後是 {top["全部", "learned"]:.0f}%。兩次的判定一樣，四項都沒過。
- **核對。** 重跑前一晚的名單，{int(same.events[0])} 筆名次和[第七十四輪]({r74})全部相同；抽 12 個早上，把當天開盤以後的資料拿掉重算，條件完全相同；另寫一套程式從股價重算，{len(audit):,} 項全部相符。節目畫面那一輪見[第七十五輪]({r75})。

"""
    links = """[事前設計](lin_round76/design.md) · [每筆怎麼開](lin_round76/opened.csv) · [開盤整理](lin_round76/opened_summary.csv) · [權重](lin_round76/weights.csv) · [每筆的名次](lin_round76/tests.csv) · [命中率](lin_round76/found.csv) · [四項標準](lin_round76/verdict.csv) · [開盤照名單買](lin_round76/bought.csv) · [開盤換成別天](lin_round76/swapped.csv) · [拿掉以後的資料](lin_round76/forgetful.csv) · [重跑前一晚](lin_round76/same_as_before.csv) · [獨立核對](lin_round76/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(f) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                       "<title>強哥研究 76｜早上看開盤，找得到他買的股票嗎？</title><style>" + STYLE + old.CSS + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
