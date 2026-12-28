"""Round 123. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round123 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round39_html import CSS as OLD
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, pc, signed

REPORT = q.OUT.parent / "lin_round123_20261228"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
LOW, HIGH, TICKS = -5.5, 5.5, (-5, -2.5, 0, 2.5, 5)
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
GATE_ORDER = ("大多數數字都賺更多", "三個時期都沒有少賺", "回檔沒有變深", "不是碰巧", "換一群股票也有用", "贏過隨便挑")
COMBOS = [(rule, who) for rule in q.RULES for who in ("Q", "E2")]

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十二、五十七、六十到六十三輪本機快取，以及交易所和櫃買中心的處置公告。

    python -X utf8 research_lin_round123.py count
    python -X utf8 research_lin_round123.py stocks --workers 4
    python -X utf8 research_lin_round123.py accounts --workers 4
    python -X utf8 research_lin_round123.py summary
    python -X utf8 research_lin_round123_audit.py 4
    python -X utf8 research_lin_round123_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round123.py"
"""


def side(r):
    return "對" if r.low > 0 else "反" if r.high < 0 else "看不出來"


def picture(c):
    """Twenty days after each evening, how much more than other stocks of the day, with 99% ranges in both groups."""
    at = lambda x: f"{100 * (x - LOW) / (HIGH - LOW):.1f}%"
    grid = "".join(f'<u{"" if x else " class=zero"} style="left:{at(x)}"></u>' for x in TICKS)
    x, out = c[(c.after == 20) & (c.period == "全部")].set_index(["name", "who"]), []
    assert LOW < x.low.min() and x.high.max() < HIGH
    for name, title in q.CLAIMS.items():
        marks, words, numbers = "", [], ""
        for who, tag, short in (("electronics", "", "電子"), ("others", "other", "非電子")):
            r = x.loc[(name, who)]
            marks += f'<s class="{tag}" style="left:{at(r.low)};width:calc({at(r.high)} - {at(r.low)})"></s><em class="{tag}{"" if side(r) == "對" else " no"}" style="left:{at(r.value)}"></em>'
            words.append(f"{q.GROUPS[who]} {signed(r.value, 2)} 點（範圍 {num(r.low, 2)} 至 {num(r.high, 2)}，{side(r)}）")
            numbers += f"<span>{short} {signed(r.value, 2)}</span>"
        out.append(f'<div class="row" title="{title}：{"；".join(words)}"><span>{title}</span><i>{grid}{marks}</i><b>{numbers}</b></div>')
    axis = "".join(f'<small style="left:{at(x)}">{signed(x, 1) if x else 0}</small>' for x in TICKS)
    return ('<figure class="rows" role="img" aria-label="三句處置股說法和條件相近股票相比的差距"><figcaption>之後 20 個交易日，比條件差不多的股票多漲幾點？</figcaption>'
            "<p>每一年各算一次再平均。上面藍色是電子股，下面橘色是非電子股。橫條是 99% 範圍；實心代表說對，空心代表沒過或相反。</p>"
            + "".join(out) + f'<div class="row head"><span></span><i>{axis}</i><b></b></div></figure>')


def claim_rows(c, answers):
    x, ans = c[(c.after == 20) & (c.period == "全部")].set_index(["name", "who"]), answers.set_index("claim").answer
    cell = lambda r: f"{signed(r.value, 2)} 點（{num(r.low, 2)} 至 {num(r.high, 2)}）"
    return [[title, ans[k], cell(x.loc[(k, "electronics")]), cell(x.loc[(k, "others")]), f"{int(x.events[k, 'electronics']):,}／{int(x.events[k, 'others']):,}"] for k, title in q.CLAIMS.items()]


def path_rows(c):
    x = c[c.period == "全部"].set_index(["name", "who", "after"]).value
    return [[f"{title}，{q.GROUPS[who]}", *[f"{signed(x[k, who, h], 2)} 點" for h in q.AFTER]] for k, title in q.CLAIMS.items() for who in q.GROUPS]


def account_rows(a):
    x = a[a.base == "now"].set_index(["who", "way", "segment"])
    return [[f"{WHO_NAME[who]}，{q.WAYS[way]}", *[f"{signed(x.cagr[who, way, p])} 點" for p in SPANS], f"{signed(x.mdd[who, way, FULL])} 點", f"{x.better[who, way, FULL]:.0f}%"] for who in WHO_NAME for way in q.WAYS if way != "now"]


def gate_rows(gates):
    x = gates.set_index(["rule", "who", "gate"])
    text = lambda g, v: f"{num(v)}%" if g in ("大多數數字都賺更多", "不是碰巧") else f"{signed(v)} 點"
    cell = lambda k: f"{text(k[2], x.value[k])}（{'過' if x.passed[k] else '沒過'}）"
    return [*[[g, *[cell((r, w, g)) for r, w in COMBOS]] for g in GATE_ORDER], ["通過項數", *[f"{int(gates[(gates.rule == r) & (gates.who == w)].passed.sum())}／6" for r, w in COMBOS]]]


def render(to=REPORT):
    c, answers, gates, a, levels, share, same_b, audit, years = (q.read(n) for n in ("comparisons", "judged", "gates", "against", "levels", "share", "same_as_before", "audit", "years"))
    ans, v = answers.set_index("claim").answer, c[c.period == "全部"].set_index(["name", "who", "after"])
    m, l, s = a.set_index(["who", "way", "base", "segment"]), levels.set_index(["who", "way", "segment"]), share.set_index(["who", "account"])
    gap = lambda who, way, base="now", p=FULL, col="cagr": m.loc[(who, way, base, p), col]
    y = years.assign(year=years.year.astype(str)).set_index(["who", "year"])

    # every sentence below is checked here against the saved tables
    assert ans.to_dict() == dict(released="看不出來", touched="只在電子股對", locked="看不出來") and side(v.loc[("released", "others", 20)]) == "反"
    assert all(v.value["released", w, 5] < -1.9 for w in q.GROUPS) and side(v.loc[("released", "electronics", 5)]) == "反" and side(v.loc[("released", "others", 5)]) == "看不出來"
    assert answers[["electronics_luck", "others_luck"]].max().max() <= .6 and answers.both_luck.max() == 0
    assert {(r, w): int(gates[(gates.rule == r) & (gates.who == w)].passed.sum()) for r, w in COMBOS} == {("skip", "Q"): 1, ("skip", "E2"): 1, ("again", "Q"): 1, ("again", "E2"): 0}
    assert all(gap(w, r) < 0 for w in WHO_NAME for r in q.RULES) and all(gap(w, "skip", "skip_random") < 0 for w in WHO_NAME) and gap("E2", "again", col="mdd") < -4 and -1.3 < gap("Q", "again", col="mdd") < -1.2
    assert gap("Q", "again", p="2024-26") > 2 and gap("Q", "again", p="2017-23") < -1 and gap("E2", "skip", p="2024-26") < -4.9
    assert y.skip["E2", "2024"] - y.now["E2", "2024"] < -9 and same_b[["cagr", "mdd", "entries"]].max().max() < 1e-6 and audit.same.all()

    r30, r37, r60, r62, r63, r87 = (next(q.OUT.parent.glob(f"lin_round{k}_2026*.md")).name for k in (30, 37, 60, 62, 63, 87))
    start = f"""# 第一百二十三輪｜處置股關完出來不是上車機會，避開處置股也會少賺

2026 年 12 月 28 日 · 台灣股票 2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**強哥說處置股「回來之後就是再一次上車的機會」，看不出來；關完出來的頭一個星期反而比較弱。照他的說法買、或是反過來避開處置股，兩套規則都少賺，所以現行做法不改：突破又合格就買，不管有沒有在處置。**

- **關完出來再買，沒有比較好。** 之後 20 個交易日，電子股比條件差不多的股票少 {num(-v.value["released", "electronics", 20], 2)} 點，分不出是不是碰巧；非電子股少 {num(-v.value["released", "others", 20], 2)} 點，確定比較差。
- **處置中碰到五日線又站穩，電子股確實比較好。** 多 {num(v.value["touched", "electronics", 20], 2)} 點，但非電子股看不出來，所以只算對一半。
- **不買處置中的股票，會少賺。** 2017 到 2026 年，研究基準每年少 {num(-gap("Q", "skip"))} 點，正式策略少 {num(-gap("E2", "skip"))} 點，比隨便少買一樣多檔還差。被關起來的常常就是最強的那幾檔。
- **關完出來也當成突破去買，也會少賺。** 研究基準每年少 {num(-gap("Q", "again"))} 點；正式策略少 {num(-gap("E2", "again"))} 點，最大回檔還深了 {num(-gap("E2", "again", col="mdd"))} 點。

"""
    first = f"""## 一、他怎麼說，怎麼測

- **三句話。** 「用處置股讓量縮下來……回來之後就是再一次上車的機會」（2026/5/7）；「用處置股，用量萎縮，讓這張股票降溫去碰五日線，想操作這檔股票的務必打電話來」（5/8）；「我推薦給會員的股票，不是創歷史新高，就是警示股，就是漲不停」（2025/12/22）。
- **資料。** 證交所和櫃買中心的處置公告，2011 到 2026 年。早年很少，2026 年特別多。
- **和誰比。** 處置股多半剛大漲過，直接比不公平。所以同一天的股票互相比，扣掉當天漲跌、爆量幾倍、近 5 天和近 20 天漲跌、平常成交金額和平常震盪，做法同[第六十三輪]({r63})。每一年算一次再平均，免得 2026 年蓋過全部。
- **放進帳戶。** 沿用[第六十二輪]({r62})的 500 組數字和五個星期幾，每組 200 種買進順序。另外配一個「隨便少買」或「隨便多買」一樣多檔的對照。

## 二、三句話對不對？

{table(["他說的", "結論", "電子股差距（99% 範圍）", "非電子股差距（99% 範圍）", "次數，電子／非電子"], claim_rows(c, answers))}

之後不同天數的差距，只作說明：

{table(["和條件差不多的股票比", "1 天", "5 天", "20 天", "40 天"], path_rows(c))}

- **關完出來先弱一個星期。** 5 天後電子股少 {num(-v.value["released", "electronics", 5], 2)} 點，確定比較差；非電子股少 {num(-v.value["released", "others", 5], 2)} 點，但範圍跨過零。和「再一次上車的機會」相反。
- **剛公布處置，電子股方向偏強，但範圍跨過零。** 不能說「被處置就代表強」。
- **碰五日線這句別急著用。** 它只在電子股對，而且處置期間每 5 分鐘或 20 分鐘才撮合一次，有時要先收足款券，照開盤價買到沒有那麼容易。

## 三、放進規則有沒有用？

{table(["和現行規則比，500 組的中間值", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔差，2017–26", "變好的組，2017–26"], account_rows(a))}

{table(["事前標準", "不買處置中的，研究基準", "不買處置中的，正式策略", "出關再上車，研究基準", "出關再上車，正式策略"], gate_rows(gates))}

- **現行規則已經會買到處置股。** 2017 到 2026 年，研究基準的買進訊號有 {num(s.locked["Q", FULL])}% 在處置中，正式策略 {num(s.locked["E2", FULL])}%。拿掉它們，2024 到 2026 年正式策略每年少 {num(-gap("E2", "skip", p="2024-26"))} 點，主要是 2024 年。
- **「出關再上車」有一段很好看，但不穩。** 研究基準 2024 到 2026 年每年多 {num(gap("Q", "again", p="2024-26"))} 點，2017 到 2023 年卻少 {num(-gap("Q", "again", p="2017-23"))} 點。正式策略和非電子股都沒有這個好處。
- 這和[第三十輪]({r30})「拉回的強勢股沒有領漲」、[第三十七輪]({r37})「等拉回沒有可靠好處」一致。

## 四、猜測和限制

- **我猜對的：** 前後兩句看不出來；不買處置股會小輸。**猜錯的：** 我以為碰五日線那句也看不出來，結果電子股是對的；我也以為「出關再上車」差不多，正式策略其實明顯比較差。
- **照事前寫定的決定：** 兩條規則都沒過，現行做法不改。處置天數、出關幾天內、碰哪一條均線都不再換著測。
- **早年只能參考。** 2012 到 2016 年處置股很少，兩條規則只動到大約 1% 的買進訊號。
- **回測照開盤價成交，** 沒有算處置期間分盤撮合、預收款券的不便。
- **正式策略的 AI 名單是事後挑的**（[第八十七輪]({r87})），2024 年以後特別受影響。現在這組數字也剛好特別順（[第六十輪]({r60})），所以看的是 500 組的中間值。
- **碰巧的機會。** 把事件在條件相近的股票裡隨機重排 1,000 次，單一群誤判「說對」最多 {num(answers[["electronics_luck", "others_luck"]].max().max())}%，兩群同時誤判是 0。
- **核對。** 現行規則重跑 {int(same_b.runs.sum()):,} 個結果，和舊存檔完全相同。另寫一套程式從股價重算，{len(audit):,} 項全部相符。

"""
    links = """[事前設計](lin_round123/design.md) · [每年次數](lin_round123/count.csv) · [規則動到幾檔](lin_round123/count_rules.csv) · [每年差距](lin_round123/yearly_gaps.csv) · [各項比較](lin_round123/comparisons.csv) · [三句話判定](lin_round123/judged.csv) · [標準](lin_round123/gates.csv) · [各做法的中間值](lin_round123/levels.csv) · [差距](lin_round123/against.csv) · [每組帳戶結果](lin_round123/results.csv) · [每年成長差距](lin_round123/years.csv) · [和前輪存檔核對](lin_round123/same_as_before.csv) · [獨立核對](lin_round123/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(c) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                       "<title>強哥研究 123｜處置股</title><style>" + STYLE + OLD + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
