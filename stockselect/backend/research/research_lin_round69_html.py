"""Round 69. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import numpy as np

import research_lin_round39_html as old
import research_lin_round69 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, signed

REPORT = q.OUT.parent / "lin_round69_20261227"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
LOW, HIGH, TICKS = -3., 9., (0, 3, 6)
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
GATE_ORDER = ("大多數數字都賺更多", "兩個時期都沒有少賺", "回檔沒有變深", "不是碰巧", "換一群股票也有用", "贏過隨便挑")
PAIRS = (("no_orders", "now", "只買合約負債有增加的"), ("no_orders_random", "now", "隨便少買一樣多檔"), ("no_orders", "no_orders_random", "前者減後者"))

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十七、六十到六十三、六十六、六十八輪本機快取。database 要設 DATABASE_URL，只讀不寫。

    python -X utf8 research_lin_round69_fetch.py
    python -X utf8 research_lin_round69_fetch.py database
    python -X utf8 research_lin_round69.py prepare
    python -X utf8 research_lin_round69.py stocks
    python -X utf8 research_lin_round69.py source
    python -X utf8 research_lin_round69.py accounts --workers 4
    python -X utf8 research_lin_round69.py summary
    python -X utf8 research_lin_round69_audit.py
    python -X utf8 research_lin_round69_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round69.py"
"""


def picture(claims, answers):
    """What more orders brought in 40 days, with 99% ranges."""
    at = lambda x: f"{100 * (x - LOW) / (HIGH - LOW):.1f}%"
    grid = "".join(f'<u{"" if x else " class=zero"} style="left:{at(x)}"></u>' for x in TICKS)
    x, ans, out = claims.set_index(["claim", "who"]), answers.set_index("claim").answer, []
    assert LOW < claims.low.min() and claims.high.max() < HIGH
    for c, label in q.CLAIMS.items():
        marks, words, numbers = "", [], ""
        for who, tag, short in (("electronics", "", "電子"), ("others", "other", "非電子")):
            r = x.loc[(c, who)]
            marks += f'<s class="{tag}" style="left:{at(r.low)};width:calc({at(r.high)} - {at(r.low)})"></s><em class="{tag}{"" if r.side == "對" else " no"}" style="left:{at(r.value)}"></em>'
            words.append(f"{q.GROUPS[who]} {signed(r.value)} 點（範圍 {num(r.low)} 至 {num(r.high)}，{r.side}）")
            numbers += f"<span>{short} {signed(r.value)}</span>"
        out.append(f'<div class="row" title="{label}（{ans[c]}）：{"；".join(words)}"><span>{label}</span><i>{grid}{marks}</i><b>{numbers}</b></div>')
    axis = "".join(f'<small style="left:{at(x)}">{signed(x, 0) if x else 0}</small>' for x in TICKS)
    return ('<figure class="rows" role="img" aria-label="合約負債多的突破股，抱 40 天多漲幾點，附 99% 範圍"><figcaption>合約負債多的突破股，抱 40 天多漲幾點？</figcaption>'
            '<p>2018 到 2026 年，每季同一晚相比，扣掉成交金額大小以後的平均。上藍是電子股，下橘是非電子股。橫條是 99% 範圍；空心代表範圍跨過零，看不出來。</p>'
            + "".join(out) + f'<div class="row head"><span></span><i>{axis}</i><b></b></div></figure>')


def claim_rows(claims, answers):
    x, ans = claims.set_index(["claim", "who"]), answers.set_index("claim").answer
    cell = lambda r: f"{signed(r.value)} 點（{signed(r.low)} 至 {signed(r.high)}）"
    return [[label, cell(x.loc[(c, "electronics")]), cell(x.loc[(c, "others")]), ans[c]] for c, label in q.CLAIMS.items()]


def his_rows(his):
    x = his.set_index("group")
    return [[name, f"{int(x.loc[k, 'count']):,}", f"{x.loc[k, 'listed']:.0f}%", f"{num(x.loc[k, 'level'])}%", f"{x.loc[k, 'more_0']:.0f}%", f"{x.loc[k, 'more_20']:.0f}%", f"{x.loc[k, 'more_50']:.0f}%"] for k, name in (("his", "他叫會員買的"), ("candidates", "同一時期的一般突破股"))]


def account_rows(against):
    x, rows = against.set_index(["way", "base", "who", "segment"]), []
    for who in WHO_NAME:
        for way, base, label in PAIRS:
            full = x.loc[(way, base, who, FULL)]
            rows.append([f"{WHO_NAME[who]}，{label}", *[f"{signed(x.loc[(way, base, who, p), 'cagr'])} 點" for p in SPANS], f"{signed(full.mdd)} 點", f"{full.better:.0f}%"])
    return rows


def gate_rows(gates):
    x, rows = gates.set_index(["who", "gate"]).sort_index(), []
    for g in GATE_ORDER:
        text = (lambda v: f"{num(v)}%") if g in ("大多數數字都賺更多", "不是碰巧") else (lambda v: f"{signed(v, 2 if 0 < abs(v) < .05 else 1)} 點")
        rows.append([g, *[f"{text(x.loc[(w, g), 'value'])}（{'過' if x.loc[(w, g), 'passed'] else '沒過'}）" for w in ("Q", "E2")]])
    return [*rows, ["通過項數", *[f"{int(gates[gates.who == w].passed.sum())}／6" for w in ("Q", "E2")]]]


def least_rows(by_least, touched):
    x, t, rows = by_least.set_index(["way", "base", "who", "segment", "least"]).sort_index(), touched.set_index(["who", "least"]), []
    for f in q.FLOORS:
        rows.append([f"沒有比去年多 {f}% 就不買" if f else "比去年少就不買", *[c for w in ("Q", "E2") for c in (f"{t.loc[(w, f), 'left']:.0f}%", f"{signed(x.loc[('no_orders', 'now', w, FULL, f), 'cagr'])} 點", f"{signed(x.loc[('no_orders', 'no_orders_random', w, FULL, f), 'cagr'])} 點")]])
    return rows


def render(to=REPORT):
    claims, answers, fake, comp, cover, his, gates, against, by_least, touched, years, same_s, other, same_b, audit = (q.read(n) for n in ("claims", "answers", "fake", "comparisons", "coverage", "his", "gates", "against", "by_least", "touched", "years", "same_source", "other_source", "same_as_before", "audit"))
    a, c, h = against.set_index(["way", "base", "who", "segment"]), comp.set_index(["who", "claim", "hold", "control", "span"]), his.set_index("group")
    f, t, y = by_least.set_index(["way", "base", "who", "segment", "least"]).sort_index(), touched.set_index(["who", "least"]), years.set_index(["who", "year"])
    g, e, s = gates.set_index(["who", "gate"]), claims.set_index(["claim", "who"]).value, same_s.iloc[0]
    d = lambda who, p=FULL, col="cagr", base="now", way="no_orders": a.loc[(way, base, who, p), col]
    passed = {w: int(gates[gates.who == w].passed.sum()) for w in ("Q", "E2")}
    whole = comp[comp.span == "全部"]
    clear = whole[(whole.low > 0) | (whole.high < 0)]
    short = c.loc[("electronics", "more", 5, "amount", "全部")]
    change = {w: (y.loc[w, "no_orders"] - y.loc[w, "now"]) for w in WHO_NAME}
    gap = (other.set_index(["claim", "who"]).value - e).abs().max()

    # every sentence below is checked here against the saved tables
    assert set(answers.answer) == {"看不出來"} and set(claims.side) == {"看不出來"}
    assert len(clear) == 1 and len(whole) == 30 and tuple(clear.iloc[0][["who", "claim", "hold", "control"]]) == ("electronics", "more", 5, "amount") and 0 < short.low < .05
    assert passed == dict(Q=4, E2=3) and all(d(w) > 1 for w in WHO_NAME) and all(d(w, p, base="no_orders_random") > .7 for w in WHO_NAME for p in SPANS) and all(d(w, way="no_orders_random") < 0 for w in WHO_NAME)
    assert all(-.05 < d(w, "2017-23") < 0 for w in ("Q", "E2")) and d("Q", "2024-26") > 7 and d("E2", "2024-26") > 3
    assert change["Q"][2023] < -8 and change["Q"].idxmin() == 2023 and all((change["Q"][k] > 0) for k in range(2019, 2027) if k != 2023) and change["E2"][2023] < -3 and change["E2"].idxmin() == 2023
    assert all(d(w, col="mdd") > 1 for w in WHO_NAME) and all(not g.loc[(w, k), "passed"] for w in ("Q", "E2") for k in ("兩個時期都沒有少賺", "不是碰巧"))
    assert h.more_20["his"] < h.more_20["candidates"] and h.level["his"] < h.level["candidates"]
    assert f.loc[("no_orders", "now", "others", FULL, 50), "cagr"] < 0 and all(f.loc[("no_orders", "now", w, FULL, x), "cagr"] > 0 for w in ("Q", "E2") for x in q.FLOORS)
    assert fake.both.max() <= 1 and same_b.gap.max() < 1e-6 and audit.same.all() and s.absent == 0 and gap < .001 and set(np.sign(other.low)) == {-1} and set(np.sign(other.high)) == {1}

    r13, r39, r43, r58, r62, r65, r66, r68 = (next(q.OUT.parent.glob(f"lin_round{n}_2026*.md")).name for n in (13, 39, 43, 58, 62, 65, 66, 68))
    said = "https://www.youtube.com/watch?v=Xuaj8uIBNqY&t=1403s"
    start = f"""# 第六十九輪｜只買合約負債有增加的，回測每年多 1 到 2 點，但靠的是 2024 年以後，沒有全過；規則不改

2026 年 12 月 27 日 · 台灣股票，2017 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**強哥說合約負債高、訂單滿的公司，基本面有支撐。只買合約負債比去年增加的突破股，2017 到 2026 年研究基準每年多 {num(d("Q"))} 點，正式策略多 {num(d("E2"))} 點，也贏過隨便少買一樣多檔。但好處集中在 2024 年以後，六項事前標準只過 {passed["Q"]} 項和 {passed["E2"]} 項，分不出是不是碰巧，所以規則不改。**

- **一檔一檔比，看不出來。** 同一晚、成交金額差不多的突破股，合約負債比去年多兩成以上的，之後 40 個交易日在電子股多漲 {num(e["more", "electronics"])} 點，在非電子股多漲 {num(e["more", "others"])} 點；但每一季差很多，都可能只是碰巧。合約負債多不多，也看不出差別。
- **放進帳戶，2017 到 2023 年合起來沒有好處。** 每年報酬和現行規則幾乎一樣；2024 年以後，研究基準每年多 {num(d("Q", "2024-26"))} 點，正式策略多 {num(d("E2", "2024-26"))} 點。
- **他自己買的，合約負債沒有比較會增加。** 他叫會員買的股票，有列出合約負債的裡面，{h.more_20["his"]:.0f}% 比去年多兩成以上；同一時期的一般突破股是 {h.more_20["candidates"]:.0f}%。

"""
    first = f"""## 一、他說了什麼，怎麼測

- **原話的意思。** 12 月 14 日他說立端的基本面很強，訂單出貨比到 1.5 倍，合約負債高達 3.5 億；最重要的還是型態，但基本面是支撐（[直播片段]({said})）。這是自動翻譯字幕的意思，不是逐字。
- **合約負債**是客人先付了錢、公司還沒交貨的部分，每季財報都有，可以看出訂單滿不滿。[第十三輪]({r13})和[第三十九輪]({r39})都因為缺資料沒有測，這次從公開資料一家一家抓了 2,029 家。訂單出貨比沒有公開資料，不能測。
- **多不多**看它佔近 12 個月營收幾成；**有沒有增加**和去年同一季比。財報從法定期限的隔天才算看得到。這個科目 2018 年才有，所以從 2019 年 5 月起才知道有沒有增加。
- **一檔一檔比。** 加權在季線上的晚上，已經符合突破和營收成長的股票，同一晚互相比，扣掉成交金額大小的影響。
- **放進帳戶。** 用[第六十二輪]({r62})的 500 組數字和五個星期幾，合約負債沒有比去年多 0%、20%、50% 的不買，三種門檻平均分給各組。沒有列出合約負債的照買。對照是同一晚隨便少買一樣多檔。

## 二、一檔一檔比：看不出來

{table(["同一晚的突破股，抱 40 個交易日", "電子股（99% 範圍）", "非電子股（99% 範圍）", "這句話"], claim_rows(claims, answers))}

- **換算法幾乎都一樣。** 改抱 5、20、60 個交易日，不扣成交金額，多扣公司大小，或是換門檻，{len(whole)} 個數字有 {len(whole) - 1} 個看不出來。唯一的例外是電子股只抱 5 天，合約負債多兩成以上的多漲 {num(short.value)} 點，範圍下緣是 {num(short.low, 2)}，幾乎貼著零；非電子股沒有。它不是事前訂的標準，不拿來改規則。

{table(["", "筆數", "有列出合約負債", "佔營收的中間值", "不比去年少", "多兩成以上", "多五成以上"], his_rows(his))}

- 他說合約負債是支撐，實際挑股票時看不出特別看重它。後面三欄只算知道去年數字的。

## 三、放進 500 組帳戶：比較好，但沒有全過

{table(["500 組的中間值", "2017–23", "2024–26", "2017–26", "最大回檔差，2017–26", "變好的組，2017–26"], account_rows(against))}

{table(["事前標準", "研究基準", "正式策略"], gate_rows(gates))}

{table(["2017–26 年，和現行規則比", "研究基準，剔除比例", "每年報酬差", "比隨便少買", "正式策略，剔除比例", "每年報酬差", "比隨便少買"], least_rows(by_least, touched))}

- **不是單純少買的效果。** 隨便少買一樣多檔，兩套規則每年都少賺大約 1 點；挑掉合約負債沒增加的卻多賺，兩個時期、電子和非電子股都贏過隨便少買。最大回檔也淺 {num(min(d(w, col="mdd") for w in WHO_NAME))} 到 {num(max(d(w, col="mdd") for w in WHO_NAME))} 點。
- **但年份差很多。** 研究基準 2019 年以後有七年比較好，唯獨 2023 年的成長少 {num(-change["Q"][2023])} 點；正式策略 2023 年也最差，少 {num(-change["E2"][2023])} 點。把每一年的差距隨機翻正負，有 {num(g.loc[("Q", "不是碰巧"), "value"], 0)}% 和 {num(g.loc[("E2", "不是碰巧"), "value"], 0)}% 的機會也有這麼好，事前訂的是要低於 5%。
- **第二項只差一點點，也照樣算沒過。** 2017 到 2023 年的差距是 {signed(d("Q", "2017-23"), 2)} 和 {signed(d("E2", "2017-23"), 2)} 點，等於沒有差別。就算這一項當成過，還是過不了「不是碰巧」。
- **決定。** 照事前寫定的，沒有全過就不改規則，合約負債也不再換門檻重測。[不買虧損股]({r65})、[不買低價股]({r66})、[不買法人持股少的]({r68})都輸給隨便少買，這一個沒有輸，算是比較像樣的線索；但只有 8 年資料，現在還不能當成有用。

## 四、猜測和限制

- **猜對的。** 兩句話都看不出來，有增加的方向是正的但範圍跨過零，帳戶沒有全過。**猜錯的。** 原本以為會和[第五十八輪]({r58})的毛利率一樣，因為少買讓錢閒著而少賺，結果兩套都多賺。
- **兩個來源沒有完全相同。** 事前寫定 FinMind 和資料庫的合約負債要相同，結果 {int(s["rows"]):,} 筆裡有 {int(s.different)} 筆不同（{num(100 * s.different / s["rows"])}%），一半以上是年底那一季。全部換成資料庫的數字重算，{int(other.known.iloc[0]):,} 個「有沒有多兩成」只有 {int(other.changed.iloc[0])} 個改變，兩句話的四個數字差不到 0.001 點，結論不變。帳戶沒有換資料重跑。
- **核對時抓到一個錯。** 第一次計算漏掉了公司在創新板那段時間公布的營收，走著瞧、泓德能源等 5 家轉上市後，有一年算不出合約負債佔營收幾成。獨立核對對不上才發現，修正後重算；只動到「多不多」這一句，數字差不到 0.05 點，結論不變。「有沒有增加」和帳戶用不到營收，完全沒有變。
- **假世界檢查。** 同一季裡把合約負債隨機打亂 1,000 次，兩群同時被誤判成「說對了」的比例最高 {num(fake.both.max())}%，沒有超過事前訂的 1%。
- **限制。** 2018 年才有這個科目，2019 年 5 月以前的帳戶照現行規則買，所以 2017 到 2023 年的差距會被沖淡。符合條件的股票裡，電子股有 {cover.set_index("who").no_level["electronics"]:.0f}%、非電子股有 {cover.set_index("who").no_level["others"]:.0f}% 看不到合約負債，當成不知道。只看一年內要交貨的部分。正式策略的 AI 名單是事後挑的。
- **核對。** 下市公司用公開資料補上（方法同[第四十三輪]({r43})）；現行規則重跑 {int(same_b.runs.sum())} 種情況，和第六十二、六十三輪存檔相同；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

"""
    links = """[事前設計](lin_round69/design.md) · [資料涵蓋](lin_round69/coverage.csv) · [兩個來源比對](lin_round69/same_source.csv) · [換成資料庫的數字](lin_round69/other_source.csv) · [每季個股比較](lin_round69/quarters.csv) · [各種比較](lin_round69/comparisons.csv) · [兩個說法](lin_round69/claims.csv) · [結論](lin_round69/answers.csv) · [假世界](lin_round69/fake.csv) · [扣訊單對照](lin_round69/his.csv) · [500 組數字](lin_round69/settings.csv) · [每組帳戶結果](lin_round69/results.csv) · [每年成長](lin_round69/years.csv) · [六項標準](lin_round69/gates.csv) · [帳戶差距](lin_round69/against.csv) · [按門檻分](lin_round69/by_least.csv) · [剔除比例](lin_round69/touched.csv) · [和前輪存檔核對](lin_round69/same_as_before.csv) · [獨立核對](lin_round69/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(claims, answers) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                       "<title>強哥研究 69｜合約負債增加的突破股比較會漲嗎？</title><style>" + STYLE + old.CSS + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
