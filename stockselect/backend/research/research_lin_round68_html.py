"""Round 68. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round39_html as old
import research_lin_round68 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, signed

REPORT = q.OUT.parent / "lin_round68_20261225"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
LOW, HIGH, TICKS = -4., 4., (-2, 0, 2)
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
GATE_ORDER = ("大多數數字都賺更多", "三個時期都沒有少賺", "回檔沒有變深", "不是碰巧", "換一群股票也有用", "贏過隨便挑")
PAIRS = (("no_loose", "now", "不買法人沒什麼持有的"), ("no_loose_random", "now", "隨便少買一樣多檔"), ("no_loose", "no_loose_random", "前者減後者"))

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十七、六十到六十三、六十六輪本機快取。database 和 zeros 要設 DATABASE_URL，只讀不寫。

    python -X utf8 research_lin_round68_fetch.py database
    python -X utf8 research_lin_round68_fetch.py zeros
    python -X utf8 research_lin_round68_fetch.py delisted
    python -X utf8 research_lin_round68.py prepare
    python -X utf8 research_lin_round68.py stocks
    python -X utf8 research_lin_round68.py accounts --workers 4
    python -X utf8 research_lin_round68.py summary
    python -X utf8 research_lin_round68_audit.py
    python -X utf8 research_lin_round68_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round68.py"
"""


def picture(claims, answers):
    """What more holdings brought in 40 days, with 99% ranges."""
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
    return ('<figure class="rows" role="img" aria-label="法人持股比較多的突破股，抱 40 天多漲幾點，附 99% 範圍"><figcaption>法人持股比較多的突破股，抱 40 天多漲幾點？</figcaption>'
            '<p>2013 到 2026 年，每季同一晚相比，扣掉成交金額大小以後的平均。上藍是電子股，下橘是非電子股。橫條是 99% 範圍；空心代表範圍跨過零，看不出來。</p>'
            + "".join(out) + f'<div class="row head"><span></span><i>{axis}</i><b></b></div></figure>')


def claim_rows(claims, answers):
    x, ans = claims.set_index(["claim", "who"]), answers.set_index("claim").answer
    cell = lambda r: f"{signed(r.value)} 點（{signed(r.low)} 至 {signed(r.high)}）"
    return [[label, cell(x.loc[(c, "electronics")]), cell(x.loc[(c, "others")]), ans[c]] for c, label in q.CLAIMS.items()]


def his_rows(his):
    x = his.set_index("group")
    return [[name, f"{int(x.loc[k, 'count']):,}", f"{num(x.loc[k, 'foreign'])}%", f"{num(x.loc[k, 'trust'])}%", f"{x.loc[k, 'under_10']:.0f}%", f"{x.loc[k, 'trust_over_1']:.0f}%"] for k, name in (("his", "他叫會員買的"), ("candidates", "同一時期的一般突破股"))]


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
        text = (lambda v: f"{num(v)}%") if g in ("大多數數字都賺更多", "不是碰巧") else (lambda v: f"{signed(v)} 點")
        rows.append([g, *[f"{text(x.loc[(w, g), 'value'])}（{'過' if x.loc[(w, g), 'passed'] else '沒過'}）" for w in ("Q", "E2")]])
    return [*rows, ["通過項數", *[f"{int(gates[gates.who == w].passed.sum())}／6" for w in ("Q", "E2")]]]


def floor_rows(by_floor, touched):
    x, t, rows = by_floor.set_index(["way", "base", "who", "segment", "floor"]).sort_index(), touched.set_index(["who", "account", "floor"]), []
    for f in q.FLOORS:
        rows.append([f"法人持股不到 {f}% 不買", *[c for w in ("Q", "E2") for c in (f"{t.loc[(w, FULL, f), 'left']:.0f}%", f"{signed(x.loc[('no_loose', 'now', w, FULL, f), 'cagr'])} 點", f"{signed(x.loc[('no_loose', 'no_loose_random', w, FULL, f), 'cagr'])} 點")]])
    return rows


def render(to=REPORT):
    claims, answers, fake, comp, cover, zeros, his, gates, against, by_floor, touched, same_b, audit = (q.read(n) for n in ("claims", "answers", "fake", "comparisons", "coverage", "zeros", "his", "gates", "against", "by_floor", "touched", "same_as_before", "audit"))
    a, c, h = against.set_index(["way", "base", "who", "segment"]), comp.set_index(["who", "claim", "hold", "control", "span"]), his.set_index("group")
    f, t, v = by_floor.set_index(["way", "base", "who", "segment", "floor"]).sort_index(), touched.set_index(["who", "account", "floor"]), cover.set_index(["who", "account"])
    d = lambda who, p=FULL, col="cagr", base="now", way="no_loose": a.loc[(way, base, who, p), col]
    passed = {w: int(gates[gates.who == w].passed.sum()) for w in ("Q", "E2")}
    whole = comp[comp.span == "全部"]
    other = whole[~((whole.hold == 40) & (whole.control == "cap"))]

    # every sentence below is checked here against the saved tables
    assert set(answers.answer) == {"看不出來"} and set(claims.side) == {"看不出來"} and (other.low < 0).all() and (other.high > 0).all()
    assert c.loc[("others", "foreign", 40, "cap", "全部"), "high"] < 0 and ((whole.low > 0) | (whole.high < 0)).sum() == 1
    assert passed == dict(Q=0, E2=1) and all(d(w) < 0 for w in WHO_NAME) and all(d(w, p) < 0 for w in ("Q", "E2") for p in ("2012-16", "2017-23")) and d("Q", "2024-26") > 0 and d("E2", "2024-26") > 0
    assert all(f.loc[("no_loose", "now", "Q", FULL, x), "cagr"] < 0 for x in q.FLOORS) and all(f.loc[("no_loose", "now", "E2", FULL, x), "cagr"] < 0 for x in (5, 10)) and 0 < f.loc[("no_loose_random", "now", "E2", FULL, 3), "cagr"] < f.loc[("no_loose", "now", "E2", FULL, 3), "cagr"] < .6
    assert abs(c.loc[("electronics", "trust", 40, "amount", "2024-26"), "value"]) < .05
    assert d("Q", base="no_loose_random") < -1 and -.2 < d("E2", base="no_loose_random") < 0
    assert h.foreign["his"] > h.foreign["candidates"] and h.under_10["his"] < h.under_10["candidates"] and h.trust["candidates"] == 0
    assert all(c.loc[(g, "trust", 40, "amount", "2024-26"), "low"] < 0 < c.loc[(g, "trust", 40, "amount", "2024-26"), "high"] for g in q.GROUPS)
    assert (len(zeros), int(zeros.rows.sum())) == (129, 9576) and zeros["last"].max() < "2020-05"
    assert fake.both.max() <= 1 and same_b.gap.max() < 1e-6 and audit.same.all() and v.no_foreign.max() < 1

    r21, r39, r43, r49, r62, r66 = (next(q.OUT.parent.glob(f"lin_round{n}_2026*.md")).name for n in (21, 39, 43, 49, 62, 66))
    said = "https://www.youtube.com/watch?v={}&t={}s"
    e, o = claims[claims.claim == "foreign"].set_index("who").value, claims[claims.claim == "trust"].set_index("who").value
    start = f"""# 第六十八輪｜法人持股多的突破股沒有比較會漲；剔除法人沒什麼持有的，反而少賺

2026 年 12 月 25 日 · 台灣股票，2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**強哥說籌碼集中的股票永遠是首選，因為有外資和 ETF 在買。用外資和投信的持股來檢查，持股多的突破股沒有漲比較多。不買法人沒什麼持有的股票，兩套規則每年反而少賺 {num(-d("E2"))} 到 {num(-d("Q"))} 點。規則不改。**

- **一檔一檔比，看不出差別。** 同一晚、成交金額差不多的突破股，外資多持有 10 個百分點，之後 40 個交易日在電子股差 {signed(e["electronics"])} 點，在非電子股差 {signed(e["others"])} 點。投信多持有 1 個百分點，差 {signed(o["electronics"])} 和 {signed(o["others"])} 點。四個數字都可能只是碰巧。
- **放進帳戶，兩套都少賺。** 2017 到 2026 年，研究基準每年少 {num(-d("Q"))} 點，正式策略少 {num(-d("E2"))} 點。研究基準甚至比「隨便少買一樣多檔」還差 {num(-d("Q", base="no_loose_random"))} 點。
- **他自己買的，外資持股只比一般突破股高一點。** 他叫會員買的股票，外資持股中間值 {num(h.foreign["his"])}%，同一時期的一般突破股是 {num(h.foreign["candidates"])}%。

"""
    first = f"""## 一、他說了什麼，怎麼測

- **原話的意思。** 高價、籌碼集中的股票發動快、籌碼不容易散（[直播片段]({said.format("x6Z0OI2vD6A", 1661)})）；台股特別，是因為有 ETF 和外資在買（[直播片段]({said.format("cibf4ZcdJXo", 690)})）。[第六十六輪]({r66})測過「高價」沒有用，這一輪測「法人手上有多少」。[第二十一輪]({r21})測的是外資最近有沒有買，不是持有多少。
- **外資持股**用證交所和櫃買每天公布的比例。**投信持股**沒有公布，用投信近 240 個交易日買超的股數，除以發行股數來估；台股 ETF 的買賣也算在投信裡。**法人持股**是兩個相加。全部用前一個交易日的數字，當晚看得到。
- **一檔一檔比。** 加權在季線上的晚上，已經符合突破和營收成長的股票，同一晚互相比，扣掉成交金額大小的影響，因為法人多半持有成交大的股票。
- **放進帳戶。** 用[第六十二輪]({r62})的 500 組數字和五個星期幾，法人持股不到 3%、5%、10% 的不買，三種門檻平均分給各組。對照是同一晚隨便少買一樣多檔。

## 二、一檔一檔比：看不出來

{table(["同一晚的突破股，抱 40 個交易日", "電子股（99% 範圍）", "非電子股（99% 範圍）", "這句話"], claim_rows(claims, answers))}

- **換算法也一樣。** 改抱 5、20、60 個交易日，或是不扣成交金額，全部看不出來。再多扣掉公司大小以後，非電子股外資持股多的反而少漲 {num(-c.loc[("others", "foreign", 40, "cap", "全部"), "value"])} 點，方向和他說的相反。
- **主動式 ETF 變多以後也沒有不同。** 只看 2024 到 2026 年，投信多持有 1 個百分點，電子股沒有差別，非電子股多 {num(c.loc[("others", "trust", 40, "amount", "2024-26"), "value"])} 點，但範圍跨過零，可能只是碰巧。

{table(["", "筆數", "外資持股中間值", "投信持股中間值", "法人持股不到 10%", "投信持股 1% 以上"], his_rows(his))}

- 他會避開法人幾乎沒持有的股票，但也有 {h.under_10["his"]:.0f}% 買在法人持股不到 10% 的。[第三十九]({r39})、[四十九輪]({r49})已經看過，他挑的是成交大的熱門股，外資持股高多半是跟著來的。

## 三、放進 500 組帳戶：兩套都少賺

{table(["500 組的中間值", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔差，2017–26", "變好的組，2017–26"], account_rows(against))}

{table(["事前標準", "研究基準", "正式策略"], gate_rows(gates))}

{table(["2017–26 年，和現行規則比", "研究基準，剔除比例", "每年報酬差", "比隨便少買", "正式策略，剔除比例", "每年報酬差", "比隨便少買"], floor_rows(by_floor, touched))}

- **門檻越高，少賺越多。** 不到 10% 就不買，研究基準每年少 {num(-f.loc[("no_loose", "now", "Q", FULL, 10), "cagr"])} 點，正式策略少 {num(-f.loc[("no_loose", "now", "E2", FULL, 10), "cagr"])} 點，因為想買的股票有 {t.loc[("Q", FULL, 10), "left"]:.0f}% 和 {t.loc[("E2", FULL, 10), "left"]:.0f}% 被剔除。只有正式策略用 3% 的門檻時每年多 {num(f.loc[("no_loose", "now", "E2", FULL, 3), "cagr"])} 點，但那只剔除 {t.loc[("E2", FULL, 3), "left"]:.0f}% 的股票，隨便剔除一樣多也多 {num(f.loc[("no_loose_random", "now", "E2", FULL, 3), "cagr"])} 點。
- **2024 年以後稍微好一點，但不夠。** 這三年研究基準每年多 {num(d("Q", "2024-26"))} 點，正式策略多 {num(d("E2", "2024-26"))} 點；前兩個時期都是少賺，所以不採用，門檻也不再換數字重測。

## 四、猜測和限制

- **猜對的。** 兩句都看不出來，帳戶過不了，也沒有贏過隨便少買。**猜錯的。** 原本以為投信持股在電子股會是正的，結果是 {signed(o["electronics"])} 點。
- **資料修正。** 事前寫好的抽查發現，資料庫有 129 家公司、9,576 筆外資持股比例記成 0，實際上外資有持股，最多的一家是 {num(zeros.highest.max(), 0)}%。全部在 2020 年 4 月以前，其中美時、宇隆等 6 家連續好幾年。這一輪改用「持股張數 ÷ 發行張數」補回來，結論沒有因此改變。另外有 3 筆投信買賣超是空白，當成那天沒有買賣。資料庫本身沒有動。
- **假世界檢查。** 同一季裡把持股隨機打亂 1,000 次，兩群同時被誤判成「說對了」的比例最高 {num(fake.both.max())}%，沒有超過事前訂的 1%。
- **限制。** 外資持股包含公司自己人透過海外公司持有的部分。大戶持股只有 2026 年 7 月以後的資料，所以「籌碼集中」只能用法人持股代表。投信持股是估的，而且從 2013 年 5 月才有。正式策略的 AI 名單是事後挑的。
- **核對。** 資料庫沒有的 123 家下市公司，用公開資料補上（方法同[第四十三輪]({r43})）；現行規則重跑 {int(same_b.runs.sum())} 種情況，和第六十二、六十三輪存檔相同；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

"""
    links = """[事前設計](lin_round68/design.md) · [持股資料涵蓋](lin_round68/coverage.csv) · [補回來的 129 家](lin_round68/zeros.csv) · [每季個股比較](lin_round68/quarters.csv) · [各種比較](lin_round68/comparisons.csv) · [兩個說法](lin_round68/claims.csv) · [結論](lin_round68/answers.csv) · [假世界](lin_round68/fake.csv) · [扣訊單對照](lin_round68/his.csv) · [500 組數字](lin_round68/settings.csv) · [每組帳戶結果](lin_round68/results.csv) · [每年成長](lin_round68/years.csv) · [六項標準](lin_round68/gates.csv) · [帳戶差距](lin_round68/against.csv) · [按門檻分](lin_round68/by_floor.csv) · [剔除比例](lin_round68/touched.csv) · [和前輪存檔核對](lin_round68/same_as_before.csv) · [獨立核對](lin_round68/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(claims, answers) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                       "<title>強哥研究 68｜法人持股多的突破股比較會漲嗎？</title><style>" + STYLE + old.CSS + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
