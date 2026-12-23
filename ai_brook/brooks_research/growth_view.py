from pathlib import Path
import pandas as pd
p=Path(__file__).resolve().parent/'growth'
d=pd.read_csv(p/'summary.csv')
cols=['phase','pool','filter_id','strategy','screen','n','win','mean','mdd','profit_ntd','worst','avg_positions','hold','over10','delta_mean','delta_win']
html="""<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>台股 B2 與 B3｜營收、大盤與成本線</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#193743;background:#f3f6f6;font:15px/1.65 system-ui,"Microsoft JhengHei",sans-serif}main{max-width:1250px;margin:auto;padding:24px 3%}h1{font-size:28px;margin:0}h2{font-size:18px;margin:4px 0 10px}p{margin:8px 0 12px}.tag{font-weight:650;color:#006d60;letter-spacing:1px;font-size:13px}aside{border-left:4px solid #c6872b;background:#fff7e9;padding:12px 16px;margin:14px 0}section,article{border:1px solid #d3e1e4;padding:16px;background:white;border-radius:12px;margin:14px 0}.row,.filters{display:flex;flex-wrap:wrap;gap:12px}.filters{margin:12px 0}label{font-weight:600}select,button{font:inherit;border:1px solid #adc1c8;border-radius:6px;background:white;color:inherit;padding:5px 9px;max-width:100%;cursor:pointer}button{padding:3px 8px}.sel button,button:hover{color:white;background:#0b675f}article{flex:1;min-width:230px;margin:0;border-top:4px solid #0b675f}article+article{border-top-color:#305b99}b{font-size:23px;display:block}.sub{color:#47616d;font-size:14px}.wrap{overflow:auto}table{font-variant-numeric:tabular-nums;border-spacing:0;width:100%;font-size:14px;white-space:nowrap;text-align:right}th,td{padding:6px 9px;border-bottom:1px solid #e1ebed}th{background:#e8f0f1}th:first-child,td:first-child{position:sticky;left:0;text-align:left;background:white}tr.sel td{background:#e3f4ef}.sep{border-left:2px solid #dde8eb}a{color:#09695e}summary{cursor:pointer}footer{margin:16px 0}.good{color:#096455;font-weight:bold}.bar{height:7px;background:#e2ecec;margin:6px 0 12px;border-radius:6px;overflow:hidden}.bar div{background:#0b7165;height:100%}article+article .bar div{background:#305b99}
@media(max-width:650px){main{padding:16px 3%}h1{font-size:23px}section,article{padding:10px}td,th{padding:6px}.filters label{display:flex;flex-direction:column}}
</style><main>
<div class="tag">台股策略研究　／　資料截至 2026-12-22</div><h1>加入營收與市場條件後，B2 和 B3 的表現</h1>
<aside>前 15 大分點資料未涵蓋回測期間，無法驗證原主力成本線。下方的投信、外資均為個別法人波段成本估算，僅供替代測試。</aside>
<div class="filters"><label>回測期間　<select id="phase"><option value="test">2024–2026 近期</option><option value="continuous">2016–2026 連續</option><option value="train">2016–2020 開發</option><option value="validation">2021–2023 驗證</option></select></label>
<label>股票池　<select id="pool"><option value="all">含傳產</option><option value="tech">純電子九業</option><option value="expanded">電子＋金融＋生技</option></select></label>
<label>既有篩選　<select id="base"><option value="TG">投信買超＋強勢族群</option><option value="CG">籌碼＋強勢族群</option><option value="G">強勢族群</option><option value="base">僅原始回檔訊號</option></select></label></div>
<p id="info" class="sub"></p>
<div class="row" id="cards"></div>
<section><h2>各條件分開重跑，點左側名稱可更新上方比較</h2>
<p class="sub">每檔投入前日總淨值 4%，最多十檔。單筆均值為扣成本後報酬。損益為 100 萬元整段累計獲利或虧損。兩個目標均已達到的均值用粗體，門檻按未四捨五入數字檢查。</p>
<div class="wrap"><table id="grid"></table></div>
<p>成長要求當月營收年增率為正。加速要求近三個月合計營收年增率高於再往前三個月。大盤要求指數站上 20 日線，20、60、120 日線依序由高到低，且 60 日線上升。成本要求收盤高於所選法人的估計成本。</p></section>
<button id="case">查看長期最接近雙門檻的候選</button>
<div id="caseinfo"></div><footer><a href="README.md">方法與判讀</a>　<a href="summary.csv">全部數據</a>　<a href="test_trades.csv">近期主要交易</a>　<a href="candidate_trades.csv">候選交易</a></footer>
</main><script>
const s=SOURCE,el=k=>document.getElementById(k),v=k=>el(k).value,money=n=>n.toLocaleString('en-US'),sg=x=>x>=0?'+':'',pct=x=>(Math.abs(x-10)<.005&&x<10?x.toFixed(4):x.toFixed(2))+'%';
const letters={R:'成長',A:'加速',M:'大盤',I:'投信成本',F:'外資成本'},names=k=>k==='original'?'原版':k.split('').map(a=>letters[a]).join('＋');
const rules=['original','R','A','M','I','F','RA','RAM','RAMI','RAMF','RM','AM','RI','RF','AI','AF','MI','MF','RAI','RAF','RMI','RMF','AMI','AMF'];let selected='RAMF';
function choose(q){selected=q;draw()}
function draw(){
const z=s.filter(a=>a.phase===v('phase')&&a.pool===v('pool')&&a.filter_id===v('base'));
const get=(k,q)=>z.find(a=>a.strategy===k&&a.screen===q);
el('info').textContent='訊號截至 '+({test:'2026-06-24',continuous:'2026-06-24',train:'2020-07-09',validation:'2023-07-06'})[v('phase')]+'。B2 停利 30%、停損 10%。B3 停利 50%、停損 12%。皆最長持有 120 個交易日，遇停牌或跌停可能延後。';
el('cards').innerHTML=['B2','B3'].map(k=>{const r=get(k,selected);if(!r.n)return '<article>沒有成交</article>';return '<article>'+k+'　'+names(selected)+'<b>期末 '+money(1000000+r.profit_ntd)+' 元</b>勝率 '+pct(r.win)+'　每筆平均 '+pct(r.mean)+'　共 '+r.n+' 筆<div class="bar"><div style="width:'+r.win+'%"></div></div><div class="sub">較原版勝率 '+sg(r.delta_win)+r.delta_win.toFixed(2)+'，單筆均值 '+sg(r.delta_mean)+r.delta_mean.toFixed(2)+' 個百分點<br>平均持有 '+r.hold.toFixed(1)+' 天 · 最差單筆 '+pct(r.worst)+' · 賺逾 10% 占 '+pct(r.over10)+'</div></article>'}).join('');
let header=['B2','B3'].map(k=>'<th class="sep" colspan="5" style="text-align:center">'+k+'</th>').join('');
let labels='<th class="sep">筆數</th><th>勝率</th><th>單筆均值</th><th>損益（元）</th><th>最大回撤</th>';
el('grid').innerHTML='<thead><tr><th>新增條件</th>'+header+'</tr><tr><th></th>'+labels.repeat(2)+'</tr></thead><tbody>'+rules.map(q=>'<tr class="'+(selected===q?'sel':'')+'"><td><button value="'+q+'" onclick="choose(this.value)">'+names(q)+'</button></td>'+['B2','B3'].map(k=>{let r=get(k,q);return r.n?'<td class="sep">'+r.n+'</td><td>'+pct(r.win)+'</td><td class="'+(r.win>=60&&r.mean>=10?'good':'')+'">'+pct(r.mean)+'</td><td>'+money(r.profit_ntd)+'</td><td>'+pct(r.mdd)+'</td>':'<td colspan="5">無交易</td>'}).join('')+'</tr>').join('')+'</tbody>';
el('caseinfo').textContent=selected==='I'&&v('phase')==='continuous'&&v('base')==='G'&&v('pool')==='expanded'?'B3 長期均值 9.9973%，仍低於 10%。這是回測後選出的候選，沒有要求營收成長、加速或額外的大盤條件。':'';
}
el('case').onclick=()=>{el('phase').value='continuous';el('pool').value='expanded';el('base').value='G';choose('I');window.scrollTo(0,0)};
for(let id of ['phase','pool','base'])el(id).onchange=draw;
draw()
</script></html>"""
(p/'compare.html').write_text(html.replace('SOURCE',d[cols].to_json(orient='records',double_precision=8)),encoding='utf8')
