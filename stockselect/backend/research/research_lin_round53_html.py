"""Round 53. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round39_html as old
import research_lin_round53 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS

REPORT = q.OUT.parent / "lin_round53_20261225"
MORE = """td:nth-child(2),th:nth-child(2){text-align:right!important}td{font-variant-numeric:tabular-nums}
.words td:nth-child(2),.words th:nth-child(2){text-align:left!important}.words td{white-space:normal}.words td:first-child{white-space:nowrap}
.pair{display:grid;grid-template-columns:230px 1fr 1fr;gap:0 24px;align-items:center;padding:7px 0}.pair p{display:flex;align-items:center;gap:8px;margin:0;font-size:14px;color:#17363b;font-variant-numeric:tabular-nums}
.pair p em{display:block;height:14px;border-radius:0 4px 4px 0;background:#2a78d6}.pair p+p em{background:#c8792b}.pair.top,.pair.top p{font-size:13px;color:#526c6e}.pair.top{padding:0}.pair.main span{font-weight:700}
.pair.list{padding:14px 0 2px;font-weight:700;display:block}
.year{display:grid;grid-template-columns:52px 1fr 52px;gap:10px;align-items:center;padding:3px 0;font-size:14px}.year i{position:relative;display:block;height:14px;background:linear-gradient(90deg,transparent calc(50% - 1px),#86a6a1 0,#86a6a1 calc(50% + 1px),transparent 0)}
.year em{position:absolute;top:0;height:14px;border-radius:2px;background:#2a78d6}.year em.less{background:#c8792b}.year b{text-align:right;font-weight:500;font-variant-numeric:tabular-nums}
@media(max-width:600px){.pair{grid-template-columns:1fr 1fr;gap:2px 14px}.pair>span{grid-column:1/-1}.pair.top>span{display:none}}"""

SPANS = (*q.PERIODS, q.FULL)
WHAT = {43: "研究基準的六句話", 44: "大盤轉弱就全部賣掉，和六種改法", 45: "大盤轉弱時只賣弱的，六種分法、兩套規則", 46: "跌破頸線才出場等五種做法、兩套規則", 47: "換 500 份隨機名單，看頸線出場", 48: "同業一起突破，先買創高最多的"}
WIDE, KEEP = "三成後放寬停利，三期都領先", "正式策略：留賺兩成的"
COMMANDS = """在 backend 目錄執行，須先備妥第四十三到四十八、五十二輪本機快取。

    python -X utf8 research_lin_round53.py rerun --closed blank
    python -X utf8 research_lin_round53.py rerun --closed skip
    python -X utf8 research_lin_round53.py check
    python -X utf8 research_lin_round53.py second
    python -X utf8 research_lin_round53.py rerun --closed calendar
    python -X utf8 research_lin_round53.py summary
    python -X utf8 research_lin_round53_audit.py
    python -X utf8 research_lin_round53_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round53.py"
"""


def pc(x, k=1):
    return f"{x:.{k}f}%".replace("-", "−")


def num(x, k=1):
    return f"{x:.{k}f}".replace("-", "−")


def signed(x, k=1):
    return f"{x:+.{k}f}".replace("-", "−")


def three(m):
    """With the market exit, without it, and with less money: what it earns a year and how far it falls."""
    wide = lambda x, most: f"{62 * abs(x) / most:.1f}%"
    out = []
    for kind, title in (("official", "正式策略的 AI 名單"), ("random", "500 份隨機名單，取中間那份")):
        d = m.loc[(kind, q.FULL)]
        rows = [("看大盤，轉弱全部賣", d.now, d.now_mdd), ("不看大盤", d.none, d.none_mdd), (f"不看大盤，只放 {d.share:.0f}% 的錢", d.less, d.now_mdd)]
        assert max(r[1] for r in rows) < 30 and min(r[2] for r in rows) > -40
        out.append(f'<div class="pair list">{title}</div>' + "".join(f'<div class="pair{" main" if k == 0 else ""}" title="{n}：每年 {pc(c)}，最多跌 {pc(f)}"><span>{n}</span><p><em style="width:{wide(c, 30)}"></em>{pc(c)}</p><p><em style="width:{wide(f, 40)}"></em>{pc(f)}</p></div>'
                                                                    for k, (n, c, f) in enumerate(rows)))
    return ('<figure role="img" aria-label="看大盤、不看大盤、少放一點錢的每年報酬和最大回檔"><figcaption>同樣少跌，看大盤比少放錢划算</figcaption><p>2017 到 2026 年，十格帳戶，已扣成本。第三種的投入比例，是調到和第一種跌得一樣深。</p>'
            '<div class="pair top"><span></span><p>每年報酬</p><p>途中最多跌掉</p></div>' + "".join(out) + "</figure>")


def by_year(y):
    """What the market exit added or cost the official strategy, year by year."""
    out = []
    for r in y.itertuples():
        size = 45 * abs(r.change) / 35
        assert size <= 45
        out.append(f'<div class="year" title="{r.year} 年：看大盤 {pc(r.now)}，不看大盤 {pc(r.none)}"><span>{r.year}</span><i><em class="{"less" if r.change < 0 else "more"}" style="left:{50 - size if r.change < 0 else 50:.2f}%;width:{size:.2f}%"></em></i><b>{signed(r.change)}</b></div>')
    return '<figure role="img" aria-label="正式策略看大盤出場，每年多賺或少賺幾點"><figcaption>看大盤出場，每一年多賺或少賺幾點？</figcaption><p>正式策略。向右是看大盤賺得多，向左是賺得少。</p>' + "".join(out) + "</figure>"


def render(to=REPORT):
    j, c, a, m, v, dates, audit = (q.read(k) for k in ("judgements", "conditions", "accounts", "middles", "decision", "dates", "audit"))
    before, same = q.read("same_as_before"), q.read("same_as_round_52")
    y = q.read("years")
    y = y[(y.weeks == q.SKIP) & (y.rule == "E2")].sort_values("year")
    m, v, a = m.set_index(["kind", "segment"]), v.iloc[0], a.set_index(["weeks", "rule", "way", "segment"])
    folder = dict(old=q.OUT.parent, new=q.ROOT / q.SKIP / "out", other=q.ROOT / q.OTHER / "out")
    main = lambda w, k, rule, way: q.table(folder[w], k, "accounts").query("setting == 'main' and rule == @rule and way == @way").set_index("segment")
    keep = {w: main(w, 45, "E2", "gain20") for w in folder}
    gate = {w: q.table(f, 45, "verdict").query("rule == 'E2' and way == 'gain20'").iloc[0] for w, f in folder.items()}
    base, neck, lists = main("new", 45, "Q", "gain20"), main("new", 46, "E2", "neck"), q.table(folder["new"], 47, "verdict").set_index("what").value
    fall = {w: -keep[w].mdd_change_now[list(q.PERIODS)].min() for w in folder}
    own, drawn = m.loc["official"], m.loc["random"]
    wide = lambda w, s, col="cagr": a.loc[(w, "Q", "wide30", s), col]
    at = lambda w, rule, way, s, col="cagr": a.loc[(w, rule, way, s), col]
    moved, unsure = j[j.result == "改判"], j[j.result.str.startswith("看不穩")]
    good, bad = y[y.change > 0], y[y.change < 0]
    worst = bad.sort_values("change").head(5)
    # what the sentences below say
    assert len(j) == 37 and moved.what.tolist() == [WIDE] and unsure.what.tolist() == [KEEP] and (j.result == "照舊").sum() == 35 and moved.corrected.all() and unsure.corrected.all()
    assert [gate[w][["returns", "drawdown", "single", "sharp"]].tolist() for w in folder] == [[True, False, False, False], [True, True, True, True], [True, False, True, True]]
    assert fall["new"] < 1 < min(fall["old"], fall["other"]) and .8 < fall["new"] and max(gate[w].worst_change for w in ("new", "other")) < .15 and gate["new"].worst_spell.startswith("2023-05")
    assert (v.official, v.random, v.decision, v.timing) == ("划算的保險", "有用", "留著", False) and 90 < v.dates_beaten < 95
    assert -3 < own.change[q.FULL] < -1.5 and own.shallower[q.FULL] > 6 and own.saved[q.FULL] > 4 and drawn.change[q.FULL] > 0 and (own.shallower[list(q.PERIODS)] > 6).all()
    assert all(at(q.SKIP, "E2", "neck", s) > at(q.SKIP, "E2", "now", s) for s in SPANS) and not j[(j["round"].isin([46, 47])) & j.corrected].shape[0]
    assert all(wide(q.SKIP, s) > at(q.SKIP, "Q", "now", s) for s in SPANS) and wide(q.BLANK, "2012-16") < at(q.BLANK, "Q", "now", "2012-16")
    assert (keep["new"].change_now[list(q.PERIODS)] > 1).all() and base.change_now["2012-16"] < -1 and abs(base.change_now[q.FULL]) < .5 and 0 < neck.change_now["2024-26"] < 1 and neck.mdd_change_now[q.FULL] < -2 and lists["share"] < 70
    assert before.gap.max() == 0 and same.gap.max() < 1e-9 and audit.same.all() and len(dates[dates.segment == q.FULL]) == 201
    assert len(good) == 8 and len(bad) == 7 and set(worst.year) == {2013, 2015, 2017, 2023, 2024} and worst.change.max() < -10 and good.change.max() == y.set_index("year").change[2025]
    assert abs(own.saved["2012-16"]) < 2 and own.saved["2017-23"] < 2 and own.saved["2024-26"] > 10 and drawn.saved["2012-16"] < 0
    counts = j.groupby("round").result.agg(["size", lambda x: (x == "照舊").sum()]).set_axis(["all", "same"], axis=1)
    no = lambda ok: "" if ok else "，沒過"
    link = lambda k: f"[第 {k} 輪]({next(q.OUT.parent.glob(f'lin_round{k}_2026*.md')).name})"
    start = f"""# 第五十三輪｜補好漏洞後重算：舊結論幾乎不變，正式策略照舊看大盤出場

2026 年 12 月 25 日 · 台灣電子股，2012 年到 2026 年 12 月 18 日 · 十格帳戶，已扣成本 · 標準在計算前寫定 · 不是投資建議

**漏洞補好後，37 項舊結論有 35 項不變。正式策略「大盤轉弱就全部賣掉」也留著，因為少跌很多，代價不高。**

- **看大盤出場是划算的保險。** 正式策略 2017 到 2026 年，每年少賺 {num(abs(own.change[q.FULL]))} 點，最大回檔少 {own.shallower[q.FULL]:.0f} 點。如果改成不看大盤、只放 {own.share[q.FULL]:.0f}% 的錢，跌得一樣深，每年只賺 {pc(own.less[q.FULL])}；看大盤有 {pc(own.now[q.FULL])}。
- **不是 AI 名單造成的。** 換成 500 份隨機名單，看大盤反而每年多賺 {num(drawn.change[q.FULL])} 點，{drawn.calmer[q.FULL]:.0f}% 的名單跌得比較淺。
- **跌破頸線才出場，還是不採用。** 補好漏洞後，兩輪的標準照樣沒全過。
- **只有一項改判。** 研究基準賺三成後放寬停利，三個時期又都領先。它本來就在前瞻紀錄裡，繼續記。
- **另一項看不穩，維持原結論。** 正式策略「大盤轉弱時，留下賺兩成以上的」，一種補法剛好過關，另一種沒過。

## 一、37 項舊結論，變了什麼？

[上一輪](lin_round52_20261225.md)發現，農曆年整週休市後，程式會連續 12 週一檔都不買。第四十三到四十八輪都用到這段算法，所以用當時的程式、亂數和標準全部重跑，只換掉這一處。補法有兩種：整週休市的那週不算一週（主要），或照日曆算 12 週、只跳過空白那週。兩種都和原本不同，才算改判。

"""
    first = table(["輪次", "判定什麼", "幾項", "不變"], [[link(k), WHAT[k], r["all"], r["same"]] for k, r in counts.iterrows()]) + f"""

**改判的一項：研究基準賺三成後，停利從回落 15% 放寬到 20%。** 三個時期又都領先：

{table(["每年報酬", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔，2017–26"], [[n, *[pc(at(w, "Q", way, s)) for s in SPANS], pc(at(w, "Q", way, q.FULL, "mdd"))] for n, w, way in (("原本 15%", q.SKIP, "now"), ("賺三成後放寬到 20%", q.SKIP, "wide30"))])}

2012–16 年只多 {num(wide(q.SKIP, "2012-16") - at(q.SKIP, "Q", "now", "2012-16"))} 點，差距很小。

**看不穩的一項：正式策略遇到大盤轉弱，只賣賺不到兩成的。**

{table(["標準", "補漏洞前", "補好後", "補好後，另一種補法"], [
    ["三個時期都沒有少賺", *["、".join(signed(keep[w].change_now[s]) for s in q.PERIODS) + " 點" for w in folder]],
    ["回檔最多深 1 點", *[f"最差深 {num(fall[w], 2)} 點" + no(gate[w].drawdown) for w in folder]],
    ["不靠單一次事件", *[f"最差剩 {signed(gate[w].worst_change, 2)} 點" + no(gate[w].single) for w in folder]],
    ["挑得比 95% 的抽籤好", *[f"贏過 {pc(gate[w].beaten)}" + no(gate[w].sharp) for w in folder]]])}

- **過不過都只差一點點。** 而且好處幾乎都靠 2023 年 5 月那一次，把那次改回全部賣，每年只剩多 {num(gate["new"].worst_change)} 點。
- **研究基準用同一招沒有用。** 2012–16 年每年少 {num(abs(base.change_now["2012-16"]))} 點，2017–26 年差不多。
- **下一步要換名單再驗。** AI 名單是事後整理的，很多本來就是大漲股，少賣一點當然好看。

## 二、主要數字，補漏洞前後

"""
    names = [("研究基準", "Q", "now"), ("研究基準，不看大盤", "Q", "none"), ("研究基準，看頸線", "Q", "neck"), ("正式策略", "E2", "now"), ("正式策略，不看大盤", "E2", "none"), ("正式策略，看頸線", "E2", "neck")]
    arrow = lambda rule, way, s, col="cagr": f"{pc(at(q.BLANK, rule, way, s, col))} → {pc(at(q.SKIP, rule, way, s, col))}"
    second = table(["每年報酬，前 → 後", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔，2017–26"], [[n, *[arrow(rule, way, s) for s in SPANS], arrow(rule, way, q.FULL, "mdd")] for n, rule, way in names]
                   + [["0050 含息", *[pc(at(q.SKIP, "Q", "now", s, "etf")) for s in SPANS], pc(at(q.SKIP, "Q", "now", q.FULL, "etf_mdd"))]]) + f"""

- **多出來的都在 2024–26 年。** [上一輪](lin_round52_20261225.md)查過，研究基準多賺的全部來自 2026 年，所以這是更正，不代表規則變強。
- **看頸線的好處變小。** 正式策略 2024–26 年只多 {num(neck.change_now["2024-26"])} 點，2017–26 年的最大回檔還深 {num(abs(neck.mdd_change_now[q.FULL]))} 點。換 500 份隨機名單，只有 {lists["share"]:.0f}% 比較好（要八成），{link(47)}的結論不變。

## 三、正式策略要不要看大盤賣股票？

{link(44)}發現，「大盤轉弱就全部賣掉」對研究基準有用，正式策略卻每年少賺。這輪先訂好標準再決定：如果它只是讓你少跌，就和更簡單的辦法比，也就是不看大盤、只放一部分錢，讓最大回檔一樣深。

"""
    third = table(["正式策略，每年報酬", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔，2017–26"],
                  [["看大盤", *[pc(own.now[s]) for s in SPANS], pc(own.now_mdd[q.FULL])], ["不看大盤", *[pc(own.none[s]) for s in SPANS], pc(own.none_mdd[q.FULL])], ["不看大盤，少放錢", *[pc(own.less[s]) for s in SPANS], pc(own.now_mdd[q.FULL])]]) + f"""

「少放錢」的比例，每個時期各自調到和看大盤跌得一樣深。

- **三個時期都少跌。** 最大回檔少 {own.shallower[list(q.PERIODS)].min():.0f} 到 {own.shallower[list(q.PERIODS)].max():.0f} 點。
- **划算的程度，主要看 2024 年以後。** 和少放錢相比，2024–26 年每年多 {own.saved["2024-26"]:.0f} 點，前兩個時期只多 1 點左右。
- **隨機名單也是這樣。** 看大盤每年 {pc(drawn.now[q.FULL])}、回檔 {pc(drawn.now_mdd[q.FULL])}；不看是 {pc(drawn.none[q.FULL])}、{pc(drawn.none_mdd[q.FULL])}。{drawn.richer[q.FULL]:.0f}% 的名單看大盤賺得比較多。
- **代價是反彈年會少賺很多。** {"、".join(str(k) for k in sorted(worst.year))} 年，大盤跌破季線又漲回去，看大盤的那年少賺 {abs(worst.change.max()):.0f} 到 {abs(worst.change.min()):.0f} 點。15 年裡 {len(good)} 年比較好、{len(bad)} 年比較差。
- **時機可能是運氣。** 把賣出日期一起移到別的日子，做 200 次，真實日期只贏過 {v.dates_beaten:.0f}%，沒到事前訂的 95%。
"""
    fourth = f"""
## 四、猜錯的地方和限制

- **決定猜錯了。** 我事前猜「價錢差不多剛好，兩種名單不一致，看不出來」。結果兩種名單都支持留著。「最多兩三項改判」猜對，只有一項。
- **這是更正，不是新證據。** 還是同一段歷史，而且看過很多次。
- **名單換了 500 份，大盤還是同一個。** 2012 年以來只有 92 次轉弱。
- **少放錢的算法很理想。** 每天都調回固定比例，不計手續費，也不計現金利息。
- **先確認程式再看結果。** 保留舊算法重跑一次，{len(before)} 張舊表格一個數字都沒有變。補好漏洞後，{int(same.accounts.sum()):,} 個帳戶結果和上一輪另一套程式相同。
- **核對。** 另寫一套程式從股價重算，{len(audit)} 項全部相符。

**下一步：** [第五十四輪](lin_round54_20261225.md)測「正式策略先買營收創新高的」。[第五十五輪](lin_round55_20261225.md)把「大盤轉弱時，留下賺兩成以上的」換成 500 份隨機名單，看是不是 AI 名單造成的。

"""
    links = """[事前設計](lin_round53/design.md) · [37 項判定](lin_round53/judgements.csv) · [單項標準](lin_round53/conditions.csv) · [主要帳戶](lin_round53/accounts.csv) · [看大盤划不划算](lin_round53/middles.csv) · [每份名單](lin_round53/lists.csv) · [移動日期](lin_round53/dates.csv) · [逐年](lin_round53/years.csv) · [核對結果](lin_round53/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + second + third + fourth + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start + first + second) + three(m) + MD.render(third) + by_year(y) + MD.render(fourth + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    body = body.replace('<div class="scroll">', '<div class="scroll words">', 1)
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 53｜補好漏洞後重算</title><style>'
                                       + STYLE + old.CSS + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
