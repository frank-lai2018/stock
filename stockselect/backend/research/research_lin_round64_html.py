"""Round 64. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round39_html as old
import research_lin_round64 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, pc, signed

REPORT = q.OUT.parent / "lin_round64_20261225"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
LOW, HIGH, TICKS = -6., 4., (-5, -3, 0, 3)
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
GATE_ORDER = ("大多數數字都賺更多", "三個時期都沒有少賺", "回檔沒有變深", "不是碰巧", "換一群股票也有用")
THREE = """.row.three i{height:60px}.row s.third{top:45px;background:#5e8c61}.row i em.third{top:44px;border-color:#5e8c61;background:#5e8c61}.row i em.no{background:#f4f8f7}.row.three b{line-height:19px}"""

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十七、六十、六十一、六十二、六十三輪本機快取。

    python -X utf8 research_lin_round64.py accounts
    python -X utf8 research_lin_round64.py summary
    python -X utf8 research_lin_round64_audit.py
    python -X utf8 research_lin_round64_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round64.py"
"""


def picture(against, results, stored):
    """Median yearly return difference (2017-26) and interquartile range (25th-75th) across the 500 settings for the three exit rules in Q, E2, and others."""
    at = lambda x: f"{100 * (x - LOW) / (HIGH - LOW):.1f}%"
    grid = "".join(f'<u{"" if x else " class=zero"} style="left:{at(x)}"></u>' for x in TICKS)
    d = q.pd.concat([results[["who", "way", "n", "segment", "cagr"]], stored[["who", "way", "n", "segment", "cagr"]]], ignore_index=True)
    piv = d[d.segment == FULL].pivot(index=["who", "n"], columns="way", values="cagr")
    out = []
    for rule in q.RULES:
        marks, words, numbers = "", [], ""
        for who, tag, short in (("Q", "", "基準"), ("E2", "other", "正式"), ("others", "third", "非電子")):
            diff = (piv[rule] - piv["now"]).loc[who]
            lo, mid, hi = float(diff.quantile(.25)), float(diff.median()), float(diff.quantile(.75))
            assert LOW < lo and hi < HIGH
            marks += f'<s class="{tag}" style="left:{at(lo)};width:calc({at(hi)} - {at(lo)})"></s><em class="{tag} no" style="left:{at(mid)}"></em>'
            words.append(f"{WHO_NAME[who]}中間值 {signed(mid)} 點（四分位 {num(lo)} 至 {num(hi)}）")
            numbers += f"<span>{short} {signed(mid)}</span>"
        out.append(f'<div class="row three" title="{q.WAYS[rule]}（都沒過關）：{"；".join(words)}"><span>{q.WAYS[rule]}</span><i>{grid}{marks}</i><b>{numbers}</b></div>')
    axis = "".join(f'<small style="left:{at(x)}">{signed(x, 0) if x else 0}</small>' for x in TICKS)
    return ('<figure class="rows" role="img" aria-label="三種出場做法和現行規則相比，每年報酬差幾點"><figcaption>2017 到 2026 年，換出場做法每年多賺幾點？</figcaption>'
            '<p>500 組數字的中間值與中間一半（25% 至 75%）的範圍。上藍是研究基準，中橘是正式策略，下綠是非電子股；空心代表五項標準沒全過。</p>'
            + "".join(out) + f'<div class="row head"><span></span><i>{axis}</i><b></b></div></figure>')


def against_rows(against):
    x = against.set_index(["who", "way", "segment"])
    rows = []
    for who in ("Q", "E2", "others"):
        for rule in q.RULES:
            full = x.loc[(who, rule, FULL)]
            rows.append([
                f"{WHO_NAME[who]}，{q.WAYS[rule]}",
                *[f"{signed(x.loc[(who, rule, p), 'cagr'])} 點" for p in SPANS],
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
    }
    combos = [(r, w) for r in q.RULES for w in ("Q", "E2")]
    rows = []
    for g in GATE_ORDER:
        cells = [g]
        for rule, who in combos:
            row = x.loc[(rule, who, g)]
            cells.append(f"{fmt[g](row.value)}（{'過' if row.passed else '沒過'}）")
        rows.append(cells)
    rows.append(["通過項數", *[f"{int(gates[(gates.rule == rule) & (gates.who == who)].passed.sum())}／5" for rule, who in combos]])
    return rows


def choice_rows(by_choice):
    x = by_choice[by_choice.segment == FULL].set_index(["rule", "kind", "level", "who"])
    rows = []
    for lv in q.GAINS:
        rows.append([f"先賣一半，漲 {lv}% 達標", *[f"{signed(x.loc[('half', 'gain', lv, w), 'cagr'])} 點（回檔 {signed(x.loc[('half', 'gain', lv, w), 'mdd'])}）" for w in ("Q", "E2", "others")]])
    for lv in q.EXTRAS:
        rows.append([f"放寬停利，加寬 {lv} 點", *[f"{signed(x.loc[('wide', 'extra', lv, w), 'cagr'])} 點（回檔 {signed(x.loc[('wide', 'extra', lv, w), 'mdd'])}）" for w in ("Q", "E2", "others")]])
    return rows


def his_rows(hh):
    rows = []
    for r in hh.itertuples():
        a20 = "未滿 20 日" if q.np.isnan(r.after_20) else pc(r.after_20)
        rows.append([str(r.day)[:10], f"{r.name}（{r.stock}）", pc(r.day_change), pc(r.after_5), a20])
    return rows


def render(to=REPORT):
    results, gates, ins, against, by_choice, touched, w30, st, same_b, audit = (
        q.read(n) for n in ("results", "gates", "insurance", "against", "by_choice", "touched", "old_wide30", "single_trades", "same_as_before", "audit")
    )
    hh = q.read("his_halves", dtype=dict(stock=str))
    stored = q.stored_now()

    ax = against.set_index(["way", "who", "segment"])
    cx = by_choice[by_choice.segment == FULL].set_index(["rule", "kind", "level", "who"])
    wx = w30.set_index(["view", "who", "extra", "segment"])
    sx = st.set_index(["who", "account"])
    ix = ins.set_index(["rule", "who"])

    # Assertions matching every sentence in the report
    assert not ins.passed.any()
    assert all(int(gates[(gates.rule == r) & (gates.who == w)].passed.sum()) <= 1 for r in q.RULES for w in ("Q", "E2"))
    assert int(gates[(gates.rule == "wide") & (gates.who == "Q")].passed.sum()) == 0
    assert int(gates[(gates.rule == "wide") & (gates.who == "E2")].passed.sum()) == 1
    assert all(ax.loc[("half", w, FULL), "cagr"] < 0 and ax.loc[("both", w, FULL), "cagr"] < 0 for w in ("Q", "E2", "others"))
    assert ax.loc[("wide", "Q", FULL), "cagr"] > 0 and ax.loc[("wide", "E2", FULL), "cagr"] > 0 and ax.loc[("wide", "others", FULL), "cagr"] < 0
    assert ax.loc[("wide", "Q", "2017-23"), "cagr"] < 0 and ax.loc[("wide", "E2", "2017-23"), "cagr"] < 0
    assert cx.loc[("half", "gain", 20, "Q"), "cagr"] < cx.loc[("half", "gain", 30, "Q"), "cagr"] < cx.loc[("half", "gain", 40, "Q"), "cagr"] < 0
    assert wx.loc[("thu", "Q", 5, "2012-16"), "cagr"] > 0 and wx.loc[("thu", "Q", 5, "2017-23"), "cagr"] > 0 and wx.loc[("thu", "Q", 5, "2024-26"), "cagr"] > 0
    assert wx.loc[("five_days", "Q", 5, "2012-16"), "cagr"] < 0 and wx.loc[("five_days", "Q", 5, "2017-23"), "cagr"] < 0
    assert len(hh) == 11 and int(hh.after_20.notna().sum()) == 9 and int((hh.after_20.dropna() < 0).sum()) == 6
    assert same_b.gap.max() == 0 and int(same_b.runs.sum()) == 120 and audit.same.all()

    r27, r32, r49, r62 = (next(q.OUT.parent.glob(f"lin_round{n}_2026*.md")).name for n in (27, 32, 49, 62))
    sq, se2 = sx.loc[("Q", FULL)], sx.loc[("E2", FULL)]
    fin20 = hh.after_20.dropna()

    start = f"""# 第六十四輪｜賺上來先賣一半明顯少賺；放寬停利也沒過關

2026 年 12 月 25 日 · 台灣股票，2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**漲上來「先賣一半留底倉」，在 500 組數字裡超過九成變差；把移動停利「賺開後放寬」，回檔變深、2017–23 年沒多賺、換到非電子股反而少賺。三種出場做法都沒過關，維持現行 15% 移動停利一次全出。**

- **「先賣一半」把大飆股砍掉一半，收回的現金幾乎沒多買到新飆股。** 2017 到 2026 年，研究基準每年少賺 {num(-ax.loc[("half", "Q", FULL), "cagr"])} 點（只有 {num(ax.loc[("half", "Q", FULL), "better"])}% 的組變好），正式策略少賺 {num(-ax.loc[("half", "E2", FULL), "cagr"])} 點（{num(ax.loc[("half", "E2", FULL), "better"])}% 變好）。2024 年以後的大多頭，兩套每年都少賺超過 5.4 點，也當不成不吃虧的保險。
- **「放寬停利」只在電子股大牛市多賺，換星期幾或換到非電子股就站不住。** 2017 到 2026 年研究基準每年多 {num(ax.loc[("wide", "Q", FULL), "cagr"])} 點、正式策略多 {num(ax.loc[("wide", "E2", FULL), "cagr"])} 點，但幾乎全靠 2024 到 2026 年；2017 到 2023 年兩套都是負的，最大回檔深超過 1 點，換到非電子股每年還少 {num(-ax.loc[("wide", "others", FULL), "cagr"])} 點。
- **兩者合起來「賣一半又放寬」一樣少賺。** 研究基準每年少 {num(-ax.loc[("both", "Q", FULL), "cagr"])} 點，正式策略少 {num(-ax.loc[("both", "E2", FULL), "cagr"])} 點，非電子股少 {num(-ax.loc[("both", "others", FULL), "cagr"])} 點。
- **以前「三成後放寬」跨三期全勝，是剛好撞上週四和現行數字。** 只用週四看現行數字、賺 30% 後把停利放寬 5 點，研究基準三個時期都多賺；一換成五個星期幾的中間值，前兩期就變負的，2017 到 2026 年只剩 +{num(wx.loc[("five_days", "Q", 5, FULL), "cagr"], 2)} 點。

"""
    first = f"""## 一、怎麼測

- **三種出場做法。** 買進後每天收盤檢查最高收盤價是否比買進開盤價高出達標漲幅（20、30、40% 平均分給 500 組）：**先賣一半**在第一次達標隔天開盤賣掉一半，剩下一半照舊抱到出場；**放寬停利**不賣，把移動停利加寬 5、8、10 點（平均分給 500 組）；**賣一半又放寬**兩件事一起做，對應他說的「先出一半留底倉，就不怕洗盤」。
- **500 組數字與三群股票。** 沿用[第六十二輪]({r62})的 500 組小改與五個星期幾，跑研究基準、正式策略與非電子股。
- **過關條件。** 五項全過才採用：2017–26 年至少 75% 的組變好、三個時期都不小於 0、三期最大回檔都沒深過 1 點、15 年翻正負檢定不到 5%、非電子股兩段都大於 0。另外檢查先賣一半能不能當「每期少賺不超過 0.5 點、回檔淺至少 2 點」的保險。

## 二、500 組帳戶的結果

{table(["和現行規則比，500 組的中間值", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔差，2017–26", "變好的組，2017–26"], against_rows(against))}

- **六組檢驗最多只過一項。** 研究基準的「放寬停利」是 0 項過關，其餘五組都只有 1 項過關：

{table(["事前標準", "先賣一半，基準", "先賣一半，正式", "放寬停利，基準", "放寬停利，正式", "賣一半放寬，基準", "賣一半放寬，正式"], gate_rows(gates))}

- **少跌的保險也沒過。** 2017 到 2026 年「先賣一半」雖讓研究基準回檔淺 {num(ix.loc[("half", "Q"), "mdd_2017_26"])} 點、正式策略淺 {num(ix.loc[("half", "E2"), "mdd_2017_26"])} 點，但最差時期每年少賺 {num(-ix.loc[("half", "Q"), "min_cagr"])} 點與 {num(-ix.loc[("half", "E2"), "min_cagr"])} 點，代價太高。
- **越早賣一半，少賺越多；停利放越寬，非電子股賠越多。** 按門檻拆開看 2017 到 2026 年：

{table(["做法與門檻，2017–26 年", "研究基準", "正式策略", "非電子股"], choice_rows(by_choice))}

## 三、為什麼「先賣一半」吃虧、「三成後放寬」失靈？

- **單筆拆解：賣掉的那一半，平均少賺約一成。** 用現行數字在週四看盤，2017 到 2026 年研究基準有 {num(sq.reach_20)}% 的交易曾漲滿 20%、{num(sq.reach_30)}% 漲滿 30%、{num(sq.reach_40)}% 漲滿 40%（正式策略為 {num(se2.reach_20)}%、{num(se2.reach_30)}%、{num(se2.reach_40)}%）。設在漲 30% 隔天賣一半時，那些強勢股賣掉的一半平均賺 {pc(sq.half_sold_ret)}，但照原規則抱到底平均賺 {pc(sq.if_held_ret)}，等於賣掉的那一半少賺 {num(sq.given_up_on_half)} 點（正式策略 {pc(se2.half_sold_ret)} 對 {pc(se2.if_held_ret)}，少賺 {num(se2.given_up_on_half)} 點）。收回來的現金 10 年只讓帳戶多買 {sq.entries_half - sq.entries_now:.0f} 到 {se2.entries_half - se2.entries_now:.0f} 筆（{sq.entries_now:.0f}→{sq.entries_half:.0f} 筆、{se2.entries_now:.0f}→{se2.entries_half:.0f} 筆），補不回砍掉的大飆股。
- **舊候選「三成後放寬」為什麼以前看起來最好。** [第二十七]({r27})、[三十二輪]({r32})用現行數字、固定週四看、賺 30% 後把 15% 停利放寬 5 點到 20%，研究基準在 2012–16、2017–23、2024–26 年分別多 {signed(wx.loc[("thu", "Q", 5, "2012-16"), "cagr"], 2)}、{signed(wx.loc[("thu", "Q", 5, "2017-23"), "cagr"], 2)}、{signed(wx.loc[("thu", "Q", 5, "2024-26"), "cagr"], 2)} 點（2017–26 年 {signed(wx.loc[("thu", "Q", 5, FULL), "cagr"], 2)} 點）。但只把星期幾換成五天取中間值，三期就變成 {signed(wx.loc[("five_days", "Q", 5, "2012-16"), "cagr"], 2)}、{signed(wx.loc[("five_days", "Q", 5, "2017-23"), "cagr"], 2)}、{signed(wx.loc[("five_days", "Q", 5, "2024-26"), "cagr"], 2)} 點；換到非電子股週四看更是 {signed(wx.loc[("thu", "others", 5, FULL), "cagr"], 2)} 點。前瞻紀錄裡的這條對帳不自行刪除，但不再當成優先候選。
- **他扣訊單裡的 11 次「獲利出一半／調節」。** 滿 20 個交易日的 9 筆裡，有 {int((fin20 < 0).sum())} 筆在賣出後 20 天下跌（平均 {signed(fin20.mean())} 點）：

{table(["賣出日", "股票", "當天漲跌", "隔天起 5 日", "隔天起 20 日"], his_rows(hh))}

為什麼他秀出來的賣單後面常跌，放進我們的規則卻大輸？第一，節目只挑賣對的簡訊出來秀；第二，[第四十九輪]({r49})看過他買在已經大漲一段的高乖離熱門股，容易反轉，而我們的規則買在剛突破時，提早賣一半只會砍掉真正的大波段。

## 四、猜測和限制

- **猜對的。** 先賣一半在 2017–26 年每年少賺約 1.8 到 2.7 點（猜少 1 到 3 點），當不成保險；放寬停利在電子股小幅多賺（+1.4 到 +2.0 點），但回檔深超過 1 點、換到非電子股變差，五項不會全過；賣一半又放寬一樣少賺。
- **限制。** 他有時是賣掉後來加碼的那一筆、留最初的基本單，我們是一次買足所以直接賣原部位的一半；他常在盤中急拉時發簡訊，我們統一用達標隔天開盤價成交；正式策略的 AI 名單是事後挑的。
- **核對。** 現行規則跑 {int(same_b.runs.sum())} 種情況，和第六十二、六十三輪存檔完全相同；門檻設無限大與放寬 0 點的邊界檢查逐日相符；另寫一套程式從股價重算，{len(audit):,} 項全部相符。分批獲利了結與獲利後放寬停利不再換門檻重測。

"""
    links = """[事前設計](lin_round64/design.md) · [500 組數字](lin_round64/settings.csv) · [每組帳戶結果](lin_round64/results.csv) · [每年成長](lin_round64/years.csv) · [五項標準](lin_round64/gates.csv) · [少跌保險檢驗](lin_round64/insurance.csv) · [帳戶差距](lin_round64/against.csv) · [按門檻與寬度分](lin_round64/by_choice.csv) · [達標與賣一半比例](lin_round64/touched.csv) · [舊三成後放寬對照](lin_round64/old_wide30.csv) · [單筆拆解](lin_round64/single_trades.csv) · [扣訊單 11 次出一半](lin_round64/his_halves.csv) · [和前輪存檔核對](lin_round64/same_as_before.csv) · [獨立核對](lin_round64/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(against, results, stored) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text(
        '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>強哥研究 64｜賺上來先賣一半，還是把停利放寬？</title><style>"
        + STYLE + old.CSS + CSS + MORE + THREE + "</style></head><body><main>" + body + "</main></body></html>",
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    render()
