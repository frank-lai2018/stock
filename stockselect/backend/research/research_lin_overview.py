"""What 137 rounds have shown so far, on one page: which of his rules work, how to use them, what was tried in vain, and where the lists are in the system.
The page quotes the saved results of rounds 60 to 62; only the finished trades are counted here. No database writes, and nothing official changes.

    python -X utf8 research_lin_overview.py trades     # finished trades with today's numbers, about half a minute
    python -X utf8 research_lin_overview.py page"""
import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_round39_html as old
import research_lin_round61 as r61
import research_lin_round62 as r62
import research_lin_round69 as r69
import research_lin_round74 as r74
import research_lin_round75 as r75
import research_lin_round76 as r76
import research_lin_round77 as r77
import research_lin_round78 as r78
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num

WORDS = """.words td,.words th{text-align:left!important}.words td{white-space:normal;vertical-align:top}.words td:first-child{white-space:nowrap}
@media(max-width:600px){.words td:first-child{white-space:normal;min-width:5em}.words td{min-width:7em}}"""
r60 = r61.r60
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_overview"
REPORT = OUT.parent / "lin_overview_20261225"
FULL, N, WHO = r61.FULL, r61.N, dict(Q="研究基準", E2="正式策略")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- finished trades ----------

def finished(who, key):
    """Every trade that N accounts have finished with today's numbers, looking on Thursdays: one line per stock and purchase, with the number of accounts that made it."""
    m, log = r61.market(who, key, r61.NOW, "thu"), []
    r60.played(m, r61.NOW, N, log)
    sold, _, stock, day, ret = (np.concatenate([x[k] for x in log]) for k in range(5))
    t = pd.DataFrame(dict(day=day, stock=stock, sold=sold, ret=100 * ret))[sold < len(m.days)]
    t = t.groupby(["day", "stock"], as_index=False).agg(sold=("sold", "first"), ret=("ret", "first"), accounts=("ret", "size"))
    return pd.DataFrame(dict(who=who, segment=key, stock=np.asarray(m.ids)[t.stock], bought=m.days[t.day], sold=m.days[t.sold], held=t.sold - t.day, ret=t.ret, accounts=t.accounts))


def counted(t):
    """How many trades win, how much they bring, and how much of all gains the best tenth brings. A trade counts once for every account that made it."""
    ret, days = np.repeat(t.ret.to_numpy(), t.accounts), np.repeat(t.held.to_numpy(), t.accounts)
    best = np.sort(ret)[::-1][:len(ret) // 10]
    return dict(trades=len(ret) / N, win=100 * (ret > 0).mean(), gain=ret[ret > 0].mean(), loss=ret[ret <= 0].mean(), mean=ret.mean(), held=np.median(days), best=100 * best.sum() / ret[ret > 0].sum())


def trades():
    t = pd.concat([finished(who, key) for key in r61.LABEL for who in WHO], ignore_index=True)
    save(t, "signals")
    save(pd.DataFrame([dict(who=who, segment=key, **counted(g)) for (who, key), g in t.groupby(["who", "segment"], sort=False)]), "trades")


# ---------- the page ----------

def bars(rows, etf, fall):
    """What the accounts earned a year and how deep they fell, 0050 as a line. rows: name, return, deepest fall, whether it is only there to compare."""
    most, at = 34, lambda x: f"{100 * x / most:.1f}%"
    assert max(x for _, x, _, _ in rows) < most - 10
    out = [f'<span></span><i class="axis"><small style="left:{at(etf)}">0050 含息 {etf:.0f}%，最多跌 {-fall:.0f}%</small></i>']
    past = lambda x: f' style="margin-left:calc({at(etf - x)} + 8px)"' if 0 < etf - x < 5 else ""      # numbers that would hide the line stand behind it
    out += [f'<span>{name}</span><i{" class=plain" if plain else ""} title="{name}：每年大約 {x:.0f}%，最多跌 {-y:.0f}%"><u style="left:{at(etf)}"></u><b style="width:{at(x)}"></b><em{past(x)}>{x:.0f}%　最多跌 {-y:.0f}%</em></i>' for name, x, y, plain in rows]
    return ('<figure role="img" aria-label="照規則買和隨便買，每年大約各賺多少"><figcaption>2017 到 2026 年，每年大約賺多少？</figcaption>'
            f'<p>已扣成本。把我們訂的數字和星期幾各改一點，跑 500 組，取中間的那一組。直線是 0050 含息。</p><div class="earn">{"".join(out)}</div></figure>')


def words(header, rows):
    """A table of sentences: every column starts at the left."""
    return table(header, rows).replace("---:", "---")


def report(n):
    """File name of the report of a round."""
    return next(OUT.parent.glob(f"lin_round{n}_20??????.md")).name


def rounds(*numbers):
    return "、".join(f"[{n}]({report(n)})" for n in numbers)


def followup():
    def source(n, name="summary"):
        return pd.read_csv(OUT.parent / f"lin_round{n}" / (name + ".csv"), encoding="utf-8-sig")
    rows = []
    for n,label in [(79,"直播題材升溫"),(80,"主力合計（無法辨認分點）"),(81,"主動式 ETF 新增持股"),
                    (82,"同題材落後股"),(84,"美股題材隔夜漲 2%"),(85,"大戶增加、零股戶減少")]:
        x = source(n).set_index("group")
        a,b = x.loc["全部"],x.loc["從沒標過"]
        assert (a.total,a.before,b.total,b.before)==(102,48,33,5)
        rows.append([rounds(n),label,str(int(a.paired)),str(int(a.after)),str(int(b.after))])
    table = words(["輪次","加分條件","能配對","全部命中","新股命中"],rows)
    times = source(83,"clock").clock.dropna()
    added = source(86).set_index("group").loc["加碼"]
    ai = source(87).query("segment=='2017-26'").set_index("model")
    prev,now = ai.loc["十月名單"],ai.loc["十二月名單"]
    card = source(88).iloc[0]
    return f"""## 六、第 79 至 88 輪

**六個加分條件都沒有提高從沒標過的股票命中數。** 原榜每天 20 檔，102 筆中命中 48 筆，其中從未標過的 33 筆中命中 5 筆。下表各自只加一個條件。能配對是指有資料和同日對照的筆數，兩欄命中數則一律保留全部樣本。

{table}

分點明細只有 5 天，沒有一筆買進具備事前連續三天明細。美股訊號到當天早上才知道。前瞻三榜照舊，不把歷史調整回填。

- **時段與加碼。** [第 83 輪]({report(83)})有時間的 {len(times)} 筆中，{times.between("09:00","09:29").sum()} 筆在開盤後半小時內。[第 86 輪]({report(86)})明標加碼的 {int(added.n)} 筆，{round(added.n*added.recent)} 筆近 20 場標過。兩者都缺完整交易紀錄。
- **AI 名單換版。** [第 87 輪]({report(87)})用同樣固定參數回測 2017–26 年，200 檔舊版年化 {prev.cagr:.1f}%，143 檔新版 {now.cagr:.1f}%，最大回檔由 {prev.mdd:.1f}% 變為 {now.mdd:.1f}%。沒有更早的逐年名單，兩版都含事後選股偏差。前面引用的歷史成績沿用當時版本。
- **圖卡日報。** [第 88 輪]({report(88)})的通知快照沒有配置入選。另以週四訊號模擬，共 {int(card.closed):,} 筆結算，其中 {int(card.paired):,} 筆可配對，圖卡平均 {card.paired_mean:+.2%}，同日進場持有 0050 六十日平均 {card.benchmark:+.2%}。這是單筆模擬，無法代表帳戶年化績效。"""


def latest():
    """Rounds 89 to 98, all on the same 102 purchases and the same list of 20."""
    def source(n, name="summary"):
        return pd.read_csv(OUT.parent / f"lin_round{n}" / (name + ".csv"), encoding="utf-8-sig")
    rows = []
    for n,label in [(91,"改看近五晚最佳名次"),(92,"公開買進後五晚"),(93,"沉寂二十場後再被標"),(94,"月營收年增轉正"),
                    (95,"隔二十天才再突破"),(96,"大漲後縮量回到月線")]:
        x = source(n).set_index("group")
        a,b = x.loc["全部"],x.loc["從沒標過"]
        assert (a.total,a.before,b.total,b.before)==(102,48,33,5)
        rows.append([rounds(n),label,str(int(a.after)),str(int(b.after))])
    limit = source(89).set_index("group").loc["從沒標過"]
    seats = source(90,"precision").query("group=='全部'").set_index("entry").hits
    near = source(96,"signals").set_index("condition")
    assert near.orders["月線附近站穩"]==0 and not source(97,"selection").passed.any()
    q = source(97,"quarters")
    late = q.tail(2)
    draw = source(98).set_index("source").passed
    power = source(98,"power").set_index("true").needed
    return f"""## 七、第 89 至 98 輪

**六種調整都沒有讓整體命中變多。最大的缺口是他第一次買的新面孔。** 十輪用同一份原榜和同樣 102 筆買進，原榜命中 48 筆，從沒標過的命中 5 筆。

{words(["輪次","調整方法","全部命中","新股命中"],rows)}

- **新面孔排得太後面。** 就算只替正確答案加 0.5 分，從沒標過的最多也只能命中 {int(limit.half)}／{int(limit.total)} 筆（[第 89 輪]({report(89)})）。
- **不能只看新進榜的股票。** 這樣會漏掉原榜命中的 {seats["留榜"]}／{seats.sum()} 筆（[第 90 輪]({report(90)})）。
- **他買進前一晚，沒有一筆在月線附近站穩。** 近五日大漲過的有 {near.orders["近五日大漲"]}／102 筆，候選股平常只有 {near.share["近五日大漲"]:.0%}（[第 96 輪]({report(96)})）。
- **最近兩季他大多回頭買標過的股票。** 從沒標過的只有 {late.new.sum()}／{late.buys.sum()} 筆。原榜命中率變高，有一部分是題目變簡單（[第 97 輪]({report(97)})）。

## 八、下一次驗收

七條規則維持不變。新公開買進去重、事前有榜滿 20 筆時複驗，條件不改。研究基準需追蹤滿一年，且兩種停利皆出場至少 50 筆才評估。

**20 筆只能當第一次檢查。** 名單準度不變時，過關機會可以是 {draw["五季全部"]:.0%}，也可以是 {draw["只用後兩季"]:.0%}，看他買的是不是標過的股票。要分得出命中率從 47% 進步到 60%，大約要 {power[.6]:.0f} 筆（[第 98 輪]({report(98)})）。"""


def page(to=REPORT):
    v, a, w, less, one, way, t = r62.read("verdict"), r62.read("answers"), r62.read("whole"), r62.read("short"), r60.read("alone"), r61.read("by_way"), read("trades")
    etf, v, answer = r60.benchmark(), v.set_index(["who", "key"]), a.set_index("key").answer
    w, less, way, t = w.set_index(["who", "segment"]), less.set_index(["who", "segment"]), way[way.segment == FULL].set_index(["who", "way"]), t[t.segment == FULL].set_index("who")
    now = one[(one.number == "now") & (one.segment == FULL)].set_index("rule").cagr
    gain, fall = v.gain["electronics"], v[f"fall_{FULL}"]["electronics"]
    # what the sentences below say
    assert answer.to_dict() == dict(breakout="怎麼換都有用", revenue="怎麼換都有用", order="怎麼換都有用", trail="只在非電子股有用", pattern="看不出來", above="看不出來", weak="看不出來")
    assert 0 < gain["pattern"] < 1 and min(fall["above"], fall["weak"], fall["trail"]) > 2 and max(gain["above"], gain["weak"]) < 0
    assert abs(way.cagr["Q", "week"] - w["all"]["electronics", FULL]) < .5 and 21 < way.cagr["Q", "week"] < 22.5 and way.cagr["E2", "week"] < etf.cagr[FULL] - 1.5
    assert 50 < w.ahead["electronics", FULL] < 56 and w.ahead["electronics", "2024-26"] < 35 and w.ahead["others", FULL] < 1 and less.change["electronics", FULL] < -1 and less.deeper["electronics", FULL] < -4
    assert all(45 < t.win[k] < 48 and 25 < t.gain[k] < 26.5 and -9.6 < t.loss[k] < -9 and 65 < t.best[k] < 69 for k in WHO)
    money = [("隨便買電子股", w.none["electronics", FULL], w.none_mdd["electronics", FULL], True), ("研究基準", way.cagr["Q", "week"], way.mdd["Q", "week"], False), ("正式策略", way.cagr["E2", "week"], way.mdd["E2", "week"], False),
             ("同一套規則，換成非電子股", w["all"]["others", FULL], w.all_mdd["others", FULL], True)]
    caught, lost = r74.read("found").query("kind == 'slip'").set_index(["part", "way"]).top20, r76.read("bought").set_index(["quarter", "way"]).d20["2026Q4", "evening"]
    new = r75.read("screened_summary").set_index("group").loc["從沒標過"]
    e77, told = r77.read("evenings"), r77.read("heard")
    more = r69.read("against").set_index(["way", "base", "who", "segment"]).cagr
    more = {k: more[("no_orders", "now", *k)] for k in ((w, p) for w in ("Q", "E2") for p in ("2017-23", FULL))}
    assert set(r69.read("answers").answer) == {"看不出來"} and r69.read("gates").groupby("who").passed.sum().to_dict() == dict(Q=4, E2=3) and all(abs(more[w, "2017-23"]) < .05 for w in ("Q", "E2"))
    said78 = r78.read("summary").set_index("group").loc["全部"]
    assert r78.read("verdict").passed.tolist() == [True, False, False]
    assert told.passed.tolist() == [True, False] and not r77.read("judged").passed.any()
    morning = r76.read("found").query("part == '全部'").set_index("way").top20
    assert not r76.read("verdict").passed.any() and round((morning["learned"] - morning["evening"]) * 1.02) == 2
    assert new.seen20 == 1 and not r75.read("verdict").passed.any()
    assert caught["買進前標過", "no_chips"] > 70 and 45 < caught["更早以前標過", "no_chips"] < 50 and caught["從沒標過", "no_chips"] < 16 and lost < -15
    s111 = pd.read_csv(OUT.parent / "lin_round111/summary.csv", encoding="utf-8-sig").set_index("group")
    s119 = pd.read_csv(OUT.parent / "lin_round119/summary.csv", encoding="utf-8-sig").set_index("key")
    s120 = pd.read_csv(OUT.parent / "lin_round120/selection.csv", encoding="utf-8-sig").set_index("method")
    q120 = pd.read_csv(OUT.parent / "lin_round120/quarters.csv", encoding="utf-8-sig").set_index("quarter")
    assert (int(s111.loc["全部", "near"]), int(s111.loc["全部", "deep"]), int(s111.loc["全部", "boosted"])) == (2, 30, 67)
    assert (int(s119.loc["fixed1", "hits"]), int(s119.loc["fixed5", "hits"]), int(s119.loc["orig_matched", "hits"])) == (49, 58, 66)
    assert int(s120.loc["112 雙組轉強合併", "total"]) == 53 and int(s120.loc["112 雙組轉強合併", "late"]) == 24
    assert q120["vs_fixed"].to_dict() == {"2025Q4": 2, "2026Q1": 0, "2026Q2": 1, "2026Q3": 0, "2026Q4": 0}
    s121 = pd.read_csv(OUT.parent / "lin_round121/levels.csv", encoding="utf-8-sig").query("segment == @FULL").set_index(["way", "who"])
    more121 = pd.read_csv(OUT.parent / "lin_round121/against.csv", encoding="utf-8-sig").query("segment == @FULL and base == 'now'").set_index(["way", "who"]).cagr
    more121 = {k: more121["always", k] for k in WHO}
    assert all(-31 < s121.mdd["now", k] < -28.5 and -42 < s121.mdd["always", k] < -41 and s121.cagr["rules", k] < s121.cagr["now", k] - 2 for k in WHO)
    m123 = pd.read_csv(OUT.parent / "lin_round123/against.csv", encoding="utf-8-sig").query("segment == @FULL and base == 'now' and way in ('skip', 'again')")
    assert (m123.cagr < 0).all() and len(m123) == 6
    m124 = pd.read_csv(OUT.parent / "lin_round124/against.csv", encoding="utf-8-sig").query("segment == @FULL and base == 'now' and way == 'fair'").set_index("who").cagr
    assert (m124 < -3).all() and len(m124) == 3
    m125 = pd.read_csv(OUT.parent / "lin_round125/against.csv", encoding="utf-8-sig").query("segment == @FULL and base == 'now' and way == 'cap'").set_index("who")
    assert m125.loc["Q", "gain"] < 0 < m125.loc["E2", "gain"] and (m125.better < 75).all()
    m126 = pd.read_csv(OUT.parent / "lin_round126/against.csv", encoding="utf-8-sig").query("segment == @FULL and base == 'now' and way in ('alarm', 'pause') and who in ('Q', 'E2')").set_index(["way", "who"])
    assert len(m126) == 4 and (m126.cagr < 0).all()
    s122 = pd.read_csv(OUT.parent / "lin_round122/levels.csv", encoding="utf-8-sig").query("segment == @FULL").set_index(["way", "who"])
    g122 = pd.read_csv(OUT.parent / "lin_round122/gates.csv", encoding="utf-8-sig").groupby(["way", "who"]).passed.agg(["sum", "size"])
    assert {k: tuple(map(int, v)) for k, v in zip(g122.index, g122.to_numpy())} == {("both", "E2"): (1, 4), ("both", "Q"): (1, 4), ("five", "E2"): (5, 6), ("five", "Q"): (6, 6), ("half", "E2"): (6, 6), ("half", "Q"): (5, 6)}
    start = """# 強哥選股邏輯總整理｜條件有用，照他喊的買沒有用

2026 年 12 月 25 日，2027 年 1 月 2 日更新 · 137 輪研究、297 場直播 · 回測 2012 到 2026 年，已扣成本 · 不是投資建議

**強哥教的選股條件有用，照他喊的股票買沒有用。這套規則比隨便買好很多，但還不能說贏 0050。**

"""
    numbers = table(["2017–26 年，500 組數字的中間值", "每年報酬", "最大回檔"], [[name, f"{x:.0f}%", f"−{-y:.0f}%"] for name, x, y, _ in money] + [["0050 含息", f"{etf.cagr[FULL]:.0f}%", f"−{-etf.mdd[FULL]:.0f}%"]]) + "\n\n"
    first = f"""用原回測的固定參數與當時名單，研究基準是每年 {now["Q"]:.0f}%，正式策略是 {now["E2"]:.0f}%。但停損幾成、看幾週都是我們訂的，研究基準那組又剛好特別順，所以不拿來當期待。

## 一、每週怎麼做

每週四收盤後看一次，隔天開盤買。每檔一成資金，最多十檔，一次買足。

{words(["步驟", "規則", "有多可靠"], [
    ["1. 看大盤", "加權在季線（60 日線）上才買", f"看不出多賺；最大回檔淺 {num(fall['above'])} 點"],
    ["2. 突破", "收盤高過前 12 週最高價，當週收紅", f"**怎麼換都有用**，每年多 {num(gain['breakout'])} 點"],
    ["3. 營收成長", "最近一個月比去年同月多，近三個月合計多 20% 以上", f"**怎麼換都有用**，每年多 {num(gain['revenue'])} 點"],
    ["4. 型態強", "四項至少兩項：當週帶量長紅、上漲日量比下跌日大、突破前五天沒破低也沒大黑 K、大盤跌時比大盤強", f"看不出來，每年只多 {num(gain['pattern'])} 點"],
    ["5. 先買誰", "外資連買三天又營收創兩年新高的最先，其次是外資連買三天的", f"**怎麼換都有用**，每年多 {num(gain['order'])} 點"],
    ["6. 續抱", "跌 20% 停損；收盤比買進後最高的收盤價低 15%，隔天賣", f"最大回檔淺 {num(fall['trail'])} 點；多賺只在非電子股過關"],
    ["7. 全部賣", "加權和電子股平均都跌破季線，隔天全賣", f"看不出多賺；最大回檔淺 {num(fall['weak'])} 點"]])}

「每年多幾點」是電子股 2012 到 2026 年、500 組數字的平均；最大回檔看 2017 到 2026 年。

- **適用範圍。** 20 日平均成交金額 2,000 萬以上的電子股，收盤要在 50 日線上。
- **七條要一起用。** 拿掉第 4 和第 7 條，每年少 {num(-less.change["electronics", FULL])} 點，最大回檔深 {num(-less.deeper["electronics", FULL])} 點。
- **照做的感覺。** 十筆大約贏四到五筆；賺的平均 {t.gain["Q"]:.0f}%，賠的平均 {-t.loss["Q"]:.0f}%。約三分之二的獲利來自最好的一成交易，所以不能挑著買，也不能小賺就跑。
- **想少跌一點，可以分開放。** 正式策略撥一半的錢長抱 0050、一半照規則，每年第一個交易日調回各半：2017 到 2026 年每年 {s122.cagr["now", "E2"]:.0f}% 變 {s122.cagr["half", "E2"]:.0f}%，最大回檔 {-s122.mdd["now", "E2"]:.0f}% 變 {-s122.mdd["half", "E2"]:.0f}%，事前標準全過。研究基準這樣做，報酬不變，回檔 {-s122.mdd["now", "Q"]:.0f}% 變 {-s122.mdd["half", "Q"]:.0f}%，差一項沒過（[第一百二十二輪]({report(122)})）。這段歷史看過很多次，不是新的獨立證據。

## 二、兩套名單，系統裡都看得到

{words(["", "研究基準", "正式策略"], [["買什麼", "所有電子股", "原回測 200 檔 AI 名單，12 月 26 日版 143 檔"], ["第 4 條", "型態四項至少兩項", "不看型態"], ["第 5 條", "外資連買、營收創高的先買", "AI 核心股先買"], ["狀態", "觀察中", "模擬追蹤"], ["第一份事前登錄的名單", "12 月 24 日", "12 月 24 日"]])}

- **看名單。** 網頁「選股與型態 → 強哥雙策略」，或每週四晚上的 LINE。兩邊都會寫大盤現在能不能買。
- **舊的圖卡版 LINE 日報照舊。** 這是另一套規則。[第八十八輪]({report(88)})分開檢查日報與週四模擬，通知快照沒有配置入選的紀錄。
- **該賣時會提醒。** 交易帳上的股票每晚檢查第 6、7 條，有新的該賣，當晚發 LINE，隔天開盤賣。買進和賣出都要記到交易帳。

## 三、測過沒用的

{words(["做法", "結果", "第幾輪"], [
    ["等拉回再買、分批買", "沒有比突破隔天一次買足好", rounds(36, 37)],
    ["弱市撿底部股", "加進正式策略的七種方式都沒過", rounds(34)],
    ["照他的標題或扣訊單買", "觀眾照著買沒有贏", rounds(38, 49)],
    ["買成交最大、漲最多的熱門股", "他自己就這樣挑；照著買 13 年輸 0050", rounds(39, 51)],
    ["盤整越久衝得越兇", "相反", rounds(56)],
    ["加看毛利率", "放進帳戶沒有多賺", rounds(58)],
    ["跌破買進價就賣", "賺得更少", rounds(51)],
    ["大盤跌破頸線才跑、只賣弱的", "沒過關，照舊看季線全賣", rounds(45, 46, 47)],
    ["標題突然不標就賣", "會賠", rounds(50)],
    ["融資暴增不買、融資增加不漲就賣", "暴增沒有必殺；兩條放進帳戶都少賺", rounds(63)],
    ["賺上來先賣一半、或把停利放寬", "先賣一半砍掉大飆股；放寬停利回檔變深且非電子股少賺", rounds(64)],
    ["虧損股就算突破也不買", "反而漏掉營收剛轉強的轉機股，兩套都少賺", rounds(65)],
    ["只買高價股、不碰低價銅板股", "均量門檻已篩掉冷門股；再剔除低價股兩套都少賺", rounds(66)],
    ["年線還往上，大盤跌破季線也照買、不躲", "每年報酬差不多，最大回檔多 6 到 11 點；照舊看季線", rounds(67)],
    ["只買外資和投信持股多的", "持股多的沒有漲比較多；剔除法人沒什麼持有的，兩套都少賺", rounds(68)],
        ["只買合約負債（訂單預收款）比去年增加的", f"每年多 {num(more['E2', FULL], 0)} 到 {num(more['Q', FULL], 0)} 點，但好處全在 2024 年以後，分不出是不是碰巧；沒有全過，先不改", rounds(69)],
    ["農曆年前不看大盤，照買不躲", "大盤從 11 月到年前確實比較會漲；放進帳戶每年約多 1 點，但換成非電子股那一關差一點沒過，先不改", rounds(70)],
    ["大盤留長下影線（地樁線）就當止跌、破例買", "之後沒有漲比較多，地板也沒有比較硬；放進帳戶兩套都少賺", rounds(71)],
    ["照大盤 K 線進出：一紅吃三黑、三級跳、兩黑夾一紅等八種", "他列的多半是喊對的幾次；27 年每一次都算，沒有一種看得出準", rounds(73)],
    ["外資賣到瘋就是底部、外資轉買就止跌，照著進場", "之後大盤沒有漲比較多；放進帳戶兩套都少賺，最大回檔更深", rounds(72)],
    ["沒買股票的錢拿去買 0050", f"每年多賺 {num(more121['Q'], 0)} 到 {num(more121['E2'], 0)} 點，但最大回檔從三成變成四成；照大盤規則進出 0050 反而少賺，不改", rounds(121)],
    ["研究基準和正式策略各放一半的錢", "兩套買的股票太像，分開沒有比較穩", rounds(122)],
    ["避開處置中的股票，或等處置股關完出來再買", "關完出來的頭一個星期電子股反而比較弱；兩種做法放進帳戶兩套都少賺，照舊不管有沒有在處置", rounds(123)],
    ["不買本益比高的突破股", f"本益比不高的沒有比較會漲；放進帳戶每年少賺 {num(-m124['Q'], 0)} 到 {num(-m124['E2'], 0)} 點，他自己買的也多半不便宜", rounds(124)],
    ["同產業最多持有 2 或 3 檔", f"2017–26 年最大回檔減輕 {num(m125.shallower['Q'])} 到 {num(m125.shallower['E2'])} 個百分點。調到相同回檔後，研究基準和正式策略分別只有 {num(m125.better['Q'])}%、{num(m125.better['E2'], 0)}% 的設定勝出，維持不限產業", rounds(125)],
    ["外資台指期淨空單創一年新高就停買或清倉", f"2017–26 年停買並清倉，研究基準年化少 {num(-m126.cagr['alarm', 'Q'], 2)} 個百分點，正式策略少 {num(-m126.cagr['alarm', 'E2'], 2)} 個百分點。只停買也少賺，維持季線規則", rounds(126)],
    ["能否只看 K 棒重畫強哥的頸線", "35 張底部壓力圖中，最近前高中 8 張，跨峰混合及日週月共識各中 9 張。選最突出且未失效的波峰只中 5 張，期限規則排掉 8 張圖的全部合適前高。公開後只有 3 張出現新突破，其中 2 張重現標價。先封存再看的 12 月 31 日直播，3 張中 1 張。改挑最近還擋住過、擋過最多次的前高，35 張中 11 張，只比原方法多 2 張，等新直播驗證。支撐線 28 張，事先選的畫法只中 1 張；直接取最近拉回的最低價中 8 張，也要再驗證", rounds(127, 128, 129, 130, 131, 132, 133, 134, 135, 136, 137) + " · [遮價練習](lin_round128/practice.html) · [書單](lin_neck_reading_20270101.md)"]])}

## 四、想提早找到他會買的股票

會員多半先買、漲停、當晚才公布，所以只有前一晚的名單有用。[第七十四輪]({report(74)})每晚列 20 檔，拿他實際的扣訊單來考：

{words(["他買的股票", "前一晚抓到"], [
    ["全部", f"{caught['全部', 'no_chips']:.0f}%（亂猜 2%）"],
    ["近 20 場標過的", f"{caught['買進前標過', 'no_chips']:.0f}%；只列他標最多次的 20 檔，有 {caught['買進前標過', 'pocket']:.0f}%"],
    ["更早以前標過的", f"{caught['更早以前標過', 'no_chips']:.0f}%"],
    ["從沒標過的", f"{caught['從沒標過', 'no_chips']:.0f}%"]])}

這是目前固定下來的做法，是看完結果才選的，所以要等 12 月 25 日以後的新單子滿 20 筆再考一次。

- **節目畫面不會先露出新股票。** 從沒標過的 {int(new.purchases)} 筆買進，只有 {int(new.seen20)} 筆在之前 20 場的投影片上出現過（[第七十五輪]({report(75)})）。
- **嘴巴也沒有先講。** 買進前 5 場的語音，{said78.before:.0f}% 聽得到股名，和那些股票平常的 {said78.usual:.0f}% 差不多（[第七十八輪]({report(78)})）。
- **早上看開盤價，也只多抓到兩筆。** 加上開盤價從 {morning['evening']:.0f}% 變 {morning['learned']:.0f}%，分不出是不是碰巧（[第七十六輪]({report(76)})）。
- **像他不等於會賺。** 這份名單只回答「他可能買什麼」；最近一季照著開盤買、抱 20 天，平均賠 {-lost:.0f}%。要不要買，還是看第一節的規則。
- **出場不要等他暗示。** {len(e77)} 場直播全部轉成文字來查，會員賣出那晚，「調節、獲利出」這類話只多一點；這類話特別多的晚上之後，股票和大盤都沒有比較弱（[第七十七輪]({report(77)})）。標題不標了，也不能當成他賣了。

## 五、使用前要知道

- **沒有把握贏 0050。** 換 500 組數字，2017 到 2026 年只有 {w.ahead["electronics", FULL]:.0f}% 的組贏過它；2024 年以後只有 {w.ahead["electronics", "2024-26"]:.0f}%。
- **好處有一大塊來自電子股。** 同一套規則換成非電子股，每年只剩大約 {w["all"]["others", FULL]:.0f}%。
- **正式策略的 {way.cagr["E2", "week"]:.0f}% 可能還偏高。** AI 名單是事後挑的。
- **真正的驗證才剛開始。** 規則是從同一段歷史挑出來的，要等每晚的紀錄滿一年、至少 50 筆出場，才能下結論。
- **2026 年 12 月 24 日的追蹤紀錄**顯示加權收在季線下，當時照規則不買。

{followup()}

{latest()}

## 九、第 99 至 103 輪

**維持原榜。** 每晚同樣只列 20 檔，把名額留給不同類型的股票，有一種分配多中兩筆，兩筆都在 2026 年 7 月。五季資料已反覆研究，還需要新的公開買進來核對。

|檢查方法|命中／102 筆|結果|
|---|---|---|
|第 74 輪逐月原榜|48|比較基準|
|[較早標過的股票重新轉強]({report(100)})|46|較早標過的多中 6 筆，其他少 8 筆|
|[先前公開買進後 20 日上漲]({report(101)})|46|只能觀察股價，無法認定實際獲利|
|[同業至少兩檔先漲一成]({report(102)})|43|多中 3 筆，掉出 8 筆|
|[近期、較早、未標各留 12、4、4 席]({report(103)})|50|後兩季多中南電與聯電，差額仍可能是零|

[第 99 輪]({report(99)}) 把標題拆開看。45 筆在最近 20 場標過，24 筆上一次標題之後已隔至少 20 場，其餘 33 筆從沒標過。較早標過這一組，上次標題後隔了 63 場才買進（中位數）。其中 24 筆前一晚近 5 日報酬全為正，但只靠這個特徵難以排除其他也在上漲的候選股。

## 十、第 104 至 110 輪

**12＋4＋4 已加入觀察名單，保留固定配額。** 三組依序是近 20 場標過、更早標過、從沒標過。到「強哥雙策略」的「12＋4＋4 觀察」可查詢及匯出。在下方預測對帳看兩榜同時封存後的共同樣本。試算不計分。

[第 104 輪]({report(104)}) 核對 298 晚，觀察榜平均每晚換掉原榜 4.11 檔。兩榜共同抓到 45 筆，只有觀察榜抓到 5 筆，只有原榜抓到 3 筆。去掉 2026 年 7 月，兩榜就打平。

|每晚同為 20 檔|前三季 69 筆|後兩季 33 筆|全期 102 筆|
|---|---|---|---|
|研究原排名|26|22|48|
|固定 12＋4＋4|26|24|50|
|[105，近期再標加分]({report(105)})|25|25|50|
|[106，較早標過且價量與外資轉強]({report(106)})|28|24|52|
|[107，從沒標過且領先同業]({report(107)})|27|24|51|
|[108，連續留榜]({report(108)})|25|21|46|
|[109，依最近公開的買進調整名額]({report(109)})|24|24|48|

[第 110 輪跨期檢查]({report(110)}) 只看前三季會選第 106 輪。多抓到的高力與康舒都在前三季，後兩季與固定配額命中同樣的 24 筆。每檔只取後兩季第一次，兩者也都抓到 16／23 檔。目前沒有足夠證據再改排序。

## 十一、第 111 至 120 輪

**維持固定 12＋4＋4 觀察，不改排序與正式通知。** [第 111 輪]({report(111)}) 檢查漏掉的 52 筆：只有 {int(s111.loc['全部', 'near'])} 筆離組內門檻差一兩名，{int(s111.loc['全部', 'deep'])} 筆差超過十名（從沒標過漏掉的 29 筆有 {int(s111.loc['從沒標過', 'deep'])} 筆差逾十名）；就算事前知道答案、只替那一檔加 0.5 分，最多也只能抓到 {int(s111.loc['全部', 'boosted'])}／102 筆。

|每晚同為 20 檔|前三季 69 筆|後兩季 33 筆|全期 102 筆|
|---|---|---|---|
|研究原排名|26|22|48|
|固定 12＋4＋4|26|24|50|
|[112，較早轉強與未標領先同業合併]({report(112)})|29|24|53|
|[113，最後一場標題末兩檔加分]({report(113)})|25|24|49|
|[114，常見股月漲週回檔]({report(114)})|26|24|50|
|[115，曾連續熱標的老股轉強]({report(115)})|27|24|51|
|[116，未標組四項百分位取四席]({report(116)})|24|24|48|
|[117，未標組原分與四項百分位各半]({report(117)})|25|24|49|
|[118，保底 8＋3＋3、留 6 席跨組競爭]({report(118)})|24|23|47|

- **拉長成五晚聯集主要是名單變長的效果。** [第 119 輪]({report(119)}) 在完整五晚的 294 個訊號晚（101 筆買進）比較，固定 12＋4＋4 五晚聯集命中由 {int(s119.loc['fixed1', 'hits'])} 筆升到 {int(s119.loc['fixed5', 'hits'])} 筆，但每晚平均要看 {s119.loc['fixed5', 'mean_stocks']:.2f} 檔，每萬觀察檔次由 {s119.loc['fixed1', 'per10000']:.2f} 降到 {s119.loc['fixed5', 'per10000']:.2f}；若直接用前一晚原榜取同樣檔數，命中達 {int(s119.loc['orig_matched', 'hits'])}／101 筆（每萬檔次 {s119.loc['orig_matched', 'per10000']:.2f}）。
- **跨期與留一季檢查仍未過關。** [第 120 輪]({report(120)}) 只用前三季挑選會選第 112 輪（多抓高力、毅嘉、康舒三筆，都在前三季），後兩季與固定配額同為 24／33 筆，每檔只取後兩季首次也同為 16／23 檔；五季輪流留一季檢查顯示多出的命中集中在 2025Q4（+2）與 2026Q2（+1），其餘三季與固定配額一致。繼續累積 12 月 25 日以後的前瞻紀錄再驗。

"""
    links = f"""[買新股票前嘴巴有沒有先講，第七十八輪]({report(78)}) · [他賣股票那晚聽得出來嗎，第七十七輪]({report(77)}) · [早上看開盤找他買的股票，第七十六輪]({report(76)}) · [節目畫面會先露出下一檔嗎，第七十五輪]({report(75)}) · [公布之前找他會買的股票，第七十四輪]({report(74)}) · [八種大盤 K 線，第七十三輪]({report(73)}) · [外資賣到瘋，第七十二輪]({report(72)}) · [大盤長下影線，第七十一輪]({report(71)}) · [農曆年前的紅包行情，第七十輪]({report(70)}) · [合約負債，第六十九輪]({report(69)}) · [法人持股多少，第六十八輪]({report(68)}) · [年線還往上就照多頭做，第六十七輪]({report(67)}) · [不買低價銅板股，第六十六輪]({report(66)}) · [剔除虧損股，第六十五輪]({report(65)}) · [先賣一半與放寬停利，第六十四輪]({report(64)}) · [個股融資，第六十三輪]({report(63)}) · [每條規則值多少，第六十二輪]({report(62)}) · [星期幾，第六十一輪]({report(61)}) · [我們訂的數字，第六十輪]({report(60)}) · [換到非電子股，第五十七輪]({report(57)}) · [他怎麼說、怎麼做的總表，第五十二輪]({report(52)}) · [程式和名單的說明](../LIN_SCREEN.md) · [每筆交易](lin_overview/signals.csv) · [交易統計](lin_overview/trades.csv)
"""
    to.with_suffix(".md").write_text(start + numbers + first + links, encoding="utf8", newline="\n")
    body = MD.render(start) + bars(money, etf.cagr[FULL], etf.mdd[FULL]) + MD.render(first + links)
    body = re.sub(r"<table>", '<div class="scroll words"><table>', body).replace("</table>", "</table></div>")
    body = re.sub(r'href="(lin_round(?:79|8\d|9\d|10\d|11\d|120)_20261227|lin_round12[1-9]_202612\d\d)\.md"', r'href="\1.html"', body)
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥選股邏輯總整理</title><style>'
                                       + STYLE + old.CSS + CSS + MORE + WORDS + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["trades", "page"])
    OUT.mkdir(parents=True, exist_ok=True)
    dict(trades=trades, page=page)[p.parse_args().stage]()
