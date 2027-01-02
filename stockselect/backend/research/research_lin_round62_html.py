"""Round 62. Generate Markdown and a self-contained page from the saved results; rounds 52 and 57 are quoted, nothing is recomputed here."""
import re

import research_lin_round39_html as old
import research_lin_round62 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round52_html import RULE
from research_lin_round57_html import MORE, num, pc, signed

REPORT, OVERVIEW = q.OUT.parent / "lin_round62_20261225", "lin_overview_20261225.md"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
LOW, HIGH, TICKS = -12, 16, (-10, -5, 0, 5, 10, 15)                       # points a year in the picture


def worth(v, answers):
    """What every rule adds a year in both groups, with its range; a hollow dot is a rule that does not pass."""
    at = lambda x: f"{100 * (x - LOW) / (HIGH - LOW):.1f}%"
    grid = "".join(f'<u{"" if x else " class=zero"} style="left:{at(x)}"></u>' for x in TICKS)
    x, out = v.set_index(["who", "key"]), []
    assert LOW < v.low.min() and v.high.max() < HIGH
    for k in sorted(q.RULES, key=lambda k: -x.gain["electronics", k]):
        marks, words, numbers = "", [], ""
        for who, tag, short in (("electronics", "", "電子"), ("others", "other", "非電子")):
            r = x.loc[(who, k)]
            marks += f'<s class="{tag}" style="left:{at(r.low)};width:calc({at(r.high)} - {at(r.low)})"></s><em class="{tag}{"" if r.verdict in q.GOOD else " no"}" style="left:{at(r.gain)}"></em>'
            words.append(f"{q.WHO[who]}每年 {signed(r.gain)} 點，範圍 {num(r.low)} 至 {num(r.high)}，{r.better:.0f}% 的組變好，{r.verdict}")
            numbers += f"<span>{short} {signed(r.gain)}</span>"
        out.append(f'<div class="row" title="{RULE[k]}（{answers[k]}）：{"；".join(words)}"><span>{RULE[k]}</span><i>{grid}{marks}</i><b>{numbers}</b></div>')
    axis = "".join(f'<small style="left:{at(x)}">{signed(x, 0) if x else 0}</small>' for x in TICKS)
    return ('<figure class="rows" role="img" aria-label="七條規則換了 500 組數字後，平均每年多賺幾點"><figcaption>加上這條規則，平均每年多賺幾點？</figcaption>'
            '<p>500 組數字的平均。上面藍色是電子股，下面橘色是非電子股。橫條是 99% 範圍；實心的有過關，空心的沒有。</p>' + "".join(out) + f'<div class="row head"><span></span><i>{axis}</i><b></b></div></figure>')


COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十二、五十七、六十、六十一輪本機快取。

    python -X utf8 research_lin_round62.py check
    python -X utf8 research_lin_round62.py all
    python -X utf8 research_lin_round62.py summary
    python -X utf8 research_lin_round62.py short
    python -X utf8 research_lin_round62_audit.py
    python -X utf8 research_lin_round62_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round62.py"
"""


def rule_rows(v, answers):
    """One line per rule: the answer, and points a year and share of sets in both groups."""
    x = v.set_index(["who", "key"])
    return [[RULE[k], answers[k], *[f(x.loc[(who, k)]) for who in q.WHO for f in (lambda r: f"{signed(r.gain)} 點", lambda r: f"{r.better:.0f}%")]] for k in sorted(q.RULES, key=lambda k: -x.gain["electronics", k])]


def label_rows(v, answers):
    """The labels with one set of numbers in rounds 52 and 57 beside those of 500 sets."""
    x, a = v.set_index(["who", "key"]), answers.set_index("key")
    return [[RULE[k], *[words for who in q.WHO for words in (a[f"verdict_{who}"][k], x.verdict[who, k])]] for k in sorted(q.RULES, key=lambda k: -x.gain["electronics", k])]


def whole_rows(w, etf):
    """The middle of the 500 sets without any rule and with all seven."""
    x = w.set_index(["who", "segment"])
    rows = [[f"{name}，{words}", *[pc(x.loc[(who, p), col]) for p in SPANS], pc(x.loc[(who, FULL), f"{col}_mdd"]), f"{x.loc[(who, FULL), ahead]:.0f}%"] for who, name in q.WHO.items() for col, words, ahead in (("none", "隨便買", "none_ahead"), ("all", "七條全用", "ahead"))]
    return rows + [["0050 含息", *[pc(etf.cagr[p]) for p in SPANS], pc(etf.mdd[FULL]), "—"]]


def short_rows(t):
    """The short version against all seven rules."""
    x = t.set_index(["who", "segment"])
    return [[f"{name}，{p.replace('-', '–')}", *[pc(x.loc[(who, p), c]) for c in ("cagr_all", "cagr")], f"{signed(x.loc[(who, p), 'change'])} 點", f"{signed(x.loc[(who, p), 'deeper'])} 點", f"{x.loc[(who, p), 'better']:.0f}%"] for who, name in q.WHO.items() for p in SPANS]


def render(to=REPORT):
    v, a, days, place, w, t, f, same, audit = (q.read(n) for n in ("verdict", "answers", "by_day", "by_place", "whole", "short", "fake", "same_as_before", "audit"))
    etf, answers, before, luck = q.r60.benchmark(), a.set_index("key").answer, a.set_index("key"), f.set_index("key").both
    x, day, step = v.set_index(["who", "key"]), days.set_index(["who", "key"]), place.set_index(["who", "key", "before"])
    full, less = w.set_index(["who", "segment"]), t.set_index(["who", "segment"])
    gain, fall, good = x.gain, x[f"fall_{FULL}"], lambda who: [r for r in q.RULES if x.verdict[who, r] in q.GOOD]
    earning, left = ("breakout", "order", "trail", "revenue", "pattern"), [r for r in q.RULES if r not in t.rules.iloc[0].split("、")]
    # what the sentences below say
    assert answers.to_dict() == dict(breakout="怎麼換都有用", revenue="怎麼換都有用", order="怎麼換都有用", trail="只在非電子股有用", pattern="看不出來", above="看不出來", weak="看不出來")
    assert gain["electronics"].idxmax() == gain["others"].idxmax() == "breakout" and x.better["electronics", "trail"] < 75 and all(0 < gain[who, "pattern"] < 1 for who in q.WHO)
    assert all(gain[who, r] < 0 for who in q.WHO for r in ("above", "weak")) and x.calmer["electronics", "above"] and x.calmer["electronics", "weak"] and all(x.calmer[who, "trail"] for who in q.WHO)
    assert abs(x.better["others", "order"] - 75) < 1e-9 and x.low["electronics", "revenue"] < 0 < x.stock_low["electronics", "revenue"]
    assert [r for r in q.RULES if all((day.loc[(who, r), list("01234")] > 0).all() for who in q.WHO)] == ["breakout", "revenue", "order", "trail"]
    assert all(before.gain_electronics[r] > gain["electronics", r] > 0 for r in earning) and all(x.verdict["electronics", r] == "看不出來" and before.verdict_electronics[r] == "站得住" for r in ("pattern", "trail"))
    assert [(before.verdict_others[r], x.verdict["others", r]) for r in ("breakout", "order")] == [("可能有用", "站得住"), ("看不出來", "站得住")] and sum(before.verdict_others[r] != x.verdict["others", r] for r in q.RULES) == 2
    assert 50 < full.ahead["electronics", FULL] < 56 and full.ahead["electronics", "2024-26"] < 35 and full.ahead["others", FULL] < 1 and full.better["electronics", FULL] > 95 and full.better["others", FULL] == 100 and full.none_ahead.max() == 0
    assert left == ["pattern", "weak"] and not t.enough.any() and less.change["electronics", FULL] < -1 and less.deeper["electronics", FULL] < -1 and less.change["others", FULL] > 0 and less.change["others", "2024-26"] < -4
    assert step.gain["electronics", "weak", 0] < -5 and 0 < step.gain["electronics", "weak", 6] < 1 and step.fall["electronics", "weak", 6] > 4
    assert luck.weak > 5 and luck.drop("weak").max() < 2 and same.gap.max() == 0 and len(same) == 32 and audit.same.all()
    r44, r52, r57, r60 = (next(q.OUT.parent.glob(f"lin_round{n}_2026*.md")).name for n in (44, 52, 57, 60))
    start = f"""# 第六十二輪｜換掉我們訂的數字，三條規則還是有用

2026 年 12 月 25 日 · 台灣股票，2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**「只買突破的」「營收要成長」「法人和營收創高的先買」，換 500 組數字、換到非電子股都有用。** 前兩輪發現，我們訂的數字剛好挑到好的，所以這輪連數字和星期幾一起換掉，重看七條規則各值多少。現行做法不改。

- **只買突破的最值錢。** 電子股每年多賺 {num(gain["electronics", "breakout"])} 點，非電子股多 {num(gain["others", "breakout"])} 點。
- **沒跌就續抱，主要是讓回檔變淺。** 2017 到 2026 年的最大回檔，電子股淺 {num(fall["electronics", "trail"])} 點，非電子股淺 {num(fall["others", "trail"])} 點。多賺的部分，電子股只有 {x.better["electronics", "trail"]:.0f}% 的組變好，沒有過關。
- **型態要強，幾乎沒有多賺。** 兩群每年都多不到 1 點。
- **大盤兩條看不出多賺，好處是跌得少。** 電子股同一段的最大回檔，大盤轉弱全部賣淺 {num(fall["electronics", "weak"])} 點，季線上才買淺 {num(fall["electronics", "above"])} 點。
- **七條還是要一起用。** 拿掉型態和大盤轉弱全部賣，電子股每年少 {num(-less.change["electronics", FULL])} 點，最大回檔深 {num(-less.deeper["electronics", FULL])} 點。

"""
    first = f"""## 一、怎麼測

- **換數字。** 突破幾週、停損幾成這些數字，用[第六十輪]({r60})的 500 組小改。每週看哪一天也換，五天各 100 組。
- **一條一條加。** 每組隨機排一個順序，從「隨便買」加到七條全用。加上某一條時多賺多少，就是它的功勞。
- **兩群公司。** 電子股，和沒有拿來挑規則的[非電子股]({r57})。
- **怎樣算過關。** 三個時期都多賺，而且至少 75% 的組變好。兩群都過，才叫「怎麼換都有用」。

## 二、每條規則值多少？

{table(["規則，2012–26 年", "答案", "電子股，每年", "變好的組", "非電子股，每年", "變好的組"], rule_rows(v, answers))}

- **先買的順序，在非電子股是壓線過關。** 剛好 {x.better["others", "order"]:.0f}% 的組變好。
- **營收在電子股，看帳戶還不夠確定。** 每年多賺的範圍從 {num(x.low["electronics", "revenue"])} 到 {num(x.high["electronics", "revenue"])} 點，包含零。一檔一檔比才清楚：有成長的多漲 {num(x.stock["electronics", "revenue"])} 點，範圍 {num(x.stock_low["electronics", "revenue"])} 到 {num(x.stock_high["electronics", "revenue"])}。
- **四條規則不管星期幾看都多賺。** 突破、營收、先買的順序、續抱，兩群、五天都是正的。

## 三、和只用一組數字時比

「以前」是[第五十二輪]({r52})和[第五十七輪]({r57})，只用現行那組數字。

{table(["規則", "電子股，以前", "電子股，這輪", "非電子股，以前", "非電子股，這輪"], label_rows(v, a))}

- **會多賺的五條，在電子股都縮水。** 突破從每年 {num(before.gain_electronics["breakout"])} 點剩 {num(gain["electronics", "breakout"])} 點，先買的順序從 {num(before.gain_electronics["order"])} 剩 {num(gain["electronics", "order"])}，續抱從 {num(before.gain_electronics["trail"])} 剩 {num(gain["electronics", "trail"])}。以前有一部分是數字剛好挑得好，算到規則頭上了。
- **型態和續抱，在電子股從「站得住」掉到「看不出來」。**
- **非電子股反而有兩條升級。** 突破和先買的順序都變成「站得住」。

## 四、七條全用，能期待多少？

{table(["每年報酬，500 組的中間值", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔，2017–26", "贏過 0050 的組，2017–26"], whole_rows(w, etf))}

- **比隨便買好很多。** 2017 到 2026 年，電子股有 {full.better["electronics", FULL]:.0f}% 的組變好，非電子股是全部。
- **電子股和 0050 差不多。** 2017 到 2026 年有 {full.ahead["electronics", FULL]:.0f}% 的組贏過它；只看 2024 年以後，0050 每年 {pc(etf.cagr["2024-26"])}，只剩 {full.ahead["electronics", "2024-26"]:.0f}% 的組贏過。
- **非電子股贏不了 0050。** 500 組只有 {round(5 * full.ahead["others", FULL])} 組贏過。

## 五、可以只留一部分嗎？不行

精簡版留五條：兩群都過關的，加上兩群都能讓回檔變淺的。拿掉的是「型態要強」和「大盤轉弱全部賣」。

{table(["每年報酬，500 組的中間值", "七條全用", "精簡版", "每年差", "最大回檔差", "精簡版賺更多的組"], short_rows(t))}

「差」是同一組數字先相減，再取中間值，所以和前兩欄相減不完全一樣。

- **電子股不夠用。** 2017 到 2026 年每年少 {num(-less.change["electronics", FULL])} 點，最大回檔深 {num(-less.deeper["electronics", FULL])} 點。事前訂的上限都是 1 點。
- **非電子股也不夠用。** 整段每年多 {num(less.change["others", FULL])} 點，但 2024 年以後每年少 {num(-less.change["others", "2024-26"])} 點。
- **大盤轉弱全部賣，要搭配其他規則才不吃虧。** 這是看過結果才查的。電子股第一個加它，每年少 {num(-step.gain["electronics", "weak", 0])} 點；其他六條都有了才加，差不多打平（每年多 {num(step.gain["electronics", "weak", 6])} 點），最大回檔還是淺 {num(step.fall["electronics", "weak", 6])} 點。[第四十四輪]({r44})看到的好處，是大盤轉強時有錢換股；可能要先會挑股票，換股才有用。這是我的解讀，沒有另外驗證。

"""
    second = f"""## 六、猜測和限制

- **猜對的。** 突破和營收怎麼換都有用；大盤兩條看不出多賺。
- **猜錯的。** 我以為續抱兩群都會過，結果電子股沒過；以為先買的順序最多只在電子股過，結果兩群都過。
- **大盤轉弱全部賣的答案，只能當參考。** 在規則完全沒用的假世界裡，它有 {num(luck.weak)}% 的機會被誤判成「怎麼換都有用」，略高於事前訂的 5%。這次它沒有過關，所以不影響結論。其他六條最高 {num(luck.drop("weak").max())}%。
- **500 組用的是同一段歷史。** 買的股票大半重疊，不是 500 次獨立的檢驗。
- **七條規則是從同一段電子股歷史挑出來的。** 這輪量不到挑規則的運氣，所以非電子股的結果比較可信。
- **核對。** 用現行數字跑 {len(same)} 種情況，和第五十二、五十七輪的存檔完全相同；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

**研究先停在這一輪。** 到目前為止的結論和做法，整理在[強哥選股邏輯總整理]({OVERVIEW})。

"""
    links = """[事前設計](lin_round62/design.md) · [500 組數字](lin_round62/settings.csv) · [每組的結果](lin_round62/results.csv) · [每條規則](lin_round62/verdict.csv) · [答案和以前的標籤](lin_round62/answers.csv) · [按星期幾分](lin_round62/by_day.csv) · [前面已經有幾條規則](lin_round62/by_place.csv) · [一檔一檔比](lin_round62/stocks.csv) · [七條全用](lin_round62/whole.csv) · [精簡版](lin_round62/short.csv) · [精簡版每組的結果](lin_round62/short_results.csv) · [假的世界](lin_round62/fake.csv) · [假世界的標籤](lin_round62/fake_worlds.csv) · [和存檔核對](lin_round62/same_as_before.csv) · [核對結果](lin_round62/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + second + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + worth(v, answers) + MD.render(first + second + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 62｜換掉我們訂的數字，規則還有用嗎</title><style>'
                                       + STYLE + old.CSS + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
