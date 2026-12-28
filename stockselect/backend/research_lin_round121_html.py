"""Round 121. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round121 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round39_html import CSS as OLD
from research_lin_round47_html import CSS
from research_lin_round53_html import MORE as PAIRS
from research_lin_round57_html import num, signed

REPORT = q.OUT.parent / "lin_round121_20261228"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
GATE_ORDER = ("大多數數字都賺更多", "三個時期都沒有少賺", "回檔沒有比 0050 深", "不是碰巧", "換一群股票也有用", "跌得一樣深也比較好", "贏過簡單混搭")
STATE = dict(above="加權在季線上，但沒買滿", between="加權在季線下，還沒全賣", bear="大盤轉弱，全部賣掉以後")

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十二、五十七、六十到六十三輪本機快取。

    python -X utf8 research_lin_round121.py accounts --workers 4
    python -X utf8 research_lin_round121.py summary
    python -X utf8 research_lin_round121.py extra --workers 4
    python -X utf8 research_lin_round121_audit.py
    python -X utf8 research_lin_round121_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round121.py"
"""


def pc(x):
    return f"{num(x)}%"


def picture(l, etf):
    """What every way earns a year and how far it falls, next to 0050."""
    x, out = l.set_index(["who", "way", "segment"]), []
    wide = lambda v, most: f"{62 * abs(v) / most:.1f}%"
    for who in ("Q", "E2"):
        rows = [(q.WAYS[w], *x.loc[(who, w, FULL), ["cagr", "mdd"]]) for w in q.WAYS] + [("全部買 0050", etf.cagr[FULL], etf.mdd[FULL])]
        assert max(r[1] for r in rows) < 40 and min(r[2] for r in rows) > -50
        out.append(f'<div class="pair list">{WHO_NAME[who]}</div>' + "".join(f'<div class="pair{" main" if k == 0 else ""}" title="{n}：每年 {pc(c)}，最多跌 {pc(f)}"><span>{n}</span><p><em style="width:{wide(c, 40)}"></em>{pc(c)}</p><p><em style="width:{wide(f, 50)}"></em>{pc(f)}</p></div>'
                                                                               for k, (n, c, f) in enumerate(rows)))
    return ('<figure role="img" aria-label="閒錢三種放法和 0050 的每年報酬與最大回檔"><figcaption>閒錢換個放法，多賺多少、多跌多少？</figcaption><p>2017 到 2026 年，500 組數字的中間值，已扣成本。</p>'
            '<div class="pair top"><span></span><p>每年報酬</p><p>途中最多跌掉</p></div>' + "".join(out) + "</figure>")


def level_rows(l):
    x = l.set_index(["who", "way", "segment"])
    return [[f"{WHO_NAME[who]}，{name}", *[pc(x.loc[(who, way, p), "cagr"]) for p in SPANS], pc(r.mdd), f"{r.stock:.0f}%＋{r.fund:.0f}%", f"{r.ahead:.0f}%"] for who in WHO_NAME for way, name in q.WAYS.items() for r in [x.loc[(who, way, FULL)]]]


def against_rows(a):
    x = a.set_index(["way", "base", "who", "segment"])
    names = {"now": "和現行比", "even": "調成跌得一樣深", "mix": "和簡單混搭比"}
    return [[f"{WHO_NAME[who]}，{q.WAYS[rule]}，{names[k]}", *[f"{signed(x.loc[(*key, who, p), 'cagr'])} 點" for p in SPANS], f"{x.loc[(*key, who, FULL), 'better']:.0f}%"]
            for who in WHO_NAME for rule in q.RULES for k, key in (("now", (rule, "now")), ("even", (f"{rule}_even", "now")), ("mix", (rule, f"{rule}_mix")))]


def gate_rows(gates):
    x, combos = gates.set_index(["rule", "who", "gate"]).sort_index(), [(r, w) for r in q.RULES for w in ("Q", "E2")]
    text = lambda g, v: f"{num(v)}%" if g in ("大多數數字都賺更多", "不是碰巧") else f"{signed(v)} 點"
    rows = [[g, *[f"{text(g, x.loc[(r, w, g), 'value'])}（{'過' if x.loc[(r, w, g), 'passed'] else '沒過'}）" for r, w in combos]] for g in GATE_ORDER]
    return [*rows, ["通過項數", *[f"{int(gates[(gates.rule == r) & (gates.who == w)].passed.sum())}／7" for r, w in combos]]]


def render(to=REPORT):
    l, a, gates, years, idle, deposit, free, alone, sane, same_b, audit = (q.read(n) for n in ("levels", "against", "gates", "years", "idle_by_state", "deposit", "free", "alone", "sane", "same_as_before", "audit"))
    etf = q.r60.benchmark()
    x, m, g = l.set_index(["who", "way", "segment"]), a.set_index(["way", "base", "who", "segment"]), gates.set_index(["rule", "who", "gate"])
    f, t, i, d = free.set_index(["who", "way", "segment"]), alone.set_index(["line", "segment", "cost"]), idle.set_index(["who", "account", "state"]), deposit.set_index(["who", "segment"]).more
    at = lambda who, way, c="cagr", p=FULL: x.loc[(who, way, p), c]
    gap = lambda who, way, base="now", p=FULL, c="cagr": m.loc[(way, base, who, p), c]
    passed = {(r, w): int(gates[(gates.rule == r) & (gates.who == w)].passed.sum()) for r in q.RULES for w in ("Q", "E2")}
    y = {w: years[years.who == w].set_index("year").eval("always - now") for w in ("Q", "E2")}
    worse = [k for k in y["Q"].index if y["Q"][k] < 0]
    two = ("Q", "E2")

    # every sentence below is checked here against the saved tables
    assert passed == {("always", "Q"): 4, ("always", "E2"): 4, ("rules", "Q"): 0, ("rules", "E2"): 0} and all(set(gates[(gates.rule == "always") & (gates.who == w) & ~gates.passed].gate) == {"回檔沒有比 0050 深", "不是碰巧", "跌得一樣深也比較好"} for w in two)
    assert all(gap(w, "always", p=p) > 0 for w in WHO_NAME for p in SPANS) and all(at(w, "always", "mdd") < etf.mdd[FULL] - 7 for w in two) and all(at(w, "always", "mdd") < -41 for w in two)
    assert all(gap(w, "always_even") < -3 and gap(w, "rules") < -2 and gap(w, "rules", c="mdd") < -7 for w in two) and all(gap(w, "rules", p=p) < 0 for w in two for p in SPANS)
    assert worse == [2015, 2018, 2022, 2026] == [k for k in y["E2"].index if y["E2"][k] < 0] and len(y["Q"]) == 15
    assert all(f.change_free[w, "rules", FULL] - f.change[w, "rules", FULL] > 4 for w in two) and all(f.change_free[w, "rules", "2024-26"] < 0 for w in two) and t.cagr[60, FULL, False] < etf.cagr[FULL] - 2 and 4 < t.trips[60, FULL, True] < 5.5
    assert all(i.of_all[w, FULL, "bear"] > 45 for w in two) and all(.35 < d[w, FULL] < .55 for w in two)
    assert all(at(w, "rules_mix") > at(w, "now") and at(w, "rules_mix", "mdd") > at(w, "now", "mdd") + 4 for w in two) and at("Q", "rules_mix", p="2017-23") < at("Q", "now", p="2017-23") and 28 < at("Q", "rules_mix", "fund") < 32 and 40 < at("E2", "rules_mix", "fund") < 45
    assert sane[["still", "only_fund"]].max().max() < 1e-9 and same_b[["cagr", "mdd", "entries"]].max().max() < 1e-6 and audit.same.all()

    r52, r53, r57, r62, r87 = (next(q.OUT.parent.glob(f"lin_round{k}_2026*.md")).name for k in (52, 53, 57, 62, 87))
    start = f"""# 第一百二十一輪｜閒錢拿去買 0050，每年多賺 1 到 3 點，但會多跌一成；規則不改

2026 年 12 月 28 日 · 台灣股票 2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**閒錢照舊不進股市。兩套規則平均有四到五成的錢沒買股票；拿去買 0050 會多賺一點，但途中最多會跌掉四成，比全部買 0050 還深。七項標準只過四項。**

- **一律放 0050，多賺但多跌。** 2017 到 2026 年，研究基準每年多 {num(gap("Q", "always"))} 點，最大回檔從 {pc(at("Q", "now", "mdd"))} 變成 {pc(at("Q", "always", "mdd"))}；正式策略每年多 {num(gap("E2", "always"))} 點，從 {pc(at("E2", "now", "mdd"))} 變成 {pc(at("E2", "always", "mdd"))}。0050 自己是 {pc(etf.mdd[FULL])}。
- **多賺的不夠補多跌的。** 調成和現行跌得一樣深以後，研究基準每年反而少 {num(-gap("Q", "always_even"))} 點，正式策略少 {num(-gap("E2", "always_even"))} 點。
- **照大盤規則進出 0050，直接少賺。** 每年少 {num(-gap("Q", "rules"))} 和 {num(-gap("E2", "rules"))} 點，回檔也更深，七項全沒過。
- **閒錢放定存或貨幣基金就好。** 以年息 1% 算，每年大約多 {num(d["Q", FULL])} 到 {num(d["E2", FULL])} 點，不會多跌。

"""
    first = f"""## 一、怎麼測

- **買賣規則都沒改。** 只改沒買股票的錢：放現金（現行）、隔天開盤一律買 0050，或照規則一和規則七進出 0050，也就是加權站上季線才買，大盤轉弱就賣。
- **成本算進去了。** 0050 買進扣 0.2425%，賣出扣 0.3425%，股息滾入。要買股票時先用現金，不夠再賣 0050。
- **用[第六十二輪]({r62})的 500 組數字**，每組 200 種買進順序，取中間的結果。
- **多放錢進股市，在多頭時一定好看。** 所以另外做兩種比較。「跌得一樣深」是少放一點錢，讓最大回檔和現行一樣；「簡單混搭」是固定一部分錢抱 0050，其餘照現行規則，讓平均放在股市的錢一樣多。

## 二、結果

{table(["500 組的中間值", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔，2017–26", "股票＋0050 占多少錢", "贏過 0050 的組，2017–26"], level_rows(l))}

0050 含息同期每年 {pc(etf.cagr["2012-16"])}、{pc(etf.cagr["2017-23"])}、{pc(etf.cagr["2024-26"])}、{pc(etf.cagr[FULL])}，2017 到 2026 年最大回檔 {pc(etf.mdd[FULL])}。

{table(["事前標準", "一律放，研究基準", "一律放，正式策略", "照大盤規則，研究基準", "照大盤規則，正式策略"], gate_rows(gates))}

- **一律放 0050，好年更好、壞年更壞。** 兩套規則都是 15 年裡有 11 年多賺，少賺的都是 {"、".join(map(str, worse))} 這四年。把每年的差距隨機翻正負，研究基準有 {num(g.loc[("always", "Q", "不是碰巧"), "value"])}%、正式策略有 {num(g.loc[("always", "E2", "不是碰巧"), "value"])}% 的機會碰巧做到，超過事前訂的 5%。
- **為什麼比 0050 跌得還深？** 大盤轉弱時，規則會把股票賣掉換成現金；閒錢一律放 0050，等於剛賣掉又買回大盤，跟著跌完全程。

## 三、和其他做法比

{table(["每年差幾點，500 組的中間值", "2012–16", "2017–23", "2024–26", "2017–26", "變好的組，2017–26"], against_rows(a))}

- **一律放 0050，勝過平均放一樣多錢的混搭，但不穩。** 研究基準 2017 到 2026 年多 {num(gap("Q", "always", "always_mix"))} 點，只看 2024 年以後反而少 {num(-gap("Q", "always", "always_mix", "2024-26"))} 點，而且回檔深 {num(-gap("Q", "always", "always_mix", c="mdd"))} 點。

## 四、照大盤規則進出 0050，為什麼反而少賺？

這一段是看到結果以後才查的，只作說明。

- **成本。** 加權一年大約穿過季線、再轉弱 {t.trips[60, FULL, True]:.0f} 次，每次整筆買進再賣出要 0.6%，買股票時還要先賣 0050。抽 50 組重算，不計 0050 成本的話，研究基準每年從 {signed(f.change["Q", "rules", FULL])} 變成 {signed(f.change_free["Q", "rules", FULL])} 點，正式策略從 {signed(f.change["E2", "rules", FULL])} 變成 {signed(f.change_free["E2", "rules", FULL])} 點。
- **時機也沒有幫忙。** 只看 0050 自己，照 60 日線的大盤規則進出，不計成本每年 {pc(t.cagr[60, FULL, False])}，一直抱著是 {pc(etf.cagr[FULL])}。2024 年以後就算不計成本，兩套規則還是少賺。

## 五、閒錢什麼時候出現？

{table(["占全部閒錢，2017–26", "研究基準", "正式策略", "非電子股"], [[STATE[s], *[f"{i.of_all[w, FULL, s]:.0f}%" for w in WHO_NAME]] for s in STATE])}

大約一半的閒錢，是大盤轉弱、全部賣掉以後才有的。這本來就是規則要躲的時候，所以不該再放回股市。

## 六、猜測和限制

- **猜錯的。** 我以為「照大盤規則放」每年會多 2 到 4 點，結果變少；也以為會卡在「贏過簡單混搭」，結果「一律放」那一關過了。「一律放」多賺的也比我猜的 4 到 6 點少。**猜對的。** 一律放 0050 的回檔會比 0050 還深。
- **一個新線索，還不能算數。** 拿來對照的「簡單混搭」自己表現不錯：研究基準撥 {at("Q", "rules_mix", "fund"):.0f}% 的錢固定抱 0050、其餘照規則，2017 到 2026 年每年 {pc(at("Q", "rules_mix"))}、最大回檔 {pc(at("Q", "rules_mix", "mdd"))}，現行是 {pc(at("Q", "now"))} 和 {pc(at("Q", "now", "mdd"))}。正式策略撥 {at("E2", "rules_mix", "fund"):.0f}%，每年 {pc(at("E2", "rules_mix"))}、回檔 {pc(at("E2", "rules_mix", "mdd"))}，現行是 {pc(at("E2", "now"))} 和 {pc(at("E2", "now", "mdd"))}。但它假設每天免費調回比例，而且是看到結果才注意到的，下一輪用實際成本另外檢驗。
- **照事前寫定的決定：** 閒錢照舊不進股市，0050 的進出條件不再換一種重測。
- **限制。** 0050 這 15 年漲得特別多，以後未必如此；0050 有一半以上是台積電，和電子股一起漲跌。0050 的滑價抓 0.1%，手續費沒有打折，實際可能便宜一些。正式策略的 AI 名單是事後挑的（[第八十七輪]({r87})）。
- **核對。** 現行做法重跑 {int(same_b.runs.sum()):,} 個結果，和舊存檔完全相同；把 0050 換成價格不動、沒有成本的股票，帳戶不變；完全不買股票的帳戶，等於只買一次 0050。資料和帳戶算法同[第五十二輪]({r52})、[第五十三輪]({r53})，非電子股範圍同[第五十七輪]({r57})。另寫一套程式從股價重算，{len(audit):,} 項全部相符；第四節是事後補查，沒有另外核對。

"""
    links = """[事前設計](lin_round121/design.md) · [七項標準](lin_round121/gates.csv) · [各做法的中間值](lin_round121/levels.csv) · [差距](lin_round121/against.csv) · [每組帳戶結果](lin_round121/results.csv) · [每年成長](lin_round121/years.csv) · [閒錢什麼時候出現](lin_round121/idle_by_state.csv) · [放定存](lin_round121/deposit.csv) · [不計成本](lin_round121/free.csv) · [只做 0050](lin_round121/alone.csv) · [和前輪存檔核對](lin_round121/same_as_before.csv) · [程式檢查](lin_round121/sane.csv) · [獨立核對](lin_round121/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(l, etf) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                       "<title>強哥研究 121｜閒錢怎麼放？</title><style>" + STYLE + OLD + CSS + PAIRS + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
