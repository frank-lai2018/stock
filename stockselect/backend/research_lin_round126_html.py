"""Round 126. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round126 as q
import research_lin_round126_accounts as w
from research_lin_round21_html import MD, STYLE, table
from research_lin_round39_html import CSS as OLD
from research_lin_round47_html import CSS
from research_lin_round53_html import MORE as PAIRS
from research_lin_round57_html import MORE, num, pc, signed

REPORT = q.OUT.parent / "lin_round126_20270101"
FULL, SPANS = w.FULL, (*w.SPANS, w.FULL)
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
SAID = dict(record="空單創一年新高，只是避險", warning="高檔黑 K 加空單連增，是警訊", covered="大跌日空單大幅回補，不用怕")
LABEL = dict(alarm="停買並清倉", pause="只停買", alarm_random="隨機停買並清倉", pause_random="隨機停買")
COMBOS = [(rule, who) for rule in w.RULES for who in ("Q", "E2")]

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十二、五十七、六十到六十三、七十一、七十二輪本機快取。第一支程式下載公開的期貨部位。

    python -X utf8 research_lin_round126.py fetch
    python -X utf8 research_lin_round126.py index
    python -X utf8 research_lin_round126.py again
    python -X utf8 research_lin_round126_accounts.py accounts --workers 1
    python -X utf8 research_lin_round126_accounts.py summary
    python -X utf8 research_lin_round126_audit.py 1
    python -X utf8 research_lin_round126_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round126.py"
"""


def picture(e):
    """The index in the twenty days after every record, one bar each."""
    x, most = e[e.claim == "record"], 15
    assert x.after_20.abs().max() < most
    bar = lambda v: f'<em class="{"more" if v > 0 else "less"}" style="left:{50 if v > 0 else 50 - 50 * abs(v) / most:.2f}%;width:{50 * abs(v) / most:.2f}%"></em>'
    rows = "".join(f'<div class="year" title="{r.day}：之後 20 個交易日 {signed(r.after_20)}%"><span>{str(r.day)[:10].replace("-", "/")}</span><i>{bar(r.after_20)}</i><b>{signed(r.after_20)}</b></div>' for r in x.itertuples())
    return ('<figure role="img" aria-label="每一次空單創一年新高之後，大盤二十個交易日的漲跌"><figcaption>每一次空單創一年新高之後，大盤 20 個交易日漲跌幾 %？</figcaption>'
            "<p>往右是漲，往左是跌。20 個交易日內重複的只算第一次。</p>" + rows + "</figure>")


def claim_rows(c):
    x = c.set_index("claim")
    chance = lambda k: x.down[k] if k in ("record", "warning") else x.up[k]
    return [[SAID[k], "後續較弱" if k == "record" and x.answer[k] == "說反了" else x.answer[k], f"{int(x.times[k])} 次", f"{signed(x['mean'][k], 2)}%", f"{signed(x.usual[k], 2)}%", f"{num(x.low[k])} 至 {num(x.high[k])} 點", f"{100 * chance(k):.1f}%"] for k in SAID]


def extra_rows(t):
    return [[SAID[r.claim], r.name, f"{int(r.times)} 次", f"{signed(r.mean, 2)}%", f"{signed(r.usual, 2)}%"] for r in t.itertuples(index=False)]


def account_rows(a):
    x = a[a.base == "now"].set_index(["who", "way", "segment"])
    return [[f"{WHO_NAME[who]}，{LABEL[way]}", *[f"{signed(x.cagr[who, way, p], 2)} 點" for p in SPANS], f"{signed(x.mdd[who, way, FULL], 2)} 點", f"{x.better[who, way, FULL]:.1f}%"] for who in WHO_NAME for way in w.WAYS if way != "now"]


def gate_rows(gates):
    x = gates.set_index(["rule", "who", "gate"])
    text = lambda g, v: f"{num(v)}%" if g in ("大多數數字都賺更多", "不是碰巧") else f"{signed(v, 2)} 點"
    cell = lambda k: f"{text(k[2], x.value[k])}（{'過' if x.passed[k] else '沒過'}）"
    return [*[[g, *[cell((r, who, g)) for r, who in COMBOS]] for g in w.GATES], ["通過項數", *[f"{int(gates[(gates.rule == r) & (gates.who == who)].passed.sum())}／6" for r, who in COMBOS]]]


def impact_rows(records):
    without_two = records[~records.day.isin(["2026-07-01", "2026-10-15"])]
    earlier = records[records.day < "2026-01-01"]
    return [[name, str(len(d)), pc(d.observed.mean(), 2), pc(d.usual.mean(), 2), signed(d.gap.mean(), 2)]
            for name, d in [("全部", records), ("扣除 2026 年 7 月 1 日與 10 月 15 日", without_two), ("不含 2026 年", earlier)]]


def headline_rows(a, g):
    matched = a.set_index(["way", "who", "base", "segment"])
    rows = []
    for rule, who in COMBOS:
        t = matched.loc[rule, who, "now", FULL]
        gates = g[(g.rule == rule) & (g.who == who)]
        rows.append([f"{WHO_NAME[who]}，{LABEL[rule]}", signed(t.cagr, 2), signed(t.mdd, 2),
                     f"{round(t.better * 5)}／500", signed(matched.loc[(rule, who, rule + "_random", FULL), "cagr"], 2),
                     f"{int(gates.passed.sum())}／6"])
    return rows


def length_rows(by, touched):
    z = by[(by.base == "now") & (by.segment == FULL)].set_index(["who", "way", "length"])
    at = touched[touched.account == FULL].set_index(["who", "length"])
    out = []
    for who in ("Q", "E2"):
        for n in w.LENGTHS:
            t = at.loc[who, n]
            out.append([f"{WHO_NAME[who]}，{n} 天", *[signed(z.cagr[who, rule, n], 2) for rule in w.RULES],
                        f"{t.fewer:.1f}／{t.evenings:.1f}", f"{t.more_sell_days:.1f}"])
    return out


def growth_rows(by_year):
    z = by_year.set_index(["who", "year"])
    return [[f"{WHO_NAME[who]}，{LABEL[rule]}", *[signed(z.loc[(who, year), rule], 2) for year in ("2025", "2026", "平均", "不含 2026")]]
            for rule, who in COMBOS]


def render(to=REPORT):
    claims, extra, each, records, fake, again = map(q.read, ("claims", "extra", "each_time", "record_details", "fake", "fake_again"))
    a, g, lengths, touched, annual, same, audit = map(q.read, ("against", "gates", "by_length", "touched", "by_year", "same_as_before", "audit"))
    assert len(audit) > 2000 and audit.same.all()
    assert same.runs.sum() == 6000 and (same[["cagr", "mdd", "entries"]] == 0).all().all()
    assert len(g) == 24 and len(a) == 72 and len(lengths) == 216
    passed = g.groupby(["rule", "who"]).passed.sum()
    record = claims.set_index("claim").loc["record"]
    assert len(records) == record.times == 20 and record.down < q.SURE and record.up_times == 11
    assert set(records.nsmallest(2, "observed").day) == {"2026-07-01", "2026-10-15"}
    assert each[each.claim == "covered"].after_20.isna().sum() == 1
    assert fake.right.max() > 4 and again[["right", "wrong"]].max().max() <= 4
    assert len(passed) == 4 and (passed == 2).all()
    comparison = a[(a.segment == FULL) & (a.base == "now") & a.who.isin(["E2", "Q"]) & a.way.isin(w.RULES)].set_index(["way", "who"])
    assert (comparison.cagr < 0).all() and (comparison.mdd > 0).all()
    growth = annual.set_index(["who", "year"])
    intro = f"""# 第一百二十六輪｜外資台指期淨空單創一年新高，該停買或清倉嗎？

2027 年 1 月 1 日 · 大盤事件 2011 年至 2026 年 12 月 24 日 · 帳戶回測 2012 年至 2026 年 12 月 18 日，已扣成本

**維持原來的季線規則。** 外資淨空單創高後，大盤短期偏弱。若據此停買並清倉，2017–26 年研究基準的年化報酬少 {num(-comparison.cagr["alarm", "Q"], 2)} 個百分點，正式策略少 {num(-comparison.cagr["alarm", "E2"], 2)} 個百分點。只停買也少賺。兩套策略的兩種做法都只通過六項中的兩項，分別是回檔控制在容許範圍內，以及勝過同年隨機換時間的對照。

{table(["2017–26 年，與原規則配對", "年化報酬差", "最大回檔改善", "報酬較高的設定", "相對換時間的年化差", "通過項數"], headline_rows(a, g))}

差距單位是百分點。每組先取 200 種買進順序的中位數，再比較同一組設定的兩種做法，最後取 500 組差距的中位數。回檔改善為正，表示跌幅較小。

## 一、20 次創高，11 次後來上漲

用台指期大台的外資未平倉空單減多單。當天淨空單為正，且比前 240 個交易日都高，就算創一年新高。部位收盤後才知道，所以從隔天開盤算到第 20 個交易日收盤。每次訊號後 20 個交易日內重複出現只計第一次。

這 20 次加權指數平均 {signed(record["mean"], 2)}%，中位數 {signed(record["median"], 2)}%，與同年、過去 5 天漲跌相近的交易日相比，平均少 {num(record.usual - record["mean"], 2)} 個百分點。隨機抽取對照日 10,000 次，有 {pc(100 * record.down)} 的平均報酬一樣低或更低，達到事前設定的 3% 門檻。這能檢查後續大盤強弱，無法判定外資建倉是為了避險或看空。

{table(["觀察範圍", "事件數", "20 日平均", "同年對照平均", "差距（百分點）"], impact_rows(records))}

2026 年 7 月 1 日和 10 月 15 日後的跌幅分別為 {pc(-records.observed.min(), 2)} 和 {pc(-records.observed.nsmallest(2).iloc[-1], 2)}。移除事件時也移除對應的對照組，其他事件的配對不變。這是看過結果後的敏感度檢查，不列入過關標準。

"""
    details = f"""## 二、另外兩個說法看不出穩定差異

{table(["強哥的說法", "20 日判定", "次數", "事件平均", "對照平均", "差距的模擬範圍", "隨機抽到的比例"], claim_rows(claims))}

- 高檔黑 K 指收盤低於開盤，且離 60 日盤中高點不超過 3%。淨空單連增 4 天，與同年過去 4 天漲跌相近的日子比。
- 大跌回補指跌至少 1%、收黑 K，淨部位改善幅度超過過去 240 天的第 90 百分位。與同年當天漲跌相近的日子比。共出現 23 次，最後一次在 2026 年 12 月 23 日，未滿 20 個交易日，因此只算 22 次。
- 漲跌相近指相差不超過 1 個百分點，不足 10 天就取最接近的 10 天。表中的範圍取實際平均減隨機對照平均的中間 95%。最後一欄前兩列算抽到同樣弱或更弱的比例，第三列算同樣強或更強的比例。
- 同時檢查三個說法，各用 3% 門檻。空單創高在 5 天與 60 天都未達門檻，20 天的差距需要新資料驗證。

### 其他期間與高檔黑 K 對照

{table(["說法", "比較方式", "事件數", "事件平均", "對照平均"], extra_rows(extra))}

## 三、把訊號放進帳戶

這一部分依照第一部分的結果另訂標準，兩部分使用重疊歷史。帳戶遇到每一次創高都重新起算，包含當天。10、20、40 個交易日分別分給 167、167、166 組設定。500 組都沿用第 62 輪的五種檢查日與買進順序。

- **停買並清倉**會暫停新買進，既有部位在下一個可交易的開盤賣出。**只停買**保留原有賣出條件。
- **換個時間**將一年內的創高日期整批移到同年其他交易日，超過年底從年初接回。這是用來檢查原來的日期有沒有額外價值的對照。

{table(["相對原規則", "年化差 2012–16", "年化差 2017–23", "年化差 2024–26", "年化差 2017–26", "回檔改善 2017–26", "勝出組占比 2017–26"], account_rows(a))}

### 拿掉 2026 年後，結果還在嗎？

{table(["相對原規則", "2025 年", "2026 年", "2012–26 年平均", "2012–25 年平均"], growth_rows(annual))}

這張表用每年對數成長率的差距，單位為百分點。每個年份權重相同。上表則用各組的年化報酬差中位數，兩者計算方式不同。

正式策略清倉在 2026 年多出 {num(growth.loc[("E2", "2026"), "alarm"], 2)} 個百分點，光是 2025 年就少了 {num(-growth.loc[("E2", "2025"), "alarm"], 2)} 個百分點。拿掉 2026 年後，兩套策略不論清倉或只停買，平均成長差都為負。

### 停買天數與實際影響

{table(["2017–26 年", "停買並清倉的年化差", "只停買的年化差", "被擋下／原可買進的晚數", "新增清倉訊號天數"], length_rows(lengths, touched))}

2017–26 年研究基準只停買 10 天的年化報酬雖然提高，正式策略在相同天數卻略低於原規則。晚數和天數都是整段期間每組的平均值。連續發出清倉訊號時，帳戶可能已經空手。各期間用不同設定，只作說明，沒有從中另選最佳天數。

## 四、六項標準與核對

{table(["事前標準", *[f"{WHO_NAME[who]}，{LABEL[rule]}" for rule, who in COMBOS]], gate_rows(g))}

- 500 組中至少 375 組年化報酬提高。三個分期的報酬差都要非負，最大回檔都不能加深超過 1 個百分點。分期比較列出最差的一段。
- 將 15 個年度的成長差逐年翻轉正負，32,768 種結果中至少和實際平均一樣高的比例須低於 5%。非電子股、換時間對照則都要在 2012–16 與 2017–26 兩段勝出，表內列出較差的一段。
- 原定的 1,000 次模擬中，大跌回補一項的單向誤判率 {pc(fake.right.max())} 超過檢查上限 4%。事後再做 5,000 次，最高 {pc(again[["right", "wrong"]].max().max(), 2)}%。兩次都保留，沒有更換過關門檻。
- 大台口數未按市場規模調整，未含小台、選擇權和海外期貨。指數報酬未含股息。正式策略的 AI 名單有事後挑選的影響。500 組共用同一段歷史。
- 本機加速版與原版 Python 在三組抽樣、五種做法的逐日資產和買進次數完全一致。現行規則的 6,000 筆結果與舊存檔相符。獨立程式從原始資料重算訊號，另抽 60 組帳戶條件重算，含表格及判定共 {len(audit):,} 項核對相符。下方指令使用原版 Python。

"""
    files = [("design.md", "事件設計"), ("design_accounts.md", "帳戶設計"), ("checks.csv", "資料核對"),
             ("claims.csv", "三個說法"), ("each_time.csv", "逐次事件"), ("record_details.csv", "創高日與配對"),
             ("extra.csv", "其他期間"), ("fake.csv", "初次模擬"), ("fake_again.csv", "追加模擬"),
             ("results.csv", "帳戶結果"), ("against.csv", "配對差距"), ("levels.csv", "帳戶中位數"),
             ("touched.csv", "影響天數"), ("by_length.csv", "分天數"), ("years.csv", "逐年成長"),
             ("by_year.csv", "逐年差距"), ("gates.csv", "六項標準"), ("same_as_before.csv", "前輪比對"), ("audit.csv", "獨立核對")]
    links = " · ".join(f"[{label}](lin_round126/{name})" for name, label in files)
    end = details + links + "\n\n## 重算方式\n\n" + COMMANDS
    to.with_suffix(".md").write_text(intro + end, encoding="utf8", newline="\n")
    body = MD.render(intro) + picture(each) + MD.render(end)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    style = STYLE + OLD + CSS + MORE + PAIRS + ".year{grid-template-columns:96px minmax(48px,1fr) 54px}"
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                       "<title>強哥研究 126｜外資台指期淨空單</title><style>" + style + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
