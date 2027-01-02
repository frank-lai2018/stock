"""Build the self-contained Round 9 interactive HTML report from Markdown and CSVs."""
import csv
from pathlib import Path

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1] / "research"
REPORT = ROOT / "lin_round9_20261220.md"

CAP_ROWS = [
    ("0050", "0050 含息"),
    ("core", "上限 0（只用 AI 基準）"),
    ("S21", "S2 上限 1 檔"),
    ("S22", "S2 上限 2 檔"),
    ("S23", "S2 上限 3 檔"),
    ("S25", "S2 上限 5 檔"),
    ("S210", "S2 上限 10 檔（不限）"),
    ("base1", "原版 E1 上限 1 檔"),
    ("base2", "原版 E1 上限 2 檔"),
    ("base3", "原版 E1 上限 3 檔"),
    ("base5", "原版 E1 上限 5 檔"),
    ("base10", "原版 E1 上限 10 檔（不限）"),
]

UNIV_ROWS = [
    ("0050", "0050 含息"),
    ("core", "原九大硬體（含 CPO、PCB）"),
    ("cyber", "＋資安三檔"),
    ("software", "＋軟體／雲端／資安"),
    ("upstream", "＋PCB 上游材料"),
    ("soft_up", "＋軟體與 PCB 上游"),
    ("direct12", "擴至既有 12 題材"),
    ("no_cpo", "移除 CPO／光通訊"),
    ("no_pcb", "移除 AI PCB／載板"),
]


def load_data():
    with (ROOT / "lin_round9/accounts.csv").open(encoding="utf-8-sig") as f:
        data = {(r["variant"], r["segment"]): r for r in csv.DictReader(f)}
    with (ROOT / "lin_round9/benchmark.csv").open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            data[("0050", r["segment"])] = r
    return data


def render_table(data, seg, items, title):
    body = []
    for key, label in items:
        x = data[key, seg]
        cells = []
        for column, klass in (("cagr", "gain"), ("mdd", "loss")):
            val = float(x[column])
            w = min(100.0, abs(val) * 2.0)
            cells.append(f'<td><div class="bar {klass}" style="--w:{w:.3f}%">{val:.2f}%</div></td>')
        gain = "—" if key in ("0050", "core") else f'{float(x["gain"]):+.2f}%'
        cells.append(f"<td>{gain}</td>")
        body.append(f'<tr><th scope="row">{label}</th>{"".join(cells)}</tr>')
    return (
        f"<h3>{title}（{seg}）</h3>"
        f"<table><thead><tr><th>方案</th><th>年化報酬</th><th>最大回檔</th><th>配對年化差</th></tr></thead>"
        f'<tbody>{"".join(body)}</tbody></table>'
    )


def compare():
    data = load_data()
    controls, panels = [], []
    for i, seg in enumerate(["2017-26", "2012-16", "2017-23", "2024-26"]):
        controls.append(
            f'<input type="radio" name="period" id="p{i}" {"checked" if not i else ""}>'
            f'<label for="p{i}">{seg}</label>'
        )
        t1 = render_table(data, seg, CAP_ROWS, "研究線一：底部股持股上限")
        t2 = render_table(data, seg, UNIV_ROWS, "研究線二：突破股題材範圍")
        panels.append(f'<div class="panel view{i}">{t1}{t2}</div>')
    return (
        '<section aria-label="分期帳戶比較"><h2>各時期的報酬與回檔互動比較</h2>'
        "<p>切換期間查看兩條研究線的年化報酬、期間最大回檔與相對原九大硬體基準的配對年化差（色帶滿格為 50%）。</p>"
        + "".join(controls + panels)
        + "</section>"
    )


CSS = """
*{box-sizing:border-box}body{margin:0;background:#f2f5f4;color:#193537;font:17px/1.8 system-ui,"Microsoft JhengHei",sans-serif}
main{max-width:1040px;margin:auto;padding:42px 5% 72px;background:#fff;border-top:7px solid #126363}
h1,h2,h3{line-height:1.4;letter-spacing:-.02em}h1{font-size:clamp(25px,3.8vw,35px)}h2{font-size:23px;margin:38px 0 10px}h3{font-size:18px;margin:20px 0 8px;color:#085758}
strong,a{color:#005e61}p{margin:12px 0}section{margin:22px 0}label{display:inline-block;margin:5px 6px 10px 0;padding:6px 12px;background:#e8f1ef;border-radius:5px;cursor:pointer}
input{position:absolute;opacity:0}input:checked+label{background:#085758;color:white}input:focus-visible+label{outline:3px solid #d89b2d}
.panel{display:none}.scroll,.panel{overflow-x:auto;margin:12px 0 18px}
table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:15px;font-variant-numeric:tabular-nums;margin-bottom:14px}
th,td{padding:8px 11px;text-align:right;border-bottom:1px solid #dae3e1}th:first-child,td:first-child{text-align:left}
thead{background:#edf3f2;color:#395859}tr:hover{background:#f6f9f9}.panel td{min-width:118px}
.bar{background:linear-gradient(to right,var(--c) var(--w),transparent var(--w));padding:1px 4px;font-weight:600}
.gain{--c:#b9e1d6}.loss{--c:#f5d7c1}
code{white-space:pre-wrap;overflow-wrap:anywhere;font-size:.92em}
@media print{body{background:white}main{padding:0}tr,section{break-inside:avoid}label{display:none}table{font-size:11px}}
""" + "".join(f"#p{i}:checked~.view{i}{{display:block}}" for i in range(4))


if __name__ == "__main__":
    md = MarkdownIt().enable("table")
    body = md.render(REPORT.read_text(encoding="utf-8"))
    body = body.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")
    marker = "<h2>研究設計與配對判準</h2>"
    assert body.count(marker) == 1
    body = body.replace(marker, compare() + marker)
    REPORT.with_suffix(".html").write_text(
        '<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>強哥研究第九輪｜底部股上限與突破股範圍</title>"
        f"<style>{CSS}</style><main>{body}</main></html>",
        encoding="utf-8",
    )
