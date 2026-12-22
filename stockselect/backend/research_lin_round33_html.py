"""Render the frozen Round 33 study and its offline sector drill-down."""
from html import escape
import pandas as pd
from research_lin_round21_html import MD, STYLE, table
from research_lin_round33 import OUT

REPORT = OUT.parent / "lin_round33_20261223"


def read(name):
    return pd.read_csv(OUT / (name+".csv"), dtype={"stock":str, "peer":str})


def main_table(summary, act):
    data = summary[(summary.action == act) & (summary.method == "main")]
    return table(["期間","訊號日","配對數","型態股","配對股","配對差","對全池差","領先日占比"],
                 [[r.period.replace("all","全期").replace("-","–"),r.days,r.pairs,
                   f"{r.signal:+.2f}%",f"{r.control:+.2f}%",f"{r.delta:+.2f}",f"{r.vs_market:+.2f}",
                   f"{r.positive_days:.1f}%"] for r in data.itertuples()])


def checks(summary):
    data = pd.concat([summary, read("diagnostics")],ignore_index=True)
    data = data[data.period == "all"].set_index(["action","method"])
    rows = []
    for method, label in [("main","各日等權"),("per_pair","每對等權"),("tight","限四項皆相近"),
                          ("spaced","只留間隔超過 61 日的首日"),("dedup","同股持有期間不再進場"),
                          ("nearest3","最近三檔平均"),("nearest5","最近五檔平均")]:
        a, b = (data.loc[act,method] for act in ("buy","skip"))
        rows.append([label, int(a.days), f"{a.delta:+.2f}", int(b.days), f"{b.delta:+.2f}"])
    return table(["比較方式","收漲日數","收漲配對差","跳過日數","跳過配對差"], rows)


def sectors(buy):
    out = ['<aside><strong>逐檔核對 12 月 21 日的 80 筆訊號</strong><p>展開產業可查看每一對。距頸線為訊號日收盤相對頸線的百分比，兩側帳面值截至 12 月 22 日。粗體數字為該產業配對差的平均值。</p>']
    for sector, sub in sorted(buy.groupby("sector"), key=lambda g:-len(g[1])):
        out.append(f'<details><summary>{escape(sector)}　{len(sub)} 檔　<strong>{sub.delta.mean():+.2f} 點</strong></summary>')
        rows = [[r.stock+" "+r.name, r.left[5:], f"{100*r.over_neck:.1f}%",r.peer,
                 f"{r.signal:+.2f}%", f"{r.control:+.2f}%", f"{r.delta:+.2f}","是" if r.tight else "否"]
                for r in sub.sort_values("stock").itertuples()]
        out.append(MD.render(table(["型態股","左腳","距頸線","配對股","型態帳面","對照帳面","差額","近配對"],rows)))
        out.append("</details>")
    return "".join(out)+"</aside>"


def render():
    s = read("summary")
    live = read("forward_posthoc")
    buy = live[live.action=="buy"]
    hist = read("history")
    peak = hist[hist.action=="buy"].groupby("day").size()
    top = peak.idxmax()
    a = s.query("method=='main' and period=='all'").set_index("action")
    up, down = a.loc["buy"], a.loc["skip"]
    head = f"""# 80 檔同時打底，能算幾次驗證？

強哥選股研究・第三十三輪　｜　2026-12-23　｜　歷史至 12/18，前瞻至 12/22

**這 80 檔只提供了一個新的訊號日。** 所有股票都在 12 月 16 日形成右腳，三個交易日後同時確認。若用這批訊號來評估選股能力，把同一天當成 80 次獨立驗證，會讓這場反彈對結論影響過大。

歷史上，收漲日的右側底部型態股平均比相近同業多賺 **{up.delta:.2f} 個百分點**，但把訊號日拉開後，結果轉負。維持 E1 為觀察名單，正式 E2 不變。

## 一、12 月 21 日，為何一次出現 80 檔？

將行情截在當天收盤，重跑原程式，80 檔與當晚登錄完全相同。其中 {int(buy.left.eq("2026-11-23").sum())} 檔的左腳都在 11 月 23 日。右腳必須等後面三根日線確認，12 月 17、18、21 日走完才符合這項條件。當天入選表示已站上下降趨勢線，仍在頸線下，收盤距頸線的中位數為 {100*buy.over_neck.median():.1f}%。這個訊號比突破頸線早。

舊快照中，收漲日最多是 {top} 的 {peak.max()} 檔，包含期末尚未成熟的訊號。這次的規模已超過歷史範圍。半導體 37 檔、電子零組件 20 檔，兩業合計超過七成。

| 12 月 22 日開盤模擬進場，收盤估值 | 扣成本帳面報酬 | 型態股相對差 |
| --- | ---: | ---: |
| 80 檔型態股 | {buy.signal.mean():+.3f}% | — |
| 同日其他合格電子股 | {buy.market.mean():+.3f}% | {buy.vs_market.mean():+.3f} 點 |
| 同業最近一檔，80 對共 {buy.peer.nunique()} 檔對照 | {buy.control.mean():+.3f}% | {buy.delta.mean():+.3f} 點 |

若只看全池，型態股領先約 0.35 點。把產業、跌深程度、當日反彈、近月走勢和流動性納入比較，兩組幾乎打平。帳面值已估入雙邊成本，開收盤同價也會顯示約 −0.80%。**80 筆都持有中，尚無結案勝率。**

原始名單是當晚事先登錄，配對是 12 月 23 日才做的事後比較。另有 12 月 18 日兩筆及 22 日八筆跳過訊號，前兩筆僅作模擬，後八筆截至快照尚無次日行情。全部 90 筆的狀態與帳面值均已和原始對帳表逐筆核對。
"""
    tail = f"""
## 二、同一天進場，型態股能贏相似的股票嗎？

等權科技指數距 60 日高點回落至少一成，收漲日才列入 E1 模擬買進。每一檔都在當日非訊號股中找一檔同業，依當日漲跌、20 日漲跌、距 60 日最高收盤的回落、20 日平均成交金額四項百分位選最近者。兩側沿用相同進出場、成本。先平均同日配對差，再給每個訊號日相同權重。下表報酬為單次事件淨報酬，差額單位為百分點。

{main_table(s, "buy")}

三期均領先，但最近一期只有 15 個訊號日。全期按訊號年分塊重抽 5,000 次，配對差的中間 95% 範圍是 **{up.low:+.2f} 到 {up.high:+.2f} 點**，涵蓋零。113 個訊號日中，{int(up.ahead)} 天平均勝過配對股，{int(up.tied)} 天打平，{int(up.days-up.ahead-up.tied)} 天落後。兩側觸及相同停利或停損價時，微小的浮點誤差不算勝負，差距在一億分之一個百分點內視為平手。配對股也有 {up.control_win:.1f}% 的日等權獲利比例，型態股為 {up.win:.1f}%。

## 三、改變對照方式後，結論有多穩？

{checks(s)}

- 只留四項百分位各相差不超過 20 個百分點的近配對，收漲日優勢降至 +0.26 點。三期依序為 −1.07、−1.15、+7.27 點，主要來自最近一期。
- 每期每種方向保留首日，接著只取距上次入選超過 61 個交易日的下一個訊號日。剩 20 個收漲日，型態股 −0.32%，對照 +6.22%。這種取法偏重一波回檔較早的訊號，樣本也少，無法據此判定所有首日都較差。
- 依[事前設計](lin_round33/design.md)，收漲日未通過重抽下界和間隔日期兩項檢查。表中最後三項是看到初步結果後補做的診斷。最近三檔或五檔均須足額且都有結果，缺檔就排除該對。
- [第六輪](lin_regime_20261220.md)同股持有期間不重複進場，收漲日的逐筆勝率為 72.6%、70.4%、71.8%。先沿用舊口徑，收漲與跳過共六組筆數、勝率及均值全部重現。這輪主表則保留每筆登錄、要求有對照、各日等權，回答的是相對同業的差。

## 四、跳過的訊號有什麼價值？

{main_table(s, "skip")}

等權科技沒有收漲的日子，假設兩側照樣隔天進場，型態股平均 {down.signal:+.2f}%，對照 {down.control:+.2f}%，配對差 {down.delta:+.2f} 點，年度重抽範圍 {down.low:+.2f} 到 {down.high:+.2f} 點。這組在預設的穩定性檢查中都為正，換成三檔及五檔對照也仍領先。

**值得繼續記錄的是弱市中的相對表現。** 最近一期只剩 11 個跳過日，型態股 +0.55%，略贏配對股，卻落後其他合格電子股 2.67 點。兩組訊號發生在不同日子，配對差無法回答取消跳過是否改善帳戶績效。保留跳過規則，後續按訊號日一起追蹤兩組的絕對報酬、對同業差和對全池差。

## 五、怎麼解讀和重現

- 歷史共 {len(hist)} 筆，{int(hist.status.eq("short").sum())} 筆觀察期不足，{int(hist.status.eq("no_match").sum())} 筆無合格對照，餘 {int(hist.status.eq("paired").sum())} 對。電子九業 20 日均額至少兩千萬元，特徵須完整。全池與同業均排除當天所有訊號，最近鄰可重複使用，未成交不改配。
- 訊號隔日開盤進場，停利停損各 20%，未觸發則持有 60 個交易日後次日開盤出場，鎖跌停延後。單邊滑價 0.1%、來回稅費 0.6%。未模擬十檔帳戶、資金排擠或實際下單。
- 舊快照有存續偏差，歷史已多次使用，配對也無法控制所有差異。收漲與跳過分別只有 {int(up.years)}、{int(down.years)} 個有訊號的年份，年度重抽區間僅供參考。研究採用[既有直播索引](lin_round13/rules_catalog.md)及第六輪機械定義，並非對頻道新說法的確認。
- [逐筆歷史](lin_round33/history.csv) · [各訊號日](lin_round33/days.csv) · [比較總表](lin_round33/summary.csv) · [補充診斷](lin_round33/diagnostics.csv) · [第六輪核對](lin_round33/round6_check.csv) · [前瞻名單與事後配對](lin_round33/forward_posthoc.csv)

在 backend 目錄執行。第一行只需歷史快取。若要重建前瞻配對，在第一行加上 `--forward-root` 及包含原始追蹤紀錄與 12/22 收盤快取的 backend 目錄。預設保留本輪封存的前瞻配對。

    python -X utf8 research_lin_round33.py
    python -X utf8 research_lin_round33_html.py
    python -X utf8 -m unittest tests.test_research_lin_round33
"""
    REPORT.with_suffix(".md").write_text(head+tail, encoding="utf8")
    body = MD.render(head)+sectors(buy)+MD.render(tail)
    body = body.replace("<table>",'<div class="scroll"><table>').replace("</table>","</table></div>")
    css = STYLE+"details{border-top:1px solid #c5dbd8;padding:6px}summary{cursor:pointer}summary strong{float:right}aside{margin-top:24px}"
    html = ('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>強哥研究 33｜80 檔同時打底</title><style>'+css+
            '</style><body><main>'+body+'</main></body></html>')
    REPORT.with_suffix(".html").write_text(html, encoding="utf8")


if __name__ == "__main__":
    render()
