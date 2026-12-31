"""Round 125. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round125 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round39_html import CSS as OLD
from research_lin_round47_html import CSS
from research_lin_round53_html import MORE as PAIRS
from research_lin_round57_html import num, signed

REPORT = q.OUT.parent / "lin_round125_20261228"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
GATE_ORDER = ("跌得比較淺", "比現行好", "大多數數字都有用", "不是碰巧", "換一群股票也有用", "贏過隨便分組")

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十二、五十七、六十到六十三輪本機快取。

    python -X utf8 research_lin_round125.py count
    python -X utf8 research_lin_round125.py accounts --workers 4
    python -X utf8 research_lin_round125.py summary
    python -X utf8 research_lin_round125_audit.py 4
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
    return [[f"{WHO_NAME[who]}，{name}", *[pc(x.loc[(who, way, p), "cagr"]) for p in SPANS], pc(x.loc[(who, way, FULL), "mdd"]), f"{x.loc[(who, way, FULL), 'entries']:.0f}"] for who in WHO_NAME for way, name in q.WAYS.items()]


def against_rows(a):
    x = a.set_index(["who", "way", "base", "segment"])
    return [[f"{WHO_NAME[who]}，{title}", *[f"{signed(x.loc[(who, way, base, p), 'gain'])} 點" for p in SPANS], f"{signed(x.loc[(who, way, base, FULL), 'shallower'])} 點", f"{x.loc[(who, way, base, FULL), 'better']:.0f}%"]
            for who in WHO_NAME for way, base, title in (("cap", "now", "產業有上限，和現行比"), ("cap", "cap_random", "產業有上限，和隨便分組比"))]


def cap_rows(b):
    x = b.set_index(["who", "segment", "cap"])
    return [[f"{WHO_NAME[who]}，最多 {c} 檔", *[f"{signed(x.loc[(who, p, c), 'gain'])} 點" for p in SPANS], f"{signed(x.loc[(who, FULL, c), 'shallower'])} 點"] for who in WHO_NAME for c in sorted(b.cap.unique())]


def gate_rows(gates):
    x = gates.set_index(["who", "gate"])
    text = lambda g, v: f"{num(v)}%" if g in ("大多數數字都有用", "不是碰巧") else f"{signed(v)} 點"
    cell = lambda k: f"{text(k[1], x.value[k])}（{'過' if x.passed[k] else '沒過'}）"
    return [*[[g, *[cell((w, g)) for w in ("Q", "E2")]] for g in GATE_ORDER], ["通過項數", *[f"{int(gates[gates.who == w].passed.sum())}／6" for w in ("Q", "E2")]]]
