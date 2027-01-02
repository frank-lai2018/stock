"""Round 59. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round39_html as old
import research_lin_round59 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round52_html import SAY
from research_lin_round57_html import MORE, num, pc, signed

REPORT = q.OUT.parent / "lin_round59_20261225"
WHO = dict(electronics="電子股", others="非電子股")
STEPS = dict(shrinks="兩個都衰退", month="只有最新一個月成長", quarter="只有近三個月成長", g0="都成長，0–10%", g10="都成長，10–20%", g20="都成長，20–30%", g30="都成長，30–50%", g50="都成長，50–100%", g100="都成長，100% 以上")
FORMS = dict(now="多 20% 以上", low="有成長就買")
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
COLUMNS = """.col{padding:16px 20px}.col h4{margin:18px 0 0;font-size:15px}.bars,.under{display:grid;grid-template-columns:repeat(11,1fr);column-gap:6px;font-variant-numeric:tabular-nums}
.bars{position:relative;height:170px;align-items:end;border-bottom:2px solid #5d7f79}.bars b{position:relative;display:block;font-weight:400;border-radius:4px 4px 0 0;background:#9dbfe3}.bars b.now{background:#1c5cab}
.bars span{position:absolute;left:0;right:0;bottom:4px;text-align:center;font-size:14px;color:#17363b}.bars .now span{font-weight:700;color:#fff}.bars u{position:absolute;left:0;right:0;border-top:2px dashed #8a5a1f}
.under{font-size:14px;color:#466161;text-align:center;margin-top:4px}.under .now{font-weight:700;color:#17363b}
@media(max-width:600px){.bars,.under{column-gap:3px}.bars span,.under{font-size:12px}.bars{height:140px}}"""
COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十二、五十七輪本機快取。

    python -X utf8 research_lin_round59.py prepare
    python -X utf8 research_lin_round59.py check
    python -X utf8 research_lin_round59.py all
    python -X utf8 research_lin_round59.py summary
    python -X utf8 research_lin_round59.py after
    python -X utf8 research_lin_round59_audit.py
    python -X utf8 research_lin_round59_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round59.py"
"""


def between(r):
    return f"{num(r.low)} 至 {num(r.high)}"


def steps(s):
    """The nine steps of growth against the average candidate of the same evening, both groups of companies, with 99% ranges."""
    low, high = -2.6, 3
    at = lambda x: f"{100 * (x - low) / (high - low):.1f}%"
    ticks = (-2, -1, 0, 1, 2)
    grid = "".join(f'<u{"" if x else " class=zero"} style="left:{at(x)}"></u>' for x in ticks)
    out = []
    for k, title in STEPS.items():
        marks, values, words = "", "", []
        for who, tag in (("electronics", ""), ("others", "other")):
            r = s.loc[(who, "main", k)]
            assert low < r.low and r.high < high
            marks += f'<s class="{tag}" style="left:{at(r.low)};width:calc({at(r.high)} - {at(r.low)})"></s><em class="{tag}{" no" if r.low < 0 < r.high else ""}" style="left:{at(r.value)}"></em>'
            values += f"<span>{'電子' if who == 'electronics' else '非電子'} {signed(r.value)}</span>"
            words.append(f"{WHO[who]} {signed(r.value)} 點，範圍 {between(r)}")
        out.append(f'<div class="row" title="{title}：{"；".join(words)}"><span>{title}</span><i>{grid}{marks}</i><b>{values}</b></div>')
    axis = "".join(f'<small style="left:{at(x)}">{signed(x, 0) if x else 0}</small>' for x in ticks)
    return ('<figure class="rows" role="img" aria-label="營收成長幅度不同的股票，之後 40 個交易日比同一天的候選股平均多漲幾點"><figcaption>營收成長多少，之後 40 個交易日比候選股平均多漲幾點？</figcaption>'
            '<p>上面藍色是電子股，下面橘色是非電子股。圓點是平均，橫條是 99% 範圍；空心的可能只是運氣。</p>' + "".join(out) + f'<div class="row head"><span></span><i>{axis}</i><b></b></div></figure>')


def thresholds(x, etf):
    """Yearly return of both rule sets with every threshold, 2017 to 2026, today's one in dark, 0050 as a line."""
    most, out = 40, []
    for rule, name in q.STRATEGIES.items():
        d = x[(x.rule == rule) & (x.segment == FULL)].sort_values("least")
        assert d.least.tolist() == list(q.FIVES) and d.cagr.max() < most - 4
        now = lambda least: " class=now" if least == q.FORMS["now"] else ""
        bars = "".join(f'<b{now(r.least)} style="height:{100 * r.cagr / most:.1f}%" title="{name}，至少成長 {r.least}%：每年 {pc(r.cagr)}"><span>{r.cagr:.0f}</span></b>' for r in d.itertuples())
        out.append(f'<h4>{name}</h4><div class="bars">{bars}<u style="bottom:{100 * etf / most:.1f}%"></u></div><div class="under">{"".join(f"<span{now(v)}>{v}%</span>" for v in d.least)}</div>')
    return ('<figure class="col" role="img" aria-label="營收門檻從 0% 到 50%，兩套規則每年各賺多少"><figcaption>門檻換成別的數字，每年賺多少 %？</figcaption>'
            f'<p>2017 到 2026 年，已扣成本。下面是近三個月營收至少要成長多少；深色是現行的 20%。虛線是 0050 含息，每年 {pc(etf)}。</p>{"".join(out)}</figure>')


def render(to=REPORT):
    s, v, c, p, g, a, n, w, b, x, five, i, fake, same, audit = (q.read(k) for k in ("stocks", "labels", "against", "accounts", "gates", "answers", "counts", "lists", "breakouts", "moves", "every_five", "invested", "fake", "same_as_before", "audit"))
    s, v, c, p, g, a = s[s.period == "全部"].set_index(["who", "what", "key"]), v.set_index(["who", "key"]), c.set_index("who"), p.set_index(["rule", "way", "segment"]), g.set_index(["gate", "rule"]), a.iloc[0]
    n, i, each, etf = n.set_index(["who", "account"]), i.set_index(["rule", "way", "segment"]).invested, q.read("each").set_index(["rule", "account", "way"]), q.r52.read("etf").set_index("segment").etf[FULL]
    one = lambda who, key, what="main": s.loc[(who, what, key)]
    b = b[(b.market == "electronics") & (b.account == FULL) & b.strong & (b["last"] > 0) & (b.three > 0)]
    small, large = b[b.three < 20].ret.mean(), b[b.three >= 20].ret.mean()
    lost = x[(x.rule == "Q") & (x.account == FULL)].sort_values("effect")
    big, share = lost.head(3), 100 * lost.effect.head(3).sum() / lost.effect.sum()
    others = {r: d[d.least != 20].cagr for r, d in five[five.segment == FULL].groupby("rule")}
    now = {r: p.cagr[r, "now", FULL] for r in q.STRATEGIES}
    extra = {k: p.cagr["Q", "now", k] - five[(five.rule == "Q") & (five.segment == k) & (five.least != 20)].cagr.mean() for k in q.SPANS}
    more = {r: p.more[r, "low", FULL] for r in q.STRATEGIES}
    grown, passed = list(STEPS)[3:8], {r: int(g.passed.xs(r, level="rule").sum()) for r in q.STRATEGIES}
    alone = [one(k, "some", what) for k in WHO for what in ("hold20", "hold60", "below")]
    random = 100 - g.value["不是只因為買得多", "E2"]
    # what the sentences below say
    assert (a["some"], a["more"], a.second, a.Q, a.E2) == ("小幅成長也有用", "只在一群越多越好", "分不出高下", "不改", "不改")
    assert v.label.to_dict() == {("electronics", "some"): "站得住", ("electronics", "more"): "看不出來", ("others", "some"): "站得住", ("others", "more"): "可能有用", ("survivors", "some"): "站得住", ("survivors", "more"): "看不出來"}
    assert abs(v.value["electronics", "more"]) < .3 and all(one(k, "shrinks").high < 0 for k in WHO) and all(r.low > 0 for r in alone)
    assert all(one("electronics", k).low > 0 or k == "g50" for k in grown) and all(.75 < one("electronics", k).value < 1.4 for k in grown) and all(1 < one("others", k).value < 1.6 for k in grown[1:]) and abs(one("others", "g0").value) < .05
    assert all(one(k, "g100").low < 0 < one(k, "g100").high for k in WHO) and one("electronics", "g100").value < 0
    assert all(c.gap[k] < 0 < c.high[k] and c.low_brings[k] > 2 for k in WHO)
    assert more["Q"] < -7 and 1 < more["E2"] < 2 and passed == dict(Q=1, E2=1) and g.passed["回檔沒有變深", "Q"] and g.passed["多數順序賺更多", "E2"] and p.more["E2", "low", "2017-23"] < 0 and p.more["E2", "low", "2012-16"] > 2
    assert small > large + .3 and list(big.name) == ["家登", "安國", "旺宏"] and (big.now > .995).all() and (big.low < .005).all() and 60 < share < 67 and abs(g.value["換名單也有用", "Q"] - 50) < 1
    assert each.each["Q", FULL, "now"] - each.each["Q", FULL, "low"] > 1 and random > 80
    assert now["Q"] > others["Q"].max() and others["Q"].min() > etf + 5 and others["E2"].min() < now["E2"] < others["E2"].max() and abs(others["E2"].mean() - now["E2"]) < 1 and len(others["Q"]) == 10
    assert extra["2017-23"] > 4 and extra["2012-16"] < -1 and 0 < extra["2024-26"] < 2
    assert same.gap.max() == 0 and fake.groupby("who").out.sum().max() <= 10 and audit.same.all()
    prior = next(q.OUT.parent.glob("lin_round58_2026*.md")).name
    r52 = next(q.OUT.parent.glob("lin_round52_2026*.md")).name
    two = lambda key, sign=1: "，".join(f"{WHO[k]} {num(sign * one(k, key).value)} 點" for k in WHO)
    start = f"""# 第五十九輪｜營收有成長就有用，成長多少差別不大

2026 年 12 月 25 日 · 台灣電子股和非電子股，2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**重點是有沒有成長，不是成長多少。** 強哥常說{SAY("營收還在持續成長", "djWoYQciJRM", 1348)}，沒說過要成長多少。兩套規則要求近三個月營收合計比去年同期多 20% 以上，這個數字是我們訂的。這輪測「有成長就買」會不會更好。

- **成長不到 20% 的也有用。** 其他條件一樣時，之後 40 個交易日，它們比沒成長的多漲：{two("some")}。
- **成長 20% 以上，沒有明顯更好。** 再多漲：電子股 {num(v.value["electronics", "more"])} 點，看不出差別；非電子股 {num(v.value["others", "more"])} 點，可能有用。
- **該避開的是營收衰退的。** 最新一個月和近三個月都衰退的，比同一天的候選股少漲：{two("shrinks", -1)}。
- **兩套規則都不改。** 放寬成有成長就買，2017 到 2026 年研究基準每年少 {num(-more["Q"])} 點，正式策略多 {num(more["E2"])} 點。五項標準，兩套都只過一項。以後不再測營收門檻。
- **研究基準的 {now["Q"]:.0f}% 有運氣成分。** 門檻從 0% 到 50% 試了 11 種，現行的 20% 剛好最高；其他 10 種平均每年 {others["Q"].mean():.0f}%。

"""
    first = f"""## 一、怎麼測

- **有成長。** 最新一個月的營收比去年同月多，而且近三個月合計也比去年同期多，兩個都要。營收從次月 16 日起才算知道。
- **放寬。** 近三個月合計從「多 20% 以上」改成「有多就好」。2017 到 2026 年的買點，研究基準從 {n.Q_much["electronics", FULL]:,} 筆變成 {n.Q_much["electronics", FULL] + n.Q_some["electronics", FULL]:,} 筆，正式策略從 {n.E2_much["electronics", FULL]:,} 筆變成 {n.E2_much["electronics", FULL] + n.E2_some["electronics", FULL]:,} 筆。
- **候選股。** 每週四收盤時，成交金額夠大、隔天買得到的股票。電子股和非電子股分開看。

## 二、一檔一檔比：衰退的差，成長的都差不多

隔天開盤買進，抱 40 個交易日，未扣成本。只看加權指數在季線上的週四。成長幅度看近三個月合計。

{table(["比候選股平均多漲幾點（99% 範圍）", *WHO.values()], [[title, *[f"{signed(one(k, key).value)}（{between(one(k, key))}）" for k in WHO]] for key, title in STEPS.items()])}

- **電子股，成長 5% 和 50% 看不出差別。** 從 0% 到 100% 的每一段，都多漲 {num(min(one("electronics", k).value for k in grown))} 到 {num(max(one("electronics", k).value for k in grown))} 點。
- **非電子股，成長 10% 以上才看得出好處。** 不到 10% 的和候選股平均一樣。
- **營收翻倍的沒有更好。** 兩群都可能只是運氣。
- **換個看法也一樣。** 改抱 20 天、60 天，或大盤在季線下，成長不到 20% 的還是比沒成長的好。

## 三、放進帳戶：分不出高下

營收這條規則拿掉和加上各跑一次，另外六條規則的 64 種搭配全部跑過（做法同[第五十二輪]({r52})）。

{table(["營收這條規則，平均每年多賺", *FORMS.values(), "差幾點（95% 範圍）", "放寬後變好的搭配"], [[WHO[k], f"{num(c.now_brings[k])} 點", f"{num(c.low_brings[k])} 點", f"{signed(c.gap[k])}（{between(c.loc[k])}）", f"{c.better[k]:.0f}%"] for k in WHO])}

兩種門檻都有幫助，差距可能只是運氣。

## 四、兩套規則放寬，都沒過關

{table(["每年報酬，已扣成本", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔，2017–26"], [[f"{name}，{FORMS[k]}", *[pc(p.cagr[r, k, m]) for m in SPANS], pc(p.mdd[r, k, FULL])] for r, name in q.STRATEGIES.items() for k in FORMS])}

{table(["五項標準", "要達到", *q.STRATEGIES.values()], [[gate, need, *[f"{show(g.value[gate, r])} {'✓' if g.passed[gate, r] else '✗'}" for r in q.STRATEGIES]] for gate, need, show in (("多數順序賺更多", "2017–26 年至少 75%", pc), ("三個時期都沒有少賺", "最差的一期不是負的", lambda z: f"{signed(z)} 點"), ("回檔沒有變深", "最多深 1 點", lambda z: f"深 {num(-z)} 點" if z < 0 else f"淺 {num(z)} 點"), ("不是只因為買得多", "贏過 95% 的隨機補進", pc), ("換名單也有用", "至少 80% 的名單變好", pc))])}

- **正式策略多賺的，隨便多買幾檔也賺得到。** 隨機補進一樣多檔，{random:.0f}% 的時候賺得比放寬更多。
- **研究基準少賺，是名額被占走。** 每個帳戶最多買十檔。原本一定買得到的{"、".join(f"{r.name}（{int(r.day[:4])} 年 {int(r.day[5:7])} 月，賺 {r.ret:.0f}%）" for r in big.itertuples(index=False))}，放寬後都買不到。光這三筆就占少賺的{"六成多" if share >= 60 else ""}。
- **不是小幅成長的股票比較差。** 2017 到 2026 年研究基準的買點，成長不到 20% 的每筆平均賺 {pc(small)}，20% 以上的賺 {pc(large)}。隨機留下一半公司重跑 {q.LISTS} 次，放寬後變好和變差各占一半。

"""
    second = f"""## 五、現行的 20%，剛好是最好看的一個

這一段是看過結果後才查的。近三個月營收至少要成長多少，從 0% 到 50% 每 5% 跑一次。

"""
    third = f"""- **研究基準要打折看。** 20% 每年賺 {pc(now["Q"])}，是 11 種裡最高的；其他 10 種是 {pc(others["Q"].min())} 到 {pc(others["Q"].max())}，平均 {pc(others["Q"].mean())}。差距忽高忽低，沒有越嚴越好。以後拿三成左右當期待比較合理。
- **為什麼 20% 特別好看？** 它當初就是看 2017 到 2023 年的成績，從 10% 和 20% 裡[挑出來的](lin_growth_20261220.md)。和其他 10 種的平均比，它在那幾年每年多 {num(extra["2017-23"])} 點，2012 到 2016 年少 {num(-extra["2012-16"])} 點，2024 年以後多 {num(extra["2024-26"])} 點。
- **但 11 種都贏 0050。** 0050 含息每年 {pc(etf)}。
- **正式策略沒有這個問題。** 現行 {pc(now["E2"])}，在 {pc(others["E2"].min())} 到 {pc(others["E2"].max())} 的中間。

**可以怎麼用。** 自己挑電子股時，營收只成長 5% 或 10% 也不用排除；最新一個月和近三個月都衰退的先跳過。這是參考，沒有寫進規則。

"""
    fourth = f"""## 六、猜測和限制

- **猜對大半，但原因又猜錯。** 小幅成長有用、帳戶分不出高下、兩套都過不了關，都猜對。沒猜到非電子股可能是成長越多越好。我也以為研究基準放寬後少賺，是換進比較普通的股票；其實換進的平均賺得一樣多，差在少數飆股沒買到。
- **公司常提早公布營收，那幾天的漲跌量不到。** 這輪一律從次月 16 日起才算知道。
- **非電子股只有今天還上市的公司。** 電子股包含後來下市的；只看今天還上市的，判定一樣。
- **電子股這段歷史看過很多次了。** 「成長不到 20% 也有用」在第五十二輪就看過，新的證據主要來自非電子股。
- **核對。** 門檻設 20% 時，抽查八種搭配，和第五十二、五十七輪完全相同；把成長幅度隨機分給別檔，兩群各試 {q.SETS} 次，誤判 {" 次和 ".join(str(int(k)) for k in fake.groupby("who").out.sum())} 次；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

**下一步：第六十輪，把我們自己訂的數字全部一起微調。** 除了營收 20%，突破看幾週、停損和回檔幾成、最多買幾檔，也都是我們訂的。要知道兩套規則的報酬有多少是剛好挑到好數字，往後該期待多少。

"""
    links = f"""[事前設計](lin_round59/design.md) · [上一輪]({prior}) · [一檔一檔比](lin_round59/stocks.csv) · [判定](lin_round59/labels.csv) · [營收這條規則的貢獻](lin_round59/against.csv) · [帳戶](lin_round59/accounts.csv) · [五項標準](lin_round59/gates.csv) · [隨機補進](lin_round59/added.csv) · [換名單](lin_round59/lists.csv) · [每一筆突破](lin_round59/breakouts.csv) · [按成長幅度分](lin_round59/by_step.csv) · [買賣差在哪](lin_round59/moves.csv) · [11 種門檻](lin_round59/every_five.csv) · [錢在不在股票裡](lin_round59/invested.csv) · [隨機標記](lin_round59/fake.csv) · [核對結果](lin_round59/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + second + third + fourth + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + steps(s) + MD.render(first + second) + thresholds(five, etf) + MD.render(third + fourth + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 59｜營收要成長多少</title><style>'
                                       + STYLE + old.CSS + CSS + MORE + COLUMNS + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
