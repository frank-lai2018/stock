"""Round 54. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import numpy as np

import research_lin_round39_html as old
import research_lin_round54 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS

REPORT = q.OUT.parent / "lin_round54_20261225"
MORE = """td:nth-child(2),th:nth-child(2){text-align:right!important}td{font-variant-numeric:tabular-nums}
.words td:nth-child(2),.words th:nth-child(2),.words td:nth-child(3),.words th:nth-child(3){text-align:left!important}.words td{white-space:normal}
.hist{display:flex;align-items:flex-end;gap:2px;height:170px;position:relative;margin:26px 0 0;border-bottom:1px solid #86a6a1}.hist div{flex:1;background:#b9cbc7;border-radius:3px 3px 0 0;min-width:0}
.hist u{position:absolute;top:-22px;bottom:0;width:2px;background:#2a78d6;text-decoration:none}.hist u small{position:absolute;left:7px;top:0;white-space:nowrap;font-size:13px;font-weight:700;color:#17363b}
.ticks{position:relative;height:22px}.ticks small{position:absolute;transform:translateX(-50%);font-size:12px;color:#526c6e;top:3px;font-variant-numeric:tabular-nums}"""

SPANS = (*q.PERIODS, q.FULL)
NAMES = dict(now="現行：核心股先買", high="營收創高的先買", reverse="沒創高的先買", core="核心股先買，再看營收", only="只看營收創高", none="不分先後", three="研究基準的三層")
COMMANDS = """在 backend 目錄執行，須先備妥第五十二、五十三輪本機快取。

    python -X utf8 research_lin_round54.py check
    python -X utf8 research_lin_round54.py all
    python -X utf8 research_lin_round54.py summary
    python -X utf8 research_lin_round54_audit.py
    python -X utf8 research_lin_round54_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round54.py"
"""


def pc(x, k=1):
    return f"{x:.{k}f}%".replace("-", "−")


def num(x, k=1):
    return f"{x:.{k}f}".replace("-", "−")


def signed(x, k=1):
    return f"{x:+.{k}f}".replace("-", "−")


def histogram(w):
    """What 200 dealt labels would have earned, and the real one."""
    low, high, step = 20.5, 28., .5
    fake, real = w[w.set >= 0].cagr.to_numpy(), w[w.set < 0].cagr.item()
    assert low < fake.min() and fake.max() < high and low < real < high
    edges = np.arange(low, high + step / 2, step)
    count = np.histogram(fake, edges)[0]
    assert count.sum() == q.SETS and .22 < (fake > real).mean() < .28
    bars = "".join(f'<div style="height:{100 * n / count.max():.1f}%" title="每年 {pc(a)} 到 {pc(a + step)}：{n} 次"></div>' for a, n in zip(edges, count))
    at = lambda x: f"{100 * (x - low) / (high - low):.2f}%"
    ticks = "".join(f'<small style="left:{at(x)}">{x}%</small>' for x in range(21, 28))
    return ('<figure role="img" aria-label="隨機發標籤 200 次的每年報酬，和真的標籤"><figcaption>隨機發標籤，每四次就有一次贏過真的</figcaption><p>灰色是把「營收創高」隨機發給同一天的合格股票，200 次各自的每年報酬，2017 到 2026 年。</p>'
            f'<div class="hist">{bars}<u style="left:{at(real)}" title="真的標籤：每年 {pc(real)}"><small>真的標籤 {pc(real)}</small></u></div><div class="ticks">{ticks}</div></figure>')


def render(to=REPORT):
    p, v, w, x, s, sw, years, ex, audit, same = (q.read(k) for k in ("orders", "verdict", "labels", "lists", "stocks", "swapped", "years", "extremes", "audit", "same_as_round_52"))
    p, s, years, ex = p.set_index(["order", "segment"]), s.set_index("period"), years.set_index("year"), ex.set_index("segment")
    sw = sw.set_index(["account", "what"]).loc[q.FULL]
    w = w[w.segment == q.FULL]
    r = x[x.kind == "random"]
    mid = r.groupby("segment").more.median()
    side = x[x.kind.isin(q.BEFORE) & (x.segment == q.FULL)].set_index("kind").more
    high, now, none, back = (p.loc[k] for k in ("high", "now", "none", "reverse"))
    gap = (years.high - years.now).sort_values()
    v = v.set_index("gate")
    fake = w[w.set >= 0].cagr
    band = fake.quantile(.95) - fake.mean()
    # what the sentences below say
    assert set(NAMES) == set(q.ORDERS) and p.cagr.xs(q.FULL, level=1).idxmin() == "reverse"
    assert v.passed.tolist() == [False, True, True, False, False] and set(v.decision) == {"不改，買進順序不再測"}
    assert .5 < high.more[q.FULL] < 1.5 and high.more["2012-16"] < 0 and 0 < high.more["2017-23"] < .5 and high.more["2024-26"] > 3 and back.more[q.FULL] < -2
    assert 70 < v.value["不是碰巧"] < 80 and v.value["換名單也有用"] > 80 and .5 < mid[q.FULL] < 2 and (mid >= 0).all() and (side > 0).all()
    assert abs(none.more[q.FULL]) < 1 and none.more[q.FULL] > 0 > none.more["2012-16"]
    assert s.low["全部"] < 0 < s.gap["全部"] < s.high["全部"] and (s.low < 0).all() and s.gap["2012-16"] < 0
    assert set(gap.index[-3:]) == {2021, 2024, 2025} and gap.iloc[-3] > 3 and gap.iloc[-4] < 1 and gap.idxmin() == 2019
    assert sw.average["gained"] > sw.average["lost"] and 35 < sw.purchases["lost"] < sw.purchases["gained"] < 50 and ex.known[q.FULL] > 10 and ex.same.max() == 0
    assert audit.same.all() and same.gap.max() < 1e-9 and 1.5 < band < 2.5
    mark = lambda ok: "✓" if ok else "✗"
    prior = next(q.OUT.parent.glob("lin_round53_2026*.md")).name
    start = f"""# 第五十四輪｜正式策略先買營收創高的：每年多 1 點，分不出是不是運氣

2026 年 12 月 25 日 · 台灣電子股，2012 年到 2026 年 12 月 18 日 · 十格帳戶，已扣成本 · 標準在計算前寫定 · 不是投資建議

**正式策略的買進順序不改。** 先買月營收創兩年新高的，2017 到 2026 年每年只多 {num(high.more[q.FULL])} 點，2012 到 2016 年還少 {num(abs(high.more["2012-16"]))} 點。五項標準只過兩項。

- **效果不夠大。** 把「營收創高」的標籤隨機發給同一天的合格股票，試 200 次，真的標籤只贏過 {pc(v.value["不是碰巧"])}，要 95% 才算數。
- **營收創高可能真的有一點用，但很小。** 換成 500 份隨機名單，{v.value["換名單也有用"]:.0f}% 變好，中間那份每年多 {num(mid[q.FULL])} 點。研究基準本來就先買這種，照舊。
- **現在的「AI 核心股先買」也看不出用處。** 改成不分先後，2017 到 2026 年每年反而多 {num(none.more[q.FULL])} 點，2012 到 2016 年少 {num(abs(none.more["2012-16"]))} 點。
- **正式策略的買進順序，以後不再測。**

## 一、五項標準

強哥說，月營收創新高加上型態完成，就是買進理由。[第五十二輪](lin_round52_20261225.md)也發現，研究基準先買這種股票比較好。所以這輪把它放進正式策略：同一個週四有很多檔合格時，先買營收創兩年新高的。

"""
    first = table(["標準", "要達到", "結果", ""], [
        ["不是碰巧", "贏過 95% 的隨機標籤", f"贏過 {pc(v.value['不是碰巧'])}", mark(v.passed["不是碰巧"])],
        ["換名單也有用", "500 份隨機名單至少八成變好，三個時期的中位數都不是負的", f"{v.value['換名單也有用']:.0f}% 變好，三個時期 {'、'.join(signed(mid[e]) for e in q.PERIODS)} 點", mark(v.passed["換名單也有用"])],
        ["多數順序賺更多", "1,000 種順序至少 75% 變好，倒過來排要少賺", f"{pc(high.better[q.FULL])} 變好，倒過來每年 {signed(back.more[q.FULL])} 點", mark(v.passed["多數順序賺更多，倒過來更差"])],
        ["三個時期都沒有少賺", "都不是負的", f"{'、'.join(signed(high.more[e]) for e in q.PERIODS)} 點", mark(v.passed["三個時期都沒有少賺"])],
        ["回檔沒有變深", "都不超過 1 點", f"最差的時期深 {num(-high.mdd_gap[list(q.PERIODS)].min())} 點", mark(v.passed["回檔沒有變深"])]]) + f"""

前兩項看規則本身，後三項看正式策略。隨機標籤彼此就差很多：要比平均多賺 {num(band)} 點以上，這個方法才看得出來。

"""
    second = f"""## 二、七種先後，差多少？

{table(["先買誰", "2012–16", "2017–23", "2024–26", "2017–26", "比現行多幾點", "最大回檔，2017–26"], [[NAMES[k], *[pc(p.cagr[(k, e)]) for e in SPANS], "—" if k == "now" else signed(p.more[(k, q.FULL)]), pc(p.mdd[(k, q.FULL)])] for k in NAMES])}

「比現行多幾點」是同一種隨機順序相減後的中位數，2017–26 年，所以和直接相減會差一點。研究基準的三層，是外資連買三天又營收創高的先買，再來是外資連買三天的，最後是其他。

- **七種每年都在 {num(p.cagr.xs(q.FULL, level=1).min())}% 到 {num(p.cagr.xs(q.FULL, level=1).max())}% 之間。** 「沒創高的先買」最差，方向和強哥說的一樣。
- **多賺的集中在三年。** {"、".join(f"{k} 年多 {gap[k]:.0f} 點" for k in sorted(gap.index[-3:]))}；其他年份差不多或更少，{gap.idxmin()} 年少 {abs(gap.min()):.0f} 點。

## 三、為什麼差這麼少？

- **真的要排隊的週四不多。** 十年裡，季線上而且有合格股票的週四有 310 個，超過十檔合格的只有 45 個。改了順序，大約 400 筆買進只換掉 {sw.purchases["lost"]:.0f} 筆左右。
- **換來的只好一點。** 新換進來的平均賺 {pc(sw.average["gained"])}，被換掉的平均賺 {pc(sw.average["lost"])}。
- **一筆一筆比也分不出來。** 同一個週四，創高的比沒創高的平均多賺 {num(s.gap["全部"])} 點，95% 範圍是 {num(s.low["全部"])} 到 {num(s.high["全部"])}。2012–16 年是 {signed(s.gap["2012-16"])}，2024–26 年是 {signed(s.gap["2024-26"])}。
- **順序不是不重要，是這個條件不夠準。** 如果事先知道同一天哪一半會賺得多，先買那一半每年可以多 {ex.known[q.FULL]:.0f} 點。營收創高只抓到其中 1 點。

## 四、猜測和限制

- **這次猜對了。** 我事前猜每年多 1 點左右、贏不過 95% 的隨機標籤。
- **不是獨立的證據。** 還是同一段歷史，AI 名單也在上次的電子股裡面。
- **月營收一律從次月 16 日起才用。** 不是各公司真正的公告時間。
- **核對。** 七種先後的 {int(same.accounts.sum()):,} 個帳戶結果，和第五十二輪另一套程式相同；再另寫一套從股價重算，{len(audit)} 項全部相符。

**下一步：[第五十五輪](lin_round55_20261225.md)，大盤轉弱時，留下賺兩成以上的。** [上一輪]({prior})補好漏洞後，這條規則一種補法剛好過關、另一種沒過。AI 名單是事後挑的，所以要換成 500 份隨機名單再驗。

"""
    links = """[事前設計](lin_round54/design.md) · [五項標準](lin_round54/verdict.csv) · [七種先後](lin_round54/orders.csv) · [隨機標籤](lin_round54/labels.csv) · [每份名單](lin_round54/lists.csv) · [一筆一筆比](lin_round54/stocks.csv) · [逐年](lin_round54/years.csv) · [換掉了誰](lin_round54/changes.csv) · [核對結果](lin_round54/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + second + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start + first) + histogram(w) + MD.render(second + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    body = body.replace('<div class="scroll">', '<div class="scroll words">', 1)
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 54｜先買營收創高的</title><style>'
                                       + STYLE + old.CSS + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
