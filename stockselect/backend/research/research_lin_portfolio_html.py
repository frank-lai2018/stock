"""第七輪研究報告（帳戶層級模擬）離線閱讀版：圖由本機 CSV 直接畫成 SVG，附十字線提示與深色模式。"""
import csv
import json
import math
from datetime import date
from pathlib import Path

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1] / "research"
DATA = ROOT / "lin_portfolio"
REPORT = ROOT / "lin_portfolio_20261220.md"
# 類別色依固定順序取前四格（已驗證的預設色票）；文字一律用文字色，不用系列色
SERIES = [("rank_p50", "雙引擎帳戶", "--s1"), ("e2_only_p50", "只用引擎二", "--s2"),
          ("etf0050", "0050（含息）", "--s3"), ("eq_tech", "等權科技指數", "--s4")]
W, H, LEFT, RIGHT, TOP, BOTTOM = 900, 330, 52, 150, 18, 30


def rows(name):
    with (DATA / name).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def nice_ticks(lo, hi):
    cands = [0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12, 16]
    return [t for t in cands if lo <= t <= hi]


def equity_panel(pid, title, data):
    pts = data[::5] + ([data[-1]] if (len(data) - 1) % 5 else [])
    days = [date.fromisoformat(r["day"]) for r in pts]
    d0, d1 = days[0].toordinal(), days[-1].toordinal()
    vals = [float(r[k]) for r in pts for k in ("rank_p05", "rank_p95", "e2_only_p50", "etf0050", "eq_tech")]
    lo, hi = math.log(min(vals) * 0.95), math.log(max(vals) * 1.05)
    sx = lambda d: LEFT + (d.toordinal() - d0) * (W - LEFT - RIGHT) / (d1 - d0)
    sy = lambda v: TOP + (hi - math.log(v)) * (H - TOP - BOTTOM) / (hi - lo)
    xs = [round(sx(d), 1) for d in days]
    parts = []
    for t in nice_ticks(math.exp(lo), math.exp(hi)):
        y = sy(t)
        parts.append(f'<path class="grid" d="M{LEFT} {y:.1f}H{W - RIGHT}"/>'
                     f'<text class="tick" x="{LEFT - 8}" y="{y + 4:.1f}" text-anchor="end">{t:g}×</text>')
    for yr in range(days[0].year + 1, days[-1].year + 1):
        x = sx(date(yr, 1, 1))
        parts.append(f'<path class="grid" d="M{x:.1f} {TOP}V{H - BOTTOM}"/>'
                     f'<text class="tick" x="{x:.1f}" y="{H - 10}" text-anchor="middle">{yr}</text>')
    band_top = " ".join(f"{x},{sy(float(r['rank_p95'])):.1f}" for x, r in zip(xs, pts))
    band_bot = " ".join(f"{x},{sy(float(r['rank_p05'])):.1f}" for x, r in reversed(list(zip(xs, pts))))
    parts.append(f'<polygon class="band" points="{band_top} {band_bot}"/>')
    ends = []
    for key, name, var in reversed(SERIES):          # 主策略最後畫，疊在最上層
        line = " ".join(f"{x},{sy(float(r[key])):.1f}" for x, r in zip(xs, pts))
        parts.append(f'<polyline fill="none" stroke="var({var})" stroke-width="2" stroke-linejoin="round" points="{line}"/>')
        ends.append([sy(float(pts[-1][key])), name, float(pts[-1][key]), var])
    ends.sort()
    for k in range(1, len(ends)):                    # 直接標籤上下錯開，避免重疊
        ends[k][0] = max(ends[k][0], ends[k - 1][0] + 17)
    for y, name, v, var in ends:
        parts.append(f'<circle cx="{W - RIGHT + 8}" cy="{y - 4:.1f}" r="4" fill="var({var})"/>'
                     f'<text class="lbl" x="{W - RIGHT + 16}" y="{y:.1f}">{name} {v:.2f}×</text>')
    parts.append(f'<path class="cross" d="M0 {TOP}V{H - BOTTOM}" visibility="hidden"/>')
    payload = dict(x=xs, day=[r["day"] for r in pts],
                   s={name: [round(float(r[key]), 3) for r in pts] for key, name, _ in SERIES},
                   band=[[round(float(r["rank_p05"]), 3), round(float(r["rank_p95"]), 3)] for r in pts])
    label = (f"{title}：雙引擎帳戶期末 {float(data[-1]['rank_p50']):.2f} 倍，只用引擎二 {float(data[-1]['e2_only_p50']):.2f} 倍，"
             f"0050 {float(data[-1]['etf0050']):.2f} 倍，等權科技指數 {float(data[-1]['eq_tech']):.2f} 倍")
    return (f'<div class="panel"><div class="ptitle">{title}</div>'
            f'<svg id="{pid}" class="eq" role="img" aria-label="{label}" viewBox="0 0 {W} {H}">{"".join(parts)}</svg>'
            f'<div class="tip" hidden></div></div>'
            f'<script>window.__eq=window.__eq||{{}};window.__eq["{pid}"]={json.dumps(payload, ensure_ascii=False)};</script>')


def chart_equity():
    data = rows("portfolio_curve.csv")
    legend = "".join(f'<span><i style="background:var({v})"></i>{n}</span>' for _, n, v in SERIES)
    legend += '<span><i class="bandkey"></i>雙引擎 200 組亂數種子的 5%～95% 區間</span>'
    panels = [equity_panel("eq_a", "2012–2016 帳戶", [r for r in data if r["account"] == "2012-16"]),
              equity_panel("eq_b", "2017–2026 帳戶（至 12/18）", [r for r in data if r["account"] == "2017-26"])]
    return ('<figure><figcaption>帳戶淨值（起始 = 1，對數刻度）：10 檔上限、研究排序，與 0050、等權科技指數比較</figcaption>'
            f'<div class="legend">{legend}</div>{"".join(panels)}'
            '<small>帳戶已扣滑價與稅費；0050 為含息還原價、等權科技指數為研究股票池每日等權（未扣成本）。'
            '游標移到圖上可看各日數值。2012–2016 雙引擎明顯領先；2017 年後被只用引擎二與 0050 甩開。</small></figure>')


def chart_wave():
    wave = rows("portfolio_e1_wave.csv")
    acc_title = {"2012-16": "2012–2016", "2017-26": "2017–2026"}
    third = {"early": "回檔中最早 1/3", "mid": "中段 1/3", "late": "最晚 1/3"}
    PW, PH, L, top, bh = 440, 190, 118, 34, 34
    lo, hi, plot_w = -2, 12, 190                     # 長條區只占左側，右側留給數值與「帳戶選中」欄
    panels = []
    for acc in ("2012-16", "2017-26"):
        rs = [r for r in wave if r["account"] == acc]
        sx = lambda v: L + (v - lo) * plot_w / (hi - lo)
        z = sx(0)
        parts = [f'<text class="ptitle" x="{L}" y="18">{acc_title[acc]}</text>',
                 f'<text class="tick" x="{PW - 8}" y="18" text-anchor="end">帳戶選中</text>']
        for t in (0, 5, 10):
            parts.append(f'<path class="{"zero" if t == 0 else "grid"}" d="M{sx(t):.1f} {top - 6}V{top + 3 * (bh + 12) - 6}"/>'
                         f'<text class="tick" x="{sx(t):.1f}" y="{PH - 4}" text-anchor="middle">{t:+d}%</text>'.replace("+0%", "0%"))
        for k, r in enumerate(rs):
            m, take, win, cnt = float(r["mean"]), float(r["taken_rate"]), float(r["win"]), int(r["n"])
            y = top + k * (bh + 12)
            x0, x1 = (z, sx(m)) if m >= 0 else (sx(m), z)
            wbar = max(x1 - x0, 1)
            # 4px 圓角只在資料端：用 path 畫，基線端維持直角
            if m >= 0:
                d = f"M{x0:.1f} {y}H{x1 - 4:.1f}Q{x1:.1f} {y} {x1:.1f} {y + 4}V{y + bh - 4}Q{x1:.1f} {y + bh} {x1 - 4:.1f} {y + bh}H{x0:.1f}Z"
            else:
                d = f"M{x1:.1f} {y}H{x0 + 4:.1f}Q{x0:.1f} {y} {x0:.1f} {y + 4}V{y + bh - 4}Q{x0:.1f} {y + bh} {x0 + 4:.1f} {y + bh}H{x1:.1f}Z"
            if wbar < 8:
                d = f"M{x0:.1f} {y}H{x1:.1f}V{y + bh}H{x0:.1f}Z"
            parts.append(f'<path class="bar" d="{d}"><title>{acc_title[acc]} {third[r["third"]]}：{cnt} 筆，勝率 {win:.1f}%，'
                         f'平均每筆 {m:+.1f}%，帳戶實際選中 {take:.0f}%</title></path>')
            parts.append(f'<text class="lbl" x="{L - 10}" y="{y + bh / 2 + 5:.1f}" text-anchor="end">{third[r["third"]]}</text>')
            parts.append(f'<text class="val" x="{max(x1, z) + 8:.1f}" y="{y + bh / 2 + 5:.1f}">{m:+.1f}%</text>'
                         f'<text class="val" x="{PW - 8}" y="{y + bh / 2 + 5:.1f}" text-anchor="end">{take:.0f}%</text>')
        panels.append(f'<svg role="img" aria-label="{acc_title[acc]} 引擎一訊號依回檔先後的平均報酬與帳戶選中比例" '
                      f'viewBox="0 0 {PW} {PH}">{"".join(parts)}</svg>')
    return ('<figure><figcaption>引擎一為何在帳戶裡失靈：每段回檔中訊號出現的先後、平均每筆淨報酬與「帳戶實際選中」比例（10 檔、研究排序）</figcaption>'
            f'<div class="pair">{"".join(panels)}</div>'
            '<small>先後是用整段回檔事後切分，只用來解釋現象，不能直接當進場規則。2017 年後最早 1/3 的訊號平均虧損，'
            '卻有近八成被帳戶買進；報酬最好的中、後段訊號只有兩到四成買得到。</small></figure>')


SCRIPT = """
document.querySelectorAll('svg.eq').forEach(svg => {
  const d = window.__eq[svg.id], tip = svg.parentNode.querySelector('.tip'), cross = svg.querySelector('.cross');
  const names = Object.keys(d.s), vars = ['--s1','--s2','--s3','--s4'];
  function move(ev) {
    const p = svg.createSVGPoint(); p.x = ev.clientX; p.y = ev.clientY;
    const x = p.matrixTransform(svg.getScreenCTM().inverse()).x;
    let lo = 0, hi = d.x.length - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (d.x[m] < x) lo = m; else hi = m; }
    const i = Math.abs(d.x[lo] - x) < Math.abs(d.x[hi] - x) ? lo : hi;
    cross.setAttribute('d', `M${d.x[i]} 18V300`); cross.setAttribute('visibility', 'visible');
    tip.innerHTML = `<b>${d.day[i]}</b>` + names.map((n, k) =>
      `<div><i style="background:var(${vars[k]})"></i>${n}<span>${d.s[n][i].toFixed(2)}×</span></div>`).join('') +
      `<div class="muted">雙引擎 5%～95%：${d.band[i][0].toFixed(2)}～${d.band[i][1].toFixed(2)}×</div>`;
    tip.hidden = false;
    const r = svg.getBoundingClientRect(), left = ev.clientX - r.left;
    tip.style.left = (left > r.width * 0.6 ? left - tip.offsetWidth - 14 : left + 14) + 'px';
    tip.style.top = '28px';
  }
  svg.addEventListener('mousemove', move);
  svg.addEventListener('mouseleave', () => { tip.hidden = true; cross.setAttribute('visibility', 'hidden'); });
});
"""

STYLE = """
:root{color-scheme:light;--bg:#fafaf7;--surface:#ffffff;--ink:#192f36;--muted:#5b6b6e;--grid:#e3e8e6;--rule:#1c5757;
  --s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#f2a600;--accent:#0c5753;--th:#deece9;--code:#e6efed;--line:#d6e3df}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#131516;--surface:#191919;--ink:#efefef;--muted:#9c9c9c;
  --grid:#2c3133;--rule:#4f9a92;--s1:#338ced;--s2:#e76624;--s3:#00a888;--s4:#d28e05;--accent:#7cc7bd;--th:#20302e;--code:#1f2627;--line:#2f3a39}}
*{box-sizing:border-box}html{scroll-padding-top:72px}
body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.85 system-ui,"Microsoft JhengHei",sans-serif}
main{max-width:1010px;margin:auto;padding:20px 4% 90px}
nav{display:flex;position:sticky;top:0;background:#143b41;gap:22px;justify-content:safe center;overflow:auto;padding:12px 18px;white-space:nowrap;z-index:2}
nav a{font-size:15px;color:#fbfffa;text-decoration:none}a{color:var(--accent);text-underline-offset:4px}
h1{font-size:clamp(27px,4vw,40px);line-height:1.4}h1+p,small{color:var(--muted);font-size:14px}
h2{font-size:25px;border-top:2px solid var(--rule);padding-top:24px;margin-top:52px;line-height:1.5}
h3{margin-top:30px;font-size:20px}strong,h3{color:var(--accent)}
figure{margin:15px 0;padding:20px;background:var(--surface);border:1px solid var(--line);border-radius:9px}
figcaption{font-weight:700}svg{width:100%;font-size:14px;display:block}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;margin:10px 0 4px;font-size:14px}
.legend i,.tip i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.legend .bandkey{background:var(--s1);opacity:.18}
.panel{position:relative;margin-top:10px}.ptitle{font-weight:700;font-size:15px;fill:var(--ink)}
.grid{stroke:var(--grid);stroke-width:1}.zero{stroke:var(--muted);stroke-width:1;stroke-dasharray:4 4}
.tick{fill:var(--muted);font-size:12px}.lbl{fill:var(--ink);font-size:13px}.val{fill:var(--ink);font-size:13px}
.band{fill:var(--s1);opacity:.16}.cross{stroke:var(--muted);stroke-width:1}
.bar{fill:var(--s1)}.bar:hover{opacity:.8}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.tip{position:absolute;pointer-events:none;background:var(--surface);color:var(--ink);border:1px solid var(--line);border-radius:6px;
  padding:8px 10px;font-size:13px;line-height:1.6;box-shadow:0 2px 10px rgba(0,0,0,.12);min-width:190px}
.tip div{display:flex;align-items:center}.tip span{margin-left:auto;padding-left:14px;font-variant-numeric:tabular-nums}.tip .muted{color:var(--muted)}
table{width:100%;border-collapse:collapse;background:var(--surface);font-size:15px;line-height:1.65;min-width:665px}
th{background:var(--th);white-space:nowrap;text-align:left}td,th{padding:9px 11px;border-bottom:1px solid var(--line);vertical-align:top}
td{font-variant-numeric:tabular-nums}.wide,pre{overflow:auto;margin:22px 0}pre{padding:20px;background:var(--code);font-size:14px}
li{margin:.5em 0}code{overflow-wrap:anywhere}
@media(max-width:700px){body{font-size:16px}figure{padding:8px;overflow:auto}svg.eq{min-width:640px}.pair{grid-template-columns:1fr}}
@media print{nav{display:none}body{background:white;font-size:11pt}figure,tr{break-inside:avoid}.wide{overflow:visible}table{font-size:9pt;min-width:0}}
"""

LABELS = ["結論", "帳戶設定", "帳戶結果", "引擎一", "敏感度", "逐年", "對研究規則的修正", "限制與重算"]
CHART_AFTER = {"<h2>帳戶結果</h2>": chart_equity, "<h2>引擎一為什麼在帳戶裡失靈</h2>": chart_wave}


def render():
    body = MarkdownIt("commonmark", {"html": False}).enable("table").render(REPORT.read_text(encoding="utf-8-sig"))
    for head, fn in CHART_AFTER.items():
        assert head in body, head
        body = body.replace(head, head + fn())
    assert body.count("<h2>") == len(LABELS), body.count("<h2>")
    for i in range(len(LABELS)):
        body = body.replace("<h2>", f'<h2 id="p{i}">', 1)
    nav = "".join(f'<a href="#p{i}">{s}</a>' for i, s in enumerate(LABELS))
    body = body.replace("<table>", '<div class="wide"><table>').replace("</table>", "</table></div>")
    REPORT.with_suffix(".html").write_text(
        '<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥雙引擎規則的帳戶層級模擬</title>'
        f"<style>{STYLE}</style><nav>{nav}</nav><main>{body}</main><script>{SCRIPT}</script></html>", encoding="utf-8")


if __name__ == "__main__":
    render()
