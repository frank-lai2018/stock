"""第十二階段：大盤波段。長走勢結束就賣，十個月後買回，和一直持有比較。

用法：python book_swing.py world | near | tw
"""
import sys,time
from book_far import *
def monthly_state(s,k=20,wait=10):
    """每個月底是否應該持有。長走勢結束後 wait 個月內不持有。"""
    m=pd.Series(s.index).str[:7].to_numpy();at=np.flatnonzero(np.r_[m[1:]!=m[:-1],False]);c=s.to_numpy()[at];e=pd.Series(c).ewm(span=20,adjust=False,min_periods=20).mean().to_numpy();run=0;gap=999;o=[]
    for a,b in zip(c,e):
        if np.isfinite(b) and a>b:run+=1;gap+=1
        else:gap=0 if run>=k else gap+1;run=0
        o.append(gap>=wait)
    return at,np.array(o),np.isfinite(e)
def swing(s,k=20,wait=10,cost=.004,first=None):
    """逐日淨值與每筆交易。訊號為月底，下一個交易日收盤成交。"""
    v=s.to_numpy(float);n=len(v);at,hold,ok=monthly_state(s,k,wait);start=at[np.flatnonzero(ok)[0]]+1 if first is None else int(np.searchsorted(s.index.to_numpy(str),first));want=np.zeros(n,bool);want[start]=True;j=np.searchsorted(at,start)-1;want[start]=bool(hold[max(j,0)]);pos=want[start]
    for q,(t,h) in enumerate(zip(at,hold)):
        if t+1<n and t+1>start:want[t+1]=h
    state=np.zeros(n,bool);cur=pos;marks={t+1:h for t,h in zip(at,hold) if t+1>start and t+1<n}
    nav=np.ones(n-start);T=[];ent=v[start] if cur else None;ed=start
    for d in range(start+1,n):
        nav[d-start]=nav[d-start-1]*(v[d]/v[d-1] if cur else 1.);h=marks.get(d,cur)
        if h!=cur:
            nav[d-start]*=1-cost/2
            if cur:T.append((s.index[ed],s.index[d],v[d]/ent*(1-cost)-1,(d-ed)/250))
            else:ent=v[d];ed=d
            cur=h
    if cur:T.append((s.index[ed],'持有中',v[-1]/ent*(1-cost)-1,(n-1-ed)/250))
    return nav,v[start:]/v[start],T,s.index[start]
def stat(nav,years):return (nav[-1]**(1/years)-1)*100,(nav/np.maximum.accumulate(nav)-1).min()*100
def compare(nm,s,**kw):
    a,b,T,st=swing(s,**kw);y=(pd.Timestamp(s.index[-1])-pd.Timestamp(st)).days/365.25;ra,da=stat(a,y);rb,db=stat(b,y);r=np.array([x[2] for x in T]);inside=sum(x[3] for x in T)*250/len(a);return dict(市場=nm,起始=st[:7],年數=y,波段年化=ra,長抱年化=rb,年化差=ra-rb,波段回撤=da,長抱回撤=db,交易數=len(r),勝率=(r>0).mean()*100,每筆平均=r.mean()*100,每筆中位數=np.median(r)*100,在場比例=inside*100),T
def sources():
    from goal_e1_world import MARKETS,closes
    return {**{b:closes(a) for a,b in MARKETS.items()},'台股加權':pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close}
if __name__=='__main__':
    table();S=sources()
    if sys.argv[1]=='world':
        rows=[];keep=[]
        for nm,s in S.items():r,T=compare(nm,s);rows.append(r);keep+=[(nm,*x) for x in T]
        t=pd.DataFrame(rows);print(t.round(1).to_string(index=False));t.to_csv(OUT/'swing_world.csv',index=False,encoding='utf-8-sig',float_format='%.2f');x=t[t.市場!='台股加權'];print('海外：回撤較小',int((x.波段回撤>x.長抱回撤+.01).sum()),'/8，年化不低於長抱 0.5 點以上',int((x.年化差>=-.5).sum()),'/8，年化較高',int((x.年化差>0).sum()),'/8');k=pd.DataFrame(keep,columns=['市場','買進','賣出','淨報酬','年數']);k.to_csv(OUT/'swing_trades.csv',index=False,encoding='utf-8-sig',float_format='%.4f');q=k[k.賣出!='持有中'];print('海外已結束交易',len(q[q.市場!='台股加權']),'勝率',round((q[q.市場!='台股加權'].淨報酬>0).mean()*100,1),'平均',round(q[q.市場!='台股加權'].淨報酬.mean()*100,1));print(k[k.市場=='台股加權'].assign(淨報酬=lambda v:(v.淨報酬*100).round(1),年數=lambda v:v.年數.round(1)).to_string(index=False))
    if sys.argv[1]=='near':
        # 鄰近設定：走勢長度 16、20、24 與等待 6 至 14 個月，看結果是否平坦
        rows=[]
        for k in (16,20,24):
            for w in (6,8,10,12,14):
                x=[];q=[]
                for nm,s in S.items():
                    r,T=compare(nm,s,k=k,wait=w);x.append(r)
                    if nm!='台股加權':q+=[y[2] for y in T if y[1]!='持有中']
                t=pd.DataFrame(x);f=t[t.市場!='台股加權'];tw=t[t.市場=='台股加權'].iloc[0];q=np.array(q);rows.append(dict(走勢月數=k,等待月數=w,海外回撤較小=int((f.波段回撤>f.長抱回撤+.01).sum()),海外年化達標=int((f.年化差>=-.5).sum()),海外平均年化差=f.年化差.mean(),海外平均回撤差=(f.波段回撤-f.長抱回撤).mean(),海外交易數=len(q),海外勝率=(q>0).mean()*100,海外每筆平均=q.mean()*100,台股年化差=tw.年化差,台股回撤=tw.波段回撤))
        t=pd.DataFrame(rows);print(t.round(1).to_string(index=False));t.to_csv(OUT/'swing_near.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
    if sys.argv[1]=='tw':
        # 訊號用加權指數，買賣 0050 含息還原價；開盤與收盤成交各算一次
        from goal_h2_etf import etf
        x=S['台股加權'];at,hold,ok=monthly_state(x);sig=pd.Series(hold,index=np.asarray(x.index.to_numpy(str))[at]);q=etf('0050');d=q.d.to_numpy(str);n=len(d);rows=[];led=[]
        for first in ('2011-01','2010-01'):
            for px in ('o','c'):
                v=q[px].to_numpy(float);c=q.c.to_numpy(float);b=int(np.searchsorted(d,first));t0=b;state=None;cash=1.;sh=0.;nav=np.ones(n-t0);T=[]
                for i in range(t0,n):
                    # 前一個交易日若是月底，今天依訊號成交
                    prev=d[i-1];want=state
                    if i==t0 or prev in sig.index:
                        past=sig[sig.index<=prev];want=bool(past.iloc[-1]) if len(past) else True
                    if want and not state:e=v[i];sh=cash*(1-.002)/e;cash=0.;ed=d[i]
                    if state and not want:cash=sh*v[i]*(1-.002);T.append((ed,d[i],(v[i]/e)*(1-.002)**2-1));sh=0.
                    state=want;nav[i-t0]=cash+sh*c[i]
                if state:T.append((ed,'持有中',c[-1]/e*(1-.002)-1))
                y=(pd.Timestamp(d[-1])-pd.Timestamp(d[t0])).days/365.25;h=c[t0:]/v[t0];ra,da=stat(nav,y);rb,db=stat(h,y);rows.append(dict(起始=d[t0],成交='開盤' if px=='o' else '收盤',波段年化=ra,長抱年化=rb,波段回撤=da,長抱回撤=db,交易數=len(T)))
                if first=='2011-01' and px=='o':led=T
        t=pd.DataFrame(rows);print(t.round(1).to_string(index=False));t.to_csv(OUT/'swing_0050.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
        for a in led:print(a[0],a[1],round(a[2]*100,1))
