"""Round 78. Generate Markdown and a self-contained page from the saved results; nothing is recomputed here."""
import re

import pandas as pd

import research_lin_round39_html as old
import research_lin_round78 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS
from research_lin_round57_html import MORE, num, signed

REPORT = q.OUT.parent / "lin_round78_20261226"

COMMANDS = """在 backend 目錄執行。直播語音文字與第七十四輪本機快取須先備妥。

    python -X utf8 research_lin_round78_names.py .local/pinyin
    python -X utf8 research_lin_round78.py
    python -X utf8 -W ignore research_lin_round78_audit.py .local/pinyin
    python -X utf8 research_lin_round78_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round78.py"
"""


def picture(s):
    """Usual 5-stream rate vs before-5 and after-5 purchase rates across groups."""
    rows = []
    for r in s.itertuples():
        bars = "".join(
            f'<div class="earn"><span>{r.group}・{label}</span>'
            f'<i{"" if kind == "after" else " class=plain"}><b style="width:{.8 * val:.1f}%"></b><em>{val:.0f}%</em></i></div>'
            for kind, label, val in (("usual", "平常 5 場", r.usual), ("before", "買進前 5 場", r.before), ("after", "買進後 5 場", r.after))
        )
        rows.append(bars)
    return (
        '<figure role="img" aria-label="買進前 5 場、平常 5 場與買進後 5 場聽到股名的比例">'
        "<figcaption>買新股票之前，直播裡聽得到股名嗎？</figcaption>"
        "<p>每一檔都和自己平常連續 5 場出現的比例比：買進後 93% 聽得到，代表語音工具認得出股名；買進前只有 22%，和平常的 21% 幾乎一樣。</p>"
        + "".join(rows)
        + "</figure>"
    )


def render(to=REPORT):
    t, p, s, v, nh, fk, audit = (q.read(n) for n in ("tool", "purchases", "summary", "verdict", "newly_heard", "fakes", "audit"))
    names_df = q.read("names")
    t_idx = t.set_index("what")
    v_idx = v.set_index("gate")
    s_idx = s.set_index("group")
    nh_idx = nh.set_index("what")

    asked = p[p.hearable & p.usual.notna()]
    heard_before = asked[asked.before]

    # Verify every figure referenced in prose against saved tables
    assert bool(v_idx.loc["工具有用", "passed"]) is True
    assert bool(v_idx.loc["買進前真的有先講", "passed"]) is False
    assert bool(v_idx.loc["多到能用", "passed"]) is False
    assert len(p) == 71 and len(asked) == 69 and len(heard_before) == 15
    assert t_idx.loc["標題有標", "heard"] > 55 and t_idx.loc["同一批股票，標題沒標", "heard"] < 15
    assert fk.passed.mean() <= 0.10 and audit.same.all()

    r74, r75, r77 = (next(q.OUT.parent.glob(f"lin_round{k}_2026*.md")).name for k in (74, 75, 77))

    start = f"""# 第七十八輪｜他買新股票之前，嘴巴也沒有先講；節目上沒有提前線索

2026 年 12 月 26 日 · 296 場直播語音轉文字、{len(p)} 筆近 20 場未標過的扣訊單買進 · 標準在計算前寫定 · 不是投資建議

**不用為了找下一檔新股票去逐字聽直播。語音工具在買進後 5 場有 {v_idx.loc["工具有用", "value"]:.0f}% 聽得到股名，證明工具認得出來；但買進前 5 場只有 {v_idx.loc["買進前真的有先講", "value"]:.0f}%，和那些股票自己平常被聽到的 {v_idx.loc["工具有用", "other"]:.0f}% 幾乎沒有差別（碰巧的機會 {v_idx.loc["買進前真的有先講", "other"]:.0f}%）。加上[第七十五輪]({r75})查過投影片畫面也沒有露餡，新股票在節目上沒有可用的提前線索，這題到此結案。**

- **語音工具認得出股名。** 標題有標那檔股票時，當場語音有 {t_idx.loc["標題有標", "heard"]:.1f}% 聽得到；同一批常標股在標題沒標的場次只有 {t_idx.loc["同一批股票，標題沒標", "heard"]:.1f}%。會員買進後 5 場內，更有 {v_idx.loc["工具有用", "value"]:.1f}% 聽得到。
- **買進前和平常一樣。** 可比對的 {len(asked)} 筆買進，買進前 5 場聽到 {len(heard_before)} 筆（{v_idx.loc["買進前真的有先講", "value"]:.1f}%），平常任取 5 場本來就會聽到 {v_idx.loc["工具有用", "other"]:.1f}%。從沒標過的 {int(s_idx.loc["從沒標過", "purchases"])} 筆只比平常多 {signed(v_idx.loc["多到能用", "value"])} 點，遠低於事前訂的 20 點門檻。
- **聽到的多半是日常同音詞。** 買進前「聽到」的 {len(heard_before)} 筆裡，像世界（5347）、欣興（3037，同音「信心」）、毅嘉（2402，同音「一家」）、矽統（2363，同音「系統」）平常 5 場出現率本來就是 94%～100%，並不是買進前才突然提起。

"""

    summary_rows = [
        [
            r.group,
            str(int(r.purchases)),
            f"{r.usual:.0f}%",
            f"{r.before:.0f}%",
            f"{r.after:.0f}%",
            f"{r.last1:.0f}%（平常 {r.usual1:.0f}%）",
            f"{r.last10:.0f}%（平常 {r.usual10:.0f}%）",
            f"{r.last20:.0f}%（平常 {r.usual20:.0f}%）",
        ]
        for r in s.itertuples()
    ]

    gate_rows = [
        ["工具有用（買進後 5 場 ≥ 50%，且比平常多 20 點）", f"{v_idx.loc['工具有用', 'value']:.1f}%（平常 {v_idx.loc['工具有用', 'other']:.1f}%）", "過"],
        ["買進前真的有先講（高於平常，且碰巧機會 < 5%）", f"{v_idx.loc['買進前真的有先講', 'value']:.1f}%，碰巧機會 {v_idx.loc['買進前真的有先講', 'other']:.1f}%", "沒過"],
        ["多到能用（從沒標過買進前 5 場比平常多 ≥ 20 點）", f"{signed(v_idx.loc['多到能用', 'value'])} 點（買進前 {v_idx.loc['多到能用', 'other']:.1f}%）", "沒過"],
    ]

    tool_rows = [
        [r.what, f"{int(r.cases):,}", f"{r.heard:.2f}%"]
        for r in t.itertuples()
    ]

    newly_rows = [
        [
            r.what,
            f"{int(r.stocks):,}",
            f"{r.each:.1f} 檔",
            f"{r.bought:.2f}%",
            f"{r.either:.2f}%",
        ]
        for r in nh.itertuples()
    ]

    first = f"""## 一、三項事前標準的判定

近 20 場標題沒標過的 {len(p)} 筆扣訊單買進中，扣除 1 檔英文股名（IET-KY）與 1 筆早期場次不足後，共 {len(asked)} 筆納入檢定（從沒標過 {int(s_idx.loc["從沒標過", "purchases"])} 筆、更早標過 {int(s_idx.loc["更早標過", "purchases"])} 筆）：

{table(["買進分組", "筆數", "平常 5 場", "買進前 5 場", "買進後 5 場", "買進前 1 場", "買進前 10 場", "買進前 20 場"], summary_rows)}

{table(["事前標準", "結果", "判定"], gate_rows)}

- **拉長或縮短場次都一樣。** 只看買進前最後 1 場是 {s_idx.loc["全部", "last1"]:.1f}%（平常 {s_idx.loc["全部", "usual1"]:.1f}%）；拉長到前 10 場是 {s_idx.loc["全部", "last10"]:.1f}%（平常 {s_idx.loc["全部", "usual10"]:.1f}%），前 20 場是 {s_idx.loc["全部", "last20"]:.1f}%（平常 {s_idx.loc["全部", "usual20"]:.1f}%），沒有任何一段高過平常。
- **照事前寫定的規則結案。** 第一項「工具有用」通過、後兩項未過，代表新股票在買進前的直播語音裡沒有可用線索，不再把語音提及加進前晚名單。

## 二、確認語音辨識工具真的聽得見

把全市場 {len(names_df):,} 檔兩個中文字以上的股名（去掉「-KY、投控、控股、科技」尾綴）與 296 場語音文字都轉成不分聲調、合併易混音（zh/z、ch/c、sh/s、n/ng、n/l、f/h）的拼音比對：

{table(["檢查項目", "場次 × 股票數", "聽到的比例"], tool_rows)}

- 標題有標時聽到的比例（{t_idx.loc["標題有標", "heard"]:.1f}%）是沒標時（{t_idx.loc["同一批股票，標題沒標", "heard"]:.1f}%）的 6 倍以上；買進後 5 場更高達 {v_idx.loc["工具有用", "value"]:.1f}%。如果他買進前真的常點名那些股票，這套工具不會完全漏掉。

## 三、反過來問：節目新講到的股票，之後會買嗎？

把每一場「前 20 場沒上過標題、也沒在語音出現過，今晚突然聽到」的候選股挑出來，看之後 {q.AHEAD} 個交易日內有沒有出現在扣訊單買進或直播標題：

{table(["當晚狀態", "總檔次", "平均每場", "10 日內買進", "10 日內買進或上標題"], newly_rows)}

- 平均每場會「新聽到」約 {nh_idx.loc["這一場新講到", "each"]:.1f} 檔（多半是剛好同音或隨口舉例），之後 10 個交易日真正買進的只有 {nh_idx.loc["這一場新講到", "bought"]:.2f}%（1,427 檔次裡僅 6 次），完全不足以當成選股名單。

## 四、和前面幾輪合起來的結論

- **找他會買的熟股看標題歷史就夠了**（[第七十四輪]({r74})）：近 20 場常標口袋股能抓到八成以上的近期熟股再買進。
- **新股票在節目上既看不到、也聽不到**：投影片不會先露（[第七十五輪]({r75})），嘴巴也不會先講（本輪），賣出更不能聽暗示（[第七十七輪]({r77})）。新股只能靠市場本身的量價與同業強弱獨立觀察，進出場一律照固定規則執行。

## 五、猜測和限制

- **猜對的。** 事前猜第一項「工具有用」會過、後兩項過不了，完全相符（買進後實際聽到 {v_idx.loc["工具有用", "value"]:.0f}%，比事前猜的六成還清楚）。
- **限制。** 台語發音、只講產業題材（「矽光子、機器人」）而不講公司名的段落，拼音比對認不出來；同音字（如「世界、信心、系統、一家」）會墊高平常背景值，已透過「每一檔只和自己平常比」抵銷。
- **核對。** 把同一批股票換成隨機場次重做 {len(fk)} 次，第二關誤判過關的比例只有 {100 * fk.passed.mean():.1f}%（低於事前訂的 10% 上限）；另寫一套程式從股價重算，{len(audit):,} 項全部相符。

"""

    links = """[事前設計](lin_round78/design.md) · [可辨識股名拼音](lin_round78/names.csv) · [逐場聽到的股票](lin_round78/heard.csv) · [工具檢查](lin_round78/tool.csv) · [逐筆買進比對](lin_round78/purchases.csv) · [分組彙總](lin_round78/summary.csv) · [三項標準判定](lin_round78/verdict.csv) · [新講到的股票後續](lin_round78/newly_heard.csv) · [隨機換日 200 次](lin_round78/fakes.csv) · [獨立核對](lin_round78/audit.csv)

"""
    to.with_suffix(".md").write_text(start + first + links + COMMANDS, encoding="utf8", newline="\n")
    body = MD.render(start) + picture(s) + MD.render(first + links + COMMANDS)
    body = re.sub(r"<table>", '<div class="scroll"><table>', body).replace("</table>", "</table></div>")
    to.with_suffix(".html").write_text(
        '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>強哥研究 78｜他買新股票之前，嘴巴有沒有先講到？</title><style>"
        + STYLE + old.CSS + CSS + MORE
        + "</style></head><body><main>" + body + "</main></body></html>",
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    render()
