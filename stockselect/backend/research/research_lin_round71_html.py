"""Round 71. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import pandas as pd

import research_lin_round39_html as old
import research_lin_round71 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, signed
from research_lin_round64_html import THREE

REPORT = q.OUT.parent / "lin_round71_20261225"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
LOW, HIGH, TICKS = -17., 17., (-10, 0, 10)
PERIODS = (("1999–2005", (1999, 2005)), ("2006–2011", (2006, 2011)), ("2012–2019", (2012, 2019)), ("2020–2026", (2020, 2026)))
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
ONE = "\n.one .row s,.one .row s.other{top:20px}.one .row i em,.one .row i em.other{top:19px}"          # one mark per row, in its middle
GATE_ORDER = ("大多數數字都賺更多", "三個時期都沒有少賺", "回檔沒有變深", "不是碰巧", "換一群股票也有用", "贏過隨便挑創新低的日子")

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十七、六十到六十三、六十七輪本機快取。fetch 會抓公開資料。

    python -X utf8 research_lin_round71.py fetch
    python -X utf8 research_lin_round71.py index
    python -X utf8 research_lin_round71.py accounts --workers 4
    python -X utf8 research_lin_round71.py summary
    python -X utf8 research_lin_round71_audit.py
    python -X utf8 research_lin_round71_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round71.py"
"""


def picture(each):
    """Every pile line: the index in the twenty days after it."""
    x = each[each.counted & each.after_20.notna()]
    at = lambda v: f"{100 * (v - LOW) / (HIGH - LOW):.1f}%"
    assert x.after_20.between(LOW, HIGH).all()
    grid, out = "".join(f'<u{"" if v else " class=zero"} style="left:{at(v)}"></u>' for v in TICKS), []
    for name, some in PERIODS:
        g = x[x.day.dt.year.between(*some)]
        dots = "".join(f'<em class="{"" if v.after_20 > 0 else "other"}" style="left:{at(v.after_20)}" title="{v.day.date()}：之後 20 個交易日 {signed(v.after_20)}%"></em>' for v in g.itertuples())
        out.append(f'<div class="row"><span>{name}</span><i>{grid}{dots}</i><b><span>{(g.after_20 > 0).sum()}／{len(g)} 次漲</span></b></div>')
    axis = "".join(f'<small style="left:{at(v)}">{signed(v, 0) + "%" if v else 0}</small>' for v in TICKS)
    return ('<figure class="rows one" role="img" aria-label="每次地樁線之後 20 個交易日，加權指數的漲跌"><figcaption>大盤留長下影線之後，20 個交易日漲還是跌？</figcaption>'
            '<p>加權指數，1999 到 2026 年，每一點是一次地樁線。藍色是漲，橘色是跌。</p>'
            + "".join(out) + f'<div class="row head"><span></span><i>{axis}</i><b></b></div></figure>')


def claim_rows(c):
    rows = []
    for r in c.itertuples():
        show = (lambda v: f"{num(v, 0)}%") if r.claim == "holds" else (lambda v: f"{signed(v)}%")
        rows.append([q.CLAIMS[r.claim], str(r.times), show(r.mean), show(r.usual), f"{num(100 * r.above, 0)}%", r.answer])
    return rows


def named_rows(e):
    return [[str(r.day.date()), f"{num(r.shadow)}%", f"{signed(r.gap)}%", f"{signed(r.after_20)}%" if r.after_20 == r.after_20 else "還沒滿 20 天", f"第 {r.broken} 天跌破" if r.broken else "還沒跌破"] for r in e[e.named].itertuples()]


def extra_rows(x):
    x, rows = x.set_index("name"), []
    for name in ("加權在季線下", "1999–2011 年", "2012–2026 年", "下影線長的一半", "下影線短的一半"):
        a, b = x.loc[name], x.loc[f"{name}，地板"]
        rows.append([name, str(int(a.times)), f"{signed(a['mean'])}%", f"{signed(a.usual)}%", f"{num(b['mean'], 0)}%", f"{num(b.usual, 0)}%"])
    return rows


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
        text = (lambda v: f"{num(v)}%") if g in ("大多數數字都賺更多", "不是碰巧") else (lambda v: f"{signed(v)} 點")
        rows.append([g, *[f"{text(x.loc[(r, w, g), 'value'])}（{'過' if x.loc[(r, w, g), 'passed'] else '沒過'}）" for r, w in combos]])
    return [*rows, ["通過項數", *[f"{int(gates[(gates.rule == r) & (gates.who == w)].passed.sum())}／6" for r, w in combos]]]


def render(to=REPORT):
    source, claims, fake, each, extra, today, gates, against, by_length, touched, same_b, audit = (q.read(n) for n in ("same_source", "claims", "fake", "each_time", "extra", "today", "gates", "against", "by_length", "touched", "same_as_before", "audit"))
    each["day"] = pd.to_datetime(each.day)
    c, x, a, t = claims.set_index("claim"), extra.set_index("name"), against.set_index(["way", "base", "who", "segment"]), today.iloc[0]
    d = lambda who, p=FULL, col="cagr", way="both", base="now": a.loc[(way, base, who, p), col]
    passed = {(r, w): int(gates[(gates.rule == r) & (gates.who == w)].passed.sum()) for r in q.RULES for w in ("Q", "E2")}

    # every sentence below is checked here against the saved tables
    assert set(claims.answer) == {"看不出來"} and abs(c["mean"]["rise"]) < .1 and c["mean"]["holds"] < c.usual["holds"] and c["mean"]["rise"] < c.usual["rise"] and c["mean"]["twice"] < 0 < c.usual["twice"]
    assert x.loc["下影線長的一半，地板", "mean"] < x.loc["下影線短的一半，地板", "mean"] and x.loc["下影線長的一半", "mean"] < x.loc["下影線短的一半", "mean"] and x.above.between(.02, .99).all()
    assert (source.differ == 0).all() and (source.missing == 0).all() and each.named.sum() == 4 and fake.right.max() <= 3 and same_b.gap.max() < 1e-6 and audit.same.all()
    assert t.close < t.season and t.holds and t.days_since == 6
    assert passed == {("both", "Q"): 0, ("both", "E2"): 0, ("buy", "Q"): 1, ("buy", "E2"): 1} and all(d(w) < -.4 and d(w, col="mdd") < -1 and d(w, "2012-16") > 1 and d(w, "2024-26") < -2 for w in ("Q", "E2")) and d("others") < -1
    assert all(-.2 < d(w, way="buy") < 0 for w in ("Q", "E2")) and all(d(w) < d(w, way="both_random") < 0 for w in ("Q", "E2")) and all(by_length[(by_length.way == "both") & (by_length.base == "now") & (by_length.segment == FULL)].cagr < 0)

    r15, r43, r57, r62 = (next(q.OUT.parent.glob(f"lin_round{k}_2026*.md")).name for k in (15, 43, 57, 62))
    said = "https://www.youtube.com/watch?v={}&t={}s"
    old_days = source.set_index("source").days
    start = f"""# 第七十一輪｜大盤留長下影線不代表止跌；照這樣破例買，反而少賺

2026 年 12 月 25 日 · 加權指數 1999 到 2026 年、台灣股票 2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**強哥把大盤的長下影線叫「地板線」「地樁線」，說下影線越長、地板越硬。27 年的紀錄看不出這回事，他說的五句都沒過關。放進帳戶，「地板還在就不看季線」兩套規則都少賺、最大回檔更深。規則不改，大盤在季線下照舊不買。**

- **長下影線之後，沒有漲比較多。** 接下來 20 個交易日平均幾乎沒漲（{signed(c["mean"]["rise"])}%），同一年其他同樣創新低的日子是 {signed(c.usual["rise"])}%。連續第二次出現（雙地樁線）也一樣，平均 {signed(c["mean"]["twice"])}%。
- **地板沒有比較硬。** 20 天內收盤都沒跌破那個低點的，只有 {num(c["mean"]["holds"], 0)}%；其他創新低的日子，跌一樣多的幅度算，是 {num(c.usual["holds"], 0)}%。
- **照著破例買，賺得更少。** 2017 到 2026 年，研究基準每年少 {num(-d("Q"))} 點，正式策略少 {num(-d("E2"))} 點，最大回檔各深 {num(-d("Q", col="mdd"))} 和 {num(-d("E2", col="mdd"))} 點。
- **現在怎麼做。** 12 月 16 日那根長下影線的低點 {t.floor:,.0f} 到 24 日還沒跌破，照他的說法現在就該買。但加權收 {t.close:,.0f}，還在季線 {t.season:,.0f} 下面，我們的規則照舊不買。

"""
    first = f"""## 一、他說了什麼，怎麼測

- **原話的意思。** 下影線越長，地板越硬（[11 月 30 日]({said.format("gtUHA2IGYWo", 819)})）；月 K 留長下影線，地板很穩，會繼續漲（[12 月 1 日]({said.format("-E9cHDS6Grg", 933)})）；第一天長下影線，第二天就會跳空開高（[12 月 17 日]({said.format("djWoYQciJRM", 162)})）；雙地樁線代表國安基金和主力在撿便宜（[12 月 24 日]({said.format("c0VDMMmdL4Q", 930)})）。
- **地樁線**是大盤盤中跌到 10 個交易日以來的新低，收盤又拉回來，留下至少 1%、占當天高低差 45% 以上的下影線。他點名的 10 月 19 日、11 月 2 日、11 月 4 日、12 月 16 日四天都符合。
- **怎麼比。** 大盤跌深本來就容易反彈，所以和「同一年、同樣創新低」的日子比，重複隨便挑 10,000 次。一次看五句，隨便挑也能達到的機會不到 2%，才算說對了。
- **放進帳戶。** 用[第六十二輪]({r62})的 500 組數字和五個星期幾。出現地樁線後 20、40、60 天內，只要收盤沒有跌破那個低點，就當成地板還在。對照是隨便挑一樣多個創新低的日子當地板。

## 二、大盤：五句都看不出來

{table(["說法", "次數", "地樁線之後", "同樣創新低的日子", "隨便挑也能達到的機會", "這句話"], claim_rows(claims))}

- **下影線越長，地板反而沒有越硬。** 長的一半守住 {num(x.loc["下影線長的一半，地板", "mean"], 0)}%，短的一半守住 {num(x.loc["下影線短的一半，地板", "mean"], 0)}%。
- **隔天開高也不明顯。** 平均開高 {num(c["mean"]["gap"])}%，同樣創新低的日子平均 {signed(c.usual["gap"])}%。

{table(["分開看", "次數", "之後 20 天", "同樣創新低的日子", "地板守住", "同樣創新低的日子"], extra_rows(extra))}

{table(["他點名的日子", "下影線", "隔天開盤", "之後 20 天", "收盤跌破低點"], named_rows(each))}

- 他點名的前三次都很快就跌破了。12 月 16 日這次到 24 日還沒跌破，低點是 {t.floor:,.0f}。

## 三、放進 500 組帳戶

{table(["500 組的中間值", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔差，2017–26", "變好的組，2017–26"], account_rows(against))}

{table(["事前標準", "不看季線，研究基準", "不看季線，正式策略", "照買該賣照賣，研究基準", "照買該賣照賣，正式策略"], gate_rows(gates))}

- **早年有幫助，近年相反。** 2012 到 2016 年，兩套每年各多 {num(d("Q", "2012-16"))} 和 {num(d("E2", "2012-16"))} 點；2024 年以後各少 {num(-d("Q", "2024-26"))} 和 {num(-d("E2", "2024-26"))} 點。
- **比隨便挑還差。** 隨便挑一樣多個創新低的日子當地板，每年少 {num(-d("Q", way="both_random"))} 和 {num(-d("E2", way="both_random"))} 點，都比用長下影線少賠一點。
- **20、40、60 天都一樣。** 三組股票、三種天數，2017 到 2026 年九種組合全部少賺。

## 四、猜測和限制

- **猜對的。** 五句都看不出來，帳戶沒有全過。**猜錯的。** 原本以為帳戶差距很小，結果近三年每年少了兩點多。
- **決定。** 照事前寫定的做法不改，長下影線的定義也不再換數字重測。
- **限制。** 早年的開盤指數常常很接近前一天收盤，所以「隔天開高」早年會被低估，對照的日子也一樣。加權指數不含股息。帳戶只有 2012 年以後的 {(each.day >= "2012").sum()} 次。[第十五輪]({r15})測過個股的低檔長下影線，之後也沒有比較會漲。正式策略的 AI 名單是事後挑的。
- **核對。** 大盤收盤和資料庫 {int(old_days["資料庫收盤"]):,} 天全部相同，抽 12 個月 {int(old_days["證交所開高低收"])} 天和證交所公布的開高低收全部相同；1,000 個假世界誤判「說對了」的比例最高 {num(fake.right.max())}%，沒有超過事前訂的 3%；資料庫沒有的下市公司用公開資料補上（方法同[第四十三輪]({r43})），非電子股的範圍同[第五十七輪]({r57})；現行規則重跑 {int(same_b.runs.sum())} 種情況，和第六十二、六十三輪存檔相同；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

"""
    links = """[事前設計](lin_round71/design.md) · [來源核對](lin_round71/same_source.csv) · [五個說法](lin_round71/claims.csv) · [假世界](lin_round71/fake.csv) · [每一次地樁線](lin_round71/each_time.csv) · [分開看](lin_round71/extra.csv) · [現在](lin_round71/today.csv) · [500 組數字](lin_round71/settings.csv) · [每組帳戶結果](lin_round71/results.csv) · [每年成長](lin_round71/years.csv) · [六項標準](lin_round71/gates.csv) · [帳戶差距](lin_round71/against.csv) · [按天數分](lin_round71/by_length.csv) · [改動多少](lin_round71/touched.csv) · [和前輪存檔核對](lin_round71/same_as_before.csv) · [獨立核對](lin_round71/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(each) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                       "<title>強哥研究 71｜大盤留長下影線就止跌了嗎？</title><style>" + STYLE + old.CSS + CSS + MORE + THREE + ONE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
