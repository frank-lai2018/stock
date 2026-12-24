"""Round 38 standalone report. Every figure comes from the saved tables."""
import json
import numpy as np
import pandas as pd
from research_lin_round21_html import MD,STYLE,table
from research_lin_round36_html import zero
import research_lin_round38 as s

REPORT = s.OUT.parent/"lin_round38_20261223"
NAMED,PEER,CONTEXT,INK,SOFT = "#c8792b","#2a78d6","#6f8583","#163c43","#536969"
HALF = {"2025-下":"2025 下半年","2026-上":"2026 上半年","2026-下":"2026 下半年"}
pct = lambda v,n=2: f"{zero(v,n)}%"
span = lambda q: f"{zero(q.low)} 至 {zero(q.high)}"


def lines(x, series, ticks, levels, unit, label, digits, mark=None):
    """Line chart: every series is named at its right end, and a reading follows the pointer."""
    left,right,top,bottom = 62,700,26,318
    lo,hi = levels[0],levels[-1]
    ax = lambda i: left+(right-left)*i/(len(x)-1)
    ay = lambda v: bottom-(bottom-top)*(v-lo)/(hi-lo)
    parts = [f'<path d="M{left} {ay(v):.1f}H{right}" stroke="#e3ebe8"/><text x="{left-10}" y="{ay(v)+5:.1f}" text-anchor="end" fill="{SOFT}" font-size="13">{v:g}{unit}</text>' for v in levels]
    parts += [f'<text x="{ax(i):.1f}" y="{bottom+24}" text-anchor="middle" fill="{SOFT}" font-size="13">{t}</text>' for i,t in ticks]
    if mark:
        i,t = mark
        parts.append(f'<path d="M{ax(i):.1f} {top}V{bottom}" stroke="{INK}" stroke-dasharray="4 4"/><text x="{ax(i)-8:.1f}" y="{top+10}" text-anchor="end" font-size="14">{t}</text>')
    ends = sorted(((ay(v[-1]),n,c,v) for n,c,v in series),key=lambda q: q[0])
    spot = []
    for y,*_ in ends:
        spot.append(max(y,spot[-1]+20) if spot else y)
    for (y,n,c,v),at in zip(ends,spot):
        d = "M"+"L".join(f"{ax(i):.1f} {ay(q):.1f}" for i,q in enumerate(v))
        parts.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="2" stroke-linejoin="round"/><circle cx="{right}" cy="{y:.1f}" r="4" fill="{c}"/>'
                     f'<text x="{right+12}" y="{at+5:.1f}" font-size="14"><tspan fill="{c}">■</tspan> {n} {v[-1]:.{digits}f}{unit}</text>')
    data = dict(left=left,right=right,x=list(x),unit=unit,series=[dict(name=n,color=c,v=[round(float(q),3) for q in v]) for n,c,v in series])
    return (f'<figure class="line"><div class="scroll"><div class="plot"><svg viewBox="0 0 860 350" role="img" aria-label="{label}">{"".join(parts)}'
            f'<path class="rule" d="M0 {top}V{bottom}" stroke="{INK}" visibility="hidden"/><rect x="{left}" y="{top}" width="{right-left}" height="{bottom-top}" fill="transparent"/></svg>'
            f'<div class="tip" hidden></div></div></div><script type="application/json">{json.dumps(data,ensure_ascii=False)}</script></figure>')


SCRIPT = """<script>
document.querySelectorAll('figure.line').forEach(f=>{
  const d=JSON.parse(f.querySelector('script').textContent),svg=f.querySelector('svg'),rule=f.querySelector('.rule'),tip=f.querySelector('.tip'),n=d.x.length;
  svg.addEventListener('pointermove',e=>{
    const q=new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse());
    const i=Math.max(0,Math.min(n-1,Math.round((q.x-d.left)/(d.right-d.left)*(n-1)))),x=d.left+(d.right-d.left)*i/(n-1);
    rule.setAttribute('transform',`translate(${x} 0)`);rule.setAttribute('visibility','visible');
    tip.replaceChildren(Object.assign(document.createElement('strong'),{textContent:d.x[i]}));
    d.series.forEach(s=>{const r=document.createElement('div'),k=document.createElement('i');k.style.background=s.color;r.append(k,`${s.name} ${s.v[i].toFixed(2)}${d.unit}`);tip.append(r)});
    tip.hidden=false;tip.style.left=100*x/860+'%';tip.style.transform=i>n/2?'translateX(calc(-100% - 12px))':'translateX(12px)';
  });
  svg.addEventListener('pointerleave',()=>{tip.hidden=true;rule.setAttribute('visibility','hidden')});
});
</script>"""
CSS = """figure{margin:20px 0}.plot{position:relative;min-width:640px}svg{font:15px system-ui,"Microsoft JhengHei",sans-serif;fill:#1b4042;min-width:640px;width:100%;display:block}
.tip{position:absolute;top:34px;pointer-events:none;background:white;border:1px solid #bccfcc;border-radius:5px;padding:8px 12px;font-size:14px;line-height:1.6;white-space:nowrap;box-shadow:0 2px 8px #163c4322}
.tip strong{color:#163c43}.tip i{display:inline-block;width:10px;height:10px;margin-right:6px}strong{font-weight:700}"""


def around(p):
    at = {d:i for i,d in enumerate(p.day)}
    names = ["點名當天收盤" if d==0 else f"點名{'前' if d<0 else '後'} {abs(d)} 個交易日" for d in p.day]
    return lines(names,[("點名股",NAMED,p.named.tolist()),("同類股",PEER,p.peer.tolist()),("0050",CONTEXT,p.etf.tolist())],
                 [(at[d],"點名" if d==0 else f"{d:+d} 日") for d in (-20,-10,0,10,20,30,40,50,60)],[70,80,90,100,110,120,130],"",
                 "點名前 20 日到後 60 日的平均股價，隔天開盤買進價為 100",1,(at[0],"點名當天"))


def money(f):
    day = pd.to_datetime(f.day)
    ticks = [(int(np.flatnonzero(day>=pd.Timestamp(q))[0]),q[:7].replace("-","/")) for q in ("2025-04-01","2025-07-01","2025-10-01","2026-01-01","2026-04-01","2026-07-01","2026-10-01")]
    return lines([str(d.date()) for d in day],[("照標題換股",NAMED,f.titles.tolist()),("不算成本",PEER,f.free.tolist()),("0050",CONTEXT,f.etf.tolist())],
                 ticks,[0,.5,1,1.5,2,2.5,3]," 倍","每場照標題換股與 0050 的資產變化，起點為 1 倍",2)


def ranges(h):
    left,right,lo,hi = 150,640,-8.,14.
    at = lambda v: left+(right-left)*(v-lo)/(hi-lo)
    parts = [f'<path d="M{at(v):.1f} 14V{44*len(h)+20}" stroke="{"#8fa9a4" if v==0 else "#e3ebe8"}"/><text x="{at(v):.1f}" y="{44*len(h)+40}" text-anchor="middle" fill="{SOFT}" font-size="13">{f"{v:+d}" if v else "0"}</text>' for v in (-8,-4,0,4,8,12)]
    for n,q in enumerate(h.itertuples()):
        y = 36+44*n
        parts.append(f'<g><title>抱 {q.days} 日：平均差距 {q.gap:+.2f} 點，95% 範圍 {q.low:+.2f} 至 {q.high:+.2f}</title><text x="8" y="{y+5}" font-weight="{700 if q.days==s.HOLD else 400}">抱 {q.days} 個交易日</text>'
                     f'<rect x="{at(q.low):.1f}" y="{y-8}" width="{at(q.high)-at(q.low):.1f}" height="16" rx="4" fill="{NAMED}" fill-opacity=".28"/><circle cx="{at(q.gap):.1f}" cy="{y}" r="7" fill="{NAMED}"/>'
                     f'<text x="{right+16}" y="{y+5}" font-weight="{700 if q.days==s.HOLD else 400}">{zero(q.gap)} 點</text></g>')
    return f'<figure><div class="scroll"><svg viewBox="0 0 760 {44*len(h)+50}" role="img" aria-label="各種持有天數下，點名股比同類股多賺的平均與 95% 範圍">{"".join(parts)}</svg></div></figure>'


def alike(b):
    b = b.set_index("trait")
    show = dict(r1=("當天漲幅",lambda v: pct(100*v,1)),hot=("當天漲 9% 以上的比例",lambda v: f"{100*v:.0f}%"),r20=("前 20 日漲幅",lambda v: pct(100*v,1)),
                high=("正在 60 日最高收盤的比例",lambda v: f"{100*v:.0f}%"),vol60=("每日波動",lambda v: f"{100*v:.1f}%"),amt20=("平均日成交金額",lambda v: f"{v/1e8:.1f} 億"))
    return table(["點名當天","點名股","同類股","市場平均"],[[n,f(b.named[k]),f(b.peers[k]),f(b.market[k])] for k,(n,f) in show.items()])


def gates(v):
    unit = {1:" 點",2:"%",3:" 點",4:" 點",5:" 點"}
    return table(["檢驗","門檻","結果","過關"],[[q.test,q.need,(f"{q.value:.1f}" if q.no==2 else zero(q.value))+unit[q.no],"✓" if q.passed else "✗"] for q in v.itertuples()])


def holding(h):
    return table(["持有天數","次數","點名股","同類股","0050","相差","95% 範圍","贏過同類股"],
                 [[f"{q.days} 日",q.events,pct(q.named),pct(q.peer),pct(q.etf),zero(q.gap),span(q),f"{q.beat:.0f}%"] for q in h.itertuples()])


def split(t):
    return table(["抱 20 日","次數","點名股","同類股","相差","95% 範圍"],
                 [[HALF.get(q.name,q.name),q.events,pct(q.named),pct(q.peer),zero(q.gap),span(q)] for q in t.itertuples()])


def render():
    h,v,b,t,w,p,f,a,r,e = (s.read(n) for n in ("horizons","verdict","balance","splits","ways","paths","follow","accounts","replay","events"))
    main,gate,trait,path = h.set_index("days").loc[s.HOLD],v.set_index("no"),b.set_index("trait"),p.set_index("day")
    account = a.set_index(["since","who"])
    whole,late = account.loc["全部"],account.loc["2025/07 起"]
    streak = r[r["sample"].str.contains("295")].set_index("gone")
    first = r[r["sample"].str.contains("重現")].set_index("gone")
    x = e[e[f"gap_{s.HOLD}"].notna()]
    lead = s.interval(x[f"net_{s.HOLD}"]-x[f"etf_{s.HOLD}"],x.day.str[:7])
    years = (pd.Timestamp(x.day.max())-pd.Timestamp(x.day.min())).days/365.25*(2.8*main.se/main.gap)**2
    ready = (e.status=="ok").sum()
    assert (h.low<0).all() and (h.high>0).all() and (t.low<0).all() and (t.high>0).all() and (w.low<0).all() and (w.high>0).all()
    assert list(v.passed)==[False]*4+[True] and lead[2]<0<lead[3]

    start = f"""# 第三十八輪｜跟著強哥標題買，沒有比買同類股好

2026 年 12 月 23 日・直播標題 295 場（2025/03/31 至 2026/12/17）・行情到 2026/12/23・研究用，不是投資建議

**看不出強哥標題點名的股票有比較好。這條線索不列入前瞻觀察，正式策略不變。**

他點名後，隔天開盤買、抱 20 個交易日，平均漲 {main.named:.2f}%。但同一天漲得一樣多、沒被點名的股票也漲 {main.peer:.2f}%。相差 {main.gap:.2f} 點，95% 範圍是 {zero(main.low)} 至 {zero(main.high)} 點，可能只是運氣。五項事前門檻只過一項。

- **他點名時，股票多半已經漲完一段。** {100*trait.named.hot:.0f}% 在點名當天漲 9% 以上，前 20 日漲幅中位數是 {100*trait.named.r20:.0f}%，{100*trait.named.high:.0f}% 正在 60 日最高收盤。
- **超過一半輸給同類股。** 只有 {main.beat:.0f}% 的點名勝過同類股。平均是正的，靠的是少數大漲股；拿掉貢獻最大的五檔，差距變成 {zero(gate.value[4])} 點。
- **每場都照標題換股會大輸 0050。** 從 2025/04/01 起賠 {-whole.total['titles']:.2f}%，同期 0050 賺 {whole.total['0050']:.2f}%。不算交易成本也只賺 {whole.total['free']:.2f}%。

## 一、怎麼比

前三十七輪驗的是他說的規則，這輪直接驗他點名的股票。

- **點名**：股票出現在標題，而且之前 20 場都沒有。前 20 場當暖身，所以從 2025/07/08 算起，共 {len(e)} 次，{ready} 次可用。
- **同類股**：每次找 5 檔當天最像、最近 20 場沒被點名的股票。電子股只跟電子股比，漲 9% 以上的只跟漲 9% 以上的比，再看當天漲幅、前 20 日漲幅、波動和成交金額。
- **買賣**：直播都在收盤後，所以隔天開盤買，20 個交易日後開盤賣。隔天整天鎖漲停買不到的不算。

{alike(b)}

除了兩項比例，其他都是中位數。規則和門檻在看報酬之前就寫定並先提交。

## 二、五項門檻只過一項

{gates(v)}

第 5 項只比平均，沒有考慮誤差。補算後，95% 範圍是 {zero(lead[2])} 至 {zero(lead[3])} 點，同樣可能只是運氣。

## 三、漲幅多半在點名前

"""
    second = f"""
圖中以隔天開盤的買進價為 100。點名股在前 20 日平均從 {path.named[-20]:.1f} 漲到 {path.named[0]:.1f}，買進後 20 日到 {path.named[20]:.1f}，同類股是 {path.peer[20]:.1f}，0050 是 {path.etf[20]:.1f}。這張圖只用抱滿 60 日的 {path.events[0]} 次，所以和其他表略有不同。

### 抱幾天都一樣

點名股比同類股多賺幾個百分點。圓點是平均，橫條是 95% 範圍，橫條跨過 0 就分不出是不是運氣。

"""
    third = f"""
{holding(h)}

相差的單位是百分點，三個報酬都還沒扣成本。每一種天數的範圍都包含 0。

## 四、拆開看，也沒有哪一種穩定比較好

{split(t)}

2026 年的兩個半年都沒有領先。看起來較好的「再次出現」和「當天沒漲這麼多」，範圍也都包含 0，而且是拆了好幾種才看到的，不能當成新規則。

## 五、每場照標題換股

每場直播後，隔天開盤把資金平均換成標題上的所有股票，抱到下一場。

"""
    fourth = f"""
{table(["起算日","做法","總報酬","年化","最大跌幅"],[[q.start.replace("-","/"),dict(titles="照標題換股",free="照標題換股，不算成本").get(q.who,"0050"),pct(q.total),pct(q.cagr),pct(q.mdd)] for q in a.itertuples()])}

換股太頻繁，{whole.streams['titles']} 場下來，最後的資產比不算成本少了約 {100*(1-(100+whole.total['titles'])/(100+whole.total['free'])):.0f}%。但不算成本仍然遠遠落後，所以問題不只是成本。

另外重跑第一份報告的規則：股票進標題就買，離開標題就賣。

{table(["離開幾場才賣","筆數","賺錢比例","每筆平均淨報酬","同期間 0050"],[[f"{n} 場",q.trades,f"{q.win:.1f}%",pct(q.net),pct(q.etf)] for n,q in streak.iterrows()])}

第一份報告只有 13 場，{first.trades[1]:.0f} 筆平均 {pct(first.net[1])}。這次用同樣 13 場算出一樣的數字，放大到 295 場後接近打平，仍然輸給 0050。

## 六、換做法，答案一樣

{table(["做法","次數","相差","95% 範圍"],[[q.way,q.events,zero(q.gap),span(q)] for q in w.itertuples()])}

「扣掉剩餘差異」是因為點名股的成交金額還是比同類股大，用迴歸把這類差異拿掉。「每日持股組合」改成每天比較兩邊的持股，避免點名時間重疊造成重複計算。

## 七、限制與下一步

1. **看不出來，不等於證明沒用。** 能排除的，只有每 20 日比同類股多賺 {main.high:.2f} 點以上的好處。
2. **等更多直播也很難有答案。** 要確認 {main.gap:.2f} 點的差距，照目前的點名速度大約要累積 {years:.0f} 年。
3. **標題點名不等於叫人買進。** 很多是在展示已經漲停的股票。會員實際收到的買賣時間，標題看不出來。（12/24 更正：原本寫「這份資料看不到」，其實節目畫面會秀出發給會員的扣訊單，第四十九輪整理。）
4. 標題可能事後修改，影片可能刪除。隨機抽 28 場核對，標題日期都和實際開播日相同，最早 14:04 開播。
5. 點名只涵蓋約一年半，而且多數時候是多頭。
6. 看完結果才補的有：不算成本的換股、從 2025/07 起算的換股、離開標題就賣和 0050 的比較、第 5 項的誤差範圍、需要累積幾年。都不影響過關與否。
7. **下一步：把「他說的」和「他做的」對一遍。** 他常說漲太多不要追，標題卻有一半以上在大漲當天才點名。拿點名股和同一天一樣大漲、卻沒被點名的股票比，看營收、籌碼、型態和題材哪一項不同，就能知道他真正在意什麼。

[事前設計](lin_round38/design.md) · [上一輪](lin_round37_20261223.md) · [逐次點名](lin_round38/events.csv) · [門檻](lin_round38/verdict.csv) · [持有天數](lin_round38/horizons.csv) · [拆開看](lin_round38/splits.csv) · [換做法](lin_round38/ways.csv) · [個股貢獻](lin_round38/share.csv)

[直播標題](lin_round38/titles.csv) · [相似程度](lin_round38/balance.csv) · [平均走勢](lin_round38/paths.csv) · [換股資產](lin_round38/follow.csv) · [換股成績](lin_round38/accounts.csv) · [進出標題](lin_round38/replay.csv) · [進出標題逐筆](lin_round38/replay_trades.csv)

於 backend 目錄重現，約十秒。行情快照在 `.local/lin_round38`，沒有放進版本庫；沒有快照時先加 `--fetch --env-file <.env 路徑>` 從資料庫唯讀匯出，還原價會隨之後的除權息略有不同。

    python -X utf8 research_lin_round38.py
    python -X utf8 research_lin_round38_html.py
    python -X utf8 -m unittest tests.test_research_lin_round38
"""
    REPORT.with_suffix(".md").write_text(start+second+third+fourth,encoding="utf8")
    body = MD.render(start)+around(p)+MD.render(second)+ranges(h)+MD.render(third)+money(f)+MD.render(fourth)
    body = body.replace("<table",'<div class="scroll"><table').replace("</table>","</table></div>")
    REPORT.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 38｜標題點名的股票</title><style>'
        +STYLE+CSS+"</style><body><main>"+body+"</main>"+SCRIPT+"</body></html>",encoding="utf8")


if __name__=="__main__":
    render()
