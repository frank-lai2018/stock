"""Standalone comparison page for trailing stop, half sale and breakeven overlays."""
from gi_protect import OUT,TRAILS,PARTS,BREAKS,name,pd,np
import json

PHASES=['continuous','train','validation','test'];POOLS=['expanded','tech','all']
RULES=[name(t,w,p,b) for t,w in TRAILS for p in PARTS for b in BREAKS]
KEEP='n win mean median over1 over10 profit_ntd mdd worst hold target_n stop_n trailing_n be_n time_n deferred_n half_n passes'.split()
PAIR='changed better worse gain_sum cut_sum loss_to_win win_to_loss'.split()

def plain(v,digits=8):
    # Keep enough digits that the page rounds once, exactly like the reports.
    return [int(x) if float(x).is_integer() else round(float(x),digits) for x in v]

def collect():
    s=pd.read_csv(OUT/'summary.csv').set_index(['phase','pool','rule']).sort_index()
    e=pd.read_csv(OUT/'paired.csv').set_index(['phase','rule'])
    m=pd.read_csv(OUT/'monthly.csv')
    r=pd.read_csv(OUT/'paths.csv')
    data=dict(trails=TRAILS,parts=PARTS,breaks=BREAKS,stats={},pairs={},nav={},paths={})
    for ph in PHASES:
        for po in POOLS:
            x=s.loc[ph,po].reindex(RULES)
            assert x.n.notna().all()
            data['stats'][ph+'/'+po]={k:plain(x[k]) for k in KEEP}
        x=e.loc[ph].reindex(RULES)
        data['pairs'][ph]={k:plain(x[k]) for k in PAIR}
        a=m[m.phase==ph].assign(month=lambda q:q.date.str[:7]).pivot(index='rule',columns='month',values='nav_ntd').reindex(RULES)
        assert a.notna().all().all()
        data['nav'][ph]=dict(months=list(a.columns),values=[(row/1000).round().astype(int).tolist() for row in a.to_numpy()])
        q=r[r.phase==ph]
        data['paths'][ph]=[dict(rule=RULES.index(z['rule']),**{k:plain([z[k+c] for c in ('_low','_mid','_high','_ranked','_beats')]) for k in ('win','mean','over1','profit_ntd','mdd')}) for z in q.to_dict('records')]
    data['draws']=int(r.draws.iloc[0])
    return data

PAGE=r"""<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>主策略加上移動停利、分批停利、獲利保本</title>
<style>
:root{color-scheme:light;--page:#f9f9f9;--surface:#fff;--ink:#191919;--ink2:#666;--grid:#e7e7e7;--axis:#c2c2c2;--ring:rgba(11,11,11,.1);
--better:#257de0;--worse:#f47230;--mid:#efefef;--pick:#6a4ce2;--wash:#f3f0fd}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--page:#0b0b0b;--surface:#191919;--ink:#efefef;--ink2:#9c9c9c;--grid:#303030;--axis:#474747;--ring:rgba(255,255,255,.1);
--better:#338ced;--worse:#e76624;--mid:#383838;--pick:#9887ef;--wash:#26223a}}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:15px/1.65 system-ui,-apple-system,"Segoe UI","Microsoft JhengHei",sans-serif}
main{max-width:1140px;margin:auto;padding:26px 20px 48px}
h1{font-size:25px;line-height:1.35;margin:0 0 6px}h2{font-size:18px;margin:0 0 4px}p{margin:0 0 10px}
.sub{color:var(--ink2);font-size:13.5px}
section{background:var(--surface);border:1px solid var(--ring);border-radius:12px;padding:18px;margin-top:16px}
.filters{display:flex;flex-wrap:wrap;gap:10px 16px;margin-top:16px;align-items:end}
.filters label{display:grid;gap:3px;font-size:12.5px;color:var(--ink2)}
select,.reset{font:inherit;font-size:14px;color:var(--ink);background:var(--surface);border:1px solid var(--axis);border-radius:7px;padding:6px 9px;min-height:36px}
.reset{cursor:pointer}.reset:hover{background:var(--wash)}
:is(select,button,summary,[tabindex]):focus-visible{outline:2px solid var(--pick);outline-offset:2px}
#answer{font-size:16px;font-weight:600;margin:16px 0 0}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}
th,td{padding:7px 9px;text-align:right;white-space:nowrap;border-bottom:1px solid var(--grid)}
th{font-weight:500;color:var(--ink2);font-size:13px}
th:first-child,td:first-child{text-align:left;position:sticky;left:0;background:var(--surface);z-index:1}
tr.on td{background:var(--wash);font-weight:600}
#map{border-collapse:separate;border-spacing:2px;font-size:13px}
#map th,#map td{border:0;padding:0}#map th{padding:3px 5px;text-align:center}#map th:first-child{text-align:left;min-width:112px}
#map th.group{border-bottom:1px solid var(--axis)}
#map button{display:block;width:100%;min-width:50px;height:32px;border:0;border-radius:4px;color:var(--ink);font:inherit;cursor:pointer;padding:0 3px}
#map button:hover{filter:brightness(1.07)}#map button.on{box-shadow:inset 0 0 0 2.5px var(--pick);font-weight:700}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:13px;color:var(--ink2);margin:8px 0}
.legend span{display:inline-flex;align-items:center;gap:6px}
.swatch{width:14px;height:12px;border-radius:3px}.stroke{width:18px;height:2.5px;border-radius:2px}
.dot{width:10px;height:10px;border-radius:50%}.diamond{width:9px;height:9px;border:2px solid var(--ink);transform:rotate(45deg);background:var(--surface)}
.rows{display:grid;grid-template-columns:minmax(118px,auto) minmax(150px,1fr) auto;gap:0 14px;font-size:13.5px;align-items:center}
.rows .name{padding:0}.rows .num{text-align:right;font-variant-numeric:tabular-nums;color:var(--ink2);white-space:nowrap}
.track{position:relative;height:32px;border-radius:6px}.track:hover{background:var(--wash)}
.rule{position:absolute;top:0;bottom:0;width:1px;background:var(--grid)}.rule.zero{background:var(--axis)}
.rule.mark{width:0;background:none;border-left:1.5px dashed var(--ink2)}
.bar{position:absolute;top:8px;height:16px}.bar.cut{background:var(--worse);border-radius:4px 0 0 4px}.bar.save{background:var(--better);border-radius:0 4px 4px 0}
.range{position:absolute;top:14px;height:4px;border-radius:2px;background:color-mix(in oklab,var(--hue) 45%,var(--surface))}
.median{position:absolute;top:10px;width:12px;height:12px;margin-left:-6px;border-radius:50%;background:var(--hue);border:2px solid var(--surface)}
.actual{position:absolute;top:11px;width:10px;height:10px;margin-left:-5px;border:2px solid var(--ink);background:var(--surface);transform:rotate(45deg)}
.ticks{position:relative;height:20px;font-size:12px;color:var(--ink2);font-variant-numeric:tabular-nums}.ticks span{position:absolute;transform:translateX(-50%);white-space:nowrap}
#plot{position:relative;margin-top:6px}#plot svg{display:block;width:100%;height:280px;touch-action:pan-y}
#plot text{fill:var(--ink2);font-size:12px;font-variant-numeric:tabular-nums}
details{margin-top:12px;font-size:13.5px}summary{cursor:pointer;color:var(--ink2);width:max-content;max-width:100%}
#tip{position:fixed;z-index:9;pointer-events:none;background:var(--surface);color:var(--ink);border:1px solid var(--axis);border-radius:8px;padding:8px 11px;font-size:13px;line-height:1.55;max-width:310px;box-shadow:0 4px 16px rgba(0,0,0,.16)}
#tip[hidden]{display:none}#tip b{font-variant-numeric:tabular-nums}#tip div{display:flex;gap:7px;align-items:center}
.notes{font-size:13.5px;color:var(--ink2)}.notes li{margin:5px 0}.notes ul{padding-left:20px;margin:6px 0 0}
@media(max-width:640px){main{padding:16px 12px 36px}section{padding:14px 12px}h1{font-size:21px}.filters{gap:9px}.filters label{flex:1 1 44%}select{width:100%}.rows{gap:0 9px;font-size:12.5px;grid-template-columns:104px minmax(110px,1fr) auto}}
</style></head><body><main>
<header><h1>主策略加上移動停利、分批停利、獲利保本，有沒有更好？</h1>
<p class="sub">原版為 B3＋強勢族群＋投信成本線，停利 80%、停損 12%、最長 120 個交易日。三種機制疊加在原版上，共 160 組。本金 100 萬元，每檔 4%，每日最多買 2 檔、同時最多 10 檔，已扣費稅與滑價。</p></header>
<div class="filters" id="filters"></div>
<p id="answer" aria-live="polite"></p>
<section><h2>選定設定和原版比較</h2><div class="scroll"><table id="compare"></table></div><p class="sub" id="detail" style="margin-top:10px"></p></section>
<section><h2 id="mapTitle"></h2><p class="sub">點任一格切換設定。◆ 代表勝率至少 60% 且每筆均值至少 10%。</p>
<div class="legend"><span><i class="swatch" style="background:var(--better)"></i>比原版好</span><span><i class="swatch" style="background:var(--mid)"></i>和原版相近</span><span><i class="swatch" style="background:var(--worse)"></i>比原版差</span></div>
<div class="scroll"><table id="map"></table></div>
<p class="sub" style="margin-top:8px">移動停利 40／20 表示漲 40% 後啟動，之後從最高點回落 20% 就賣出。分批為達到漲幅時賣一半。保本為達到漲幅後，把停損移到扣除成本後不虧的價位。</p></section>
<div id="mainOnly">
<section><h2>同樣的買點，救回多少、又砍掉多少？</h2><p class="sub" id="whyText"></p>
<div class="legend"><span><i class="swatch" style="background:var(--worse)"></i>砍掉的獲利</span><span><i class="swatch" style="background:var(--better)"></i>救回的報酬</span></div>
<div class="rows" id="why"></div><details><summary>資料表</summary><div class="scroll"><table id="whyTable"></table></div></details></section>
<section><h2>帳戶淨值</h2><p class="sub">每月底淨值，單位萬元</p><div class="legend" id="navLegend"></div><div id="plot"></div><details><summary>各年底淨值</summary><div class="scroll"><table id="navTable"></table></div></details></section>
<section><h2>換一種挑股順序，結論還成立嗎？</h2><p class="sub" id="rangeText"></p>
<div class="legend"><span><i class="dot" style="background:var(--pick)"></i>中位數</span><span><i class="stroke" style="background:var(--pick);height:4px;opacity:.5"></i>95% 範圍</span><span><i class="diamond"></i>照成交額挑選的實際回測</span></div>
<div class="rows" id="range"></div><details><summary>資料表</summary><div class="scroll"><table id="rangeTable"></table></div></details></section>
</div>
<section class="notes"><h2 style="color:var(--ink)">閱讀前要知道</h2><ul>
<li>最後訊號日為 2016–2020 的 2020-07-09、2021–2023 的 2023-07-06，近期與連續回測為 2026-06-24。行情結算到 2026-12-22。各分期都從 100 萬元空手開始，獲利不能相加。</li>
<li>移動停利與保本線都用前一日為止的最高價判斷，隔日才生效。同一天同時碰到停利與停損，先算停損。開盤已越過停利時例外。</li>
<li>賣出一半後仍占用一個持股名額，剩下一半沿用原本的出場規則。</li>
<li>歷史區間已多次用來研究，股票池採目前主檔，可能有存活者偏差。跳空與鎖跌停可能讓虧損超過停損。</li></ul></section>
</main><div id="tip" role="status" hidden></div>
<script>
const D=/*DATA*/;
const $=id=>document.getElementById(id);
function el(tag,attrs={},...kids){const n=document.createElement(tag);for(const [k,v] of Object.entries(attrs)){if(k==='class')n.className=v;else if(k.startsWith('on'))n.addEventListener(k.slice(2),v);else n.setAttribute(k,v)}n.append(...kids.flat(Infinity));return n}
function shape(tag,attrs,...kids){const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);n.append(...kids);return n}
const minus=s=>String(s).replace('-','−');
// 接近 10% 門檻時多顯示兩位，避免 9.998% 看起來像達標
const pct=v=>minus(v.toFixed(v<10&&v>=9.995?4:2))+'%', money=v=>minus(Math.round(v).toLocaleString('en-US')), wan=v=>minus((v/1e4).toFixed(1)), signed=(v,f)=>(v>0?'+':'')+f(v), points=v=>Math.abs(v)<.005?'0.00':signed(v,x=>minus(x.toFixed(2)));
const apart=(m,d)=>m==='profit_ntd'?signed(d,wan)+' 萬元':points(d)+' 個百分點';
const PHASE={continuous:'2016–2026 連續',train:'2016–2020',validation:'2021–2023',test:'2024–2026'};
const POOL={expanded:'電子＋金融＋生技',tech:'純電子',all:'含傳產'};
const METRIC={profit_ntd:{name:'累計獲利（萬元）',f:wan},mean:{name:'每筆平均淨報酬',f:pct},win:{name:'勝率',f:pct},over1:{name:'淨賺逾 1% 的比例',f:pct},mdd:{name:'最大回撤',f:pct}};
const trail=([t,w])=>t?`移動停利 ${t}／${w}`:'',half=p=>p?`漲 ${p}% 賣一半`:'',even=b=>b?`漲 ${b}% 保本`:'';
const code=(t,p,b)=>t*16+p*4+b, label=k=>[trail(D.trails[k>>4]),half(D.parts[k>>2&3]),even(D.breaks[k&3])].filter(Boolean).join('＋')||'原版';
const S={phase:'continuous',pool:'expanded',metric:'profit_ntd',t:0,p:0,b:2};
const SINGLES=[code(0,0,1),code(0,0,2),code(0,0,3),code(0,1,0),code(0,2,0),code(0,3,0),code(3,0,0),code(6,0,0),code(9,0,0)];
const tip=$('tip');
function show(e,rows){tip.replaceChildren(...rows.map(r=>typeof r==='string'?el('div',{},r):el('div',{},...(r.hue?[el('i',{class:'stroke',style:'background:'+r.hue})]:[]),el('b',{},r.v),r.k)));tip.hidden=false;
const box=e.currentTarget.getBoundingClientRect(),x=e.clientX||box.left+box.width/2,y=e.clientY||box.bottom,w=tip.offsetWidth,h=tip.offsetHeight;
tip.style.left=Math.max(8,Math.min(innerWidth-w-8,x+14))+'px';tip.style.top=(y+16+h>innerHeight?Math.max(8,y-h-12):y+16)+'px'}
const hide=()=>tip.hidden=true, hover=rows=>({onpointermove:e=>show(e,rows()),onpointerleave:hide,onfocus:e=>show(e,rows()),onblur:hide});
const swap=(id,...kids)=>$(id).replaceChildren(...kids);
const sheet=(head,body,on)=>[el('thead',{},el('tr',{},head.map(h=>el('th',{scope:'col'},h)))),el('tbody',{},body.map((r,i)=>el('tr',on&&on(i)?{class:'on'}:{},r.map(c=>el('td',{},c)))))];
function nice(lo,hi,n=5){const raw=(hi-lo)/n,m=10**Math.floor(Math.log10(raw)),s=[1,2,2.5,5,10].find(q=>q*m>=raw)*m,a=[];for(let v=Math.ceil(lo/s-1e-9)*s;v<=hi+s*1e-6;v+=s)a.push(+v.toFixed(6));return a}

function controls(){
const pick=(key,title,options)=>{const s=el('select',{id:'f-'+key,onchange:e=>{S[key]=isNaN(+e.target.value)?e.target.value:+e.target.value;draw()}},options.map(([v,t])=>el('option',{value:v},t)));return el('label',{},title,s)};
swap('filters',pick('phase','期間',Object.entries(PHASE)),pick('pool','股票池',Object.entries(POOL)),pick('metric','比較指標',Object.entries(METRIC).map(([k,v])=>[k,v.name])),
pick('t','移動停利',D.trails.map((x,i)=>[i,x[0]?`漲 ${x[0]}% 後回落 ${x[1]}%`:'不使用'])),pick('p','分批停利',D.parts.map((x,i)=>[i,x?`漲 ${x}% 賣一半`:'不使用'])),pick('b','獲利保本',D.breaks.map((x,i)=>[i,x?`漲 ${x}% 後保本`:'不使用'])),
el('button',{class:'reset',type:'button',onclick:()=>{S.t=S.p=S.b=0;draw()}},'只看原版'))}

function draw(){
for(const k of ['phase','pool','metric','t','p','b'])$('f-'+k).value=S[k];
const R=D.stats[S.phase+'/'+S.pool],now=code(S.t,S.p,S.b),M=METRIC[S.metric];
const richer=R.profit_ntd.filter(v=>v>R.profit_ntd[0]).length,fatter=R.mean.filter(v=>v>R.mean[0]+1e-6).length,passed=R.passes.filter(Boolean).length;
$('answer').textContent=`${PHASE[S.phase]}、${POOL[S.pool]}：160 組之中，獲利高於原版的有 ${richer} 組，每筆均值高於原版的有 ${fatter} 組，同時達到 60% 勝率與 10% 均值的有 ${passed} 組。`;
const list=[...new Set([0,now,code(0,0,2),code(0,3,0),code(9,0,0)])];
swap('compare',...sheet(['設定','筆數','勝率','每筆均值','中位數','淨賺逾 1%','淨賺逾 10%','獲利（元）','最大回撤','最差單筆'],
list.map(k=>[label(k),R.n[k],pct(R.win[k]),pct(R.mean[k]),pct(R.median[k]),pct(R.over1[k]),pct(R.over10[k]),money(R.profit_ntd[k]),pct(R.mdd[k]),pct(R.worst[k])]),i=>list[i]===now));
const gap=R.profit_ntd[now]-R.profit_ntd[0];
$('detail').textContent=`${label(now)}：100 萬元變成 ${money(1e6+R.profit_ntd[now])} 元`+(now?`，比原版${gap<0?'少':'多'} ${money(Math.abs(gap))} 元`:'')+`。平均持有 ${R.hold[now].toFixed(1)} 日。出場原因為停利 ${R.target_n[now]}、停損 ${R.stop_n[now]}、移動停利 ${R.trailing_n[now]}、保本 ${R.be_n[now]}、到期 ${R.time_n[now]}、延後成交 ${R.deferred_n[now]} 筆，曾賣出一半 ${R.half_n[now]} 筆。`;
map(R,now,M);$('mainOnly').hidden=S.pool!=='expanded';
if(S.pool==='expanded'){why(R,now);nav(now);range(now,M)}}

function map(R,now,M){
$('mapTitle').textContent=`160 組設定的${M.name}`;
const v=R[S.metric],top=Math.max(...v.map(x=>Math.abs(x-v[0])))||1;
const cell=k=>{const d=v[k]-v[0],mix=Math.round(Math.abs(d)/top*60);
return el('td',{},el('button',{type:'button',class:k===now?'on':'',style:`background:color-mix(in oklab,var(${d<0?'--worse':'--better'}) ${mix}%,var(--mid))`,'aria-label':`${label(k)}，${M.name} ${M.f(v[k])}`,
onclick:()=>{S.t=k>>4;S.p=k>>2&3;S.b=k&3;hide();draw()},...hover(()=>[{v:label(k),k:''},{v:M.f(v[k]),k:M.name},...(k?[{v:apart(S.metric,d),k:'與原版差距'}]:[]),...['win','mean','profit_ntd','mdd'].filter(q=>q!==S.metric).map(q=>({v:METRIC[q].f(R[q][k]),k:METRIC[q].name}))])},(R.passes[k]?'◆':'')+M.f(v[k]).replace('%','')))};
swap('map',el('thead',{},el('tr',{},el('th',{},'分批停利'),D.parts.map(p=>el('th',{colspan:4,class:'group',scope:'colgroup'},half(p)||'不分批'))),
el('tr',{},el('th',{},'獲利保本'),D.parts.map(()=>D.breaks.map(b=>el('th',{scope:'col'},b?`漲${b}%`:'無'))))),
el('tbody',{},D.trails.map((t,i)=>el('tr',{},el('th',{scope:'row'},trail(t)||'不用移動停利'),D.parts.map((_,p)=>D.breaks.map((_,b)=>cell(code(i,p,b))))))))}

function axis(ticks,at,f){return [el('div',{}),el('div',{class:'ticks'},ticks.map(t=>el('span',{style:`left:${at(t)}%`},f(t)))),el('div',{})]}
function why(R,now){
const P=D.pairs[S.phase],n=R.n[0],keys=[...SINGLES,...(now&&!SINGLES.includes(now)?[now]:[])];
const rows=keys.map(k=>({k,save:P.gain_sum[k]/n,cut:P.cut_sum[k]/n}));
const lo=Math.min(-.5,...rows.map(r=>r.cut))*1.04,hi=Math.max(.5,...rows.map(r=>r.save))*1.04,at=v=>(v-lo)/(hi-lo)*100,ticks=nice(lo,hi),f=v=>signed(v,x=>minus(+x.toFixed(2)));
$('whyText').textContent=`固定原版的 ${n} 個買點，只換出場方式。長條是分攤到每筆交易的影響，單位為百分點，右側數字是兩者相抵後的淨影響。`;
swap('why',...rows.flatMap(({k,save,cut})=>[el('div',{class:'name'},k===now?el('b',{},label(k)):label(k)),
el('div',{class:'track',tabindex:0,role:'img','aria-label':`${label(k)}，救回 ${save.toFixed(2)}，砍掉 ${minus(cut.toFixed(2))} 個百分點`,...hover(()=>[{v:label(k),k:''},{v:points(save),k:`救回（${P.better[k]} 筆變好）`,hue:'var(--better)'},{v:points(cut),k:`砍掉（${P.worse[k]} 筆變差）`,hue:'var(--worse)'},`${P.loss_to_win[k]} 筆由虧轉賺，${P.win_to_loss[k]} 筆由賺轉虧`])},
ticks.map(t=>el('i',{class:'rule'+(t?'':' zero'),style:`left:${at(t)}%`})),el('i',{class:'bar cut',style:`left:${at(cut)}%;width:calc(${at(0)-at(cut)}% - 1px)`}),el('i',{class:'bar save',style:`left:calc(${at(0)}% + 1px);width:calc(${at(save)-at(0)}% - 1px)`})),
el('div',{class:'num'},points(save+cut))]),...axis(ticks,at,f));
swap('whyTable',...sheet(['設定','改變筆數','變好','變差','救回','砍掉','淨影響','虧轉賺','賺轉虧'],rows.map(({k,save,cut})=>[label(k),P.changed[k],P.better[k],P.worse[k],points(save),points(cut),points(save+cut),P.loss_to_win[k],P.win_to_loss[k]]),i=>rows[i].k===now))}

let last=0;
function nav(now){last=now;
const {months,values}=D.nav[S.phase],lines=[{k:0,hue:'var(--ink2)'},...(now?[{k:now,hue:'var(--pick)'}]:[])].map(l=>({...l,y:[1000,...values[l.k]].map(v=>v/10)})),n=months.length;
swap('navLegend',...lines.map(l=>el('span',{},el('i',{class:'stroke',style:'background:'+l.hue}),label(l.k))));
const box=$('plot'),W=Math.max(280,box.clientWidth),H=280,L=40,B=26,T=10,all=lines.flatMap(l=>l.y),ticks=nice(Math.min(...all),Math.max(...all)*1.02,4),lo=Math.min(ticks[0],...all),hi=Math.max(...all)*1.02;
const x=i=>L+i/n*(W-L-12),y=v=>T+(hi-v)/(hi-lo)*(H-T-B),svg=shape('svg',{viewBox:`0 0 ${W} ${H}`,role:'img','aria-label':'帳戶淨值走勢，資料表列出各年底數字'});
for(const t of ticks)svg.append(shape('path',{d:`M${L} ${y(t)}H${W-12}`,stroke:'var(--grid)'}),shape('text',{x:L-7,y:y(t)+4,'text-anchor':'end'},String(t)));
const years=months.map((m,i)=>[m,i]).filter(([m])=>m.endsWith('-01')),skip=Math.ceil(years.length/Math.max(2,Math.floor(W/74)));
years.forEach(([m,i],j)=>{if(j%skip===0)svg.append(shape('text',{x:x(i),y:H-7,'text-anchor':j?'middle':'start'},m.slice(0,4)))});
for(const l of lines)svg.append(shape('path',{d:l.y.map((v,i)=>(i?'L':'M')+x(i).toFixed(1)+' '+y(v).toFixed(1)).join(''),fill:'none',stroke:l.hue,'stroke-width':2,'stroke-linejoin':'round','stroke-linecap':'round'}));
const hair=shape('path',{stroke:'var(--axis)',d:''}),dots=lines.map(l=>shape('circle',{r:5,fill:l.hue,stroke:'var(--surface)','stroke-width':2,cx:-20,cy:0}));svg.append(hair,...dots);
svg.addEventListener('pointermove',e=>{const r=svg.getBoundingClientRect(),i=Math.max(1,Math.min(n,Math.round(((e.clientX-r.left)*W/r.width-L)/(W-L-12)*n)));hair.setAttribute('d',`M${x(i)} ${T}V${H-B}`);lines.forEach((l,j)=>{dots[j].setAttribute('cx',x(i));dots[j].setAttribute('cy',y(l.y[i]))});show(e,[months[i-1],...lines.map(l=>({v:l.y[i].toFixed(1)+' 萬',k:label(l.k),hue:l.hue}))])});
svg.addEventListener('pointerleave',()=>{hide();hair.setAttribute('d','');dots.forEach(c=>c.setAttribute('cx',-20))});
swap('plot',svg);
const ends=months.map((m,i)=>i).filter(i=>i===n-1||months[i].slice(0,4)!==months[i+1].slice(0,4));
swap('navTable',...sheet(['月份',...lines.map(l=>label(l.k)+'（萬元）')],ends.map(i=>[months[i],...lines.map(l=>l.y[i+1].toFixed(1))])))}

function range(now,M){
const m=S.metric,A=D.paths[S.phase].map(r=>({k:r.rule,low:r[m][0],mid:r[m][1],high:r[m][2],real:r[m][3],beat:r[m][4]})).sort((a,b)=>b.mid-a.mid),base=A.find(r=>r.k===0);
const min=Math.min(...A.map(r=>Math.min(r.low,r.real))),max=Math.max(...A.map(r=>Math.max(r.high,r.real))),pad=(max-min)*.03,lo=min-pad,hi=max+pad,at=v=>(v-lo)/(hi-lo)*100,ticks=nice(lo,hi,4);
$('rangeText').textContent=`同一天有多檔符合時，隨機決定買哪兩檔，每組模擬 ${D.draws} 次。虛線是原版中位數 ${M.f(base.mid)}${m==='profit_ntd'?' 萬元':''}。右側是同樣挑股順序下，${M.name.replace('（萬元）','')}勝過原版的機率。`;
swap('range',...A.flatMap(r=>[el('div',{class:'name'},r.k===now||!r.k?el('b',{},label(r.k)):label(r.k)),
el('div',{class:'track',tabindex:0,role:'img',style:`--hue:var(${r.k?'--pick':'--ink2'})`,'aria-label':`${label(r.k)}，中位數 ${M.f(r.mid)}，95% 範圍 ${M.f(r.low)} 至 ${M.f(r.high)}，實際 ${M.f(r.real)}`,...hover(()=>[{v:label(r.k),k:''},{v:M.f(r.mid),k:'中位數'},{v:M.f(r.low)+' 至 '+M.f(r.high),k:'95% 範圍'},{v:M.f(r.real),k:'實際回測'}])},
ticks.map(t=>el('i',{class:'rule',style:`left:${at(t)}%`})),el('i',{class:'rule mark',style:`left:${at(base.mid)}%`}),el('i',{class:'range',style:`left:${at(r.low)}%;width:${at(r.high)-at(r.low)}%`}),el('i',{class:'median',style:`left:${at(r.mid)}%`}),el('i',{class:'actual',style:`left:${at(r.real)}%`})),
el('div',{class:'num'},r.k?r.beat.toFixed(r.beat>0&&r.beat<1?1:0)+'%':'基準')]),...axis(ticks,at,t=>m==='profit_ntd'?wan(t).replace('.0',''):minus(t)+'%'));
swap('rangeTable',...sheet(['設定','中位數','95% 下緣','95% 上緣','實際回測','勝過原版的機率'],A.map(r=>[label(r.k),M.f(r.mid),M.f(r.low),M.f(r.high),M.f(r.real),r.k?r.beat.toFixed(1)+'%':'—']),i=>A[i].k===now))}

controls();draw();
new ResizeObserver(()=>{if(S.pool==='expanded'&&$('plot').firstChild?.viewBox.baseVal.width!==Math.max(280,$('plot').clientWidth))nav(last)}).observe($('plot'));
</script></body></html>
"""

if __name__=='__main__':
    text=PAGE.replace('/*DATA*/',json.dumps(collect(),separators=(',',':'),ensure_ascii=False))
    (OUT/'compare.html').write_text(text,encoding='utf-8')
    print('compare.html',round(len(text.encode())/1024),'KB')
