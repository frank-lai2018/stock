"""Stock-level look at the 2000 and 2002 crashes using Yahoo prices of companies that still exist.

About two fifths of the companies listed in 2000 are missing, so treat every figure as an upper bound.
"""
import json,time,sys,urllib.request,warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np,pandas as pd
root=Path(__file__).resolve().parent;box=root/'cache/yahoo2000';box.mkdir(exist_ok=True);OUT=root/'goal80'
def fetch(code):
    f=box/f'{code}.json'
    if f.exists():return True
    u=f'https://query1.finance.yahoo.com/v8/finance/chart/{code}.TW?period1=946684800&period2=1136073600&interval=1d&events=div%2Csplit'
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=20) as r:f.write_bytes(r.read())
            time.sleep(.25);return True
        except Exception as e:
            if '404' in str(e):return False
            time.sleep(3*(k+1))
    return False
def load(cal):
    A={k:[] for k in ('open','high','low','close','value')};names=[]
    for f in sorted(box.glob('*.json')):
        j=json.loads(f.read_text())['chart']['result']
        if not j or 'timestamp' not in j[0]:continue
        j=j[0];t=pd.to_datetime(j['timestamp'],unit='s').strftime('%Y-%m-%d');q=pd.DataFrame(j['indicators']['quote'][0],index=t);q['adj']=j['indicators']['adjclose'][0]['adjclose'];q=q[~q.index.duplicated()]
        q=q[(q.close>0)&(q.volume>0)];k=q.adj/q.close;d=pd.DataFrame({x:q[x]*k for x in ('open','high','low','close')});d['value']=q.close*q.volume;d=d.reindex(cal)
        for x in A:A[x].append(d[x].to_numpy())
        names.append(int(f.stem))
    return np.array(names),{k:np.array(v) for k,v in A.items()}
if __name__=='__main__':
    m=pd.read_csv(root/'cache/long_members.csv');want=m[(m.market=='上市')&(m.list_date<'2000-06-01')].stock_id.tolist()
    with ThreadPoolExecutor(3) as pool:got=list(pool.map(fetch,want))
    print('下載',sum(got),'/',len(want))
    s=pd.read_csv(root/'cache/index_1997.csv');v=s.close.to_numpy();cal=s.trade_date.tolist();a0=cal.index('2000-01-04');cal=cal[a0:a0+1480];v=v[a0:a0+1480]
    names,A=load(cal);print('可用',len(names));COST=lambda g:g*.999/1.001-1-.006;rows=[]
    c=pd.DataFrame(A['close'].T).ffill(limit=10).to_numpy().T;H=720
    for day,nm in (('2000-08-30','2000 觸發就買'),('2001-01-09','2000 站上60日線'),('2002-08-05','2002 觸發就買'),('2002-10-23','2002 站上60日線')):
        t=cal.index(day);amt=np.nanmean(A['value'][:,max(0,t-19):t+1],axis=1);gap=A['open'][:,t+1]/c[:,t]-1
        i=np.flatnonzero((amt>=2e7)&np.isfinite(A['open'][:,t+1])&~((A['high'][:,t+1]==A['low'][:,t+1])&(gap>=.065))&(np.abs(gap)<.5));e=A['open'][i,t+1]
        w=slice(t+1,t+H+1);C=pd.DataFrame(c[i][:,w]/e[:,None]).ffill(axis=1).to_numpy();g=lambda k:np.where(np.isfinite(A[k][i][:,w]),A[k][i][:,w]/e[:,None],C)
        h,l,o=g('high'),g('low'),g('open');before=np.c_[np.full(len(i),-np.inf),np.maximum.accumulate(h,axis=1)[:,:-1]];r=np.arange(len(i))
        for k,hit,px in (('trail',(before>=1.5)&(l<=before*.75),np.minimum(o,before*.75)),('+50',h>=1.5,np.full_like(h,1.5)),('+100',h>=2,np.full_like(h,2.)),('time',np.zeros_like(h,bool),C)):
            any_=hit.any(axis=1);j=np.where(any_,hit.argmax(axis=1),C.shape[1]-1);R=COST(np.where(any_,px[r,j],C[r,j]));top=np.argsort(-amt[i])[:20]
            rows.append(dict(大跌=nm,出場=k,檔數=len(i),勝率=(R>0).mean()*100,均值=R.mean()*100,中位=np.median(R)*100,賺五成=(R>=.485).mean()*100,成交額前20勝率=(R[top]>0).mean()*100,成交額前20均值=R[top].mean()*100,指數=(v[t+H]/v[t+1]-1)*100,途中最深=(np.nanmin(np.nanmean(C,axis=0))-1)*100))
    z=pd.DataFrame(rows);z.to_csv(OUT/'crash_2000_2002.csv',index=False,encoding='utf-8-sig',float_format='%.4f');pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',220);print(z.round(1).to_string(index=False))
