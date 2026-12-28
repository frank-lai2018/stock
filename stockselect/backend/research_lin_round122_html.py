"""Round 122. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round122 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round39_html import CSS as OLD
from research_lin_round47_html import CSS
from research_lin_round53_html import MORE as PAIRS
from research_lin_round57_html import num, signed

REPORT = q.OUT.parent / "lin_round122_20261228"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
NAMES = q.WAYS | q.SIDE
GATE_ORDER = ("跌得比較淺", "比只照規則好", "比只抱 0050 好", "壞的那一成變好", "大多數數字都有用", "不是碰巧", "換一群股票也有用")
COMBOS = [(way, who) for way in ("half", "five", "both") for who in ("Q", "E2")]

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十二、五十七、六十到六十三輪本機快取。

    python -X utf8 research_lin_round122.py accounts --workers 4
    python -X utf8 research_lin_round122.py summary
    python -X utf8 research_lin_round122.py extra --workers 4
    python -X utf8 research_lin_round122_audit.py
    python -X utf8 research_lin_round122_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round122.py"
"""


def pc(x):
    return f"{num(x)}%"


def picture(l, etf):
    """What every way earns a year and how far it falls, next to 0050."""
    x, out = l.set_index(["who", "way", "segment"]), []
    wide = lambda v, most: f"{62 * abs(v) / most:.1f}%"
    for who in ("Q", "E2"):
        rows = [(q.WAYS[w], *x.loc[(who, w, FULL), ["cagr", "mdd"]]) for w in ("now", "half", "five")] + ([("兩套規則各半", *x.loc[("both", "both", FULL), ["cagr", "mdd"]])] if who == "E2" else []) + [("全部買 0050", etf.cagr[FULL], etf.mdd[FULL])]
        assert max(r[1] for r in rows) < 40 and min(r[2] for r in rows) > -50
        out.append(f'<div class="pair list">{WHO_NAME[who]}</div>' + "".join(f'<div class="pair{" main" if k == 0 else ""}" title="{n}：每年 {pc(c)}，最多跌 {pc(f)}"><span>{n}</span><p><em style="width:{wide(c, 40)}"></em>{pc(c)}</p><p><em style="width:{wide(f, 50)}"></em>{pc(f)}</p></div>'
                                                                               for k, (n, c, f) in enumerate(rows)))
    return ('<figure role="img" aria-label="錢怎麼分，每年報酬與最大回檔"><figcaption>把錢分開放，賺多少、跌多少？</figcaption><p>2017 到 2026 年，500 組數字的中間值，已扣成本。</p>'
            '<div class="pair top"><span></span><p>每年報酬</p><p>途中最多跌掉</p></div>' + "".join(out) + "</figure>")


def level_rows(l):
    x = l.set_index(["who", "way", "segment"])
    line = lambda who, way, title: [title, *[pc(x.loc[(who, way, p), "cagr"]) for p in SPANS], pc(x.loc[(who, way, FULL), "mdd"]), pc(x.loc[(who, way, FULL), "low"]), f"{x.loc[(who, way, FULL), 'ahead']:.0f}%"]
    return [line(who, way, f"{WHO_NAME[who]}，{q.WAYS[way]}") for who in WHO_NAME for way in ("now", "half", "five")] + [line("both", "both", "研究基準和正式策略各半")]


def against_rows(a):
    x = a.set_index(["who", "way", "base", "segment"])
    keys = [(who, way, base, f"{WHO_NAME[who]}，{q.WAYS[way]}，{'和只抱 0050 比' if base == 'etf' else '和只照規則比'}") for who in WHO_NAME for way, base in (("half", "now"), ("half", "etf"), ("five", "now"))]
    keys += [("both", "both", w, f"兩套各半，和只做{WHO_NAME[w]}比") for w in ("Q", "E2")]
    return [[title, *[f"{signed(x.loc[(who, way, base, p), 'gain'])} 點" for p in SPANS], f"{signed(x.loc[(who, way, base, FULL), 'shallower'])} 點", f"{x.loc[(who, way, base, FULL), 'better']:.0f}%"] for who, way, base, title in keys]


def gate_rows(gates):
    x = gates.set_index(["way", "who", "gate"]).sort_index()
    text = lambda g, v: f"{num(v)}%" if g in ("大多數數字都有用", "不是碰巧") else f"{signed(v)} 點"
    cell = lambda k: f"{text(k[2], x.value[k])}（{'過' if x.passed[k] else '沒過'}）" if k in x.index else "—"
    mine = lambda r, w: gates[(gates.way == r) & (gates.who == w)].passed
    return [*[[g, *[cell((r, w, g)) for r, w in COMBOS]] for g in GATE_ORDER], ["通過項數", *[f"{int(mine(r, w).sum())}／{len(mine(r, w))}" for r, w in COMBOS]]]


def side_rows(l):
    x = l.set_index(["who", "way", "segment"])
    return [[f"{WHO_NAME[who]}，{NAMES[way]}", *[pc(x.loc[(who, way, p), "cagr"]) for p in ("2012-16", FULL)], pc(x.loc[(who, way, FULL), "mdd"]), f"{x.loc[(who, way, FULL), 'cost']:.2f} 點"] for who in ("Q", "E2") for way in ("now", "half30", "half", "half70", "never")]


def render(to=REPORT):
    l, a, gates, corr, extra, sane, same_b, audit = (q.read(n) for n in ("levels", "against", "gates", "corr", "same_numbers", "sane", "same_as_before", "audit"))
    etf, two = q.r60.benchmark(), ("Q", "E2")
    x, m, g = l.set_index(["who", "way", "segment"]), a.set_index(["who", "way", "base", "segment"]), gates.set_index(["way", "who", "gate"])
    at = lambda who, way, c="cagr", p=FULL: x.loc[(who, way, p), c]
    gap = lambda who, way, base="now", p=FULL, c="gain": m.loc[(who, way, base, p), c]
    failed = {(r, w): set(gates[(gates.way == r) & (gates.who == w) & ~gates.passed].gate) for r, w in COMBOS}
    e, c = extra.set_index(["who", "segment"]), corr.set_index("key")

    # every sentence below is checked here against the saved tables
    assert failed["half", "E2"] == set() == failed["five", "Q"] and failed["half", "Q"] == {"比只照規則好"} and failed["five", "E2"] == {"大多數數字都有用"} and all(len(failed["both", w]) >= 3 for w in two)
    assert all(-.1 < at(w, "half") - at(w, "now") < 1.4 and -.1 < at(w, "five") - at(w, "now") < 1.4 for w in two) and all(4 < at(w, k, "mdd") - at(w, "now", "mdd") < 6 for w in two for k in ("half", "five"))
    assert all(at(w, k, "mdd") > etf.mdd[FULL] + 7 for w in two for k in ("half", "five")) and gap("Q", "half", p="2017-23") < 0 and all(gap("Q", "half", p=p) > 3 for p in ("2012-16", "2024-26", FULL))
    assert all(at(w, "five", "low") - at(w, "now", "low") > 3.9 for w in two) and all(4.9 < at(w, "five", "entries") / at(w, "now", "entries") < 5.4 for w in two)
    assert gap("both", "both", "Q", "2017-23") < 0 and gap("both", "both", "E2", "2024-26") < 0 and all(x.cost.max() < v for v in (.06,))
    assert all(e.mdd[w, FULL] - e.now_mdd[w, FULL] < 1.8 and e.five_mdd[w, FULL] - e.now_mdd[w, FULL] > 4.5 and abs(e.cagr[w, FULL] - e.now_cagr[w, FULL]) < .3 for w in two)
    assert .55 < c.Q_0050[FULL] < .65 and .55 < c.E2_0050[FULL] < .65 and .75 < c.Q_E2[FULL] < .85 and all(abs(at(w, "never") - at(w, "half")) < .35 and abs(at(w, "never", "mdd") - at(w, "half", "mdd")) < 1 for w in two)
    assert sane[["halves", "nothing", "everything"]].max().max() < 1e-6 and same_b[["cagr", "mdd", "entries"]].max().max() < 1e-4 and audit.same.all()

    r52, r53, r60, r62, r87, r121 = (next(q.OUT.parent.glob(f"lin_round{k}_2026*.md")).name for k in (52, 53, 60, 62, 87, 121))
    start = f"""# 第一百二十二輪｜把錢分開放，報酬差不多，最大回檔大約少 5 點

2026 年 12 月 28 日 · 台灣股票 2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**想少跌一點，把錢分開放比少放一點錢划算。一半抱 0050、一半照規則，或把錢分給五組數字，每年報酬都和現在差不多，最大回檔從大約三成變成兩成五。選股規則本身不改。**

- **一半抱 0050、一半照規則。** 2017 到 2026 年，正式策略每年 {pc(at("E2", "now"))} 變成 {pc(at("E2", "half"))}，最大回檔 {pc(at("E2", "now", "mdd"))} 變成 {pc(at("E2", "half", "mdd"))}，六項標準全過。研究基準 {pc(at("Q", "now"))} 變成 {pc(at("Q", "half"))}，{pc(at("Q", "now", "mdd"))} 變成 {pc(at("Q", "half", "mdd"))}，六項過五項。
- **分給五組數字。** 研究基準每年 {pc(at("Q", "five"))}、最大回檔 {pc(at("Q", "five", "mdd"))}，六項全過；正式策略 {pc(at("E2", "five"))}、{pc(at("E2", "five", "mdd"))}，六項過五項。一年要買的次數變成五倍。
- **兩套規則各半，沒有用。** 兩套買的股票太像。
- **這不是新的獨立證據。** 這段歷史看過很多次，計算前就知道混搭大概不差。這輪只確認扣掉成本、一年調一次之後，好處還在。

"""
    first = f"""## 一、怎麼測

- **規則都沒改，只改錢怎麼分。** 每年第一個交易日調回原來的比例，平常各走各的。
- **成本。** 0050 買進扣 0.2425%、賣出扣 0.3425%。規則帳戶搬進或搬出的錢各扣 0.7%。一年調一次很便宜，平均每年花不到 0.1 點。
- **比例不從[上一輪]({r121})的結果挑。** 上一輪看起來好的是 30% 和 42%，所以這輪主要檢驗用最普通的一半。
- **五組怎麼配。** [第六十二輪]({r62})的 500 組數字隨機排成 100 群，每群五組，每組只用一次。
- **比的時候調成跌得一樣深。** 分開放本來就會跌得比較淺，所以讓跌得深的那邊少放一點錢，兩邊最大回檔相同，再比報酬。

## 二、結果

{table(["500 組的中間值", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔，2017–26", "最差一成的每年報酬", "贏過 0050 的組，2017–26"], level_rows(l))}

0050 含息同期每年 {pc(etf.cagr["2012-16"])}、{pc(etf.cagr["2017-23"])}、{pc(etf.cagr["2024-26"])}、{pc(etf.cagr[FULL])}，2017 到 2026 年最大回檔 {pc(etf.mdd[FULL])}。「最差一成」是 500 組由差到好排，第 10% 那一組。

{table(["事前標準", "一半 0050，研究基準", "一半 0050，正式策略", "五組，研究基準", "五組，正式策略", "各半，和研究基準比", "各半，和正式策略比"], gate_rows(gates))}

- **一半抱 0050，研究基準卡在 2017 到 2023 年。** 那七年規則比 0050 好很多，調成一樣深之後每年少 {num(-gap("Q", "half", p="2017-23"))} 點；其他時期都比較好。
- **分給五組數字，正式策略差一點。** 500 組裡 {gap("E2", "five", c="better"):.0f}% 有用，標準是 75%。
- **五組的用處是不必賭哪一組對。** 運氣差的那一成，研究基準每年從 {pc(at("Q", "now", "low"))} 變成 {pc(at("Q", "five", "low"))}，正式策略從 {pc(at("E2", "now", "low"))} 變成 {pc(at("E2", "five", "low"))}。運氣好的那一成也會少賺。[第六十輪]({r60})就發現，現在這組數字剛好特別順。

## 三、調成跌得一樣深之後，每年差幾點

{table(["500 組的中間值", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔淺幾點，2017–26", "變好的組，2017–26"], against_rows(a))}

為什麼有用？每季報酬的同步程度，規則和 0050 大約 {num(c.Q_0050[FULL])}，不會每次一起大跌；兩套規則之間是 {num(c.Q_E2[FULL])}，太像，分開沒什麼用。完全同步是 1。

## 四、比例和調整次數重要嗎？

{table(["只作說明", "2012–16", "2017–26", "最大回檔，2017–26", "每年調整成本"], side_rows(l))}

放三成、五成、七成的報酬差不多，最大回檔都比只照規則淺。完全不調比例，結果也差不多，所以不必算得很準。

## 五、是數字不同有用，還是只是買比較多檔？

這一段是看到結果以後才查的，抽 100 組，只作說明，沒有另外核對。五份都用同一組數字、只有買進順序不同，研究基準的最大回檔只從 {pc(e.now_mdd["Q", FULL])} 變成 {pc(e.mdd["Q", FULL])}，正式策略從 {pc(e.now_mdd["E2", FULL])} 變成 {pc(e.mdd["E2", FULL])}。換成五組不同的數字，分別是 {pc(e.five_mdd["Q", FULL])} 和 {pc(e.five_mdd["E2", FULL])}。**單純多買幾檔沒有用，要停損、停利、看盤日這些數字真的不一樣才有用。**

## 六、猜測和限制

- **猜對的。** 一半抱 0050 的回檔淺 4 到 6 點；兩套規則各半只好一點點。**猜錯的。** 我以為五組只會淺 2 到 3 點，實際淺 5 點左右。
- **照事前寫定的決定：**
  - 正式策略「一半抱 0050」寫進總整理，當成資金分配的建議。研究基準沒有全過，只列結果。
  - 研究基準「分給五組數字」提出來，由使用者決定要不要做。
  - 比例、份數、多久調一次都不再換著測。
- **分五組不方便。** 研究基準一年大約要買 {at("Q", "five", "entries"):.0f} 次，現在是 {at("Q", "now", "entries"):.0f} 次，每次只用 2% 的錢。資金小會碰到最低手續費和零股成交的問題，這裡沒有算。
- **0050 這 15 年漲得特別多，尤其 2024 年以後。** 以後未必如此，一半抱 0050 的報酬也會跟著變差。
- **正式策略的 AI 名單是事後挑的**（[第八十七輪]({r87})）。500 組共用同一段歷史，不是 500 次獨立驗證。
- **核對。** 現行做法重跑 {int(same_b.runs.sum()):,} 個結果，和舊存檔完全相同；把錢分成兩份一樣的帳戶，結果和一份相同；全放 0050 等於只買一次 0050。帳戶算法同[第五十二輪]({r52})，調成一樣深的算法同[第五十三輪]({r53})。另寫一套程式從股價重算，{len(audit):,} 項全部相符。

"""
    links = """[事前設計](lin_round122/design.md) · [標準](lin_round122/gates.csv) · [各做法的中間值](lin_round122/levels.csv) · [差距](lin_round122/against.csv) · [每組帳戶結果](lin_round122/results.csv) · [每組差距](lin_round122/pairs.csv) · [每年成長差距](lin_round122/years.csv) · [同步程度](lin_round122/corr.csv) · [同一組數字分五份](lin_round122/same_numbers.csv) · [和前輪存檔核對](lin_round122/same_as_before.csv) · [程式檢查](lin_round122/sane.csv) · [獨立核對](lin_round122/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(l, etf) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                       "<title>強哥研究 122｜把錢分開放</title><style>" + STYLE + OLD + CSS + PAIRS + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
