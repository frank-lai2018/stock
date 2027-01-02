"""頸線研究報告的離線閱讀版。需要 markdown-it-py。圖由本機 CSV 直接畫成 SVG。"""
import csv
import json
from pathlib import Path

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1] / "research"
DATA = ROOT / "lin_neck"
REPORT = ROOT / "lin_neck_20261220.md"
BLUE, ORANGE, TEAL, GRAY, INK, MUTED, GRID = "#257de0", "#e05d25", "#0c7c6e", "#8a8a8a", "#192f36", "#526568", "#e3e8e6"


def rows(name):
    with (DATA / name).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def chart_alchip():
    data = rows("chart_3661.csv")
    info = json.loads((DATA / "chart_3661.json").read_text())
    W, H, left, right, top, bottom = 890, 400, 62, 44, 24, 44
    lo, hi = 2400, 6000
    n = len(data)
    x = lambda k: left + k * (W - left - right) / (n - 1)
    y = lambda p: top + (hi - p) * (H - top - bottom) / (hi - lo)
    day = [d["day"] for d in data]
    pos = {d: k for k, d in enumerate(day)}
    base_i = int(data[0]["i"])
    parts = []
    for p in (3000, 4000, 5000, 6000):
        parts.append(f'<path stroke="{GRID}" d="M{left} {y(p):.1f} H{W - right}"/>'
                     f'<text x="{left - 8}" y="{y(p) + 5:.1f}" text-anchor="end" fill="{MUTED}">{p:,}</text>')
    seen = set()
    for k, d in enumerate(day):
        m = d[5:7]
        if m not in seen:
            seen.add(m)
            parts.append(f'<text x="{x(k):.1f}" y="{H - 14}" text-anchor="middle" fill="{MUTED}">{int(m)} 月</text>')
    N, P, ipk, ipn = info["N"], info["P"], info["ipk"], info["ipn"]
    k_pn, k_pk = ipn - base_i, ipk - base_i
    parts.append(f'<path stroke="#4d4d4d" stroke-width="2" stroke-dasharray="7 5" d="M{x(k_pn):.1f} {y(N):.1f} H{x(n - 1):.1f}"/>'
                 f'<text x="{x(k_pn + 34):.1f}" y="{y(N) - 10:.1f}" text-anchor="middle" fill="{INK}">頸線 {N:,.0f}（兩腳間最高點）</text>')
    slope = (N - P) / (ipn - ipk)
    end_k = pos["2026-12-18"]
    parts.append(f'<path stroke="{ORANGE}" stroke-width="2" d="M{x(k_pk):.1f} {y(P):.1f} L{x(end_k):.1f} {y(N + (end_k - k_pn) * slope):.1f}"/>'
                 f'<text x="{x(k_pk + 30):.1f}" y="{y(P + 30 * slope) - 18:.1f}" fill="{INK}">下降趨勢線（下跌起點連頸線高點）</text>')
    pts = " ".join(f'{x(k):.1f},{y(float(d["c"])):.1f}' for k, d in enumerate(data))
    parts.append(f'<polyline points="{pts}" fill="none" stroke="{BLUE}" stroke-width="2"/>')
    marks = [("p1", "l", "左腳", 0, 22), ("p2", "l", "右腳（高於左腳）", 0, 22),
             ("pn", "h", "頸線高點", 20, -14), ("pk", "h", "下跌起點", 0, -12)]
    for key, field, label, dx, dy in marks:
        k = pos[info[key]]
        v = float(data[k][field])
        parts.append(f'<circle cx="{x(k):.1f}" cy="{y(v):.1f}" r="5" fill="{INK}" stroke="white" stroke-width="2"/>'
                     f'<text x="{x(k) + dx:.1f}" y="{y(v) + dy:.1f}" text-anchor="middle" fill="{INK}">{label} {info[key][5:].replace("-", "/")}</text>')
    events = [("2026-11-11", "①"), ("2026-12-15", "②"), ("2026-12-16", "③"), ("2026-12-18", "④")]
    offsets = [(0, -14), (0, 26), (-14, -12), (16, 5)]
    for (d, tag), (dx, dy) in zip(events, offsets):
        k = pos[d]
        v = float(data[k]["c"])
        parts.append(f'<circle cx="{x(k):.1f}" cy="{y(v):.1f}" r="5" fill="{BLUE}" stroke="white" stroke-width="2"/>'
                     f'<text x="{x(k) + dx:.1f}" y="{y(v) + dy:.1f}" text-anchor="middle" fill="{INK}" font-weight="700">{tag}</text>')
    for k, d in enumerate(data):
        parts.append(f'<circle cx="{x(k):.1f}" cy="{y(float(d["c"])):.1f}" r="6" fill="transparent">'
                     f'<title>{d["day"]} 收盤 {float(d["c"]):,.0f}</title></circle>')
    return ('<figure><figcaption>世芯-KY（3661）　｜　2026 年 5 月至 12 月 18 日，還原收盤價</figcaption>'
            f'<svg role="img" aria-label="世芯的 W 底：左腳 7/30 的 2,610、頸線 8/14 的 4,495、右腳 11/06 的 2,665（高於左腳），12/16 收盤突破頸線" viewBox="0 0 {W} {H}">'
            + "".join(parts) + '</svg><small>藍線為每日收盤，游標移到線上可看當日價格。① 11/11 右腳確認並站上下降趨勢線（五日外資買、五日與二十日融資皆減）'
            '　② 12/15 強哥自述買進　③ 12/16 收盤 4,495 突破頸線（五日融資轉增、二十日融資仍減）　④ 12/18 回測頸線守住。</small></figure>')


def chart_regime():
    reg = rows("neck_regime.csv")
    bench = rows("neck_bench.csv")
    era = {"2012-2017": "2012-16", "2017-2024": "2017-23", "2024-2027": "2024-26"}
    val = {}
    for r in reg:
        val[(r["kind"], r["period"], r["group"])] = (float(r["win"]), int(r["n"]))
    for r in bench:
        g = "pullback" if r["group"] == "dd_le_10" else "calm"
        val[("bench", era[r["period"]], g)] = (float(r["win"]), int(r["n"]))
    kinds = [("bench", "同日全買科技股"), ("confirm", "右腳確認"), ("trend", "站上下降趨勢線"),
             ("break", "收盤突破頸線"), ("reclaim", "站回舊頸線")]
    periods = ["2012-16", "2017-23", "2024-26"]
    W, H, label_w, top = 890, 300, 150, 56
    panel = (W - label_w - 10) / 3
    lo, hi = 25, 82
    row_h = (H - top - 36) / len(kinds)
    parts = [f'<circle cx="{label_w + 6}" cy="16" r="6" fill="{GRAY}"/><text x="{label_w + 18}" y="21" fill="{INK}">大盤回檔未達一成</text>'
             f'<circle cx="{label_w + 190}" cy="16" r="6" fill="{BLUE}"/><text x="{label_w + 202}" y="21" fill="{INK}">大盤自 60 日高點回檔逾一成</text>']
    for r, (_, name) in enumerate(kinds):
        cy = top + 14 + r * row_h + row_h / 2
        weight = ' font-weight="700"' if r in (0, 2) else ""
        parts.append(f'<text x="{label_w - 10}" y="{cy + 5:.1f}" text-anchor="end" fill="{INK}"{weight}>{name}</text>')
    for p, period in enumerate(periods):
        x0 = label_w + p * panel + 12
        x1 = x0 + panel - 24
        sx = lambda v: x0 + (v - lo) * (x1 - x0) / (hi - lo)
        parts.append(f'<text x="{(x0 + x1) / 2:.1f}" y="{top:.1f}" text-anchor="middle" fill="{INK}" font-weight="700">{period}</text>')
        for t in (30, 50, 70):
            dash = ' stroke-dasharray="4 4"' if t == 50 else ""
            parts.append(f'<path stroke="{"#b9c2bf" if t == 50 else GRID}"{dash} d="M{sx(t):.1f} {top + 12} V{H - 30}"/>'
                         f'<text x="{sx(t):.1f}" y="{H - 12}" text-anchor="middle" fill="{MUTED}">{t}%</text>')
        for r, (kind, name) in enumerate(kinds):
            cy = top + 14 + r * row_h + row_h / 2
            (wc, nc), (wp, np_) = val[(kind, period, "calm")], val[(kind, period, "pullback")]
            parts.append(f'<path stroke="#c9d1ce" stroke-width="2" d="M{sx(wc):.1f} {cy:.1f} H{sx(wp):.1f}"/>'
                         f'<circle cx="{sx(wc):.1f}" cy="{cy:.1f}" r="6" fill="{GRAY}" stroke="white" stroke-width="2">'
                         f'<title>{period} {name}，大盤未回檔：勝率 {wc:.1f}%，{nc:,} 筆</title></circle>'
                         f'<circle cx="{sx(wp):.1f}" cy="{cy:.1f}" r="6" fill="{BLUE}" stroke="white" stroke-width="2">'
                         f'<title>{period} {name}，大盤回檔逾一成：勝率 {wp:.1f}%，{np_:,} 筆</title></circle>'
                         f'<text x="{sx(wp) + (12 if wp >= wc else -12):.1f}" y="{cy + 5:.1f}" text-anchor="{"start" if wp >= wc else "end"}" '
                         f'fill="{INK}" font-size="14">{wp:.0f}</text>')
    return ('<figure><figcaption>持有 60 個交易日的勝率（預設右腳不低於左腳）　｜　依進場時的大盤位置分組</figcaption>'
            f'<svg role="img" aria-label="右腳不低於左腳下，站上下降趨勢線在大盤回檔逾一成時三期勝率分別為 72.0%、73.4%、59.6%" viewBox="0 0 {W} {H}">'
            + "".join(parts) + '</svg><small>大盤為流動科技股等權指數。「同日全買」是同一段期間每天買進所有流動科技股的結果。'
            '數字為藍點勝率，游標移到圓點可看筆數。</small></figure>')


def chart_chips():
    chip_rows = [r for r in rows("neck_chips.csv") if r["rule"] == "60d" and r["mode"] == "frozen_pb"]
    val = {(r["group"], r["period"]): (float(r["excess"]), float(r["win"]), int(r["n"]), r["excess_ci"])
           for r in chip_rows}
    groups = [
        ("chip_valid", "不篩籌碼基準", GRAY),
        ("foreign_buy", "單看五日外資買超", BLUE),
        ("margin_down", "單看五日融資減少", ORANGE),
        ("fm", "五日外資買＋五日融資減", ORANGE),
        ("fm20", "五日外資買＋二十日融資減", TEAL),
    ]
    periods = ["2012-16", "2017-23", "2024-26"]
    W, H, label_w, top = 890, 320, 195, 56
    panel = (W - label_w - 12) / 3
    lo, hi = -3.8, 7.6
    row_h = (H - top - 38) / len(groups)
    parts = [
        f'<circle cx="{label_w + 6}" cy="16" r="6" fill="{ORANGE}"/><text x="{label_w + 18}" y="21" fill="{INK}">五日融資減（與右側反彈衝突）</text>'
        f'<circle cx="{label_w + 255}" cy="16" r="6" fill="{TEAL}"/><text x="{label_w + 267}" y="21" fill="{INK}">二十日波段融資減＋五日外資買</text>'
    ]
    for r, (_, name, _) in enumerate(groups):
        cy = top + 14 + r * row_h + row_h / 2
        weight = ' font-weight="700"' if r in (0, 3, 4) else ""
        parts.append(f'<text x="{label_w - 12}" y="{cy + 5:.1f}" text-anchor="end" fill="{INK}"{weight}>{name}</text>')
    for p, period in enumerate(periods):
        x0 = label_w + p * panel + 14
        x1 = x0 + panel - 28
        sx = lambda v: x0 + (v - lo) * (x1 - x0) / (hi - lo)
        z0 = sx(0.0)
        parts.append(f'<text x="{(x0 + x1) / 2:.1f}" y="{top:.1f}" text-anchor="middle" fill="{INK}" font-weight="700">{period}</text>')
        for t in (-2, 0, 2, 4, 6):
            dash = ' stroke-dasharray="4 4"' if t == 0 else ""
            stroke = "#8e9d99" if t == 0 else GRID
            lbl = f"+{t}%" if t > 0 else f"{t}%"
            parts.append(f'<path stroke="{stroke}"{dash} d="M{sx(t):.1f} {top + 12} V{H - 32}"/>'
                         f'<text x="{sx(t):.1f}" y="{H - 12}" text-anchor="middle" fill="{MUTED}" font-size="13">{lbl}</text>')
        for r, (grp, name, color) in enumerate(groups):
            cy = top + 14 + r * row_h + row_h / 2
            ex, win, n, ci = val[(grp, period)]
            px = sx(ex)
            sign = "+" if ex > 0 else ("−" if ex < 0 else "")
            txt = f"{sign}{abs(ex):.2f}"
            tx = px + (10 if ex >= 0 else -10)
            anchor = "start" if ex >= 0 else "end"
            parts.append(
                f'<path stroke="{color}" stroke-width="3" opacity="0.75" d="M{z0:.1f} {cy:.1f} H{px:.1f}"/>'
                f'<circle cx="{px:.1f}" cy="{cy:.1f}" r="6" fill="{color}" stroke="white" stroke-width="2">'
                f'<title>{period} {name}：60 日超額 {ex:+.2f}%（區間 {ci}），勝率 {win:.1f}%，{n} 筆</title></circle>'
                f'<text x="{tx:.1f}" y="{cy + 5:.1f}" text-anchor="{anchor}" fill="{INK}" font-size="13">{txt}</text>'
            )
    return ('<figure><figcaption>大盤回檔逾一成＋站上下降趨勢線：60 日超額報酬（相對同日全買科技股，百分點）</figcaption>'
            f'<svg role="img" aria-label="五日外資買加五日融資減在三期的超額報酬為 -0.53、+0.54、-1.71，低於基準；改用二十日融資減加五日外資買則為 +4.90、+1.77、+5.55" viewBox="0 0 {W} {H}">'
            + "".join(parts) + '</svg><small>固定回檔獨立進場點後依訊號日已知籌碼分組。虛線 0% 代表與同一天全買流動科技股打平；'
            '游標移到圓點可看筆數、勝率與段落重抽 95% 區間。</small></figure>')


LABELS = ["結論", "頸線畫法", "無條件回測", "大盤回檔", "籌碼檢驗", "回檔段落", "參數敏感度", "三檔對照", "目前名單", "限制", "重算"]


def render():
    body = MarkdownIt("commonmark", {"html": False}).enable("table").render(REPORT.read_text(encoding="utf-8-sig"))
    body = body.replace("<h2>頸線怎麼畫</h2>", "<h2>頸線怎麼畫</h2>" + chart_alchip())
    body = body.replace("<h2>大盤回檔才是關鍵</h2>", "<h2>大盤回檔才是關鍵</h2>" + chart_regime())
    body = body.replace("<h2>接上外資買超與融資減少</h2>", "<h2>接上外資買超與融資減少</h2>" + chart_chips())
    assert body.count("<h2>") == len(LABELS), body.count("<h2>")
    for i in range(len(LABELS)):
        body = body.replace("<h2>", f'<h2 id="p{i}">', 1)
    nav = "".join(f'<a href="#p{i}">{s}</a>' for i, s in enumerate(LABELS))
    body = body.replace("<table>", '<div class="wide"><table>').replace("</table>", "</table></div>")
    style = """
    *{box-sizing:border-box}html{scroll-padding-top:72px}body{margin:0;background:#fafaf7;color:#192f36;font:17px/1.85 system-ui,"Microsoft JhengHei",sans-serif}
    main{max-width:1010px;margin:auto;padding:20px 4% 90px}nav{display:flex;position:sticky;top:0;background:#143b41;gap:22px;justify-content:safe center;overflow:auto;padding:12px 18px;white-space:nowrap;z-index:2}
    nav a{font-size:15px;color:#fbfffa;text-decoration:none}a{color:#096660;text-underline-offset:4px}a:hover{text-decoration:underline}
    h1{font-size:clamp(27px,4vw,40px);line-height:1.4;letter-spacing:.01em}h1+p,small{color:#526568;font-size:14px}h2{font-size:25px;border-top:2px solid #1c5757;padding-top:24px;margin-top:52px;line-height:1.5}
    h3{margin-top:30px;font-size:20px}strong,h3{color:#0c5753}figure{margin:15px 0;padding:20px;background:white;border:1px solid #d6e3df;border-radius:9px}
    figcaption{font-weight:700}svg{width:100%;font-size:15px}table{width:100%;border-collapse:collapse;background:white;font-size:15px;line-height:1.65;min-width:665px}
    th{background:#deece9;color:#0f4747;white-space:nowrap;text-align:left}td,th{padding:10px 12px;border-bottom:1px solid #dce4e0;vertical-align:top}
    td:first-child{min-width:110px}tr:hover{background:#f0f6f3}.wide,pre{overflow:auto;margin:22px 0}pre{padding:20px;background:#e6efed;font-size:14px}
    li{margin:.5em 0}code{overflow-wrap:anywhere}blockquote{margin:18px 0;padding:4px 18px;border-left:4px solid #9cc3bd;background:#f1f6f4}
    @media(max-width:650px){body{font-size:16px}figure{padding:8px;overflow:auto}svg{min-width:650px}}
    @media print{nav{display:none}body{background:white;font-size:11pt}h2,h3{break-after:avoid}figure,tr{break-inside:avoid}.wide{overflow:visible}table{font-size:9pt;min-width:0}td,th{padding:4px}}
    """
    REPORT.with_suffix(".html").write_text(
        '<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥的頸線與右側底部：右腳不破前低與籌碼檢驗</title>'
        f"<style>{style}</style><nav>{nav}</nav><main>{body}</main></html>", encoding="utf-8")


if __name__ == "__main__":
    render()
