"""Round 63. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round39_html as old
import research_lin_round63 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, pc, signed

REPORT = q.OUT.parent / "lin_round63_20261225"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
LOW, HIGH, TICKS = -.6, 1.4, (-.5, 0, .5, 1.)
SAY = dict(
    killed="融資暴增，隔天開高必殺",
    fly="融資大減後會飆",
    switch="融資增加又不漲，要賣",
    shaky="融資暴增，之後震盪變大",
)
WANT = dict(killed="比較差（負）", fly="比較好（正）", switch="比較差（負）", shaky="比較大（正）")
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
GATE_ORDER = ("大多數數字都賺更多", "三個時期都沒有少賺", "回檔沒有變深", "不是碰巧", "換一群股票也有用", "贏過隨便挑")

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十七、六十、六十一、六十二輪與本輪融資快取。

    python -X utf8 research_lin_round63.py prepare
    python -X utf8 research_lin_round63.py claims
    python -X utf8 research_lin_round63.py accounts
    python -X utf8 research_lin_round63.py summary
    python -X utf8 research_lin_round63_audit.py
    python -X utf8 research_lin_round63_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round63.py"
"""


def picture(claims, answers):
    """How much higher or lower the outcome is where the margin event happened, with 99% ranges in both groups."""
    at = lambda x: f"{100 * (x - LOW) / (HIGH - LOW):.1f}%"
    grid = "".join(f'<u{"" if x else " class=zero"} style="left:{at(x)}"></u>' for x in TICKS)
    x, ans, out = claims.set_index(["name", "who"]), answers.set_index("claim").answer, []
    assert LOW < claims.low.min() and claims.high.max() < HIGH
    for c in q.CLAIMS:
        marks, words, numbers = "", [], ""
        for who, tag, short in (("electronics", "", "電子"), ("others", "other", "非電子")):
            r = x.loc[(c, who)]
            marks += f'<s class="{tag}" style="left:{at(r.low)};width:calc({at(r.high)} - {at(r.low)})"></s><em class="{tag}{"" if r.side == "對" else " no"}" style="left:{at(r.value)}"></em>'
            words.append(f"{q.GROUPS[who]} {signed(r.value, 2)} 點（範圍 {num(r.low, 2)} 至 {num(r.high, 2)}，{r.side}）")
            numbers += f"<span>{short} {signed(r.value, 2)}</span>"
        out.append(f'<div class="row" title="{SAY[c]}（{ans[c]}）：{"；".join(words)}"><span>{SAY[c]}</span><i>{grid}{marks}</i><b>{numbers}</b></div>')
    axis = "".join(f'<small style="left:{at(x)}">{signed(x, 1) if x else 0}</small>' for x in TICKS)
    return ('<figure class="rows" role="img" aria-label="四句融資說法和條件相近股票相比的差距"><figcaption>扣掉當天漲跌和爆量後，融資變化多帶來幾點差距？</figcaption>'
            '<p>2012 到 2026 年共 60 季的平均。上面藍色是電子股，下面橘色是非電子股。橫條是 99% 範圍；實心代表方向符合他的說法，空心代表沒過或相反。</p>'
            + "".join(out) + f'<div class="row head"><span></span><i>{axis}</i><b></b></div></figure>')


def claim_rows(claims, answers):
    x, ans = claims.set_index(["name", "who"]), answers.set_index("claim").answer
    rows = []
    for c in q.CLAIMS:
        e, o = x.loc[(c, "electronics")], x.loc[(c, "others")]
        rows.append([
            SAY[c],
            ans[c],
            f"{signed(e.value, 2)} 點（{num(e.low, 2)} 至 {num(e.high, 2)}）",
            f"{signed(o.value, 2)} 點（{num(o.low, 2)} 至 {num(o.high, 2)}）",
            WANT[c],
        ])
    return rows


def named_rows(named):
    rows = []
    for r in named.itertuples():
        day_str = str(r.day)[:10]
        rows.append([
            day_str,
            f"{r.name}（{r.stock}）",
            pc(r.change),
            pc(r.price),
            pc(r.gap),
            pc(r.after),
        ])
    return rows


def account_rows(against):
    x = against[against.base == "now"].set_index(["who", "way", "segment"])
    rows = []
    for who in ("Q", "E2", "others"):
        for way in ("skip", "skip_random", "sell", "sell_random"):
            full = x.loc[(who, way, FULL)]
            rows.append([
                f"{WHO_NAME[who]}，{q.WAYS[way]}",
                *[f"{signed(x.loc[(who, way, p), 'cagr'])} 點" for p in SPANS],
                f"{signed(full.mdd)} 點",
                f"{full.better:.0f}%",
            ])
    return rows


def gate_rows(gates):
    x = gates.set_index(["rule", "who", "gate"])
    fmt = {
        "大多數數字都賺更多": lambda v: f"{v:.1f}%",
        "三個時期都沒有少賺": lambda v: f"{signed(v)} 點",
        "回檔沒有變深": lambda v: f"{signed(v)} 點",
        "不是碰巧": lambda v: f"{v:.1f}%",
        "換一群股票也有用": lambda v: f"{signed(v)} 點",
        "贏過隨便挑": lambda v: f"{signed(v)} 點",
    }
    combos = (("skip", "Q"), ("skip", "E2"), ("sell", "Q"), ("sell", "E2"))
    rows = []
    for g in GATE_ORDER:
        cells = [g]
        for rule, who in combos:
            r = x.loc[(rule, who, g)]
            mark = "過" if r.passed else "沒過"
            cells.append(f"{fmt[g](r.value)}（{mark}）")
        rows.append(cells)
    rows.append(["通過項數", *[f"{int(gates[(gates.rule == rule) & (gates.who == who)].passed.sum())}／6" for rule, who in combos]])
    return rows


def render(to=REPORT):
    claims, answers, fake, comp, gates, against, by_size, touched, same62, audit = (
        q.read(n) for n in ("claims", "answers", "fake", "comparisons", "gates", "against", "by_size", "touched", "same_as_62", "audit")
    )
    named = q.read("named", dtype=dict(stock=str))
    cx = claims.set_index(["name", "who"])
    ans = answers.set_index("claim").answer
    fk = fake.set_index("claim")
    cp = comp.set_index(["who", "name", "kind", "size", "what", "period"])
    ax = against.set_index(["way", "base", "who", "segment"])
    tx = touched.set_index(["who", "way", "account"])
    sx = by_size.set_index(["rule", "who", "segment", "size"]).cagr

    # Verify every statement in prose against the saved tables
    assert ans.to_dict() == dict(killed="看不出來", fly="看不出來", switch="說反了", shaky="說對了")
    assert cx.side["killed", "electronics"] == "反" and cx.side["killed", "others"] == "看不出來"
    assert cx.side["switch", "electronics"] == "反" and cx.side["switch", "others"] == "反"
    assert cx.side["shaky", "electronics"] == "對" and cx.side["shaky", "others"] == "對"
    assert cx["mean"]["killed", "electronics"] < 0 and cx.like["killed", "electronics"] < cx["mean"]["killed", "electronics"]
    assert cp.loc[("electronics", "chance", "surged", 10, "below", "全部"), "value"] < 0
    assert cp.loc[("others", "chance", "surged", 10, "below", "全部"), "value"] < 0
    assert int((named.gap > 0).sum()) == 2 and len(named) == 6
    assert int(gates.passed.sum()) == 1 and bool(gates.set_index(["rule", "who", "gate"]).loc[("skip", "E2", "回檔沒有變深"), "passed"])
    assert all(ax.loc[(w, "now", who, FULL), "cagr"] < 0 for w in ("skip", "sell") for who in ("Q", "E2", "others"))
    assert all(ax.loc[("skip", "skip_random", who, FULL), "cagr"] < 0 for who in ("Q", "E2"))
    assert fk.both.max() == 0 and fk[["electronics", "others"]].to_numpy().max() < 1.0
    assert same62.gap.max() == 0 and int(same62.runs.sum()) == 80 and audit.same.all()

    nx = named.assign(day=named.day.astype(str).str[:10]).set_index(["stock", "day"])
    r28, r49, r62 = (next(q.OUT.parent.glob(f"lin_round{n}_2026*.md")).name for n in (28, 49, 62))
    ke, ko = cx.loc[("killed", "electronics")], cx.loc[("killed", "others")]
    fe, fo = cx.loc[("fly", "electronics")], cx.loc[("fly", "others")]
    se, so = cx.loc[("switch", "electronics")], cx.loc[("switch", "others")]
    he, ho = cx.loc[("shaky", "electronics")], cx.loc[("shaky", "others")]
    ce = cp.loc[("electronics", "chance", "surged", 10, "below", "全部")]
    co = cp.loc[("others", "chance", "surged", 10, "below", "全部")]
    ge = cp.loc[("electronics", "opening", "surged", 10, "gap", "全部")]
    pe = [cp.loc[("electronics", "path", "surged", 10, f"after_{h}", "全部"), "value"] for h in q.AFTER]
    se_path = [cp.loc[("electronics", "path", "sour", 15, f"after_{h}", "全部"), "value"] for h in q.AFTER]

    start = f"""# 第六十三輪｜融資暴增沒有必殺；拿融資篩股票反而少賺

2026 年 12 月 25 日 · 台灣股票，2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**強哥常講的四句融資口訣，只有「融資暴增後震盪變大」說對；「融資增加又不漲要站在賣方」在電子股與非電子股都說反，另外兩句看不出來。把融資放進兩套選股規則都少賺，現行做法不改。**

- **「隔天開高必殺」是大漲隔天本來就容易走低，不是融資害的。** 電子股融資一天增 10% 以上、隔天又開高，開盤到收盤平均跌 {num(-ke["mean"], 2)}%，有 {num(ce["mean"])}% 收在開盤價以下；但同一天漲跌、爆量和開高幅度相近、融資沒暴增的股票平均跌 {num(-ke.like, 2)}%，有 {num(ce.like)}% 收在開盤價以下。扣掉這些條件，融資暴增的反而少跌 {num(ke.value, 2)} 點。
- **「融資持續增加又不漲，要站在賣方」兩群都說反。** 融資 5 天增加 15% 以上、股價 5 天沒漲的股票，之後 20 個交易日反而比一樣沒漲的相近股票多漲：電子股多 {num(se.value, 2)} 點，非電子股多 {num(so.value, 2)} 點。
- **「融資大減後會飆」看不出來，「震盪變大」說對但幅度很小。** 融資一天減少 10% 以上，20 天後兩群都只多 {num(fe.value, 2)} 點；融資一天增加 10% 以上，之後 5 天平均每天多震盪 {num(he.value, 2)} 點（電子股）與 {num(ho.value, 2)} 點（非電子股）。
- **兩條融資規則都沒過關。** 2017 到 2026 年，「融資暴增不買」讓研究基準每年少 {num(-ax.loc[("skip", "now", "Q", FULL), "cagr"])} 點、正式策略少 {num(-ax.loc[("skip", "now", "E2", FULL), "cagr"])} 點；「融資增加又不漲就賣」兩套每年都少 {num(-ax.loc[("sell", "now", "E2", FULL), "cagr"])} 點以上。

"""
    first = f"""## 一、怎麼測

- **為什麼要扣掉當天漲跌和爆量。** 融資暴增常發生在大漲又爆量的那天；直接比，量到的是「大漲隔天怎麼走」。所以每一季把同一天的股票放在一起回歸，扣掉當天漲跌與爆量交叉分組、近 5 天與 20 天漲跌、近 5 天量比、平常成交金額與平常震盪；第一句再扣掉隔天開高多少，第三句只和一樣 5 天沒漲的股票比。
- **兩群公司分開看。** 20 日平均成交金額 2,000 萬以上、前一天（第三句為 5 天前）融資餘額至少 500 張的電子股與非電子股，共 60 季。99% 範圍整個落在他說的那一邊才算對，兩群都對才叫「說對了」。
- **放進帳戶怎麼比。** 用[第六十二輪]({r62})那 500 組自訂數字與五個星期幾，暴增門檻也平均分三種（「不買」看一天增 7、10、15%，「賣掉」看 5 天增 10、15、20%）。每條各配一個同晚隨便少買、或從近期合格且 5 天沒漲的股票裡隨便賣一樣多檔的對照，確認是不是隻因少買或早賣。

## 二、四句融資口訣，對不對？

{table(["他說的話", "結論", "電子股，差距（99% 範圍）", "非電子股，差距（99% 範圍）", "他說的方向"], claim_rows(claims, answers))}

- **為什麼看盤會覺得「開高必殺」。** 大漲爆量後隔天開高，本來就將近六成會收黑（相近股票電子股 {num(ce.like)}%、非電子股 {num(co.like)}%）。融資暴增的收黑比例反而低了 {num(-ce.value)} 點與 {num(-co.value)} 點；還沒開盤前看隔天開盤價，電子股平均開高 {num(ge["mean"], 2)}%，相近股票 {num(ge.like, 2)}%，也幾乎一樣。
- **門檻換成 7%、15%、20% 也沒有翻盤。** 第一句在電子股四種門檻都是正的（+{num(cp.loc[("electronics", "killed", "surged", 7, "day", "全部"), "value"], 2)} 到 +{num(ke.value, 2)} 點），沒有一種偏向必殺；第二句融資大減在兩群四種門檻的 99% 範圍都跨過零。
- **融資暴增或融資增加不漲，往後看反而偏強。** 只作說明：電子股一天融資增 10% 以上，隔天開盤買進抱 1、5、20、40 個交易日，比相近股票多 {signed(pe[0], 2)}、{signed(pe[1], 2)}、{signed(pe[2], 2)}、{signed(pe[3], 2)} 點；5 天融資增 15% 而股價沒漲的，抱 1、5、20、40 天多 {signed(se_path[0], 2)}、{signed(se_path[1], 2)}、{signed(se_path[2], 2)}、{signed(se_path[3], 2)} 點。[第四十九輪]({r49})看到他自己買的股票融資增加比較多，和這裡一致。
- **他在直播點名的六次「融資暴增」。** 只有兩次隔天真的開高（聯發科開高 {pc(nx.loc[("2454", "2026-11-23"), "gap"])} 後收在開盤價；台玻 12 月 11 日那次隔天開高 {pc(nx.loc[("1802", "2026-12-11"), "gap"])}、收盤比開盤低 {pc(-nx.loc[("1802", "2026-12-11"), "after"])}），另外四次隔天其實都是開低：

{table(["點名暴增日", "股票", "當天融資增幅", "當天股價", "隔天開盤比前收", "隔天開盤到收盤"], named_rows(named))}

## 三、放進規則有沒有用？沒有

{table(["和現行規則比，500 組的中間值", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔差，2017–26", "變好的組，2017–26"], account_rows(against))}

- **六項事前標準，四組檢驗都沒過。** 研究基準的「不買」「賣掉」與正式策略的「賣掉」都是 0 項通過；正式策略的「不買」只有「回檔沒有變深」一項過關：

{table(["事前標準", "不買，研究基準", "不買，正式策略", "賣掉，研究基準", "賣掉，正式策略"], gate_rows(gates))}

- **「融資暴增不買」砍掉太多突破股，還輸給隨便少買。** 2017 到 2026 年，研究基準當晚合格想買的股票有 {num(tx.loc[("Q", "skip", FULL), "left"])}% 碰到融資暴增（正式策略 {num(tx.loc[("E2", "skip", FULL), "left"])}%，2012 到 2016 年各為 {num(tx.loc[("Q", "skip", "2012-16"), "left"])}% 與 {num(tx.loc[("E2", "skip", "2012-16"), "left"])}%）。不買讓錢閒著；和同晚隨便劃掉一樣多檔相比，2017 到 2026 年研究基準還少 {num(-ax.loc[("skip", "skip_random", "Q", FULL), "cagr"])} 點、正式策略少 {num(-ax.loc[("skip", "skip_random", "E2", FULL), "cagr"])} 點。三種門檻（7、10、15%）在 2017 到 2026 年兩套規則都是負的（研究基準 {signed(sx["skip", "Q", FULL, 7])}、{signed(sx["skip", "Q", FULL, 10])}、{signed(sx["skip", "Q", FULL, 15])} 點）。
- **「融資增加又不漲就賣」太常洗出場，多付交易成本。** 2017 到 2026 年，研究基準有 {num(tx.loc[("Q", "sell", FULL), "alarm"])}% 的賣出是由這條警報觸發，平均多做 {ax.loc[("sell", "now", "Q", FULL), "entries"]:.0f} 筆交易；正式策略有 {num(tx.loc[("E2", "sell", FULL), "alarm"])}% 由警報觸發，多做 {ax.loc[("sell", "now", "E2", FULL), "entries"]:.0f} 筆，只有 {ax.loc[("sell", "now", "E2", FULL), "better"]:.1f}% 的組變好。加上[第二十八輪]({r28})測過融資暴增收緊停利也沒過，個股融資變化不再重測。

## 四、猜測和限制

- **猜對的。** 第二句「融資大減後會飆」看不出來；第四句「震盪變大」說對；兩條規則放進帳戶都不會過關，因為不買讓錢閒著、提早賣多付成本。
- **猜錯的。** 我原本猜第一句「隔天開高必殺」和第三句「融資增加又不漲比較差」方向會對、只是幅度不到 1 點；實際扣掉漲幅和爆量後，第一句在電子股反而少跌，第三句兩群都多漲。
- **假世界檢查。** 在同一季、當天漲跌與爆量同一組的股票裡隨機打亂標籤 1,000 次，單一群誤判成「對」的比例是 {num(fk[["electronics", "others"]].to_numpy().min())}% 到 {num(fk[["electronics", "others"]].to_numpy().max())}%，兩群同時對（「說對了」）四句都是 {num(fk.both.max())}%，低於事前訂的 1%。
- **限制。** 同一天有沒有利多新聞或被節目點名，沒有資料可以扣；融資餘額分不出散戶追價還是當沖留倉；這輪只測融資增減，沒有測「融資使用率過高」的水位；正式策略的 AI 名單是事後挑的。
- **核對。** 沒有加融資規則的帳戶，跑 {int(same62.runs.sum())} 種情況和第六十二輪存檔完全相同；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

"""
    links = """[事前設計](lin_round63/design.md) · [設計補充](lin_round63/addendum.md) · [500 組數字](lin_round63/settings.csv) · [每季回歸](lin_round63/quarters.csv) · [各項比較](lin_round63/comparisons.csv) · [四句話判定](lin_round63/claims.csv) · [總結論](lin_round63/answers.csv) · [假世界](lin_round63/fake.csv) · [點名六次暴增](lin_round63/named.csv) · [每組帳戶結果](lin_round63/results.csv) · [每年成長](lin_round63/years.csv) · [六項標準](lin_round63/gates.csv) · [帳戶差距](lin_round63/against.csv) · [按門檻分](lin_round63/by_size.csv) · [少買與早賣比例](lin_round63/touched.csv) · [和第 62 輪核對](lin_round63/same_as_62.csv) · [獨立核對](lin_round63/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(claims, answers) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text(
        '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>強哥研究 63｜融資暴增，隔天必殺？</title><style>"
        + STYLE + old.CSS + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>",
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    render()
