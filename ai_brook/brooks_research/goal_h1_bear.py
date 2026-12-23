"""H1 bought every month from 2001 to 2010, through the end of the dot-com bust and 2008. Survivors only."""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
import json
from pathlib import Path
import numpy as np,pandas as pd
root=Path(__file__).resolve().parent;OUT=root/'goal80';NONE=9999;COST=lambda g:g*.999/1.001-1-.006
s=pd.read_csv(root/'cache/index_1997.csv');cal=s.trade_date[(s.trade_date>='2000-01-04')&(s.trade_date<='2013-12-27')].tolist();idx=s.set_index('trade_date').close.reindex(cal).to_numpy();n=len(cal)
def load():
    A={k:[] for k in ('open','high','low','close','value')};names=[]
    for f in sorted((root/'cache/yahoo2013').glob('*.json')):
        j=json.loads(f.read_text())['chart']['result']
        if not j or 'timestamp' not in j[0]:continue
        j=j[0];t=pd.to_datetime(j['timestamp'],unit='s').strftime('%Y-%m-%d');q=pd.DataFrame(j['indicators']['quote'][0],index=t);q['adj']=j['indicators']['adjclose'][0]['adjclose'];q=q[~q.index.duplicated()];q=q[(q.close>0)&(q.volume>0)&(q.adj>0)]
        if len(q)<300:continue
        k=q.adj/q.close;d=pd.DataFrame({x:q[x]*k for x in ('open','high','low','close')});d['value']=q.close*q.volume;d=d.reindex(cal)
        for x in A:A[x].append(d[x].to_numpy('float32'))
        names.append(int(f.stem))
    return np.array(names),{k:np.array(v) for k,v in A.items()}
def roll(x,w,k,least=None):return getattr(pd.DataFrame(x.T).rolling(w,min_periods=least or w),k)().to_numpy().T
def build():
    global cal,n,idx
    names,A=load();v=np.isfinite(A['close']).mean(axis=0);usual=pd.Series(v).rolling(41,center=True,min_periods=10).median().to_numpy();keep=v>=.5*usual   # Yahoo lacks two dozen whole sessions
    A={k:x[:,keep] for k,x in A.items()};cal=[c for c,k in zip(cal,keep) if k];idx=idx[keep];n=len(cal);C=pd.DataFrame(A['close'].T).ffill(limit=10).to_numpy().T;r=np.full_like(C,np.nan);r[:,1:]=C[:,1:]/C[:,:-1]-1
    ok=(roll(np.isfinite(A['close']).astype(float),250,'sum')>=245)&(roll(np.nan_to_num(A['value']),20,'mean')>=2e7)&(roll((np.abs(r)>.105).astype(float),60,'max')<1)
    F=dict(depth=1-C/roll(C,250,'max',200),vol=roll(r,60,'std',50),amount=roll(np.nan_to_num(A['value']),20,'mean'));return names,A,C,ok,F
def month(t,A,C,ok,F,k,rule):
    i=np.flatnonzero(ok[:,t]&np.isfinite(A['open'][:,t+1]));sc=pd.Series(-F['vol'][i,t]).rank(pct=True)+(pd.Series(-F['depth'][i,t]) if rule=='H' else pd.Series(F['amount'][i,t])).rank(pct=True);return i[np.argsort(-sc.fillna(0).to_numpy(),kind='stable')[:k]],len(i)
def run(i,t,A,C,tp,sl,D):
    e=A['open'][i,t+1][:,None];w=slice(t+1,t+D+1);c=pd.DataFrame(C[i][:,w]/e).ffill(axis=1).to_numpy();f=lambda k:np.where(np.isfinite(A[k][i][:,w]),A[k][i][:,w]/e,c);h,l,o=f('high'),f('low'),f('open')
    a=np.where((h>=1+tp).any(1),(h>=1+tp).argmax(1),NONE);b=np.where((l<=1-sl).any(1),(l<=1-sl).argmax(1),NONE) if sl else np.full(len(i),NONE);r=np.arange(len(i));stop=(b<=a)&(b<NONE);win=~stop&(a<NONE);j=np.where(stop,b,np.where(win,a,D-1))
    return COST(np.where(stop,np.minimum(o[r,np.minimum(b,D-1)],1-sl),np.where(win,1+tp,c[:,-1]))),j+1
if __name__=='__main__':
    names,A,C,ok,F=build();print('剔除缺資料的交易日後',n,'日');m=pd.Series(cal).str[:7];ends=[k for k in m.index[m.ne(m.shift(-1))] if k>=250 and k+720<n];print('股票',len(names),'月份',len(ends),cal[ends[0]],cal[ends[-1]])
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',220);rows=[]
    for rule,nm in (('H','接近高點＋低波動'),('V','成交額大＋低波動')):
        P={t:month(t,A,C,ok,F,10,rule) for t in ends}
        for tp in (.2,.25,.3,.4,.5):
            for sl in (0,.4):
                for D in (480,720):
                    for t in ends:
                        r,d=run(P[t][0],t,A,C,tp,sl,D);rows+= [dict(rule=nm,tp=round(tp*100),sl=round(sl*100),days=D,date=cal[t],code=int(names[i]),r=x,d=y) for i,x,y in zip(P[t][0],r,d) if np.isfinite(x)]
    z=pd.DataFrame(rows);z.to_pickle(root/'cache/h1_bear.pkl');z['era']=np.where(z.date<'2004','2001–03',np.where(z.date<'2007','2004–06',np.where(z.date<'2009','2007–08','2009–11')))
    g=z[z.date<'2011'].groupby(['rule','tp','sl','days']).agg(n=('r','size'),勝率=('r',lambda v:(v>0).mean()*100),均值=('r',lambda v:v.mean()*100),虧損平均=('r',lambda v:v[v<=0].mean()*100),最差=('r',lambda v:v.min()*100),天數=('d','mean'));print('2001–2010 年進場');print(g.round(1).to_string())
    y=z[(z.tp==25)&(z.sl==0)&(z.days==720)].assign(y=lambda q:q.date.str[:4]).groupby(['rule','y']).r.agg(勝率=lambda v:(v>0).mean()*100,均值=lambda v:v.mean()*100).round(0);print('每年進場，漲25%賣，不停損，720日');print(y.unstack().to_string())
    print('當月合格檔數',{cal[t][:7]:P[t][1] for t in ends[::12]})
    # The same exits on every eligible stock, to separate the filter from the market.
    b=[]
    for t in ends:
        i=np.flatnonzero(ok[:,t]&np.isfinite(A['open'][:,t+1]));r,_=run(i,t,A,C,.25,0,720);b+=list(r[np.isfinite(r)])
    b=np.array(b);print('全部合格股票 漲25%賣 720日',len(b),round((b>0).mean()*100,1),round(b.mean()*100,1))
