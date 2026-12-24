"""美股驗證：把 H2 選股與 B80 原封不動套到 S&P 500 成分股。

用法：python book_us.py fetch | build | run | market
"""
import json,re,html,sys,time,urllib.request
import numpy as np,pandas as pd
from pathlib import Path
root=Path(__file__).resolve().parent;cache=root/'cache';BOX=cache/'us'
def read(u,tries=3):
    for k in range(tries):
        try:return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=40).read()
        except Exception as e:
            if k==tries-1:raise
            time.sleep(10*(k+1))
def members():
    """代號、產業與納入指數日期。"""
    f=BOX/'_members.csv'
    if not f.exists():
        BOX.mkdir(parents=True,exist_ok=True);t=read('https://en.wikipedia.org/wiki/List_of_S%26P_500_companies').decode('utf-8');x=re.findall(r'<table[^>]*>.*?</table>',t,re.S)[0]
        r=[[html.unescape(re.sub(r'<[^>]+>','',c)).strip() for c in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>',q,re.S)] for q in re.findall(r'<tr[^>]*>(.*?)</tr>',x,re.S)];d=pd.DataFrame(r[1:],columns=r[0]);d=d.rename(columns={'Symbol':'symbol','GICS Sector':'sector','Date added':'added'})[['symbol','sector','added']];d['added']=d.added.str.extract(r'(\d{4}-\d{2}-\d{2})');d.to_csv(f,index=False)
    return pd.read_csv(f)
def fetch():
    m=members();todo=['^GSPC',*m.symbol.str.replace('.','-',regex=False)];fail=0
    for k,s in enumerate(todo):
        f=BOX/f"{s.replace('^','_')}.npz"
        if f.exists():continue
        try:
            j=json.loads(read(f'https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(s)}?period1=315532800&period2=1798000000&interval=1d'))['chart']['result'][0];q=j['indicators']['quote'][0];a=j['indicators']['adjclose'][0]['adjclose'];v=lambda x:np.array([np.nan if y is None else y for y in x],float);d=pd.to_datetime(np.array(j['timestamp']),unit='s').strftime('%Y%m%d').astype(int).to_numpy();np.savez(f,d=d,o=v(q['open']),h=v(q['high']),l=v(q['low']),c=v(q['close']),v=v(q['volume']),a=v(a));fail=0
        except Exception as e:
            fail+=1;print(s,type(e).__name__,str(e)[:80],flush=True)
            if fail>=8:print('連續失敗，停止');break
        if k%50==0:print(k,s,time.strftime('%H:%M:%S'),flush=True)
        time.sleep(.6)
    print('完成',len(list(BOX.glob('*.npz'))),'檔',flush=True)
def crash(v,level=.25,ma=60,reset=.05):
    """前一日收盤時處於「大跌未確認」的交易日，規則與台股相同，但用該市場自己的指數。"""
    s=pd.Series(np.asarray(v,float));d=(1-s/s.rolling(250,min_periods=120).max()).to_numpy();m=s.rolling(ma).mean().to_numpy();x=s.to_numpy();on=ok=False;bad=np.zeros(len(x),bool)
    for k in range(120,len(x)):
        if not on and d[k]>=level:on,ok=True,False
        elif on and d[k]<=reset:on=False
        if on and not ok and x[k]>m[k]:ok=True
        bad[k]=on and not ok
    return np.r_[False,bad[:-1]]
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if sys.argv[1]=='fetch':fetch()
    if sys.argv[1]=='build':
        # 整理成和台股相同格式的面板，用 S&P 500 的交易日曆
        m=members();g=np.load(BOX/'_GSPC.npz');days=g['d'];keep=g['c']>0;days=days[keep];n=len(days);names=[];P={k:[] for k in 'ohlc'};R=[];V=[]
        for s,added in zip(m.symbol,m.added.fillna('1900-01-01')):
            f=BOX/f"{s.replace('.','-')}.npz"
            if not f.exists():continue
            z=np.load(f);good=(z['c']>0)&(z['v']>0)&(z['a']>0)&np.isfinite(z['o'])&(z['o']>0);d=z['d'][good];_,u=np.unique(d,return_index=True);d=d[u];j=np.searchsorted(days,d);w=(j<n);w&=days[np.minimum(j,n-1)]==d;k=(z['a']/z['c'])[good][u][w]
            for x in 'ohlc':a=np.full(n,np.nan,'float32');a[j[w]]=z[x][good][u][w]*k;P[x].append(a)
            a=np.full(n,np.nan,'float32');a[j[w]]=z['c'][good][u][w];R.append(a);a=np.zeros(n,'float32');a[j[w]]=(z['c']*z['v'])[good][u][w];V.append(a);names.append((s,int(added.replace('-',''))))
        o,h,l,c=(np.array(P[x]) for x in 'ohlc');R=np.array(R);V=np.array(V);from book_lib import roll
        last=pd.DataFrame(c.T).ffill().to_numpy('float32').T;prev=np.full_like(last,np.nan);prev[:,1:]=last[:,:-1];r=c/prev-1;live=np.isfinite(c);jump=(np.nan_to_num(np.abs(r))>.105).astype('float32');amt=pd.DataFrame(V.T).rolling(20,min_periods=15).mean().to_numpy('float32').T
        ok=(roll(live.astype('float32'),250,'sum')>=245)&(amt>=5e6)&(R>=5)&(roll(jump,60,'max')<1)&(days[None]>=np.array([a for _,a in names])[:,None]);can=live&(np.abs(o/prev-1)<.5);txt=pd.to_datetime(days.astype(str)).strftime('%Y-%m-%d').to_numpy(str)
        np.savez(cache/'book_us.npz',o=o,h=np.maximum(h,np.maximum(o,c)),l=np.minimum(l,np.minimum(o,c)),c=c,last=last,ok=ok,can=can,amount=amt,value=V,dates=txt,codes=np.array([s for s,_ in names]),index=g['c'][keep],iopen=g['o'][keep],ihigh=g['h'][keep],ilow=g['l'][keep]);print('股票',len(names),'交易日',n,txt[0],txt[-1]);y=pd.Series(txt).str[:4];print('每年年底合格檔數',{k:int(ok[:,v].sum()) for k,v in y.groupby(y).apply(lambda q:q.index[-1]).items() if int(k)%4==0})
    if sys.argv[1]=='run':
        from book_account import *
        p=Panel('us');p.allow=~crash(p.index);ERA=['1985–94','1995–02','2003–09','2010–16','2017–24'];cut=lambda d:np.select([d<'1995',d<'2003',d<'2010',d<'2017'],ERA[:4],ERA[4]);rank=monthly_calm(p);rows=[];rng=np.random.default_rng(5)
        for nm,k in (('緊停損',RULE),('寬停損',WIDE),('H2',dict(R=.15,K=1,S=0,goal='遞減30→10',L=960))):
            t=np.repeat(list(rank),[min(10,len(v)) for v in rank.values()]);i=np.concatenate([v[:10] for v in rank.values()]);w=(p.dates[t]>='1985')&p.entry(i,t,k['L']);i,t=i[w],t[w];x=apply(p,i,t,**k);c=controls(p,t);y=apply(p,c.ravel(),np.repeat(t,3),**k);x['era']=cut(p.dates[t]);y['era']=np.repeat(x.era.to_numpy(),3);x['y']=pd.Series(p.dates[t]).str[:4].to_numpy()
            idx=[];e0=p.index.astype(float)
            for q in sorted(set(t)):
                s=slice(q+1,q+1+k['L']);e=p.iopen[q+1] if p.iopen[q+1]>0 else e0[q+1];M=tuple((v[s]/e)[None].astype('float32') for v in (np.where(p.ihigh>0,p.ihigh,p.index),np.where(p.ilow>0,p.ilow,p.index),np.where(p.iopen>0,p.iopen,p.index),p.index));a,b,u=plan(M,p.allow[None,s],k['R'],k['K'],k['S'],GOALS[k['goal']]);idx.append(dict(r=a[0],days=b[0],units=u[0],era=cut(p.dates[q:q+1])[0]))
            idx=pd.DataFrame(idx)
            for who,z in (('H2 選股',x),('隨機',y),('S&P 500 指數',idx)):
                for e,v in [*z.groupby('era'),('合計',z)]:rows.append(dict(做法=nm,標的=who,時期=e,**brief(v)))
            q=x.groupby('y').r.agg(lambda v:(v>0).mean()*100);print(nm,'逐年勝率',' '.join(f'{a[2:]}:{b:.0f}' for a,b in q.items()))
        t=pd.DataFrame(rows);t.to_csv(OUT/'book_us.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.assign(格=[f'{a:.1f}/{b:+.1f}' for a,b in zip(t.勝率,t.每筆平均)]).pivot(index=['做法','標的'],columns='時期',values='格')[[*ERA,'合計']].to_string());print(t[t.時期=='合計'].round(1).to_string(index=False))
