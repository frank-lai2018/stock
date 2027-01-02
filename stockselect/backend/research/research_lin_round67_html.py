"""Round 67. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import pandas as pd

import research_lin_round39_html as old
import research_lin_round67 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, signed
from research_lin_round64_html import THREE

REPORT = q.OUT.parent / "lin_round67_20261225"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
LOW, HIGH, TICKS = -12., 4., (-10, -5, 0)
WHO_NAME = dict(Q="研究基準", E2="正式策略", others="非電子股")
GATE_ORDER = ("大多數數字都賺更多", "三個時期都沒有少賺", "回檔沒有變深", "不是碰巧", "換一群股票也有用", "贏過乾脆不看大盤")
STATES = ("季線上", "季線下，年線往上", "季線下，年線往下")

COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十七、六十到六十三輪本機快取，以及 FinMind 的加權指數日線（TaiwanStockPrice，TAIEX）。

    python -X utf8 research_lin_round67.py index
    python -X utf8 research_lin_round67.py accounts --workers 4
    python -X utf8 research_lin_round67.py summary
    python -X utf8 research_lin_round67_audit.py
    python -X utf8 research_lin_round67_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round67.py"
"""


def picture(against):
    """Return and deepest fall of the three ways against today's rules, 2017-26."""
    at = lambda x: f"{100 * (x - LOW) / (HIGH - LOW):.1f}%"
    grid = "".join(f'<u{"" if x else " class=zero"} style="left:{at(x)}"></u>' for x in TICKS)
    x, out = against[(against.base == "now") & (against.segment == FULL)].set_index(["way", "who"]), []
    for col, title in (("cagr", "每年報酬"), ("mdd", "最大回檔")):
        for rule in q.RULES:
            marks, numbers, words = "", "", []
            for who, tag, short in (("Q", "", "基準"), ("E2", "other", "正式"), ("others", "third", "非電子")):
                v = float(x.loc[(rule, who), col])
                assert LOW < v < HIGH
                a, b = sorted((v, 0.))
                marks += f'<s class="{tag}" style="left:{at(a)};width:calc({at(b)} - {at(a)})"></s><em class="{tag}" style="left:{at(v)}"></em>'
                numbers += f"<span>{short} {signed(v)}</span>"
                words.append(f"{WHO_NAME[who]} {signed(v)} 點")
            out.append(f'<div class="row three" title="{title}，{q.WAYS[rule]}：{"；".join(words)}"><span>{title}<br>{q.WAYS[rule]}</span><i>{grid}{marks}</i><b>{numbers}</b></div>')
    axis = "".join(f'<small style="left:{at(x)}">{signed(x, 0) if x else 0}</small>' for x in TICKS)
    return ('<figure class="rows" role="img" aria-label="年線往上就照多頭做，和現行規則相比，每年報酬和最大回檔各差幾點"><figcaption>年線往上就照多頭做，和現行規則差幾點？</figcaption>'
            '<p>2017 到 2026 年，500 組數字的中間值。往左是比較差：每年少賺，或跌得更深。上藍是研究基準，中橘是正式策略，下綠是非電子股。</p>'
            + "".join(out) + f'<div class="row head"><span></span><i>{axis}</i><b></b></div></figure>')


def claim_rows(c):
    x = c.set_index(["claim", "era"])
    out = []
    for name, unit, words in (("rise", "%", "之後 60 天平均漲跌"), ("calm", "%", "之後 60 天跌超過一成的機會")):
        for era, title in (("全部", "1999–2026"), ("1999-2011", "1999–2011"), ("2012-2026", "2012–2026")):
            r = x.loc[(name, era)]
            out.append([f"{words}，{title}", f"{num(r.up)}{unit}", f"{num(r.down)}{unit}", r.answer if era == "全部" else "—"])
    return out


def account_rows(against):
    x, rows = against.set_index(["way", "base", "who", "segment"]), []
    for who in WHO_NAME:
        for rule in q.RULES:
            full = x.loc[(rule, "now", who, FULL)]
            rows.append([f"{WHO_NAME[who]}，{q.WAYS[rule]}", *[f"{signed(x.loc[(rule, 'now', who, p), 'cagr'])} 點" for p in SPANS], f"{signed(full.mdd)} 點", f"{full.better:.0f}%"])
    return rows


def level_rows(levels):
    x, rows = levels[levels.segment == FULL].set_index(["who", "way"]), []
    for way in ("now", "both", "both_blind"):
        rows.append([dict(now="現行：看季線", both="照多頭做：年線往上就不躲", both_blind="完全不看大盤")[way], *[f"{num(x.loc[(who, way), 'cagr'])}%，最多跌 {num(-x.loc[(who, way), 'mdd'])}%" for who in ("Q", "E2")]])
    return rows


def gate_rows(gates):
    x, rows = gates.set_index(["rule", "who", "gate"]).sort_index(), []
    combos = [(r, w) for r in q.RULES for w in ("Q", "E2")]
    for g in GATE_ORDER:
        text = (lambda v: f"{num(v)}%") if g in ("大多數數字都賺更多", "不是碰巧") else (lambda v: f"{signed(v)} 點")
        rows.append([g, *[f"{text(x.loc[(r, w, g), 'value'])}（{'過' if x.loc[(r, w, g), 'passed'] else '沒過'}）" for r, w in combos]])
    rows.append(["通過項數", *[f"{int(x.loc[(r, w)].passed.sum())}／6" for r, w in combos]])
    return rows


def state_rows(states):
    x, rows = states.set_index(["who", "state", "span"]), []
    for state in STATES:
        cells = [state]
        for who in ("Q", "others"):
            r = x.loc[(who, state, "全部")]
            cells += [f"{num(r.gain)}%", f"{r.win:.0f}%"]
        rows.append([*cells, f"{int(x.loc[('Q', state, '全部'), 'months'])}"])
    return rows


def worst_rows(e):
    """The times after which TAIEX lost at least a fifth within 120 days."""
    return [[str(r.day)[:10], f"{r.close:,.0f}", "還沒滿" if pd.isna(r.after_60) else f"{signed(r.after_60)}%", f"{signed(r.lowest)}%", "還沒轉下" if pd.isna(r.line_turned_after) else f"第 {int(r.line_turned_after)} 天"] for r in e[e.lowest <= -20].itertuples()]


def render(to=REPORT):
    claims, fake, same_i, e, now, states, gates, against, levels, lines, touched, years, same_b, audit = (q.read(n) for n in ("claims", "fake", "same_index", "episodes", "today", "states", "gates", "against", "levels", "by_line", "touched", "years", "same_as_before", "audit"))
    c, a, lv = claims.set_index(["claim", "era"]), against.set_index(["way", "base", "who", "segment"]), levels.set_index(["who", "way", "segment"])
    s, t, y, now = states.set_index(["who", "state", "span"]), touched.set_index(["who", "way", "account"]), years.set_index(["who", "year"]), now.iloc[0]
    done, early, late = e[e.after_60.notna()], e[(e.day < "2012") & e.after_60.notna()], e[(e.day >= "2012") & e.after_60.notna()]
    bad, passed = e[e.lowest <= -20], gates.groupby(["rule", "who"]).passed.sum()
    d = lambda way, who, p=FULL, col="cagr", base="now": a.loc[(way, base, who, p), col]
    line = lines[lines.segment == FULL].groupby(["rule", "who"])
    change = lambda who, year, way="both": y.loc[(who, year), way] - y.loc[(who, year), "now"]
    up = lambda x: int((x.after_60 > 0).sum())
    gain, loss = [change("Q", v) for v in (2013, 2017, 2023, 2024)], [change("Q", v) for v in (2018, 2020, 2025, 2026)]

    # every sentence below is checked here against the saved tables
    assert c.loc[("rise", "全部"), "answer"] == c.loc[("calm", "全部"), "answer"] == "看不出來" and c.loc[("rise", "全部"), "gap"] < 0 < c.loc[("calm", "全部"), "gap"]
    assert all(c.loc[("rise", x), "gap"] < 0 < c.loc[("calm", x), "gap"] for x in ("1999-2011", "2012-2026"))
    assert passed.max() == 3 and passed["both", "Q"] == passed["both", "E2"] == 1 and passed["hold", "E2"] == 3
    assert all(d("both", w, p) > 0 for w in WHO_NAME for p in ("2012-16", "2017-23")) and all(d("both", w, "2024-26") < -3 for w in WHO_NAME)
    assert all(d(r, w, "2024-26") < 0 for r in q.RULES for w in WHO_NAME) and all(d(r, w, p, "mdd") < 0 for r in ("both", "hold") for w in ("Q", "E2") for p in ("2012-16", FULL, "2024-26"))
    assert all(d("buy", w, p) < 0 for w in WHO_NAME for p in SPANS)
    assert abs(d("hold", "E2") - d("hold_blind", "E2")) < .1 and d("hold_blind", "E2", col="mdd") < d("hold", "E2", col="mdd") and d("both_blind", "E2") > d("both", "E2")
    assert line.mdd.max()["both"][["Q", "E2"]].max() < -4 and line.mdd.max()["hold"][["Q", "E2"]].max() < -1
    assert bool(now.rising) and now.close < now.season and now.close < now.annual and len(bad) == 8 and bad.day.iloc[-1] == "2026-10-22"
    assert s.loc[("Q", STATES[1], "全部"), "gain"] < s.loc[("Q", STATES[0], "全部"), "gain"] and s.loc[("others", STATES[1], "全部"), "gain"] < s.loc[("others", STATES[2], "全部"), "gain"] < s.loc[("others", STATES[0], "全部"), "gain"]
    assert min(gain) > 9 and max(loss) < -9
    assert fake.right.max() <= 6 and same_i.largest_gap_pct.max() == 0 and same_i.absent.sum() == 0 and same_b.gap.max() < 1e-6 and audit.same.all()

    r10, r44, r53, r62 = (next(q.OUT.parent.glob(f"lin_round{n}_2026*.md")).name for n in (10, 44, 53, 62))
    said = "https://www.youtube.com/watch?v={}&t={}s"
    start = f"""# 第六十七輪｜年線還往上，就還是多頭？跌破季線後看不出差別，照做回檔更深

2026 年 12 月 25 日 · 台灣加權指數 1999 年到 2026 年 12 月 24 日，股票 2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**強哥說年線還往上，大盤就還沒轉空。可是大盤跌破季線以後，年線往上還是往下，看不出哪一種比較安全。照這句話買賣，2017 到 2026 年兩套規則的最大回檔多 {num(-d("both", "E2", col="mdd"))} 到 {num(-d("both", "Q", col="mdd"))} 點，每年報酬卻差不多。大盤規則照舊看季線。**

- **看不出這句話準。** 大盤收在季線下的日子裡，年線往上的，之後 60 個交易日平均 {signed(c.loc[("rise", "全部"), "up"])}%；年線往下的，平均 {signed(c.loc[("rise", "全部"), "down"])}%。之後會再跌一成以上的機會是 {num(c.loc[("calm", "全部"), "up"], 0)}% 和 {num(c.loc[("calm", "全部"), "down"], 0)}%，差距小到可能只是碰巧。
- **放進帳戶，換來的是更深的回檔。** 年線往上就照買、不躲，研究基準每年少 {num(-d("both", "Q"))} 點、最大回檔多 {num(-d("both", "Q", col="mdd"))} 點；正式策略每年多 {num(d("both", "E2"))} 點、最大回檔多 {num(-d("both", "E2", col="mdd"))} 點。2024 到 2026 年兩套分別少賺 {num(-d("both", "Q", "2024-26"))} 和 {num(-d("both", "E2", "2024-26"))} 點。
- **現在就是他說的這種情況。** 12 月 24 日加權收 {now.close:,.0f} 點，在季線 {now.season:,.0f} 點和年線 {now.annual:,.0f} 點下面，但年線還在往上。從歷史看，年線往上不代表比較安全，所以兩套規則照舊不買。

"""
    first = f"""## 一、他說了什麼，怎麼測

- **原話的意思。** 不會畫線的人用年線就好，年線還往上，大盤就還沒轉空（[12 月 24 日]({said.format("c0VDMMmdL4Q", 530)})）。[12 月 2 日]({said.format("huHxIloi7RE", 1318)})和 [12 月 15 日]({said.format("zFIHwoGrQM8", 1078)})也說過，均線全部反轉向下才叫空頭。現行規則看的是季線：跌破季線就不買，加權和電子股平均都跌破就全部賣掉。
- **年線往上，其實是和一年前比。** 240 日平均比前一天高，等於今天的收盤比 240 天前高。大漲之後就算跌很深，只要還比一年前高，年線就還往上。
- **大盤部分。** 只看加權收在季線下的 {int(c.loc[("rise", "全部"), ["days_up", "days_down"]].sum()):,} 個交易日，因為站在季線上時兩邊說法沒有衝突。相鄰的日子很像，所以把年線的時間軸錯開來重算，看碰巧的機會多大。
- **帳戶部分。** 用[第六十二輪]({r62})的 500 組數字和五個星期幾。年線取 220、240、260 日，和 1、5、20 天前比，共九種，平均分給各組。另外拿「乾脆不看大盤」當對照，才知道有用的是年線，還是單純放寬。

## 二、這句話對大盤準不準？看不出來

{table(["大盤收在季線下的日子", "年線往上", "年線往下", "這句話"], claim_rows(claims))}

- **兩句都看不出來。** 碰巧得到一樣大差距的機會分別是 {100 * c.loc[("rise", "全部"), "p"]:.0f}% 和 {100 * c.loc[("calm", "全部"), "p"]:.0f}%，事前訂的標準是不到 5%。
- **剛跌破季線、年線還往上，1999 年以來有 {len(done)} 次已經過了 60 個交易日，其中 {up(done)} 次漲，平均 {signed(done.after_60.mean())}%。** 看起來不錯，可是 2012 年以後 {len(late)} 次裡有 {up(late)} 次漲，1999 到 2011 年 {len(early)} 次裡只有 {up(early)} 次漲。大空頭剛開始的時候，年線也都還往上。
- **下面 {len(bad)} 次，之後 120 個交易日內最多跌兩成以上：**

{table(["加權剛跌破季線、年線還往上", "當天收盤", "60 個交易日後", "120 個交易日內最低", "年線什麼時候轉下"], worst_rows(e))}

- **年線現在離轉下還很遠。** 照 12 月 24 日的數字，隔天要收在 {now.turns_below:,.0f} 點以下（再跌 {num(-now.room)}%），年線才會轉下。之後 60 個交易日，只要收盤都在 {now.old_top_60:,.0f} 點以上，年線就會一直往上。所以靠年線判斷轉空，通常要等跌完一大段。

## 三、放進 500 組帳戶：三種做法都沒過

{table(["和現行規則比，500 組的中間值", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔差，2017–26", "變好的組，2017–26"], account_rows(against))}

- **照多頭做：前面多賺，最近三年吐回去。** 2012 到 2023 年三群都多賺，2024 到 2026 年三群都少賺。研究基準在 2013、2017、2023、2024 年各多成長 {num(min(gain), 0)} 到 {num(max(gain), 0)} 點，2018、2020、2025、2026 年各少成長 {num(-max(loss), 0)} 到 {num(-min(loss), 0)} 點，很不穩定。
- **只放寬買：完全沒用。** 三群在三個時期都少賺。
- **只少賣：正式策略每年多 {num(d("hold", "E2"))} 點，但不是年線的功勞。** 乾脆不看大盤、從不全賣，也是每年多 {num(d("hold_blind", "E2"))} 點。這和[第四十四輪]({r44})一樣：正式策略的「大盤轉弱全賣」本來就是少賺一點、換回檔淺一點，[第五十三輪]({r53})已經決定留著。年線的好處只是回檔比完全不看大盤淺 {num(d("hold", "E2", col="mdd", base="hold_blind"))} 點。

{table(["每年報酬和最大回檔，2017–26 年", "研究基準", "正式策略"], level_rows(levels))}

{table(["事前標準", *[f"{WHO_NAME[w]}，{q.WAYS[r]}" for r in q.RULES for w in ("Q", "E2")]], gate_rows(gates))}

- **年線換九種算法都一樣。** 照多頭做的最大回檔，九種算法在兩套規則都至少多 {num(-line.mdd.max()["both"][["Q", "E2"]].max())} 點。年線不再換天數重測。
- **股票在哪種大盤狀態下比較會漲？** 同樣符合突破和營收成長，抱 40 個交易日：

{table(["當晚的大盤", "電子股平均漲幅", "電子股上漲比例", "非電子股平均漲幅", "非電子股上漲比例", "電子股分布在幾個月"], state_rows(states))}

- 季線上買最好，兩群都一樣。季線下的時候，年線往上在電子股比較好，在非電子股反而比較差，所以年線幫不上忙。

## 四、猜測和限制

- **猜對的。** 大盤兩句都看不出來；三種做法都過不了，照多頭做主要卡在回檔變深。**猜錯的。** 原本以為照多頭做會和乾脆不看大盤差不多，結果正式策略不看大盤每年多 {num(d("both_blind", "E2"))} 點，比看年線多，但最大回檔也多 {num(-d("both_blind", "E2", col="mdd"))} 點。
- **假世界檢查。** 在年線和報酬沒有關係的假世界裡，誤判成「說對了」的比例是 {num(fake.right.min())}% 到 {num(fake.right.max())}%，沒有超過事前訂的 6%。
- **限制。** 1999 到 2011 年只有大盤，沒有個股，所以帳戶沒有經過 2008 年那種空頭，遇到時會怎樣，這一輪沒有答案。加權指數不含股息。正式策略的 AI 名單是事後挑的。
- **以前的檢查。** [第十輪]({r10})和[大盤狀態那一輪](lin_regime_20261220.md)用舊資料看過年線方向，兩次都沒有採用，這次也一樣。
- **核對。** 新抓的加權指數和研究快取重疊的 {int(same_i.days.sum()):,} 天完全相同；現行規則重跑 {int(same_b.runs.sum())} 種情況，和第六十二、六十三輪存檔相同；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

"""
    links = """[事前設計](lin_round67/design.md) · [加權指數核對](lin_round67/same_index.csv) · [大盤兩句話](lin_round67/claims.csv) · [假世界](lin_round67/fake.csv) · [每一次跌破季線](lin_round67/episodes.csv) · [現在的位置](lin_round67/today.csv) · [大盤狀態和個股](lin_round67/states.csv) · [500 組數字](lin_round67/settings.csv) · [每組帳戶結果](lin_round67/results.csv) · [每年成長](lin_round67/years.csv) · [六項標準](lin_round67/gates.csv) · [帳戶差距](lin_round67/against.csv) · [各做法的報酬](lin_round67/levels.csv) · [按年線算法分](lin_round67/by_line.csv) · [改變了幾天](lin_round67/touched.csv) · [和前輪存檔核對](lin_round67/same_as_before.csv) · [獨立核對](lin_round67/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(against) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                       "<title>強哥研究 67｜年線還往上，就還是多頭？</title><style>" + STYLE + old.CSS + CSS + MORE + THREE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
