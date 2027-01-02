"""Build the self-contained Round 11 interactive HTML report from Markdown and CSVs."""
import csv
from pathlib import Path

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1] / "research"
REPORT = ROOT / "lin_round11_20261220.md"

ROWS = [
    ("0050", "0050 含息對照"),
    ("T_trail15", "🏆 雙破季線清倉＋高點回落 15% 停利（T_trail15）"),
    ("T_trail20", "雙破季線清倉＋高點回落 20% 停利（T_trail20）"),
    ("T_nocap60", "雙破季線清倉＋取消停利抱滿 60 日（T_nocap60）"),
    ("T_ma50", "雙破季線清倉＋跌破 50 日線出場（T_ma50）"),
    ("X_dual60", "第十輪冠軍：雙破季線清倉＋固定 ±20%（X_dual60）"),
    ("C_dd10", "🟢 雙站季線買＋破季線跌一成清倉（C_dd10）"),
    ("X_dd10", "第十輪低換手：破季線跌一成清倉（X_dd10）"),
    ("C_dual60", "雙站季線買＋雙破季線清倉（C_dual60）"),
    ("core", "原九大硬體基準：固定 ±20%／60 日（core）"),
    ("T_ma20", "雙破季線清倉＋跌破 20 日月線出場（T_ma20）"),
]


def load_data():
    with (ROOT / "lin_round11/accounts.csv").open(encoding="utf-8-sig") as f:
        data = {(r["variant"], r["segment"]): r for r in csv.DictReader(f)}
    with (ROOT / "lin_round11/benchmark.csv").open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            data[("0050", r["segment"])] = r
    return data


def compare():
    data = load_data()
    controls, panels = [], []
    for i, seg in enumerate(["2017-26", "2024-26", "2017-23", "2012-16"]):
        controls.append(
            f'<input type="radio" name="period" id="p{i}" {"checked" if not i else ""}>'
            f'<label for="p{i}">{seg}</label>'
        )
        body = []
        for key, label in ROWS:
            x = data[key, seg]
            cells = []
            for column, klass in (("cagr", "gain"), ("mdd", "loss")):
                val = float(x[column])
                w = min(100.0, abs(val) * 1.8)
                cells.append(f'<td><div class="bar {klass}" style="--w:{w:.3f}%">{val:.2f}%</div></td>')
            gp = "—" if key in ("0050", "core", "X_dual60", "X_dd10") else f'{float(x["gain_parent"]):+.2f}%'
            gc = "—" if key in ("0050", "core") else f'{float(x["gain_core"]):+.2f}%'
            sharpe = f'{float(x["sharpe"]):.2f}'
            cells.append(f"<td>{gp}</td><td>{gc}</td><td>{sharpe}</td>")
            body.append(f'<tr><th scope="row">{label}</th>{"".join(cells)}</tr>')
        panels.append(
            f'<div class="panel view{i}"><table><thead><tr><th>{seg}</th><th>年化報酬</th>'
            f'<th>最大回檔</th><th>對父方案差</th><th>對原基準差</th><th>夏普值</th></tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>'
        )
    return (
        '<section aria-label="分期帳戶比較"><h2>各時期的報酬、回檔與升級幅度互動比較</h2>'
        "<p>切換期間查看雙防線合體與放寬停利上限的表現（色帶滿格約 55%，🏆 為同時擊敗父方案與 0050 的首選方案）。</p>"
        + "".join(controls + panels)
        + "</section>"
    )


CSS = """
*{box-sizing:border-box}body{margin:0;background:#f2f5f4;color:#193537;font:17px/1.8 system-ui,"Microsoft JhengHei",sans-serif}
main{max-width:1080px;margin:auto;padding:42px 5% 72px;background:#fff;border-top:7px solid #126363}
h1,h2{line-height:1.4;letter-spacing:-.02em}h1{font-size:clamp(25px,3.8vw,35px)}h2{font-size:23px;margin:38px 0 10px}
strong,a{color:#005e61}p{margin:12px 0}section{margin:22px 0}label{display:inline-block;margin:5px 6px 10px 0;padding:6px 12px;background:#e8f1ef;border-radius:5px;cursor:pointer}
input{position:absolute;opacity:0}input:checked+label{background:#085758;color:white}input:focus-visible+label{outline:3px solid #d89b2d}
.panel{display:none}.scroll,.panel{overflow-x:auto;margin:12px 0 18px}
table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:15px;font-variant-numeric:tabular-nums}
th,td{padding:8px 11px;text-align:right;border-bottom:1px solid #dae3e1}th:first-child,td:first-child{text-align:left}
thead{background:#edf3f2;color:#395859}tr:hover{background:#f6f9f9}.panel td{min-width:105px}
.bar{background:linear-gradient(to right,var(--c) var(--w),transparent var(--w));padding:1px 4px;font-weight:600}
.gain{--c:#b9e1d6}.loss{--c:#f5d7c1}
code{white-space:pre-wrap;overflow-wrap:anywhere;font-size:.92em}
@media print{body{background:white}main{padding:0}tr,section{break-inside:avoid}label{display:none}table{font-size:11px}}
""" + "".join(f"#p{i}:checked~.view{i}{{display:block}}" for i in range(4))


if __name__ == "__main__":
    md = MarkdownIt().enable("table")
    body = md.render(REPORT.read_text(encoding="utf-8"))
    body = body.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")
    marker = "<h2>研究設計與雙層判準</h2>"
    assert body.count(marker) == 1
    body = body.replace(marker, compare() + marker)
    REPORT.with_suffix(".html").write_text(
        '<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>強哥研究第十一輪｜雙防線合體與移動停利突破</title>"
        f"<style>{CSS}</style><main>{body}</main></html>",
        encoding="utf-8",
    )
