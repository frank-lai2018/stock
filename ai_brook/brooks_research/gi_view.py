"""Standalone comparison of exit grids, with the expanded universe equity curves."""
from gi_grid import out, pd
import json
s=pd.read_csv(out/'summary.csv')
extra=pd.read_csv(out/'local.csv')
extra=extra[(extra.tp!=80)|(extra.sl!=12)]
cols='phase pool tp sl n wins win mean median over10 profit_ntd mdd worst hold target_n stop_n time_n deferred_n'.split()
data=pd.concat([s,extra])[cols].to_json(orient='records',double_precision=7)
z=pd.read_csv(out/'curves.csv').query('sl==12 and tp in [0,50,80]')
series={}
for phase,g in z.groupby('phase'):
    a=g.pivot(index='date',columns='tp',values='nav_ntd')
    series[phase]={'dates':list(a.index),'values':[a[k].round().astype(int).tolist() for k in (50,80,0)]}
html="""<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>B3 停利與停損比較</title><style>
*{box-sizing:border-box}body{font:15px/1.65 system-ui,"Microsoft JhengHei",sans-serif;background:#f1f5f6;color:#173043;margin:0;font-variant-numeric:tabular-nums}main{max-width:1110px;margin:auto;padding:22px 20px}
h1,h2,p{margin:4px 0 10px}h1{font-size:26px}h2{font-size:18px}small,.hint{font-size:13px;color:#485f70}
nav,section{background:white;border:1px solid #dae4e9;border-radius:14px;padding:16px;margin:14px 0}nav{display:flex;gap:14px;flex-wrap:wrap}
select,button{color:inherit;font:inherit;border:1px solid #b3c5ce;border-radius:6px;background:white;padding:5px 9px;cursor:pointer}button:hover{outline:2px solid #257996}#matrix button,#local table button{border:none;min-width:78px;width:100%;padding:6px}
.scroller{overflow-x:auto}table{border-spacing:4px;width:100%;text-align:right;white-space:nowrap;font-size:14px}
th,td{padding:4px 7px}#matrix th,#local th{text-align:center}#matrix td,#local td{padding:0}th:first-child,td:first-child{position:sticky;left:0;background:white;text-align:left;z-index:1}
.chosen{box-shadow:inset 0 0 0 3px #de800d}#compare th{color:#3a5362;background:#eef4f6}#compare td{border-bottom:1px solid #d9e4ea}#compare .active td{color:#006358;font-weight:bold;background:#e4f5f0}
#status{background:#e8f5f0;color:#075950;border-left:4px solid #19745b;padding:9px 13px;margin:8px 0}
svg{display:block;width:100%;max-height:330px}.tag{font-weight:700;color:#146e63;font-size:13px;letter-spacing:2px}
@media(max-width:620px){main{padding:10px}section,nav{padding:10px}h1{font-size:21px}nav{gap:7px}body{font-size:14px}}
</style><main>
<div class="tag">台股選股研究　／　B3</div><h1>強勢族群＋站上投信成本線，何時出場？</h1>
<p class="hint">持有上限 120 個交易日 · 本金 100 萬元 · 每檔 4% · 每日最多買進 2 檔 · 同時最多 10 檔</p>
<nav><label>股票池　<select id="pool"><option value="expanded">電子＋金融＋生技</option><option value="tech">純電子</option><option value="all">含傳產</option></select></label>
<label>期間　<select id="phase"><option value="continuous">2016–2026 連續</option><option value="train">2016–2020 開發</option><option value="validation">2021–2023 驗證</option><option value="test">2024–2026 近期</option></select></label>
<label>色階　<select id="metric"><option value="mean">每筆淨報酬</option><option value="win">勝率</option><option value="profit_ntd">獲利（萬元）</option><option value="mdd">最大回撤</option></select></label></nav>
<section><h2>選定條件與原版比較</h2><div class="scroller"><table id="compare"></table></div><div id="status"></div>
<div class="hint" id="details"></div></section>
<section><h2>96 組停利與停損</h2><p class="hint" id="intro"></p><div class="scroller"><table id="matrix"></table></div>
<div id="local"></div></section>
<section id="chart"><h2>三種出場的帳戶淨值（萬元）</h2><div id="legend"></div><div id="plot"></div><div id="hover" class="hint"></div></section>
<p class="hint" id="foot"></p><p class="hint">股票池採目前主檔，可能有存活者偏差。各段均留 122 個交易日結算。歷史區間已重複使用，長期通過門檻不代表各段皆通過。跳空、鎖跌停可導致虧損超過設定停損。</p></main>
<script>
const rows=DATASET, curves=CHARTS, el=id=>document.getElementById(id), val=id=>el(id).value;
let tp=80,sl=12;
const pct=x=>x.toFixed(x<10&&x>=9.995?4:2)+'%', money=x=>x.toLocaleString('zh-TW'), label=r=>(r.tp?'+'+r.tp+'%':'不設停利')+' / −'+r.sl+'%', ok=r=>r.win>=60&&r.mean>=10;
function choose(a,b){tp=a;sl=b;draw()}
function draw(){
const phase=val('phase'),pool=val('pool'),metric=val('metric'),main=pool==='expanded';
const data=rows.filter(x=>x.pool===pool&&x.phase===phase),get=(a,b)=>data.find(x=>x.tp===a&&x.sl===b);
if(!get(tp,sl)){tp=80;sl=12}
const sel=get(tp,sl),base=get(50,12),standard=data.filter(x=>x.tp>0&&x.sl%2===0&&![75,85].includes(x.tp));
el('compare').innerHTML='<thead><tr>'+['停利 / 停損','筆數','勝率','每筆均值','中位數','賺逾 10%','獲利（元）','最大回撤'].map(a=>'<th>'+a+'</th>').join('')+'</tr></thead><tbody>'+[...new Set([base,sel,get(80,12),main?get(0,12):base])].map(r=>'<tr class="'+(r===sel?'active':'')+'">'+[label(r),r.n,pct(r.win),pct(r.mean),pct(r.median),pct(r.over10),money(r.profit_ntd),pct(r.mdd)].map(a=>'<td>'+a+'</td>').join('')+'</tr>').join('')+'</tbody>';
el('status').textContent=label(sel)+'　期末 '+money(sel.profit_ntd+1000000)+' 元，較原版'+(sel.profit_ntd>=base.profit_ntd?'多':'少')+money(Math.abs(sel.profit_ntd-base.profit_ntd))+' 元。'+sel.n+' 筆中有 '+sel.wins+' 筆獲利。';
el('details').textContent='平均持有 '+sel.hold.toFixed(1)+' 個交易日。停利 '+sel.target_n+' 筆、停損 '+sel.stop_n+' 筆、到期 '+sel.time_n+' 筆、延後成交 '+sel.deferred_n+' 筆。最差單筆 '+pct(sel.worst)+'。';
el('intro').textContent='點數字切換設定。顏色越深代表本頁指標越高。◆ 代表勝率至少 60% 且每筆平均淨報酬至少 10%，共 '+standard.filter(ok).length+' 組。';
const values=standard.map(x=>x[metric]),lo=Math.min(...values),hi=Math.max(...values);
function cell(r){let t=Math.max(0,Math.min(1,(r[metric]-lo)/(hi-lo||1)));let shade='hsl(170,45%,'+(97-t*74)+'%)';
return '<button class="'+(r===sel?'chosen':'')+'" style="background:'+shade+';color:'+(t>.76?'white':'#0c2834')+'" title="'+label(r)+'　勝率 '+pct(r.win)+'　平均 '+pct(r.mean)+'" onclick="choose('+r.tp+','+r.sl+')">'+(ok(r)?'◆ ':'')+(metric==='profit_ntd'?(r.profit_ntd/10000).toFixed(1):pct(r[metric]))+'</button>'}
function grid(p,l){return '<thead><tr><th>停利 ↓　停損 →</th>'+l.map(x=>'<th>−'+x+'%</th>').join('')+'</tr></thead><tbody>'+p.map(a=>'<tr><th>+'+a+'%</th>'+l.map(b=>'<td>'+cell(get(a,b))+'</td>').join('')+'</tr>').join('')+'</tbody>'}
el('matrix').innerHTML=grid([20,25,30,35,40,45,50,55,60,70,80,100],[6,8,10,12,14,16,18,20]);
el('local').innerHTML=main?'<h2>補測相鄰設定</h2><div class="scroller"><table>'+grid([75,80,85],[11,12,13])+'</table></div><button onclick="choose(0,12)">不設停利 / −12%</button>':'';
el('chart').hidden=!main;
if(main)chart(phase);
el('foot').textContent='訊號截止 '+({train:'2020-07-09',validation:'2023-07-06',test:'2026-06-24',continuous:'2026-06-24'})[phase]+'。行情資料至 2026-12-22。帳戶損益為整段累計，已計入來回 0.6% 費稅與買賣各 0.1% 滑價。'
}
function chart(p){
const {dates:d,values:v}=curves[p], colors=['#627793','#00775e','#b56316'],names=['原版 +50%','+80%','不設停利'],n=d.length;
let hi=Math.ceil(Math.max(...v.flat())/100000)*10,lo=Math.floor(Math.min(...v.flat())/100000)*10;
let x=i=>55+i*875/(n-1),y=m=>260-(m-lo)*235/(hi-lo),svg='<svg viewBox="0 0 985 300" id="lines">';
for(let j=0;j<=4;j++){let m=lo+(hi-lo)*j/4;svg+='<path stroke="#dbe5e9" d="M55 '+y(m)+'H930"/><text x="45" y="'+(y(m)+5)+'" text-anchor="end">'+m+'</text>';let i=Math.round((n-1)*j/4);svg+='<text x="'+x(i)+'" y="287" text-anchor="middle">'+d[i].slice(0,7)+'</text>'}
v.forEach((a,j)=>svg+='<polyline fill="none" stroke="'+colors[j]+'" stroke-width="2" points="'+a.map((b,i)=>x(i).toFixed(1)+','+y(b/10000).toFixed(2)).join(' ')+'"/>');
el('plot').innerHTML=svg+'<path id="cursor" stroke="#566d79" stroke-dasharray="3,4"/></svg>';
el('legend').innerHTML=names.map((a,j)=>'<b style="color:'+colors[j]+'">'+a+'</b>').join('　　 ')+'　均停損 −12%';
function show(i){el('cursor').setAttribute('d','M'+x(i)+' 25V260');el('hover').textContent=d[i]+'　'+v.map((a,j)=>names[j]+'　'+money(a[i])+' 元').join('　／　')}
el('lines').onpointermove=e=>{let r=el('lines').getBoundingClientRect();show(Math.round(Math.min(1,Math.max(0,((e.clientX-r.left)*985/r.width-55)/875))*(n-1)))};
show(n-1)
}
for(let key of ['pool','phase','metric'])el(key).onchange=draw;
draw()
</script></html>"""
(out/'compare.html').write_text(html.replace('DATASET',data).replace('CHARTS',json.dumps(series)),encoding='utf-8')
