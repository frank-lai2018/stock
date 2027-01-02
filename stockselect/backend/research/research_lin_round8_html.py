"""Build the self-contained Round 8 report from the Markdown and account CSV."""
import csv
from pathlib import Path

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1] / "research"
REPORT = ROOT / "lin_round8_20261220.md"
NAMES = {"base": "原雙策略", "robust": "穩健雙策略", "R3": "反彈 3%", "S2": "已有 2 個訊號日",
         "D5": "回檔滿 5 天", "E2": "只用 AI 突破", "0050": "0050 含息"}


def compare():
    with (ROOT / "lin_round8/accounts.csv").open(encoding="utf-8-sig") as f:
        data = {(r["rule"],r["segment"]):r for r in csv.DictReader(f) if r["mode"] != "solo"}
    panels = []
    controls = []
    for i, seg in enumerate(["2017-26", "2012-16", "2017-23", "2024-26"]):
        controls.append(f'<input type="radio" name="period" id="p{i}" {"checked" if not i else ""}>'
                        f'<label for="p{i}">{seg}</label>')
        body = []
        for key in ("0050","E2","base","robust","D5","R3","S2"):
            x = data[key,seg]
            cells = []
            for column,klass in (("cagr","gain"), ("mdd","loss")):
                val = float(x[column])
                cells.append(f'<td><div class="bar {klass}" style="--w:{abs(val)*2:.3f}%">{val:.2f}%</div></td>')
            body.append(f'<tr><th scope="row">{NAMES[key]}</th>{"".join(cells)}</tr>')
        panels.append(f'<div class="panel view{i}"><table><thead><tr><th>{seg}</th><th>年化報酬</th>'
                      '<th>最大回檔</th></tr></thead><tbody>' + ''.join(body) + '</tbody></table></div>')
    return ('<section aria-label="分期帳戶比較"><h2>各時期的報酬與回檔</h2>'
            '<p>選擇期間查看結果。三個新條件均搭配 AI 突破，色帶長度表示數值的絕對值，滿格為 50%。</p>'
            + "".join(controls+panels) + '</section>')


CSS = """
*{box-sizing:border-box}body{margin:0;background:#f2f5f4;color:#193537;font:17px/1.8 system-ui,"Microsoft JhengHei",sans-serif}
main{max-width:1020px;margin:auto;padding:42px 5% 72px;background:#fff;border-top:7px solid #126363}
h1,h2{line-height:1.4;letter-spacing:-.02em}h1{font-size:clamp(26px,4vw,36px)}h2{font-size:23px;margin:38px 0 10px}
strong,a{color:#005e61}p{margin:12px 0}section{margin:22px 0}label{display:inline-block;margin:5px 6px 10px 0;padding:6px 12px;background:#e8f1ef;border-radius:5px;cursor:pointer}
input{position:absolute;opacity:0}input:checked+label{background:#085758;color:white}input:focus-visible+label{outline:3px solid #d89b2d}
.panel{display:none}.scroll,.panel{overflow-x:auto;margin:12px 0 18px}
table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:15px;font-variant-numeric:tabular-nums}
th,td{padding:8px 11px;text-align:right;border-bottom:1px solid #dae3e1}th:first-child,td:first-child{text-align:left}
thead{background:#edf3f2;color:#395859}tr:hover{background:#f6f9f9}.panel td{width:36%;min-width:134px}
.bar{background:linear-gradient(to right,var(--c) var(--w),transparent var(--w));padding:1px 4px;font-weight:600}
.gain{--c:#b9e1d6}.loss{--c:#f5d7c1}
code{white-space:pre-wrap;overflow-wrap:anywhere;font-size:.92em}
@media print{body{background:white}main{padding:0}tr,section{break-inside:avoid}label{display:none}table{font-size:11px}}
""" + "".join(f"#p{i}:checked~.view{i}{{display:block}}" for i in range(4))


if __name__ == "__main__":
    md = MarkdownIt().enable("table")
    body = md.render(REPORT.read_text(encoding="utf-8"))
    body = body.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")
    marker = "<h2>三個進場門檻</h2>"
    assert body.count(marker) == 1
    body = body.replace(marker, compare() + marker)
    REPORT.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1"><title>強哥研究第八輪｜底部進場時機</title>'
        f'<style>{CSS}</style><main>{body}</main></html>', encoding="utf-8")
