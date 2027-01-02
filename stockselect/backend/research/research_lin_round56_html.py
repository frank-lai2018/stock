"""Round 56. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import pandas as pd

import research_lin_round39_html as old
import research_lin_round56 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS

REPORT = q.OUT.parent / "lin_round56_20261225"
MORE = """td:nth-child(2),th:nth-child(2){text-align:right!important}td{font-variant-numeric:tabular-nums}
.rows{padding:16px 20px}.rows figcaption+p{margin-bottom:14px}.row{grid-template-columns:110px 1fr 160px}.row u{background:#d5dfdc}.row u.zero{background:#5d7f79}.row b{font-variant-numeric:tabular-nums;white-space:nowrap}
.row s{background:#2a78d6}.row i em{border-color:#2a78d6;background:#2a78d6}.row.less s{background:#c8792b}.row.less i em{border-color:#c8792b;background:#c8792b}
@media(max-width:600px){.row{grid-template-columns:1fr 160px}.head i:empty,.head span:empty,.head b:empty{display:none!important}}"""

NAMES = dict(electronics="電子股", others="非電子股")
RULE = dict(Q="研究基準", E2="正式策略")
SPANS = (*q.PERIODS, q.FULL)
SAY = lambda text, video, t: f"[{text}](https://www.youtube.com/watch?v={video}&t={t}s)"
COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十二、五十三輪本機快取。

    python -X utf8 research_lin_round56.py check
    python -X utf8 research_lin_round56.py all
    python -X utf8 research_lin_round56.py summary
    python -X utf8 research_lin_round56.py after
    python -X utf8 research_lin_round56_audit.py
    python -X utf8 research_lin_round56_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round56.py"
"""


def pc(x, k=1):
    return f"{x:.{k}f}%".replace("-", "−")


def num(x, k=1):
    return f"{x:.{k}f}".replace("-", "−")


def signed(x, k=1):
    return f"{x:+.{k}f}".replace("-", "−")


def between(r):
    return f"{num(r.low)} 至 {num(r.high)}"


def ranges(c):
    """Both differences for both groups of stocks, with their 95% ranges."""
    low, high = -9, 7
    at = lambda x: f"{100 * (x - low) / (high - low):.1f}%"
    grid = "".join(f'<u{" class=zero" if not x else ""} style="left:{at(x)}"></u>' for x in (-8, -4, 0, 4))
    out = []
    for title, mark, value, tone in (("創一年新高的，每筆平均多賺幾點", "year", "ret", ""), ("盤整 12 週以上的，60 天內最高多漲幾點", "long", "ran", " less")):
        out.append(f"<h4>{title}</h4>")
        for kind, name in NAMES.items():
            r = c.loc[(kind, mark, value, "全部")]
            assert low < r.low and r.high < high
            out.append(f'<div class="row{tone}" title="{name}：{title}，{signed(r.gap)} 點，95% 範圍 {between(r)}"><span>{name}</span><i>{grid}<s style="left:{at(r.low)};width:calc({at(r.high)} - {at(r.low)})"></s><em style="left:{at(r.gap)}"></em></i><b>{signed(r.gap)}（{between(r)}）</b></div>')
    ticks = "".join(f'<small style="left:{at(x)}">{signed(x, 0) if x else 0}</small>' for x in (-8, -4, 0, 4))
    return ('<figure class="rows" role="img" aria-label="同一個週四，兩種突破差幾點"><figcaption>同一個週四的突破相比，差幾點？</figcaption>'
            '<p>圓點是平均，橫條是 95% 範圍，深色直線是零。</p>' + "".join(out) + f'<div class="row head"><span></span><i>{ticks}</i><b></b></div></figure>')


def render(to=REPORT):
    c, g, p, v, a, s, n, w, x, y, audit, same = (q.read(k) for k in ("compared", "ages", "accounts", "gates", "answers", "sturdy", "nature", "waiting", "changes", "years", "audit", "same_as_round_52"))
    c, g, p, v = c.set_index(["market", "mark", "value", "period"]), g.set_index(["market", "group"]), p.set_index(["rule", "way", "segment"]), v.set_index(["rule", "gate"])
    s, n, w, a = s.set_index(["market", "what"]), n.set_index(["market", "mark"]), w.set_index(["market", "group"]), a.iloc[0]
    E, O = NAMES
    at = lambda kind, mark, value, period="全部": c.loc[(kind, mark, value, period)]
    ages = [f"{i}–{j} 週" for i, j in q.AGES]
    flat, year, rest, wait = "久盤，最深 30% 以內", "一年新高", "沒創一年新高", w.xs("全部", level="group")
    x["y"] = pd.to_datetime(x.day).dt.year
    late = x[x.account == q.FULL].groupby(["rule", "y"]).effect.sum()
    share = {r: 100 * late[r][2025] / late[r].sum() for r in RULE}
    giants = lambda kind: s.loc[[(kind, f"拿掉大贏家 {k} 檔") for k in (5, 10, 20)]]
    others = s.loc[O].filter(like="不算", axis=0)
    # what the sentences below say
    assert (a.year, a.runs, a.pays) == ("一年新高比較好", "相反", "看不出來") and (v.decision == "不改").all()
    assert v.passed.unstack("gate")[["多數順序賺更多", "不是碰巧"]].all(axis=None) and not v.passed.unstack("gate")[["三個時期都沒有少賺", "回檔沒有變深", "換名單也有用"]].any(axis=None)
    for kind in NAMES:
        big = g.surge[kind]
        assert min(big[ages[0]], big[ages[1]]) > max(big[ages[2]], big[ages[3]]) > big[flat] and abs(g.middle[kind, year] - g.middle[kind, rest]) < .4 and max(g.middle[kind, year], g.middle[kind, rest]) < 0
        assert at(kind, "long", "ran").high < 0 < at(kind, "year", "ret").low and s.low[kind, "漲幅最多算 100%"] > 0 and wait.never[kind] < 0 and wait.now[kind] > 1.5 * wait.later[kind]
    assert n.low[E, "long"] < 0 < n.high[E, "long"] and n.high[O, "long"] < 0 and n.move[E, "long"] < n.move_rest[E, "long"] and n.move[O, "long"] < n.move_rest[O, "long"]
    assert at(E, "long", "ret").low < 0 < at(E, "long", "ret").high and at(O, "long", "ret").high < 0 and g.ret[E, ages[3]] == max(g.ret[E, k] for k in ages) and g.ret[O, ages[3]] < 0
    assert s.low[E, "不算 2025 年"] < 0 < s.gap[E, "不算 2025 年"] and (others.low > 0).all() and -.1 < giants(E).low.min() < .5 and giants(O).low.min() > .1
    assert abs(wait.sum_now[E] - wait.sum_later[E]) < .15 and share["Q"] > 95 and 70 < share["E2"] < 80 and all(p.cagr[r, "year", q.FULL] > p.cagr[r, "now", q.FULL] and p.cagr[r, "year", "2012-16"] < p.cagr[r, "now", "2012-16"] for r in RULE)
    assert p.more["E2", "two", q.FULL] > 7 and p.more["E2", "two", "2012-16"] < -4 and p.more["Q", "two", "2017-23"] < -1.5 and audit.same.all() and same.gap.max() < 1e-9 and same.evenly.all()
    prior = next(q.OUT.parent.glob("lin_round55_2026*.md")).name
    start = f"""# 第五十六輪｜「盤整越久，衝得越兇」不成立；創一年新高的突破比較好，但規則不改

2026 年 12 月 25 日 · 台灣電子股和非電子股，2012 年到 2026 年 12 月 18 日 · 已扣成本 · 標準在計算前寫定 · 不是投資建議

**強哥說盤整越久，突破後衝得越兇。資料剛好相反：** 盤整不到 12 週的突破衝得比較兇，電子股和非電子股都一樣。

- **創一年新高的突破比較好。** 同一個週四的突破相比，創一年新高的每筆平均多賺約 3 點，兩群股票都成立。
- **兩套規則都不改。** 只買創一年新高的，2017 年以後每年多 {num(p.more["Q", "year", q.FULL])} 和 {num(p.more["E2", "year", q.FULL])} 點，但 2012–16 年每年少 {num(-p.more["Q", "year", "2012-16"])} 和 {num(-p.more["E2", "year", "2012-16"])} 點。換一份名單，也只有六成多會變好，標準是八成。
- **等創一年新高才買，要多付兩成的價錢。** 省下來的虧損，剛好被買貴抵銷。
- **突破要看多久以前的高點，以後不再測。** 照舊看前 12 週。

## 一、兩個問題，兩群股票

強哥說，{SAY("盤整越久，突破後衝得越兇，籌碼也越乾淨", "AAmozuBRcn0", 1022)}；{SAY("底部越大、越扎實，噴得越高", "YvuayfR25sc", 460)}。這是自動翻譯字幕的大意。

兩套規則每週四檢查一次，買「收盤高過前 12 週最高價」的突破。這輪把同一個週四的突破分成兩邊比，比兩次：

- **創一年新高的，和沒創的。** 沒創的只高過前 12 週，一年內還有更高的價格。
- **盤整 12 週以上的，和其他的。** 被突破的那個高點，是 12 週以前創的。

電子股這段歷史已經看過很多次，所以另外找一群沒這樣分過的：電子類以外的公司，條件和賣法都一樣，共 {g.breakouts[O, "全部"]:,.0f} 筆突破。電子股是 {g.breakouts[E, "全部"]:,.0f} 筆。

"""
    first = f"""## 二、盤整越久，沒有衝得越兇

「大漲」是買進後 60 個交易日內，收盤最高漲過五成。

{table(["被突破的高點，多久以前創的", "電子股：筆數", "大漲", "每筆平均", "非電子股：筆數", "大漲", "每筆平均"], [[k + ("（一路創高）" if k == ages[0] else ""), *[f(g[col][kind, k]) for kind in NAMES for col, f in (("breakouts", "{:,.0f}".format), ("surge", pc), ("ret", pc))]] for k in ages])}

- **盤整 12 週以上的，衝得比較少。** 60 天內的最高漲幅，電子股少 {num(-at(E, "long", "ran").gap)} 點，非電子股少 {num(-at(O, "long", "ran").gap)} 點。
- **真的橫著盤的最溫和。** 盤整 12 週以上，中間最多跌三成的，只有 {pc(g.surge[E, flat])} 和 {pc(g.surge[O, flat])} 大漲。
- **一部分是股性。** 盤整久的股票，平常波動本來就小。用每檔自己的平常波動來量，電子股就分不出高下，非電子股還是比較少。怎麼量都沒有越久越兇。
- **照著買賺不賺，分不清楚。** 盤整久的每筆平均少賺：電子股 {num(-at(E, "long", "ret").gap)} 點，可能只是運氣；非電子股 {num(-at(O, "long", "ret").gap)} 點。表裡電子股盤整 26 週以上的平均最高，但非電子股同一組是賠錢的，不能當成規律。

## 三、創一年新高的突破，好在哪裡？

{table(["每筆多賺幾點（95% 範圍）", "電子股", "非電子股"], [[k.replace("-", "–"), *[f"{signed(r.gap)}（{between(r)}）" for r in (at(kind, "year", "ret", k) for kind in NAMES)]] for k in ("全部", *q.PERIODS)])}

- **比較常大漲，不是每一筆都比較好。** 60 天內大漲的比例，電子股是 {pc(g.surge[E, year])} 對 {pc(g.surge[E, rest])}，非電子股是 {pc(g.surge[O, year])} 對 {pc(g.surge[O, rest])}。排在中間的那一筆差不多，都是小賠。
- **不是只靠幾檔飆股。** 把漲幅最多只算一倍，兩群的範圍都還在零以上。拿掉最大的 5 到 20 檔贏家，非電子股照樣成立；電子股還是多 {num(giants(E).gap.min())} 到 {num(giants(E).gap.max())} 點，但範圍下緣貼近零。
- **電子股的弱點是 2025 年。** 不算那一年，只多 {num(s.gap[E, "不算 2025 年"])} 點，可能是運氣。非電子股拿掉任何一年都成立。

"""
    second = f"""## 四、比較好，為什麼規則不改？

{table(["每年報酬", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔，2017–26"], [[f"{name}，{label}", *[pc(p.cagr[r, way, k]) for k in SPANS], pc(p.mdd[r, way, q.FULL])] for r, name in RULE.items() for way, label in (("now", "照舊"), ("year", "只買創一年新高的"))])}

{table(["五項標準", "要達到", "研究基準", "正式策略"], [[gate, need, *[f"{show(v.value[r, gate])} {'✓' if v.passed[r, gate] else '✗'}" for r in RULE]] for gate, need, show in (("多數順序賺更多", "2017–26 年至少 75%", pc), ("三個時期都沒有少賺", "最差的一期不是負的", lambda z: f"{signed(z)} 點"), ("回檔沒有變深", "最多深 1 點", lambda z: f"深 {num(-z)} 點"), ("不是碰巧", "贏過 95% 的隨機刪除", pc), ("換名單也有用", "至少 80% 的名單變好", pc))])}

**等待有代價。** 看完結果後，我追蹤電子股裡沒創一年新高的 {wait.breakouts[E]:,.0f} 筆突破，之後半年怎麼走：

{table(["之後半年", "占多少", "突破就買", "等創一年新高才買"], [["一直沒創一年新高", f"{100 - wait.made[E]:.0f}%", f"平均賠 {pc(-wait.never[E])}", "不會買到"], ["後來創了一年新高", f"{wait.made[E]:.0f}%", f"平均賺 {pc(wait.now[E])}", f"平均賺 {pc(wait.later[E])}"], ["合計，每筆突破平均", "100%", f"賺 {pc(wait.sum_now[E])}", f"賺 {pc(wait.sum_later[E])}"]])}

- **等到創一年新高，股價平均已經貴 {wait.dearer[E]:.0f}%。** 躲掉的虧損和少賺的，剛好抵銷。非電子股也一樣，等待沒有賺得比較多。
- **2017 年以後多賺的，大多來自 2025 年。** 研究基準幾乎全部都是，正式策略大約四分之三。那年五月先突破的股票還沒創一年新高，不買就留下空位，六月剛好買到勤誠，賺 186%。
- **正式策略改看兩年新高，數字更漂亮。** 2017–26 年每年 {pc(p.cagr["E2", "two", q.FULL])}，照舊是 {pc(p.cagr["E2", "now", q.FULL])}。但 2012–16 年每年少 {num(-p.more["E2", "two", "2012-16"])} 點；研究基準改看兩年，2017–23 年也少 {num(-p.more["Q", "two", "2017-23"])} 點。這是看過結果才挑出來最好的一種，不採用。

**可以怎麼用。** 同一晚有兩檔突破，只能買一檔時，可以先看創一年新高的那檔。這是參考，沒有寫進規則。

## 五、猜測和限制

- **我猜錯一題。** 我事前猜一年新高看不出差別，結果兩群都比較好。盤整越久沒有衝得越兇、兩套規則都不改，這兩題猜對。
- **和第十三輪不同。** [那輪](lin_round13_20261221.md)說創高越久沒有比較好，但資料裡沒有已下市的公司，也沒有在同一個週四裡比。以這輪為準。
- **「盤整」只看高點是多久以前創的。** 他說的底部還包含形狀和籌碼，這輪沒有測。
- **非電子股只有今天還上市的公司。** 下市的不在裡面，報酬可能偏高；兩邊都一樣偏高，相減後影響比較小。
- **核對。** 照舊的 {int(same.accounts.sum()):,} 個帳戶結果和第五十二輪相同；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

**下一步：第五十七輪，把七條規則拿到電子股以外試一次。** [第五十二輪](lin_round52_20261225.md)站得住的規則，都是在電子股裡挑出來的。電子股這十年剛好大漲，換成其他產業還有沒有用，才知道是規則好，還是產業好。

"""
    links = f"""[事前設計](lin_round56/design.md) · [上一輪]({prior}) · [每一筆突破](lin_round56/breakouts.csv) · [同一個週四比](lin_round56/compared.csv) · [盤整多久](lin_round56/ages.csv) · [帳戶](lin_round56/accounts.csv) · [五項標準](lin_round56/gates.csv) · [換名單](lin_round56/lists.csv) · [換算法再看](lin_round56/sturdy.csv) · [和自己的波動比](lin_round56/nature.csv) · [等待的代價](lin_round56/waiting.csv) · [買賣差在哪](lin_round56/changes.csv) · [核對結果](lin_round56/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + second + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + ranges(c) + MD.render(first + second + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 56｜盤整多久、一年新高</title><style>'
                                       + STYLE + old.CSS + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
