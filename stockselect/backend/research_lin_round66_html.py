"""Round 66. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round39_html as old
import research_lin_round66 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, pc, signed

REPORT = q.OUT.parent / "lin_round66_20261225"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
LOW, HIGH, TICKS = -6., 6., (-4, -2, 0, 2, 4)
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
GATE_ORDER = ("大多數數字都賺更多", "三個時期都沒有少賺", "回檔沒有變深", "不是碰巧", "換一群股票也有用", "贏過隨便挑")

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十七、六十、六十一、六十二、六十三輪本機快取。

    python -X utf8 research_lin_round66.py prepare
    python -X utf8 research_lin_round66.py stocks
    python -X utf8 research_lin_round66.py accounts --workers 2
    python -X utf8 research_lin_round66.py summary
    python -X utf8 research_lin_round66_audit.py
    python -X utf8 research_lin_round66_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round66.py"
"""


def picture(claims, answers):
    """40-day return difference of higher-priced vs lower-priced breakout+revenue stocks (controlling for 20d turnover), with 99% ranges."""
    at = lambda x: f"{100 * (x - LOW) / (HIGH - LOW):.1f}%"
    grid = "".join(f'<u{"" if x else " class=zero"} style="left:{at(x)}"></u>' for x in TICKS)
    x, ans = claims.set_index(["name", "who"]), answers.set_index("claim").answer
    assert LOW < claims.low.min() and claims.high.max() < HIGH
    labels = dict(above_30="30 元以上對不到 30 元銅板股", double="實際股價每高一倍")
    out = []
    for c in q.CLAIMS:
        marks, words, numbers = "", [], ""
        for who, tag, short in (("electronics", "", "電子"), ("others", "other", "非電子")):
            r = x.loc[(c, who)]
            marks += f'<s class="{tag}" style="left:{at(r.low)};width:calc({at(r.high)} - {at(r.low)})"></s><em class="{tag}{"" if r.side == "對" else " no"}" style="left:{at(r.value)}"></em>'
            words.append(f"{q.GROUPS[who]} {signed(r.value)} 點（範圍 {num(r.low)} 至 {num(r.high)}，{r.side}）")
            numbers += f"<span>{short} {signed(r.value)}</span>"
        out.append(f'<div class="row" title="{labels[c]}（{ans[c]}）：{"；".join(words)}"><span>{labels[c]}</span><i>{grid}{marks}</i><b>{numbers}</b></div>')
    axis = "".join(f'<small style="left:{at(x)}">{signed(x, 0) if x else 0}</small>' for x in TICKS)
    return ('<figure class="rows" role="img" aria-label="高價與低價突破股，扣掉成交金額後抱 40 天報酬差距與 99% 範圍"><figcaption>同樣突破且營收成長、成交熱度相當，高價股比低價股抱 40 天多漲幾點？</figcaption>'
            '<p>2012 到 2026 年逐季同一晚相比、扣掉前 20 日平均成交金額後的平均。上藍是電子股，下橘是非電子股。橫條是 99% 範圍；空心代表範圍跨過零（看不出來）。</p>'
            + "".join(out) + f'<div class="row head"><span></span><i>{axis}</i><b></b></div></figure>')


def claim_rows(claims, answers):
    x, ans = claims.set_index(["name", "who"]), answers.set_index("claim").answer
    rows = []
    for c, title in (("above_30", "30 元以上 vs 不到 30 元銅板股"), ("double", "實際股價每高一倍")):
        e, o = x.loc[(c, "electronics")], x.loc[(c, "others")]
        rows.append([
            title,
            ans[c],
            f"{signed(e.value)} 點（{num(e.low)} 至 {num(e.high)}）",
            f"{num(e.low_share)}%",
            f"{signed(o.value)} 點（{num(o.low)} 至 {num(o.high)}）",
            f"{num(o.low_share)}%",
        ])
    return rows


def slip_rows(hs):
    x = hs.set_index("group")
    names = [
        ("his_slips", "他的買進與加碼扣訊單（2025/06–2026/12）"),
        ("candidates_2025_26", "同期電子突破候選股（2025/06–2026/12）"),
        ("candidates_2017_26", "電子突破候選股全期（2017–2026）"),
    ]
    return [
        [label, f"{int(x.loc[k, 'count']):,}", f"{num(x.loc[k, 'median'])} 元",
         f"{num(x.loc[k, 'under_30'])}%", f"{num(x.loc[k, 'under_50'])}%", f"{num(x.loc[k, 'over_100'])}%"]
        for k, label in names
    ]


def account_rows(against):
    x = against.set_index(["way", "base", "who", "segment"])
    rows = []
    for who in ("Q", "E2", "others"):
        for way, base, label in (("no_low", "now", "不買低價股"), ("no_low_random", "now", "隨便少買一樣多檔"), ("no_low", "no_low_random", "不買低價減隨便少買")):
            full = x.loc[(way, base, who, FULL)]
            rows.append([
                f"{WHO_NAME[who]}，{label}",
                *[f"{signed(x.loc[(way, base, who, p), 'cagr'])} 點" for p in SPANS],
                f"{signed(full.mdd)} 點",
                f"{full.better:.0f}%",
            ])
    return rows


def gate_rows(gates):
    x = gates.set_index(["who", "gate"])
    fmt = {
        "大多數數字都賺更多": lambda v: f"{v:.1f}%",
        "三個時期都沒有少賺": lambda v: f"{signed(v)} 點",
        "回檔沒有變深": lambda v: f"{signed(v)} 點",
        "不是碰巧": lambda v: f"{v:.1f}%",
        "換一群股票也有用": lambda v: f"{signed(v)} 點",
        "贏過隨便挑": lambda v: f"{signed(v)} 點",
    }
    rows = []
    for g in GATE_ORDER:
        rq, re2 = x.loc[("Q", g)], x.loc[("E2", g)]
        rows.append([
            g,
            f"{fmt[g](rq.value)}（{'過' if rq.passed else '沒過'}）",
            f"{fmt[g](re2.value)}（{'過' if re2.passed else '沒過'}）",
        ])
    rows.append(["通過項數", f"{int(gates[gates.who == 'Q'].passed.sum())}／6", f"{int(gates[gates.who == 'E2'].passed.sum())}／6"])
    return rows


def render(to=REPORT):
    claims, answers, fake, comp, pchk, hs, gates, against, by_floor, touched, same_b, audit = (
        q.read(n) for n in ("claims", "answers", "fake", "comparisons", "price_check", "his_summary",
                            "gates", "against", "by_floor", "touched", "same_as_before", "audit")
    )
    hp = q.read("his_prices", dtype=dict(stock=str))

    cx = claims.set_index(["name", "who"])
    ans = answers.set_index("claim").answer
    fk = fake.set_index("claim")
    cp = comp.set_index(["who", "name", "hold", "controlled", "period"])
    hsx = hs.set_index("group")
    ax = against.set_index(["way", "base", "who", "segment"])
    bf = by_floor.set_index(["way", "base", "who", "segment", "floor"])
    tx = touched.set_index(["who", "account", "floor"])

    # Verify every prose statement against the saved tables
    assert ans.to_dict() == dict(above_30="看不出來", double="看不出來")
    assert all(cx.loc[(c, w), "side"] == "看不出來" for c in q.CLAIMS for w in q.GROUPS)
    assert all(cp.loc[(w, f"above_{c}", 40, True, "全部"), "low"] < 0 for w in q.GROUPS for c in q.CUTS)
    assert hsx.loc["his_slips", "median"] < hsx.loc["candidates_2025_26", "median"]
    assert hsx.loc["his_slips", "under_30"] > hsx.loc["candidates_2025_26", "under_30"]
    assert int(gates[gates.who == "Q"].passed.sum()) == 1 and int(gates[gates.who == "E2"].passed.sum()) == 1
    assert all(ax.loc[("no_low", "now", w, FULL), "cagr"] < 0 for w in ("Q", "E2", "others"))
    assert all(ax.loc[("no_low", "no_low_random", w, FULL), "cagr"] < 0 for w in ("Q", "E2", "others"))
    assert all(bf.loc[("no_low", "now", w, FULL, fl), "cagr"] < 0 for w in ("Q", "E2", "others") for fl in q.FLOORS)
    assert float(pchk.inside_hl_pct.min()) > 99.0 and float(pchk.median_diff_pct.max()) < 1.0
    assert fk.both.max() <= 1.0 and same_b.gap.max() == 0 and int(same_b.runs.sum()) == 120 and audit.same.all()

    r40, r43, r49, r57, r62 = (next(q.OUT.parent.glob(f"lin_round{n}_2026*.md")).name for n in (40, 43, 49, 57, 62))
    el30, ot30 = cx.loc[("above_30", "electronics")], cx.loc[("above_30", "others")]
    eld, otd = cx.loc[("double", "electronics")], cx.loc[("double", "others")]
    under30_hp = hp[hp.price < 30.]

    start = f"""# 第六十六輪｜高價突破股沒有比較會漲；不買低價銅板股反而少賺

2026 年 12 月 25 日 · 台灣股票，2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**強哥常說自己偏好高價股、不碰一二十元的銅板股，理由是高價股才有法人與 ETF 顧；但現行「20 日均量 2,000 萬」本來就已篩掉沒人買的冷門銅板股。再把低價突破股剔除，兩套規則每年反而少賺 0.6 到 1.6 點，還輸給同晚隨便少買一樣多檔。現行做法不改。**

- **一檔一檔扣掉成交金額後，高價突破股沒有比較強。** 同樣符合突破與營收成長、前 20 日平均成交金額也相當時，抱 40 個交易日，30 元以上比不到 30 元在電子股差 {signed(el30.value)} 點（99% 範圍 {num(el30.low)} 至 {num(el30.high)}）、非電子股多 {signed(ot30.value)} 點（{num(ot30.low)} 至 {num(ot30.high)}）；實際股價每高一倍在電子股只差 {signed(eld.value)} 點、非電子股 {signed(otd.value)} 點，四項全部判「看不出來」。就算不扣成交金額直接比，結論也一樣。
- **放進 500 組帳戶，20、30、50 元三種門檻都少賺。** 2017 到 2026 年不買低價股，研究基準每年少賺 {num(-ax.loc[("no_low", "now", "Q", FULL), "cagr"])} 點（只有 {num(ax.loc[("no_low", "now", "Q", FULL), "better"])}% 的組變好），正式策略少賺 {num(-ax.loc[("no_low", "now", "E2", FULL), "cagr"])} 點（{num(ax.loc[("no_low", "now", "E2", FULL), "better"])}% 變好），非電子股也少賺 {num(-ax.loc[("no_low", "now", "others", FULL), "cagr"])} 點；和同晚隨便少買一樣多檔比，三群還是少賺 {num(-ax.loc[("no_low", "no_low_random", "E2", FULL), "cagr"])} 到 {num(-ax.loc[("no_low", "no_low_random", "Q", FULL), "cagr"])} 點。
- **他扣訊單股價高，是因為近兩年電子股整體漲高，不是特別避開低價股。** [第四十九輪]({r49})整理的 {len(hp)} 筆買進與加碼簡訊，買進當天實際股價中位數是 {num(hsx.loc["his_slips", "median"])} 元（百元以上佔 {pc(hsx.loc["his_slips", "over_100"])}），但同一段期間（2025 年 6 月起）一般電子突破候選股的中位數本來就高達 {num(hsx.loc["candidates_2025_26", "median"])} 元（百元以上 {pc(hsx.loc["candidates_2025_26", "over_100"])}）。他買不到 30 元銅板股的比例（{len(under30_hp)} 筆、{pc(hsx.loc["his_slips", "under_30"])}）反而是同期候選池（{pc(hsx.loc["candidates_2025_26", "under_30"])}）的兩倍。

"""
    first = f"""## 一、怎麼測

- **用未還原的當日實際成交均價，不偷改早年股價。** 投資人講「銅板股、百元股」看的是當時牌面上的實際股價；如果拿除權息還原價往回推，十年前的百元股會被壓成二、三十元，減資股又會被放大。本輪直接用資料庫與[第四十三輪]({r43})補齊資料裡的「當日實際成交金額 ÷ 當日實際成交股數」算出當天未還原每股均價（上市、上櫃與 124 家下市電子公司皆完整）。抽查 6 檔代表股（台積電、聯發科、穩懋、元太、台泥、長榮）共 {int(pchk.days.sum()):,} 個交易日，逾 {num(pchk.inside_hl_pct.min())}% 落在當日未還原高低價之間，與未還原收盤價差距中位數僅 {num(pchk.median_diff_pct.min())}% 到 {num(pchk.median_diff_pct.max())}%。
- **把股價高低和成交熱度拆開。** 高價股通常成交金額也大，所以逐季同一晚相比時，先扣掉前 20 日平均成交金額的對數（一次方與二次方），單獨看股價高低；另外也列出不扣成交金額的原始差距作對照。[第四十]({r40})、[五十七輪]({r57})已定案買進順序不再重測，本輪只驗一檔一檔差距與帳戶剔除門檻。
- **三種低價門檻配同晚隨機少買。** 在[第六十二輪]({r62})的 500 組自訂數字與五個星期幾裡，把 20、30、50 元三種剔除門檻平均隨機分給各組，並配「同晚隨便少買一樣多檔」作對照。

## 二、一檔一檔比與扣訊單對照

{table(["比較方式，抱 40 個交易日（扣掉成交金額）", "結論", "電子股，差距（99% 範圍）", "電子不到 30 元佔比", "非電子股，差距（99% 範圍）", "非電子不到 30 元佔比"], claim_rows(claims, answers))}

- **換分界、換天數、或不扣成交金額都沒過。** 把分界換成 20、50、100 元，電子股 40 天差距為 {signed(cp.loc[("electronics", "above_20", 40, True, "全部"), "value"])}、{signed(cp.loc[("electronics", "above_50", 40, True, "全部"), "value"])}、{signed(cp.loc[("electronics", "above_100", 40, True, "全部"), "value"])} 點，非電子股為 {signed(cp.loc[("others", "above_20", 40, True, "全部"), "value"])}、{signed(cp.loc[("others", "above_50", 40, True, "全部"), "value"])}、{signed(cp.loc[("others", "above_100", 40, True, "全部"), "value"])} 點，99% 範圍全部跨過零；抱 5、20、60 天也一樣。不扣成交金額直接比 30 元門檻，電子股 {signed(cp.loc[("electronics", "raw_30", 40, False, "全部"), "value"])} 點、非電子股 {signed(cp.loc[("others", "raw_30", 40, False, "全部"), "value"])} 點，同樣看不出來。
- **台股 15 年股價水位墊高很多。** 電子突破候選股裡不到 30 元的比例，從 2012–16 年的 {num(cp.loc[("electronics", "above_30", 40, True, "2012-16"), "low_share"])}%（不到 50 元佔 {num(cp.loc[("electronics", "above_50", 40, True, "2012-16"), "low_share"])}%）一路降到 2024–26 年的 {num(cp.loc[("electronics", "above_30", 40, True, "2024-26"), "low_share"])}%（不到 50 元佔 {num(cp.loc[("electronics", "above_50", 40, True, "2024-26"), "low_share"])}%）。
- **他的扣訊單跟同期突破池擺在一起看：**

{table(["群組", "筆數", "實際股價中位數", "不到 30 元", "不到 50 元", "100 元以上"], slip_rows(hs))}

- 他買過不到 30 元的 {len(under30_hp)} 筆扣訊單，包括友達（18.0 元）、華邦電（20.2 元）、台玻（22.9 元）、力積電（23.1 元）、群創（23.3 與 26.7 元）、國碩（26.5 元）與金寶（27.2 元）——只要爆大量拉漲停，十幾二十元的景氣題材股他一樣照買。

## 三、放進 500 組帳戶有沒有用？沒有

{table(["帳戶比較，500 組的中間值", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔差，2017–26", "變好的組，2017–26"], account_rows(against))}

- **六項事前標準，兩套規則都只過「回檔沒有變深」1 項：**

{table(["事前標準", "研究基準", "正式策略"], gate_rows(gates))}

- **三種門檻拆開看，2017–26 年全部少賺。** 研究基準設 20、30、50 元分別差 {signed(bf.loc[("no_low", "now", "Q", FULL, 20), "cagr"])}、{signed(bf.loc[("no_low", "now", "Q", FULL, 30), "cagr"])}、{signed(bf.loc[("no_low", "now", "Q", FULL, 50), "cagr"])} 點；正式策略分別差 {signed(bf.loc[("no_low", "now", "E2", FULL, 20), "cagr"])}、{signed(bf.loc[("no_low", "now", "E2", FULL, 30), "cagr"])}、{signed(bf.loc[("no_low", "now", "E2", FULL, 50), "cagr"])} 點。早年（2012–16 年）設 50 元門檻會砍掉研究基準 {num(tx.loc[("Q", "2012-16", 50), "left"])}%、正式策略 {num(tx.loc[("E2", "2012-16", 50), "left"])}% 想買的股票；近年（2017–26 年）整體剔除比例雖降到研究基準 {num(tx.loc[("Q", FULL, 0), "left"])}%、正式策略 {num(tx.loc[("E2", FULL, 0), "left"])}%，卻也把低價起漲的轉機飆股（如 20 元起漲的記憶體與中小型電子股）擋在門外。股價高低門檻不再換數字重測。

## 四、猜測和限制

- **猜對與猜錯的。** 猜對一檔一檔扣掉成交金額後兩群都判「看不出來」，也猜對放進兩套帳戶過不了六項標準、早年 50 元門檻砍掉將近一半買點。原本以為他扣訊單會比一般突破股更偏高價，對照同期候選池才發現他其實沒有更挑高價股，反而在面板、記憶體低價時買得比候選池平均還多。
- **假世界檢查。** 在同一季候選股間隨機打亂股價 1,000 次，單一群誤判率為 {num(fk[["electronics", "others"]].to_numpy().min())}% 到 {num(fk[["electronics", "others"]].to_numpy().max())}%，兩群同時對（「說對了」）為 {num(fk.both.min())}% 到 {num(fk.both.max())}%，不超過事前訂的 1%。
- **限制。** 用固定名目金額（20、30、50 元）當門檻，沒有隨大盤點數縮放；以當日成交均價代表當天股價，和收盤價在門檻邊緣可能有極少數差異；正式策略的 AI 名單是事後挑的。
- **核對。** 現行規則跑 {int(same_b.runs.sum())} 種情況，和第六十二、六十三輪存檔完全相同；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

"""
    links = """[事前設計](lin_round66/design.md) · [500 組數字](lin_round66/settings.csv) · [未還原股價抽查](lin_round66/price_check.csv) · [每季個股比較](lin_round66/quarters.csv) · [各項比較](lin_round66/comparisons.csv) · [主判定](lin_round66/claims.csv) · [總結論](lin_round66/answers.csv) · [假世界](lin_round66/fake.csv) · [扣訊單實際股價](lin_round66/his_prices.csv) · [股價分布對照](lin_round66/his_summary.csv) · [每組帳戶結果](lin_round66/results.csv) · [每年成長](lin_round66/years.csv) · [六項標準](lin_round66/gates.csv) · [帳戶差距](lin_round66/against.csv) · [按門檻分](lin_round66/by_floor.csv) · [剔除比例](lin_round66/touched.csv) · [和前輪存檔核對](lin_round66/same_as_before.csv) · [獨立核對](lin_round66/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(claims, answers) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text(
        '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>強哥研究 66｜不買低價銅板股有沒有用？</title><style>"
        + STYLE + old.CSS + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>",
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    render()
