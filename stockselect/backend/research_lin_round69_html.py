"""Round 69. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round39_html as old
import research_lin_round69 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, signed

REPORT = q.OUT.parent / "lin_round69_20261225"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
LOW, HIGH, TICKS = -4., 4., (-2, 0, 2)
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
GATE_ORDER = ("大多數數字都賺更多", "兩個時期都沒有少賺", "回檔沒有變深", "不是碰巧", "換一群股票也有用", "贏過隨便挑")
PAIRS = (("no_orders", "now", "只買合約負債有增加的"), ("no_orders_random", "now", "隨便少買一樣多檔"), ("no_orders", "no_orders_random", "前者減後者"))

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十七、六十到六十三、六十六、六十八輪本機快取。database 要設 DATABASE_URL，只讀不寫。

    python -X utf8 research_lin_round69_fetch.py
    python -X utf8 research_lin_round69_fetch.py database
    python -X utf8 research_lin_round69.py prepare
    python -X utf8 research_lin_round69.py stocks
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
        text = (lambda v: f"{num(v)}%") if g in ("大多數數字都賺更多", "不是碰巧") else (lambda v: f"{signed(v)} 點")
        rows.append([g, *[f"{text(x.loc[(w, g), 'value'])}（{'過' if x.loc[(w, g), 'passed'] else '沒過'}）" for w in ("Q", "E2")]])
    return [*rows, ["通過項數", *[f"{int(gates[gates.who == w].passed.sum())}／6" for w in ("Q", "E2")]]]


def least_rows(by_least, touched):
    x, t, rows = by_least.set_index(["way", "base", "who", "segment", "least"]).sort_index(), touched.set_index(["who", "least"]), []
    for f in q.FLOORS:
        rows.append([f"沒有比去年多 {f}% 就不買" if f else "比去年少就不買", *[c for w in ("Q", "E2") for c in (f"{t.loc[(w, f), 'left']:.0f}%", f"{signed(x.loc[('no_orders', 'now', w, FULL, f), 'cagr'])} 點", f"{signed(x.loc[('no_orders', 'no_orders_random', w, FULL, f), 'cagr'])} 點")]])
    return rows


def render(to=REPORT):
    raise NotImplementedError("the text follows when the results are known")


if __name__ == "__main__":
    render()
