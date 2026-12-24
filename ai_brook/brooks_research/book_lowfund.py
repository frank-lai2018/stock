"""第四十五階段：每月換股的低波動組合，模擬低波動 ETF。規則見 goal80/protocol.md 的亥之四十五。

用法：python book_lowfund.py run 樣本 | show　樣本為 book_now 的十個與 book_abroad2 的七個
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
LF=sys.argv[1:];sys.argv=['book_basket.py','_']
from book_basket import *
from book_lib import roll
from book_us import crash
from book_abroad import MARKET
from book_abroad2 import FLOOR,own_calendar
from goal_steps import play as one_step,CURVES,LIMIT
SET=('低波動','等額','指數')
def loose(nm,p):
    """成交額、股價、上市滿一年都合格，但不套用 10.5% 條件。股價門檻由原合格表反推，回傳 合格表 與 加回條件後和原表不同的比例。"""
    live=np.isfinite(p.c);tail=[s.rsplit('.',1)[1] if '.' in s else '' for s in p.codes.astype(str)];least=np.array([FLOOR[x][0] for x in tail],'float32')[:,None] if nm in NEW7 else 5e6 if nm=='美股' else 2e7 if nm[:2]=='台股' else MARKET[nm][1]
    year=own_calendar(live,p.value,tail)[0] if nm in NEW7 else roll(live.astype('float32'),250,'sum')>=245
    prev=np.full_like(p.last,np.nan);prev[:,1:]=p.last[:,:-1];calm=roll((np.nan_to_num(np.abs(p.c/prev-1))>.105).astype('float32'),60,'max')<1;base=year&(p.amount>=least)&live
    know=pd.DataFrame(np.where(base&calm,p.ok.astype('float32'),np.nan).T).ffill().bfill().fillna(1.).to_numpy().T>.5;x=base&know;return x,float(((x&calm)!=p.ok).sum()/max(p.ok.sum(),1))
def fund(p,L,me,share):
    """每月底收盤選股，隔日收盤換股，等額持有到下次換股。share 為取波動最低的比例。回傳 淨值、開始位置、平均單邊週轉、平均檔數。"""
    nav=np.full(p.n,np.nan);old=None;w0=None;u0=None;turn=[];size=[];v=1.
    for t in me:
        if t<249 or t+2>=p.n:continue
        i=np.flatnonzero(L[:,t]&p.can[:,t+1])
        if len(i)>=20:
            if share<1:x=p.last[i,t-60:t+1];s=np.nanstd(x[:,1:]/x[:,:-1]-1,axis=1);i=i[np.argsort(s,kind='stable')[:max(int(round(len(i)*share)),4)]]
        elif old is None:continue
        else:i=old
        u=t+1
        if old is None:nav[u]=1.;buy=1.
        else:
            path=p.last[old,u0+1:u+1]/p.last[old,u0][:,None];m=path*w0[:,None];nav[u0+1:u+1]=v*m.sum(0);v=float(nav[u]);d=m[:,-1]/m[:,-1].sum();now=dict(zip(old,d));buy=sum(max(1/len(i)-now.get(q,0.),0.) for q in i) if i is not old else 0.
        if i is not old:v*=1-.006*buy;turn.append(buy);size.append(len(i));w0=np.full(len(i),1/len(i));old=i
        else:w0=d
        u0=u
    m=p.last[old,u0+1:]/p.last[old,u0][:,None]*w0[:,None];nav[u0+1:]=v*m.sum(0);return nav,int(np.argmax(np.isfinite(nav))),np.mean(turn[1:]),np.mean(size)
if __name__=='__main__':
    table();t0=time.time()
    if LF[0]=='run':
        nm=LF[1];p,_=panel_of(nm);we=week_end(p.dates);ix=index_of(nm,p);lo,hi={'台股old':('2000-12','2011'),'台股new':('2010-12','2099'),'台股90':('1993','2001'),'美股':('1984-12','2099')}.get(nm,('1990','2099'));L,miss=loose(nm,p);me=month_ends(p);N={}
        for k,share in (('低波動',.2),('等額',1.)):N[k]=fund(p,L,me,share)
        if nm[:2]=='台股':w=pd.read_csv(cache/('index_1990.csv' if nm=='台股90' else 'index_1997.csv'));d,v=w.trade_date.to_numpy(str),w.close.to_numpy(float);no=pd.Series(crash(v),index=d).reindex(p.dates).ffill().fillna(False).to_numpy(bool)
        else:f=int(np.argmax(np.isfinite(ix)));d,v=p.dates[f:].astype(str),ix[f:];no=np.r_[np.zeros(f,bool),crash(v)]
        st=months(d,v);st.index=st.index.str[:7];a0=max(N['低波動'][1],N['等額'][1]);S={'低波動':N['低波動'][0],'等額':N['等額'][0],'指數':ix};rows=[]
        for t in me:
            if t<a0 or not lo<=p.dates[t]<hi or t+LIMIT>=p.n or not np.isfinite(ix[t]) or p.dates[t][:7] not in st.index:continue
            s=st.loc[p.dates[t][:7]];can=bool(s.run<20 and s.gap15>=10);w=slice(t+1,t+LIMIT+1);r=dict(樣本=nm,月份=p.dates[t][:7],可買=can)
            for k in SET:q=S[k][w]/S[k][t];x,n,h=leave(q,q,we[w]);a,n1,u,_=one_step(q[None],q[None],np.r_[1.,q[:-1]][None],q[None],CURVES['乙'],np.where(no[w],0.,.15));r.update({k+'S1':COST(x),k+'S1日':n,k+'S1深':q[:n].min()-1,k+'E1':float(a[0]),k+'E1日':int(n1[0]),k+'E1深':q[:int(n1[0])].min()-1})
            rows.append(r)
        z=pd.DataFrame(rows);e=int(np.flatnonzero(p.dates<'2001')[-1]) if nm=='台股90' else p.n-1;b=next(t for t in me if t>=a0 and p.dates[t]>=lo and np.isfinite(ix[t]));y=(pd.Timestamp(p.dates[e])-pd.Timestamp(p.dates[b])).days/365.25;g=dict(樣本=nm,起=p.dates[b][:7],週轉=N['低波動'][2]*100,檔數=N['低波動'][3],不符=miss*100)
        for k in SET:g[k+'年化'],g[k+'回撤']=quality(S[k][b:e+1]/S[k][b],y)
        z.to_pickle(cache/f'book_lowfund_{(ALL+NEW7).index(nm)}.pkl');pd.DataFrame([g]).to_pickle(cache/f'book_lowfund_acc_{(ALL+NEW7).index(nm)}.pkl');print({k:round(v,2) if isinstance(v,float) else v for k,v in g.items()},len(z),'月',round(time.time()-t0),'秒')
    if LF[0]=='show':
        z=pd.concat([pd.read_pickle(cache/f'book_lowfund_{k}.pkl') for k in range(17)],ignore_index=True);z.to_csv(OUT/'lowfund.csv',index=False,encoding='utf-8-sig',float_format='%.4f');a=pd.concat([pd.read_pickle(cache/f'book_lowfund_acc_{k}.pkl') for k in range(17)],ignore_index=True);a.to_csv(OUT/'lowfund_hold.csv',index=False,encoding='utf-8-sig',float_format='%.2f');rows=[];W=lambda v:(v>0).mean()*100
        for ttl,x in (('全部月份',z),('只算允許買進的月份',z[z.可買])):
            for nm,q in [*((n,x[x.樣本==n]) for n in ALL+NEW7),('挑選',x[x.樣本.isin(ALL)]),('驗證',x[x.樣本.isin(NEW7)]),('全部',x)]:rows.append(dict(範圍=ttl,樣本=nm,月份=len(q),**{f'{k}{e}{c}':f(q[k+e]) for e in ('S1','E1') for k in SET for c,f in (('勝率',W),('每筆',lambda v:v.mean()*100))},**{f'{k}{e}最差':q[k+e].min()*100 for e in ('S1','E1') for k in SET},**{f'{k}S1深':q[k+'S1深'].mean()*100 for k in SET}))
        t=pd.DataFrame(rows);t.to_csv(OUT/'lowfund_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
        for ttl,x in t.groupby('範圍',sort=False):
            print('\n'+ttl);print(pd.DataFrame(dict(樣本=x.樣本,月份=x.月份,**{f'{e} {k}':[f'{a:.1f}/{b:+.1f}' for a,b in zip(x[f'{k}{e}勝率'],x[f'{k}{e}每筆'])] for e in ('S1','E1') for k in SET})).to_string(index=False));q=x.iloc[:17];ok=(q.低波動S1勝率>=q.等額S1勝率-1e-9)&(q.低波動S1勝率>=q.指數S1勝率-1e-9);w=x.iloc[-1];print('勝率不低於兩個對照的樣本',int(ok.sum()),'／17　合計',round(w.低波動S1勝率,1),round(w.低波動S1每筆,1),'通過',bool(ok.sum()>=13 and w.低波動S1勝率>=90 and w.低波動S1每筆>=12));print('最差',{f'{k}{e}':round(w[f'{k}{e}最差'],1) for e in ('S1','E1') for k in SET},'平均最深',{k:round(w[k+'S1深'],1) for k in SET})
        print('\n一直持有');print(a.round(1).to_string(index=False));print('平均',a.drop(columns=['樣本','起']).mean().round(2).to_dict())
