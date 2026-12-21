"""Build the Round 18 standalone interactive report and Markdown companion."""
import json
import pandas as pd
from markdown_it import MarkdownIt

from research_lin_round15_html import STYLE, table
from research_lin_round18 import OUT, MAIN, LEVELS, RULES, SEGS, FULL

REPORT = OUT.parent/"lin_round18_20261221"
POOLS = dict(week="AI 週線",day="電子股日線")
STATES = dict(same="當日收回",next="隔日才收回",below="連兩日收破")


def load():
    def read(file):
        return pd.read_csv(OUT/(file+".csv"))
    a = read("accounts").set_index(["pool","segment","variant"])
    rec = read("recovery").set_index(["pool","segment","level"])
    f = read("forward").set_index(["pool","segment","level","state","volume"])
    verdict = read("verdict")
    matched = read("matched").set_index(["pool","variant"])
    assert len(a)==208 and a.index.is_unique
    assert set(verdict[verdict.passed].variant)=={"SI","WC","SV"}
    assert not verdict[verdict.primary].passed.any()
    assert (rec[["same","next_day","later","persistent"]].sum(axis=1)==rec.complete).all()
    return a,rec,f,matched


def report(a,rec,f,matched):
    w = rec.loc["week",FULL,"W"]
    r = a.xs(("week",FULL),level=("pool","segment"))
    rows = []
    for k in ["base","WI","WC","WD","WV","WF"]:
        x = r.loc[k]
        rows.append(["原策略" if k=="base" else RULES[k[1]],f"{x.cagr:.2f}%",f"{x.mdd:.2f}%",
                     f"{x.sharpe:.2f}",f"{x.defenses:g}",f"{x.gain:+.2f}" if k!="base" else "—"])
    returns,quantity,counts,attempts = [],[],[],[]
    for state,name in STATES.items():
        x = f.loc["week",FULL,"W",state,"all"]
        returns.append([name,int(x.signals),int(x.days),f"{x.raw:+.2f}%",f"{x.excess:+.2f}",
                        f"{x['median']:+.2f}",f"{x.trim:+.2f}",f"{x.positive:.1f}%"])
        small = []
        for v in ("thin","normal","high","black"):
            g = f.loc["week",FULL,"W",state,v]
            small.append(f"{g.excess:+.2f}（{int(g.days)}）")
        quantity.append([name,*small])
    for pool,title in POOLS.items():
        for lvl,name in LEVELS.items():
            x = rec.loc[pool,FULL,lvl]
            counts.append([title,name,int(x.complete),f"{x.quick:.1f}%",f"{x.reclaimed:.1f}%",
                           f"{x.above5:.1f}%",int(x.persistent)])
    for pool,k in [("week","SV"),("day","SI"),("day","WC")]:
        x = a.loc[pool,FULL,k]
        attempts.append([POOLS[pool]+"・"+LEVELS[k[0]]+"／"+RULES[k[1]],
                         *[f"{a.loc[(pool,t,k),'gain']:+.2f}" for t in SEGS],
                         f"{x.risk:+.2f}",f"{x.defenses:g}"])
    comparisons = []
    for pool,lvl in MAIN.items():
        for rule in ("C","D"):
            z = matched.loc[pool,lvl+rule+"_common"]
            comparisons.append([POOLS[pool],RULES[rule],f"{z.cagr:.2f}%",f"{z.mdd:.2f}%",
                                f"{z.vs_touch:+.2f}",f"{z.vs_base:+.2f}"])
    dist = []
    for field,title in [("same","當天收回"),("next_day","次日收回"),("later","第 2 至 5 日才收回"),
                        ("persistent","至第 5 日都未收回")]:
        dist.append([title,int(w[field]),f"{w[field]/w.complete:.1%}"])
    return f"""# 跌破後站回，能當作續抱依據嗎？

**強哥研究第十八輪　｜　2012 年至 2026 年 12 月 18 日　｜　每種帳戶 200 組排序**

AI 週線候選跌破突破週低點後，{w.reclaimed:.1f}% 在當天至第五個交易日之間至少一次收回，第五日收盤在線上的只有 {w.above5:.1f}%。等兩天確認失守再賣，歷史年化高於盤中觸價版，仍落後原策略。**維持原有停損、移動停利與市場出場，不加固定 K 棒停損。**

## 01　跌破後多久收回？

以 2017–26 年 AI 週線候選的突破週低點為防線。每次進場只記首次盤中低於防線，收盤等於或高於防線算收回。原策略持有期間有 {int(w.events)} 次，{int(w.complete)} 次有完整觀察期。這裡不受實際帳戶十檔名額限制。

{table(["第一次收回時間","次數","比例"],dist)}

其中 {int(w.same+w.next_day)} 次在當天或隔天收回，另有 {int(w.later)} 次較晚才收回。共 {int(w.complete-w.persistent)} 次曾收回，其中 {round(w.lost_again*w.complete/100)} 次到第五日又收在線下。這裡的「持續失守」只表示從跌破日到第五日的六次收盤皆在防線下，不代表後續必然走空。

## 02　用突破週低點出場，帳戶有改善嗎？

下表列 2017–26 年 AI 週線帳戶。每檔一次買足核定部位，防線為突破週週一至訊號週四已知的最低價。除盤中觸價外，均在收盤確認後下一個可交易日開盤出清。次數只計新規則改變出場的交易。

{table(["出場條件","年化","最大回檔","夏普","新增出場","年化差"],rows)}

連兩日收破版最大回檔為 {r.loc['WD','mdd']:.2f}%，與原策略的 {r.loc['base','mdd']:.2f}% 接近，配對年化卻落後 {abs(r.loc['WD','gain']):.2f} 個百分點。在 200 種選股排序中，沒有一組年化勝過原策略。爆量長黑版只多出場 {r.loc['WV','defenses']:g} 次，年化最接近原版，仍未過關。

## 03　等確認的好處來自哪裡？

盤中版會略過次日開盤已碰線或跌破的進場，原本的收盤版則保留。事後把收盤版也限制在盤中版相同候選，檢查出場時機的影響。日線用訊號日低點，週線用突破週低點。下表差額單位為百分點。

{table(["股票池","確認方式","年化","最大回檔","對盤中版年化差","對原版年化差"],comparisons)}

週線連兩日確認相對盤中版仍有改善，但與原版差距更大。日線收破版年化略高於原版，最大回檔卻超過 43%。兩個股票池的主要假設均未達升級門檻。

## 04　次日收盤已知的訊息，能預測後續嗎？

只用跌破當日及隔日兩次收盤分組，從再下一個開盤起量 20 日。即使原策略中途出場，也繼續觀察股價。報酬未扣交易成本。相對值扣除同期間電子股等權平均，先按事件日平均，再讓各日等權。中位數及去尾平均都是相對報酬，單位為百分點。

{table(["週線低點","筆數","日數","平均報酬","平均差","中位差","去尾平均差","領先日比例"],returns)}

連兩日失守組的相對平均最高，但中位數為負。去除兩端各 5% 日期後，平均差從 +2.69 降至 +1.26 個百分點。較大的正報酬拉高平均，不能把連跌兩日當成反向買點。此處所需報價與五日收復統計不同，樣本分開計算。

### 量能能否辨認假跌破？

下表為同一批週線候選的後續 20 日相對平均，括號內為事件日數。量比取跌破當日股數除以前 20 日均量。爆量長黑是放量組中黑實體至少占昨收 4% 的子集。少數缺量比樣本只計入上一張總表。

{table(["收盤狀態","縮量 ≤0.8","一般","放量 ≥1.5","其中爆量長黑"],quantity)}

縮量組沒有在所有狀態下勝過放量組。爆量長黑後當天或隔天收回的兩組各只有 9 日，不能用這些平均值設定新的出場條件。

## 05　換一條防線，結論會變嗎？

每個候選以進場前已知的五條固定線分別計算。前波低點取前 60 日內最近一次低於左右各兩日的局部低點，右側兩日必須在訊號日當下已走完。原壓力是前 60 日或前 12 個完整週的最高價。

{table(["股票池","防守線","完整事件","隔日內收回","五日內收回","第五日在線上","全程失守"],counts)}

### 三個探索組合達到數字門檻

兩個股票池各測 25 種組合。以下列出通過各自池內門檻的三種。年度欄為相對原版的配對年化差，回檔差為正代表回檔較小。最後兩欄用 2017–26 全期。

{table(["探索組合",*SEGS,"回檔差","新增出場"],attempts)}

週線以前波低點搭配爆量長黑，新增出場次數的中位數全期僅兩次，2024–26 為零。兩個日線組合在 2012–16 都落後原版，且最近一期配對最大回檔都加深。三者都需要新資料驗證。

## 資料與檢查

- [研究設計](lin_round18/design.md) 參考[第十三輪直播目錄](lin_round13/rules_catalog.md)及本機語音辨識的頸線討論。收復期限及數值是研究設定。兩天沒站回與第五日仍失守不同，後者絕不回填成提早賣出的訊號。
- 事件檢查不計原策略已賣出的當日，無法涵蓋同日硬停損的全部極端下跌。各候選可能重疊，沒有把筆數視為獨立市場樣本。帳戶檢查仍完整保留原策略的 20% 硬停損、最高收盤回落 15% 出場與大盤雙破季線出場。
- 事件要求嚴格跌破，盤中停損則沿用上一輪的觸價含相等。帳戶最多十檔，每檔約一成，雙邊各 0.1% 滑價，來回 0.6% 稅費。沿用原模型對一價買進、鎖跌停賣出的限制，不保證實際成交。週末確認依市場最後交易日，假日提前結週。
- 主要檢驗是日線 L、週線 W 各自的盤中、收盤、連兩收。2017–26 配對年化差須正、最大回檔差非負，2017–23 及 2024–26 年化差均不得為負。2012–16 是獨立帳戶。各指標分別取排序中位數，差額先配對再取中位數。200 組排序反映同日訊號取捨，使用同一批歷史資料，AI 題材名單有事後分類偏差。
- [帳戶數據](lin_round18/accounts.csv) · [判定](lin_round18/verdict.csv) · [收復時間](lin_round18/recovery.csv) · [後續報酬](lin_round18/forward.csv) · [同候選複核](lin_round18/matched.csv) · [逐筆事件](lin_round18/week_events.csv) · [排序明細](lin_round18/seeds.csv)
- 逐筆事件中的 recovery 為首次收回所需交易日，6 表示到第五日仍未收回，−1 表示觀察不足。逐筆 raw 與 excess 使用小數，彙整表的報酬用百分比、差額用百分點。forward 表內有效天數及筆數為 20 日報酬樣本，五日欄位另用完整收復觀察期計算。
"""


def explorer(a):
    cols = ["cagr","mdd","gain","risk","defenses"]
    data = {pool+t:{v:[round(float(row[c]),2) for c in cols] for v,row in
                    a.xs((pool,t),level=("pool","segment")).iterrows()} for pool in POOLS for t in SEGS}
    def select(key, name, options):
        opts = "".join(f'<option value="{v}">{label}</option>' for v,label in options.items())
        return f'<label>{name} <select id="{key}">{opts}</select></label>'
    fields = (select("pool","股票池",POOLS) + select("period","區間",{x:x for x in [FULL,*SEGS[:-1]]})
              +select("metric","指標",dict(enumerate(["年化 %","最大回檔 %","年化差","回檔差","新增出場次數"]))))
    return ('<aside><h3>交叉比較五條防線和五種出場方式</h3><nav>'+fields+'</nav>'
            '<p id="baseline"></p><div id="grid" aria-live="polite"></div>'
            '<small>藍綠代表高於原版，磚紅代表低於原版。回檔差為正時，跌幅較小。次數不分優劣。</small>'
            '<script>const dataset='+json.dumps(data)+',lines='+json.dumps(LEVELS)+',rules='+json.dumps(RULES)+';'
            +SCRIPT+'</script></aside>')


SCRIPT = """
const get=k=>document.getElementById(k);
function draw(){
 const rows=dataset[get('pool').value+get('period').value], m=Number(get('metric').value), base=rows.base;
 get('baseline').textContent='原版年化 '+base[0].toFixed(2)+'%　最大回檔 '+base[1].toFixed(2)+'%';
 const headers=Object.values(rules).map(s=>'<th>'+s+'</th>').join('');
 let html='<table><thead><tr><th>防守點</th>'+headers+'</tr></thead><tbody>';
 for (const [k,label] of Object.entries(lines)){
   html+='<tr><td>'+label+'</td>';
   for(const col of Object.keys(rules)){
     const val=rows[k+col][m], delta=m===4?0:val-base[m];
     const paint=delta>0?'15,126,112':'185,70,46';
     const alpha=Math.min(.36,Math.abs(delta)*.04);
     const shown=m===4?String(val):((m>=2&&val>0?'+':'')+val.toFixed(2)+(m<2?'%':''));
     html+='<td style="background:rgba('+paint+','+alpha+')">'+shown+'</td>';
   }
   html+='</tr>';
 }
 get('grid').innerHTML=html+'</tbody></table>';
}
document.querySelectorAll('aside select').forEach(el=>el.onchange=draw);
draw();
"""
EXTRA = """
aside{background:#f3f8f7;border-radius:8px;padding:16px;margin-top:20px}
aside h3{margin:0 0 10px}aside nav{display:flex;gap:12px;flex-wrap:wrap}
aside select{padding:6px;background:white;border:1px solid #799794;border-radius:4px;color:#164d47}
aside p{font-weight:bold;color:#0c5c53}aside table{text-align:right;background:white}
aside th:first-child,aside td:first-child{text-align:left}
aside small{display:block;margin-top:8px}h3{margin-top:32px}
@media print{aside{display:none}}
"""


def build():
    a,rec,f,matched = load()
    md = report(a,rec,f,matched)
    REPORT.with_suffix(".md").write_text(md,encoding="utf-8")
    html = MarkdownIt().enable("table").render(md)
    html = html.replace("<table>", "<div><table>").replace("</table>", "</table></div>")
    html = html.replace("<h3>三個探索",explorer(a)+"<h3>三個探索")
    doc = ('<!doctype html><html lang="zh-Hant"><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width,initial-scale=1">'
           '<title>強哥研究第十八輪｜真跌破、假跌破與防守點</title>'
           f'<style>{STYLE}{EXTRA}</style><main>{html}</main></html>')
    REPORT.with_suffix(".html").write_text(doc,encoding="utf-8")


if __name__=="__main__":
    build()
