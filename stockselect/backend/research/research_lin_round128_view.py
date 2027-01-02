"""Self-contained candlestick exercises for Round 128 with timestamp verification and purpose filter."""
import json
from pathlib import Path


def render(rows, charts):
    keys = (
        'case stock chart orig_upto upto adjusted level orig_level time_status purpose '
        'shown video second note evidence line orig_line high middle oracle result'
    ).split()
    data = [dict(**{k: row[k] for k in keys}, bars=bars)
            for row, bars in zip(rows, charts, strict=True)]
    payload = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
    path = Path(__file__).resolve().parents[1] / 'research/lin_round128/practice.html'
    path.write_text(PAGE.replace('__DATA__', payload), encoding='utf-8')


PAGE = """<!doctype html>
<html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>第 128 輪｜校正時點頸線練習簿</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;max-width:1140px;padding:3vw 2.5vw;background:#101923;color:#edf3f8;font:16px/1.6 system-ui,sans-serif}
h1{font-size:clamp(22px,4vw,36px);margin:5px 0}p{margin:8px 0 14px}small,a{color:#87c7dc}
nav{display:flex;flex-wrap:wrap;gap:9px;align-items:center}
button,input,select{background:#213142;border:1px solid #496379;color:inherit;padding:8px 12px;border-radius:7px;font:inherit}
input{width:130px}button,select,svg{cursor:pointer}button:hover{border-color:white}
#show{background:#ffd26f;color:#132130;font-weight:700}svg{display:block;background:#152231;border-radius:10px;width:100%;margin:15px 0 6px}
#info{color:#adc0d3;min-height:2em;font-variant-numeric:tabular-nums}
#answer{border-left:3px solid #ffcc60;padding-left:12px;margin:18px 0}footer{color:#9baec1;font-size:14px;margin:18px 0}
</style>
<small>強哥研究　/　128　　時點校正與標線用途分群</small><h1>只看當時畫面可見的 K 棒，你會把頸線畫在哪裡？</h1>
<p>已排除晚於直播截圖的未來行情。可按用途篩選練習，點圖放一條水平線，按「揭曉標線」對照強哥標價、校正結果與畫面依據。</p>
<nav><select id="role" aria-label="篩選用途"><option value="all">全部用途（63）</option><option value="底部壓力">底部壓力（35）</option><option value="突破回測支撐">突破回測支撐（18）</option><option value="頭部支撐">頭部支撐（10）</option></select>
<button id="prev">← 上一張</button><select id="pick" aria-label="選圖"></select><button id="next">下一張 →</button>
<label><input type="checkbox" id="zoom" style="width:auto" checked> 只看近期</label></nav>
<svg id="plot" role="img" aria-label="核實截止日以前的 K 線圖" viewBox="0 0 1000 460"></svg>
<div id="info"></div>
<nav><label>我的線　<input id="mine" type="number" min="0" step="any" placeholder="輸入價位"></label>
<button id="show">揭曉標線</button><button id="clear">重畫</button></nav>
<section id="answer" hidden><strong id="score"></strong><p id="comment"></p><a id="source" target="_blank" rel="noopener">查看直播原圖 ↗</a></section>
<footer>紅漲綠跌。週 K 日期為該棒最後一個可見交易日。圖頭裁切無法核實具體日期者保留於題庫但不補畫。僅供標線練習。<a href="design.md">研究設計</a> · <a href="verified_cases.csv">逐圖核對表</a></footer>
<script>
const data=__DATA__;
const $=id=>document.getElementById(id), fmt=p=>p==null?'無':Number(p.toFixed(3)), plot=$('plot');
let list=data.map((_,i)=>i), pos=0, revealed=false, priceAt, current, step;
function rebuild(keepCase){
 const role=$('role').value;
 list=data.map((r,i)=>role==='all'||r.purpose===role?i:-1).filter(i=>i>=0);
 $('pick').innerHTML='';
 list.forEach((gi,k)=>{let r=data[gi];$('pick').add(new Option('#'+r.case+' ('+(k+1)+'/'+list.length+')　'+r.stock+'　'+(r.upto||'無法核實')+(r.chart==='day'?' 日':' 週')+(+r.adjusted?' 還原':''),k))});
 let found=keepCase!=null?list.findIndex(gi=>data[gi].case===keepCase):-1;
 select(found>=0?found:0);
}
function select(k){
 pos=(k+list.length)%list.length; $('pick').value=pos; $('mine').value=''; revealed=false; paint()
}
function paint(){
 let r=data[list[pos]], mine=+$('mine').value, t=+r.level;
 current=$('zoom').checked?r.bars.slice(r.chart==='day'?-60:-26):r.bars;
 $('answer').hidden=!revealed;
 if(!current.length){
   plot.innerHTML='';$('info').textContent='本張圖頭被裁切無法唯一核實截止日（'+r.time_status+'），依規不補畫。可揭曉查看核對說明與直播原圖。';
   $('score').textContent='強哥 '+t+'　用途：'+r.purpose+'　程式：'+r.result;
   $('comment').textContent='原表截止 '+r.orig_upto+'（第 127 輪選價 '+fmt(r.orig_line)+'）。'+r.evidence;
   $('source').href='https://www.youtube.com/watch?v='+r.video+'&t='+r.second+'s';return
 }
 let marks=[];
 if(mine>0)marks.push([mine,'#e4a6ff','自己','6 4']);
 if(revealed){
   if(r.line!=null)marks.push([r.line,'#69dcff','程式','8 5']);
   marks.push([t,'#ffd26f','強哥','']);
   let err=Math.abs(mine/t-1)*100;
   $('score').textContent='強哥 '+t+'　用途：'+r.purpose+'　程式 '+fmt(r.line)+'（'+r.result+'）'+(mine>0?'　我的誤差 '+err.toFixed(2)+'%'+(err<=1+1e-9?'，命中':'，超過 1%'):'');
   $('comment').textContent='時點狀態：'+r.time_status+'（原表 '+r.orig_upto+' → 核實 '+r.upto+'；第 127 輪選價 '+fmt(r.orig_line)+'）｜最近前高 '+fmt(r.high)+'　兩低中峰 '+fmt(r.middle)+'　揭曉最近候選 '+fmt(r.oracle)+'。'+r.evidence;
   $('source').href='https://www.youtube.com/watch?v='+r.video+'&t='+r.second+'s';
 }
 let lo=Math.min(...current.map(b=>b[3]),...marks.map(m=>m[0])), hi=Math.max(...current.map(b=>b[2]),...marks.map(m=>m[0]));
 let pad=(hi-lo||1)*.06;lo-=pad;hi+=pad;
 step=855/current.length;
 const y=p=>420-(p-lo)/(hi-lo)*400, x=i=>14+step*(i+.5);
 priceAt=h=>lo+(420-h)*(hi-lo)/400;
 let s='';
 for(let j=0;j<=5;j++){
   let h=20+j*80;
   s+='<path d="M14 '+h+'H869" stroke="#2b4054"/><text fill="#92aaba" x="883" y="'+(h+5)+'">'+fmt(priceAt(h))+'</text>'
 }
 current.forEach(([d,o,h,l,c],i)=>{
   let color=c>=o?'#ff716c':'#44ce9e', w=step*.64;
   s+='<path stroke="'+color+'" d="M'+x(i)+' '+y(h)+'V'+y(l)+'"/><rect fill="'+color+'" x="'+(x(i)-w/2)+'" y="'+y(Math.max(o,c))+'" width="'+w+'" height="'+Math.max(1,Math.abs(y(o)-y(c)))+'"/>';
   if(!(i%Math.ceil(current.length/5)))s+='<text fill="#a5bace" x="'+x(i)+'" y="446">'+d+'</text>'
 });
 marks.forEach(([p,col,name,dash])=>{
   s+='<path stroke="'+col+'" stroke-width="2" stroke-dasharray="'+dash+'" d="M14 '+y(p)+'H869"/>'
 });
 plot.innerHTML=s;
 $('info').textContent=marks.map(([p,col,name])=>({自己:'紫',程式:'藍',強哥:'金'})[name]+'線 '+name+' '+fmt(p)).join('　')||'將游標移到圖上查看開高低收'
}
function point(e){
 const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(plot.getScreenCTM().inverse());
 if(p.x<14||p.x>=869||p.y<20||p.y>420||!current.length)return;
 let [d,o,h,l,c]=current[Math.min(current.length-1,Math.floor((p.x-14)/step))];
 $('info').textContent=d+'　開 '+fmt(o)+'　高 '+fmt(h)+'　低 '+fmt(l)+'　收 '+fmt(c)+'　游標 '+fmt(priceAt(p.y));
 return priceAt(p.y)
}
plot.onpointermove=point;
plot.onclick=e=>{let p=point(e);if(p>0){$('mine').value=fmt(p);paint()}};
$('role').onchange=()=>rebuild(null);
$('pick').onchange=e=>select(+e.target.value); $('next').onclick=()=>select(pos+1); $('prev').onclick=()=>select(pos-1);
$('zoom').onchange=paint; $('show').onclick=()=>{revealed=true;paint()}; $('clear').onclick=()=>select(pos);
$('mine').onchange=paint;
rebuild(parseInt(location.hash.slice(1),10)||1);
</script></html>
"""
