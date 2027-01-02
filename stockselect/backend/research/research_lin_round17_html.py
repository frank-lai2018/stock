"""Render Round 17 tables and a self-contained comparison by time period."""
from markdown_it import MarkdownIt
import pandas as pd

from research_lin_round17 import OUT, FULL, judge
from research_lin_round15_html import STYLE, table

REPORT = OUT.parent/"lin_round17_20261221"
NAMES = dict(full="一次到位",probe="只買三成",staged="三段加碼",
             full_K="一次到位＋K 停損",probe_K="只買三成＋K 停損",staged_K="三段加碼＋K 停損")
POOLS = dict(week="AI 週線",day="電子股日線")
PERIODS = ["2012-16","2017-23","2024-26",FULL]


def read():
    df = pd.read_csv(OUT/"paired.csv")
    verdict,adopt = judge(df)
    assert not verdict.passed.any() and not adopt, "Results changed, review interpretation"
    accounts = pd.read_csv(OUT/"accounts.csv").set_index(["pool","segment","variant"])
    pair = df.set_index(["pool","segment","variant","parent"])
    controls = pd.read_csv(OUT/"fixed35.csv").set_index(["segment","variant"])
    exits = pd.read_csv(OUT/"early_exit.csv").set_index(["pool","segment"])
    return accounts,pair,controls,exits


def overview(a,pool,t):
    rows = []
    for k,title in NAMES.items():
        q = a.loc[pool,t,k]
        rows.append([title, f"{q.cagr:.2f}%",f"{q.mdd:.2f}%",f"{q.sharpe:.2f}",f"{q.invested:.2f}%",
                     f"{q.entries:g}",f"{q.add_d:g}",f"{q.add_r:g}",f"{q.stops:g}"])
    return table(["配置","年化","最大回檔","夏普","平均投入","首筆","回測加碼","再突破加碼","停損"],rows)


def report(a,p,f,e):
    base,st,sk,fk = [a.loc["week",FULL,k] for k in ("full","staged","staged_K","full_K")]
    wk = e.loc["week",FULL]
    comp,control,early,segments = [],[],[],[]
    for v,b in [("staged_K","full"),("full_K","full"),("staged_K","staged"),
                ("staged","probe"),("staged_K","probe_K")]:
        q = p.loc["week",FULL,v,b]
        comp.append([NAMES[v]+" 對 "+NAMES[b],*[f"{p.loc[('week',t,v,b),'gain']:+.2f}" for t in PERIODS],
                     f"{q.risk:+.2f}",f"{q.beat_pct:g}%"])
    for k in ("staged","staged_K"):
        x = f.loc[FULL,k]
        control.append(["固定 35%"+("＋K 停損" if k.endswith("_K") else ""),f"{x.fixed_invested:.2f}%",
                        f"{x.fixed_cagr:.2f}%",f"{x.fixed_mdd:.2f}%",f"{x.gain:+.2f}",f"{x.beat_pct:g}%"])
    for pool,title in POOLS.items():
        z = e.loc[pool,FULL]
        early.append([title,int(z.common),int(z.early),f"{z.better_pct:.1f}%",f"{z['median']:+.2f}",
                      f"{z['mean']:+.2f}",int(z.recovered)])
        for k in ("full","staged","full_K","staged_K"):
            segments.append([title+"・"+NAMES[k],*[f"{a.loc[(pool,t,k),'cagr']:.2f}%" for t in PERIODS]])
    etf = pd.read_csv(OUT.parent/"lin_round12"/"benchmark.csv").set_index("segment")
    segments.append(["0050 含息",*[f"{etf.loc[t,'cagr']:.2f}%" for t in PERIODS]])
    return f"""# 突破先買三成，等回測再加碼值得嗎？

**強哥研究第十七輪　｜　2012 年至 2026 年 12 月 18 日　｜　各方案 200 組排序**

維持原有週線策略。2017 年以來，三段加碼搭配突破 K 低點停損，年化從 {base.cagr:.2f}% 降到 {sk.cagr:.2f}%，最大回檔從 {base.mdd:.2f}% 縮到 {sk.mdd:.2f}%。平均投入從 {base.invested:.2f}% 降至 {sk.invested:.2f}%，大部分資金留在現金。單獨加入 K 棒停損，年化降到 {fk.cagr:.2f}%，最大回檔反而加深至 {fk.mdd:.2f}%。

## 01　週線策略的六種配置

每檔預算是進場前一日帳戶權益的一成。「三段加碼」用這筆預算的 30% 試單、30% 在縮量回測後買入、40% 在再度帶量突破後買入。沒有等到的部分保留現金。以下均為 2017–26 年各指標跨排序的中位數。

{overview(a,"week",FULL)}

現行規則一次買足單檔預算，最多持有十檔。加入 K 停損的分批方案中，首筆有 {sk.entries:g} 次，等到回測加碼 {sk.add_d:g} 次，能買滿最後四成只有 {sk.add_r:g} 次。計數為各欄中位數，半筆是中間兩組取平均。期末未出的部位計入淨值，停損欄只計觸價與延後停損，未含大盤與移動停利出場。

## 02　分開衡量加碼和停損

下表每列用相同排序逐組相減後取中位數。四個期間列年化差，回檔差與勝出比例列 2017–26 全期。差額單位是百分點，回檔差為正代表跌幅較小。勝出比例指年化較高的排序占比。

{table(["前方案減後方案",*PERIODS,"回檔差","勝出比例"],comp)}

**加碼的優勢集中在近期。** 不加 K 停損時，分批比永遠只買三成的全期年化高，但 2017–23 落後。與一次到位比較，分批讓許多一路上漲、沒有回測的部位始終只有三成。

**停損更近也可能增加帳戶回檔。** 只更動停損的週線帳戶，停損次數由 {base.stops:g} 增至 {fk.stops:g}。較快出場釋放了空位，後續持股及再進場機會也會改變。

## 03　控制資金投入後，分批還有優勢嗎？

以下是看到主結果後追加的週線對照。把單檔預算的 35% 在首次突破買入，此後不加碼。選擇 35% 是為了接近分批組實際投入比例，兩組風險仍有差距。

{table(["對照組","平均投入","年化","最大回檔","分批年化差","分批勝出比例"],control)}

不用 K 停損時，分批的平均投入 {st.invested:.2f}%，固定 35% 的平均投入 {f.loc[(FULL,"staged"),"fixed_invested"]:.2f}%，兩者年化相近。加入 K 停損後，分批年化低於同樣用 K 停損的固定 35% 組。沒有看到穩定的加碼優勢。

## 04　提前停損，少賠還是錯過反彈？

事後檢查兩種停損都能進場的全部候選，逐筆比較同一買價的最終淨報酬。只看 K 停損提早至少一個交易日賣出的情形。差額為 K 停損減原規則，單位為百分點。候選未套用帳戶名額限制，各筆等權。

{table(["訊號","共同候選","提早出場","提早較好","中位差","平均差","原規則最終獲利筆數"],early)}

週線提前出場的樣本中，{wk.better_pct:.1f}% 的結果較好，但平均報酬由 {wk.normal:.2f}% 變成 {wk.tight:.2f}%。原規則續抱至出場仍能獲利的有 {int(wk.recovered)} 筆。這是事後分組，不代表當時可以辨識哪些股票會反彈。

## 05　換成第十六輪的日線突破

{overview(a,"day",FULL)}

日線採長紅過前 60 日高、量比至少 1.5，沿用 20 日冷卻。排除大盤與等權電子股同時跌破季線的訊號。這裡使用十檔帳戶、移動停利及市場出場，不沿用第十六輪固定持有 20 日的結算方式。

## 06　不同時期的年化報酬

{table(["策略",*PERIODS], segments)}

2017–26 是連續模擬，另拆出 2017–23 與 2024–26 兩段。2012–16 為獨立帳戶。0050 使用第十二輪相同含息資料，作為被動比較，並未扣交易成本。

## 方法、判準與限制

- 週線沿用現行九大 AI 候選。週四收盤確認，突破 K 的低點與高點只看該週已發生的交易日。日線用突破日高低點。首次回測須在十日內，低點距原前高不超過 2%、收盤守住，量比不高於 0.8。再突破須在第十五日內，收紅過突破 K 最高點且量比至少 1.2。每次確認後次交易日開盤買入。
- 原停損設在首次買價下方 20%。K 停損取原停損與突破 K 低點較高者，觸價即出。首次開盤已失守不買，持有中跳空失守按開盤出。共同採最高收盤回落 15% 或雙破季線次日開盤出場。加碼不重設高點。
- 來回稅費 0.6%，單邊滑價 0.1%。每日估值預扣成本。當日賣出資金和空位次日才可使用。沿用原模型由全日行情排除一價買進、鎖跌停延後賣出，不能完整重現開盤時的可成交性。允許加碼當天盤中觸價賣出，未模擬整張、排隊或帳戶當沖限制。
- 兩組各自以一次到位、原停損為對照。全期配對年化須提高、最大回檔不得加深，兩段年化均不得退步。完整方案還須在週線勝過三成試單加 K 停損。兩組均未達標。200 種排序只反映同日選股順序的不確定性，歷史 AI 名單與同一批行情反覆使用的偏差仍在。
- [研究設計](lin_round17/design.md) · [各期結果](lin_round17/accounts.csv) · [配對比較](lin_round17/paired.csv) · [各組排序](lin_round17/seeds.csv) · [首組成交紀錄](lin_round17/ledger_seed0.csv) · [提早出場](lin_round17/early_exit.csv) · [固定部位](lin_round17/fixed35.csv) · [判定](lin_round17/verdict.csv)
"""


def explorer(a):
    import json
    opts = lambda pairs: "".join(f'<option value="{k}">{v}</option>' for k,v in pairs)
    data = {pool+t:[[name,*[round(float(a.loc[(pool,t,k),c]),2) for c in ("cagr","mdd","invested")]]
                    for k,name in NAMES.items()] for t in PERIODS for pool in POOLS}
    return f"""<aside><header><b>比較六種配置</b>
    <select aria-label="訊號來源" id="pool">{opts(POOLS.items())}</select>
    <select aria-label="期間" id="period">{opts((t,t) for t in [FULL,*PERIODS[:-1]])}</select>
    <select aria-label="指標" id="metric">{opts([(1,"年化報酬"),(2,"最大回檔"),(3,"平均投入")])}</select></header>
    <section aria-live="polite"></section><small>長條以零為起點，負數向左。各視圖按當頁數值調整刻度。</small>
    <script>
    const data={json.dumps(data,ensure_ascii=False)};
    const get=id=>document.getElementById(id).value;
    function plot() {{
      const rows=data[get('pool')+get('period')], k=Number(get('metric'));
      const max=Math.max(...rows.map(r=>Math.abs(r[k])),1);
      const side=k===2?98:rows.some(r=>r[k]<0)?50:2;
      document.querySelector('aside section').innerHTML=rows.map(r=>{{
        const width=Math.abs(r[k])/max*(side===50?48:96);
        const left=r[k]<0?side-width:side;
        const color=r[k]<0?'#aa442b':'#147767';
        return '<article><span>'+r[0]+'</span><i><em style="left:'+side+'%"></em><b style="left:'+left+'%;width:'+width+'%;background:'+color+'"></b></i><strong>'+r[k].toFixed(2)+'%</strong></article>';
      }}).join('');
    }}
    document.querySelectorAll('aside select').forEach(el=>el.onchange=plot);
    plot();
    </script></aside>"""


EXTRA = """
aside{background:#f3f7f7;border-radius:10px;padding:18px}header{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:15px}
header b{margin-right:auto}select{padding:5px;background:white;color:#134c4f;border:1px solid #94b7b6;border-radius:5px}
article{display:grid;grid-template-columns:minmax(100px,24%) 1fr 65px;align-items:center;gap:6px;font-size:14px;padding:3px}
article i{position:relative;height:22px}article em,article b{position:absolute;top:3px;height:16px}
article em{width:1px;background:#9fafba;top:-3px;height:28px}article strong{text-align:right;font-variant-numeric:tabular-nums}
@media print{aside{display:none}}
"""


def build():
    a,p,f,e = read()
    md = report(a,p,f,e)
    REPORT.with_suffix(".md").write_text(md,encoding="utf-8")
    html = MarkdownIt().enable("table").render(md)
    html = html.replace("<table>", "<div><table>").replace("</table>", "</table></div>")
    html = html.replace("<h2>01",explorer(a)+"<h2>01")
    doc = ('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width,initial-scale=1">'
           '<title>強哥研究第十七輪｜試單、回測加碼與 K 棒停損</title>'
           f'<style>{STYLE}{EXTRA}</style><main>{html}</main></html>')
    REPORT.with_suffix(".html").write_text(doc,encoding="utf-8")


if __name__ == "__main__":
    build()
