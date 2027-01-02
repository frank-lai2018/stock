"""Round 57. Generate Markdown and a self-contained page from the saved results; round 52 is quoted, nothing is recomputed here."""
import re

import research_lin_round39_html as old
import research_lin_round57 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round52_html import RULE, SAY

REPORT = q.OUT.parent / "lin_round57_20261225"
MORE = """td:nth-child(2),th:nth-child(2){text-align:right!important}td{font-variant-numeric:tabular-nums}
.earn{display:grid;grid-template-columns:200px 1fr;align-items:center;padding:0}.earn span{font-size:15px}.earn i{position:relative;display:flex;align-items:center;gap:8px;height:30px;font-style:normal;font-size:15px;color:#17363b;font-variant-numeric:tabular-nums}
.earn i b{height:16px;border-radius:0 4px 4px 0;background:#2a78d6}.earn i.plain b{background:#9db3b0}.earn i u{position:absolute;top:0;bottom:0;width:2px;background:#163c43}.earn i em{position:relative;font-style:normal;background:#f4f8f7;padding:0 4px}
.earn i small{position:absolute;transform:translateX(-50%);white-space:nowrap;font-size:14px;color:#17363b}
.rows{padding:16px 20px}.rows figcaption+p{margin-bottom:14px}.row{grid-template-columns:200px 1fr 104px;padding:4px 0}.row u{background:#d5dfdc}.row u.zero{background:#5d7f79}.row i{height:44px}.row s{top:7px;background:#2a78d6}.row i em{top:6px;border-color:#2a78d6;background:#2a78d6}
.row s.other{top:27px;background:#c8792b}.row i em.other{top:26px;border-color:#c8792b;background:#c8792b}.row i em.no{background:#f4f8f7}.row b{font-variant-numeric:tabular-nums;white-space:nowrap;line-height:21px}.row b span{display:block}.head i{height:24px}
@media(max-width:600px){.earn{grid-template-columns:1fr}.earn i{height:26px}.earn i.axis{display:none}.row{grid-template-columns:1fr 104px}.head i:empty,.head span:empty,.head b:empty{display:none!important}}"""

BOTH, ONLY, NEITHER = "兩群都有用", "只在電子股驗過", "兩群都看不出來"
SPANS = (*q.SPANS, q.FULL)
COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十二、五十六輪本機快取。

    python -X utf8 research_lin_round57.py prepare
    python -X utf8 research_lin_round57.py check
    python -X utf8 research_lin_round57.py fake
    python -X utf8 research_lin_round57.py all
    python -X utf8 research_lin_round57.py summary
    python -X utf8 research_lin_round57.py after
    python -X utf8 research_lin_round57_audit.py
    python -X utf8 research_lin_round57_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round57.py"
"""


def pc(x, k=1):
    return f"{x:.{k}f}%".replace("-", "−")


def num(x, k=1):
    return f"{x:.{k}f}".replace("-", "−")


def signed(x, k=1):
    return f"{x:+.{k}f}".replace("-", "−")


def earned(rows, etf):
    """What the accounts earned a year, with 0050 as a line."""
    most = 40
    assert max(x for _, x, _ in rows) < most - 4
    line = f'<u style="left:{100 * etf / most:.1f}%"></u>'
    out = [f'<span></span><i class="axis"><small style="left:{100 * etf / most:.1f}%">0050 含息 {pc(etf)}</small></i>']
    out += [f'<span>{name}</span><i{" class=plain" if plain else ""} title="{name}：每年 {pc(x)}，0050 是 {pc(etf)}">{line}<b style="width:{100 * x / most:.1f}%"></b><em>{pc(x)}</em></i>' for name, x, plain in rows]
    return ('<figure role="img" aria-label="兩群股票照規則買和隨便買，每年各賺多少"><figcaption>2017 到 2026 年，每年賺多少？</figcaption>'
            f'<p>每種 1,000 個帳戶取中間值，已扣成本。直線是 0050 含息，每年 {pc(etf)}。</p><div class="earn">{"".join(out)}</div></figure>')


def worth(e, o):
    """What each rule adds a year in both groups, with its range."""
    low, high = -12, 16
    at = lambda x: f"{100 * (x - low) / (high - low):.1f}%"
    ticks = (-10, -5, 0, 5, 10, 15)
    grid = "".join(f'<u{"" if x else " class=zero"} style="left:{at(x)}"></u>' for x in ticks)
    out = []
    for k in e.sort_values("gain", ascending=False).index:
        marks = ""
        for d, tag, name in ((e, "", "電子股"), (o, "other", "非電子股")):
            r = d.loc[k]
            assert low < r.low and r.high < high
            marks += f'<s class="{tag}" style="left:{at(r.low)};width:calc({at(r.high)} - {at(r.low)})"></s><em class="{tag}{"" if r.verdict in q.GOOD else " no"}" style="left:{at(r.gain)}"></em>'
        title = "；".join(f"{name}每年 {signed(d.gain[k])} 點，範圍 {num(d.low[k])} 至 {num(d.high[k])}，{d.verdict[k]}" for d, name in ((e, "電子股"), (o, "非電子股")))
        out.append(f'<div class="row" title="{RULE[k]}：{title}"><span>{RULE[k]}</span><i>{grid}{marks}</i><b><span>電子 {signed(e.gain[k])}</span><span>非電子 {signed(o.gain[k])}</span></b></div>')
    axis = "".join(f'<small style="left:{at(x)}">{signed(x, 0) if x else 0}</small>' for x in ticks)
    return ('<figure class="rows" role="img" aria-label="七條規則在兩群股票，平均每年多賺幾點"><figcaption>加上這條規則，平均每年多賺幾點？</figcaption>'
            '<p>上面藍色是電子股，下面橘色是非電子股。圓點是平均，橫條是 99% 範圍；空心的是看不出來。</p>' + "".join(out) + f'<div class="row head"><span></span><i>{axis}</i><b></b></div></figure>')


def render(to=REPORT):
    w, v, a, s, t, i, n, fake, same, audit = (q.read(k) for k in ("whole", "verdict", "answers", "stocks", "settings", "industries", "accounts", "fake", "same_as_round_52", "audit"))
    e, etf, old_n = q.r52.read("verdict_filled").set_index("key"), q.r52.read("etf").set_index("segment"), q.r52.read("accounts_filled")
    o, sea, alive = (v[v.who == k].set_index("key") for k in q.GROUPS)
    w, a, t, i, n = w.set_index("who"), a.iloc[0], t.set_index(["who", "key", "breakouts_only"]), i.set_index("industry"), n.set_index(["who", "on", "segment"])
    old_n = old_n[old_n.kind == "named"].set_index(["on", "segment"])
    one = s[(s.who == "others") & (s.what == "main") & (s.period == "全部")].set_index("key")
    at = lambda who, on, seg=q.FULL, c="cagr": float((old_n.loc[(on, seg)] if who == "electronics" else n.loc[(who, on, seg)])[c])
    five = [k for k in q.RULES if e.verdict[k] == "站得住"]
    mark = {k: BOTH if k in five and o.verdict[k] in q.GOOD else ONLY if k in five else NEITHER for k in q.RULES}
    both, only = ([k for k in e.sort_values("gain", ascending=False).index if mark[k] == x] for x in (BOTH, ONLY))
    shift = (alive.gain - e.gain).abs()
    luck, chosen = at("electronics", 0) - at("others", 0), at("others", q.ALL) - at("others", 0)
    big = i.drop(index=["全部", "其餘小類合計"]).sort_values("gap", ascending=False)
    # what the sentences below say
    assert a.conclusion == "只有一部分換產業也有用" and (w.label == "有用").all() and w[[f"gain_{p}" for p in q.SPANS]].min(axis=None) > 0
    assert set(both) == {"breakout", "revenue", "trail"} and set(only) == {"pattern", "order"} and a.kept.split("、") == [k for k in five if k in both]
    assert o.verdict["breakout"] == "可能有用" and o.verdict[["revenue", "trail"]].eq("站得住").all() and o.low["breakout"] < 0 and sea.verdict.equals(o.verdict)
    assert all(at("others", q.ALL, p) < etf.etf[p] < at("electronics", q.ALL, p) for p in SPANS) and at("others", q.ALL, c="mdd") > etf.etf_mdd[q.FULL] + 8
    assert o.low["order"] > 0 and o.contexts["order"] < 75 and 70 < o.contexts["pattern"] < 75 and o["gain_2012-16"]["pattern"] < 0 < one.low["pattern"] and e.stock_low["pattern"] < 0
    assert t.better["others", "order", True] < 16 and t.gain["others", "order", True] < 0 and t.better["others", "order", False] >= 28 and t.better["electronics", "order", True] >= 28
    assert not o.calmer[["above", "weak"]].any() and e.calmer["weak"] and o["fall_2017-26"][["above", "weak"]].max() < 0 and o["fall_2012-16"]["weak"] > 3 and e["fall_2017-26"]["weak"] > 4
    assert shift.max() < .5 and at("own", q.ALL) < at("others", q.ALL) - 5 and at("both", q.ALL) < at("electronics", q.ALL) - 10
    assert big.index[0] == q.SEA and i.gap["其餘小類合計"] < 0 and (big.gap > 0).all() and at("others", q.ALL) > 15
    assert w["gain_2012-16"]["others"] < w["gain_2017-23"]["others"] < w["gain_2024-26"]["others"] and w["gain_2012-16"]["others"] < 5
    assert int(fake.out.sum()) <= 10 and same[["growth", "medians"]].max(axis=None) < 1e-7 and audit.same.all()
    prior = next(q.OUT.parent.glob("lin_round56_2026*.md")).name
    r52 = next(q.OUT.parent.glob("lin_round52_2026*.md")).name
    who = {"others": "非電子股", "electronics": "電子股"}
    start = f"""# 第五十七輪｜規則換到電子股以外也有用，但賺贏 0050 靠的是電子股

2026 年 12 月 25 日 · 台灣非電子股，2012 年到 2026 年 12 月 18 日 · 十格帳戶，已扣成本 · 標準在計算前寫定 · 不是投資建議

**規則不是只靠電子股大漲。** 七條規則一字不改，搬到從來沒拿來挑規則的非電子股，2012 到 2026 年平均每年還是比隨便買多賺 {num(w.gain["others"])} 點（95% 範圍 {num(w.low["others"])} 至 {num(w.high["others"])}），三個時期都多賺。

- **但非電子股照規則買，贏不了 0050。** 2017 到 2026 年每年賺 {pc(at("others", q.ALL))}，0050 是 {pc(etf.etf[q.FULL])}，電子股是 {pc(at("electronics", q.ALL))}。
- **三條規則兩群都有用：** {"、".join(RULE[k] for k in both)}。正式策略和研究基準都用這三條。
- **兩條只在電子股驗過：** {"、".join(RULE[k] for k in only)}。只有研究基準在用。
- **規則不改。** 兩套規則本來就只買電子股。

"""
    first = f"""## 一、為什麼換一群股票再試？

[第五十二輪]({r52})說七條規則有五條站得住，但每一條都是看著電子股的歷史挑出來的，電子股這十年又剛好大漲。所以要問：是規則好，還是產業好？

電子類以外的公司從來沒有拿來挑規則：2012–16 年 693 家，2017 年以後 927 家。規則、門檻、成本和判定標準都照第五十二輪，一個字都不改。

## 二、規則加分，電子股也加分

「隨便買」是每週四抽籤買進，抱 40 個交易日就賣。

{table(["每年報酬", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔，2017–26"], [[f"{who[g]}，{label}", *[pc(at(g, on, p)) for p in SPANS], pc(at(g, on, c="mdd"))] for g in who for on, label in ((0, "隨便買"), (q.ALL, "七條全用"))] + [["0050 含息", *[pc(etf.etf[p]) for p in SPANS], pc(etf.etf_mdd[q.FULL])]])}

- **規則加了多少？** 2017–26 年，非電子股每年多 {chosen:.0f} 點，電子股多 {at("electronics", q.ALL) - at("electronics", 0):.0f} 點。好處越近越大：非電子股三個時期各多 {"、".join(num(w[f"gain_{p}"]["others"]) for p in q.SPANS)} 點。
- **選電子股加了多少？** 一樣是隨便買，電子股每年就比非電子股多 {luck:.0f} 點。這一塊來自產業，不是規則。
- **往後要怎麼看？** 我的推論：電子股如果不再特別強，報酬會比較像非電子股那一列，不能期待每年三成。那一列三個時期都輸 0050，不過 2017 年以後跌得比較淺，最多 {abs(at("others", q.ALL, c="mdd")):.0f}%，0050 是 {abs(etf.etf_mdd[q.FULL]):.0f}%。
- **不是只靠航運股。** 拿掉航運業，每年仍比隨便買多 {num(w.gain["no_sea"])} 點（{num(w.low["no_sea"])} 至 {num(w.high["no_sea"])}），每一條的判定都一樣。

"""
    title = "## 三、每條規則，換產業還站得住嗎？\n\n"
    rules = f"""{table(["規則", "電子股，每年多幾點", "非電子股，每年多幾點", "非電子股變好的搭配", "結論"], [[RULE[k], *[f"{num(d.gain[k])}（{num(d.low[k])} 至 {num(d.high[k])}）" for d in (e, o)], f"{o.contexts[k]:.0f}%", mark[k]] for k in e.sort_values("gain", ascending=False).index])}

標準和第五十二輪相同：三個時期都要多賺，64 種搭配至少 75% 變好。這樣算「可能有用」；範圍整段大於零，才算「站得住」。兩種都算過關。

- **營收要成長、沒跌就續抱，都站得住。** 非電子股裡，幾乎每一種搭配加上它們都變好。
- **只買突破的，是「可能有用」。** 平均每年多 {num(o.gain["breakout"])} 點，但範圍下緣剛好碰到零。
- **法人和營收創高的先買，只在還沒限定突破時有用。** 這是看過結果才查的：已經只買突破的 32 種搭配，加上它只有 {t.better["others", "order", True]} 種變好；電子股是 {t.better["electronics", "order", True]} 種。
- **型態要強，效果太小。** 非電子股只多 {num(o.gain["pattern"])} 點，2012–16 年還少 {num(-o["gain_2012-16"]["pattern"])} 點。
- **大盤的兩條，換產業後連少跌都不穩定。** 加上「大盤轉弱全部賣」，非電子股的最大回檔在 2012–16 年少 {o["fall_2012-16"]["weak"]:.0f} 點，2017 年以後沒有變淺；電子股兩段都變淺，少 {e["fall_2017-26"]["weak"]:.0f} 到 {e["fall_2012-16"]["weak"]:.0f} 點。

沒過的兩條以後不再拿來做變化題。研究基準照舊使用，因為它只買電子股。

## 四、另外看了什麼

這些事前就寫明只作說明，不影響結論。

- **不要把兩群混在一起買。** 2017–26 年每年賺 {pc(at("both", q.ALL))}，只買電子股是 {pc(at("electronics", q.ALL))}。
- **改看非電子股自己的指數決定出場，更差。** 每年賺 {pc(at("own", q.ALL))}，照舊是 {pc(at("others", q.ALL))}。
- **各產業差很多。** 突破、營收、型態都符合的股票，抱 40 天比同一晚的候選股平均多漲幾點：{"、".join(f"{k} {num(r.gap)}" for k, r in big.head(4).iterrows())}。{"、".join(f"{k} {num(r.gap)}" for k, r in big.tail(1).iterrows())}，其餘小類合計 {num(i.gap["其餘小類合計"])}。這是看過結果的排名，不能拿來挑產業。

## 五、猜測和限制

- **我猜對大半。** 我事前就猜只有一部分有用，也猜對是哪三條。猜低的是報酬：我猜非電子股每年 12 到 15%，結果是 {pc(at("others", q.ALL))}。
- **公司是新的，時間不是。** 兩群股票走過同一段大盤，所以大盤的兩條不算獨立驗證。真正沒看過的資料，還是要靠每晚的前瞻紀錄。
- **非電子股缺了已經下市的公司。** 影響應該不大：電子股也只看今天還上市的，每條規則的好處最多差 {num(shift.max())} 點。
- **沒過不代表一定沒用。** 成交夠大、能買的非電子股比較少，好處要夠大才看得出來。
- **核對。** 同一套程式跑電子股，和第五十二輪完全相同；拿隨機標記代替營收試 200 次，誤判 {int(fake.out.sum())} 次；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

**下一步：第五十八輪，測他常講的基本面條件。** 他說月增、年增不算基本面，{SAY("毛利率和營益率上升，公司才是真的在成長", "7w9q4gPdaQE", 1363)}。這條一直沒單獨測過。專案資料庫就有 2010 年起每一季的毛利率和營益率。（12/25 更正：這裡原本寫「缺歷史資料」，是我沒查清楚。）

"""
    links = f"""[事前設計](lin_round57/design.md) · [上一輪]({prior}) · [整套規則](lin_round57/whole.csv) · [每條規則](lin_round57/verdict.csv) · [帳戶](lin_round57/accounts.csv) · [128 種組合](lin_round57/middle_others.csv) · [一檔一檔比](lin_round57/stocks.csv) · [各產業](lin_round57/industries.csv) · [搭配突破時](lin_round57/settings.csv) · [隨機標記](lin_round57/fake.csv) · [核對結果](lin_round57/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + title + rules + links + COMMANDS, encoding="utf8", newline="\n")
    bars = earned([(f"{who[g]}，{label}", at(g, on), not on) for g in who for on, label in ((0, "隨便買"), (q.ALL, "七條全用"))], etf.etf[q.FULL])
    body = MD.render(start) + bars + MD.render(first + title) + worth(e, o) + MD.render(rules + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 57｜換到電子股以外</title><style>'
                                       + STYLE + old.CSS + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
