"""Round 124. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round124 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round39_html import CSS as OLD
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, pc, signed

REPORT = q.OUT.parent / "lin_round124_20261228"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
LOW, HIGH, TICKS = -6, 6, (-5, -2.5, 0, 2.5, 5)
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
GROUPS = dict(electronics="電子股", others="非電子股")
KINDS = dict(fair="不在最貴的三分之一", cheap="最便宜的三分之一")
GATE_ORDER = ("大多數數字都賺更多", "三個時期都沒有少賺", "回檔沒有變深", "不是碰巧", "換一群股票也有用", "贏過隨便挑")

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十二、五十七、六十到六十三輪本機快取；第一支程式只讀資料庫。

    python -X utf8 research_lin_round124_fetch.py
    python -X utf8 research_lin_round124.py prepare
    python -X utf8 research_lin_round124.py stocks
    python -X utf8 research_lin_round124.py accounts --workers 4
    python -X utf8 research_lin_round124.py summary
    python -X utf8 research_lin_round124_audit.py 4
    python -X utf8 research_lin_round124_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round124.py"
"""


def side(r):
    return "對" if r.low > 0 else "反" if r.high < 0 else "看不出來"


def picture(c):
    """Forty days after the breakout, how much more the cheaper stocks gained, with 99% ranges in both groups."""
    at = lambda x: f"{100 * (x - LOW) / (HIGH - LOW):.1f}%"
    grid = "".join(f'<u{"" if x else " class=zero"} style="left:{at(x)}"></u>' for x in TICKS)
    x, out = c[(c.hold == 40) & (c.period == "全部")].set_index(["kind", "who"]), []
    assert LOW < x.low.min() and x.high.max() < HIGH
    for kind, title in KINDS.items():
        marks, words, numbers = "", [], ""
        for who, tag, short in (("electronics", "", "電子"), ("others", "other", "非電子")):
            r = x.loc[(kind, who)]
            marks += f'<s class="{tag}" style="left:{at(r.low)};width:calc({at(r.high)} - {at(r.low)})"></s><em class="{tag}{"" if side(r) == "對" else " no"}" style="left:{at(r.value)}"></em>'
            words.append(f"{GROUPS[who]} {signed(r.value, 2)} 點（範圍 {num(r.low, 2)} 至 {num(r.high, 2)}，{side(r)}）")
            numbers += f"<span>{short} {signed(r.value, 2)}</span>"
        out.append(f'<div class="row" title="{title}：{"；".join(words)}"><span>{title}</span><i>{grid}{marks}</i><b>{numbers}</b></div>')
    axis = "".join(f'<small style="left:{at(x)}">{signed(x, 1) if x else 0}</small>' for x in TICKS)
    return ('<figure class="rows" role="img" aria-label="本益比不高的突破股和其他突破股相比的差距"><figcaption>突破後 40 個交易日，本益比不高的比其他多漲幾點？</figcaption>'
            "<p>同一晚突破、營收年增兩成以上的股票互相比，每季算一次再平均。上面藍色是電子股，下面橘色是非電子股。橫條是 99% 範圍；空心代表看不出來。</p>"
            + "".join(out) + f'<div class="row head"><span></span><i>{axis}</i><b></b></div></figure>')


def pick_rows(c):
    x = c.set_index(["kind", "who", "hold", "period"])
    return [[f"{title}，{GROUPS[who]}", *[f"{signed(x.value[kind, who, h, '全部'], 2)} 點" for h in (5, 20, 40, 60)], f"{num(x.low[kind, who, 40, '全部'], 2)} 至 {num(x.high[kind, who, 40, '全部'], 2)}", side(x.loc[(kind, who, 40, "全部")])] for kind, title in KINDS.items() for who in GROUPS]


def account_rows(a):
    x = a[a.base == "now"].set_index(["who", "way", "segment"])
    return [[f"{WHO_NAME[who]}，{q.WAYS[way]}", *[f"{signed(x.cagr[who, way, p])} 點" for p in SPANS], f"{signed(x.mdd[who, way, FULL])} 點", f"{x.better[who, way, FULL]:.0f}%"] for who in WHO_NAME for way in ("fair", "fair_random")]


def cut_rows(b):
    x = b.set_index(["who", "segment", "cut"]).cagr
    names = {round(c, 6): t for c, t in zip(sorted(b.cut.unique()), ("最貴的一半不買", "最貴的三分之一不買", "最貴的四分之一不買"))}
    return [[f"{WHO_NAME[who]}，{t}", *[f"{signed(x[who, p, next(v for v in b.cut.unique() if round(v, 6) == c)])} 點" for p in SPANS]] for who in WHO_NAME for c, t in names.items()]


def gate_rows(gates):
    x = gates.set_index(["who", "gate"])
    text = lambda g, v: f"{num(v)}%" if g in ("大多數數字都賺更多", "不是碰巧") else f"{signed(v)} 點"
    cell = lambda k: f"{text(k[1], x.value[k])}（{'過' if x.passed[k] else '沒過'}）"
    return [*[[g, *[cell((w, g)) for w in ("Q", "E2")]] for g in GATE_ORDER], ["通過項數", *[f"{int(gates[gates.who == w].passed.sum())}／6" for w in ("Q", "E2")]]]


def render(to=REPORT):
    c, answers, gates, a, levels, share, cuts, same_b, audit, his, count = (q.read(n) for n in ("comparisons", "judged", "gates", "against", "levels", "share", "by_cut", "same_as_before", "audit", "his", "count"))
    ans, v = answers.iloc[0], c[c.period == "全部"].set_index(["kind", "who", "hold"])
    m, l, s = a.set_index(["who", "way", "base", "segment"]), levels.set_index(["who", "way", "segment"]), share.set_index(["who", "account"])
    gap = lambda who, way="fair", base="now", p=FULL, col="cagr": m.loc[(who, way, base, p), col]
    have = his[his.per > 0]
    top, middle, none = 100 * float((have["rank"] >= q.HIGH).mean()), float(have.per.median()), len(his) - len(have)
    e = count[count.who == "electronics"]
    dear = 100 * e.high.sum() / e.known.sum()

    # every sentence below is checked here against the saved tables
    assert ans.answer == "看不出來" and all(side(v.loc[k]) == "看不出來" for k in v.index) and all(v.value["cheap", "electronics", h] < 0 for h in (5, 20, 40, 60)) and v.value["fair", "electronics", 40] < 0 < v.value["fair", "others", 40]
    assert {w: int(gates[gates.who == w].passed.sum()) for w in ("Q", "E2")} == {"Q": 1, "E2": 1} and gates.set_index(["who", "gate"]).passed["Q", "回檔沒有變深"] and gates.set_index(["who", "gate"]).passed["E2", "回檔沒有變深"]
    assert all(gap(w, p=p) < -1 for w in WHO_NAME for p in SPANS) and all(-1 < gap(w, base="fair_random") < 0 for w in WHO_NAME)
    assert all(37 < s.left[w, FULL] < 51 for w in WHO_NAME) and all(1.9 < gap(w, col="mdd") < 3.8 for w in ("Q", "E2"))
    x = cuts[cuts.segment == FULL].set_index(["who", "cut"]).cagr.sort_index()
    assert all(x[w].is_monotonic_increasing and x[w].max() < 0 for w in ("Q", "E2", "others")) and (len(his), none) == (128, 17) and middle > 45 and top > 55 and 45 < dear < 55
    assert same_b[["cagr", "mdd", "entries"]].max().max() < 1e-6 and audit.same.all()

    r41, r51, r62, r65, r87 = (next(q.OUT.parent.glob(f"lin_round{k}_2026*.md")).name for k in (41, 51, 62, 65, 87))
    start = f"""# 第一百二十四輪｜避開本益比高的突破股，兩套規則都少賺很多

2026 年 12 月 28 日 · 台灣股票 2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**強哥說「本益比算出來也不過高，那我們再來考慮」。照著做，2017 到 2026 年研究基準每年少賺 {num(-gap("Q"))} 點，正式策略少 {num(-gap("E2"))} 點，所以不加本益比條件。他自己買的股票，多半也不便宜。**

- **一檔一檔比，本益比不高的沒有比較會漲。** 突破後 40 個交易日，電子股少 {num(-v.value["fair", "electronics", 40], 2)} 點，非電子股多 {num(v.value["fair", "others", 40], 2)} 點，都分不出是不是碰巧。
- **放進帳戶少賺，是因為少買太多。** 突破的股票本來就偏貴，避開最貴的那幾成，等於丟掉四到五成的買進機會。和隨便少買一樣多檔比，結果差不多。
- **好處只有跌得淺一點。** 最大回檔少 {num(gap("Q", col="mdd"))} 到 {num(gap("E2", col="mdd"))} 點，遠遠補不回少賺的部分。
- **他自己沒有照這句話做。** 扣訊單 {len(his)} 筆買進，{none} 筆沒有賺錢或沒有本益比；其餘 {len(have)} 筆的本益比中間值是 {middle:.0f} 倍，{top:.0f}% 落在當晚最貴的三分之一。

"""
    first = f"""## 一、怎麼測

- **本益比。** 證交所和櫃買中心每天公布的數字，股價除以最近四季每股盈餘，當晚就知道。
- **用排名，不用固定倍數。** 整體本益比的中間值從 2012 年 12 倍升到 2026 年 18 倍，所以每天和同一晚有賺錢、成交金額夠大的股票比。「不高」就是不在最貴的三分之一。
- **一檔一檔比。** 大盤在季線上、收盤創 12 週新高、營收年增兩成以上的股票，同一晚互相比，每季一個數字，做法同[第六十五輪]({r65})。
- **放進帳戶。** 沿用[第六十二輪]({r62})的 500 組數字和五個星期幾，每組 200 種買進順序。「多貴才不買」平均分成三種：最貴的一半、三分之一、四分之一。另外配一個隨便少買一樣多檔的對照。
- **沒有本益比的股票照買。** 虧損股在第六十五輪已經測過，剔除會變差。

## 二、本益比不高的突破股，後來比較會漲嗎？

{table(["同一晚的突破股互相比", "5 天", "20 天", "40 天", "60 天", "40 天的 99% 範圍", "40 天的判定"], pick_rows(c))}

- 判定只看「不在最貴的三分之一」和 40 天，其他只作說明。
- 電子股裡，最便宜的三分之一四種天數都比較弱，但範圍都跨過零，不能說「越便宜越差」。

## 三、放進規則有沒有用？

{table(["和現行規則比，500 組的中間值", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔差，2017–26", "變好的組，2017–26"], account_rows(a))}

{table(["事前標準", "研究基準", "正式策略"], gate_rows(gates))}

- **丟掉的機會太多。** 2017 到 2026 年，研究基準的買進訊號有 {s.left["Q", FULL]:.0f}% 被擋掉，正式策略有 {s.left["E2", FULL]:.0f}%。錢常常閒著。
- **擋得越多，少賺越多。** 2017 到 2026 年，三組股票都是這樣：

{table(["和現行規則比，每年差幾點", "2012–16", "2017–23", "2024–26", "2017–26"], cut_rows(cuts))}

- 這和[第四十一輪]({r41})、[第五十一輪]({r51})看到的一致：帳戶的獲利靠少數大飆股，那些股票多半本來就不便宜。

## 四、猜測和限制

- **我猜對的：** 一檔一檔比看不出來，放進帳戶會少賺。**猜錯的：** 我以為本益比不高的會好一點點，電子股其實略差。
- **照事前寫定的決定：** 沒有全過，現行做法不改。本益比的門檻、排名方式、看幾季盈餘都不再換著測。
- **這裡只測到一部分。** 他多半用法人預估的盈餘，這輪只有過去四季的。他也說過，漲價的循環股、有 AI 題材的股票不能這樣看。
- **早年缺資料。** 2012 到 2015 年有 10% 到 15% 的突破電子股沒有本益比，多半是後來下市的。
- **正式策略的 AI 名單是事後挑的**（[第八十七輪]({r87})）。500 組共用同一段歷史，不是 500 次獨立驗證。
- **碰巧的機會。** 高低標記隨機重排 1,000 次，單一群誤判「說對」最多 {num(max(ans.electronics_luck, ans.others_luck))}%，兩群同時誤判是 {num(ans.both_luck, 0)}。
- **核對時改過一處。** 第一次核對發現，有一檔的排名剛好是三分之一，因為小數誤差被主程式算進「最便宜的三分之一」。改正後重算，平均差距和判定都沒變。
- **核對。** 現行規則重跑 {int(same_b.runs.sum()):,} 個結果，和舊存檔完全相同。另寫一套程式從股價重算，{len(audit):,} 項全部相符。

"""
    links = """[事前設計](lin_round124/design.md) · [每年筆數](lin_round124/count.csv) · [他買進時的本益比](lin_round124/his.csv) · [每季差距](lin_round124/quarters.csv) · [各項比較](lin_round124/comparisons.csv) · [判定](lin_round124/judged.csv) · [500 組數字](lin_round124/settings.csv) · [標準](lin_round124/gates.csv) · [各做法的中間值](lin_round124/levels.csv) · [差距](lin_round124/against.csv) · [三種門檻](lin_round124/by_cut.csv) · [每組帳戶結果](lin_round124/results.csv) · [每年成長差距](lin_round124/years.csv) · [和前輪存檔核對](lin_round124/same_as_before.csv) · [獨立核對](lin_round124/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(c) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                       "<title>強哥研究 124｜本益比</title><style>" + STYLE + OLD + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
