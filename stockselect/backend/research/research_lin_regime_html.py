"""第六輪研究報告（大盤開關與破底翻）離線閱讀版。圖由本機 CSV 直接畫成 SVG。"""
import csv
from pathlib import Path

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1] / "research"
DATA = ROOT / "lin_regime"
NECK_DATA = ROOT / "lin_neck"
REPORT = ROOT / "lin_regime_20261220.md"
BLUE, ORANGE, TEAL, GRAY, INK, MUTED, GRID = "#257de0", "#e05d25", "#0c7c6e", "#8a8a8a", "#192f36", "#526568", "#e3e8e6"


def rows(folder, name):
    with (folder / name).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def chart_patterns():
    sw = {(r["switch"], r["period"]): (float(r["excess"]), float(r["win"]), int(r["n"]))
          for r in rows(DATA, "regime_switches.csv") if r["rule"] == "60d"}
    sp = {(r["kind"], r["period"]): (float(r["excess"]), float(r["win"]), int(r["n"]))
          for r in rows(DATA, "spring_summary.csv") if r["filter"] == "pullback"}
    wk = {(r["kind"], r["period"]): (float(r["excess"]), float(r["win"]), int(r["n"]))
          for r in rows(DATA, "weekly_w_summary.csv") if r["filter"] == "pullback"}

    items = [
        ("sw:base", "日線：右腳不破左腳＋趨勢線", BLUE),
        ("sw:eq_up", "日線：再加大盤當日止跌收漲", TEAL),
        ("sp:spring_reclaim", "破底翻：跌破後站回前低", ORANGE),
        ("sp:spring_trend", "破底翻：站回前低＋站上趨勢線", ORANGE),
        ("wk:weekly_trend", "週線 W 底：站上週線趨勢線", GRAY),
    ]
    periods = ["2012-16", "2017-23", "2024-26"]
    W, H, label_w, top = 890, 320, 210, 56
    panel = (W - label_w - 12) / 3
    lo, hi = -6.8, 8.8
    row_h = (H - top - 38) / len(items)
    parts = [
        f'<circle cx="{label_w + 6}" cy="16" r="6" fill="{TEAL}"/><text x="{label_w + 18}" y="21" fill="{INK}">右腳不破前低（三期正超額）</text>'
        f'<circle cx="{label_w + 240}" cy="16" r="6" fill="{ORANGE}"/><text x="{label_w + 252}" y="21" fill="{INK}">破底翻（三期全數落後同日全買）</text>'
    ]
    for r, (_, name, _) in enumerate(items):
        cy = top + 14 + r * row_h + row_h / 2
        weight = ' font-weight="700"' if r in (0, 1, 3) else ""
        parts.append(f'<text x="{label_w - 12}" y="{cy + 5:.1f}" text-anchor="end" fill="{INK}"{weight}>{name}</text>')

    for p, period in enumerate(periods):
        x0 = label_w + p * panel + 14
        x1 = x0 + panel - 28
        sx = lambda v: x0 + (v - lo) * (x1 - x0) / (hi - lo)
        z0 = sx(0.0)
        parts.append(f'<text x="{(x0 + x1) / 2:.1f}" y="{top:.1f}" text-anchor="middle" fill="{INK}" font-weight="700">{period}</text>')
        for t in (-5, 0, 5):
            dash = ' stroke-dasharray="4 4"' if t == 0 else ""
            stroke = "#8e9d99" if t == 0 else GRID
            lbl = f"+{t}%" if t > 0 else f"{t}%"
            parts.append(f'<path stroke="{stroke}"{dash} d="M{sx(t):.1f} {top + 12} V{H - 32}"/>'
                         f'<text x="{sx(t):.1f}" y="{H - 12}" text-anchor="middle" fill="{MUTED}" font-size="13">{lbl}</text>')
        for r, (code, name, color) in enumerate(items):
            src, key = code.split(":")
            ex, win, n = (sw if src == "sw" else sp if src == "sp" else wk)[(key, period)]
            cy = top + 14 + r * row_h + row_h / 2
            px = sx(ex)
            sign = "+" if ex > 0 else ("−" if ex < 0 else "")
            txt = f"{sign}{abs(ex):.2f}"
            tx = px + (9 if ex >= 0 else -9)
            anchor = "start" if ex >= 0 else "end"
            parts.append(
                f'<path stroke="{color}" stroke-width="3" opacity="0.78" d="M{z0:.1f} {cy:.1f} H{px:.1f}"/>'
                f'<circle cx="{px:.1f}" cy="{cy:.1f}" r="6" fill="{color}" stroke="white" stroke-width="2">'
                f'<title>{period} {name}：60 日超額 {ex:+.2f}%，勝率 {win:.1f}%，{n} 筆</title></circle>'
                f'<text x="{tx:.1f}" y="{cy + 5:.1f}" text-anchor="{anchor}" fill="{INK}" font-size="13">{txt}</text>'
            )
    return ('<figure><figcaption>大盤回檔逾一成時：右腳不破前低 vs 破底翻 vs 週線 W 底（60 日超額報酬，百分點）</figcaption>'
            f'<svg role="img" aria-label="右腳不破前低加站上趨勢線三期超額皆正，破底翻在頸線下進場三期超額皆負" viewBox="0 0 {W} {H}">'
            + "".join(parts) + '</svg><small>虛線 0% 代表與同一天買進全部流動科技股打平。同樣站上下降趨勢線，只要右腳曾跌破左腳（破底翻），'
            '三個時期的超額報酬全部翻負。</small></figure>')


def chart_episodes():
    eps = [r for r in rows(DATA, "regime_episodes.csv") if int(r["n"]) >= 9 and r["dn_win"] != ""]
    W, H, left, right, top, bottom = 890, 390, 140, 48, 56, 38
    lo, hi = 0, 108
    row_h = (H - top - bottom) / len(eps)
    sx = lambda v: left + (v - lo) * (W - left - right) / (hi - lo)
    parts = [
        f'<circle cx="{left + 6}" cy="18" r="6" fill="{ORANGE}"/><text x="{left + 18}" y="23" fill="{INK}">大盤當日仍在下跌時搶進</text>'
        f'<circle cx="{left + 230}" cy="18" r="6" fill="{TEAL}"/><text x="{left + 242}" y="23" fill="{INK}">等大盤當日止跌收漲才進</text>'
    ]
    for t in (0, 25, 50, 75, 100):
        dash = ' stroke-dasharray="4 4"' if t == 50 else ""
        stroke = "#8e9d99" if t == 50 else GRID
        parts.append(f'<path stroke="{stroke}"{dash} d="M{sx(t):.1f} {top - 6} V{H - bottom + 6}"/>'
                     f'<text x="{sx(t):.1f}" y="{H - 12}" text-anchor="middle" fill="{MUTED}" font-size="13">{t}%</text>')
    for idx, r in enumerate(eps):
        cy = top + idx * row_h + row_h / 2
        span = r["span"]
        w_up, n_up, m_up = float(r["up_win"]), int(r["up_n"]), float(r["up_mean"])
        w_dn, n_dn, m_dn = float(r["dn_win"]), int(r["dn_n"]), float(r["dn_mean"])
        bold = ' font-weight="700"' if span in ("2015/07–10", "2022/04–05", "2026/08") else ""
        parts.append(f'<text x="{left - 12}" y="{cy + 5:.1f}" text-anchor="end" fill="{INK}"{bold}>{span}</text>')
        parts.append(f'<path stroke="#c9d1ce" stroke-width="2.2" d="M{sx(w_dn):.1f} {cy:.1f} H{sx(w_up):.1f}"/>')
        parts.append(
            f'<circle cx="{sx(w_dn):.1f}" cy="{cy:.1f}" r="6" fill="{ORANGE}" stroke="white" stroke-width="2">'
            f'<title>{span} 大盤下跌日進場：勝率 {w_dn:.1f}%（均報酬 {m_dn:+.1f}%），{n_dn} 筆</title></circle>'
            f'<circle cx="{sx(w_up):.1f}" cy="{cy:.1f}" r="6" fill="{TEAL}" stroke="white" stroke-width="2">'
            f'<title>{span} 大盤止跌收漲日進場：勝率 {w_up:.1f}%（均報酬 {m_up:+.1f}%），{n_up} 筆</title></circle>'
        )
        # 標註兩端數字（若兩點太近只標綠點避免重疊）
        diff = abs(sx(w_up) - sx(w_dn))
        up_right = w_up >= w_dn
        parts.append(f'<text x="{sx(w_up) + (11 if up_right else -11):.1f}" y="{cy + 5:.1f}" '
                     f'text-anchor="{"start" if up_right else "end"}" fill="{TEAL}" font-size="13" font-weight="700">{w_up:.0f}%</text>')
        if diff >= 34:
            parts.append(f'<text x="{sx(w_dn) + (-11 if up_right else 11):.1f}" y="{cy + 5:.1f}" '
                         f'text-anchor="{"end" if up_right else "start"}" fill="{ORANGE}" font-size="13">{w_dn:.0f}%</text>')
    return ('<figure><figcaption>各回檔段落勝率拆解：大盤當日止跌收漲 vs 大盤當日仍在下跌（±20% 停利停損，最長 60 日）</figcaption>'
            f'<svg role="img" aria-label="2015股災與2026年8月在大盤下跌日搶進的勝率僅8%與22%，等大盤當日止跌收漲則升至79%與83%" viewBox="0 0 {W} {H}">'
            + "".join(parts) + '</svg><small>列出 9 筆以上且同時含兩類交易日的回檔段（2024/09 全數 26 筆皆為大盤止跌收漲日、勝率 80.8%）。'
            '游標移到圓點可看筆數與平均淨報酬。</small></figure>')


LABELS = ["結論", "原片說法", "破底翻與週線", "大盤總開關", "順勢季線", "最終雙引擎", "限制與重算"]


def render():
    body = MarkdownIt("commonmark", {"html": False}).enable("table").render(REPORT.read_text(encoding="utf-8-sig"))
    body = body.replace("<h2>檢驗一：破底翻與週線雙底能補齊買點嗎？</h2>",
                        "<h2>檢驗一：破底翻與週線雙底能補齊買點嗎？</h2>" + chart_patterns())
    body = body.replace("<h2>檢驗二：大盤總開關能否擋掉空頭延續段？</h2>",
                        "<h2>檢驗二：大盤總開關能否擋掉空頭延續段？</h2>" + chart_episodes())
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
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥的大盤開關與破底翻：最後兩塊拼圖與收斂規則</title>'
        f"<style>{style}</style><nav>{nav}</nav><main>{body}</main></html>", encoding="utf-8")


if __name__ == "__main__":
    render()
