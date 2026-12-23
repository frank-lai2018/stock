"""How much do missing delisted stocks flatter the crash results? Uses the exchanges' own daily tables."""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
import json,re
from goal_basket import *
box=cache/'exchange'
def num(x):
    x=re.sub(r'<[^>]+>','',str(x)).replace(',','').strip()
    try:return float(x)
    except ValueError:return np.nan
def table(name,wide=250):
    f=box/(name+'.json')
    if not f.exists():return None
    j=json.loads(f.read_text(encoding='utf-8'));best=max([z for z in (j.get('tables') or [j]) if z and z.get('data')],key=lambda z:len(z['data']),default=None)
    if best is None or len(best['data'])<wide:return None
    return pd.DataFrame(best['data'],columns=[re.sub(r'\s','',re.sub(r'<[^>]+>','',str(c))) for c in best['fields']][:len(best['data'][0])] if len(best['fields'])>=len(best['data'][0]) else None)
def market(day,kind='price'):
    """Common stocks on both exchanges: open, close, turnover or price-to-book."""
    out=[]
    for host,(code,name) in dict(twse=('證券代號','證券名稱'),tpex=('代號','名稱')).items():
        t=table(f"{host}_{kind}_{day.replace('-','')}")
        if t is None:return None
        if code not in t:code,name=('股票代號','公司名稱') if '股票代號' in t else ('證券代號','證券名稱')
        t=t[t[code].astype(str).str.strip().str.fullmatch(r'[1-9]\d{3}')]
        g=lambda *k:next((t[c].map(num) for c in k if c in t),pd.Series(np.nan,index=t.index))
        d=dict(code=t[code].astype(int),name=t[name].astype(str).str.strip(),host=host)
        d|=dict(open=g('開盤價','開盤'),high=g('最高價','最高'),low=g('最低價','最低'),close=g('收盤價','收盤'),amount=g('成交金額','成交金額(元)')) if kind=='price' else dict(pbr=g('股價淨值比'))
        out.append(pd.DataFrame(d))
    return pd.concat(out).drop_duplicates('code').set_index('code')
def outcomes(day,H,calendar):
    """Raw price result for every stock bought on the session after `day`. Delisted names use the last price seen."""
    t=calendar.index(day);a=market(day);v=market(day,'value');b=market(calendar[t+1])
    b['buy']=b.open.where(~((b.high==b.low)&(b.open/a.close.reindex(b.index)-1>=(.095 if day>='2015-06' else .065))))   # locked at limit-up
    x=a[(a.amount>=2e7)&(a.close>=10)].join(v[['pbr']]).join(b[['buy']])
    last=pd.Series(np.nan,index=x.index);seen=pd.Series(0,index=x.index)
    for h in range(60,H+1,60):
        m=market(calendar[min(t+h,len(calendar)-2)])
        if m is None:raise SystemExit(f'missing table for {calendar[t+h]}')
        c=m.close.reindex(x.index);last=c.where(c.notna(),last);seen[c.notna()|x.index.isin(m.index)]=h
    x['last']=last;x['seen']=seen;x['gone']=seen<min(H,max(range(60,H+1,60)));x['raw']=COST(last/x.buy)
    return x.dropna(subset=['buy'])
if __name__=='__main__':
    cal=dates.tolist();rows=[];lost=[]
    for day in ['2011-11-23','2015-08-24','2020-03-19','2022-09-26','2025-04-09']:
        t=cal.index(day)
        x=outcomes(day,360,cal);i=np.searchsorted(codes,x.index);i=np.minimum(i,len(codes)-1);known=codes[i]==x.index
        adj=np.where(known,forward(i,t,360),np.nan);x['ret']=np.where(known,adj,x.raw);x['known']=known;x=x.dropna(subset=['ret'])
        s=(x.amount.rank(pct=True)+x.pbr.where(x.pbr>0).rank(pct=True,ascending=False).fillna(0)).sort_values(ascending=False,kind='stable')
        full,seen=x.loc[s.index[:20]],x.loc[[c for c in s.index if x.known[c]][:20]]
        f=lambda q:f'{(q.ret>0).mean()*100:.1f}% {q.ret.mean()*100:+.1f}%'
        m=x[~x.known];rows.append(dict(事件=day,當時合格=len(x),資料庫缺少=len(m),缺少的結果=f(m) if len(m) else '-',只看現存=f(x[x.known]),補回下市=f(x),二十檔現存=f(seen),二十檔補回=f(full),其中下市=int((~full.known).sum())))
        lost.append(m.assign(event=day)[['event','name','host','buy','last','seen','raw']])
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',240);pd.set_option('display.max_columns',30)
    print(pd.DataFrame(rows).to_string(index=False));z=pd.concat(lost);z.to_csv(OUT/'delisted.csv',encoding='utf-8-sig');print(z.sort_values('raw').groupby('event').head(5).round(2).to_string())
