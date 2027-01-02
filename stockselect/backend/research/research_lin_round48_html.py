"""Round 48. Generate Markdown and a self-contained comparison chart from the saved results."""
import pandas as pd
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS, period, point as signed
import research_lin_round48 as q

FULL, PERIODS = q.b.FULL, q.b.PERIODS
REPORT = q.OUT.parent / "lin_round48_20261224"
NAMES = dict(highs="創高次數最多", reverse="創高次數最少", rise="20 日漲最多", amount="20 日成交最大")
GATES = dict(single="單筆報酬差的 95% 區間都大於零", orders="至少 75% 的買進順序多賺，而且倒過來排會少賺",
             periods="三個時期都多賺", risk="三個時期的最大回檔都沒有加深超過 1 點", exclude5="拿掉五檔大贏家後仍多賺")


def point(x):
    return signed(x) if abs(x)>=.005 else "0.00"


def chart(gain):
    tabs, panels, css = [], [], ""
    for i, seg in enumerate((FULL, *PERIODS)):
        tabs.append(f'<input type="radio" id="p{i}" name="period" {"checked" if not i else ""}><label for="p{i}">{period(seg)}</label>')
        css += f"#p{i}:checked~#s{i}{{display:block}}"
        bars = []
        for way in NAMES:
            v = gain.loc[(way, seg)]
            size = abs(v) * 7
            assert size < 50
            left = 50 - size if v < 0 else 50
            bars.append(f'<div class="bar">{NAMES[way]}<span><b class="{"pos" if v >= 0 else "neg"}" style="left:{left:.2f}%;width:{size:.2f}%"></b></span><strong>{point(v)}</strong></div>')
        panels.append(f'<section id="s{i}">{"".join(bars)}</section>')
    return css, ('<figure><figcaption>同業裡改成先買這一檔，年化報酬差幾個百分點？</figcaption>' + "".join(tabs) +
                 '<p>中線是原本的順序，向右代表多賺，向左代表少賺。各期刻度相同。</p>' + "".join(panels) + '</figure>')


def without_winners(signals):
    """Looked up after the verdict: the single trades again, with the five big winners never on the list."""
    five = pd.read_csv(q.b.r21.OUT/"excluded.csv", dtype={"stock":str}).stock
    x = signals[(signals.rule=="Q") & (signals.day>="2017-01-01")]
    y = x[~x.stock.isin(five)].copy()
    y["size"] = y.groupby(["day","sector"]).stock.transform("size")
    every, rest = q.events(x), q.events(y)
    led = every[every.leaders.str.split().map(lambda s: not set(s).isdisjoint(five))]
    daily = lambda e: e.groupby("day").gap.mean().mean()
    return every, led, daily(every), daily(every.drop(led.index)), daily(rest)


def render():
    a = q.read("accounts").set_index(["rule","setting","way","segment"]).sort_index()
    one = q.read("single").set_index(["rule","segment"])
    v = q.read("verdict").set_index("gate")
    t = q.read("titles", dtype={"stock":str})
    signals = q.read("signals", dtype={"stock":str}, parse_dates=["day"])
    same = q.read("reproduced")
    every, led, gap, others, rest = without_winners(signals)
    main, e2 = a.loc[("Q","main")], a.loc[("E2","main")]
    best, back, base = main.loc[("highs",FULL)], main.loc[("reverse",FULL)], main.loc[("base",FULL)]
    s, risk = one.loc[("Q",FULL)], main.loc["highs"].risk
    # what the sentences below say
    assert v.passed.to_dict()==dict(single=False, orders=False, periods=False, risk=True, exclude5=True)
    assert [p for p in PERIODS if main.loc[("highs",p)].gain<0]==["2017-23"] and main.loc[("highs","2012-16")].gain<.2
    assert best.gain<.5 and back.gain<0 and e2.loc[("highs",FULL)].gain<0<e2.loc[("reverse",FULL)].gain
    assert all(main.loc[(w,FULL)].gain<0 for w in ("rise","amount"))
    assert one.loc[("Q","2012-16")].gap<0 and s.low<0<s.high and abs(gap-s.gap)<1e-6 and len(every)==s.groups
    assert set(" ".join(led.leaders).split())>={"3680","8210","4961"} and rest<gap/2 and others<gap/2 and every.gap.median()<0
    beaten = 100*t["first"].eq(0).mean()
    assert t.win.mean()>55 and 70<beaten<80 and t["first"].mean()>t.random.mean() and t.highs.mean()>t.peer_mean.mean()
    wins = round(best.orders*best.better/100)
    result = dict(single=f"{point(s.low)} 至 {point(s.high)}", orders=f"{best.better:.1f}%，倒過來 {point(back.gain)} 點",
                  periods=" / ".join(point(main.loc[("highs",p)].gain) for p in PERIODS),
                  risk=" / ".join(point(risk[p]) for p in PERIODS), exclude5=f'{point(v.loc["exclude5","value"])} 點')
    start = f"""# 第四十八輪｜同業一起突破，先買最常創新高的那檔，會賺更多嗎？

2026 年 12 月 24 日 · 台灣電子股 · 資料截至 2026 年 12 月 18 日 · 十檔持倉上限，已扣成本 · 歷史模擬

**維持原本的買進順序。** 強哥常說，族群動起來要挑領漲的買。這輪把它寫成一條規則：同一天、同產業至少三檔突破時，先買近 20 個交易日創新高次數最多的那檔。五項事前標準只過兩項，不列入前瞻追蹤。

2017–26 年，拿 1,000 種買進順序各比一次，{wins} 種改了之後賺得更多，年化報酬差的中位數只有 **{point(best.gain)} 點**。多賺的部分集中在 2024–26 年，2017–23 年反而少 {abs(main.loc[("highs","2017-23")].gain):.2f} 點。

**他點名的股票確實比較常創新高，但多半不是最常創高的那檔。** 和同一天、同產業、也大漲的股票相比，他點名的那檔贏過其中 {t.win.mean():.0f}%，隨便挑是 50%。但四次裡有三次，同業裡還有創高次數更多的股票。

"""
    body = f"""## 一、五項標準過了哪幾項？

{table(["事前要求（研究基準）", "實際結果", "通過"], [[GATES[k], result[k], "✓" if v.loc[k,"passed"] else "✗"] for k in GATES])}

沒有另外註明的都是 2017–26 年。三個時期依序是 2012–16、2017–23、2024–26 年，單位是百分點。

## 二、放進帳戶，差多少？

每種順序都和自己原本的結果相減，再取 1,000 種的中位數。只在同產業的股票之間換位置，其他股票的先後不變。

{table(["同業裡先買", *map(period,PERIODS), "2017–26", "多賺的順序"], [[NAMES[w], *[point(main.loc[(w,p)].gain) for p in (*PERIODS,FULL)], f"{main.loc[(w,FULL)].better:.1f}%"] for w in NAMES])}

- **帳戶幾乎沒變。** 原本每年賺 {base.cagr:.2f}%，最大回檔 {point(base.mdd)}%。先買創高次數最多的，每年賺 {best.cagr:.2f}%，最大回檔 {point(best.mdd)}%。十年約 {best.entries:.0f} 筆買進，只有 {best.switched/2:.0f} 筆左右換成別檔。
- **換成別的強弱算法也沒用。** 改看 20 日漲幅或成交金額，2017–26 年都少賺。
- **正式策略的方向相反。** 先買創高最多的少賺 {abs(e2.loc[("highs",FULL)].gain):.2f} 點，先買創高最少的反而多賺 {e2.loc[("reverse",FULL)].gain:.2f} 點。同一條規則在兩套策略上一正一負，比較像運氣。

## 三、單看每一筆，領頭的比較會漲嗎？

同一天、同產業、同一優先層裡，把創高次數最多的和其他檔相比。報酬是照現行出場規則、扣掉成本後的每筆平均。

{table(["期間", "比較組數", "創高最多", "其他檔", "差距", "95% 區間", "較好的天數"], [[period(p), f"{x.groups:.0f}", f"{point(x.lead)}%", f"{point(x.rest)}%", point(x.gap), f"{point(x.low)} 至 {point(x.high)}", f"{x.better:.0f}%"] for p in (*PERIODS,FULL) for x in [one.loc[("Q",p)]]])}

- **平均多 {s.gap:.2f} 點，但區間包含零。** 較好的天數剛好一半，看不出穩定的優勢。
- **差距多半來自幾檔飆股。** 這是看過結果後補查的。{len(every)} 組裡有 {len(led)} 組由後來的五檔大贏家領頭，例如家登和勤誠，平均多 {led.gap.mean():.0f} 點。去掉這 {len(led)} 組，差距只剩 {others:.2f} 點。從一開始就不買這五檔，則剩 {rest:.2f} 點。

## 四、他自己是不是這樣挑？

從直播標題找出前 20 場沒提過、當天又漲 9% 以上的電子股，和同產業、當天也漲 9% 以上、近期沒被提到的股票比。同業對手至少要有兩檔，符合的有 {len(t)} 次、{t.stock.nunique()} 檔，從 {t.day.min()[:4]} 年 {int(t.day.min()[5:7])} 月到 {t.day.max()[:4]} 年 {int(t.day.max()[5:7])} 月。

- **他挑的偏強。** 近 20 個交易日平均創新高 {t.highs.mean():.1f} 次，對手平均 {t.peer_mean.mean():.1f} 次。
- **但創高次數不是主要依據。** 有 {beaten:.0f}% 的時候，同業裡還有創高更多的股票。照創高次數挑一檔，猜中他點名的機率是 {t["first"].mean():.0f}%（同分平分），亂猜是 {t.random.mean():.0f}%。[第三十九輪](lin_round39_20261223.md)比過二十項條件，最能猜中的是成交金額。
- 只有 {len(t)} 次，而且標題常在漲停當天才點名，所以這一段只描述他的習慣，不拿來判斷能不能賺錢。

## 五、怎麼算，還有哪些限制？

- **創新高次數。** 近 20 個交易日（含當天）裡，收盤價高於各自前 60 日最高收盤價的天數。這是我們替「領漲」選的算法，不是他親口說的公式。
- **產業分類比他說的題材寬。** 這裡用交易所的電子九業。他說的 ABF、CCL、玻纖布、衛星，在官方分類裡都沒有自己的一類，所以「同業」可能混進不同題材。
- **研究基準與正式策略。** 研究基準是電子九業裡營收成長、周線突破、型態品質合格的股票，依外資連買和營收創高分三層。正式策略用 AI 名單。兩者的買賣條件和費用都沒改。
- **1,000 種順序共用同一段歷史。** 多賺的比例高，也只代表不靠排隊運氣，不能當成未來的成功機率。
- **核對。** 原本順序的 {same.rows.sum():,} 筆帳戶結果和第四十三輪逐一相符。另寫一套逐日記帳的程式，重算 {len(q.read("audit"))} 個帳戶結果、全部單筆比較和 {len(t)} 次點名，結果一致。

**下一步：改看他真正叫會員買進的日期。** 這幾輪都用標題當他的選股紀錄，但標題多半在漲停當天才點名。他在節目裡會秀出發給會員的簡訊（扣訊單），上面有股票、買法，部分有日期。第四十九輪先整理扣訊單，再訂標準比較。

[事前設計](lin_round48/design.md) · [上一輪](lin_round47_20261224.md) · [五項判定](lin_round48/verdict.csv) · [帳戶統計](lin_round48/accounts.csv) · [逐一配對](lin_round48/paired.csv) · [單筆統計](lin_round48/single.csv) · [逐組比較](lin_round48/groups.csv) · [點名比較](lin_round48/titles.csv) · [全部訊號](lin_round48/signals.csv) · [重現檢查](lin_round48/reproduced.csv) · [獨立核對](lin_round48/audit.csv)

在 backend 目錄執行，須先備妥第三十八與四十三輪本機快取。

    python -X utf8 research_lin_round48.py
    python -X utf8 research_lin_round48_audit.py
    python -X utf8 research_lin_round48_html.py
    python -X utf8 -m unittest discover -s tests -p test_research_lin_round48.py
"""
    REPORT.with_suffix(".md").write_text(start + body, encoding="utf8", newline="\n")
    css, graph = chart(main.gain)
    html = MD.render(start) + graph + MD.render(body)
    html = html.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")
    REPORT.with_suffix(".html").write_text(
        '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>強哥研究 48｜同業一起突破，先買最常創高的？</title><style>' +
        STYLE + CSS + css + '</style></head><body><main>' + html + '</main></body></html>', encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
