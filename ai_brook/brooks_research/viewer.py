"""Standalone local trade inspector. No dependencies in the browser."""
from pathlib import Path
import pandas as pd
import json
from signals import bars,dates
root=Path(__file__).resolve().parent
d=pd.read_csv(root/'trades.csv').query("phase=='test'").copy()
cases={}
for name,x in d.groupby('case'):
    trades=[]
    for a in x.itertuples():
        s=a.t-24
        w=bars[a.i,:,s:a.exit+1]
        p=w[3]*w[6]/w[6,25]
        trades.append([a.stock_id,a.signal_date,a.entry_date,a.exit_date,a.hold,a.reason,round(a.ret*100,5),round(a.entry_raw,3),round(a.exit_raw,3),[None if pd.isna(v) else round(v,3) for v in p],round(a.exit_raw*w[6,-1]/w[6,25],3)])
    cases[name]=trades
page="""<!doctype html><html lang="zh-Hant"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>台股個股｜樣本外交易檢視</title>
<style>
*{box-sizing:border-box}body{background:#f3f5f4;color:#183238;font:15px/1.65 system-ui,"Microsoft JhengHei",sans-serif;margin:0}
main{max-width:1190px;margin:auto;padding:28px 4%}h1{font-size:28px;letter-spacing:1px;margin:6px 0}h2{font-size:19px;margin:0 0 5px}
p{margin:6px 0 14px}small,.sub{color:#526c73}header{border-left:5px solid #007567;padding-left:18px;margin-bottom:22px}
section,.stats{background:white;border:1px solid #dce5e5;padding:18px;border-radius:10px;margin-top:14px}
.stats,.filters{display:flex;gap:12px;flex-wrap:wrap;justify-content:space-between}.stats div{min-width:100px}b{font-size:23px;display:block;font-variant-numeric:tabular-nums}
input,select,button{padding:8px 10px;border:1px solid #b5cacc;background:white;color:#183238;font:inherit;border-radius:6px;max-width:100%}button{cursor:pointer}button:hover{background:#ddf3ed}
.wrap{overflow:auto;max-height:430px}table{border-collapse:separate;border-spacing:0;width:100%;white-space:nowrap;text-align:right;font-variant-numeric:tabular-nums;font-size:14px}th,td{padding:8px 10px;border-bottom:1px solid #e0e8e9}th{background:#e9f1ef;position:sticky;top:0}tr:hover,tr.active{background:#e7f4f1}td button{padding:2px 9px}svg{width:100%;display:block;max-height:290px}text{font:14px system-ui;fill:#465e66}.win{color:#006c5d}.lose{color:#a33c1b}
@media(max-width:650px){main{padding:20px 3%}section{padding:12px}.filters>*{width:100%}h1{font-size:23px}}
</style>
<main><header><small>AL BROOKS　／　台股日 K 研究　·　資料截至 2026-12-22</small><h1>樣本外個股進出場</h1>
<p>每次只看一組策略。各組獨立模擬，可能重複持有同一檔股票。年份以訊號日計。</p></header>
<div class="filters"><select id="which" aria-label="策略"><option value="A">A　均線回檔　10 / 10 / 60</option><option value="A40">A40　均線回檔　8 / 12 / 40</option><option value="A60">A60　均線回檔　10 / 15 / 60</option><option value="A80">A80　均線回檔　12 / 18 / 80</option><option value="B">B　放量突破　12 / 18 / 80</option><option value="C">C　急跌反彈　6 / 10 / 20</option></select>
<select id="yr" aria-label="年份"><option value="">全部年度</option><option>2024</option><option>2025</option><option>2026</option></select>
<select id="why" aria-label="出場"><option value="">所有出場</option><option value="target">停利</option><option value="stop">停損</option><option value="time">到期</option><option value="deferred">延後賣出</option></select>
<input type="search" inputmode="numeric" maxlength="4" placeholder="輸入股票代號" id="sid" aria-label="股號">
<button id="reset">清除篩選</button></div>
<p class="sub">參數依序為停利 %、停損 %、最長交易日。2026 年只計已留足結算期的訊號。勝率以扣成本後獲利計算。</p>
<div class="stats" id="stats"></div><section id="detail"></section>
<section><div style="display:flex;align-items:center;justify-content:space-between"><h2>交易明細</h2><select id="order" aria-label="排序"><option value="date">日期順序</option><option value="loss">虧損優先</option><option value="profit">獲利優先</option></select></div><p class="sub">點選股號可查看該筆還原收盤走勢。表格價格為當日原始成交價，淨報酬含還原因子與交易成本。</p>
<div class="wrap"><table><thead><tr><th>股號</th><th>訊號日</th><th>買進日</th><th>買價</th><th>賣出日</th><th>賣價</th><th>天數</th><th>出場</th><th>淨報酬</th></tr></thead><tbody id="rows"></tbody></table></div></section>
<p class="sub">回測使用現有主檔，有存活者偏差。日線無法判斷所有盤中成交順序。圖中未記錄當日高低點，因此停利或停損可能與收盤線有距離。歷史結果不保證未來績效。</p></main>
<script>
const book=DATA_HERE, get=k=>document.getElementById(k), val=k=>get(k).value;
const labels={target:'停利',stop:'停損',time:'到期',deferred:'延後賣出'};
const pct=n=>(n>0?'+':'')+n.toFixed(2)+'%';
let chosen=[];
function show(i){
const a=chosen[i],panel=get('detail');
document.querySelectorAll('tbody tr').forEach((e,j)=>e.classList.toggle('active',i===j));
if(!a){panel.textContent='目前篩選條件沒有符合的交易。';return}
const p=a[9],end=p.length-1,h=Math.max(...p.filter(v=>v!=null),a[7],a[10]),l=Math.min(...p.filter(v=>v!=null),a[7],a[10]);
const X=j=>75+720*j/end,Y=v=>189-155*(v-l)/Math.max(.001,h-l);
let svg='<svg viewBox="0 0 870 235" role="img" aria-label="還原股價走勢"><rect x="'+X(25)+'" y="18" width="'+(795-X(25))+'" height="180" fill="#eef7f4"/>';
for(let k=0;k<=3;k++){let v=l+(h-l)*k/3;svg+='<path stroke="#dce6e6" d="M75 '+Y(v)+'H795"/><text x="65" text-anchor="end" y="'+(Y(v)+4)+'">'+v.toFixed(2)+'</text>'}
svg+='<polyline fill="none" stroke="#24475a" stroke-width="2.5" points="'+p.map((v,j)=>v==null?'':X(j)+','+Y(v)).join(' ')+'"/>';
for(let [j,v,color] of [[25,a[7],'#007465'],[end,a[10],'#bd551c']]) svg+='<circle r="6" fill="'+color+'" stroke="white" cx="'+X(j)+'" cy="'+Y(v)+'"/>';
svg+='<text x="75" y="223">訊號前 24 日</text><text text-anchor="end" x="795" y="223">'+a[3]+'</text></svg>';
panel.innerHTML='<h2>'+a[0]+'　'+a[2]+' → '+a[3]+'　'+pct(a[6])+'</h2><div class="sub">綠點為買進，橘點為賣出。底色標示持有期間，共 '+a[4]+' 個交易日。價格依買進日還原。</div>'+svg;
}
function draw(){
chosen=book[val('which')].filter(a=>a[1].startsWith(val('yr'))&&(!val('why')||a[5]===val('why'))&&String(a[0]).startsWith(val('sid').trim()));
if(val('order')!=='date')chosen.sort((a,b)=>(a[6]-b[6])*(val('order')==='loss'?1:-1));
let n=chosen.length,w=chosen.filter(a=>a[6]>0).length,r=chosen.map(a=>a[6]),total=r.reduce((a,b)=>a+b,0);
get('stats').innerHTML=[['已平倉',n+' 筆'],['獲利',w+' 筆'],['勝率',n?(100*w/n).toFixed(2)+'%':'—'],['每筆平均',n?pct(total/n):'—'],['最差一筆',n?pct(Math.min(...r)):'—']].map(a=>'<div>'+a[0]+'<b>'+a[1]+'</b></div>').join('');
get('rows').innerHTML=chosen.map((a,i)=>'<tr><td><button onclick="show('+i+')">'+a[0]+'</button></td>'+[a[1],a[2],a[7],a[3],a[8],a[4],labels[a[5]]].map(v=>'<td>'+v+'</td>').join('')+'<td class="'+(a[6]>0?'win':'lose')+'">'+pct(a[6])+'</td></tr>').join('');
document.querySelector('.wrap').scrollTop=0;show(0)
}
for(let k of ['which','yr','why','sid','order'])get(k).addEventListener('input',draw);
get('reset').onclick=()=>{for(let k of ['yr','why','sid'])get(k).value='';get('order').value='date';draw()};draw();
</script></html>"""
(root/'trades.html').write_text(page.replace('DATA_HERE',json.dumps(cases,allow_nan=False,separators=(',',':'))),encoding='utf-8')
