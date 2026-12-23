from pathlib import Path
import pandas as pd
folder=Path(__file__).resolve().parent/'factors'
s=pd.read_csv(folder/'summary.csv')
y=pd.read_csv(folder/'yearly.csv')
html="""<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>A40 與 A80｜台股選股條件比較</title>
<style>
*{box-sizing:border-box}body{font:15px/1.6 system-ui,"Microsoft JhengHei",sans-serif;background:#f4f6f7;color:#173443;margin:0}main{max-width:1300px;margin:0 auto;padding:30px 4%}h1{margin:4px 0 12px;line-height:1.28;font-size:30px}h2{font-size:19px;margin:0 0 10px}p{margin:6px 0 12px}.tag{font-size:13px;letter-spacing:1px;color:#16665f;font-weight:700}.flex,.summary{display:flex;flex-wrap:wrap;gap:12px;margin:20px 0}section,article{border:1px solid #d9e3e8;border-radius:12px;background:white;padding:17px;margin:15px 0}article{flex:1;min-width:240px;margin:0;border-top:4px solid #157164}strong{font-size:23px;display:block;color:#116658}select,button{font:inherit;background:white;border:1px solid #a4bdc6;border-radius:6px;padding:6px 10px;color:inherit;cursor:pointer;max-width:100%}button{padding:3px 8px}button:hover,button:focus{background:#c9e8de}.wrap{overflow:auto}table{border-spacing:0;text-align:right;white-space:nowrap;width:100%;font-variant-numeric:tabular-nums;font-size:14px}th,td{padding:7px 9px;border-bottom:1px solid #e3ebee}th{color:#496170;background:#eaf0f3}td:first-child,th:first-child{text-align:left;position:sticky;left:0;background:white}tr.sel td{background:#e4f3ed}td.sep,th.sep{border-left:2px solid #d5e2e6}tr:hover td{background:#f0f6f9}.neg{color:#ab4418}.pos{color:#096356}.sub{color:#47636f;font-size:14px}a{color:#106e68}details{margin:18px 0}summary{cursor:pointer;font-weight:700}label{font-weight:600}label select{margin-left:6px}aside{background:#e5efef;border-radius:10px;padding:12px 16px}
@media(max-width:700px){main{padding:20px 3%}h1{font-size:24px}.flex label{display:flex;flex-direction:column;min-width:128px}section{padding:10px}td,th{padding:6px}label select{margin:0}.summary{gap:8px}}
</style><main>
<div class="tag">台股日線研究　／　資料截至 2026-12-22</div>
<h1>哪些條件改善了多頭回檔策略？</h1>
<aside>近期純電子的 A40、A80 單加族群強度，勝率都超過 70%。含傳產的 A80 加投信與族群後，勝率為 71.05%。三項全加使兩個主要股票池的 A80 勝率降到六成以下。</aside>
<div class="flex">
<label>出場<select id="strategy"><option>A40</option><option>A80</option></select></label>
<label>期間<select id="phase"><option value="test">2024–2026 近期</option><option value="validation">2021–2023 驗證</option><option value="train">2016–2020 開發</option><option value="continuous">2016–2026 連續</option></select></label>
<label>右側股票池<select id="pool"><option value="tech">電子九業</option><option value="expanded">電子＋金融＋生技</option></select></label>
</div><div id="period" class="sub"></div>
<section><h2>同一出場規則，分開重跑兩個股票池</h2>
<p class="sub">按條件名稱查看下方逐年表現。各列獨立持倉，交易可能重複。單筆已扣成本，組合欄是累計報酬。</p>
<div class="wrap"><table id="compare"></table></div></section>
<h2 id="focused"></h2><div class="summary" id="summary"></div>
<section><h2>按訊號年度分組</h2><div class="wrap"><table id="annual"></table></div></section>
<details open><summary>篩選與風險說明</summary>
<p>籌碼要求近 5 日外資合計買超且融資餘額相較 5 日前未增加。投信要求近 5 日合計買超。族群要求產業近 20 日還原報酬中位數為正，並在全市場各業中達第 70 百分位。最後兩列把籌碼拆開測試。</p>
<p>每檔投入前日淨值 4%，最多十檔，每日按均成交額取前兩檔。勝率以淨報酬大於零計。A40 停利 8%、停損 12%、最長 40 日，A80 分別為 12%、18%、80 日。跳空和跌停可使損失超過停損值。</p>
<p>同一批歷史已在前輪使用，近期結果屬探索性分析。採現在主檔和產業分類，存在存活者與分類偏差。資金使用率隨篩選條件改變。資料庫缺乏完整歷史題材成分，本頁僅以產業衡量族群。</p></details>
<p><a href="README.md">研究說明</a>　<a href="summary.csv">結果 CSV</a>　<a href="trades.csv">交易 CSV</a>　<a href="stress.csv">壓力測試</a></p>
</main><script>
const S=SUMMARY_DATA,Y=YEAR_DATA;
const names={base:'原版',C:'籌碼',T:'投信',G:'族群',CT:'籌碼＋投信',CG:'籌碼＋族群',TG:'投信＋族群',any2:'至少兩項',CTG:'三項全加',F:'只加外資',M:'只加融資'};
const pn={all:'含傳產',tech:'電子九業',expanded:'電子＋金融＋生技'};
const el=id=>document.getElementById(id),num=v=>v.toFixed(2),pct=v=>num(v)+'%',signed=v=>(v>0?'+':'')+num(v);
let rule='CTG';
function pick(k){rule=k;draw()}
function draw(){
let A=el('strategy').value,P=el('phase').value,R=el('pool').value,ps=['all',R];
let sr=S.filter(v=>v.phase===P&&v.case===A), yr=Y.filter(v=>v.phase===P&&v.case===A&&v.rule_id===rule);
let get=(p,r)=>sr.find(v=>v.pool===p&&v.rule_id===r);
el('period').textContent='訊號截止 '+({train:'2020-09-03',validation:'2023-09-01',test:'2026-08-21',continuous:'2026-08-21'})[P]+'，末段保留 82 個交易日結算。'+(P==='continuous'?'連續持倉，不在分段點重置。':'期初空手。');
const head=k=>'<thead><tr><th>'+k+'</th>'+ps.map(p=>'<th colspan="5" class="sep" style="text-align:center">'+pn[p]+'</th>').join('')+'</tr><tr><th></th>'+ps.map(p=>'<th class="sep">筆數</th><th>勝率</th><th>單筆均值</th>'+(k==='條件'?'<th>組合</th><th>最大回撤</th>':'<th>獲利因子</th><th>勝筆</th>')).join('')+'</tr></thead>';
function vals(v,annual=false){return v?'<td class="sep">'+v.n+'</td><td>'+pct(v.win)+'</td><td class="'+(v.mean<0?'neg':'pos')+'">'+signed(v.mean)+'%</td>'+(annual?'<td>'+num(v.pf)+'</td><td>'+v.wins+'</td>':'<td>'+signed(v.total)+'%</td><td>'+pct(v.mdd)+'</td>'):'<td colspan="5">—</td>'}
el('compare').innerHTML=head('條件')+'<tbody>'+Object.keys(names).map(k=>'<tr class="'+(k===rule?'sel':'')+'"><td><button onclick="pick(this.value)" value="'+k+'">'+names[k]+'</button></td>'+ps.map(p=>vals(get(p,k))).join('')+'</tr>').join('')+'</tbody>';
el('focused').textContent=A+'　／　'+names[rule]+' 相對各自原版';
el('summary').innerHTML=ps.map(p=>{let v=get(p,rule);return '<article>'+pn[p]+'<strong>勝率 '+signed(v.delta_win)+' 個百分點</strong>每筆均值 '+signed(v.delta_mean)+' 個百分點 · 組合 '+signed(v.delta_total)+' 個百分點<br>平均持有 '+num(v.held)+' 檔 · 最差單筆 '+pct(v.worst)+'</article>'}).join('');
el('annual').innerHTML=head('年度')+'<tbody>'+[...new Set(yr.map(v=>v.year))].sort().map(y=>'<tr><td>'+y+'</td>'+ps.map(p=>vals(yr.find(v=>v.year===y&&v.pool===p),true)).join('')+'</tr>').join('')+'</tbody>';
}
for(let id of ['strategy','phase','pool'])el(id).onchange=draw;draw()
</script></html>"""
(folder/'compare.html').write_text(html.replace('SUMMARY_DATA',s.to_json(orient='records')).replace('YEAR_DATA',y.to_json(orient='records')),encoding='utf8')
