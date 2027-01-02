"""Round 58. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round39_html as old
import research_lin_round58 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round52_html import SAY
from research_lin_round57_html import MORE, num, pc, signed

REPORT = q.OUT.parent / "lin_round58_20261225"
WHO = dict(electronics="電子股", others="非電子股")
KINDS = dict(both="兩種都成長", only_revenue="只有月營收成長", only_margin="只有毛利率、營益率上升", neither="兩種都沒有")
FORMS = dict(now="照舊", add="加上", swap="換掉")
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十二、五十六、五十七輪本機快取。

    python -X utf8 research_lin_round58_fetch.py mops
    python -X utf8 research_lin_round58_fetch.py finmind
    python -I -X utf8 research_lin_round58_fetch.py parse
    python -X utf8 research_lin_round58_fetch.py database
    python -X utf8 research_lin_round58.py prepare
    python -X utf8 research_lin_round58.py check
    python -X utf8 research_lin_round58.py all
    python -X utf8 research_lin_round58.py summary
    python -X utf8 research_lin_round58.py after
    python -I -X utf8 research_lin_round58_audit.py pages
    python -X utf8 research_lin_round58_audit.py
    python -X utf8 research_lin_round58_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round58.py"
"""


def between(r):
    return f"{num(r.low)} 至 {num(r.high)}"


def kinds(s):
    """The four kinds of growth against the average candidate of the same evening, both groups of companies, with 99% ranges."""
    low, high = -2, 3.5
    at = lambda x: f"{100 * (x - low) / (high - low):.1f}%"
    ticks = (-1, 0, 1, 2, 3)
    grid = "".join(f'<u{"" if x else " class=zero"} style="left:{at(x)}"></u>' for x in ticks)
    out = []
    for k, title in KINDS.items():
        marks, values, words = "", "", []
        for who, tag in (("electronics", ""), ("others", "other")):
            r = s.loc[(who, "main", k)]
            assert low < r.low and r.high < high
            marks += f'<s class="{tag}" style="left:{at(r.low)};width:calc({at(r.high)} - {at(r.low)})"></s><em class="{tag}{" no" if r.low < 0 < r.high else ""}" style="left:{at(r.value)}"></em>'
            values += f"<span>{'電子' if who == 'electronics' else '非電子'} {signed(r.value)}</span>"
            words.append(f"{WHO[who]} {signed(r.value)} 點，範圍 {between(r)}")
        out.append(f'<div class="row" title="{title}：{"；".join(words)}"><span>{title}</span><i>{grid}{marks}</i><b>{values}</b></div>')
    axis = "".join(f'<small style="left:{at(x)}">{signed(x, 0) if x else 0}</small>' for x in ticks)
    return ('<figure class="rows" role="img" aria-label="四種成長的股票，之後 40 個交易日比同一天的候選股平均多漲幾點"><figcaption>之後 40 個交易日，比同一天的候選股平均多漲幾點？</figcaption>'
            '<p>上面藍色是電子股，下面橘色是非電子股。圓點是平均，橫條是 99% 範圍；空心的可能只是運氣。</p>' + "".join(out) + f'<div class="row head"><span></span><i>{axis}</i><b></b></div></figure>')


def render(to=REPORT):
    s, v, c, p, g, a, b, x, i, e, n, same, old_marks, fake, audit = (q.read(k) for k in ("stocks", "verdict", "against", "accounts", "gates", "answers", "by_margin", "trades", "invested", "effects", "counts", "agreement", "same_as_before", "fake", "audit"))
    s, v, c, p, g, a = s[s.period == "全部"].set_index(["who", "what", "key"]), v.set_index(["who", "key"]), c.set_index("who"), p.set_index(["rule", "way", "segment"]), g.set_index(["gate", "rule", "way"]), a.iloc[0]
    b, i, n, same = b.set_index(["market", "group", "up"]), i.set_index(["rule", "way", "segment"]).invested, n.set_index(["who", "year"]), same.iloc[0]
    one = lambda who, key, what="main": s.loc[(who, what, key)]
    late = e[e.year >= 2017].set_index(["rule", "year"])
    share = 100 * late.swap_effect["E2", 2025] / late.swap_effect["E2"].sum()
    full = x[x.account == FULL]
    each = {(r, w): (d[w].sum(), (d[w] * d.ret).sum() / d[w].sum()) for r, d in full.groupby("rule") for w in FORMS}
    gone = q.read("breakouts", dtype=dict(stock=str))
    gone = gone[(gone.market == "electronics") & (gone.q >= 2) & (gone.up == 0)].sort_values("ret", ascending=False).drop_duplicates("stock").head(3)
    words = [one(w, "margin", k) for w in WHO for k in ("quarter", "twice", "gross", "operating", "point")]
    level, below, new, later = ([one(w, "margin", k) for w in WHO] for k in ("level", "below", "new", "old"))
    unknown = 100 - n.known
    passed = lambda r, w: int(g.passed.xs((r, w), level=("rule", "way")).sum())
    # what the sentences below say
    assert (a["first"], a["second"], a.electronics, a.others, a.survivors) == ("看不出來", "分不出高下", *["看不出來"] * 3) and (g.decision == "不改").all()
    assert all(one(w, k).low > 0 and one(w, "both").low > 0 and one(w, "neither").high < 0 for w in WHO for k in ("margin", "revenue"))
    assert all(one(w, "both").value > one(w, "only_revenue").value > one(w, "only_margin").value > 0 for w in WHO) and one("others", "only_margin").low > 0 and all(one(w, k).low < 0 for w in WHO for k in ("only_revenue", "only_margin") if (w, k) != ("others", "only_margin"))
    assert all(r.value > .5 for r in words) and all(r.low < 0 < r.high for r in level + below) and max(r.value for r in below) < .2 and abs(new[0].value - later[0].value) < .3 and abs(new[1].value - later[1].value) < .3
    for w in WHO:
        m, r = v.loc[(w, "margin")], v.loc[(w, "revenue")]
        assert m.low < 0 < m.high and m.gain < .6 and m.contexts < 75 and m[[f"gain_{k}" for k in q.SPANS]].min() < 0 and r.verdict == "站得住" and r.contexts >= 75
        assert c.gap[w] < 0 < c.high[w]
    assert [passed(*k) for k in (("Q", "add"), ("Q", "swap"), ("E2", "add"), ("E2", "swap"))] == [1, 1, 1, 2]
    assert p.more["E2", "swap", FULL] == max(p.more[r, w, FULL] for r in q.STRATEGIES for w in FORMS) and p.more["E2", "swap", "2012-16"] < -4 and g.passed["多數順序賺更多", "E2", "swap"] and 60 < share < 70 and g.second["換名單也有用", "E2", "swap"] < 0
    assert all(each[r, "add"][0] < each[r, "now"][0] - 40 and each[r, "add"][1] > each[r, "now"][1] and i[r, "add", FULL] < i[r, "now", FULL] - 2 for r in q.STRATEGIES)
    assert b.ret["electronics", "all", 0] > 2 and b.low["electronics", "all", 0] > 0 and list(gone.name) == ["天鈺", "神盾", "祥碩"] and gone.ret.min() > 150
    assert 5 < unknown["electronics"].loc[2012:2014].min() and unknown["electronics"].loc[2012:2014].max() < 14 and unknown["electronics"].loc[2015:].max() < 1 and 8 < unknown["others"].min() and unknown["others"].max() < 15
    assert old_marks.gap.max() == 0 and fake.groupby("who").out.sum().max() <= 10 and audit.same.all()
    prior = next(q.OUT.parent.glob("lin_round57_2026*.md")).name
    r52 = next(q.OUT.parent.glob("lin_round52_2026*.md")).name
    two = lambda k, what="main": " 點和 ".join(num(one(w, k, what).value) for w in WHO) + " 點"
    start = f"""# 第五十八輪｜毛利率、營益率一起上升的股票比較會漲，但放進規則沒有多賺

2026 年 12 月 25 日 · 台灣電子股和非電子股，2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**強哥說對一半。** 他說{SAY("月增、年增不算基本面", "7w9q4gPdaQE", 1387)}，{SAY("要看毛利率和營益率有沒有真的成長", "7w9q4gPdaQE", 1363)}。資料說，毛利率和營益率一起上升的股票確實比較會漲，但月營收成長的也一樣會漲。

- **差多少？** 其他條件一樣時，之後 40 個交易日，毛利率和營益率都上升的，電子股和非電子股平均多漲 {two("margin")}；月營收成長的多漲 {two("revenue")}。
- **兩種都沒成長的最該避開。** 比同一天的候選股平均少漲 {num(-one("electronics", "neither").value)} 到 {num(-one("others", "neither").value)} 點。
- **兩套規則都不改。** 把它加進規則，平均每年只多 {num(v.gain["electronics", "margin"])} 點（電子股）和 {num(v.gain["others", "margin"])} 點（非電子股），都可能只是運氣。四種改法都沒過關。
- **以後不再拿毛利率、營益率當買進條件測。**

"""
    first = f"""## 一、怎麼測

- **上升。** 最新一季的毛利率和營益率，兩個都比去年同一季高。毛利率是營收扣掉製造成本後剩幾成，營益率再扣掉管銷和研發。
- **什麼時候算知道。** 官方規定的公布期限過了，隔天才能用。例如第三季是 11 月 14 日。
- **候選股。** 每週四收盤時，成交金額夠大、隔天買得到的股票。電子股和非電子股分開看。
- **資料可靠。** 專案資料庫和公開資訊觀測站比過 {same.quarters:,.0f} 筆季報，{pc(same.equal)} 相差不到 0.02 個百分點；有沒有上升，{pc(same.same_rise)} 的判定相同。資料庫到 2012 年只有母公司單獨的報表，所以那幾年改用官方的合併報表。

## 二、一檔一檔比：兩種成長都有用

隔天開盤買進，抱 40 個交易日，未扣成本。只看加權指數在季線上的週四。

{table(["比候選股平均多漲幾點（99% 範圍）", *WHO.values()], [[title, *[f"{signed(one(w, k).value)}（{between(one(w, k))}）" for w in WHO]] for k, title in KINDS.items()])}

- **換個說法也一樣。** 改和上一季比、連續兩季都上升、只看毛利率、只看營益率、兩個都要升 1 點以上，好處都還在，{num(min(r.value for r in words))} 到 {num(max(r.value for r in words))} 點。
- **毛利率高看不出好處，要上升才有。** 毛利率排在前三分之一的公司，電子股多漲 {num(level[0].value)} 點，非電子股少漲 {num(-level[1].value)} 點，都可能只是運氣。
- **大盤在季線下時，也看不出好處。** 只多漲 {num(below[0].value)} 點和 {num(below[1].value)} 點。

## 三、放進帳戶：看不出來

把「毛利率和營益率都上升才買」當成第八條規則，加進[第五十二輪]({r52})的七條，{2 ** len(q.RULES)} 種搭配全部跑過。

{table(["規則", "帳戶每年多幾點", "變好的搭配", "一檔一檔比，多漲幾點", "判定"], [[f"{WHO[w]}，{name}", f"{num(v.gain[w, k])}（{num(v.low[w, k])} 至 {num(v.high[w, k])}）", f"{v.contexts[w, k]:.0f}%", f"{num(v.stock[w, k])}（{num(v.stock_low[w, k])} 至 {num(v.stock_high[w, k])}）", v.verdict[w, k]] for w in WHO for k, name in (("margin", "毛利率和營益率上升"), ("revenue", "月營收成長"))])}

- **毛利率這條沒過。** 要三個時期都多賺，而且至少 75% 的搭配變好。它兩項都沒達到。
- **比月營收有用嗎？分不出高下。** 月營收那條每年多貢獻 {num(-c.gap["electronics"])} 點和 {num(-c.gap["others"])} 點，但範圍都包含零。

"""
    second = f"""## 四、兩套規則試四種改法，都沒過關

「加上」是月營收和毛利率、營益率都要成長才買。「換掉」是只看毛利率和營益率，不看月營收。

{table(["每年報酬，已扣成本", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔，2017–26"], [[f"{name}，{FORMS[w]}", *[pc(p.cagr[r, w, k]) for k in SPANS], pc(p.mdd[r, w, FULL])] for r, name in q.STRATEGIES.items() for w in FORMS])}

{table(["五項標準", "要達到", *[f"{name}，{FORMS[w]}" for name in q.STRATEGIES.values() for w in ("add", "swap")]], [[gate, need, *[f"{show(g.value[gate, r, w])} {'✓' if g.passed[gate, r, w] else '✗'}" for r in q.STRATEGIES for w in ("add", "swap")]] for gate, need, show in (("多數順序賺更多", "2017–26 年至少 75%", pc), ("三個時期都沒有少賺", "最差的一期不是負的", lambda z: f"{signed(z)} 點"), ("回檔沒有變深", "最多深 1 點", lambda z: f"深 {num(-z)} 點" if z < 0 else f"淺 {num(z)} 點"), ("不是碰巧", "贏過 95% 的隨機刪除", pc), ("換名單也有用", "至少 80% 的名單變好", pc))])}

**正式策略「換掉」最好看，但不採用。** 2017 年以後每年多 {num(p.more["E2", "swap", FULL])} 點，可是 2012–16 年每年少 {num(-p.more["E2", "swap", "2012-16"])} 點，最大回檔深 {num(-g.value["回檔沒有變深", "E2", "swap"])} 點，換 500 份名單只有 {g.value["換名單也有用", "E2", "swap"]:.0f}% 變好。多賺的約三分之二來自 2025 年。

## 五、挑得比較準，帳戶為什麼沒有多賺？

這一段是看過結果後才查的，照現行賣法，扣成本後。

{table(["每個帳戶平均，2017–26", "每筆賺", "買進筆數", "錢放在股票裡的比例"], [[f"{name}，{FORMS[w]}", pc(each[r, w][1]), f"{each[r, w][0]:.0f}", f"{i[r, w, FULL]:.0f}%"] for r, name in q.STRATEGIES.items() for w in ("now", "add")])}

- **刪掉的也會賺。** 2012 到 2026 年，營收成長的電子股突破裡，毛利率和營益率沒有一起上升的，每筆平均還是賺 {pc(b.ret["electronics", "all", 0])}；一起上升的是 {pc(b.ret["electronics", "all", 1])}。不買，錢就常常閒著。
- **有些飆股，財報還沒轉好就先漲了。** 賺一倍以上的突破，一起上升的有 {b.doubled["electronics", "all", 1]} 筆，沒有的也有 {b.doubled["electronics", "all", 0]} 筆，例如{"、".join(f"{r.name}（{int(r.day[:4])} 年 {int(r.day[5:7])} 月，賺 {r.ret:.0f}%）" for r in gone.itertuples(index=False))}。強哥自己也說，{SAY("股價會領先基本面", "7w9q4gPdaQE", 806)}。

**可以怎麼用。** 自己挑股票時，月營收和毛利率都沒成長的先跳過。這是參考，沒有寫進規則；兩套規則本來就只買月營收成長的。

## 六、猜測和限制

- **三題都猜對，但原因猜錯。** 我事前猜帳戶看不出好處、贏不了月營收、四種改法都過不了，理由是財報太晚公布。結果一檔一檔比，好處還在，期限過後四週內買和更晚買也差不多。真正的原因在第五節。
- **公司常提早公布，那幾天的漲跌量不到。** 這輪一律等到期限過了才算知道。
- **有些股票查不到毛利率，就不買。** 電子股在 2012 到 2014 年有 {unknown["electronics"].loc[2012:2014].min():.0f}% 到 {unknown["electronics"].loc[2012:2014].max():.0f}%，多半是後來下市的；只看今天還上市的，判定一樣。非電子股一直有一成左右，多半是金融股。
- **只看兩個比率。** 他也常拿{SAY("產能", "-E9cHDS6Grg", 1157)}和{SAY("訂單", "4M-WlVG-qsg", 1176)}當理由，這輪沒測。
- **核對。** 不加毛利率時，抽查八種搭配，和第五十二、五十七輪完全相同；拿隨機標記代替毛利率，兩群各試 {q.SETS} 次，各誤判 {int(fake.groupby("who").out.sum().max())} 次；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

**下一步：第五十九輪，測月營收要成長多少才買。** 兩套規則都要求近三個月合計比去年同期多 20%。這個數字是我們訂的，強哥沒說過；第五十二輪事後補查，發現門檻低一點可能更好，要正式驗證。

"""
    links = f"""[事前設計](lin_round58/design.md) · [上一輪]({prior}) · [一檔一檔比](lin_round58/stocks.csv) · [八條規則](lin_round58/verdict.csv) · [和月營收比](lin_round58/against.csv) · [帳戶](lin_round58/accounts.csv) · [五項標準](lin_round58/gates.csv) · [換名單](lin_round58/lists.csv) · [每一筆突破](lin_round58/breakouts.csv) · [有沒有上升差多少](lin_round58/by_margin.csv) · [買賣差在哪](lin_round58/trades.csv) · [錢在不在股票裡](lin_round58/invested.csv) · [資料庫和官方比](lin_round58/agreement.csv) · [隨機標記](lin_round58/fake.csv) · [核對結果](lin_round58/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + second + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + kinds(s) + MD.render(first + second + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 58｜毛利率、營益率</title><style>'
                                       + STYLE + old.CSS + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
