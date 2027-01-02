"""Round 60. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import numpy as np

import research_lin_round39_html as old
import research_lin_round60 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, pc, signed

REPORT = q.OUT.parent / "lin_round60_20261225"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
DAYS = ("週一", "週二", "週三", "週四", "週五")
NAMES = dict(day="每週哪一天看", weeks="要突破前幾週的高點", line="要站上幾日均線", amount="每天成交多少才買", growth="近三個月營收成長多少", traits="四項型態符合幾項", foreign="外資連買幾天的先買", high="營收創幾個月新高的先買",
             market="大盤看幾日均線", stop="比買價跌多少停損", trail="從高點回落多少賣", slots="最多買幾檔")
UNITS = dict(weeks=" 週", line=" 日", growth="%", traits=" 項", foreign=" 天", high=" 個月", market=" 日", stop="%", trail="%", slots=" 檔")
LOW, HIGH, STEP = 10, 38, 2                                               # percent a year, edges of the picture
PLOTS = """.hist{padding:16px 20px}.hist h4,.apart h4{margin:18px 0 0;font-size:15px}.cols{position:relative;display:grid;grid-template-columns:repeat(14,1fr);column-gap:2px;align-items:end;height:190px;border-bottom:2px solid #5d7f79;font-variant-numeric:tabular-nums}
.cols b{position:relative;display:block;font-weight:400;border-radius:4px 4px 0 0;background:#2a78d6}.cols b.other{background:#c8792b}.cols b span{position:absolute;left:50%;bottom:100%;transform:translateX(-50%);z-index:1;padding:0 3px;background:#f4f8f7;font-size:13px;line-height:18px;color:#466161}
.cols u{position:absolute;top:0;bottom:0;border-left:2px solid #17363b}.cols u.etf{border-left-style:dashed;border-color:#5d7f79}.cols u small{position:absolute;top:-2px;left:6px;white-space:nowrap;font-size:14px;color:#17363b;background:#f4f8f7;padding:0 2px}.cols u.left small{left:auto;right:6px}
.edges{position:relative;height:22px;font-size:14px;color:#466161;font-variant-numeric:tabular-nums}.edges span{position:absolute;transform:translateX(-50%)}.edges span:first-child{transform:none}.edges span:last-child{transform:translateX(-100%)}
.apart{padding:16px 20px}.pair{display:grid;grid-template-columns:200px 1fr;align-items:center;padding:5px 0}.pair span{font-size:15px}.pair i{display:flex;align-items:center;gap:8px;height:19px;font-style:normal;font-size:14px;color:#17363b;font-variant-numeric:tabular-nums}.pair i b{height:12px;border-radius:0 4px 4px 0;background:#2a78d6}.pair i.other b{background:#c8792b}.pair i.none{color:#5d7371}
.key{display:inline-block;width:12px;height:12px;border-radius:3px;background:#2a78d6;margin:0 5px 0 0}.key.other{background:#c8792b;margin-left:12px}
@media(max-width:600px){.pair{grid-template-columns:1fr}.cols{height:160px}.cols b span{font-size:11px}.cols u small,.edges{font-size:12px}}"""
COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十二、五十九輪本機快取。

    python -X utf8 research_lin_round60.py prepare
    python -X utf8 research_lin_round60.py check
    python -X utf8 research_lin_round60.py all
    python -X utf8 research_lin_round60.py summary
    python -X utf8 research_lin_round60.py after
    python -X utf8 research_lin_round60_audit.py
    python -X utf8 research_lin_round60_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round60.py"
"""


def spelled(k, v):
    """A choice with its unit."""
    return DAYS[v] if k == "day" else f"{v * 100:,} 萬元" if k == "amount" else f"{v}{UNITS[k]}"


def listed(k, options):
    """Several choices, the unit only once."""
    if k == "day":
        return "週" + "、".join(DAYS[v][1] for v in options)
    return "、".join(f"{v * 100:,}" if k == "amount" else str(v) for v in options) + (" 萬元" if k == "amount" else UNITS[k])


def spread(d, etf):
    """How the 500 small changes are spread, one picture per rule set, with today's setting and 0050."""
    edges, out = np.arange(LOW, HIGH + STEP, STEP), []
    x = d[d.segment == FULL]
    counts = {r: np.histogram(x[(x.rule == r) & (x.kind == "small")].cagr, edges)[0] for r in q.STRATEGIES}
    assert all(c.sum() == q.SMALL for c in counts.values())
    most = max(c.max() for c in counts.values()) / .72                      # room for the two names above the columns
    at = lambda v: 100 * (v - LOW) / (HIGH - LOW)
    for (rule, name), tone in zip(q.STRATEGIES.items(), ("", " class=other")):
        now = x[(x.rule == rule) & (x.kind == "now")].cagr.item()
        bars = "".join(f'<b{tone} style="height:{100 * c / most:.1f}%" title="{name}，每年 {a}% 到 {a + STEP}%：{c} 組">{f"<span>{c}</span>" if c else ""}</b>' for a, c in zip(edges, counts[rule]))
        marks = f'<u class="etf left" style="left:{at(etf):.1f}%"><small>0050 {pc(etf)}</small></u><u{" class=left" if at(now) > 70 else ""} style="left:{at(now):.1f}%"><small>現行 {pc(now)}</small></u>'
        out.append(f'<h4>{name}</h4><div class="cols">{bars}{marks}</div><div class="edges">{"".join(f"<span style={chr(34)}left:{at(v):.1f}%{chr(34)}>{v}%</span>" for v in range(LOW, HIGH + 1, 4))}</div>')
    return ('<figure class="hist" role="img" aria-label="小改 500 組數字，兩套規則每年各賺多少，現行的排在哪裡"><figcaption>12 個數字各動一點，每年賺多少？</figcaption>'
            f'<p>2017 到 2026 年，已扣成本。每根是賺這麼多的組數，共 {q.SMALL} 組。實線是現行的數字，虛線是 0050 含息。</p>{"".join(out)}</figure>')


def matters(w, b):
    """Best minus worst choice of every number, both rule sets."""
    x, most = w[w.segment == FULL].set_index(["number", "rule"]).apart, 14
    order = sorted(q.NUMBERS, key=lambda k: -max(x[k, r] for r in q.STRATEGIES if (k, r) in x.index))
    assert x.max() < most - 1
    rows = []
    for k in order:
        bars = ""
        for (rule, name), tone in zip(q.STRATEGIES.items(), ("", " class=other")):
            if (k, rule) not in x.index:
                bars += '<i class="none">正式策略沒用到</i>'
                continue
            g = b[(b.rule == rule) & (b.number == k)].set_index("value")[FULL]
            bars += f'<i{tone} title="{name}，{NAMES[k]}：最好是{spelled(k, g.idxmax())}，每年 {pc(g.max())}；最差是{spelled(k, g.idxmin())}，每年 {pc(g.min())}"><b style="width:{100 * x[k, rule] / most:.1f}%"></b>{num(x[k, rule])}</i>'
        rows.append(f'<div class="pair"><span>{NAMES[k]}</span><div>{bars}</div></div>')
    return ('<figure class="apart" role="img" aria-label="每個數字最好和最差的選擇，每年差幾點"><figcaption>哪個數字最要緊？</figcaption>'
            f'<p><s class="key"></s>研究基準<s class="key other"></s>正式策略。同一個數字，最好和最差的選擇每年差幾點；其他 11 個數字隨機。2017 到 2026 年。</p>{"".join(rows)}</figure>')


def render(to=REPORT):
    z, d, s, c, a, b, w, one, held, day, half, years, shuffled, same, audit = (q.read(k) for k in ("settings", "results", "spread", "chosen", "answers", "by_choice", "weight", "alone", "held", "by_day", "halves", "years", "shuffled", "same_as_before", "audit"))
    d = d.merge(z[["n", "kind"]], on="n")
    s, a, day = s.set_index(["rule", "kind", "segment"]), a.set_index("rule"), day.set_index(["rule", "day", "segment"])
    etf, near = q.benchmark(), {r: s.loc[(r, "small", FULL)] for r in q.STRATEGIES}
    far, mean = {r: s.loc[(r, "large", FULL)] for r in q.STRATEGIES}, b.set_index(["rule", "number", "value"])[FULL]
    x = one[one.segment == FULL]
    single = {r: (x[(x.rule == r) & (x.number != "now")].cagr - x[(x.rule == r) & (x.number == "now")].cagr.item()).mean() for r in q.STRATEGIES}
    apart, explains = (w[w.segment == FULL].set_index(["rule", "number"])[k] for k in ("apart", "explains"))
    rest = [k for k in q.NUMBERS if k not in ("day", "trail")]
    fixed = held.pivot(index=["rule", "past"], columns="fixed", values="after")
    kept = 100 * c.after.mean() / c.before.mean()
    wrong = int((shuffled.answer == "挑數字有用").sum())
    trend = w.pivot(index=["rule", "number"], columns="segment", values="trend")
    luck = years[years.rule == "Q"].set_index("year").extra
    recent = 100 * luck[luck.index >= 2024].sum() / luck.sum()
    most = q.read("stocks", dtype=dict(stock=str)).query("rule == 'Q' and account == @FULL").sort_values("extra", ascending=False)
    two = half.groupby("rule")[["before", "after"]].mean()
    often = 100 * (half.after > 0).groupby(half.rule).mean()
    # what the sentences below say
    assert a["first"].to_dict() == dict(Q="剛好挑到好數字", E2="看不出運氣") and set(a.second) == {"靠數字"} and set(a.third) == {"挑數字有用"}
    assert near["Q"].now - near["Q"].middle > .85 * (near["Q"].now - etf.cagr[FULL])
    assert near["Q"].place > 98 and 65 < near["E2"].place < 75 and all(0 < near[r].middle - etf.cagr[FULL] < 2 for r in q.STRATEGIES) and all(59 < near[r].ahead < 65 for r in q.STRATEGIES) and all(35 < far[r].ahead < 37 for r in q.STRATEGIES)
    assert all(mean[r, "day"].idxmax() == 3 and mean[r, "day"].idxmin() == 0 and 10 < apart[r, "day"] < 12.5 and apart[r].drop("day").max() == apart[r, "trail"] for r in q.STRATEGIES)
    assert max(apart[r, k] for r in q.STRATEGIES for k in rest if (r, k) in apart.index) < 4.2 and s.place["Q", "small", "2012-16"] < 65 and near["Q"].now - near["Q"].middle > 11
    assert -3.2 < single["Q"] < -2.5 and (x[(x.rule == "Q") & (x.number == "day")].cagr < x[(x.rule == "Q") & (x.number == "now")].cagr.item() - 6).all()
    assert all(near[r].now_mdd > near[r].middle_mdd > etf.mdd[FULL] for r in q.STRATEGIES)
    assert all(mean[r, "trail"].is_monotonic_increasing for r in q.STRATEGIES) and all(trend["2024-26"][r, "trail"] > 4 and trend["2012-16"][r, "trail"] < .5 for r in q.STRATEGIES)
    assert all(-1.5 < mean[r, "stop", 10] - mean[r, "stop", 20] < 0 for r in q.STRATEGIES)
    assert all(day.ahead[r, 3, FULL] > 89 for r in q.STRATEGIES) and (c.after > 0).all() and 50 < kept < 60 and fixed.day.max() < 3.5 and fixed.day.min() > -.1 and fixed.both.between(.3, 1.6).all()
    assert 45 < recent < 55 and most.name.iloc[0] == "聯亞" and all(8 < two.before[r] < 8.5 and 1.5 < two.after[r] < 3 and often[r] > 95 for r in q.STRATEGIES)
    assert same.gap.max() == 0 and same.marks.sum() == 0 and wrong <= 50 and audit.same.all()
    prior = next(q.OUT.parent.glob("lin_round59_2026*.md")).name
    r12 = next(q.OUT.parent.glob("lin_round12_2026*.md")).name
    r49 = next(q.OUT.parent.glob("lin_round49_2026*.md")).name
    start = f"""# 第六十輪｜研究基準贏 0050，大半是剛好挑到好數字

2026 年 12 月 25 日 · 台灣電子股，2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**研究基準該期待每年兩成二，不是上一輪說的三成。** 星期幾看、突破看幾週、跌多少停損、最多買幾檔，這些數字都是我們訂的，不是強哥說的。這輪把 12 個數字一起改，看報酬還剩多少。

- **研究基準是剛好挑到好數字。** 每個數字最多往旁邊移一格，隨機抽 {q.SMALL} 組。2017 到 2026 年，排在中間的每年賺 {pc(near["Q"].middle)}；現行的 {pc(near["Q"].now)} 贏過其中 {near["Q"].place:.0f}%。
- **正式策略看不出運氣。** 排在中間的每年 {pc(near["E2"].middle)}，現行的 {pc(near["E2"].now)} 贏過 {near["E2"].place:.0f}%。
- **換過數字，兩套都只比 0050 多賺一點。** 0050 含息每年 {pc(etf.cagr[FULL])}。{q.SMALL} 組裡大約六成贏過它；數字改得更多，只剩三成六。
- **最要緊的是每週哪一天看。** 週四最好、週一最差，每年差 {apart["Q", "day"]:.0f} 到 {apart["E2", "day"]:.0f} 點。
- **這輪不改規則。** 下一輪先查週四比較好，是真的還是巧合。

"""
    first = f"""## 一、怎麼測

{table(["我們訂的數字", "現行", "小改可以換成", "大改可以換成"], [[NAMES[k] + ("（只有研究基準）" if k in q.ONLY_Q else ""), spelled(k, q.NOW[k]), "不動" if k == "traits" else listed(k, [v for v in q.NUMBERS[k] if v != q.NOW[k] and abs(q.NUMBERS[k].index(v) - q.NUMBERS[k].index(q.NOW[k])) == 1]), listed(k, [v for v in q.NUMBERS[k] if v != q.NOW[k]])] for k in q.NUMBERS])}

- **小改 {q.SMALL} 組。** 每個數字留在原位，或往旁邊移一格。
- **大改 {q.LARGE:,} 組。** 每個數字從所有選擇裡隨機挑。
- **每組跑 {q.N} 種買進順序，取中間的結果。** 前面各輪跑 1,000 種，所以現行的 {pc(near["Q"].now)} 和之前寫的 {pc(x[(x.rule == "Q") & (x.number == "now")].cagr.item())} 差一點。

## 二、數字一起改，還剩多少？

{table(["每年報酬，已扣成本", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔，2017–26"], [["0050 含息", *[pc(etf.cagr[p]) for p in SPANS], pc(etf.mdd[FULL])]] + [[f"{name}，{title}", *[pc(s.loc[(r, kind, p), column]) for p in SPANS], pc(s.loc[(r, kind, FULL), fall])] for r, name in q.STRATEGIES.items() for title, kind, column, fall in (("現行", "small", "now", "now_mdd"), ("小改的中間", "small", "middle", "middle_mdd"), ("大改的中間", "large", "middle", "middle_mdd"))])}

{table(["贏過 0050 的比例", "小改，2017–26", "大改，2017–26", "小改，三個時期都贏", "大改，三個時期都贏"], [[name, *[f"{s.ahead[r, k, FULL]:.0f}%" for k in ("small", "large")], *[f"{s.always[r, k, FULL]:.0f}%" for k in ("small", "large")]] for r, name in q.STRATEGIES.items()])}

- **一次只改一個，看不出全貌。** 研究基準只改一個數字，平均每年少 {num(-single["Q"])} 點；全部小改就少 {near["Q"].now - near["Q"].middle:.0f} 點。
- **早幾年沒有這麼好看。** 2012 到 2016 年，研究基準現行的數字只贏過小改的 {s.place["Q", "small", "2012-16"]:.0f}%。
- **現行多賺的，一半出在 2024 年以後。** 單檔差最多的是{most.name.iloc[0]}，小改平均只賺到現行的 {100 * most.small.iloc[0] / most.now.iloc[0]:.0f}%。
- **跌得也比較深。** 小改的中間，研究基準最大回檔 {pc(near["Q"].middle_mdd)}，正式策略 {pc(near["E2"].middle_mdd)}，還是比 0050 的 {pc(etf.mdd[FULL])} 淺。
- **為什麼研究基準比較嚴重？** 它的規則是前面各輪用這組數字，從很多做法裡挑出來的，留下來的自然特別適合這組數字。正式策略定得早，挑得少。這是我的解讀，沒有另外驗證。

## 三、星期幾最要緊，多數數字差不多

"""
    second = f"""
{table(["大改的平均，每年報酬，2017–26", *DAYS], [[name, *[pc(mean[r, "day", v]) for v in range(5)]] for r, name in q.STRATEGIES.items()])}

- **星期幾就占了差別的四到五成。** {q.LARGE:,} 組之間的高低，研究基準有 {explains["Q", "day"]:.0f}%、正式策略有 {explains["E2", "day"]:.0f}% 可以用星期幾解釋。
- **如果週四真的比較好，期待可以高一點。** 小改裡維持週四的有 {int(day.settings["Q", 3, FULL])} 組，中間的研究基準每年 {pc(day.middle["Q", 3, FULL])}，正式策略 {pc(day.middle["E2", 3, FULL])}，都大約九成贏過 0050。
- **從高點回落多少賣，排第二。** 從 10% 放寬到 22%，研究基準每年從 {pc(mean["Q", "trail", 10])} 升到 {pc(mean["Q", "trail", 22])}，正式策略從 {pc(mean["E2", "trail", 10])} 升到 {pc(mean["E2", "trail", 22])}。好處集中在 2024 年以後的大多頭，[第十二輪]({r12})也看過。
- **強哥圖卡上的[停損 10%]({r49})沒有比較好。** 大改裡用 10% 停損的，研究基準平均每年 {pc(mean["Q", "stop", 10])}，用 20% 的是 {pc(mean["Q", "stop", 20])}；正式策略是 {pc(mean["E2", "stop", 10])} 和 {pc(mean["E2", "stop", 20])}。

## 四、照過去的成績挑數字，以後有用嗎？

從大改的 {q.LARGE:,} 組裡，挑出前一段最好的 {q.BEST} 組，看後一段比全部平均多賺多少。

{table(["規則", "用哪一段挑", "看哪一段", "挑的時候每年多", "後來每年多", "固定星期幾再挑，後來每年多"], [[q.STRATEGIES[r.rule], r.past.replace("-", "–"), r.later.replace("-", "–"), f"{num(r.before)} 點", f"{num(r.after)} 點", f"{num(abs(fixed.day[r.rule, r.past]) if abs(fixed.day[r.rule, r.past]) < .05 else fixed.day[r.rule, r.past])} 點"] for r in c.itertuples()])}

- **照事前的標準，算有用。** 四次都比較好，後來平均每年多 {num(c.after.mean())} 點，大約是挑的時候的一半。
- **換一種切法，剩得更少。** 把 15 年隨機分成兩半，用一半挑、看另一半，做 {q.SPLITS} 次。挑的時候每年多 {two.before.min():.0f} 點左右，後來研究基準只多 {num(two.after["Q"])} 點，正式策略 {num(two.after["E2"])} 點。
- **但幾乎全是星期幾的功勞。** 這一段是看過結果後才查的。把星期幾固定再挑，剩 {num(abs(fixed.day.min()))} 到 {num(fixed.day.max())} 點；連「從高點回落多少賣」也固定，剩 {num(fixed.both.min())} 到 {num(fixed.both.max())} 點。
- **所以下一輪只測星期幾。** 停損幾成、幾日均線、幾檔這些，單獨再測沒有意義。

## 五、前面各輪的結論，還能信嗎？

- **一檔一檔比的，影響比較小。** 例如營收有成長比較會漲。這種比法不用停損、檔數和買進順序，看的是同一天所有候選股。不過也都只看週四。
- **比帳戶報酬的，要打折。** 前面都用同一組數字比兩種做法，差幾點可能只是剛好。
- **以後測規則，改成在小改的 {q.SMALL} 組數字上一起比。** 大多數組合都變好才算數，不再只看現行那一組。

"""
    third = f"""## 六、猜測和限制

- **這次幾乎都猜錯。** 只猜對正式策略看不出運氣。我以為研究基準只有一點運氣、換數字也九成贏 0050，結果都不是；也沒想到星期幾最要緊。
- **{q.SMALL + q.LARGE:,} 組用的是同一段歷史，買的股票大半重疊。** 如果整段歷史剛好適合買突破，這輪看不出來。
- **正式策略的 AI 名單是事後挑的。** 換數字量不到這份運氣，所以它的 {pc(near["E2"].middle)} 可能還是偏高。
- **選擇的範圍是我訂的。** 大約是現行的一半到一倍半。
- **核對。** 用現行數字跑，標記和帳戶跟存檔完全相同；把後一段報酬隨機分給別組 {q.SHUFFLES:,} 次，誤判成有用 {wrong} 次；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

**下一步：第六十一輪，週四為什麼比較好？** 用還沒按星期幾看過的非電子股，和每一筆突破來查。如果是巧合，就換成不靠星期幾的做法，例如每天都看。

"""
    links = f"""[事前設計](lin_round60/design.md) · [上一輪]({prior}) · [1,501 組數字](lin_round60/settings.csv) · [每組的結果](lin_round60/results.csv) · [現行的排在哪](lin_round60/spread.csv) · [照過去挑](lin_round60/chosen.csv) · [固定數字再挑](lin_round60/held.csv) · [每個選擇的平均](lin_round60/by_choice.csv) · [每個數字多要緊](lin_round60/weight.csv) · [小改按星期幾分](lin_round60/by_day.csv) · [只改一個數字](lin_round60/alone.csv) · [隨機分兩半](lin_round60/halves.csv) · [每一年](lin_round60/years.csv) · [每檔股票的貢獻](lin_round60/stocks.csv) · [隨機配對](lin_round60/shuffled.csv) · [核對結果](lin_round60/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + second.lstrip("\n") + third + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + spread(d, etf.cagr[FULL]) + MD.render(first) + matters(w, b) + MD.render(second + third + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 60｜換掉我們訂的數字</title><style>'
                                       + STYLE + old.CSS + CSS + MORE + PLOTS + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
