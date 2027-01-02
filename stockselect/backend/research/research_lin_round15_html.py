"""Build the round 15 offline report from the checked CSVs."""
from markdown_it import MarkdownIt
import pandas as pd

from research_lin_round15 import OUT, NAMES, ALL, PERIODS, BEAR, STEPS

REPORT = OUT.parent / "lin_round15_20261221"
PATTERNS = [k for k in NAMES if k[0] in "STR"]


def fmt(x, scale=100, places=2):
    return "—" if pd.isna(x) else f"{scale*x:+.{places}f}"


def table(header, rows):
    lines = [header, ["---"] + ["---:"]*(len(header)-1), *rows]
    return "\n".join("| " + " | ".join(map(str, row)) + " |" for row in lines)


def report():
    def read(file):
        return pd.read_csv(OUT / (file+".csv")).set_index(["period", "code", "hold"])
    s, e, m = read("stocks_summary"), read("etf_summary"), read("matched")
    verdict = pd.read_csv(OUT / "stocks_verdict.csv").set_index("code")
    assert not verdict.passed.any(), "Results changed. Review narrative before publication."
    keys = ["S1", "S2", "T1", "T2"]
    timing, rows, stairs, peers, market = [], [], [], [], []
    for k in keys:
        a = s.loc[ALL, k, 5]
        timing.append([NAMES[k], f"{a.signals:,}", fmt(a.gap), fmt(a.excess), fmt(a.raw, places=3)])
    for k in PATTERNS:
        a = s.loc[ALL, k, 5]
        name = k + " " + NAMES[k]
        rows.append([name, "空" if k in BEAR else "多", f"{a.days:,}",
                     *[fmt(s.loc[(p, k, 5), "excess"]) for p in PERIODS], fmt(a.excess),
                     fmt(a.t, 1), fmt(a.nw, 1)])
        if e.loc[(ALL, k, 5), "days"]:
            market.append([name, int(e.loc[(ALL, k, 5), "days"]),
                           *[fmt(e.loc[(p, k, 5), "excess"]) for p in [*PERIODS, ALL]]])
    for label, steps in STEPS.items():
        for i, k in enumerate(steps, 1):
            a = s.loc[ALL, k, 5]
            stairs.append([f"{label} {i} · {NAMES[k]}", f"{a.signals:,}", f"{a.days:,}",
                           *[fmt(s.loc[(p, k, 5), "excess"]) for p in [*PERIODS, ALL]],
                           f"{a.positive:.1%}"])
    for k in ["S1", "S2", "S3", "T3"]:
        a = m.loc[ALL, k, 5]
        peers.append([NAMES[k], f"{a.signals:,}", f"{a.days:,}", fmt(s.loc[(ALL,k,5), "excess"], places=3),
                      fmt(a.excess, places=3), fmt(a.nw, 1)])
    return f"""# K 棒的強弱能延續到進場後嗎？

**第十五輪 · 台灣電子股與 0050 · 2012 年至 2026 年 12 月 18 日**

光頭長紅的強勢主要出現在隔天開盤前。從隔天開盤開始算，持有五日的平均報酬接近零，落後同期電子股約 0.31 個百分點。**17 種日 K 型態無一通過預定的五日方向與強度檢驗**，多等一至兩根確認也沒有穩定改善。選股規則維持原樣。

## 01　把隔夜跳空和進場後的表現拆開

以同一批訊號計算。相對差距以百分點表示，正值代表領先同日合格電子股。最後一欄是型態組本身的平均報酬，單位為 %。

{table(["型態","訊號筆數","收盤至次日開盤差距","開盤後五日差距","五日報酬 %"], timing)}

以光頭長紅為例，三個時期的隔夜差距都為正，開盤後五日都為負。看到收盤才下決定，隔天開盤買進時已經錯過這段跳空。破前低後的五日正差距也不能直接解讀為抄底策略，尚未扣交易成本。

## 02　單根、雙根和三根的完整結果

以下是五日相對報酬，單位為百分點。先對同一天出現訊號的股票取平均，再讓每個訊號日權重相同。三段方向都要符合原先預期，且全期偏多 t ≥ 3 或偏空 t ≤ −3 才算通過。末欄另外校正連續訊號的五日持有期重疊。

{table(["型態","預期","日數",*PERIODS,"全期","t","校正 t"], rows)}

僅高檔烏雲蓋頂在三段都符合預期，平均落後 0.46 個百分點，t 約 −1.46，未達門檻。晨星只有 57 個訊號日，分期結果容易受少數事件影響。R5 的名稱沿用直播說法，實際上需要四根 K 棒。看到結果才把多空反過來解讀，會產生新的假設，需用新資料檢驗。

## 03　多等一根，轉折更可靠嗎？

低檔錘子之後要求收盤過前高，高檔流星之後要求收盤破前低，第三根須再次確認。每層都從確認後的次一交易日開盤起算。末欄是當日訊號組領先電子股的日期占比。

{table(["確認進度","訊號筆數","日數",*PERIODS,"全期","領先日占比"], stairs)}

底部第二根縮小了落後幅度，到了第三根卻落後更多。頭部連破兩次低點後仍平均領先電子股。各層留下的股票和進場日都不同，這項比較只能回答依各自規則進場後的表現，無法分離等待本身的效果。

## 04　同日相似股票對照（事後探索）

把長紅、長黑與漲跌幅和實體大小相近的同色長 K 比較。錘子和吞噬則要求同樣低檔、近期走勢和當日漲跌相近，並限制振幅或前黑後紅條件。對照組排除型態本身，找不到對照的訊號不參與配對。

{table(["型態","可配對筆數","日數","全樣本對電子股","配對後差距","校正 t"], peers)}

四組配對後的校正 t 絕對值均小於 1。低檔多頭吞噬與相似的低檔前黑後紅組相差不到 0.01 個百分點。比較基準和可用樣本都改變了，無法將原始差距歸因於吞噬本身。

## 05　0050 的結果能代表大盤嗎？

加權指數快照只有收盤價，因此用 0050 作近似觀察。此表扣除各段 0050 所有可用日期的五日平均報酬，僅列有樣本的型態。破折號代表該段沒有訊號。

{table(["型態","日數",*PERIODS,"全期"], market)}

高檔兩黑夾一紅的三段方向均偏空，全期只有 56 日。0050 和個股結果並不相同，這裡僅作描述。分割停牌的五個交易日保留缺值，依據[證交所公告](https://www.twse.com.tw/zh/ETFortune/announcement?company=A00005&date=20250617&fund=0050&seq=1&type=other)。

## 方法與範圍

- 使用兩份本機還原日線快照，個股要求近 20 日均成交額至少 2,000 萬元。前 60 日價格區間的相對位置在型態開始前量測。分段邊界與缺開盤價樣本不跨越、不補值。
- 第 t 日收盤確認，第 t+1 日開盤進場，第 t+6 日開盤結算。報酬為未扣成本的歷史平均，不保證漲跌停時能成交。產業分類沿用研究快照，可能有存活者偏差。時間分段沿用既有資料，沒有新的樣本外期間。
- 此處只測固定定義的日 K。直播中的量能、支撐壓力與大盤位置組合，以及現行策略的 12 週突破，都未在本輪一起測試。
- [完整型態與事前判準](lin_round15/design.md) · [個股明細](lin_round15/stocks_summary.csv) · [配對比較](lin_round15/matched.csv) · [0050 明細](lin_round15/etf_summary.csv)。CSV 的 hold 為 0 代表隔夜，另列 1、5、20 日。raw、gap、excess 為小數，gap 只用該持有期可評估的樣本。
"""


STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f3f6f6;color:#173347;font:16px/1.8 'Microsoft JhengHei',sans-serif}
main{max-width:1120px;margin:auto;background:white;padding:clamp(16px,5vw,62px);border-top:7px solid #126961}
h1{line-height:1.35;margin:0;letter-spacing:.02em;font-size:clamp(25px,4vw,39px)}
h1+p,a{color:#09675f}h1+p+p{background:#e8f4f1;padding:18px 22px;border-left:4px solid #126961}
h2{margin:2em 0 .5em;border-top:1px solid #c4d3d7;padding-top:1em;font-size:1.28em}
div{overflow:auto}table{border-collapse:collapse;width:100%;font:14px/1.6 'Microsoft JhengHei',sans-serif;
font-variant-numeric:tabular-nums;white-space:nowrap}td,th{padding:8px 11px;border-bottom:1px solid #e1eaee}
th{background:#173347;color:white}td:first-child,th:first-child{text-align:left;position:sticky;left:0}
td:first-child{background:white;font-weight:bold}tr:nth-child(even) td{background:#f4f8fa}
td.pos{color:#006961}td.neg{color:#a23826}tbody tr:hover td{background:#fcf2d9}
@media print{main{padding:0}body{font-size:12px}table{font-size:10px}td,th{padding:3px}h2{break-after:avoid}tr{break-inside:avoid}}
"""


def build():
    md = report()
    REPORT.with_suffix(".md").write_text(md, encoding="utf-8")
    html = MarkdownIt().enable("table").render(md)
    html = html.replace("<table>", "<div><table>").replace("</table>", "</table></div>")
    for sign, cls in [("+", "pos"), ("-", "neg")]:
        html = html.replace('<td style="text-align:right">'+sign,
                            f'<td class="{cls}" style="text-align:right">'+sign)
    REPORT.with_suffix(".html").write_text(
        '<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>第十五輪｜K 棒的強弱能延續到進場後嗎？</title>'
        f'<style>{STYLE}</style><main>{html}</main></html>', encoding="utf-8")


if __name__ == "__main__":
    build()

