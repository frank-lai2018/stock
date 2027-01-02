"""Round 61. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round39_html as old
import research_lin_round61 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, pc, signed

REPORT = q.OUT.parent / "lin_round61_20261225"
FULL, SPANS = q.FULL, (*q.SPANS, q.FULL)
WAY = dict(mon="週一", tue="週二", wed="週三", thu="週四", fri="週五", daily="每天看")
PLOTS = """.ways,.luck{padding:16px 20px}.three{display:grid;grid-template-columns:repeat(3,1fr);column-gap:36px}.three h4,.luck h4{margin:16px 0 4px;font-size:15px}
.bars,.under{display:grid;grid-template-columns:repeat(5,1fr) 6px 1.25fr;column-gap:4px;font-variant-numeric:tabular-nums}.bars{position:relative;height:190px;align-items:end;border-bottom:2px solid #5d7f79}
.bars b{position:relative;display:block;font-weight:400;border-radius:4px 4px 0 0;background:#9dbfe3}.bars b.now{background:#1c5cab}.bars b span{position:absolute;left:-6px;right:-6px;bottom:4px;text-align:center;font-size:13px;color:#17363b}.bars b.now span{color:#fff;font-weight:700}
.bars u{position:absolute;left:0;right:0;border-top:2px dashed #8a5a1f}.under{font-size:13px;color:#466161;text-align:center;margin-top:4px}.under span{white-space:nowrap}.under .now{font-weight:700;color:#17363b}
.luck .row i{height:28px}.luck .row s{top:9px;height:10px;background:#5d7f79}.luck .row i em{top:8px}.luck .head i{height:24px}
@media(max-width:600px){.three{grid-template-columns:1fr}.bars{height:150px}}"""


def ways(b, etf):
    """What the middle of the 500 settings earned a year with every way to look, one panel per group on one scale, 0050 as a line."""
    x = b[(b.segment == FULL) & (b.way != "week")].set_index(["who", "way"]).cagr
    most, out = 1.12 * max(x.max(), etf), []
    for who, name in q.WHO.items():
        bars = {way: f'<b{" class=now" if way == "thu" else ""} style="height:{100 * x[who, way] / most:.1f}%" title="{name}，{WAY[way]}：每年 {pc(x[who, way])}，0050 是 {pc(etf)}"><span>{num(x[who, way])}</span></b>' for way in WAY}
        names = {way: f'<span{" class=now" if way == "thu" else ""}>{title.replace("週", "") if way != "daily" else title}</span>' for way, title in WAY.items()}
        rows = ["".join(v[way] for way in q.DAYS) + "<i></i>" + v["daily"] for v in (bars, names)]
        out.append(f'<div><h4>{name}</h4><div class="bars">{rows[0]}<u style="bottom:{100 * etf / most:.1f}%"></u></div><div class="under">{rows[1]}</div></div>')
    return ('<figure class="ways" role="img" aria-label="三組股票，只在星期幾看和每天看，每年各賺多少"><figcaption>哪一天看，每年賺多少？</figcaption>'
            f'<p>2017 到 2026 年，已扣成本，500 組數字的中間值，單位 %。深色是現在用的週四，虛線是 0050 含息 {pc(etf)}。</p><div class="three">{"".join(out)}</div></figure>')


def luck(f):
    """Lead of Thursday over the other four days in both tests, and where luck alone keeps it nine times out of ten."""
    out = []
    for what, title, unit in (("accounts", "帳戶：週四每年多賺幾點", "每年多"), ("stocks", "一檔一檔比：週四合格的股票，40 個交易日多漲幾點", "多漲")):
        top = max(f[[what, f"high_{what}"]].max().max(), -f[[what, f"low_{what}"]].min().min())
        step = next(v for v in (.25, .5, 1, 2, 5, 10) if top / v < 4.6)
        most = 1.08 * max(top, step * int(top / step + .999))
        at = lambda v: f"{100 * (v + most) / (2 * most):.1f}%"
        ticks = [k * step for k in range(-4, 5) if abs(k * step) < most]
        grid = "".join(f'<u{"" if v else " class=zero"} style="left:{at(v)}"></u>' for v in ticks)
        rows = ""
        for who, name in q.WHO.items():
            r = f.loc[who]
            value, low, high, p = r[what], r[f"low_{what}"], r[f"high_{what}"], 100 * r[f"p_{what}"]
            rows += (f'<div class="row" title="{name}：{unit} {signed(value, 2)} 點，靠運氣有 {num(p)}% 的機會做到；十次有九次落在 {num(low, 2)} 到 {num(high, 2)}"><span>{name}</span><i>{grid}<s style="left:{at(low)};width:calc({at(high)} - {at(low)})"></s>'
                     f'<em{"" if value > high else " class=no"} style="left:{at(value)}"></em></i><b>{signed(value)}</b></div>')
        axis = "".join(f'<small style="left:{at(v)}">{signed(v, 0 if step >= 1 else 1 if step == .5 else 2) if v else 0}</small>' for v in ticks)
        out.append(f'<h4>{title}</h4>{rows}<div class="row head"><span></span><i>{axis}</i><b></b></div>')
    return ('<figure class="rows luck" role="img" aria-label="週四比其他四天多多少，和靠運氣常見的範圍"><figcaption>週四多出來的，超過運氣了嗎？</figcaption>'
            '<p>圓點是週四比其他四天多多少。灰色橫條是把星期幾的標籤打亂，十次有九次會落在的範圍。圓點超出右邊才算不像運氣，用實心表示。</p>' + "".join(out) + "</figure>")


COMMANDS = """在 backend 目錄執行，須先備妥第四十三、五十二、五十七、六十輪本機快取。

    python -X utf8 research_lin_round61.py prepare
    python -X utf8 research_lin_round61.py check
    python -X utf8 research_lin_round61.py all
    python -X utf8 research_lin_round61.py summary
    python -X utf8 research_lin_round61_audit.py
    python -X utf8 research_lin_round61_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round61.py"
"""
SAID = "https://www.youtube.com/watch?v=uFnG3UDz1I8&t=924s"                 # 2026-11-19, a Thursday: the market has to be judged by the close of the week, tomorrow


def odds(p):
    """A chance in percent; one digit below ten."""
    return f"{100 * p:.0f}%" if p >= .1 else f"{100 * p:.1f}%"


def gate_rows(g):
    """The five conditions with what was found, both rule sets."""
    said = {"大多數數字都賺更多": ("至少 75% 的組數賺更多，2017–26", lambda v: f"{v:.0f}%"), "三個時期都沒有少賺": ("三個時期都沒有少賺", lambda v: f"最差的每年{'多' if v >= 0 else '少'} {num(abs(v))} 點"),
            "回檔沒有變深": ("最大回檔沒有深過 1 點", lambda v: f"深 {num(-v)} 點"), "不是碰巧": ("靠運氣的機會不到 5%", lambda v: odds(v / 100)), "換一群股票也有用": ("換成非電子股也多賺", lambda v: f"每年至少多 {num(v)} 點")}
    x = g.set_index(["who", "gate"])
    return [[words, *[f"{show(x.value[who, gate])}，{'過' if x.passed[who, gate] else '沒過'}" for who in ("Q", "E2")]] for gate, (words, show) in said.items()]


def render(to=REPORT):
    b, f, g, a, u, e, w, c, k, big, his, fake, before, same, audit = (q.read(n) for n in ("by_way", "first", "gates", "against", "against_thursday", "every_weekday", "worth", "chances", "by_weekday", "largest", "his_days", "fake", "same_as_57", "same_as_60", "audit"))
    etf, way = q.r60.benchmark(), b.set_index(["who", "way", "segment"])
    f, a, u, e, w = f.set_index("who"), a.set_index(["who", "segment"]), u.set_index(["who", "segment"]), e.set_index(["who", "what"]), w.set_index(["who", "group", "what"])
    signals, filled = (c[c.account == FULL].set_index(["who", "way"])[x] for x in ("signals", "filled"))
    late = k[k.hold == q.HOLD].pivot(index="who", columns="weekday", values="gap")
    gate, of = g.set_index(["who", "gate"]), lambda who, how, column="cagr", p=FULL: way.loc[(who, how, p), column]
    top = {who: 100 * x.extra.nlargest(q.MOST).sum() / x.extra.sum() for who, x in big.groupby("who")}
    still = {who: 100 * w.trades[who, "still", "early"] / w.trades[who, "all", "early"] for who in q.WHO}
    rest = [d for d in q.DAYS if d != "mon"]
    early, his = [f"{num(w.value[who, 'all', 'early'])} 比 {num(w.value[who, 'still', 'late'])}" for who in ("E2", "others")], his.set_index("weekday")
    # what the sentences below say
    assert f.answer["others"] == "看不出來" and set(g.decision) == {"不改，看哪天都可以"} and gate.passed["Q"].sum() == 1 and gate.passed["E2"].sum() == 4 and not gate.passed["E2", "回檔沒有變深"]
    assert .1 < f.p_accounts["others"] < .25 and .2 < f.p_stocks["others"] < .35 and max(f.p_accounts["Q"], f.p_accounts["E2"]) < .02 and min(f.p_stocks["Q"], f.p_stocks["E2"]) > .2 and f.able_accounts["others"] > .9 and f.able_stocks["others"] < .2
    assert f.best["Q"] == f.best["others"] == "tue" and f.best["E2"] == "thu" and set(f.best_stock[["Q", "E2"]]) == {"wed"} and f.best_stock["others"] == "tue"
    assert of("E2", "week") < etf.cagr[FULL] - 1.5 and 0 < of("Q", "week") - etf.cagr[FULL] < 1 and all(of(who, "thu") == max(of(who, d) for d in q.DAYS) for who in ("Q", "E2")) and of("others", "tue") == max(of("others", d) for d in q.DAYS)
    assert u.cagr["E2", FULL] < 1.5 and u.mdd["E2", FULL] < -2 and u.cagr["Q", FULL] < -3 and 60 < u.better["E2", FULL] < 70 and all(23.5 < of("E2", d) < 25.5 for d in ("thu", "fri", "daily")) and max(of("E2", d) for d in ("mon", "tue", "wed")) < 18
    assert all(of(who, "mon") == min(of(who, d) for d in q.DAYS) for who in q.WHO) and all(e.mon[who, "accounts"] == e.loc[(who, "accounts"), list(q.DAYS)].min() and e.p_worst[who, "accounts"] < .05 for who in q.WHO)
    assert all(signals[who, "mon"] < .5 * signals[who, "thu"] and filled[who, "mon"] == min(filled[who, d] for d in q.DAYS) for who in q.WHO) and all(e.mon[who, "after 1"] == e.loc[(who, "after 1"), list(q.DAYS)].min() for who in q.WHO)
    assert all(filled[who, "daily"] > max(filled[who, d] for d in q.DAYS) for who in q.WHO) and all(1.8 < w.value[who, "still", "moved"] < 2.3 and w.value[who, "gone", "early"] < 0 for who in q.WHO) and min(top.values()) > 60
    assert e.thu["Q", "after 1"] == e.loc[("Q", "after 1"), list(q.DAYS)].max() and e.thu["E2", "after 1"] == e.loc[("E2", "after 1"), list(q.DAYS)].max() and all(.25 < e.thu[who, "after 40"] < .35 for who in q.WHO)
    assert all(abs(w.value[who, "all", "early"] - w.value[who, "still", "late"]) < 1 for who in q.WHO) and his.slips.idxmax() == 0 and his.slips.idxmin() == 4
    assert before.gap.max() == 0 and before.marks.sum() == 0 and same.gap.max() == 0 and (fake.answer == "真的比較好").mean() < .05 and audit.same.all()
    r1, r49, r57, prior = (next(q.OUT.parent.glob(f"lin_round{n}_2026*.md")).name for n in (52, 49, 57, 60))
    start = f"""# 第六十一輪｜週四比較好，換一群股票就看不出來

2026 年 12 月 25 日 · 台灣股票，2012 年到 2026 年 12 月 18 日 · 標準在計算前寫定 · 不是投資建議

**規則不改，照舊每週四看。但週四多賺的可能只是運氣，所以期待報酬要再打折：正式策略每年大約 19%，不是上一輪說的 23%。** 兩套規則都只在每週四收盤後看一次，只是因為第一輪研究剛好從週四的直播開始。這輪查週四是真的比較好，還是巧合；也查每天都看會不會更好。

- **週四的好處，換成非電子股就看不出來。** 非電子股週四每年只比其他四天多 {num(f.accounts["others"])} 點，靠運氣有 {odds(f.p_accounts["others"])} 的機會做到。電子股多 {num(f.accounts["Q"])} 和 {num(f.accounts["E2"])} 點。
- **每天看，也沒有過關。** 研究基準五關只過一關。正式策略過四關，但最大回檔多跌 {num(-gate.value["E2", "回檔沒有變深"])} 點，超過事前訂的 1 點。
- **和現在的週四比，正式策略每天看不划算。** 每年只多 {num(u.cagr["E2", FULL])} 點，最大回檔卻深 {num(-u.mdd["E2", FULL])} 點。
- **期待報酬改用五天放在一起的中間值。** 研究基準每年 {pc(of("Q", "week"))}，正式策略 {pc(of("E2", "week"))}，0050 含息 {pc(etf.cagr[FULL])}。
- **週一最差，三組股票都一樣。** 這是看過結果才注意到的。

"""
    first = f"""## 一、怎麼測

- **規則都一樣，只換看的日子。** 週一到週五各自每週只看那一天，另外一種是每天都看。
- **用[第六十輪]({prior})的 500 組數字。** 突破幾週、停損幾成這 11 個數字各動一點，每組都跑六種看法，取中間的結果。
- **三組股票。** 研究基準和正式策略都買電子股；第三組用研究基準的規則買[非電子股]({r57})。
- **第一問只用非電子股判定。** 週四最好是在電子股上看到的，不能拿同一批資料證明自己。
- **靠運氣的機會。** 每一年把五天的名字打亂，做 {q.ROUNDS:,} 次，看有幾成的差距比真的還大。

## 二、週四真的比較好嗎？看不出來

"""
    second = f"""
{table(["週四比其他四天多多少，2012–26", "帳戶，每年", "靠運氣的機會", "一檔一檔比，抱 40 天", "靠運氣的機會"], [[name + ("（用來判定）" if who == "others" else ""), f"{signed(f.accounts[who])} 點", odds(f.p_accounts[who]), f"{signed(f.stocks[who])} 點", odds(f.p_stocks[who])] for who, name in sorted(q.WHO.items(), key=lambda v: v[0] != "others")])}

- **判定是「看不出來」。** 兩項都要比較好，靠運氣的機會都不到 5%，才算真的比較好。
- **帳戶那項，不是因為測不出來。** 如果非電子股的週四也多 {num(f.accounts["Q"])} 點，有 {odds(f.able_accounts["others"])} 的機會看得出來。一檔一檔比的差別本來就小，只有 {odds(f.able_stocks["others"])} 的機會。
- **電子股也不能說一定是巧合。** 五天裡最好的那天贏這麼多，靠運氣的機會只有 {odds(f.p_best["Q"])}（研究基準）和 {odds(f.p_best["E2"])}（正式策略）。但研究基準 15 年合起來，最好的是週二，不是週四。
- **一檔一檔比，週四也不是最好的。** 抱 40 天，電子股最好的是週三，非電子股是週二。
- **差別在進場第一天就定了。** 電子股週四合格、週五買進的，第一天比其他天多漲 {num(e.thu["Q", "after 1"])} 和 {num(e.thu["E2", "after 1"])} 點，抱到 40 天還是只多 0.3 點。非電子股第一天只多 {num(e.thu["others", "after 1"])} 點。
- **多賺的集中在少數股票。** 週四比其他四天多賺的，拿掉差最多的十檔，只剩 {100 - top["Q"]:.0f}%（研究基準）和 {100 - top["E2"]:.0f}%（正式策略）。

## 三、每天看，比每週看一次好嗎？

比的對象是同一組數字五天各跑一次的平均，不是週四，因為已經知道週四最好。五項都過才改。

{table(["標準", "研究基準", "正式策略"], gate_rows(g))}

- **研究基準買得更多，沒有賺更多。** 每天看多買了 {100 * of("Q", "daily", "entries") / of("Q", "thu", "entries") - 100:.0f}%，每年卻比現在的週四少 {num(-u.cagr["Q", FULL])} 點。
- **正式策略比較好，是因為有股票可以買。** 名單只有兩百檔，每週看一次，名額平均只用掉 {min(filled["E2", d] for d in q.DAYS):.0f}% 到 {max(filled["E2", d] for d in q.DAYS):.0f}%；每天看用掉 {filled["E2", "daily"]:.0f}%。
- **但現在的週四已經拿到大部分好處。** 同一組數字直接比，每天看有 {u.better["E2", FULL]:.0f}% 的組數比週四好，中間值每年多 {num(u.cagr["E2", FULL])} 點，換來更深的回檔和每天看盤。

## 四、該期待多少？

{table(["2017–26 年，500 組的中間值", "只看週四", "五天放在一起", "每天看"], [row for who, name in q.WHO.items() for row in ([f"{name}，每年報酬", *[pc(of(who, how)) for how in ("thu", "week", "daily")]], [f"{name}，贏過 0050 的組數", *[f"{of(who, how, 'ahead'):.0f}%" for how in ("thu", "week", "daily")]])])}

- **照事前的約定，用五天放在一起的數字。** 正式策略每年 {pc(of("E2", "week"))}，比 0050 少大約 {etf.cagr[FULL] - of("E2", "week"):.0f} 點；研究基準和 0050 差不多。
- **正式策略這個數字偏保守。** 週四、週五和每天看都有 {min(of("E2", d) for d in ("thu", "fri", "daily")):.0f}% 到 {max(of("E2", d) for d in ("thu", "fri", "daily")):.0f}%，週一到週三只有 {of("E2", "mon"):.0f}% 到 {of("E2", "wed"):.0f}%。前半週合格的股票太少，後半週比較好可能有一部分是真的。這是我的解讀，沒有另外驗證。
- **以後測規則，星期幾也一起換。** 500 組裡五天各占 100 組，不再只看週四。

## 五、早一點買，還是等到週四？

把週一到週三就合格的股票，分成到週四還合格的，和掉回去的：

{table(["研究基準，抱 40 天比同一晚的候選股多漲", "占多少", "當天就買", "等到週四才買"], [["到週四還合格", f"{still['Q']:.0f}%", f"{signed(w.value['Q', 'still', 'early'])} 點", f"{signed(w.value['Q', 'still', 'late'])} 點"], ["到週四掉回去", f"{100 - still['Q']:.0f}%", f"{signed(w.value['Q', 'gone', 'early'])} 點", "不買"], ["合起來", "100%", f"{signed(w.value['Q', 'all', 'early'])} 點", f"{signed(w.value['Q', 'still', 'late'])} 點"]])}

- **等幾天確認，好壞差不多抵銷。** 等到週四可以躲掉掉回去的，但還合格的已經多漲 {num(w.value["Q", "still", "moved"])} 點，買得比較貴。正式策略是 {early[0]} 點，非電子股是 {early[1]} 點。
- **只有週一不好。** 事前寫的結論是「看哪天都可以」，看過結果後，週一要除外。週一才走一天，合格的股票不到週四的一半，錢比較閒。買到的也比較弱：進場第一天就比其他天少漲 {num(-max(e.mon[who, "after 1"] for who in q.WHO))} 到 {num(-min(e.mon[who, "after 1"] for who in q.WHO))} 點。
- **週一差這麼多，不太像運氣。** 五天裡最差的那天差這麼多，靠運氣的機會是 {odds(e.p_worst["Q", "accounts"])}、{odds(e.p_worst["E2", "accounts"])}，非電子股 {odds(e.p_worst["others", "accounts"])}。
- **強哥自己最常在週一叫會員買。** [扣訊單]({r49})裡買進的有 {int(his.slips[0])} 筆在週一，週四 {int(his.slips[3])} 筆，週五 {int(his.slips[4])} 筆。有字幕的直播裡，他沒說過選股要固定看星期幾；只有 11 月 19 日那場說過，[大盤要看隔天的週線收盤]({SAID})。

"""
    third = f"""## 六、猜測和限制

- **猜對的。** 第一問看不出來；兩套都沒有五項全過，正式策略比較接近。
- **只對一半的。** 我猜週一差是因為機會少。機會確實少，但買到的也比較弱。
- **非電子股本來就賺得少，差別也可能比較小。** 看不出來不等於沒有。
- **六種看法買的股票大半重疊，500 組也是同一段歷史。** 不是獨立的檢驗。
- **正式策略的 AI 名單是事後挑的。** 換星期幾量不到這份運氣，所以 {pc(of("E2", "week"))} 可能還是偏高。
- **核對。** 用現行數字跑非電子股，標記和帳戶跟第五十七輪完全相同；電子股 1,000 種帳戶跟第六十輪完全相同；把星期幾的名字打亂 {q.FAKES:,} 次，誤判成「真的比較好」{int((fake.answer == "真的比較好").sum())} 次；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

**下一步：第六十二輪，七條規則換掉我們訂的數字，還站得住嗎？** [第五十二輪]({r1})只用一組數字拆七條規則。現在知道那組數字剛好特別好，所以要在 500 組數字上重看每一條。

"""
    links = f"""[事前設計](lin_round61/design.md) · [每組的結果](lin_round61/results.csv) · [六種看法](lin_round61/by_way.csv) · [第一問](lin_round61/first.csv) · [第二問](lin_round61/gates.csv) · [每天看減五天平均](lin_round61/against.csv) · [每天看減週四](lin_round61/against_thursday.csv) · [每一年](lin_round61/years.csv) · [每個星期幾](lin_round61/every_weekday.csv) · [買進後怎麼走](lin_round61/by_weekday.csv) · [等到週四](lin_round61/worth.csv) · [機會多少](lin_round61/chances.csv) · [每檔股票](lin_round61/largest.csv) · [強哥星期幾買](lin_round61/his_days.csv) · [打亂標籤](lin_round61/fake.csv) · [核對結果](lin_round61/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + second.lstrip("\n") + third + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + ways(b, etf.cagr[FULL]) + MD.render(first) + luck(f) + MD.render(second + third + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 61｜週四真的比較好嗎</title><style>'
                                       + STYLE + old.CSS + CSS + MORE + PLOTS + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
