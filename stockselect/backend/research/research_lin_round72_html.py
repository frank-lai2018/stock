"""Round 72. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import pandas as pd

import research_lin_round39_html as old
import research_lin_round72 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, signed
from research_lin_round64_html import THREE

REPORT = q.OUT.parent / "lin_round72_20261225"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
LOW, HIGH, TICKS = -21., 21., (-10, 0, 10)
PERIODS = (("2005–2008", (2004, 2008)), ("2009–2012", (2009, 2012)), ("2013–2016", (2013, 2016)), ("2017–2021", (2017, 2021)), ("2022–2026", (2022, 2026)))
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
ONE = "\n.one .row s,.one .row s.other{top:20px}.one .row i em,.one .row i em.other{top:19px}"          # one mark per row, in its middle
GATE_ORDER = ("大多數數字都賺更多", "三個時期都沒有少賺", "回檔沒有變深", "不是碰巧", "換一群股票也有用", "贏過換個時間")

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十七、六十到六十三、六十七、七十一輪本機快取。fetch 會抓公開資料。

    python -X utf8 research_lin_round72.py fetch
    python -X utf8 research_lin_round72.py index
    python -X utf8 research_lin_round72.py accounts --workers 4
    python -X utf8 research_lin_round72.py summary
    python -X utf8 research_lin_round72_audit.py
    python -X utf8 research_lin_round72_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round72.py"
"""


def picture(each):
    """Every time foreign investors had sold like mad: the index in the twenty days after it."""
    x = each[(each.claim == "mad") & each.after_20.notna()]
    at = lambda v: f"{100 * (v - LOW) / (HIGH - LOW):.1f}%"
    assert x.after_20.between(LOW, HIGH).all()
    grid, out = "".join(f'<u{"" if v else " class=zero"} style="left:{at(v)}"></u>' for v in TICKS), []
    for name, some in PERIODS:
        g = x[x.day.dt.year.between(*some)]
        dots = "".join(f'<em class="{"" if v.after_20 > 0 else "other"}" style="left:{at(v.after_20)}" title="{v.day.date()}：之後 20 個交易日 {signed(v.after_20)}%"></em>' for v in g.itertuples())
        out.append(f'<div class="row"><span>{name}</span><i>{grid}{dots}</i><b><span>{(g.after_20 > 0).sum()}／{len(g)} 次漲</span></b></div>')
    axis = "".join(f'<small style="left:{at(v)}">{signed(v, 0) + "%" if v else 0}</small>' for v in TICKS)
    return ('<figure class="rows one" role="img" aria-label="每次外資賣到瘋之後 20 個交易日，加權指數的漲跌"><figcaption>外資賣到瘋之後，大盤 20 個交易日漲還是跌？</figcaption>'
            '<p>加權指數，2005 到 2026 年，每一點是一次外資賣到瘋。藍色是漲，橘色是跌。</p>'
            + "".join(out) + f'<div class="row head"><span></span><i>{axis}</i><b></b></div></figure>')


def claim_rows(c):
    return [[q.CLAIMS[r.claim], f"{r.up}／{r.times}", f"{signed(r.mean)}%", f"{signed(r.usual)}%", f"{num(100 * r.above, 0)}%", r.answer] for r in c.itertuples()]


def extra_rows(x):
    x = x.set_index(["claim", "name"])
    cell = lambda k, name: [f"{signed(x.loc[(k, name), 'mean'])}%（{int(x.loc[(k, name), 'times'])} 次）", f"{signed(x.loc[(k, name), 'usual'])}%"]
    return [[name, *[v for k in q.CLAIMS for v in cell(k, name)]] for name in ("抱 5 天", "抱 60 天", "2004–2011 年", "2012–2026 年", "加權在季線下", "和同一年隨便哪一天比")]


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
        text = (lambda v: f"{num(v)}%") if g in ("大多數數字都賺更多", "不是碰巧") else (lambda v: "差不到 0.1 點，偏少" if -.05 < v < 0 else f"{signed(v)} 點")
        rows.append([g, *[f"{text(x.loc[(r, w, g), 'value'])}（{'過' if x.loc[(r, w, g), 'passed'] else '沒過'}）" for r, w in combos]])
    return [*rows, ["通過項數", *[f"{int(gates[(gates.rule == r) & (gates.who == w)].passed.sum())}／6" for r, w in combos]]]


def render(to=REPORT):
    source, claims, fake, each, extra, today, gates, against, by_length, touched, same_b, audit = (q.read(n) for n in ("same_source", "claims", "fake", "each_time", "extra", "today", "gates", "against", "by_length", "touched", "same_as_before", "audit"))
    each["day"] = pd.to_datetime(each.day)
    c, x, a, t = claims.set_index("claim"), extra.set_index(["claim", "name"]), against.set_index(["way", "base", "who", "segment"]), today.iloc[0]
    d = lambda who, p=FULL, col="cagr", way="mad", base="now": a.loc[(way, base, who, p), col]
    n = by_length.set_index(["way", "base", "who", "segment", "length"]).sort_index()
    passed = {(r, w): int(gates[(gates.rule == r) & (gates.who == w)].passed.sum()) for r in q.RULES for w in ("Q", "E2")}
    last = each[each.claim == "record"].sort_values("day").iloc[-1]
    turned = each[each.claim == "turn"].before.mean()

    # every sentence below is checked here against the saved tables
    assert set(claims.answer) == {"看不出來"} and c["mean"]["mad"] < 0 < c.usual["mad"] and abs(c["mean"]["turn"] - c.usual["turn"]) < .05 and c["mean"]["record"] > c.usual["record"]
    assert (source.differ == 0).all() and (source.missing == 0).all() and fake.right.max() <= 4 and same_b.gap.max() < 1e-6 and audit.same.all()
    assert t.close < t.season and t.since_mad > 20 and str(last.day)[:10] == "2026-10-15" and last.net < -3000 and last.after_20 < -10
    assert x.loc[("record", "2004–2011 年"), "mean"] > 4 and x.loc[("record", "2012–2026 年"), "mean"] < 0 and x.loc[("mad", "和同一年隨便哪一天比"), "mean"] < x.loc[("mad", "和同一年隨便哪一天比"), "usual"]
    assert not any(passed.values()) and not gates.passed.any()
    assert all(d(w, way=r) < 0 and d(w, col="mdd", way=r) < -4 for r in q.RULES for w in ("Q", "E2")) and d("Q") < -3 and d("E2") < -1.5
    assert all(d(w, "2024-26") < -6 for w in ("Q", "E2")) and d("E2", "2012-16") > 2 and min(d(w, "2012-16", way="turn") for w in ("Q", "E2")) > 2 and max(d(w, "2024-26", way="turn") for w in ("Q", "E2")) < -2
    assert max(d(w, base="mad_random") for w in ("Q", "E2")) < -1 and abs(d("Q", way="turn", base="turn_random")) < .05 and d("E2", way="turn", base="turn_random") < -1
    assert all(n.loc[(r, "now", w, FULL, k), "cagr"] < 0 for r in q.RULES for w in ("Q", "E2") for k in q.LENGTHS)
    r21, r43, r57, r62, r70, r71 = (next(q.OUT.parent.glob(f"lin_round{k}_2026*.md")).name for k in (21, 43, 57, 62, 70, 71))
    said = "https://www.youtube.com/watch?v={}&t={}s"
    days = source.set_index("source").days
    start = f"""# 第七十二輪｜外資賣到瘋不是底部訊號；照這樣進場，賺更少、跌更深

2026 年 12 月 25 日 · 加權指數與外資買賣超 2004 年 4 月到 2026 年 12 月 24 日、台灣股票 2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**強哥說外資瘋狂連續賣，就是最明確的底部訊號；外資由賣轉買，台股就會止跌。22 年的紀錄兩句都看不出來。放進帳戶，兩種做法在兩套規則都少賺、最大回檔更深，六項標準一項都沒過。規則不改，大盤照舊只看季線。**

- **外資賣到瘋，不是底部訊號。** {c.times["mad"]} 次之後，大盤 20 個交易日平均 {signed(c["mean"]["mad"])}%；同一年、跌得差不多的日子是 {signed(c.usual["mad"])}%。
- **外資轉買，也不代表止跌。** 轉買第三天之後，20 天平均漲 {num(c["mean"]["turn"])}%，漲得差不多的日子也漲 {num(c.usual["turn"])}%。
- **「彎腰撿便宜」這次就失靈。** 今年 10 月 15 日外資賣超 {-last.net:,.0f} 億，創史上最大，之後 20 天大盤跌了 {num(-last.after_20)}%。
- **照著進場，賺更少、跌更深。** 2017 到 2026 年，外資賣到瘋就進場，研究基準每年少 {num(-d("Q"))} 點，正式策略少 {num(-d("E2"))} 點，最大回檔各深 {num(-d("Q", col="mdd"))} 和 {num(-d("E2", col="mdd"))} 點。
- **現在怎麼做。** 最近一次外資賣到瘋是 11 月 10 日。12 月 24 日加權收 {t.close:,.0f}，還在季線 {t.season:,.0f} 下面，照舊不買。

"""
    first = f"""## 一、他說了什麼，怎麼測

- **原話的意思。** 外資像瞎了一樣瘋狂連續賣，就是最明確的底部訊號（[12 月 11 日]({said.format("TXY6BaXewmo", 1088)})）；外資由賣轉買，台股就會止跌（[同一場]({said.format("TXY6BaXewmo", 1041)})）；10 月 15 日的標題是「外資史上第一大賣超 台股彎腰撿便宜」（[直播片段]({said.format("6V_youPkAeQ", 91)})）。
- **外資賣到瘋**：近 5 天外資賣超占大盤成交金額的比例，是過去 240 個交易日最低的 5%。**轉買第三天**：賣到瘋之後，外資第一次連續買超滿三天。**單日大賣超**：當天賣超占成交金額的比例，創 240 個交易日新高。
- **怎麼比。** 大盤跌多了本來就會反彈，所以和「同一年、過去幾天漲跌差不多」的日子比，看外資的動作有沒有多說出什麼。重複隨便挑 10,000 次，一次看三句，隨便挑也能達到的機會不到 3%，才算說對了。
- **放進帳戶。** 用[第六十二輪]({r62})的 500 組數字和五個星期幾。出現訊號後 10、20、40 天內，大盤在季線下也照買、轉弱也不全賣。對照是把同一年的訊號一起往後挪隨機天數。

## 二、大盤：三句都看不出來

{table(["說法", "漲的次數", "之後 20 天平均", "漲跌差不多的日子", "隨便挑也能達到的機會", "這句話"], claim_rows(claims))}

- **單日大賣超早年有用，近年沒有。** 2004 到 2011 年之後平均漲 {num(x.loc[("record", "2004–2011 年"), "mean"])}%，2012 年以後平均 {signed(x.loc[("record", "2012–2026 年"), "mean"])}%。抱 60 天平均漲 {num(x.loc[("record", "抱 60 天"), "mean"])}%，看起來不錯，但只有 {int(x.loc[("record", "抱 60 天"), "times"])} 次，而且是事後補看的，不能當真。
- **他說等三天確認太慢，也看不出來。** 外資買滿三天時，大盤平均已經漲了 {num(turned)}%，但之後的漲幅和平常差不多，沒有比較少。

{table(["分開看", "賣到瘋", "差不多的日子", "單日大賣超", "差不多的日子", "轉買第三天", "差不多的日子"], extra_rows(extra))}

## 三、放進 500 組帳戶

{table(["500 組的中間值", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔差，2017–26", "變好的組，2017–26"], account_rows(against))}

{table(["事前標準", "賣到瘋就進場，研究基準", "賣到瘋就進場，正式策略", "轉買就進場，研究基準", "轉買就進場，正式策略"], gate_rows(gates))}

- **早年有幫助，近年反過來。** 等外資轉買才進場，2012 到 2016 年兩套每年各多 {num(d("Q", "2012-16", way="turn"))} 和 {num(d("E2", "2012-16", way="turn"))} 點；2024 年以後各少 {num(-d("Q", "2024-26", way="turn"))} 和 {num(-d("E2", "2024-26", way="turn"))} 點。賣到瘋就進場，2024 年以後各少 {num(-d("Q", "2024-26"))} 和 {num(-d("E2", "2024-26"))} 點。
- **沒有比換個時間好。** 把同一年的訊號往後挪隨機天數再做一次，賣到瘋就進場比它每年少 {num(-d("Q", base="mad_random"))} 和 {num(-d("E2", base="mad_random"))} 點；轉買就進場，研究基準一樣，正式策略少 {num(-d("E2", way="turn", base="turn_random"))} 點。
- **10、20、40 天都一樣。** 兩種做法、兩套規則、三種天數，2017 到 2026 年十二種組合全部少賺。

## 四、猜測和限制

- **猜對的。** 賣到瘋和轉買都看不出來，帳戶沒有全過。**猜錯的。** 原本以為賣到瘋之後大盤還是會漲，結果平均是跌的；帳戶也沒想到會一項都沒過。
- **決定。** 照事前寫定的做法不改，外資買賣超的比例和天數不再換數字重測。
- **限制。** 只有上市股票的外資買賣超，不含櫃買。加權指數不含股息。正式策略的 AI 名單是事後挑的。[第二十一輪]({r21})測的是外資買賣個股，和這一輪不同：外資連買、營收又創新高的先買，仍然有用。
- **核對。** 交易日 {int(days["加權指數交易日"]):,} 天全部對得上，隨機抽 {int(days["證交所外資買賣差額"])} 天和證交所公布的外資買賣差額完全相同；1,000 個假世界誤判「說對了」的比例最高 {num(fake.right.max())}%，沒有超過事前訂的 4%；資料庫沒有的下市公司用公開資料補上（方法同[第四十三輪]({r43})），非電子股的範圍同[第五十七輪]({r57})；現行規則重跑 {int(same_b.runs.sum())} 種情況，和第六十二、六十三輪存檔相同；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

"""
    links = """[事前設計](lin_round72/design.md) · [來源核對](lin_round72/same_source.csv) · [三個說法](lin_round72/claims.csv) · [假世界](lin_round72/fake.csv) · [每一次](lin_round72/each_time.csv) · [分開看](lin_round72/extra.csv) · [現在](lin_round72/today.csv) · [500 組數字](lin_round72/settings.csv) · [每組帳戶結果](lin_round72/results.csv) · [每年成長](lin_round72/years.csv) · [六項標準](lin_round72/gates.csv) · [帳戶差距](lin_round72/against.csv) · [按天數分](lin_round72/by_length.csv) · [改動多少](lin_round72/touched.csv) · [和前輪存檔核對](lin_round72/same_as_before.csv) · [獨立核對](lin_round72/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(each) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                       "<title>強哥研究 72｜外資賣到瘋就是底部嗎？</title><style>" + STYLE + old.CSS + CSS + MORE + THREE + ONE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
