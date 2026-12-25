"""Round 73. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import pandas as pd

import research_lin_round39_html as old
import research_lin_round73 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, signed
from research_lin_round64_html import THREE

REPORT = q.OUT.parent / "lin_round73_20261225"
LOW, HIGH, TICKS = -4., 4., (-3, 0, 3)

COMMANDS = """在 backend 目錄執行，須先執行第七十一輪的 fetch。

    python -X utf8 research_lin_round73.py
    python -X utf8 research_lin_round73_audit.py
    python -X utf8 research_lin_round73_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round73.py"
"""


def picture(c):
    """Mean gain of twenty days after every pattern, and after comparable days."""
    at = lambda x: f"{100 * (x - LOW) / (HIGH - LOW):.1f}%"
    grid, out = "".join(f'<u{"" if x else " class=zero"} style="left:{at(x)}"></u>' for x in TICKS), []
    for r in c.itertuples():
        bars = ""
        for v, tag in ((r.mean, ""), (r.usual, "other")):
            assert LOW < v < HIGH
            a, b = sorted((v, 0.))
            bars += f'<s class="{tag}" style="left:{at(a)};width:calc({at(b)} - {at(a)})"></s><em class="{tag}" style="left:{at(v)}"></em>'
        out.append(f'<div class="row" title="{q.NAMES[r.pattern]}：之後平均 {signed(r.mean)}%，同樣漲跌的日子 {signed(r.usual)}%"><span>{q.NAMES[r.pattern].split("，")[0]}（{"漲" if r.says > 0 else "跌"}）</span><i>{grid}{bars}</i><b><span>{signed(r.mean)}%</span><span>{signed(r.usual)}%</span></b></div>')
    axis = "".join(f'<small style="left:{at(x)}">{signed(x, 0) + "%" if x else 0}</small>' for x in TICKS)
    return ('<figure class="rows" role="img" aria-label="八種大盤 K 線出現後 20 個交易日的平均漲跌"><figcaption>大盤出現這種 K 線以後，20 個交易日平均漲多少？</figcaption>'
            '<p>加權指數，1999 到 2026 年。藍色是出現 K 線之後，橘色是同一年、三天漲跌差不多的日子。括號是他說的方向。</p>'
            + "".join(out) + f'<div class="row head"><span></span><i>{axis}</i><b></b></div></figure>')


def claim_rows(c):
    return [[q.NAMES[r.pattern], "漲" if r.says > 0 else "跌", f"{r.as_said}／{r.times}", f"{signed(r.mean)}%", f"{signed(r.usual)}%", f"{num(100 * r.right)}%", r.answer] for r in c.itertuples()]


def named_rows(n, c):
    c, show = c.set_index("pattern"), lambda v: f"{signed(v)}%" if v == v else "還沒滿"
    return [[str(r.day.date()), q.NAMES[r.pattern].split("，")[0], show(r.after_5), show(r.after_20), show(r.after_60), f"{signed(c.loc[r.pattern, 'mean'])}%"] for r in n.sort_values("day").itertuples()]


def extra_rows(x):
    x = x.set_index(["pattern", "name"])
    return [[q.NAMES[k].split("，")[0], *[f"{signed(x.loc[(k, n), 'mean'])}%（{signed(x.loc[(k, n), 'usual'])}%）" for n in ("抱 5 天", "抱 60 天", "1999–2011 年", "2012–2026 年")]] for k in q.NAMES]


def render(to=REPORT):
    claims, together, fake, each, named, extra, audit = (q.read(n) for n in ("claims", "together", "fake", "each_time", "named", "extra", "audit"))
    named["day"] = pd.to_datetime(named.day)
    c, n, x, t = claims.set_index("pattern"), named.set_index("pattern"), extra.set_index(["pattern", "name"]), together.iloc[0]
    up = [k for k, s in q.SIGN.items() if s > 0]

    # every sentence below is checked here against the saved tables
    assert set(claims.answer) == {"看不出來"} and t.answer == "看不出來" and t.right > .1 and named.found.all() and audit.same.all()
    assert fake[fake.pattern != "all"].right.max() <= 1.5 and fake.set_index("pattern").right["all"] <= 6
    assert (n.loc[["eats", "jumps", "flat", "cross"], "after_20"] > 10).all() and n.after_20["tee"] < 0 and n.after_60["tee"] < -20 and c["mean"][up].max() < 3.5
    assert abs(c["mean"]["tee"] - c.usual["tee"]) < .05 and c["mean"]["jumps"] > c.usual["jumps"] + 2 and c.right.idxmin() == "eats" and .02 < c.right["eats"] < .03 and (c["mean"][["sandwich", "star"]] > c.usual[["sandwich", "star"]]).all() and (c["mean"][["sandwich", "star"]] > 0).all() and c["mean"]["island"] < c.usual["island"] < 0
    assert x.loc[("flat", "抱 5 天"), "right"] < .005 and x.right.drop([("flat", "抱 5 天"), ("flat", "抱 1 天"), ("jumps", "2012–2026 年")]).min() > .03

    r15, r31 = (next(q.OUT.parent.glob(f"lin_round{k}_2026*.md")).name for k in (15, 31))
    said = "https://www.youtube.com/watch?v={}&t={}s"
    start = f"""# 第七十三輪｜強哥喊過的八種大盤 K 線，全部算進去，沒有一種看得出準

2026 年 12 月 25 日 · 加權指數，1999 年 1 月到 2026 年 12 月 24 日 · 標準在計算前寫定 · 不是投資建議

**他在節目上列出來的，大多是喊完就大漲的那幾次。把同一種 K 線 27 年來每一次都算進去，八種都看不出比「同樣漲跌三天的日子」更準。大盤 K 線不放進規則。**

- **喊對的那幾次很漂亮。** 今年 4 月 1 日一紅吃三黑，之後 20 個交易日漲 {num(n.after_20["eats"])}%；去年 12 月三級跳漲 {num(n.after_20["jumps"])}%，5 月 21 日平頭紅漲 {num(n.after_20["flat"])}%，7 月 30 日低檔十字漲 {num(n.after_20["cross"])}%。
- **每一次都算，就平凡了。** 一紅吃三黑 27 年出現 {c.times["eats"]} 次，之後平均漲 {num(c["mean"]["eats"])}%，{c.as_said["eats"]} 次漲。這是八種裡最好的，隨便挑也有 {num(100 * c.right["eats"])}% 的機會達到，沒過事前訂的 1%。
- **說會跌的沒有跌。** 兩黑夾一紅、高檔流星之後，大盤平均還是漲 {num(c["mean"]["sandwich"])}% 和 {num(c["mean"]["star"])}%。
- **八種合在一起看也一樣。** 照他說的方向，平均只比隨便挑多 {num(t.gap)} 個百分點，碰巧的機會有 {num(100 * t.right, 0)}%。

"""
    first = f"""## 一、他說了什麼，怎麼測

- **原話的意思。** 技術指標都落後，看大盤 K 線就好。10 月 6 日他把喊過的一次列出來（[直播片段]({said.format("AdE_lDHgvWk", 1070)})）；12 月 7 日說兩黑夾一紅是空方型態（[直播片段]({said.format("sRJWJk0753I", 217)})）；12 月 14 日說低檔島狀反轉、底部浮現（[直播片段]({said.format("Xuaj8uIBNqY", 1099)})）；11 月 13 日說流星代表上面有賣壓（[直播片段]({said.format("WDbkyvhpM-4", 1024)})）。
- **定義對準他點名的日子。** 他列的六天，程式全部抓得到。12 月 14 日的島狀反轉，後面那個跳空還沒出現，嚴格來說不算。
- **怎麼比。** 每一次量隔天開盤到第 20 個交易日收盤，和「同一年、過去 3 天漲跌差不多」的日子比，重複隨便挑 10,000 次。一次看八句，隨便挑也能達到的機會不到 1%，才算說對了。
- **以前測過個股。** [第十五]({r15})、[三十一輪]({r31})測過個股的這類 K 線，都沒有用；大盤當時沒有開高低資料。

## 二、每一次都算進去

{table(["大盤 K 線", "他說的方向", "照他說的走", "之後 20 天平均", "同樣漲跌的日子", "隨便挑也能達到的機會", "這句話"], claim_rows(claims))}

- **低檔島狀反轉反而偏弱。** {c.times["island"]} 次裡只有 {c.as_said["island"]} 次漲，平均 {signed(c["mean"]["island"])}%，不過也還沒到能說「說反了」的程度。
- **三級跳次數太少。** 27 年只有 {c.times["jumps"]} 次，{c.as_said["jumps"]} 次漲，看不出是不是碰巧。

## 三、他點名的那幾次

{table(["日期", "K 線", "之後 5 天", "之後 20 天", "之後 60 天", "這種 K 線每次平均，20 天"], named_rows(named, claims))}

- 他列的多半是今年的大多頭。同一段時間，不管有沒有出現 K 線，大盤都在大漲；所以要和同一年的日子比，才公平。
- 9 月 24 日 T 字線他說「上漲確立」，5 天內漲 {num(n.after_5["tee"])}%，但 60 天後跌了 {num(-n.after_60["tee"])}%。

## 四、換個算法

{table(["括號是同樣漲跌的日子", "抱 5 天", "抱 60 天", "1999–2011 年", "2012–2026 年"], extra_rows(extra))}

- **唯一比較像的是平頭紅 K，而且只有短線。** 之後 5 天平均漲 {num(x.loc[("flat", "抱 5 天"), "mean"])}%，同樣漲跌的日子是 {signed(x.loc[("flat", "抱 5 天"), "usual"])}%。這是看完結果才從 40 種算法裡挑出來的，而且我們的規則一抱就是幾十天，用不到，只留作紀錄。

## 五、猜測和限制

- **猜對的。** 八種都看不出來；創高 T 字線之後平均漲 {num(c["mean"]["tee"])}%，但同樣漲跌的日子也漲 {num(c.usual["tee"])}%。**猜錯的。** 原本以為三級跳也是這樣，結果之後漲 {num(c["mean"]["jumps"])}%，同樣漲跌的日子只有 {num(c.usual["jumps"])}%；不過只有 {c.times["jumps"]} 次，不能當真。
- **決定。** 沒有一種說對，照事前寫定的做法，不放進帳戶測，型態定義也不再換數字重測。大盤的 K 線題目到這裡結束；長下影線（地樁線）在第七十一輪另外寫。
- **限制。** 早年的開盤指數常常很接近前一天收盤，跳空和 T 字線會比較少。加權指數不含股息。字幕是自動翻譯，型態名字照中文標題還原。
- **核對。** 1,000 個假世界裡，單獨一種誤判「說對了」的比例最高 {num(fake[fake.pattern != "all"].right.max())}%，合起來 {num(fake.set_index("pattern").right["all"])}%，都沒有超過事前訂的 1.5% 和 6%。開高低收在第七十一輪和資料庫、證交所核對過。另寫一套程式從股價重算，{len(audit):,} 項全部相符。

"""
    links = """[事前設計](lin_round73/design.md) · [八個說法](lin_round73/claims.csv) · [合起來](lin_round73/together.csv) · [假世界](lin_round73/fake.csv) · [每一次](lin_round73/each_time.csv) · [他點名的](lin_round73/named.csv) · [換個算法](lin_round73/extra.csv) · [獨立核對](lin_round73/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(claims) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                       "<title>強哥研究 73｜八種大盤 K 線準不準？</title><style>" + STYLE + old.CSS + CSS + MORE + THREE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
