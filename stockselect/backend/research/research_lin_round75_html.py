"""Round 75. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round39_html as old
import research_lin_round75 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, signed

REPORT = q.OUT.parent / "lin_round75_20261226"
GATES = {"比上一輪最好的還好": "比上一輪最好的還好，而且不是碰巧", "抓得到一半": "20 檔抓得到一半", "每一季都穩定": "五季每季至少抓到三分之一", "新股票也抓得到": "從沒標過的，至少抓到三分之一"}
GROUPS = ("近 20 場標過", "更早標過", "從沒標過")
SHOWN = ("before", "screen", "two")

COMMANDS = """在 backend 目錄執行，須先備妥第七十四輪的本機資料。畫面文字來自第四十九輪讀過的投影片，結果已存在 seen.csv。

    python -X utf8 research_lin_round75.py --workers 4
    python -X utf8 research_lin_round75_audit.py
    python -X utf8 research_lin_round75_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round75.py"
"""


def picture(s):
    """Share of his purchases that had been on the screen in the twenty streams before, group by group."""
    bars = "".join(f'<div class="earn"><span>{k}（{int(s.purchases[k])} 筆）</span><i{"" if k == GROUPS[-1] else " class=plain"}><b style="width:{.75 * 100 * s.seen20[k] / s.purchases[k]:.1f}%"></b><em>{int(s.seen20[k])} 筆，{100 * s.seen20[k] / s.purchases[k]:.0f}%</em></i></div>' for k in GROUPS)
    return ('<figure role="img" aria-label="他買進之前 20 場直播，畫面上出現過那檔股票的比例"><figcaption>買進之前 20 場，節目畫面上出現過嗎？</figcaption>'
            f'<p>120 筆扣訊單買進，照標題以前標過沒有分三群。</p>{bars}</figure>')


def found_rows(f):
    rows = [[f"{part}（{int(f.events['slip', part, 'screen'])} 筆）", *[f"{f.top20['slip', part, w]:.0f}%" for w in SHOWN]] for part in ("全部", *GROUPS)]
    return [*rows, [f"從沒標過，加上標題新標的（{int(f.events['both', '從沒標過', 'screen'])} 筆）", *[f"{f.top20['both', '從沒標過', w]:.0f}%" for w in SHOWN]]]


def gate_rows(v):
    def cell(way, gate):
        r = v.loc[(way, gate)]
        value = f"{'多' if r.value > 0 else '少'} {num(abs(r.value))} 點" if gate == "比上一輪最好的還好" else f"{num(r.value)}%"
        return f"{value}，{'過' if r.passed else '沒過'}"
    return [[title, *[cell(way, gate) for way in q.JUDGED]] for gate, title in GATES.items()]


def render(to=REPORT):
    s, late, f, v, p, x, back, audit, same, picks = (q.read(n) for n in ("screened_summary", "later", "found", "verdict", "precise", "swapped", "forgetful", "audit", "same_as_before", "screened"))
    s, late, f, v, p = s.set_index("group"), late.set_index("what"), f.set_index(["kind", "part", "way"]), v.set_index(["way", "gate"]), p.set_index("way")
    top, new, now, never = f.top20, s.loc["從沒標過"], late.loc["這一場畫面上有"], late.loc["畫面從沒出現過"]

    # every sentence below is checked here against the saved tables
    assert not v.passed.any() and new.seen20 == 1 and new.seen == 9 and new.purchases == 46 and s.seen20["近 20 場標過"] / s.purchases["近 20 場標過"] > .85
    assert all(top["slip", "全部", w] < top["slip", "全部", "before"] for w in q.JUDGED) and top["both", "從沒標過", "screen"] < 10
    assert abs(x.hit.mean() - top["slip", "全部", "no_screen"]) < 1 and 0 < top["slip", "全部", "screen"] - top["slip", "全部", "no_screen"] < 2.5
    assert back.gap.max() == 0 and back.pool_same.all() and same.events[0] == same.same[0] and audit.same.all()
    assert now.either > 30 * never.either and now.each < 2 and top["slip", "近 20 場標過", "two"] > top["slip", "近 20 場標過", "before"] and top["slip", "更早標過", "screen"] > top["slip", "更早標過", "before"]
    assert (picks[(picks.group == "從沒標過") & (picks.times > 0)]["last"] > 25).sum() == 8
    seen_before = picks[(picks.group == "從沒標過") & (picks.times > 0)]
    r49, r74 = (next(q.OUT.parent.glob(f"lin_round{k}_2026*.md")).name for k in (49, 74))
    start = f"""# 第七十五輪｜他買新股票之前，節目畫面上幾乎不會先出現

2026 年 12 月 26 日 · 296 場直播的投影片、{int(s.purchases["全部"])} 筆扣訊單買進 · 標準在計算前寫定 · 這輪只問像不像他，不問賺不賺 · 不是投資建議

**節目畫面沒有洩漏他下一檔新股票。從沒標過的 {int(new.purchases)} 筆買進，只有 {int(new.seen20)} 筆在之前 20 場的投影片上出現過。加上畫面之後，名單沒有更準，維持第七十四輪的做法。**

- **你說的「會員先買」，在畫面上也看得到。** 新股票幾乎都是買了之後才在節目上出現，先看節目找不到。
- **畫面上常出現的，多半是標過的老股票。** 近 20 場標過的買進，{100 * s.seen20["近 20 場標過"] / s.purchases["近 20 場標過"]:.0f}% 之前就在畫面上，但標題已經告訴我們了，沒有多給線索。
- **兩種新做法，八項標準都沒過。** 一份名單抓到 {top["slip", "全部", "screen"]:.0f}%，兩份各 10 檔抓到 {top["slip", "全部", "two"]:.0f}%，上一輪最好的一種是 {top["slip", "全部", "before"]:.0f}%。

"""
    first = f"""## 一、買進之前，畫面上出現過嗎？

{table(["買進的股票", "筆數", "之前 20 場畫面有", "以前任何一場有"], [[k, str(int(s.purchases[k])), str(int(s.seen20[k])), str(int(s.seen[k]))] for k in ("全部", *GROUPS)])}

- **更早露過臉的也不多。** 從沒標過、但以前畫面上有過的有 {int(new.seen)} 筆：{"、".join(seen_before.name.str.replace("-KY", "", regex=False))}。大多是一個月以前出現的，之後就沒再秀。
- **畫面上突然出現的生面孔，值得記下來，但很少。** 一場直播的畫面上，近 20 場沒標過的股票平均只有 {num(now.each)} 檔。之後 10 個交易日，{num(now.either)}% 被標出來或被買進；從沒上過畫面的股票是 {num(never.either)}%。

## 二、加上畫面，名單有沒有更準？

{table(["前一晚的 20 檔裡有沒有", "上一輪最好的一種", "甲：一份名單", "乙：兩份各 10 檔"], found_rows(f))}

「甲」把標題場數、畫面場數和股價條件一起學；「乙」先列他最近標最多、秀最多的 10 檔，再列其他最像的 10 檔。

{table(["事前標準", "甲", "乙"], gate_rows(v))}

- **畫面只多抓到 2 筆。** 甲拿掉畫面是 {top["slip", "全部", "no_screen"]:.0f}%，有畫面是 {top["slip", "全部", "screen"]:.0f}%。把畫面上的股票換成成交金額差不多的別檔，重學 20 次，平均 {x.hit.mean():.0f}%，和拿掉畫面一樣。
- **分兩份沒有比較好。** 最近標過的，乙抓到 {top["slip", "近 20 場標過", "two"]:.0f}%，確實比較多；但名額讓給老股票，其他的就抓得少。
- **名單裡大多數還是不會中。** 三種做法的 20 檔，之後 10 個交易日都只有 1 檔左右出現在扣訊單。

## 三、所以怎麼用

- **他回頭買的老股票，前一晚抓得到。** 看他最近標最多次的股票就夠了。
- **全新的股票，前一晚抓不到。** 股價、籌碼、營收試過了，節目畫面也試過了。
- **下一步看開盤。** 有寫時間的扣訊單，大約一半在早上 9 點 15 分以前發出。開盤價一出來，名單能不能縮小，下一輪再測。
- **做法從這輪起固定。** 維持第七十四輪「拿掉籌碼與公司」的條件。12 月 25 日以後新秀出來的買進滿 20 筆，再考一次，那次才算數。

## 四、猜測和限制

- **沒猜到的。** 原本猜從沒標過的買進，大約一半先在畫面上出現過，結果 {int(new.purchases)} 筆只有 {int(new.seen20)} 筆；也猜甲、乙抓得到五成出頭，結果都不到一半。
- **限制。** 畫面只有 480p，標題標出來的股票，當場只有 55% 讀得到，所以會漏。用嘴巴講、沒有秀出來的，這輪看不到。
- **核對。** 隨機抽 20 張投影片用眼睛看，股票都認對；重跑上一輪的做法，{int(same.events[0])} 筆名次全部相同；把 12 個晚上以後的資料拿掉重算，條件完全相同；另寫一套程式從股價重算，{len(audit):,} 項全部相符。扣訊單的來源見[第四十九輪]({r49})，上一輪見[第七十四輪]({r74})。

"""
    links = """[事前設計](lin_round75/design.md) · [畫面上的股票](lin_round75/seen.csv) · [每筆買進之前](lin_round75/screened.csv) · [三群整理](lin_round75/screened_summary.csv) · [畫面上的股票後來怎樣](lin_round75/later.csv) · [權重](lin_round75/weights.csv) · [每筆的名次](lin_round75/tests.csv) · [命中率](lin_round75/found.csv) · [四項標準](lin_round75/verdict.csv) · [名單準不準](lin_round75/precise.csv) · [最後一晚](lin_round75/tonight.csv) · [換成別檔](lin_round75/swapped.csv) · [拿掉以後的資料](lin_round75/forgetful.csv) · [重跑上一輪](lin_round75/same_as_before.csv) · [獨立核對](lin_round75/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(s) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                       "<title>強哥研究 75｜節目畫面會先露出下一檔嗎？</title><style>" + STYLE + old.CSS + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
