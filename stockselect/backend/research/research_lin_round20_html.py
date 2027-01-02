"""Render the frozen Round 20 comparison and interactive offline tables."""
from markdown_it import MarkdownIt
import pandas as pd

from research_lin_round20 import OUT, POOLS, RULES, FULL, SEGS

REPORT = OUT.parent / "lin_round20_20261222"
LABEL = dict(B="營收基準", Q="營收＋控盤", R="營收＋同日等量隨機", P="營收＋低乖離優先",
             QP="控盤後低乖離優先", N="取消營收", NQ="取消營收、保留控盤",
             M="控盤後限融資減少", MP="控盤後融資減少優先",
             OB="開盤測試・基準", OQ="開盤測試・控盤", OQP="開盤測試・控盤＋低乖離")
TITLE = dict(tech="電子九業", market="跨產業")


def table(head, rows):
    def line(vals):
        return "| " + " | ".join(map(str, vals)) + " |"
    return "\n".join([line(head), line(["---"] + ["---:"] * (len(head)-1)), *map(line, rows)])


def load(name):
    return pd.read_csv(OUT / (name + ".csv"))


def accounts(pool, seg):
    df = load("accounts")
    d = df[(df.pool == pool) & (df.segment == seg)].set_index("variant")
    ref = pd.read_csv(OUT.parent / "lin_round12" / "benchmark.csv").set_index("segment").loc[seg]
    rows = []
    for v in RULES:
        if v in d.index:
            x = d.loc[v]
            rows.append([v + " " + LABEL[v], f"{x.cagr:.2f}%", f"{x.mdd:.2f}%", f"{x.sharpe:.2f}", f"{x.entries:g}"])
    rows.append(["0050 含息", f"{ref.cagr:.2f}%", f"{ref.mdd:.2f}%", f"{ref.sharpe:.2f}", "—"])
    return table(["方案", "年化", "最大回檔", "夏普", "進場筆數"], rows)


def comparisons(pool):
    df = load("paired")
    rows = []
    for (v, b), block in df[df.pool == pool].groupby(["variant", "base"], sort=False):
        f = block.set_index("segment")
        x = f.loc[FULL]
        rows.append([v + " − " + b, *[f"{f.loc[s].gain:+.2f}" for s in SEGS],
                     f"{x.beat:.1f}%", f"{x.risk:+.2f}"])
    return table(["方案差", *SEGS, "全段勝出", "回檔改善"], rows)


def history():
    df = load("annual").pivot(index="year", columns=["pool", "variant"], values="total")
    ref = pd.read_csv(OUT.parent / "lin_round14" / "annual.csv", dtype={"variant": str})
    ref = ref[ref.variant == "0050"].set_index("year").total
    rows = [[y, *[f"{df.loc[y,(p,v)]:+.2f}" for p in POOLS for v in ("B", "Q", "QP")],
             f"{ref.loc[y]:+.2f}"] for y in df.index]
    return table(["年度", "電子 B", "電子 Q", "電子 QP", "跨業 B", "跨業 Q", "跨業 QP", "0050"], rows)


def build():
    md = """# 拿掉 AI 名單，週線突破還能怎麼挑？

強哥選股研究・第二十輪　｜　2026-12-22　｜　歷史資料截至 2026-12-18

**電子股先看營收與週線突破，再用四項控盤條件取至少兩項，值得前瞻追蹤。** 同樣做法擴到跨產業，早期績效沒有改善。依[事前設計](lin_round20/design.md)，保留現行 E2，暫不新增跨產業引擎。

## 控盤條件有沒有挑到比較好的股票？

2017–26 年每個訊號日，讓隨機對照 R 和控盤組 Q 留下同樣多的股票，再依共用的隨機順序競爭十個名額。兩池 Q 都優於 R，支持篩選內容有額外價值。對照控制了每日候選數，實際持倉及資金利用率仍可能不同。

| 股票池 | 基準 B 年化 | 等量隨機 R 年化 | 控盤 Q 年化 | Q 對 R 配對年化差 | Q 對 R 勝出 |
|---|---:|---:|---:|---:|---:|
| 電子九業 | 19.52% | 20.08% | 22.48% | +2.51 | 80% |
| 跨產業 | 15.45% | 15.85% | 18.28% | +2.34 | 84% |

各方案績效取 200 組排序中位數。差值以同一種子相減後再取中位數，單位為百分點，與直接相減兩欄中位數可能不同。勝出比例只衡量同日候選排序的影響，無法當作未來獲利機率。

- **電子九業通過單池判準。** 3,588 筆合格突破留下 2,997 筆。Q 對 B 在 2012–16、2017–23、2024–26 分別領先 1.54、3.63、1.66 點。2017–26 領先 3.08 點，94% 排序勝出，回檔改善 0.33 點。
- **跨產業未過關。** 5,737 筆留下 4,925 筆，其中 1,928 筆在電子九業以外。2017–26 領先 3.47 點，91% 排序勝出，但 2012–16 落後 0.08 點，回檔多 0.65 點。小幅落後已足以觸及事前淘汰條件，不能據此斷言跨產業無效。
- **和 0050 比仍有明顯逆風期。** 電子 Q 的全段年化高過前輪 0050 含息基準 21.29%，但 2024–26 僅 28.35%，落後同期 42.23%。這段 Q 對 B 也只在 61.5% 排序勝出。

## 哪些加分條件會互相抵消？

1. **低乖離優先有助降低回檔。** 電子股單獨使用 P，比 B 多 0.96 點。加在 Q 後，配對年化反而少 0.76 點，回檔改善 2.83 點，夏普由 1.08 升至 1.14。跨產業則少 5.24 點，夏普也下滑。兩者均未達增量門檻。
2. **融資減少不適合作為此處的必要條件。** 電子 Q 有 2,818 筆具可比較餘額，892 筆下降。限買下降者使進場筆數中位數由 481 降至 333，配對年化少 10.15 點，200 組都輸。只優先買也少 2.50 點。此結果混合了可買標的縮減與持股變化，不能推論所有融資訊號都無效。
3. **營收效果隨搭配而異。** 電子 B 對取消營收的 N 僅差 −0.03 點。保留控盤後，Q 對 NQ 多 1.87 點，但回檔擴大 2.07 點，2024–26 年化還少 2.10 點。跨產業 Q 對 NQ 則三期都為正。N 和 NQ 也允許營收缺值，電子與跨產業分別有 73 和 283 筆缺值候選。

## 怎麼定義這套選股邏輯？

週四收盤時，加權站上 60 日線。個股突破前 12 個完整曆週最高價、當週收紅、站上 50 日線，20 日均成交額至少 2,000 萬元。B 要求單月營收年增為正且近三月合計年增至少 20%。16 日起採前月，先前採前兩月，並檢查營收可得日期。Q 在 B 上要求以下至少兩項。

- 週一至週四紅 K 實體至少 4%，收在振幅上方四分之一，週四量比至少 1.2。
- 近十日上漲均量至少為下跌均量的 1.2 倍，只有上漲和平盤也算通過。
- 突破前五天沒有達昨收 3% 的黑實體，後三天最低價不低於前兩天最低價。
- 近二十日加權下跌的交易日中，個股平均報酬優於加權。

P 按距 50 日均線的正乖離由小到大優先，差距不到一個百分點仍可能因亂數換序。M、MP 比較訊號前一交易日與再往前 20 個交易日的個股融資餘額，缺值不算通過。考量[證交所的晚間揭露與調帳說明](https://www.twse.com.tw/exchangeReport/MI_MARGN?date=20261126&response=html)，採前一交易日數字，仍未還原每晚的初版資料。融資只在電子池測試。

依[38 場直播索引](lin_round13/rules_catalog.md)延伸[不追高](https://www.youtube.com/watch?v=_G63S3p8cOM&t=1391s)、[融資](https://www.youtube.com/watch?v=xsVw1I9WJv8&t=737s)、[營收與型態](https://www.youtube.com/watch?v=YvuayfR25sc&t=1501s)。引用前輪字幕整理，這次未重新核聽。四項分數、營收年增和 20 日融資減少都是研究代理，與月營收創新高或融資單日大減有別。

## 帳戶比較

全段為 2017–26。下表回檔改善為正即跌幅縮小。B、Q、R、P、QP、M、MP 皆含營收門檻。O 開頭為替代成交假設。

"""
    for pool in POOLS:
        md += "### " + TITLE[pool] + "\n\n" + accounts(pool, FULL) + "\n\n" + comparisons(pool) + "\n\n"
    md += """## 結果是否依賴單一年份或成交假設？

- **事後逐年剔除診斷。** 在 2017–26 原帳戶中一次扣掉一個曆年的對數報酬與相應天數，保留原跨年持倉。電子 Q 對 B 配對年化差為 +2.02 至 +3.52 點，剔除 2018 年最低。跨產業為 +2.78 至 +4.00 點，剔除 2020 年最低。此診斷未重新交易，未納入事前判準。
- **成交壓力測試。** 舊口徑用次日全日成交量、金額及高低價排除無交易或一價買進，開盤當下未必知道。替代口徑僅看有效開盤與前收，開高達 9% 不買，開低達 9% 暫緩賣出。電子 OQ 對 OB 仍多 2.78 點，跨產業多 3.14 點。兩套假設都沒有重建委託簿、排隊或歷年漲跌停制度。
- **排序風險。** 電子 Q 對 B 在全段的第 5 至 95 百分位為 −0.16 至 +6.81 點，跨產業為 −0.97 至 +7.33 點。這是同一段歷史的排序分布，不是信賴區間。

### 逐年報酬中位數（%）

""" + history() + """

## 資料邊界與重現

2012–16 獨立運行，2017–26 連續運行。兩期電子快照各含 723、935 檔，跨產業各含 1,484、1,943 檔。後者包含前者，並非獨立樣本。兩池均移除 AI 名單和核心優先序，仍可能有存續、分類及資料修訂偏差。歷史已反覆使用，2026 年只至 12 月 18 日。

最多十檔，單格昨收權益一成，現金不足半格不買，不重複持有，賣出資金與空位隔日可用。次日開盤進場，單邊滑價 0.1%，來回稅費 0.6%。保留買價下方 20% 硬停損、最高收盤回落 15% 與加權和等權科技雙破季線出場。後兩者於次一可賣開盤執行。跨產業仍用相同科技出場條件，未為非電子調整。年度中位數不能直接連乘得到整段績效。

電子 B 和 Q 逐種子重現第十九輪，P 重現第十四輪四段中位數。[0050 對照](lin_round12/benchmark.csv)沿用第十二輪的含息口徑。重算需本機 lin_v2、lin_round10、lin_round12 原快照和快取。在 backend 依序執行以下指令。

```text
python -X utf8 research_lin_round20.py
python -X utf8 research_lin_round20_omit.py
python -X utf8 research_lin_round20_html.py
python -X utf8 -m unittest discover -s tests -p "test_research_lin_round20.py"
```

[覆蓋率](lin_round20/coverage.csv) · [帳戶](lin_round20/accounts.csv) · [配對差](lin_round20/paired.csv) · [種子](lin_round20/seeds.csv) · [年度](lin_round20/annual.csv) · [逐年剔除](lin_round20/omit_year.csv) · [判準](lin_round20/verdict.csv)
"""
    return md


def render():
    md = build()
    REPORT.with_suffix(".md").write_text(md, encoding="utf-8")
    parser = MarkdownIt().enable("table")
    panels = []
    css = []
    for n, seg in enumerate([FULL, *SEGS[:-1]]):
        content = "".join(f"<h3>{TITLE[p]}　{seg}</h3>" + parser.render(accounts(p, seg)) for p in POOLS)
        panels.append(f'<section id="panel{n}">{content}</section>')
        css.append(f"#seg{n}:checked ~ #panel{n} {{display:block}}")
    controls = "".join(f'<input type="radio" name="period" id="seg{i}" {"checked" if i == 0 else ""}>'
                       f'<label for="seg{i}">{seg}</label>' for i, seg in enumerate([FULL, *SEGS[:-1]]))
    picker = '<aside><h2>切換期間查看帳戶績效</h2>' + controls + "".join(panels) + "</aside>"
    body = parser.render(md).replace("<h2>控盤條件", picker + "<h2>控盤條件")
    body = body.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")
    html = """<!doctype html><html lang="zh-Hant"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>強哥研究 20｜去除 AI 名單的週線突破</title>
<style>
*{box-sizing:border-box}body{background:#eff3f2;color:#173139;margin:0;font:17px/1.8 system-ui,"Microsoft JhengHei",sans-serif}
main{max-width:1060px;margin:auto;padding:36px 5% 80px;background:white;border-top:7px solid #106658}
h1{font-size:clamp(25px,4vw,36px);line-height:1.4}h2{font-size:23px;border-top:1px solid #bdd2ce;padding-top:22px;margin-top:42px}
h3{font-size:18px}h1+p{color:#51696e;font-size:14px}strong,a{color:#006458}li{margin:.7em 0}pre,.scroll{overflow:auto}
table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:15px;font-variant-numeric:tabular-nums}
th,td{padding:7px 11px;text-align:right;border-bottom:1px solid #dae3e1}th{background:#183e43;color:white}
td:first-child,th:first-child{text-align:left;position:sticky;left:0}td:first-child{background:white}
tr:hover td,section tr:nth-child(2) td{background:#ddf4eb}section{display:none}aside{background:#f5f8f7;padding:0 3% 22px}
input{position:absolute;opacity:0}label{display:inline-block;cursor:pointer;padding:6px 11px;border:1px solid #aac9c5;border-radius:5px;margin:3px;font-size:15px}
input:focus-visible+label{outline:3px solid #df8925}input:checked+label{color:white;background:#006458}
@media print{aside{display:none}main{padding:0}table{font-size:11px}td,th{padding:4px}}
""" + "\n".join(css) + "</style><main>" + body + "</main></html>"
    REPORT.with_suffix(".html").write_text(html, encoding="utf-8")


if __name__ == "__main__":
    render()
