"""Round 65. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round39_html as old
import research_lin_round65 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, pc, signed

REPORT = q.OUT.parent / "lin_round65_20261225"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
LOW, HIGH, TICKS = -4., 12., (-3, 0, 3, 6, 9)
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
GATE_ORDER = ("大多數數字都賺更多", "三個時期都沒有少賺", "回檔沒有變深", "不是碰巧", "換一群股票也有用", "贏過隨便挑")

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十七、五十八、六十、六十一、六十二、六十三輪本機快取。

    python -X utf8 research_lin_round65.py prepare
    python -X utf8 research_lin_round65.py stocks
    python -X utf8 research_lin_round65.py accounts
    python -X utf8 research_lin_round65.py summary
    python -X utf8 research_lin_round65_audit.py
    python -X utf8 research_lin_round65_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round65.py"
"""


def picture(claims, answers):
    """40-day return advantage of profitable over loss-making breakout+revenue stocks, with 99% ranges in electronics and non-electronics."""
    at = lambda x: f"{100 * (x - LOW) / (HIGH - LOW):.1f}%"
    grid = "".join(f'<u{"" if x else " class=zero"} style="left:{at(x)}"></u>' for x in TICKS)
    x, ans = claims.set_index(["kind", "who"]), answers.set_index("kind").answer
    assert LOW < claims.low.min() and claims.high.max() < HIGH
    labels = dict(last_q="最新一季本業賺錢對虧損", four_q="近四季合計本業賺錢對虧損")
    out = []
    for kd in q.KINDS:
        marks, words, numbers = "", [], ""
        for who, tag, short in (("electronics", "", "電子"), ("others", "other", "非電子")):
            r = x.loc[(kd, who)]
            marks += f'<s class="{tag}" style="left:{at(r.low)};width:calc({at(r.high)} - {at(r.low)})"></s><em class="{tag}{"" if r.side == "對" else " no"}" style="left:{at(r.value)}"></em>'
            words.append(f"{q.GROUPS[who]} {signed(r.value)} 點（範圍 {num(r.low)} 至 {num(r.high)}，{r.side}）")
            numbers += f"<span>{short} {signed(r.value)}</span>"
        out.append(f'<div class="row" title="{labels[kd]}（{ans[kd]}）：{"；".join(words)}"><span>{labels[kd]}</span><i>{grid}{marks}</i><b>{numbers}</b></div>')
    axis = "".join(f'<small style="left:{at(x)}">{signed(x, 0) if x else 0}</small>' for x in TICKS)
    return ('<figure class="rows" role="img" aria-label="本業有賺錢與虧損的突破股，抱 40 天報酬差距與 99% 範圍"><figcaption>同樣突破且營收成長，本業有賺錢比虧損的抱 40 天多漲幾點？</figcaption>'
            '<p>2012 到 2026 年逐季同一晚相比的平均。上藍是電子股，下橘是非電子股。橫條是 99% 範圍；空心代表範圍跨過零（看不出來）。</p>'
            + "".join(out) + f'<div class="row head"><span></span><i>{axis}</i><b></b></div></figure>')


def claim_rows(claims, answers):
    x, ans = claims.set_index(["kind", "who"]), answers.set_index("kind").answer
    rows = []
    for kd, title in (("last_q", "最新一季本業有賺錢 vs 虧損"), ("four_q", "近四季合計本業有賺錢 vs 虧損")):
        e, o = x.loc[(kd, "electronics")], x.loc[(kd, "others")]
        rows.append([
            title,
            ans[kd],
            f"{signed(e.value)} 點（{num(e.low)} 至 {num(e.high)}）",
            f"{num(e.loss_share)}%",
            f"{signed(o.value)} 點（{num(o.low)} 至 {num(o.high)}）",
            f"{num(o.loss_share)}%",
        ])
    return rows


def account_rows(against):
    x = against.set_index(["way", "base", "who", "segment"])
    rows = []
    for who in ("Q", "E2", "others"):
        for way, base, label in (("profit", "now", "剔除本業虧損股"), ("profit_random", "now", "隨便少買一樣多檔"), ("profit", "profit_random", "剔除虧損減隨便少買")):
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
    claims, answers, fake, comp, gates, against, by_kind, touched, same_b, audit = (
        q.read(n) for n in ("claims", "answers", "fake", "comparisons", "gates", "against", "by_kind", "touched", "same_as_before", "audit")
    )
    slips = q.read("his_slips", dtype=dict(stock=str))

    cx = claims.set_index(["kind", "who"])
    ans = answers.set_index("kind").answer
    fk = fake.set_index("kind")
    cp = comp.set_index(["who", "sample", "kind", "hold", "period"])
    ax = against.set_index(["way", "base", "who", "segment"])
    bk = by_kind.set_index(["way", "base", "who", "segment", "kind"])
    tx = touched.set_index(["who", "account", "kind"])

    # Verify every prose statement against the saved tables
    assert ans.to_dict() == dict(last_q="看不出來", four_q="看不出來")
    assert all(cx.loc[(kd, w), "side"] == "看不出來" for kd in q.KINDS for w in q.GROUPS)
    assert cp.loc[("electronics", "all", "last_q", 40, "2024-26"), "value"] < 0
    assert cp.loc[("others", "all", "last_q", 40, "2024-26"), "value"] < 0
    assert cp.loc[("electronics", "all", "last_q", 40, "全部"), "value"] > cp.loc[("electronics", "survivors", "last_q", 40, "全部"), "value"]
    assert int(gates[gates.who == "Q"].passed.sum()) == 1 and int(gates[gates.who == "E2"].passed.sum()) == 0
    assert all(ax.loc[("profit", "now", w, FULL), "cagr"] < 0 for w in ("Q", "E2", "others"))
    assert all(ax.loc[("profit", "profit_random", w, FULL), "cagr"] < 0 for w in ("Q", "E2"))
    assert ax.loc[("profit", "profit_random", "others", FULL), "cagr"] > 0
    assert fk.both.max() == 0 and fk[["electronics", "others"]].to_numpy().max() < 1.0
    assert same_b.gap.max() == 0 and int(same_b.runs.sum()) == 120 and audit.same.all()

    r43, r49, r58, r62 = (next(q.OUT.parent.glob(f"lin_round{n}_2026*.md")).name for n in (43, 49, 58, 62))
    el1, ot1 = cx.loc[("last_q", "electronics")], cx.loc[("last_q", "others")]
    el4, ot4 = cx.loc[("four_q", "electronics")], cx.loc[("four_q", "others")]
    surv1 = cp.loc[("electronics", "survivors", "last_q", 40, "全部")]
    n_slips = len(slips)
    n_l1, n_l4 = int(slips.loss_last_q.sum()), int(slips.loss_four_q.sum())

    start = f"""# 第六十五輪｜虧損突破股剔除後反而少賺；他自己也常買虧損轉機股

2026 年 12 月 25 日 · 台灣股票，2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**強哥常說「沒賺錢、虧損的公司就算突破也絕不碰」，但把本業虧損股剔除後，兩套規則每年反而少賺 0.8 到 1.2 點，在電子股還輸給同晚隨便少買一樣多檔。現行做法不改。**

- **一檔一檔比，平均雖偏正，但波動太大、99% 範圍都跨過零。** 已符合突破與營收成長的候選股裡，約 {num(el1.loss_share)}% 到 {num(el4.loss_share)}% 本業還在虧損。抱 40 個交易日，最新一季有賺錢的比虧損的在電子股多漲 {num(el1.value)} 點（範圍 {num(el1.low)} 至 {num(el1.high)}）、非電子股多 {num(ot1.value)} 點（{num(ot1.low)} 至 {num(ot1.high)}），兩群都判「看不出來」；到了 2024 到 2026 年，兩群反而是虧損突破股漲比較多。
- **放進 500 組帳戶，電子股連「隨便少買」都贏不過。** 2017 到 2026 年剔除本業虧損股，研究基準每年少賺 {num(-ax.loc[("profit", "now", "Q", FULL), "cagr"])} 點（只有 {num(ax.loc[("profit", "now", "Q", FULL), "better"])}% 的組變好），正式策略少賺 {num(-ax.loc[("profit", "now", "E2", FULL), "cagr"])} 點（{num(ax.loc[("profit", "now", "E2", FULL), "better"])}% 變好）；和同晚隨便少買一樣多檔比，還各少 {num(-ax.loc[("profit", "profit_random", "Q", FULL), "cagr"])} 點與 {num(-ax.loc[("profit", "profit_random", "E2", FULL), "cagr"])} 點，因為能突破又有兩成營收成長的虧損電子股，不少是營收先轉強的轉機股。
- **補回下市股的影響很小。** 把[第四十三輪]({r43})補回的 124 家下市電子公司拿掉，電子股 40 天差距是 +{num(surv1.value)} 點，補回後是 +{num(el1.value)} 點，只多 0.1 點，沒有改變結論。
- **他自己的扣訊單也沒有避開虧損股。** [第四十九輪]({r49})整理的 {n_slips} 筆買進或加碼簡訊裡，買進當晚最新一季本業虧損的有 {n_l1} 筆（{pc(100 * n_l1 / n_slips)}），近四季合計虧損的有 {n_l4} 筆（{pc(100 * n_l4 / n_slips)}），比例和一般突破股差不多。

"""
    first = f"""## 一、怎麼測

- **季報與公告截止日。** 沿用[第五十八輪]({r58})整理的三份季報資料（2010–12 年公開資訊觀測站合併與個別損益表、2013 年起資料庫季報、下市電子公司 FinMind 季報）與法定截止日（5/15、8/14［2012 年前合併半年報 9/13］、11/14、隔年 3/31），每個看盤日晚上只用法定截止日已過的季報。金融業等無營業利益欄位或缺資料者不剔除。
- **兩種虧損口徑一起驗。** 「最新一季本業虧損」（單季營業利益 ≤ 0）與「近四季合計本業虧損」（同一報表基礎連續四季營業利益合計 ≤ 0），在[第六十二輪]({r62})的 500 組自訂數字與五個星期幾裡各隨機分 250 組。
- **配同晚隨機少買對照。** 多加剔除條件一定會少買幾檔，所以每個晚上另外從想買的股票裡隨便劃掉一樣多檔，確認差別來自「避開虧損」還是「少買讓錢閒著」。

## 二、一檔一檔比：虧損的突破股比較差嗎？

{table(["口徑，抱 40 個交易日", "結論", "電子股，差距（99% 範圍）", "虧損股佔比", "非電子股，差距（99% 範圍）", "虧損股佔比"], claim_rows(claims, answers))}

- **近四季合計在非電子股最接近，仍差一點。** 非電子股近四季合計有賺錢的比虧損的多漲 {num(ot4.value)} 點，99% 範圍下緣是 {num(ot4.low)} 點，略低於零（抱 60 天為 +{num(cp.loc[("others", "all", "four_q", 60, "全部"), "value"])} 點，範圍 {num(cp.loc[("others", "all", "four_q", 60, "全部"), "low"])} 至 {num(cp.loc[("others", "all", "four_q", 60, "全部"), "high"])}）。
- **為什麼跨期不穩。** 最新一季口徑在電子股 2012–16、2017–23 年分別多 +{num(cp.loc[("electronics", "all", "last_q", 40, "2012-16"), "value"])}、+{num(cp.loc[("electronics", "all", "last_q", 40, "2017-23"), "value"])} 點，但 2024–26 年變成 {signed(cp.loc[("electronics", "all", "last_q", 40, "2024-26"), "value"])} 點（非電子股 2024–26 年也是 {signed(cp.loc[("others", "all", "last_q", 40, "2024-26"), "value"])} 點）。虧損卻能創高又有營收成長的股票大起大落，多頭時爆發力不輸賺錢的公司。
- **他自己買過哪些虧損股。** 扣訊單裡買進當晚最新一季本業虧損的 {n_l1} 筆，包括記憶體、面板、玻纖布與光通訊景氣谷底剛拉漲停的時候（如華邦電、晶豪科、力積電、旺宏、群創、友達、台玻、光環、富采、國碩、矽統、盟立）。

## 三、放進 500 組帳戶有沒有用？沒有

{table(["帳戶比較，500 組的中間值", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔差，2017–26", "變好的組，2017–26"], account_rows(against))}

- **六項事前標準，研究基準只過 1 項、正式策略 0 項過關：**

{table(["事前標準", "研究基準", "正式策略"], gate_rows(gates))}

- **剔除比例不高，但在電子股剛好砍到轉機股。** 2017 到 2026 年，研究基準想買的股票平均被剔除 {num(tx.loc[("Q", FULL, "all"), "left"])}%（最新一季 {num(tx.loc[("Q", FULL, "last_q"), "left"])}%、近四季 {num(tx.loc[("Q", FULL, "four_q"), "left"])}%），正式策略被剔除 {num(tx.loc[("E2", FULL, "all"), "left"])}%。兩種口徑拆開看，2017 到 2026 年都是少賺：研究基準最新一季 {signed(bk.loc[("profit", "now", "Q", FULL, "last_q"), "cagr"])} 點、近四季 {signed(bk.loc[("profit", "now", "Q", FULL, "four_q"), "cagr"])} 點；正式策略最新一季 {signed(bk.loc[("profit", "now", "E2", FULL, "last_q"), "cagr"])} 點、近四季 {signed(bk.loc[("profit", "now", "E2", FULL, "four_q"), "cagr"])} 點。
- **非電子股雖贏過隨便少買，仍抵不過錢閒著。** 2017 到 2026 年非電子股剔除虧損比隨便少買多 {signed(ax.loc[("profit", "profit_random", "others", FULL), "cagr"])} 點，但隨便少買本身讓帳戶少賺 {num(-ax.loc[("profit_random", "now", "others", FULL), "cagr"])} 點，合起來還是比現行規則少 {num(-ax.loc[("profit", "now", "others", FULL), "cagr"])} 點。虧損股剔除條件不再換口徑重測。

## 四、猜測和限制

- **猜對的。** 一檔一檔比兩群都判「看不出來」，補回下市股只讓差距微幅拉開 0.1 點；放進兩套帳戶都沒過六項標準；他自己的扣訊單確實照買景氣谷底的虧損題材股。
- **假世界檢查。** 在同一季候選股間隨機打亂虧損標籤 1,000 次，單一群誤判率為 {num(fk[["electronics", "others"]].to_numpy().min())}% 到 {num(fk[["electronics", "others"]].to_numpy().max())}%，兩群同時對（「說對了」）兩種口徑都是 {num(fk.both.max())}%，低於事前訂的 1%。
- **限制。** 用法定截止日當已知日，早幾天公告的季報會晚幾天生效，但不會偷看未來；本輪看本業營業利益，不含業外損益；正式策略的 AI 名單是事後挑的。
- **核對。** 現行規則跑 {int(same_b.runs.sum())} 種情況，和第六十二、六十三輪存檔完全相同；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

"""
    links = """[事前設計](lin_round65/design.md) · [500 組數字](lin_round65/settings.csv) · [每季個股比較](lin_round65/quarters.csv) · [各項比較](lin_round65/comparisons.csv) · [主判定](lin_round65/claims.csv) · [總結論](lin_round65/answers.csv) · [假世界](lin_round65/fake.csv) · [扣訊單虧損檢查](lin_round65/his_slips.csv) · [每組帳戶結果](lin_round65/results.csv) · [每年成長](lin_round65/years.csv) · [六項標準](lin_round65/gates.csv) · [帳戶差距](lin_round65/against.csv) · [按口徑分](lin_round65/by_kind.csv) · [剔除比例](lin_round65/touched.csv) · [和前輪存檔核對](lin_round65/same_as_before.csv) · [獨立核對](lin_round65/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(claims, answers) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text(
        '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>強哥研究 65｜虧損股就算型態完成也不買？</title><style>"
        + STYLE + old.CSS + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>",
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    render()
