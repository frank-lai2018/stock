"""Optional offline reader for the Lin study. Requires markdown-it-py."""
import csv
from pathlib import Path
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1] / 'research'
REPORT = ROOT/'lin_barek_20261220.md'


def chart():
    with (ROOT/'lin_barek_twse.csv').open(encoding='utf-8-sig') as f:
        values = [(d['day'][5:].replace('-','/'),float(d['close'])) for d in csv.DictReader(f)][-10:]
    y = lambda price: 50 + (40000-price)*.055
    points = [(70+i*83,y(price)) for i,(_,price) in enumerate(values)]
    ref = y(39384.85)
    lines = [f'<path stroke="#e0e5e4" d="M40 {y(k)} H855"/>' for k in [36000,37000,38000,39000]]
    lines.append(f'<path stroke="#b15330" stroke-width="2" stroke-dasharray="7 4" d="M40 {ref} H855"/>')
    lines.append('<text x="50" y="69" fill="#a74a26">7/29 低點　39,384.85</text>')
    x,close = points[3]
    high = y(39600.83)
    lines.append(f'<path stroke="#b15330" stroke-width="2" d="M{x} {close} V{high} h10"/>')
    lines.append(f'<text x="{x+16}" y="{high+4}" fill="#a74a26">12/10 盤中高點　39,600.83</text>')
    coords = ' '.join(f'{x},{v}' for x,v in points)
    lines.append(f'<polyline points="{coords}" fill="none" stroke="#14655f" stroke-width="3"/>')
    for i, ((day,p),(x,v)) in enumerate(zip(values,points)):
        dy = 25 if i in {0,2,3,4,6} else -13
        lines.append(f'<g><title>{day} 收盤 {p:,.2f}</title><circle cx="{x}" cy="{v}" r="5" fill="#14655f"/>'
                     f'<text text-anchor="middle" x="{x}" y="{v+dy}">{p:,.0f}</text>'
                     f'<text text-anchor="middle" x="{x}" y="330" fill="#536874">{day}</text></g>')
    return ('<figure><figcaption>加權指數　｜　12 月 7 至 18 日收盤點位</figcaption>'
            '<svg role="img" aria-label="12 月 10 日盤中越過舊低點，收盤仍在下方，至 18 日仍未收復" viewBox="0 0 890 355">'
            + ''.join(lines) + '</svg><small>綠線連接各日收盤，橘色直線標出 12 月 10 日最高點。單位為點。</small></figure>')


def render():
    body = MarkdownIt('commonmark',{'html':False}).enable('table').render(REPORT.read_text(encoding='utf-8-sig'))
    body = body.replace('<h2>一次可以逐格驗證的判斷</h2>', '<h2>一次可以逐格驗證的判斷</h2>'+chart())
    labels = ['頸線實例','直播索引','買進前一日','裸 K 回測','週線對照','驗證方式','重算']
    assert body.count('<h2>') == len(labels)
    for i in range(len(labels)):
        body = body.replace('<h2>', f'<h2 id="p{i}">',1)
    nav = ''.join(f'<a href="#p{i}">{s}</a>' for i,s in enumerate(labels))
    body = body.replace('<table>', '<div class="wide"><table>').replace('</table>', '</table></div>')
    style = """
    *{box-sizing:border-box}html{scroll-padding-top:72px}body{margin:0;background:#fafaf7;color:#192f36;font:17px/1.85 system-ui,"Microsoft JhengHei",sans-serif}
    main{max-width:1010px;margin:auto;padding:20px 4% 90px}nav{display:flex;position:sticky;top:0;background:#143b41;gap:24px;justify-content:safe center;overflow:auto;padding:12px 18px;white-space:nowrap}
    nav a{font-size:15px;color:#fbfffa;text-decoration:none}a{color:#096660;text-underline-offset:4px}a:hover{text-decoration:underline}
    h1{font-size:clamp(27px,4vw,40px);line-height:1.4;letter-spacing:.01em}h1+p,small{color:#526568;font-size:14px}h2{font-size:25px;border-top:2px solid #1c5757;padding-top:24px;margin-top:52px;line-height:1.5}
    h3{margin-top:30px;font-size:20px}strong,h3{color:#0c5753}figure{margin:15px 0;padding:20px;background:white;border:1px solid #d6e3df;border-radius:9px}
    figcaption{font-weight:700}svg{width:100%;font-size:16px}table{width:100%;border-collapse:collapse;background:white;font-size:15px;line-height:1.65;min-width:665px}
    th{background:#deece9;color:#0f4747;white-space:nowrap;text-align:left}td,th{padding:11px 12px;border-bottom:1px solid #dce4e0;vertical-align:top}
    td:first-child{min-width:115px}tr:hover{background:#f0f6f3}.wide,pre{overflow:auto;margin:22px 0}pre{padding:20px;background:#e6efed;font-size:14px}
    li{margin:.5em 0}code{overflow-wrap:anywhere}@media(max-width:650px){body{font-size:16px}figure{padding:8px;overflow:auto}svg{min-width:650px}}
    @media print{nav{display:none}body{background:white;font-size:11pt}h2,h3{break-after:avoid}figure,tr{break-inside:avoid}.wide{overflow:visible}table{font-size:9pt;min-width:0}td,th{padding:4px}}
    """
    REPORT.with_suffix('.html').write_text(f'<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥的裸 K 與選股邏輯</title>'
        f'<style>{style}</style><nav>{nav}</nav><main>{body}</main></html>', encoding='utf-8')


if __name__ == '__main__':
    render()
