"""Round 77. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import pandas as pd

import research_lin_round39_html as old
import research_lin_round77 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, signed

REPORT = q.OUT.parent / "lin_round77_20261226"
KINDS = dict(basket="他標的股票", index="大盤")
BY_EYE = (11, 5, 4)                                                                # the twenty random pieces, read by eye: he sells or tells others to; others sell; something else

COMMANDS = """在 backend 目錄執行。直播文字、第七十一輪和第七十四輪的資料只放在本機，須先備妥。

    python -X utf8 research_lin_round77_hear.py <語音辨識資料夾> .local/lin_said
    python -X utf8 research_lin_round77.py
    python -X utf8 research_lin_round77_audit.py
    python -X utf8 research_lin_round77_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round77.py"
"""


def date(d):
    return f"{d.year}/{d.month}/{d.day}"


def watch(video, second, words):
    return f"[{words}](https://www.youtube.com/watch?v={video}&t={second}s)"


def picture(b):
    """The place of every evening of a sale; 50 is an ordinary evening."""
    bars = "".join(f'<div class="earn"><span>{r.day.year}/{r.day.month}/{r.day.day}</span><i{"" if r.place >= q.MANY else " class=plain"}><b style="width:{.8 * r.place:.1f}%"></b><em>{r.place:.0f}</em></i></div>' for r in b.itertuples())
    return ('<figure role="img" aria-label="每個賣出日的晚上，賣的話排在前 60 場的第幾名，50 是平常"><figcaption>賣出那晚，講賣的話有比較多嗎？</figcaption>'
            f'<p>和之前 60 場比：100 最多，50 是平常，{q.MANY} 以上算特別多。</p>{bars}</figure>')


def render(to=REPORT):
    h, j, w, x, e, f, cap, audit = (q.read(n) for n in ("heard", "judged", "words", "states", "evenings", "fakes", "captioned", "audit"))
    b, h, j = q.read("by_sale", parse_dates=["day", "stream", "shown"]), h.set_index("gate"), j.set_index(["kind", "gate"])
    ways = q.read("ways")
    known, that_night = b[b.place.notna()], b.shown == b.stream
    more, clear, many = h.loc["那晚講得比較多"], h.loc["夠明顯"], e[e.many]
    rest, sell = e[~e.many & e.place.notna()], w[w.group == "賣"].set_index("word").times
    days = (b.shown - b.day).dt.days                                               # from the sale to the slide that tells it
    when = lambda n: "當天" if n == 0 else "隔天" if n == 1 else f"{n} 天後"

    # every sentence below is checked here against the saved tables
    assert more.passed and not clear.passed and not j.passed["basket", "比較弱"] and not j.passed["index", "比較弱"] and not j.passed["basket", "前後都一樣"] and not j.passed["index", "前後都一樣"]
    assert len(b) == 14 and len(known) == 13 and b.place.isna()[0] and (known.place >= q.MANY).sum() == 5 and (known.place < 50).sum() == 2
    assert that_night.sum() == 9 and known.place[that_night].mean() > known.place[~that_night].mean() + 10 and (days[~that_night] > 0).all() and ((days == 1) | (days == 0) | (days >= 4)).all()
    assert j.value["basket", "比較弱"] > 0 and j.value["index", "比較弱"] > 0 and sell["调节"] > .5 * sell.sum()
    assert (x.d20 < 0).sum() == x.d20.notna().sum() - 1 and x.r20.median() > 15 and x.d0.median() < -2 and (x.high20 > -1e-9).sum() == len(x) / 2
    assert (cap.fit > cap.next_best).all() and sum(BY_EYE) == 20 and audit.same.all() and max(f.heard.mean(), f.basket.mean(), f["index"].mean()) <= .1 and (x.d0 < 0).mean() > .8 and ways.chance.min() > 2.5
    r50, r64 = (next(q.OUT.parent.glob(f"lin_round{k}_2026*.md")).name for k in (50, 64))
    start = f"""# 第七十七輪｜他賣股票那晚，賣的話多一點，但不能當出場提醒

2026 年 12 月 26 日 · {len(e)} 場直播全部轉成文字，2025 年 3 月到 2026 年 12 月 · 標準在計算前寫定 · 不是投資建議

**出場不要靠聽節目暗示。會員賣股票那晚，他講「調節、獲利出」這類話確實比平常多，但 {len(known)} 次裡只有 {(known.place >= q.MANY).sum()} 次特別明顯；而且這類話特別多的晚上之後，股票和大盤都沒有比較弱。**

- **聽得出一點，不夠可靠。** 和之前 60 場比，賣出那晚平均排在 {more.value:.0f}（50 是平常，100 最多）。碰巧的機會大約 {num(more.other, 0)}%。
- **講得多不代表要跌。** 特別多的晚上有 {len(many)} 場。之後 10 個交易日，他標的股票比其他晚上多 {num(j.value["basket", "比較弱"])} 點，大盤多 {num(j.value["index", "比較弱"])} 點，方向和「該跑了」相反。
- **不少賣出很快就公開了。** 查得到日期的 {len(b)} 次賣出，{(days == 0).sum()} 次當天晚上就在節目上秀出來，{(days == 1).sum()} 次隔天，另外 {(days > 1).sum()} 次隔了 {days[days > 1].min()} 到 {days.max()} 天。

"""
    first = f"""## 一、會員賣出那天晚上，聽得出來嗎？

「賣的話」包括調節、落袋、獲利出、出一半、停利、賣掉等 {len(q.SELL)} 種說法。整段歷史共講了 {sell.sum():,.0f} 次，一半以上是「調節」。名次看賣出當天那一場，當天沒播就看下一場。

{table(["會員賣出", "那晚講了幾次", "名次（50 是平常）", "哪天公開"], [[f"{date(r.day)} {r.what}", f"{r.sell} 次", "—" if pd.isna(r.place) else f"{r.place:.0f}", when((r.shown - r.day).days)] for r in b.itertuples()])}

{table(["事前標準", "結果", "判定"], [["平均名次高於 50，而且碰巧的機會不到 5%", f"{more.value:.0f}，{num(more.other)}%", "過"], [f"至少一半的賣出日，名次在 {q.MANY} 以上", f"{len(known)} 次裡 {(known.place >= q.MANY).sum()} 次，{clear.value:.0f}%", "沒過"]])}

- **比較好認的，多半是他直接講出來的。** 那一場就秀出賣出訊息的 {that_night[b.place.notna()].sum()} 次，平均名次 {known.place[that_night].mean():.0f}；那一場還沒秀的 {(~that_night).sum()} 次，平均只有 {known.place[~that_night].mean():.0f}。這個分法是看完結果才做的，只能參考。
- **沒秀出來的賣出，這裡看不到。** 賣出日只能從投影片找，他完全沒提過的賣出不在表裡，所以實際上可能更難聽出來。
- **第一次賣出沒有名次。** 2025 年 7 月 4 日之前的直播不到 {q.LEAST} 場，沒得比，不列入計算。

## 二、講得特別多的晚上，之後真的比較弱嗎？

隔天開盤算到第 10 個交易日收盤，「特別多的晚上」減「其他晚上」：

{table(["", "特別多的晚上", "其他晚上", "差幾點", "碰巧的機會", "前半段", "後半段", "判定"], [[name, f"{signed(many[k].mean())}%", f"{signed(rest[k].mean())}%", signed(j.value[k, "比較弱"]), f"{j.other[k, '比較弱']:.0f}%", signed(j.value[k, "前後都一樣"]), signed(j.other[k, "前後都一樣"]), "沒過"] for k, name in KINDS.items()])}

「他標的股票」已經減掉同期全部候選股的平均。要小於 0，才代表講得多之後真的比較弱。

- **兩個都不是負的。** 換成 5 天、20 天，或改看「追高、過熱、乖離、套牢」這類提醒小心的話，也沒有可靠的差別。
- **可能的原因：** 他多半在股票大漲之後調節（見第三節），不一定是看壞才講。

## 三、他都在什麼時候賣？

{len(x)} 筆有股票名稱的賣出：

{table(["", "一半的情況"], [["賣出前 20 個交易日", f"已經漲 {num(x.r20.median(), 0)}% 以上"], ["賣出前 5 個交易日", f"已經漲 {num(x.r5.median(), 0)}% 以上"], ["當天開盤到收盤", f"跌 {num(-x.d0.median(), 0)}% 以上"], ["當天開盤到 20 個交易日後", f"跌 {num(-x.d20.median(), 0)}% 以上"]])}

- **他賣在強勢時。** {len(x)} 筆裡有 {(x.high20 > -1e-9).sum()} 筆，賣出前一天的收盤是 20 天來最高。賣出當天，{(x.d0 < 0).sum()} 筆從開盤跌到收盤，等晚上聽到節目已經慢了。
- **不能說他很會賣。** 之後看得到 20 天的 {x.d20.notna().sum()} 筆，{(x.d20 < 0).sum()} 筆都跌，但這是他挑過才秀的，全是漂亮的單子。
- **他講過的理由，大致有四種。** 隔日沖大戶進場（{watch("GAiJQ-vjbm8", 320, "2026/1/28 矽統")}）；太多人討論、跟單（{watch("9mfzKWeKQo8", 140, "2026/8/14")}）；成交爆出天量（{watch("MY2raXdXDJE", 280, "2025/10/7")}）；加碼單成本高，先賣加碼的，原本的留著（{watch("9mfzKWeKQo8", 720, "2026/8/14")}）。

## 四、所以怎麼做？

- **出場照自己的規則。** 跌 20% 停損；收盤比買進後最高的收盤價低 15%，隔天賣；加權和電子股平均都跌破季線，隔天全賣。
- **不要因為他說「適度調節」就跟著賣。** 先賣一半的做法在[第六十四輪]({r64})測過，會砍掉大飆股。
- **他公開說賣了哪一檔，可以當參考，不能當訊號。** 標題不再標那一檔，也不代表他賣了（[第五十輪]({r50})）。

## 五、猜測和限制

- **猜對的。** 計算前猜平均名次六、七成，第一項過、第二項不過，之後看不出比較弱，都對。
- **文字品質普通。** 語音辨識會聽錯，尤其是股名和台語。隨機抽 20 段「賣的話」用眼睛讀：{BY_EYE[0]} 段是他自己賣或叫人賣，{BY_EYE[1]} 段在講別人賣，{BY_EYE[2]} 段是教系統設定或聽錯。
- **次數很少。** 賣出日只有 {len(b)} 天，全是賺錢的單子，賠錢出場的看不到。
- **沒有放錯場。** {len(cap)} 場有 YouTube 字幕可以對，每一場提到的數字都和自己的字幕最像。
- **改過一個錯。** 第一次跑的時候，沒有名次的第一次賣出被誤接到最後一場，平均名次算成 67；拿掉後是 {more.value:.0f}，判定一樣。
- **核對。** 隨機打亂的分數做 {len(f)} 次，三題過關的都不到一成；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

"""
    links = """[事前設計](lin_round77/design.md) · [賣出日](lin_round77/sells.csv) · [每場講了幾次](lin_round77/counts.csv) · [每場的名次和之後漲跌](lin_round77/evenings.csv) · [每個賣出日](lin_round77/by_sale.csv) · [第一題判定](lin_round77/heard.csv) · [第二題判定](lin_round77/judged.csv) · [換天數和說法](lin_round77/ways.csv) · [賣出時的樣子](lin_round77/states.csv) · [各種說法](lin_round77/words.csv) · [和字幕對照](lin_round77/captioned.csv) · [打亂 200 次](lin_round77/fakes.csv) · [獨立核對](lin_round77/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(known) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                       "<title>強哥研究 77｜他賣股票那晚，節目聽得出來嗎？</title><style>" + STYLE + old.CSS + CSS + MORE + "</style></head><body><main>" + body + "</main></body></html>", encoding="utf8", newline="\n")


if __name__ == "__main__":
    render()
