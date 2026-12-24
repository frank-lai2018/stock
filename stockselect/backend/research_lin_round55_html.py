"""Round 55. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import research_lin_round39_html as old
import research_lin_round55 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS

REPORT = q.OUT.parent / "lin_round55_20261225"
MORE = """td:nth-child(2),th:nth-child(2){text-align:right!important}td{font-variant-numeric:tabular-nums}
.words td:nth-child(2),.words th:nth-child(2),.words td:nth-child(3),.words th:nth-child(3){text-align:left!important}.words td{white-space:normal}
.part{display:grid;grid-template-columns:190px 1fr 62px;gap:10px;align-items:center;padding:5px 0;font-size:14px}.part i{position:relative;display:block;height:16px;background:linear-gradient(90deg,transparent calc(30% - 1px),#86a6a1 0,#86a6a1 calc(30% + 1px),transparent 0)}
.part em{position:absolute;top:0;height:16px;border-radius:2px;background:#2a78d6}.part em.less{background:#c8792b}.part b{text-align:right;font-variant-numeric:tabular-nums}
@media(max-width:600px){.part{grid-template-columns:112px 1fr 48px}}"""

SPANS = (*q.PERIODS, q.FULL)
COMMANDS = """在 backend 目錄執行，須先備妥第五十二、五十三輪本機快取。

    python -X utf8 research_lin_round55.py check
    python -X utf8 research_lin_round55.py all
    python -X utf8 research_lin_round55.py summary
    python -X utf8 research_lin_round55_audit.py
    python -X utf8 research_lin_round55_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round55.py"
"""


def pc(x, k=1):
    return f"{x:.{k}f}%".replace("-", "−")


def num(x, k=1):
    return f"{x:.{k}f}".replace("-", "−")


def signed(x, k=1):
    return f"{x:+.{k}f}".replace("-", "−")


def parts(g):
    """How much keeping the gainers adds, from the lists whose stocks earned least to those that earned most."""
    out = []
    for r in g.itertuples():
        size = 60 * abs(r.more) / 3
        assert size < 60 and (r.more > 0 or size < 30)
        name = f"第 {r.group} 組" + ("（漲最少）" if r.group == 1 else "（漲最多）" if r.group == q.PARTS else "")
        out.append(f'<div class="part" title="{name}：每筆平均賺 {pc(r.own)}，{r.better:.0f}% 的名單變好"><span>{name}</span><i><em class="{"less" if r.more < 0 else "more"}" style="left:{30 - size if r.more < 0 else 30:.2f}%;width:{size:.2f}%"></em></i><b>{signed(r.more)}</b></div>')
    return ('<figure role="img" aria-label="五組隨機名單，留賺兩成的每年多賺幾點"><figcaption>名單後來漲得越多，留著才越有利</figcaption><p>500 份隨機名單照名單裡的股票平均每筆賺多少，分成五組。數字是每年多賺幾點，2017 到 2026 年。</p>'
            + "".join(out) + "</figure>")


def render(to=REPORT):
    p, s, v, k, g, c, y, audit, same = (q.read(n) for n in ("orders", "summary", "verdict", "rank", "groups", "credit", "years", "audit", "same_as_round_45"))
    p["way"] = p.way.astype(str)
    p, m, k, y = p.set_index(["way", "segment"]), s.set_index(["kind", "mark", "segment"]), k.set_index("segment"), y.set_index("year")
    v = v.set_index("gate")
    r = m.loc[("random", q.MAIN)]
    late = c[c.account == q.FULL]
    best, rest = late.iloc[-1], late.iloc[:-1]
    ex = {n: m.more[(n, q.MAIN, q.FULL)] for n in q.BEFORE}
    main = p.loc[str(q.MAIN)]
    mark = lambda ok: "✓" if ok else "✗"
    # what the sentences below say
    assert v.passed.tolist() == [False, False, False, True, True] and set(v.decision) == {"放掉，照舊全部賣"}
    assert 45 < v.value["八成的隨機名單"] < 60 and abs(r.more[q.FULL]) < .3 and main.more[q.FULL] > 2.5 and ex["amount"] < 0 < ex["rise"]
    assert best["name"] == "亞翔" and best.ret_20 > 600 and best.taken_now == 1 and best.effect > 10 * abs(rest.effect.sum()) and rest.effect.abs().max() < 3
    assert g.more.is_monotonic_increasing and g.more.iloc[0] < 0 < g.more.iloc[-1] and g.better.iloc[-1] > 90 and g.better.iloc[0] < 30
    assert (y["20"] - y.now).loc[2017:].idxmax() == 2023 and (y["20"] - y.now)[2023] > 20 and audit.same.all() and same.filter(like="gap").max().max() < 1e-9
    assert all(p.more[(str(w), q.FULL)] > 2.4 for w in q.MARKS) and (r.deeper[list(q.PERIODS)] > -.1).all() and 80 < k.beaten[q.FULL] < 95
    prior = next(q.OUT.parent.glob("lin_round54_2026*.md")).name
    start = f"""# 第五十五輪｜大盤轉弱時留下賺兩成以上的：不採用，好處幾乎都來自亞翔一檔

2026 年 12 月 25 日 · 台灣電子股，2012 年到 2026 年 12 月 18 日 · 十格帳戶，已扣成本 · 標準在計算前寫定 · 不是投資建議

**大盤轉弱照舊全部賣。** 正式策略留下賺兩成以上的，每年多 {num(main.more[q.FULL])} 點，看起來很好；換成 500 份隨機名單，只有 {pc(v.value["八成的隨機名單"])} 變好，跟丟銅板一樣。

- **好處幾乎都來自一檔。** 亞翔在 2023 年 1 月買進，5 月大盤轉弱時已經賺 {best.ret_now:.0f}%。照規則賣掉就到此為止，留著會賺到 {best.ret_20:.0f}%。其他 {len(rest)} 筆賣法不同的買進，合起來沒有幫助。
- **名單後來漲得多，留著才有利。** 隨機名單照後來漲多少分成五組，漲最多的一組每年多 {num(g.more.iloc[-1])} 點，漲最少的一組少 {num(abs(g.more.iloc[0]))} 點。但事前不知道自己的名單是哪一組。
- **留強賣弱，以後不再測。** 第四十五輪的六種和這一輪都沒過。

## 一、五項標準

強哥常說，不夠強的先賣，賺錢的續抱。[第五十三輪](lin_round53_20261225.md)補好農曆年的漏洞後，正式策略用這條規則，一種補法四項標準剛好全過，另一種沒過。AI 名單又是事後整理的，很多本來就是後來大漲的公司，所以這輪換名單再驗。

"""
    first = table(["標準", "要達到", "結果", ""], [
        ["換隨機名單", "500 份至少八成變好", f"{pc(v.value['八成的隨機名單'])} 變好", mark(v.passed["八成的隨機名單"])],
        ["三個時期", "隨機名單的中位數都是正的", f"{'、'.join(signed(r.more[e]) for e in q.PERIODS)} 點", mark(v.passed["三個時期都是正的"])],
        ["事前選得出來的名單", "成交最大、漲最多的都變好", f"成交最大 {signed(ex['amount'])} 點，漲最多 {signed(ex['rise'])} 點", mark(v.passed["兩份事前名單"])],
        ["回檔", "都不深超過 1 點", "幾乎沒變", mark(v.passed["回檔沒有變深"])],
        ["別的門檻", "10%、15%、25%、30% 在 AI 名單都變好", f"每年多 {num(min(p.more[(str(w), q.FULL)] for w in q.OTHERS))} 到 {num(max(p.more[(str(w), q.FULL)] for w in q.OTHERS))} 點", mark(v.passed["別的門檻也行"])]]) + f"""

第五項過了，但不代表規則好：不管門檻訂多少，都會留住亞翔。

"""
    second = f"""## 二、AI 名單多賺的，從哪裡來？

{table(["每年報酬", "2012–16", "2017–23", "2024–26", "2017–26", "最大回檔，2017–26"], [["正式策略，全部賣", *[pc(p.cagr[("now", e)]) for e in SPANS], pc(p.mdd[("now", q.FULL)])], ["正式策略，留賺兩成的", *[pc(main.cagr[e]) for e in SPANS], pc(main.mdd[q.FULL])], ["隨機名單，全部賣", *[pc(r.now[e]) for e in SPANS], pc(r.now_mdd[q.FULL])], ["隨機名單，留賺兩成的", *[pc(r.kept[e]) for e in SPANS], pc(r.kept_mdd[q.FULL])]])}

- **主要就是 2023 年。** 那年全部賣賺 {y.now[2023]:.0f}%，留賺兩成的賺 {y["20"][2023]:.0f}%。
- **亞翔那一筆，就讓帳戶多賺大約 {best.effect:.0f}%。** 其他 {len(rest)} 筆加起來是 {signed(rest.effect.sum())}%，影響最大的一筆也只有 {num(rest.effect.abs().max())}%。
- **AI 名單的運氣排在前面。** 用同樣的方式比，AI 名單多賺的幅度贏過 {k.beaten[q.FULL]:.0f}% 的隨機名單。

## 三、猜測和限制

- **這次猜對了。** 我事前猜隨機名單大約一半變好，過不了八成。寫設計時，第五十三輪的另一種補法還沒算完，所以設計裡寫的是「翻成過關」。
- **大漲股很少，所以運氣很大。** 十年的成績可以由一檔股票決定，這也是前面各輪都要換名單、拿掉贏家再看的原因。
- **名單換了 500 份，大盤還是同一個。** 2012 年以來只有 92 次轉弱。
- **核對。** 正式策略的 {int(same.filter(like="accounts").sum().sum()):,} 個帳戶結果，和重跑的第四十五輪相同；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

**下一步：第五十六輪，突破要看多久以前的高點。** 兩輪說法不同：[第十三輪](lin_round13_20261221.md)用舊資料看，創三年新高的突破沒有比較好；[第五十二輪](lin_round52_20261225.md)看過結果後補查，創一年新高的比創 12 週新高的好。這次先訂標準，用補齊的資料再驗一次。

"""
    links = f"""[事前設計](lin_round55/design.md) · [上一輪]({prior}) · [五項標準](lin_round55/verdict.csv) · [正式策略](lin_round55/orders.csv) · [每種名單](lin_round55/summary.csv) · [每份名單](lin_round55/lists.csv) · [五組](lin_round55/groups.csv) · [每一筆差多少](lin_round55/credit.csv) · [逐年](lin_round55/years.csv) · [核對結果](lin_round55/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + second + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start + first) + parts(g) + MD.render(second + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    body = body.replace('<div class="scroll">', '<div class="scroll words">', 1)
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 55｜留下賺兩成以上的</title><style>'
                                       + STYLE + old.CSS + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
