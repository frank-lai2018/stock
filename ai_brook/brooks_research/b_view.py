"""Generate a self-contained Traditional Chinese comparison for all tested exits."""
from b_engine import OUT
import pandas as pd
import json
s=pd.read_csv(OUT/'summary.csv')
y=pd.read_csv(OUT/'yearly.csv')
p=pd.read_csv(OUT/'curves.csv')
curves={'_dates':p.date.unique().tolist()}
for (pool,f,k),g in p.groupby(['pool','filter_id','strategy']):
    curves['-'.join((pool,f,k))]=g.nav_ntd.round().astype(int).tolist()
page="""<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>台股回檔策略｜出場比較</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f4f6f6;font:15px/1.65 system-ui,"Microsoft JhengHei",sans-serif;color:#173845}
main{max-width:1310px;margin:auto;padding:28px 3%}h1{font-size:28px;line-height:1.45;margin:5px 0}h2{font-size:18px;margin:0 0 8px}p{margin:5px 0 12px}.label{font-size:13px;color:#12695f;font-weight:700;letter-spacing:1px}
section,article{border:1px solid #d9e1e4;border-radius:12px;background:white;padding:18px;margin-top:16px}
.controls,.cards{display:flex;flex-wrap:wrap;gap:12px}label{font-weight:600;display:flex;align-items:center;gap:6px}
select,button{border:1px solid #b4c8ce;border-radius:6px;cursor:pointer;background:white;color:inherit;padding:6px 10px;font:inherit}button{padding:3px 10px}button:hover,.on button{background:#146d61;color:white}article{flex:1;min-width:210px;border-top:4px solid #166e66}article+article{border-top-color:#3869a0}b{display:block;font-size:23px}small,.sub{color:#526b75;font-size:14px}.wrap{overflow:auto}table{border-spacing:0;width:100%;text-align:right;font-size:14px;white-space:nowrap;font-variant-numeric:tabular-nums}th,td{padding:6px 9px;border-bottom:1px solid #e1e9eb}th{background:#ebf1f3;font-weight:600}td:first-child,th:first-child{position:sticky;left:0;text-align:left;background:white}tr.on td{background:#eaf5f1}tr:hover td{background:#f0f6f8}td.sep,th.sep{border-left:2px solid #dae5e7}.pos{color:#056353;font-weight:600}.neg{color:#ab4822}.g{color:#12695f}.bl{color:#275b98}svg{width:100%;max-height:265px;display:block}svg text{fill:#536a74;font:14px system-ui}a{color:#12695f}footer{padding:16px 0}summary{cursor:pointer}details{margin-top:16px}
@media(max-width:700px){main{padding:18px 3%}h1{font-size:22px}section,article{padding:10px}.cards{gap:0}td,th{padding:6px}label{flex-wrap:wrap}select{max-width:100%}}
</style><main><div class="label">台股個股研究　／　日線做多　／　資料截至 2026-12-22</div>
<h1>一百萬元，八種出場方式</h1>
<p>同一套多頭回檔訊號，各股票池分開排名和持倉。選擇出場代號，可查看資金走勢、交易風險及各年表現。</p>
<div class="controls">
<label>回測期間<select id="period"><option value="test">2024–2026 近期</option><option value="continuous">2016–2026 連續</option><option value="train">2016–2020</option><option value="validation">2021–2023</option></select></label>
<label>進場加篩<select id="f"><option value="TG">投信＋族群</option><option value="G">族群強度</option><option value="base">不加篩</option><option value="T">投信買超</option><option value="C">籌碼</option><option value="CT">籌碼＋投信</option><option value="CG">籌碼＋族群</option><option value="any2">至少兩項</option><option value="CTG">三項全加</option><option value="F">只加外資</option><option value="M">只加融資</option></select></label>
<label>右側股票池<select id="p"><option value="tech">純電子九業</option><option value="expanded">電子＋金融＋生技</option></select></label>
</div>
<section><h2>出場規則與結果</h2><div class="sub" id="cutoff"></div><div class="wrap"><table id="rows"></table></div>
<p class="sub">單筆均值已扣費稅和滑價。組合損益是以 100 萬元起始資金模擬的累計金額，單位為元。每檔投入前日淨值 4%，最多持有 10 檔，未投入的資金不計息。</p></section>
<section><h2 id="title"></h2><div class="cards" id="cards"></div><div id="chart"></div>
<details open><summary>同一批買點的結果</summary><p id="paired"></p></details></section>
<section><h2>依訊號年分組</h2><div class="wrap"><table id="years"></table></div></section>
<footer>歷史模擬有存活者及選擇偏差，不能保證未來收益。<br><a href="README.md">研究方法與結論</a>　<a href="summary.csv">全部統計</a>　<a href="test_trades.csv">近期主要組合逐筆交易</a>　<a href="continuous_trades.csv">長期主要組合逐筆交易</a></footer></main>
<script>
const S=SUM_DATA,Y=YR_DATA,V=NAV_DATA;
const pool={all:'含傳產',tech:'純電子九業',expanded:'電子＋金融＋生技'},rules={A40:'停利 8%／停損 12%／40 日',A80:'停利 12%／停損 18%／80 日',B1:'停利 20%／停損 8%',B2:'停利 30%／停損 10%',B3:'停利 50%／停損 12%',B4:'跌破 10 日線／停損 8%',B5:'跌破 20 日線／停損 10%',B6:'最高價回落 10%／初始停損 10%',B7:'漲 15% 賣半，餘額回落 10%／停損 8%',B8:'跌破確認波段低點並轉弱／停損 10%'};
const $=k=>document.getElementById(k),pct=x=>x==null?'—':x.toFixed(2)+'%',money=x=>Math.round(x).toLocaleString('en-US'),sign=x=>x>=0?'pos':'neg';
let key='B3';
function pick(k){key=k;draw()}
function graph(a,b,names){
if(!a||!b)return '<p class="sub">近期的原版、族群、投信、投信＋族群和三項全加可查看逐日資金走勢。</p>';
let high=Math.max(...a,...b),low=Math.min(...a,...b),X=i=>95+860*i/(a.length-1),Z=v=>205-176*(v-low)/(high-low||1);
let h='<p class="sub">每日總資金（萬元）　<span class="g">━ '+names[0]+'</span>　<span class="bl">━ '+names[1]+'</span></p><svg viewBox="0 0 1000 248" role="img" aria-label="兩組每日總資金折線">';
for(let k=0;k<5;k++){let v=low+(high-low)*k/4;h+='<path stroke="#dfe7e8" d="M95 '+Z(v)+'H955"/><text x="85" text-anchor="end" y="'+(Z(v)+4)+'">'+(v/10000).toFixed(1)+'</text>'}
for(let k=0;k<5;k++){let i=Math.round((a.length-1)*k/4);h+='<text x="'+X(i)+'" text-anchor="middle" y="234">'+V._dates[i].slice(0,7)+'</text>'}
h+='<path stroke="#83979b" stroke-dasharray="5 4" d="M95 '+Z(1e6)+'H955"/>';
for(let [d,color] of [[a,'#12695f'],[b,'#3869a0']]) h+='<polyline fill="none" stroke="'+color+'" stroke-width="2" points="'+d.map((v,i)=>X(i).toFixed(1)+','+Z(v).toFixed(2)).join(' ')+'"/>';
return h+'</svg>'}
function draw(){
let phase=$('period').value,f=$('f').value,p=['all',$('p').value],names=p.map(k=>pool[k]),subset=v=>v.phase===phase&&v.filter_id===f;
let s=S.filter(subset),y=Y.filter(v=>subset(v)&&v.strategy===key),at=(k,r)=>s.find(v=>v.pool===k&&v.strategy===r);
$('cutoff').textContent='最後訊號日 '+({test:'2026-06-24',continuous:'2026-06-24',train:'2020-07-09',validation:'2023-07-06'})[phase]+'。B 系列最長 120 個交易日，遇停牌或一價下跌可能延後。';
const head=(label,arr)=>'<thead><tr><th>'+label+'</th>'+names.map(n=>'<th class="sep" colspan="'+arr.length+'" style="text-align:center">'+n+'</th>').join('')+'</tr><tr><th></th>'+p.map(k=>arr.map((v,i)=>'<th class="'+(i===0?'sep':'')+'">'+v+'</th>').join('')).join('')+'</tr></thead>';
function cells(v,year){if(!v)return '<td colspan="4">—</td>';return '<td class="sep">'+v.n+'</td><td>'+pct(v.win)+'</td><td class="'+sign(v.mean)+'">'+pct(v.mean)+'</td>'+(year?'<td>'+pct(v.over10)+'</td>':'<td class="'+sign(v.profit_ntd)+'">'+money(v.profit_ntd)+'</td><td>'+pct(v.mdd)+'</td>')}
$('rows').innerHTML=head('出場',['筆數','勝率','單筆均值','組合損益','最大回撤'])+'<tbody>'+Object.keys(rules).map(k=>'<tr class="'+(k===key?'on':'')+'"><td><button value="'+k+'" title="'+rules[k]+'" onclick="pick(this.value)">'+k+'</button></td>'+p.map(j=>cells(at(j,k),false)).join('')+'</tr>').join('')+'</tbody>';
$('title').textContent=key+'　'+rules[key];
$('cards').innerHTML=p.map(j=>{let a=at(j,key);return '<article>'+pool[j]+'　'+a.wins+' 勝 / '+a.n+' 筆<b>期末 '+money(1000000+a.profit_ntd)+' 元</b>淨賺超過 10% 的交易占 '+pct(a.over10)+'<br>平均持有 '+a.hold.toFixed(1)+' 日 · 最差單筆 '+pct(a.worst)+'<br>平均獲利 '+pct(a.avg_win)+' · 平均虧損 '+pct(a.avg_loss)+'</article>'}).join('');
$('chart').innerHTML=graph(...p.map(j=>phase==='test'?V[[j,f,key].join('-')]:null),names);
$('paired').textContent='每日固定取排名前兩檔，允許重複和重疊持有，僅比較出場效果，不計為資金組合。'+p.map(j=>{let v=at(j,key);return pool[j]+' '+v.paired_n+' 筆，勝率 '+pct(v.paired_win)+'，每筆均值 '+pct(v.paired_mean)}).join('。')+'。';
$('years').innerHTML=head('年度',['筆數','勝率','單筆均值','淨賺逾 10% 占比'])+'<tbody>'+[...new Set(y.map(v=>v.year))].sort().map(n=>'<tr><td>'+n+'</td>'+p.map(k=>cells(y.find(v=>v.year===n&&v.pool===k),true)).join('')+'</tr>').join('')+'</tbody>'
}
for(let id of ['period','p','f'])$(id).onchange=draw;draw()
</script></html>"""
cols=['phase','pool','filter_id','strategy','n','win','mean','over10']
html=page.replace('SUM_DATA',s.to_json(orient='records',double_precision=8)).replace('YR_DATA',y[cols+['year']].to_json(orient='records',double_precision=8)).replace('NAV_DATA',json.dumps(curves,separators=(',',':')))
(OUT/'compare.html').write_text(html,encoding='utf-8')
