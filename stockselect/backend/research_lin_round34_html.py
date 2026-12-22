"""Offline report for Round 34, including a period selector for paired accounts."""
import pandas as pd
from research_lin_round21_html import MD, STYLE, table
import research_lin_round34 as s

REPORT = s.OUT.parent/"lin_round34_20261223"
NAMES = {"E2":"正式 E2", "up":"收漲日原 E1", "down":"指數下跌", "red":"逆勢收漲", "higher":"創低＋墊高"}
for key in s.POOLS:
    NAMES[key+"_wait"] = NAMES[key]+"，等突破"


def account_table(a, period):
    x = a[a.segment==period].set_index("variant")
    rows = []
    for v in s.VARIANTS:
        r = x.loc[v]
        diffs = [f"{r.gain:+.2f}",f"{r.risk:+.2f}",f"{r.win:.1f}%"] if v!="E2" else ["—"]*3
        rows.append([NAMES[v], f"{r.cagr:.2f}%", f"{r.mdd:.2f}%", *diffs, f"{r.e1:g}"])
    b = pd.read_csv(s.r11.OUT/"benchmark.csv").set_index("segment").loc[period]
    rows.append(["0050 含息",f"{b.cagr:.2f}%",f"{b.mdd:.2f}%","—","—","—","—"])
    return table(["帳戶／加選條件","年化","最大回檔","年化差","回檔改善","勝出排序","底部交易"],rows)


def selector(a):
    periods = [s.FULL,*s.P]
    nav, panels, rules = [],[],[]
    for i,p in enumerate(periods):
        checked = " checked" if i==0 else ""
        nav.append(f'<input id="p{i}" type="radio" name="period"{checked}><label for="p{i}">{p.replace("-","–")}</label>')
        panels.append(f'<section class="s{i}"><strong>{p.replace("-","–")}</strong>'+MD.render(account_table(a,p))+'</section>')
        rules.append(f'#p{i}:checked~.s{i}{{display:block}}')
    return '<aside>'+"".join(nav+panels)+'</aside>',"".join(rules)


def render():
    a, w, c, snap, omit = map(s.read,["accounts","waiting","comparisons","snapshot","omit_year"])
    account_ui,css = selector(a)
    full = a[a.segment==s.FULL].set_index("variant")
    best = full.loc["higher_wait"]
    recent = a[(a.segment=="2024-26") & (a.variant=="higher_wait")].iloc[0]
    groups = w[w.period=="all"].set_index("pool")
    waits = table(["原始訊號","筆數","等到並成交","跌破右腳","逾時","直接買","等突破","等待差"],
                  [[NAMES[k],r.n,r.bought,r.broken,r.timeout,f"{r.immediate:+.2f}%",f"{r.waited:+.2f}%",f"{r.gain:+.2f}"]
                   for k,r in groups.iterrows()])
    results = c[c.period=="all"].set_index(["test","metric"])
    def comparison(test,metric,label):
        r = results.loc[test,metric]
        return [label,int(r.n),int(r.other_n),int(r.paired_days),
                *([f"{r.paired_mean:.2f}%",f"{r.paired_other:.2f}%",f"{r['diff']:+.2f}"] if r.paired_days else ["—"]*3)]
    cols = ["條件","符合筆數","其餘筆數","同日可比","符合組","其餘組","差額"]
    red = table(cols,[comparison("red","signal","收盤高於昨收"),comparison("body","signal","收盤高於開盤")])
    high = table(cols,[comparison("higher","swing","右腳日創 60 日低"),comparison("diverge","swing","右腳指數低於左腳"),
                       comparison("today","swing","訊號日創 60 日低")])
    day = snap[snap.day=="2026-12-22"].sort_values("stock")
    stocks = table(["代碼","名稱","當日漲跌","左腳","右腳","右腳日指數創低"],
                    [[r.stock,r.name,f"{r.change:+.2f}%",r.left,r.right,"是" if r.low_p2 else "否"] for r in day.itertuples()])
    check = table(["排除的觸發年","底部交易","帳戶年化","對 E2 年化差","對完整方案差"],
                  [[r.variant.replace("omit_","").replace("higher_wait","不排除"),f"{r.entries:g}",
                    f"{r.cagr:.2f}%",f"{r.gain:+.2f}",f"{r.change:+.2f}"] for r in omit.itertuples() if r.variant!="E2"])
    start = f"""# 弱市選股，要等頸線突破嗎？

強哥選股研究・第三十四輪　｜　2026-12-23　｜　歷史重播至 12/18，另核對前瞻名單至 12/22

**七個加入底部股的方案都沒有通過帳戶門檻。** 最值得繼續觀察的是等權科技創低、個股右腳墊高，再等收盤突破頸線。2017–26 年加入正式 E2 後，年化中位數由 {full.loc['E2','cagr']:.2f}% 提高到 {best.cagr:.2f}%。但配對最大回檔加深 {abs(best.risk):.2f} 個百分點，2024–26 年化也落後 E2 {abs(recent.gain):.2f} 點。維持原規則。

## 一、先看十檔帳戶

基準是第十一輪的 AI 硬體週線突破、雙破季線清倉與 15% 移動停利。其他策略列都在 E2 上加一種底部訊號，同日先給 E2 選股。各欄是 200 組排序的中位數，年化差與回檔改善先逐組減去 E2 再取中位數，與兩欄中位數直接相減可能不同。負的回檔改善表示跌得更深。勝出排序是相對 E2 年化較高的占比。

"""
    middle = f"""
2017–26 年若將所有指數下跌日的底部訊號列為候選，按帳戶空位買進，年化降到 21.00%。加上個股逆勢收漲後回升到 24.32%，但最大回檔仍比 E2 深。七個方案在這段期間的配對回檔均變差，最近一期年化也都低於 E2。

**創低＋墊高的帳戶，等突破比直接買好。** 全段配對年化高 {best.direct_gain:.2f} 點，底部成交中位數從 42 筆減至 28 筆。兩種做法都要與 E2 共用資金和空位，交易的日子與後續持股也會改變。單筆和帳戶測量的是不同問題。

## 二、等待讓單筆報酬提高了嗎？

以下事件分析涵蓋 2012–26 年，不限十個持股名額。直接買以訊號次日開盤進場。等待組最多看後續 20 個交易日，首次收盤高於原頸線後隔天開盤買，先跌破右腳就取消。依原訊號日留足 81 個交易日，沒等到者報酬記零。各列是逐筆平均，三組有重疊，不能相加。差額先用未四捨五入的數字計算，單位為百分點。

{waits}

三組的等待差都為負。以指數下跌日為例，111 筆只有 46 筆等到並成交。只挑這 46 筆回看，直接買平均 +11.52%，等突破才買只剩 +3.24%。能否突破必須事後才知道，當時無法直接挑出這 46 筆。按原日期等權，全部下跌日等待差為 −3.93 點，按年重抽的中間 95% 範圍為 −7.80 到 −0.35 點。

創低＋墊高這組中，32 筆沒等到成交的訊號，直接買平均 −4.12%。等待避開一部分虧損，也錯過上漲。其餘 60 筆直接買平均 +9.21%，等突破為 +5.24%。這解釋了為何等確認能避開部分弱股，整體逐筆報酬仍較低。

## 三、指數跌、個股漲，真的比較強嗎？

只取等權科技指數下跌日。同一天同時有符合與不符合條件的底部股，才比較兩組平均淨報酬，再跨日期等權。筆數含所有具完整結果的事件，報酬限可比日。沿用 E1 兩成停利停損及 60 日時限。

{red}

逆勢收漲組在 11 個可比日多賺 1.79 點，按年重抽範圍為 −5.04 到 +7.54 點。三期可比日僅 5、2、4 天，差額依序為 +2.11、−2.37、+3.48 點。改以紅 K 判斷，差只剩 +0.32 點。依[第三十三輪配對](lin_round33_20261223.md)，兩組各自在所有有效訊號日相對同業領先 6.58、3.03 點。這些日期不完全相同，不能直接相減當成收紅效果。

## 四、指數創低時右腳墊高，更容易出現大波段嗎？

大波段定義為隔日開盤模擬買入，取消兩成停利停損，持有到第 120 日收盤，扣成本後淨賺至少五成。以下各列都要求右腳低點高於左腳，比較對象是同一天其餘底部股。表中百分比是可比日的大波段比例，並非平均報酬。

{high}

嚴格條件的 13 個可比日中，符合組沒有達標者。若連沒有同日對照的日期也算入，兩組各自按日等權的大波段比例為 6.36% 與 8.58%。沒有看到更容易抓住大波段的證據。

- 指數在右腳日創低的 104 筆中，100 筆個股墊高、4 筆持平。原始 E1 已排除破前低，剩下的持平樣本很少，無法單獨估計墊高本身的作用。
- 2024–26 嚴格條件只有 8 筆，其中 7 筆在 2026 年 11、12 月，只有 1 筆有完整 120 日結果。帳戶照日估值，最近一期等突破實際只成交 3 筆。這段表現尤其不確定。

## 五、哪些年份影響最大？

這是看到結果後補做的檢查。每次只移除該年度確認頸線突破的底部交易機會，保留所有年份的行情與 E2 訊號，重跑 2017–26 連續帳戶。

{check}

拿掉 2022 年的機會後，優勢從 1.32 點降到 0.42 點。移除 2018 年也會明顯縮小優勢。逐年排除後仍為正，但高度依賴少數年份。每次重跑都會改變後續持股，差額不能加總為各年的獨立貢獻。

## 六、前瞻追蹤到哪裡？

12 月 18、21、22 日原先登錄的 90 筆 E1 中，沒有一筆滿足嚴格的創低＋墊高條件。12 月 21 日的 80 檔共用 12 月 16 日右腳，那天等權科技沒有創 60 日收盤新低。12 月 22 日原本被跳過的 8 檔全部逆勢收漲，當時尚無次日行情。以下為事後分類，未用來計算歷史成績，也沒有建立新買進指令。

{stocks}

## 方法與資料

- 原始 439 筆沿用電子九業、20 日均額至少兩千萬元、等權科技距 60 日高點回落至少一成、右腳不破左腳、確認後首次站上下降趨勢線且未破頸線。指數創低指嚴格低於此前 60 個交易日最低收盤。這是依[既有直播索引](lin_round13/rules_catalog.md)設計的研究定義。
- 每邊滑價 0.1%，來回稅費 0.6%。進場一字鎖死不成交，鎖跌停延後賣出。2012–16 為獨立帳戶，2017–26 為連續帳戶，2024 年承接持股。事件結果不跨段。200 組排序共用同一段行情，並非獨立市場樣本。
- 帳戶須有正的全段年化配對差，至少 75% 排序勝出，配對最大回檔不加深，三段年化皆不落後。等待方案另須全段勝過同池直接進場。第十一輪 E2 共 800 組分期結果已逐組重現。個股兩項主要比較均未達每期至少 5 個可比日、三期皆正且年度重抽下界為正的標準。
- 舊快照有存續偏差，AI 名單可能有事後選擇偏差，資料經多輪探索。歷史成績不能取代前瞻驗證。下一步保留原跳過規則，觀察新的右腳日是否創低，並記下其後 20 日是否先破右腳或先收過頸線。

[事前設計](lin_round34/design.md) · [逐筆事件](lin_round34/events.csv) · [可比日期](lin_round34/matched_days.csv) · [分組比較](lin_round34/comparisons.csv) · [等待結果](lin_round34/waiting.csv)

[帳戶結果](lin_round34/accounts.csv) · [逐組排序](lin_round34/seeds.csv) · [判定](lin_round34/verdict.csv) · [逐年排除](lin_round34/omit_year.csv) · [前瞻事後分類](lin_round34/snapshot.csv)

在 backend 目錄使用第十一輪快取、第三十三輪輸出及既有研究快照重現。若要重建前瞻分類，第三行另加 `--forward-root` 和含 12/22 快取的 backend 路徑，否則保留封存結果。

    python -X utf8 research_lin_round34.py
    python -X utf8 research_lin_round34_results.py
    python -X utf8 research_lin_round34_audit.py
    python -X utf8 research_lin_round34_html.py
    python -X utf8 -m unittest tests.test_research_lin_round34
"""
    other = "".join("\n### "+p.replace("-","–")+"\n\n"+account_table(a,p)+"\n" for p in s.P)
    REPORT.with_suffix(".md").write_text(start+"### 2017–26\n\n"+account_table(a,s.FULL)+"\n"+middle+"\n## 附表・分期帳戶\n"+other,encoding="utf8")
    body = MD.render(start)+account_ui+MD.render(middle)
    body = body.replace("<table>",'<div class="scroll"><table>').replace("</table>","</table></div>")
    html = ('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>強哥研究 34｜弱市選股與頸線突破</title><style>'+STYLE+css+
            '</style><body><main>'+body+'</main></body></html>')
    REPORT.with_suffix(".html").write_text(html, encoding="utf8")


if __name__=="__main__":
    render()
