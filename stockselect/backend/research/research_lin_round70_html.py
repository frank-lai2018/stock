"""Round 70. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round39_html as old
import research_lin_round70 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, signed
from research_lin_round64_html import THREE

REPORT = q.OUT.parent / "lin_round70_20261225"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
LOW, HIGH, TICKS = -3., 4., (-2, 0, 2)
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
ONE = "\n.one .row s,.one .row s.other{top:20px}.one .row i em,.one .row i em.other{top:19px}"          # one mark per row, in its middle
GATE_ORDER = ("大多數數字都賺更多", "三個時期都沒有少賺", "回檔沒有變深", "不是碰巧", "換一群股票也有用", "贏過隨便挑一段")

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十七、六十到六十三、六十七輪本機快取。

    python -X utf8 research_lin_round70.py index
    python -X utf8 research_lin_round70.py accounts --workers 4
    python -X utf8 research_lin_round70.py summary
    python -X utf8 research_lin_round70_audit.py
    python -X utf8 research_lin_round70_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round70.py"
"""


def when(start, end):
    return f"年前 {-start}–{-end + 1} 天" if end <= 0 else f"年後 {start + 1}–{end} 天"


def picture(profile):
    """Mean gain of TAIEX in every twenty trading days around the holidays."""
    at = lambda x: f"{100 * (x - LOW) / (HIGH - LOW):.1f}%"
    grid, out = "".join(f'<u{"" if x else " class=zero"} style="left:{at(x)}"></u>' for x in TICKS), []
    for r in profile.itertuples():
        assert LOW < r.mean < HIGH
        a, b = sorted((r.mean, 0.))
        tag = "" if -60 <= r.start < 0 else "other"
        out.append(f'<div class="row" title="{when(r.start, r.end)}：平均 {signed(r.mean)}%，{r.years} 次裡 {r.up} 次漲"><span>{when(r.start, r.end)}</span><i>{grid}<s class="{tag}" style="left:{at(a)};width:calc({at(b)} - {at(a)})"></s><em class="{tag}" style="left:{at(r.mean)}"></em></i><b><span>{signed(r.mean)}%</span></b></div>')
    axis = "".join(f'<small style="left:{at(x)}">{signed(x, 0) + "%" if x else 0}</small>' for x in TICKS)
    return ('<figure class="rows one" role="img" aria-label="農曆年前後，加權指數每 20 個交易日平均漲跌"><figcaption>農曆年前後，大盤每 20 個交易日平均漲多少？</figcaption>'
            '<p>加權指數，2000 到 2026 年 27 次農曆年的平均。藍色是強哥說的那一段：從 11 月到封關日。</p>'
            + "".join(out) + f'<div class="row head"><span></span><i>{axis}</i><b></b></div></figure>')


def claim_rows(c):
    x = c.set_index("length")
    return [[f"{name}（年前 {n} 個交易日）", f"{signed(x['mean'][n])}%", f"{signed(x.usual[n])}%", f"{x.up[n]}／{x.years[n]}", f"{num(100 * x.above[n])}%", x.answer[n]] for n, name in q.CLAIMS.items()]


def extra_rows(e):
    x, rows = e.set_index(["years_of", "length"]), []
    for name in dict.fromkeys(e.years_of):
        rows.append([name.replace("2000-2011", "2000–2011 年").replace("2012-2026", "2012–2026 年"), *[c for n in q.CLAIMS for r in [x.loc[(name, n)]] for c in (f"{signed(r['mean'])}%（{int(r.up)}／{int(r.years)} 次漲）", f"{signed(r.usual)}%", f"{num(100 * r.above)}%")]])
    return rows


def stock_rows(s):
    x = s.set_index(["who", "under_season", "near"])
    return [[f"{'季線下' if under else '季線上'}，{'年前 40 天' if near else '其他時候'}", *[c for who in ("Q", "others") for r in [x.loc[(who, under, near)]] for c in (f"{num(r.gain)}%", f"{r.win:.0f}%")], f"{x.loc[('Q', under, near), 'winters']}"] for under in (False, True) for near in (True, False)]


def account_rows(against):
    x, rows = against.set_index(["way", "base", "who", "segment"]), []
    for who in WHO_NAME:
        for rule in q.RULES:
            full = x.loc[(rule, "now", who, FULL)]
            rows.append([f"{WHO_NAME[who]}，{q.WAYS[rule]}", *[f"{signed(x.loc[(rule, 'now', who, p), 'cagr'])} 點" for p in SPANS], f"{signed(full.mdd)} 點", f"{full.better:.0f}%"])
    return rows


def gate_rows(gates):
    x, rows = gates.set_index(["rule", "who", "gate"]).sort_index(), []
    combos = [(r, w) for r in q.RULES for w in ("Q", "E2")]
    for g in GATE_ORDER:
        text = (lambda v: f"{num(v)}%") if g in ("大多數數字都賺更多", "不是碰巧") else (lambda v: f"{signed(v, 2)} 點")
        rows.append([g, *[f"{text(x.loc[(r, w, g), 'value'])}（{'過' if x.loc[(r, w, g), 'passed'] else '沒過'}）" for r, w in combos]])
    return [*rows, ["通過項數", *[f"{int(gates[(gates.rule == r) & (gates.who == w)].passed.sum())}／6" for r, w in combos]]]


def year_rows(y):
    """The winters that started like this one: TAIEX below its season line 20 days before the last day."""
    return [[str(r.year), str(r.last)[:10], f"{signed(r.before_20)}%", f"{signed(r.after)}%"] for r in y[y.under_season].itertuples()]


def render(to=REPORT):
    claims, fake, extra, profile, today, stocks, holidays, years, gates, against, by_length, touched, same_b, audit = (q.read(n) for n in ("claims", "fake", "extra", "profile", "today", "stocks", "holidays", "years", "gates", "against", "by_length", "touched", "same_as_before", "audit"))
    c, e, a, t = claims.set_index("length"), extra.set_index(["years_of", "length"]), against.set_index(["way", "base", "who", "segment"]), today.iloc[0]
    n, v, s = by_length.set_index(["way", "base", "who", "segment", "length"]).sort_index(), touched.set_index(["who", "way", "account", "length"]), stocks.set_index(["who", "under_season", "near"])
    d = lambda who, p=FULL, col="cagr", way="both", base="now": a.loc[(way, base, who, p), col]
    g = gates.set_index(["rule", "who", "gate"])
    passed = {(r, w): int(gates[(gates.rule == r) & (gates.who == w)].passed.sum()) for r in q.RULES for w in ("Q", "E2")}
    p, change = profile.set_index("start")["mean"], years[years.who == "Q"].set_index("year").eval("both - now")

    # every sentence below is checked here against the saved tables
    assert c.answer[20] == "看不出來" and c.answer[60] == "說對了" and holidays.agrees.all() and len(holidays) == 27
    assert e.loc[("拿掉年前漲最多的三年", 60), "above"] > .05 and e.loc[("一開始在季線下", 60), "above"] < .02 and e.loc[("一開始在季線下", 20), "above"] < .01
    assert min(p[-60], p[-40], p[-20]) > 2 and max(abs(p[k]) for k in (-120, -100, -80, 40, 60, 80, 100)) < 1.4 and 1.5 < min(p[0], p[20])
    assert all(s.loc[("Q", u, True), "gain"] > 2 * s.loc[("Q", u, False), "gain"] for u in (False, True)) and all(s.loc[("others", u, True), "gain"] > s.loc[("others", u, False), "gain"] for u in (False, True))
    assert passed == {("both", "Q"): 5, ("both", "E2"): 4, ("buy", "Q"): 1, ("buy", "E2"): 1} and list(gates[(gates.rule == "both") & (gates.who == "Q") & ~gates.passed].gate) == ["換一群股票也有用"] and list(gates[(gates.rule == "both") & (gates.who == "E2") & ~gates.passed].gate) == ["不是碰巧", "換一群股票也有用"]
    assert all(d(w, x) > .8 for w in ("Q", "E2") for x in SPANS) and -.05 < d("others", "2012-16") < 0 and d("others") > 1.5 and all(d(w, col="mdd") >= 0 for w in WHO_NAME)
    assert all(d(w, way="both_random") < -.2 and d(w, col="mdd", way="both_random") < -2 for w in ("Q", "E2")) and all(abs(d(w, way="buy")) < .2 for w in ("Q", "E2"))
    assert ((change > .05).sum(), (change < -.05).sum()) == (11, 2) and n.loc[("both", "now", "Q", "2024-26", 60), "cagr"] < 0 < n.loc[("both", "now", "Q", "2024-26", 40), "cagr"] and all(n.loc[("both", "now", w, FULL, k), "cagr"] > 0 for w in ("Q", "E2") for k in q.LENGTHS)
    assert t.close < t.season and fake.right.max() <= 6 and same_b.gap.max() < 1e-6 and audit.same.all()

    r43, r57, r62, r67 = (next(q.OUT.parent.glob(f"lin_round{k}_2026*.md")).name for k in (43, 57, 62, 67))
    said = "https://www.youtube.com/watch?v={}&t={}s"
    start = f"""# 第七十輪｜農曆年前真的比較會漲；但「年前不看大盤」差一關沒過，先不改

2026 年 12 月 25 日 · 加權指數 2000 到 2026 年、台灣股票 2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**強哥說從 11 月到農曆年前都是紅包行情，這句說對了。但把「年前不看大盤，照買不躲」放進帳戶，研究基準六項標準過五項，正式策略過四項，照事前寫定的規則不改。**

- **大盤從 11 月抱到年前，27 年裡 {c.up[60]} 年漲。** 封關前 60 個交易日平均漲 {num(c["mean"][60])}%，同一年隨便抱 60 天平均漲 {num(c.usual[60])}%。只看 1 月（封關前 20 天）平均漲 {num(c["mean"][20])}%，還不能排除碰巧。
- **放進帳戶有幫助，但不大。** 年前 20 到 60 天不看大盤，2017 到 2026 年研究基準每年多 {num(d("Q"))} 點，正式策略每年多 {num(d("E2"))} 點，最大回檔沒有變深。
- **沒過的那一關很接近。** 換成非電子股，2012 到 2016 年每年差 {num(d("others", "2012-16"), 2)} 點，等於沒有差別；2017 年以後則多 {num(d("others"))} 點。正式策略還多一項沒過：不能排除碰巧（{num(g.loc[("both", "E2", "不是碰巧"), "value"])}%，標準是低於 5%）。
- **現在怎麼做。** {str(t.day)[:10]} 加權收 {t.close:,.0f}，在季線 {t.season:,.0f} 下面，規則照舊不買。2027 年 2 月 1 日封關，還有 {int(t.days_left)} 個交易日。

"""
    first = f"""## 一、他說了什麼，怎麼測

- **原話的意思。** 11 月 16 日說從現在到農曆年前都有紅包（[直播片段]({said.format("k2d8q2Evv4A", 837)})）；11 月 18 日說年前這一波，有錢隨時可以買（[直播片段]({said.format("4UYg4oMWS8w", 950)})）；11 月 30 日標題寫「紅包列車趕快上車」（[直播]({said.format("gtUHA2IGYWo", 0)})）；12 月 24 日說照樣看多（[直播片段]({said.format("c0VDMMmdL4Q", 1274)})）。
- **封關日**是農曆初一之前最後一個交易日。**年前 N 天**是封關日往前數 N 個交易日。
- **大盤怎麼比。** 大盤長期本來就會漲，所以和同一年隨便挑的一天比，重複 10,000 次。隨便挑也能達到的機會不到 5%，才算說對了。
- **放進帳戶。** 用[第六十二輪]({r62})的 500 組數字和五個星期幾，年前 20、40、60 天平均分給各組。對照是同一年隨便挑一段一樣長的日子，做一樣的事。

## 二、大盤：從 11 月抱到年前，說對了

{table(["說法", "27 年平均", "同一年隨便挑", "上漲年數", "隨便挑也能達到的機會", "這句話"], claim_rows(claims))}

- **比較像「冬天行情」，不是年前最後幾天特別。** 封關前 60 天分成三段，每段都漲 {num(min(p[-60], p[-40], p[-20]))}% 到 {num(max(p[-60], p[-40], p[-20]))}%；開紅盤以後 40 天也還在漲。其他時候的 20 天，平均都在正負 1.4% 以內。
- **有一部分靠幾年大漲。** 拿掉漲最多的三年（2000、2002、2026 年），60 天平均還有 {num(e.loc[("拿掉年前漲最多的三年", 60), "mean"])}%，但就不能排除碰巧了。
- **像現在這樣在季線下的年份也漲。** 封關前 20 天時加權在季線下的有 {int(e.loc[("一開始在季線下", 20), "years"])} 年，{int(e.loc[("一開始在季線下", 20), "up"])} 年漲，平均 {num(e.loc[("一開始在季線下", 20), "mean"])}%；同樣在季線下的其他日子，之後 20 天平均 {signed(e.loc[("一開始在季線下", 20), "usual"])}%。這是看到結果以後才補看的，只當參考。

{table(["事後補看", "年前 20 天", "同樣情況隨便挑", "碰巧的機會", "年前 60 天", "同樣情況隨便挑", "碰巧的機會"], extra_rows(extra))}

## 三、個股：年前買的突破股漲比較多

{table(["突破又有營收成長的股票，抱 40 個交易日", "電子股平均", "賺錢比例", "非電子股平均", "賺錢比例", "有幾年"], stock_rows(stocks))}

- 季線下、年前 40 天買的電子股平均漲 {num(s.loc[("Q", True, True), "gain"])}%，其他時候只有 {num(s.loc[("Q", True, False), "gain"])}%。但這只有 {int(s.loc[("Q", True, True), "stocks"])} 筆，集中在 {int(s.loc[("Q", True, True), "winters"])} 個冬天。

## 四、放進 500 組帳戶：差一關

{table(["500 組的中間值", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔差，2017–26", "變好的組，2017–26"], account_rows(against))}

{table(["事前標準", "年前不看大盤，研究基準", "年前不看大盤，正式策略", "年前照買該賣照賣，研究基準", "年前照買該賣照賣，正式策略"], gate_rows(gates))}

- **好處來自大盤轉弱時不賣、照買。** 如果加權和電子股都跌破季線時照舊全賣，兩套每年的差別就不到 0.2 點。
- **年前確實特別。** 同一年隨便挑一段不看大盤，研究基準每年反而少 {num(-d("Q", way="both_random"))} 點，最大回檔深 {num(-d("Q", col="mdd", way="both_random"))} 點。
- **不是只靠一兩年。** 研究基準 15 年裡有 {(change > .05).sum()} 年多賺、{(change < -.05).sum()} 年少賺，其餘沒有差別。
- **三種天數都有幫助，但不穩。** 2017 到 2026 年，研究基準用 20、40、60 天每年各多 {num(n.loc[("both", "now", "Q", FULL, 20), "cagr"])}、{num(n.loc[("both", "now", "Q", FULL, 40), "cagr"])}、{num(n.loc[("both", "now", "Q", FULL, 60), "cagr"])} 點；只看 2024 年以後，60 天反而少 {num(-n.loc[("both", "now", "Q", "2024-26", 60), "cagr"])} 點。

## 五、猜測和限制

- **猜錯的。** 原本以為大盤兩句都看不出來，結果 60 天那句說對了；原本以為帳戶差距很小，結果研究基準只差一關。**猜對的。** 1 月那句看不出來，六項沒有全過。
- **為什麼不破例。** 標準是算之前寫定的，差一點就放行，以後每一輪都能放行。農曆年前的天數也不再換數字重測。
- **接下來可以看的。** 2027 年的年前是還沒發生的一次，2 月 1 日封關後可以回頭對照。只有一次，不會單獨改變結論。
- **限制。** 農曆年只有 27 次，個股只有 15 次。加權指數不含股息。[第六十七輪]({r67})測過全年都不看大盤，最大回檔會深很多，所以這一輪的結果不能推到其他時候。正式策略的 AI 名單是事後挑的。
- **核對。** 27 次封關日和交易日曆裡最長的冬季休市全部對得上；把封關日換成隨便一天做 1,000 個假世界，誤判「說對了」的比例最高 {num(fake.right.max())}%，沒有超過事前訂的 6%；資料庫沒有的下市公司用公開資料補上（方法同[第四十三輪]({r43})），非電子股的範圍同[第五十七輪]({r57})；現行規則重跑 {int(same_b.runs.sum())} 種情況，和第六十二、六十三輪存檔相同；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

"""
    links = """[事前設計](lin_round70/design.md) · [封關日](lin_round70/holidays.csv) · [兩個說法](lin_round70/claims.csv) · [假世界](lin_round70/fake.csv) · [每一年](lin_round70/each_year.csv) · [事後補看](lin_round70/extra.csv) · [農曆年前後每 20 天](lin_round70/profile.csv) · [現在](lin_round70/today.csv) · [突破股](lin_round70/stocks.csv) · [500 組數字](lin_round70/settings.csv) · [每組帳戶結果](lin_round70/results.csv) · [每年成長](lin_round70/years.csv) · [六項標準](lin_round70/gates.csv) · [帳戶差距](lin_round70/against.csv) · [按天數分](lin_round70/by_length.csv) · [改動多少](lin_round70/touched.csv) · [和前輪存檔核對](lin_round70/same_as_before.csv) · [獨立核對](lin_round70/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(profile) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                       "<title>強哥研究 70｜農曆年前比較會漲嗎？</title><style>" + STYLE + old.CSS + CSS + MORE + THREE + ONE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
