"""Build the self-contained Round 12 HTML report from Markdown and CSVs."""
import csv
from pathlib import Path

from markdown_it import MarkdownIt

import research_lin_round11_html as r11_html

ROOT = Path(__file__).resolve().parents[1] / "research"
REPORT = ROOT / "lin_round12_20261221.md"
MARKER = "<h2>研究設計</h2>"


def criteria_banner():
    with (ROOT / "lin_round12/criteria.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    cells = "".join(
        f'<div class="crit {"ok" if r["passed"] == "True" else "no"}"><b>判準 {r["line"]}</b>'
        f'<span>{"通過" if r["passed"] == "True" else "未通過"}</span><small>{r["criterion"]}</small></div>'
        for r in rows)
    return f'<section aria-label="判準結果"><div class="crits">{cells}</div></section>'


CSS = r11_html.CSS + """
.crits{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}
.crit{padding:12px 14px;border-radius:6px;border-left:6px solid}.crit b{display:block}.crit span{font-weight:700;font-size:20px}
.crit small{display:block;line-height:1.5;color:#395859}.ok{background:#e6f4ee;border-color:#2c8a63}.no{background:#fbeee6;border-color:#c0612b}
"""


def build():
    md = MarkdownIt().enable("table")
    body = md.render(REPORT.read_text(encoding="utf-8"))
    body = body.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")
    assert body.count(MARKER) == 1
    body = body.replace(MARKER, criteria_banner() + MARKER)
    html = ('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            "<title>強哥研究第十二輪｜T_trail15 穩健性檢驗</title>"
            f"<style>{CSS}</style><main>{body}</main></html>")
    REPORT.with_suffix(".html").write_text(html, encoding="utf-8")
    return html


if __name__ == "__main__":
    build()
