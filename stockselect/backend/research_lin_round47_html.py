"""Round 47. Generate Markdown and a self-contained comparison chart from the saved results."""
from research_lin_round21_html import MD, STYLE, table
import research_lin_round47 as q

REPORT = q.OUT.parent / "lin_round47_20261224"
NAMES = dict(ai="AI 名單", amount="成交金額前 150", rise="漲幅前 150", random="隨機名單", others="排除 AI 再抽",
             winners="事後贏家", tenth="抽到一成", quarter="抽到四分之一", half="抽到一半", all="全部電子股")
PERIODS = (q.FULL, *q.PERIODS)
MAIN = ("ai", "random", "amount", "rise", "others", "winners")
CSS = """
figure{margin:28px 0;background:#f4f8f7;padding:20px;border-radius:10px}
figcaption{font-weight:700;margin-bottom:10px}figure p{color:#466161;margin:8px 0;font-size:14px}
.bar{grid-template-columns:136px 1fr 62px;margin:6px 0}.bar span{background:linear-gradient(90deg,transparent calc(50% - 1px),#86a6a1 0,#86a6a1 calc(50% + 1px),transparent 0)}
.bar b{border-radius:2px}.bar span b.pos{background:#087568}.bar span b.neg{background:#b45729}
.scroll{margin:12px 0 26px}code{overflow-wrap:anywhere}a{text-underline-offset:3px}
@media(max-width:580px){main{padding:20px 4% 60px}figure{padding:12px 8px}.bar{grid-template-columns:102px 1fr 48px;font-size:13px;gap:5px}label{font-size:13px;padding:6px}td,th{padding:7px}}
@media print{figure{break-inside:avoid}figure section{display:none!important}figure section:first-of-type{display:block!important}figcaption:after{content:"（2017–26）"}}
"""


def point(x):
    return f"{x:+.2f}".replace("-", "−")


def period(s):
    return s.replace("-", "–")


def chart(data):
    tabs, panels, css = [], [], ""
    for i, seg in enumerate(PERIODS):
        tabs.append(f'<input type="radio" id="p{i}" name="period" {"checked" if not i else ""}><label for="p{i}">{period(seg)}</label>')
        css += f"#p{i}:checked~#s{i}{{display:block}}"
        bars = []
        for k in MAIN:
            v = data.loc[(k, seg), "more"]
            size = abs(v) * 7
            assert size < 50
            left = 50 - size if v < 0 else 50
            bars.append(f'<div class="bar">{NAMES[k]}<span><b class="{"pos" if v >= 0 else "neg"}" style="left:{left:.2f}%;width:{size:.2f}%"></b></span><strong>{point(v)}</strong></div>')
        panels.append(f'<section id="s{i}">{"".join(bars)}</section>')
    return css, ('<figure><figcaption>換成頸線後，年化報酬差幾個百分點？</figcaption>' + "".join(tabs) +
                 '<p>中線為零，向左代表季線較好，向右代表頸線較好。各期刻度相同。</p>' + "".join(panels) + '</figure>')


def render():
    s = q.read("summary").set_index(["kind", "segment"])
    g = q.read("groups")
    p = q.read("priority").set_index(["orders", "priority"])
    alt = q.read("rise_120_changes").set_index("segment")
    gate = q.read("verdict")
    assert len(gate) == 4 and not gate.passed.any()
    full = s.xs(q.FULL, level="segment")
    r = s.loc["random"]
    base = full.loc["random"]
    ai = full.loc["ai"]
    assert abs(p.loc[(100, False), "more"] - ai.more) < 1e-7
    wins = round(base.lists * base.better / 100)
    beaten = round(base.lists * base.ai_beats / 100)
    start = f"""# 第四十七輪｜換一份選股名單，等破頸線再賣還有優勢嗎？

2026 年 12 月 24 日 · 台灣電子股 · 資料截至 2026 年 12 月 18 日 · 十檔持倉上限，已扣成本 · 歷史模擬

**正式策略維持季線出場。** 上一輪，強哥的頸線賣法在正式策略上多賺了 {p.loc[(1000, True), "more"]:.2f} 個百分點（年化）。這輪把買進順序打散，換不同名單再試，四項事前標準全未通過。依事前設計，不列入前瞻追蹤，結束這項出場規則的測試。

2017–26 年的 500 份隨機名單中，{wins} 份改看頸線後賺得更多，年化報酬差的中位數為 **{point(base.more)} 點**，最大回檔卻加深 **{abs(base.deeper):.2f} 點**。到 2024–26 年，只有四分之一的名單受益。

**名單和買進順序都會影響結果。** AI 名單的年化增幅比 {beaten} 份隨機名單高，還有 {500-beaten} 份至少一樣好。事前就能選出的漲幅名單也有改善。這些結果無法把上一輪多賺的部分全歸給事後選股。

"""
    body = f"""## 一、哪些條件沒過？

| 事前要求 | 實際結果 |
| --- | --- |
| 500 份隨機名單至少 400 份提高年化報酬 | {wins} 份（{base.better:.1f}%） |
| 三個時期的年化報酬差中位數都為正 | 2024–26 年為 {point(r.loc["2024-26", "more"])} 點 |
| 兩份事前名單在 2017–26 年都改善 | 成交金額 {point(full.loc["amount","more"])} 點，漲幅 {point(full.loc["rise","more"])} 點 |
| 三期最大回檔各加深不超過 1 點 | 2012–16 年加深 {abs(r.loc["2012-16","deeper"]):.2f} 點，2024–26 年加深 {abs(r.loc["2024-26","deeper"]):.2f} 點 |

以下每列各有 500 份隨機名單。**年化差與回檔差都用頸線減季線**，單位為百分點。回檔差為負代表跌得更深。中間九成顯示名單間的差異，並非信賴區間。

{table(["期間", "頸線較賺", "年化差", "中間九成", "回檔差", "AI 增幅勝過"], [[period(seg), f"{v.better:.1f}%", point(v.more), f"{point(v.low)} 至 {point(v.high)}", point(v.deeper), f"{v.ai_beats:.1f}%"] for seg, v in r.loc[list(PERIODS)].iterrows()])}

## 二、換名單後，差在哪裡？

每年開始前，用上一年最後 120 個交易日的資料，分別選出日均成交金額最大及漲幅最高的 150 檔。成交金額與[第三十九輪](lin_round39_20261223.md)觀察到的強哥點名習慣有關。事後贏家則故意用整段期間的漲幅挑股，只用來對照。

{table(["2017–26 年", "訊號數", "季線年化", "頸線年化", "年化差", "回檔差"], [[NAMES[k], f"{v.signals:,.0f}", f"{v.now:.2f}%", f"{v.neck:.2f}%", point(v.more), point(v.deeper)] for k,v in full.loc[list(MAIN)].iterrows()])}

- AI 名單取消優先順序後，增幅仍有 {point(ai.more)} 點，勝過 {base.ai_beats:.1f}% 的隨機名單，未進入事前預期的前 5%。這裡排的是**換賣法帶來的增幅**，並非帳戶總報酬。
- 排除 AI 股票再抽 200 份，只有 {full.loc["others","better"]:.0f}% 受益。但故意挑事後贏家，增幅也只有 {point(full.loc["winners","more"])} 點。選到大漲股，並不保證等到破頸線再賣更好。
- **補查買進順序。** 固定同一份 AI 名單，採用相同的 1,000 種順序，保留正式優先順序為 {point(p.loc[(1000, True),"more"])} 點，取消為 {point(p.loc[(1000, False),"more"])} 點。只看前 100 種則分別為 {point(p.loc[(100, True),"more"])} 和 {point(ai.more)} 點。這項補查不影響事前判定。

## 三、什麼情況下，晚賣比較有利？

把 500 份隨機名單按個股平均報酬分五組，每組 100 份。這個報酬只看個股停損停利，計入所有訊號。分組用了後來的報酬，只能解釋歷史。

{table(["從弱到強", "平均每筆", "年化差", "頸線較賺"], [[f"第 {v.group} 組", f"{v.own:.2f}%", point(v.more), f"{v.better:.0f}%"] for v in g.itertuples()])}

名單內股票表現越好，等破頸線才賣的優勢越大。另一個線索是**賣了以後，有多少新股票可以買**。隨機名單的訊號從全部的一成增加到一半，等頸線的優勢逐漸消失。

{table(["2017–26 年", "訊號數", "年化差", "回檔差", "頸線較賺"], [[NAMES[k], f"{v.signals:,.0f}", point(v.more), point(v.deeper), f"{v.better:.1f}%" if v.lists > 1 else "單一名單"] for k,v in full.loc[["tenth","quarter","random","half","all"]].iterrows()])}

為了分開看賣出和換股的效果，先讓賣出的資金閒置到原本個股會出場的那一天，再允許資金提早買新股票。下表以只看個股停損停利為起點，單位為年化百分點。

{table(["2017–26 年", "季線賣出", "季線換股", "頸線賣出", "頸線換股"], [[NAMES[k], *[point(v[c]) for c in ("sale_now","reuse_now","sale_neck","reuse_neck")]] for k,v in full.loc[["ai","random","amount","rise"]].iterrows()])}

成交金額名單按季線賣出，賣掉本身只損失 {abs(full.loc["amount","sale_now"]):.2f} 點，換股多賺 {full.loc["amount","reuse_now"]:.2f} 點。AI 名單按季線賣出則損失 {abs(ai.sale_now):.2f} 點，換股補回 {ai.reuse_now:.2f} 點。這解釋了為何同一種出場方式，在兩份名單上得到相反結果。

## 四、怎麼算，還有哪些限制？

- **買進與賣出。** 沿用周線突破、營收成長、加權在季線上才買，個股停損 20%、自高點回落 15% 賣出。現行做法是加權與電子股等權指數都不在各自 60 日線上時，次日清倉。替代做法是加權收盤低於 120 至 20 個交易日前的盤中最低點時，次日清倉。天數是研究設定。
- **比較方法。** 對同一天符合條件的股票，兩種賣法都用同樣的 100 種買進順序。把每種順序的兩個結果相減，再取中位數。多份名單再取一次中位數。因此表內兩欄中位數直接相減或相加，可能和配對結果不同。全部電子股也打散了優先順序，與上一輪的研究基準不同。
- **抽樣方法。** 2012–16 和 2017–26 分開抽。後者的兩個子期間沿用同一帳戶。逐檔抽到訊號數達 AI 名單的 307 和 1,355 筆，最後一檔全收。抽樣用到整段訊號數，僅供對照。名單會重疊，大盤也只有一條。15 年中只有 10 波跌破頸線，500 份名單不能當成 500 次獨立市場驗證。
- **筆數差異。** 事前設計表的漲幅名單為 400、1,223 筆。取 120 個交易日首尾收盤價計算，兩套程式均得 405、1,224 筆。原估算差異的原因未能確認。保留原表、150 檔設定和四項判準。即使略去這一項，其他三項也未過。
- **補查計算方式。** 120 天的首尾收盤價涵蓋 119 次日漲跌。若往前多取一天，改算完整 120 次日漲跌，兩段各有 {alt.loc["2012-16","signals"]:,.0f}、{alt.loc[q.FULL,"signals"]:,.0f} 筆。2017–26 年的年化差由 {point(full.loc["rise","more"])} 點變為 {point(alt.loc[q.FULL,"more"])} 點。這項補查不替換原結果。
- **核對。** AI 名單加回優先順序後，兩種賣法的前 100 種順序與第四十六輪逐一相符。另用同一批交易路徑，重新選取兩份年度名單與每段三份隨機名單，逐日重算 2,000 個帳戶，年化及回檔結果一致。

[事前設計](lin_round47/design.md) · [上一輪](lin_round46_20261224.md) · [四項判定](lin_round47/verdict.csv) · [各期統計](lin_round47/summary.csv) · [逐份結果](lin_round47/lists.csv) · [年度名單](lin_round47/members.csv) · [五組比較](lin_round47/groups.csv) · [優先順序](lin_round47/priority.csv) · [重現檢查](lin_round47/reproduced.csv) · [漲幅補查](lin_round47/rise_120_changes.csv)

在 backend 目錄執行，須先備妥第四十三至四十六輪本機快取。

    python -X utf8 research_lin_round47.py --workers 6
    python -X utf8 research_lin_round47_audit.py
    python -X utf8 research_lin_round47_html.py
    python -X utf8 -m unittest discover -s tests -p test_research_lin_round47.py
"""
    REPORT.with_suffix(".md").write_text(start + body, encoding="utf8")
    css, graph = chart(s)
    html = MD.render(start) + graph + MD.render(body)
    html = html.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")
    REPORT.with_suffix(".html").write_text(
        '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>強哥研究 47｜換名單後，頸線還有優勢嗎？</title><style>' +
        STYLE + CSS + css + '</style></head><body><main>' + html + '</main></body></html>', encoding="utf8")


if __name__ == "__main__":
    render()
