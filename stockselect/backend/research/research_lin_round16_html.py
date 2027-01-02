"""Render the fixed round 16 research snapshot and an offline period selector."""
import pandas as pd
from markdown_it import MarkdownIt

from research_lin_round15_html import STYLE, fmt, table
from research_lin_round16 import OUT, ALL, PERIODS, NAMES, STAGES, BASIC

REPORT = OUT.parent / "lin_round16_20261221"
PLANS = dict(P="突破後進場", D="等縮量回測", R="再等帶量突破")
PER = [*PERIODS, ALL]


def load():
    def read(name):
        return pd.read_csv(OUT/(name+".csv"))
    s = read("summary").set_index(["period","code","hold"])
    v, p = [read(name).set_index(["period","code"]) for name in ("volume","plans")]
    dx = read("diagnosis")
    assert not read("verdict").passed.any(), "結果有變，請重新解讀。"
    for t in PER:
        d = dx[dx.period == t]
        assert d.starts.sum() == p.loc[(t,"P"),"starts"] and not d.missing.sum()
        assert abs(d.delta.sum() - p.loc[(t,"D"),"excess"]) < 1e-7
        assert abs(d.direct.sum() - p.loc[(t,"P"),"net"]) < 1e-7
    return s, v, p, dx


def markdown(s, v, p, dx):
    def five(k):
        return [fmt(s.loc[(t,k,5), "excess"]) for t in PER]
    main, volume, levels, stages, costs, by_period = [], [], [], [], [], []
    base = dict(A="L", B="L", C="W", E="U", F="L")
    for k, name in NAMES.items():
        a = s.loc[ALL,k,5]
        main.append([k+" "+name, "偏空" if k=="B" else "偏多", f"{a.signals:,}", *five(k),
                     fmt(a.nw,1), "不足" if k=="E" else "未過"])
        z = v.loc[ALL,k]
        volume.append([name, int(z.days), *[fmt(v.loc[(t,k),"excess"]) for t in PER], fmt(z.nw,1)])
        if k in base:
            first = base[k]
            levels.append([name, BASIC[first], fmt(s.loc[(ALL,first,5),"excess"]),
                           fmt(s.loc[(ALL,k+"0",5),"excess"]), fmt(a.excess), fmt(a.gap)])
    for k, name in STAGES.items():
        a = s.loc[ALL,k,5]
        stages.append([name, f"{a.signals:,}", f"{a.days:,}", *five(k), fmt(a.ahead,100,1).lstrip("+")+"%"])
        q = p.loc[ALL,k]
        costs.append([PLANS[k], f"{int(q.trades):,}", f"{q.trades/q.starts:.2%}", fmt(q.raw,100,3),
                      fmt(q.net,100,3), fmt(q.excess,100,3) if k!="P" else "基準", fmt(q.nw,1)])
    for t in PER:
        by_period.append([t, f"{int(p.loc[(t,'P'),'starts']):,}",
                          *[fmt(p.loc[(t,k),"net"],100,3) for k in PLANS],
                          fmt(dx[dx.period==t].unfiltered.sum(),100,3)])
    contributions = [[z["name"], f"{z.starts:,}", fmt(z.delta,100,3)] for _,z in dx[dx.period==ALL].iterrows()]
    return f"""# 突破之後，值得等回測嗎？

**強哥研究　第十六輪　｜　台灣電子股　2012 年至 2026 年 12 月 18 日**

六種「位置＋量能＋K 棒」組合都未通過五日檢驗。最值得追蹤的是首次回測守住時的縮量現象。與同日未縮量的回測股比較，三個時期的平均差距都為正，但近一期僅剩 0.04 個百分點，證據仍弱。

## 01　從相同的突破起點比較

用長紅收過前 60 日最高價、成交量達前 20 日均量 1.5 倍作起點。長紅要求實體至少為昨收的 4%，收在當天振幅上方 20%。這裡不限盤整寬度，同股觸發後 20 日內不重複啟動。

- **突破後進場**在訊號次日開盤買入。
- **等縮量回測**在十日內首次回到原前高上下 2% 且收盤守住時，要求量比不超過 0.8，次日開盤買入。
- **再等帶量突破**要求縮量回測後，在起點後第 15 日以前（含）首次收過突破日最高價時收紅、量比至少 1.2，次日開盤買入。

統一在起點後第 21 日開盤結算。沒有訊號就保留現金，收益為零。每筆成交扣 0.8 個百分點成本。先對同日起點等權，再按日期平均，合計 2,646 日。下表是每次起點的平均報酬，包含沒買的機會，不能當成每筆成交報酬或帳戶年化。

{table(["進場方式","成交筆數","參與率","毛報酬 %","淨報酬 %","相差百分點","差額 t"],costs)}

兩種等待方式在三段都落後直接進場，但差額的校正 t 絕對值均不到 2，無法確定這個差距能延續。直接進場的 0.984% 是扣成本後的絕對報酬，沒有扣除電子股漲跌。

## 02　等回測避開了什麼，又錯過了什麼？

下表是看到主結果後的拆解。每列表示該類起點對「等縮量回測減直接進場」總差額的貢獻，正值有利等待。各列可加總，不能解讀為該類股票本身的平均漲跌。

{table(["首次回測狀態","起點數","對差額的貢獻（百分點）"],contributions)}

十日內未回到支撐區的 2,049 次機會，讓等待少了 2.695 個百分點。避開失守和量未縮的股票，加上等到較晚進場的效果，合計補回約 1.712 個百分點。這些類別事後才知道，無法在突破當天直接挑出不會回測的股票。

各段平均淨報酬如下，單位為 %。最後一欄是事後只拿掉回測量能限制的試算，會在首次守住時進場。放寬後成交 4,747 次，整體仍落後直接進場。

{table(["時期","起點數","直接進場","等縮量回測","等再突破","回測不限量（探索）"], by_period)}

## 03　六種組合的五日檢驗

以下改看各訊號出現後，次日開盤進、持有五日的毛報酬，減去同日起算的合格電子股等權平均。單位為百分點。要通過須三段方向均符合預期，每段至少 30 個訊號日，且全期同方向的校正 t 至少為 3。

{table(["組合","預期","筆數",*PERIODS,"全期","校正 t","判定"],main)}

- **A、B** 分別要求前 60 日最高價不超過最低的 1.25 倍再帶量突破，以及前 20 日已上漲至少 25%、位居高檔再爆出兩倍量長紅。高檔爆量後的五日報酬沒有穩定落後。
- **C、D** 分別看上升的 20 日均線附近收長下影，以及突破後回到原前高。兩者都要求縮量，都有一期落後。
- **E、F** 分別看加權下跌至少 2% 時仍帶量收強，以及上半區連兩日量縮小黑後長紅帶量過高。E 早期只有 20 個訊號日。F 全期表現最弱，不能據此反向操作。

## 04　量能有沒有額外作用？

只保留同一天同時有符合與不符合量能要求的股票，兩邊都具備相同的位置及 K 棒條件。以下數字是符合組減未符合組的五日平均報酬，單位為百分點。這個比較回答的是加上量能條件有沒有改善篩選。

{table(["組合","可比較日數",*PERIODS,"全期","校正 t"],volume)}

縮量回測在 272 個可比較日平均領先 0.44 個百分點，但校正 t 僅 0.80。盤整突破的 2,433 筆訊號中有 2,407 筆本來就帶量，對照太少。逆勢帶量收紅在早期也只有 17 個可比較日。

下面逐步加入位置或先前走勢，再加量能，顯示各組相對電子股的五日表現。最後一欄為完整組合從訊號收盤至次日開盤的相對跳空，無法列入開盤後買進的報酬。各欄涵蓋的訊號日不同，應配合上表閱讀。

{table(["組合","起始型態","單看 K 棒","加入位置或前序條件","再加量能","隔夜跳空"],levels)}

## 05　等到下一根，訊號本身更強嗎？

每一步都從自己的確認日之後重新計五日，各自只要求五日報酬完整。因此，這裡有 9,387 筆突破訊號，第一節要求可追蹤 20 日，只有 9,267 筆起點。末欄是當天訊號組平均領先電子股的日期比例。

{table(["階段","筆數","日數",*PERIODS,"全期","領先日占比"], stages)}

再突破三段只有 17、15、16 個訊號日，未達最低樣本要求。縮量回測雖然全期略優於突破，最近一段卻由領先 0.79 變成落後 0.37 個百分點，沒有逐步增強的證據。

## 資料與限制

使用本機電子股還原日線快照，20 日均成交額至少 2,000 萬元。量比用成交股數除以前 20 日均量，不含當天。大盤跌幅用加權指數收盤價。未模擬漲跌停排隊、資金再配置、同時持股限制或產業分類存活偏差。等待時部位較少，這裡沒有比較相同風險下的績效。

各段進出場不跨界。Newey–West 校正按交易日計，五日持有落後四日，同起點比較落後十九日。這批歷史資料先前已用於其他研究，尚待新資料驗證。日線突破和現行 AI 週線策略有不同進場條件，本輪不調整正式策略。

[設計與判準](lin_round16/design.md) · [1、5、20 日統計](lin_round16/summary.csv) · [量能對照](lin_round16/volume.csv) · [同起點比較](lin_round16/plans.csv) · [等待差額拆解](lin_round16/diagnosis.csv) · [逐筆追蹤](lin_round16/ledger.csv) · [判定結果](lin_round16/verdict.csv)

CSV 中報酬均以小數儲存。summary 的 excess 是相對電子股報酬，volume 是量能兩組差額，plans 是相對直接進場的淨差額。ledger 中未進場記零，訊號欄空白。
"""


def explorer(dx):
    buttons, panels = [], []
    for i, t in enumerate([ALL, *PERIODS]):
        buttons.append(f'<button type="button" aria-pressed="{str(not i).lower()}" data-i="{i}">{t}</button>')
        d = dx[dx.period == t]
        parts = []
        for z in d.itertuples():
            width = abs(z.delta)*100*14
            left = 50-width if z.delta < 0 else 50
            color = "#a23826" if z.delta < 0 else "#006961"
            parts.append(f'<li><span>{z.name}</span><i><b style="left:{left}%;width:{width}%;background:{color}"></b>'
                         f'</i><strong style="color:{color}">{fmt(z.delta,100,3)}</strong></li>')
        hidden = "hidden" if i else ""
        panels.append(f'<section {hidden}><ul>{"".join(parts)}</ul>等待相對直接進場合計 {fmt(d.delta.sum(),100,3)} 個百分點</section>')
    return ('<aside><h3>切換時期查看等待的得失</h3><nav>'+"".join(buttons)+'</nav>'
            '<small>左側為等待少賺的部分，右側為等待改善的部分。單位為百分點。</small>'
            + "".join(panels) + '</aside>')


EXTRA = """
aside{background:#f4f8fa;padding:1em;border-radius:8px}aside h3{margin:0}aside ul{padding:0}
aside li{display:grid;grid-template-columns:minmax(8em,1fr) 3fr 4.5em;gap:8px;align-items:center;font-size:14px}
aside i{height:28px;display:block;position:relative;background:linear-gradient(90deg,transparent 49.8%,#afc2c9 49.8% 50.2%,transparent 50.2%)}
aside b{height:14px;top:7px;position:absolute}aside strong{text-align:right;font-variant-numeric:tabular-nums}
button{cursor:pointer;background:white;border:1px solid #126961;color:#126961;padding:.5em;margin:6px 5px 6px 0}
button[aria-pressed=true]{color:white;background:#126961}nav{display:flex;flex-wrap:wrap}
@media print{aside{display:none}}
"""
JS = """
const buttons=document.querySelectorAll('aside button'),panels=document.querySelectorAll('aside section');
buttons.forEach((button,i)=>button.onclick=()=>{
  buttons.forEach((b,j)=>b.setAttribute('aria-pressed',i===j));
  panels.forEach((panel,j)=>panel.hidden=i!==j);
});
"""


def build():
    s,v,p,dx = load()
    md = markdown(s,v,p,dx)
    REPORT.with_suffix(".md").write_text(md, encoding="utf-8")
    html = MarkdownIt().enable("table").render(md)
    html = html.replace("<table>", "<div><table>").replace("</table>", "</table></div>")
    html = html.replace("<p>下表是看到", explorer(dx)+"<p>下表是看到")
    doc = ('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width,initial-scale=1">'
           '<title>強哥研究第十六輪｜突破之後，值得等回測嗎？</title>'
           f'<style>{STYLE}{EXTRA}</style><main>{html}</main><script>{JS}</script></html>')
    REPORT.with_suffix(".html").write_text(doc, encoding="utf-8")


if __name__ == "__main__":
    build()

