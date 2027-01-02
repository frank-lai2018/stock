"""Round 74. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import pandas as pd

import research_lin_round39_html as old
import research_lin_round74 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, signed

REPORT = q.OUT.parent / "lin_round74_20261226"
SHOWN = ("luck", "amount", "old", "pocket", "new")
PARTS = (("全部", "全部"), ("買進前標過", "近 20 場標過的"), ("更早以前標過", "更早以前標過的"), ("從沒標過", "從沒標過的"))
GATES = {"新口味比舊口味好": "新口味比舊口味好，而且不是碰巧", "抓得到一半": "20 檔抓得到一半", "每一季都穩定": "五季每季至少抓到三分之一", "沒標過的也抓得到": "標題新標的，至少抓到三分之一"}

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十一輪本機快取，以及 .local/lin_round74 的資料庫唯讀複製。

    python -X utf8 research_lin_round74.py --workers 4
    python -X utf8 research_lin_round74_audit.py
    python -X utf8 research_lin_round74_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round74.py"
"""


def picture(f):
    """Share of his purchases among the twenty stocks of the evening before, way by way."""
    x = f[(f.kind == "slip") & (f.part == "全部")].set_index("way")
    share = {w: x.luck["new"] if w == "luck" else x.top20[w] for w in SHOWN}
    bars = "".join(f'<div class="earn"><span>{q.WAY_LABELS[w]}</span><i{"" if w == "new" else " class=plain"}><b style="width:{1.6 * v:.1f}%"></b><em>{num(v, 0)}%</em></i></div>' for w, v in share.items())
    return ('<figure role="img" aria-label="前一晚的 20 檔名單，抓到幾成的扣訊單買進"><figcaption>前一晚列 20 檔，抓得到幾成？</figcaption>'
            f'<p>2025 年 10 月到 2026 年 12 月，{int(x.events["new"])} 筆扣訊單買進，他買的那檔在不在前一晚的名單上。</p>{bars}</figure>')


def found_rows(f):
    x, rows = f[f.kind == "slip"].set_index(["part", "way"]), []
    for part, label in PARTS:
        rows.append([f"{label}（{int(x.events[part, 'new'])} 筆）", *[f"{x.top20[part, w]:.0f}%" for w in ("amount", "old", "pocket", "new")]])
    t = f[(f.kind == "title") & (f.part == "全部")].set_index("way")
    return [*rows, [f"標題新標的（{int(t.events['new'])} 檔）", *[f"{t.top20[w]:.0f}%" for w in ("amount", "old", "pocket", "new")]]]


def gate_rows(v):
    text = {"新口味比舊口味好": lambda r: f"多 {num(r.value)} 點，碰巧的機會 {num(r.other)}%", "抓得到一半": lambda r: f"{num(r.value)}%", "每一季都穩定": lambda r: f"最差的一季 {num(r.value)}%", "沒標過的也抓得到": lambda r: f"{num(r.value)}%"}
    return [[GATES[r.gate], text[r.gate](r), "過" if r.passed else "沒過"] for r in v.itertuples()]


def tonight_rows(t):
    said = lambda r: f"近 20 場標過 {int(r.named20)} 場" if r.named20 else "以前標過" if r.ever else "沒標過"
    return [[f"{r.place}. {r.name} {r.stock}", r.industry, said(r), "秀過" if r.slip else "—", f"{r.amount / 1e8:,.0f} 億", f"{signed(100 * r.bias, 0)}%", f"{signed(100 * r.r20, 0)}%"] for r in t.itertuples()]


def render(to=REPORT):
    f, v, o, p, w, a, t, same, luck, back, audit, e, names = (q.read(n) for n in ("found", "verdict", "order_summary", "precise", "followed", "weights", "tonight", "same_as_before", "nobody", "forgetful", "audit", "events", "tests"))
    s, h = f[f.kind == "slip"].set_index(["part", "way"]), f[f.kind == "title"].set_index(["part", "way"])
    o, p, w, v2 = o.set_index("part"), p.set_index("way"), w.set_index("quarter"), v.set_index("gate")
    fresh, again, every = o.loc["買進前 20 場沒標過"], o.loc["買進前 20 場標過"], o.loc["全部"]
    top, last = s.top20, a[(a.way == "new")].sort_values("month").iloc[-1]
    main = sorted(q.NEW, key=lambda k: -abs(last[k]))[:6]
    quarters = [top[k, "new"] for k in q.QUARTERS]
    far = names[(names.kind == "slip") & (names.way == "new") & (names.position > 100)]
    strangers = far[~far.ever]

    # every sentence below is checked here against the saved tables
    assert v.passed.tolist() == [True, False, False, False]
    assert fresh.rose > 75 and fresh.same_day > 60 and fresh.first_day > 50 and fresh.later / fresh.purchases > .95 and every.wait == 0
    assert 40 < top["全部", "new"] < 42 and top["全部", "old"] < 28 and top["買進前標過", "new"] > 50 and top["買進前標過", "pocket"] > 80 and 30 < top["買進前沒標過", "new"] < 33.3 and h.top20["全部", "new"] < 20
    assert h.top20["全部", "old"] > h.top20["全部", "new"] and abs(quarters[0] - min(quarters)) < 1e-9 and max(quarters) == quarters[-1] and quarters[1] < 100 / 3 and quarters[2] > 40
    assert set(main) == {"amount", "bias", "tech", "slip", "named20", "rev_yoy"} or main[0] == "amount", main
    assert top["更早以前標過", "new"] > 60 and 8 < top["從沒標過", "new"] < 10 and top["從沒標過", "old"] < 10 and h.top20["從沒標過", "new"] < 10 and s.events["買進前標過", "new"] + s.events["更早以前標過", "new"] + s.events["從沒標過", "new"] == s.events["全部", "new"] and len(strangers) > .75 * len(far)
    assert min(quarters[2:]) > max(quarters[:2]) and len(names[names.way == "new"]) == s.events["全部", "new"] + h.events["全部", "new"]
    assert top["全部", "no_pocket"] < 33 and top["全部", "no_chips"] > 46 and abs(top["全部", "no_peers"] - top["全部", "new"]) < .1 and abs(top["全部", "with_ai"] - top["全部", "new"]) < .1
    assert .9 < p.slip["new"] < 1.1 and 5.5 < p.either["new"] < 6.5 and p.either["luck"] < .5 and 9 < p.jumped_named["new"] < 10 and p.jumped_named["luck"] < 2
    assert all(w.new[k] > w.etf[k] for k in ("2025Q4", "2026Q1", "2026Q2")) and w.new["2026Q3"] < w.etf["2026Q3"] and w.new["2026Q4"] < w.every["2026Q4"] - 6
    assert same.in20[0] == same.in20[1] == 44 and same.in20[2] == 40 and 3 < same.top20[0] - same.top20[2] < 4.5 and luck.hit.mean() < 3 and back.gap.max() == 0 and back.pool_same.all() and audit.same.all()
    assert str(t.day[0])[:10] == "2026-12-24" and len(t) == 20
    r39, r49, r50, r51 = (next(q.OUT.parent.glob(f"lin_round{k}_2026*.md")).name for k in (39, 49, 50, 51))
    start = f"""# 第七十四輪｜強哥公布之前，前一晚列 20 檔，抓得到他四成的買進

2026 年 12 月 26 日 · {int(every.purchases)} 筆扣訊單買進、296 場直播標題，2025 年 6 月到 2026 年 12 月 24 日 · 標準在計算前寫定 · 這輪只問像不像他，不問賺不賺 · 不是投資建議

**可以在他公布之前找到一部分，但還說不上穩定。新做法每晚列 20 檔，抓到 {top["全部", "new"]:.0f}% 的買進；第五十一輪的舊做法是 {top["全部", "old"]:.0f}%，亂猜是 2%。他以前標過的股票，過半抓得到；從沒標過的，十檔大約只抓到一檔。**

- **你的觀察是對的：會員先買、漲停、才公布。** 近 20 場沒標過的股票，他買了以後，{fresh.rose:.0f}% 在標題標出來時已經漲過一根 9% 以上。
- **但時間很短，多半是同一天。** {fresh.same_day:.0f}% 買進當天晚上就標出來，而且有 {fresh.first_day:.0f}% 買進當天就漲 9% 以上。等直播一定來不及，只有前一晚的名單有用。
- **最有用的線索，是他自己標過誰。** 近 20 場標過的股票，再買的時候新做法抓到 {top["買進前標過", "new"]:.0f}%；只把他標最多次的 20 檔列出來，就有 {top["買進前標過", "pocket"]:.0f}%。更早標過、最近沒標的，新做法抓到 {top["更早以前標過", "new"]:.0f}%。
- **全新的股票抓不到。** 從沒標過的 {int(s.events["從沒標過", "new"])} 筆，前一晚的名單只抓到 {top["從沒標過", "new"]:.0f}%。
- **名單上大多數不會中。** 20 檔裡，之後 10 個交易日平均只有 1 檔出現在扣訊單，加上標題大約 {p.either["new"]:.0f} 檔。
- **像他，不等於會賺。** 最近一季照名單買抱 20 天，平均賠 {-w.new["2026Q4"]:.0f}%，比全部候選股的 {-w.every["2026Q4"]:.0f}% 還多。

"""
    first = f"""## 一、會員先買，漲停，才公布

| 買進之後 | 近 20 場沒標過（{int(fresh.purchases)} 筆） | 近 20 場標過（{int(again.purchases)} 筆） |
| --- | ---: | ---: |
| 後來有出現在標題 | {int(fresh.later)} 筆 | {int(again.later)} 筆 |
| 買進當天就標出來 | {fresh.same_day:.0f}% | {again.same_day:.0f}% |
| 標出來時，已經漲過一根 9% 以上 | {fresh.rose:.0f}% | {again.rose:.0f}% |
| 買進當天就漲 9% 以上 | {fresh.first_day:.0f}% | {again.first_day:.0f}% |
| 買進前一晚到標出來，漲了多少（中位數） | {signed(fresh.gain)}% | {signed(again.gain)}% |

- **看標題才買，已經慢了一根。** 近 20 場沒標過的股票，標題出來時中位數已經漲了 {num(fresh.gain, 0)}%。
- **這不是他的勝率。** 扣訊單是他挑過才秀的，買了沒漲的可能不會秀。

## 二、前一晚的名單，抓得到幾成？

{table(["前一晚的 20 檔裡有沒有", "只看成交金額", "舊口味", "只看口袋", "新口味"], found_rows(f))}

「口袋」就是他近 20 場標過的股票，標過最多次的排前面。最後一列是前 20 場都沒標、標題新標出來的股票，看它大漲的前一晚。其中從沒標過的 {int(h.events["從沒標過", "new"])} 檔，新口味只抓到 {h.top20["從沒標過", "new"]:.0f}%。「更早以前」和「從沒標過」是看完結果才拆的，只作說明。

{table(["事前標準", "結果", ""], gate_rows(v))}

- **後三季比前兩季準。** 五季依序是 {"、".join(f"{x:.0f}%" for x in quarters)}。但每季只有十幾到二十幾筆，還不能說以後都這麼準。
- **口袋最重要。** 拿掉口袋，只剩 {top["全部", "no_pocket"]:.0f}%。拿掉籌碼與公司那 8 項，反而有 {top["全部", "no_chips"]:.0f}%；這是看完結果才知道的，要換一批新單子才能確認。同業和 AI 題材，加不加都一樣。
- **他看重什麼。** 權重最大的是{"、".join(q.LABELS[k] for k in main)}。
- **名單拉長就抓得多。** 新口味列 10 檔抓到 {s.top10["全部", "new"]:.0f}%，30 檔 {s.top30["全部", "new"]:.0f}%，50 檔 {s.top50["全部", "new"]:.0f}%。
- **抓不到的。** {len(far)} 筆排在 100 名以外，其中 {len(strangers)} 筆是從沒標過的，例如{"、".join(strangers.sort_values("position").tail(5).name.str.replace("*", "", regex=False))}。用這些公開條件看不出他為什麼挑。

## 三、怎麼用

- **兩份名單分開看比較合理。** 最近標過的看口袋，更早標過的看口味。兩份合起來能抓多少，下一輪再測。
- **名單上近 20 場沒標過的股票，隔天如果漲 9% 以上**，當天或下一場被標出來的機會是 {num(p.jumped_named["new"])}%，一般股票是 {num(p.jumped_named["luck"])}%。
- **出場。** 扣訊單裡的賣出只有 14 張，全部是獲利了結；標題不標了也不能當成賣出（[第五十輪]({r50})）。所以進場可以參考他，出場要照自己的規則。

照名單買，隔天開盤進、抱 20 個交易日，不扣成本：

{table(["買進的季", "新口味 20 檔", "全部候選股", "0050"], [[k, *[f"{signed(w[c][k])}%" for c in ("new", "every", "etf")]] for k in ("全部", *q.QUARTERS)])}

前三季大盤漲得多，名單跟著衝；最近一季大盤轉弱，名單跌得更深。[第五十一輪]({r51})往前測 13 年，這種口味沒有贏過其他電子股。

## 四、12 月 24 日晚上的 20 檔

這是「最像他會買的」，不是推薦。加權還在季線下，照我們的規則現在不買。

{table(["名次", "產業", "標題", "扣訊單", "每天成交", "離 20 日線", "近 20 日"], tonight_rows(t))}

## 五、猜測和限制

- **猜對的。** 新口味比較好，主要靠口袋；抓到四成多，不到一半；標題新標的只抓到不到兩成。**沒猜到的。** 加上籌碼與公司的條件反而比較差。
- **限制。** 沒秀出來的買進看不到，名單上「沒中」的股票，有些可能會員真的買了。資料只有一年半。標題新標的股票，學的時候只和其他近 20 場沒標過的比。設計寫 119 筆買進，補上 12 月 24 日的股價後，新漢那筆也能算，所以是 {int(every.purchases)} 筆，考試考了 {int(s.events["全部", "new"])} 筆。
- **有一項防呆沒過，原因查清楚了。** 用第五十一輪的考法重跑，前 20 名是 {same.top20[2]:.0f}%，那一輪是 {same.top20[0]:.0f}%，差 {num(same.top20[0] - same.top20[2], 0)} 點，超過事前訂的 3 點。改用第五十一輪的資料跑這輪的程式，兩邊都是 {int(same.in20[0])} 筆，所以差別來自資料版本，不是程式算錯。
- **核對。** 每次只用當月以前公開的資料學；把 12 個晚上以後的資料全部拿掉重算，條件完全相同；把他買的換成隨便一檔重學 20 次，命中率 {num(luck.hit.mean())}%，和亂猜的 {num(luck.luck.mean())}% 差不多；另寫一套程式從股價重算，{len(audit):,} 項全部相符。口味的來源見[第三十九輪]({r39})、[第四十九輪]({r49})。

"""
    links = """[事前設計](lin_round74/design.md) · [先後順序](lin_round74/order_summary.csv) · [每筆的先後](lin_round74/order.csv) · [學的對象](lin_round74/events.csv) · [權重](lin_round74/weights.csv) · [每筆的名次](lin_round74/tests.csv) · [命中率](lin_round74/found.csv) · [四項標準](lin_round74/verdict.csv) · [名單準不準](lin_round74/precise.csv) · [照名單買](lin_round74/followed.csv) · [最後一晚](lin_round74/tonight.csv) · [和第五十一輪比](lin_round74/same_as_before.csv) · [換成隨便一檔](lin_round74/nobody.csv) · [拿掉以後的資料](lin_round74/forgetful.csv) · [新增的標題](lin_round74/titles_more.csv) · [電子業的範圍](lin_round74/industries.csv) · [獨立核對](lin_round74/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(f) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                       "<title>強哥研究 74｜公布之前找得到他會買的股票嗎？</title><style>" + STYLE + old.CSS + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
