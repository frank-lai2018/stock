"""Index-only stress test from 1997, which includes the 2000 and 2008 bear markets missing from stock data."""
import numpy as np,pandas as pd
from pathlib import Path
root=Path(__file__).resolve().parent;OUT=root/'goal80'
def build(path):
    """Database closes where available, Yahoo's public ^TWII history before 2010 and for any newer session."""
    import json,urllib.request
    url='https://query1.finance.yahoo.com/v8/finance/chart/%5ETWII?period1=867715200&period2=1798070400&interval=1d'
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=30) as r:j=json.loads(r.read())['chart']['result'][0]
    y=pd.Series(j['indicators']['quote'][0]['close'],index=(pd.to_datetime(j['timestamp'],unit='s')+pd.Timedelta(hours=8)).strftime('%Y-%m-%d')).dropna()
    y=y[~y.index.duplicated(keep='last')];db=pd.read_csv(root/'cache/long_index.csv').set_index('trade_date').close
    pd.concat([y[y.index<db.index[0]],db,y[y.index>db.index[-1]]]).rename('close').to_csv(path,index_label='trade_date')
FILE=root/'cache/index_1997.csv'
if not FILE.exists():build(FILE)
s=pd.read_csv(FILE);v=s.close.to_numpy();d=s.trade_date.to_numpy();n=len(v);S=pd.Series(v)
dd=1-v/S.rolling(250,min_periods=120).max().to_numpy();ma=S.rolling(60).mean().to_numpy()
COST=lambda g:g*.999/1.001-1-.004   # ETF tax is lower than single stocks. Entries use the close after the signal.
def trig(D):
    out=[];armed=True
    for t in range(120,n):
        if armed and dd[t]>=D:out.append(t);armed=False
        elif not armed and dd[t]<=.05:armed=True
    return out
def entry(t,mode):return t if mode=='now' else next((u for u in range(t,n) if v[u]>ma[u]),None)
def account(E,H,w=1.):
    nav=np.ones(n);cash=1.;free=0
    for t in E:
        if t is None or t<free:continue
        e=min(t+H,n-1);base=nav[t];leg=w*base*COST(v[t+1:e+1]/v[t+1]);nav[t+1:e+1]=base+leg;nav[e:]=base+leg[-1];free=e
    return nav
if __name__=='__main__':
    yrs=(pd.Timestamp(d[-1])-pd.Timestamp(d[0])).days/365.25;rows=[];ev=[]
    for D in (.20,.25,.30):
        for mode,nm in (('now','觸發就買'),('confirm','站上60日線')):
            for H in (240,360,480):
                E=[entry(t,mode) for t in trig(D)];done=[t for t in E if t is not None and t+H<n];r=np.array([COST(v[t+H]/v[t+1]) for t in done])
                nav=account(E,H);rows.append(dict(門檻=f'{D:.0%}',進場=nm,H=H,次數=len(r),上漲=int((r>0).sum()),平均=r.mean()*100,最差=r.min()*100,賺逾50=int((r>=.5).sum()),年化=(nav[-1]**(1/yrs)-1)*100,最大回撤=(nav/np.maximum.accumulate(nav)-1).min()*100))
                for t in done:ev.append(dict(level=D,mode=mode,hold=H,entry=d[t],index=v[t],ret=COST(v[t+H]/v[t+1])*100,worst=(v[t+1:t+H+1].min()/v[t+1]-1)*100))
    z=pd.DataFrame(rows);pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',200)
    print(z.round(1).to_string(index=False));print('一直持有 年化',round((v[-1]/v[0])**(1/yrs)*100-100,1),'最大回撤',round((v/np.maximum.accumulate(v)-1).min()*100,1))
    pd.DataFrame(ev).to_csv(OUT/'index_events.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    q=pd.DataFrame(ev).query('level==.25 and hold==360').pivot(index='mode',columns='entry',values='ret');print(pd.DataFrame(ev).query('level==.25 and hold==360').round(1).to_string(index=False))
