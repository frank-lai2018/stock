"""Round 125. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round125 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round39_html import CSS as OLD
from research_lin_round47_html import CSS
from research_lin_round53_html import MORE as PAIRS
from research_lin_round57_html import num, signed

REPORT = q.OUT.parent / "lin_round125_20270101"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
GATE_ORDER = ("跌得比較淺", "比現行好", "大多數數字都有用", "不是碰巧", "換一群股票也有用", "贏過隨便分組")

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十二、五十七、六十到六十三輪本機快取。

    python -X utf8 research_lin_round125.py count
    python -X utf8 research_lin_round125.py accounts --workers 2
    python -X utf8 research_lin_round125.py summary
    python -X utf8 research_lin_round125_audit.py 2
    python -X utf8 research_lin_round125_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round125.py"
"""


def pc(x):
    return f"{num(x)}%"


def picture(l):
    """What every way earns a year and how far it falls."""
    x, out = l.set_index(["who", "way", "segment"]), []
    wide = lambda v, most: f"{62 * abs(v) / most:.1f}%"
    for who, title in WHO_NAME.items():
        rows = [(name, *x.loc[(who, way, FULL), ["cagr", "mdd"]]) for way, name in q.WAYS.items()]
        assert max(r[1] for r in rows) < 40 and min(r[2] for r in rows) > -50
        out.append(f'<div class="pair list">{title}</div>' + "".join(f'<div class="pair{" main" if k == 0 else ""}" title="{n}：每年 {pc(c)}，最多跌 {pc(f)}"><span>{n}</span><p><em style="width:{wide(c, 40)}"></em>{pc(c)}</p><p><em style="width:{wide(f, 50)}"></em>{pc(f)}</p></div>' for k, (n, c, f) in enumerate(rows)))
    return ('<figure role="img" aria-label="同產業檔數上限，每年報酬與最大回檔"><figcaption>同一個產業最多買兩三檔，賺多少、跌多少？</figcaption><p>2017 到 2026 年，500 組數字的中間值，已扣成本。</p>'
            '<div class="pair top"><span></span><p>每年報酬</p><p>途中最多跌掉</p></div>' + "".join(out) + "</figure>")


def level_rows(l):
    x = l.set_index(["who", "way", "segment"])
    return [[f"{WHO_NAME[who]}，{name}", *[pc(x.loc[(who, way, p), "cagr"]) for p in SPANS], pc(x.loc[(who, way, FULL), "mdd"]), f"{x.loc[(who, way, FULL), 'entries']:.2f}".rstrip("0").rstrip(".")] for who in WHO_NAME for way, name in q.WAYS.items()]


def against_rows(a):
    x = a.set_index(["who", "way", "base", "segment"])
    return [[f"{WHO_NAME[who]}，{title}", *[f"{signed(x.loc[(who, way, base, p), 'gain'], 2)} 點" for p in SPANS], f"{signed(x.loc[(who, way, base, FULL), 'shallower'], 2)} 點", f"{x.loc[(who, way, base, FULL), 'better']:.1f}%"]
            for who in WHO_NAME for way, base, title in (("cap", "now", "產業有上限，和現行比"), ("cap", "cap_random", "產業有上限，和隨便分組比"))]


def cap_rows(b):
    x = b.set_index(["who", "segment", "cap"])
    return [[f"{WHO_NAME[who]}，最多 {c} 檔", *[f"{signed(x.loc[(who, p, c), 'gain'], 2)} 點" for p in SPANS], f"{signed(x.loc[(who, FULL, c), 'shallower'], 2)} 點"] for who in WHO_NAME for c in sorted(b.cap.unique())]


def gate_rows(gates):
    x = gates.set_index(["who", "gate"])
    text = lambda g, v: f"{num(v)}%" if g in ("大多數數字都有用", "不是碰巧") else f"{signed(v, 2)} 點"
    cell = lambda k: f"{text(k[1], x.value[k])}（{'過' if x.passed[k] else '沒過'}）"
    return [*[[g, *[cell((w, g)) for w in ("Q", "E2")]] for g in GATE_ORDER], ["通過項數", *[f"{int(gates[gates.who == w].passed.sum())}／6" for w in ("Q", "E2")]]]


def comparisons():
    # Pair the same settings before taking medians. Marginal medians need not subtract to the paired median.
    data = q.read("results")
    full = data[data.segment == FULL].drop(columns="segment").set_index(["who", "n", "way"])
    paired = full.xs("cap", level="way") - full.xs("now", level="way")
    return paired.groupby(level="who").median()


def render(to=REPORT):
    levels, against, by_cap, gates, audit, original = map(q.read, ("levels", "against", "by_cap", "gates", "audit", "same_as_before"))
    assert len(original) == 3 and original.runs.sum() == 6000
    assert (original[["cagr", "mdd", "entries"]] == 0).all().all()
    assert len(audit) > 1000 and audit.same.all()
    assert len(gates) == 12 and not gates.groupby("who").passed.all().any()
    raw = comparisons()
    a = against.set_index(["who", "way", "base", "segment"])
    def line(w):
        c = a.loc[(w, "cap", "now", FULL)]
        return [WHO_NAME[w], signed(raw.cagr[w], 2), signed(c.shallower, 2), signed(c.gain, 2), f"{int(round(c.better * 5))}／500", f"{int(gates[gates.who == w].passed.sum())}／6"]

    start = f"""# 第一百二十五輪｜同產業最多買兩三檔，帳戶會比較穩嗎？

2027 年 1 月 1 日完成 · 台股 2012 年至 2026 年 12 月 18 日 · 已扣成本 · 歷史模擬

**兩套策略都維持不限產業。** 2017 到 2026 年，限制同產業持股可以減輕回檔，但兩套策略的年化報酬也都下降。把雙方最大回檔調到相同程度後，研究基準每年仍少 {num(-a.loc[("Q", "cap", "now", FULL), "gain"], 2)} 個百分點。正式策略多出 {num(a.loc[("E2", "cap", "now", FULL), "gain"], 2)} 個百分點，只有 {num(a.loc[("E2", "cap", "now", FULL), "better"], 0)}% 的設定勝出，低於事前要求的 75%。

{table(["2017–26 與不限產業相比", "年化報酬差", "最大回檔改善", "調成相同回檔後的年化報酬差", "調整後勝出組數", "通過標準"], [line(w) for w in ("Q", "E2")])}

前三個差距的單位是百分點。回檔改善為正，代表從高點跌下來的幅度較小。各組先比差距再取中位數，與下表兩個中位數直接相減會有出入。

"""
    body = f"""## 一、限制產業後，買了多少、賺了多少？

2017 到 2026 年，研究基準約 52% 的買進訊號來自半導體和電子零組件，正式策略約 55%。強哥曾說資金集中在 ABF 和 CPO。這輪檢驗的是帳戶限制產業檔數的效果，無法據此判斷他當時選的題材好壞。

- 沿用第 62 輪的 500 組設定，涵蓋週一到週五。每組模擬 200 種買進順序，同組的三種做法共用相同的抽籤結果。
- 250 組限制同產業最多 2 檔，另外 250 組最多 3 檔。買進時超過上限就往下找，沒得買就留現金。既有持股照原規則賣出。
- 對照組把已知產業的股票隨機換組，保留各組大小和檔數限制。它只用來檢查任意分組是否也有類似效果。

{table(["各做法的中位數", "年化 2012–16", "年化 2017–23", "年化 2024–26", "年化 2017–26", "最大回檔 2017–26", "期間買進次數 2017–26"], level_rows(levels))}

## 二、把最大回檔調成一樣深，再比報酬

兩個帳戶逐一配對，把跌得較深的一方按固定比例留現金，每天調回這個比例，直到雙方最大回檔相當。這是事後用來比較風險的計算，沒有額外扣每天調整的交易成本，實際操作時也無法事先知道最大回檔。

{table(["調整後的年化報酬差", "2012–16", "2017–23", "2024–26", "2017–26", "原始回檔改善 2017–26", "調整後勝出組占比 2017–26"], against_rows(against))}

- **研究基準在不同時期的結果相反。** 2017–23 年調整後年化少 {num(-a.loc[("Q", "cap", "now", "2017-23"), "gain"], 2)} 個百分點，2024–26 年多 {num(a.loc[("Q", "cap", "now", "2024-26"), "gain"], 2)} 個百分點。
- **正式策略贏過隨機分組，卻沒有穩定贏過不限產業。** 2017–26 年調整後比隨機分組多 {num(a.loc[("E2", "cap", "cap_random", FULL), "gain"], 2)} 個百分點，2024–26 年則比不限產業少 {num(-a.loc[("E2", "cap", "now", "2024-26"), "gain"], 2)} 個百分點。非電子股在 2017–26 年比不限產業少 {num(-a.loc[("others", "cap", "now", FULL), "gain"], 2)} 個百分點。

### 兩檔和三檔分開看

{table(["相對不限產業，調整後的年化報酬差", "2012–16", "2017–23", "2024–26", "2017–26", "原始回檔改善 2017–26"], cap_rows(by_cap))}

正式策略在 2024–26 年的差異最明顯。調整後，兩檔上限每年少 {num(-by_cap.query("who == 'E2' and segment == '2024-26' and cap == 2").gain.item(), 2)} 個百分點，三檔上限多 {num(by_cap.query("who == 'E2' and segment == '2024-26' and cap == 3").gain.item(), 2)} 個百分點。兩種上限各用不同的 250 組設定。上表只說明差異，採用與否按事前寫定的 500 組合併結果決定。

## 三、事前寫定的六項標準

{table(["標準", "研究基準", "正式策略"], gate_rows(gates))}

- 前兩項列出三個分期中最差的差距，都要求至少為零。第二項還要求 2017–26 合計為正。第三項要求調整後至少 375 組勝出。
- 第四項把 15 個年度的平均對數成長差逐年翻轉正負，列出所有 32,768 種組合中至少和實際差距一樣高的比例，門檻是低於 5%。
- 後兩項分別檢查非電子股、隨機分組對照。2012–16 和 2017–26 都要勝出，表中列出較差的一段。兩套策略共用非電子股的結果。
- 六項都過才考慮採用。表格顯示四捨五入後的數字，判定沿用計算時的精度。

## 四、限制和核對

- 交易所的產業分類很粗，同一類可能有不同題材。真實產業也可能同時突破，兩種分組擋下的交易次數未必相同。
- 正式策略的 AI 名單有事後挑選的影響。500 組共用一段歷史，勝出比例無法直接當成未來勝率。
- 本次回測用本機加速程式計算帳戶與調整回檔。三組股票各抽一組設定，比對原版 Python 的逐日資產、買進和跳過次數，以及調整後路徑，差距均為零。下方重算指令使用原版 Python。
- 首次輸出只留六位小數。用未取整的結果改存為與前輪相同的八位小數後，六項判定不變。
- 不限產業的 6,000 筆結果，年化報酬、最大回檔和買進次數均與前輪存檔一致。獨立程式另抽 54 組策略、期間與設定的組合，逐筆模擬三種做法，再用二分法重算相同回檔下的報酬。連同表格與判定，共 {len(audit):,} 項核對相符。

"""
    links = " · ".join(f"[{name}](lin_round125/{file})" for file, name in [
        ("design.md", "事前設計"), ("count.csv", "訊號產業分布"), ("settings.csv", "設定與上限"),
        ("levels.csv", "帳戶中位數"), ("against.csv", "配對比較"), ("by_cap.csv", "兩種上限"),
        ("gates.csv", "六項標準"), ("results.csv", "各組結果"), ("pairs.csv", "各組差距"),
        ("years.csv", "年度差距"), ("same_as_before.csv", "前輪比對"), ("audit.csv", "獨立核對")])
    end = body + links + "\n\n## 重算方式\n\n" + COMMANDS
    to.with_suffix(".md").write_text(start + end, encoding="utf8", newline="\n")
    page = MD.render(start) + picture(levels) + MD.render(end)
    page = re.sub(r"<table>", '<div class="scroll"><table>', page).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                       "<title>強哥研究 125｜同產業檔數上限</title><style>" + STYLE + OLD + CSS + PAIRS + "</style></head><body><main>" + page + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
