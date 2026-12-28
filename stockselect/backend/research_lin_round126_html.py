"""Round 126. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round126 as q
import research_lin_round126_accounts as w
from research_lin_round21_html import MD, STYLE, table
from research_lin_round39_html import CSS as OLD
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, pc, signed

REPORT = q.OUT.parent / "lin_round126_20261228"
FULL, SPANS = w.FULL, (*w.SPANS, w.FULL)
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
SAID = dict(record="空單創一年新高，只是避險", warning="高檔黑 K 加空單連增，是警訊", covered="大跌日空單大幅回補，不用怕")
WANT = dict(record="不會比較弱", warning="比較弱", covered="比較強")
COMBOS = [(rule, who) for rule in w.RULES for who in ("Q", "E2")]

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十二、五十七、六十到六十三、七十一、七十二輪本機快取；第一支程式下載公開的期貨部位。

    python -X utf8 research_lin_round126.py fetch
    python -X utf8 research_lin_round126.py index
    python -X utf8 research_lin_round126.py again
    python -X utf8 research_lin_round126_accounts.py accounts --workers 4
    python -X utf8 research_lin_round126_accounts.py summary
    python -X utf8 research_lin_round126_audit.py 4
    python -X utf8 research_lin_round126_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round126.py"
"""


def picture(e):
    """The index in the twenty days after every record, one bar each."""
    x, most = e[e.claim == "record"], 15
    assert x.after_20.abs().max() < most
    bar = lambda v: f'<em class="{"more" if v > 0 else "less"}" style="left:{50 if v > 0 else 50 - 50 * abs(v) / most:.2f}%;width:{50 * abs(v) / most:.2f}%"></em>'
    rows = "".join(f'<div class="year" title="{r.day}：之後 20 個交易日 {signed(r.after_20)}%"><span>{str(r.day)[:10].replace("-", "/")}</span><i>{bar(r.after_20)}</i><b>{signed(r.after_20)}</b></div>' for r in x.itertuples())
    return ('<figure role="img" aria-label="每一次空單創一年新高之後，大盤二十個交易日的漲跌"><figcaption>每一次空單創一年新高之後，大盤 20 個交易日漲跌幾 %？</figcaption>'
            "<p>往右是漲，往左是跌。20 個交易日內重複的只算第一次。</p>" + rows + "</figure>")


def claim_rows(c):
    x = c.set_index("claim")
    chance = lambda k: x.down[k] if k in ("record", "warning") else x.up[k]
    return [[SAID[k], x.answer[k], f"{int(x.times[k])} 次", f"{signed(x['mean'][k], 2)}%", f"{signed(x.usual[k], 2)}%", f"{num(x.low[k])} 至 {num(x.high[k])} 點", f"{100 * chance(k):.1f}%"] for k in SAID]


def extra_rows(t):
    return [[SAID[r.claim], r.name, f"{int(r.times)} 次", f"{signed(r.mean, 2)}%", f"{signed(r.usual, 2)}%"] for r in t.rename(columns={"mean": "mean"}).itertuples(index=False)]


def account_rows(a):
    x = a[a.base == "now"].set_index(["who", "way", "segment"])
    return [[f"{WHO_NAME[who]}，{w.WAYS[way]}", *[f"{signed(x.cagr[who, way, p])} 點" for p in SPANS], f"{signed(x.mdd[who, way, FULL])} 點", f"{x.better[who, way, FULL]:.0f}%"] for who in WHO_NAME for way in w.WAYS if way != "now"]


def gate_rows(gates):
    x = gates.set_index(["rule", "who", "gate"])
    text = lambda g, v: f"{num(v)}%" if g in ("大多數數字都賺更多", "不是碰巧") else f"{signed(v)} 點"
    cell = lambda k: f"{text(k[2], x.value[k])}（{'過' if x.passed[k] else '沒過'}）"
    return [*[[g, *[cell((r, who, g)) for r, who in COMBOS]] for g in w.GATES], ["通過項數", *[f"{int(gates[(gates.rule == r) & (gates.who == who)].passed.sum())}／6" for r, who in COMBOS]]]
