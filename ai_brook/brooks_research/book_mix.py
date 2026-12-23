"""第二十一階段：S1 沒用到的錢放哪裡，以及 S1、E1、C1 與 0050 的搭配。

用法：python book_mix.py nav old | nav new | idle | mix
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
MIX=sys.argv[1:];sys.argv=['book_unify.py','_']   # 名稱不可與 book_unify 相同，否則會被 import 蓋掉
from book_unify import *
from book_us import crash
def quality(nav,years):r=(nav[-1]**(1/years)-1)*100;d=(nav/np.maximum.accumulate(nav)-1).min()*100;return r,d
def overlay(nav,used,state,mk,cost=.002):
    """閒錢放大盤。state 為前兩天收盤時的訊號，等於訊號隔天收盤才調整。"""
    r=np.r_[0,nav[1:]/nav[:-1]-1];idle=np.r_[0,1-used[:-1]]*np.r_[0,0,state[:-2]];idle=np.clip(idle,0,1);tr=np.abs(np.diff(np.r_[idle,idle[-1]]));return np.cumprod(1+r+idle*mk-cost*tr),idle
def signals_(dates):
    """兩種大盤狀態：月收盤在 20 個月 EMA 之上，以及不在大跌未確認期間。"""
    w=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;m=pd.Series(w.index).str[:7].to_numpy();c=w[np.r_[m[1:]!=m[:-1],False]];e=c.ewm(span=20,adjust=False,min_periods=20).mean();up=(c>e).reindex(w.index).ffill().fillna(False).astype(bool);ok=pd.Series(~crash(w.to_numpy(float)),index=w.index);return up.reindex(dates).ffill().fillna(False).to_numpy(bool),ok.reindex(dates).ffill().fillna(True).to_numpy(bool)
def market_returns(tag,dates):
    if tag=='new':
        from goal_h2_etf import etf
        s=etf('0050').set_index('d').c
    else:s=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close
    s=s.reindex(dates).ffill();return s.pct_change().fillna(0).to_numpy()
if __name__=='__main__':
    table();t0=time.time();what=MIX[0]
    if what=='nav':
        p=pool(MIX[1]);tag=p.tag;rank=ranking(p,'2010-12' if tag=='new' else '2000-12','2099' if tag=='new' else '2011');use={t:(v[:50] if p.buy[t] else []) for t,v in rank.items()};out={}
        for nm,g,S in (('S1',SPEED['中'],.40),('H2 一次買足',SPEED['快'],0),('B80 一次買足',SPEED['慢'],.30)):
            for t in sorted(rank)[:12:3]:nav,T,O,u=simulate(p,use,t,p.n-1,0,0,S,g,960,slots=20,weekly='week' if S else False);out[(nm,p.dates[t])]=pd.DataFrame(dict(nav=nav,used=u),index=p.dates[t:p.n])
        pd.to_pickle(out,cache/f'book_mix_nav_{tag}.pkl');print(tag,round(time.time()-t0),'秒')
    if what=='idle':
        rows=[]
        for tag in ('old','new'):
            for (nm,st),x in pd.read_pickle(cache/f'book_mix_nav_{tag}.pkl').items():
                d=x.index.to_numpy(str);y=(pd.Timestamp(d[-1])-pd.Timestamp(d[0])).days/365.25;mk=market_returns(tag,d);up,ok=signals_(d);nav,used=x.nav.to_numpy(),x.used.to_numpy()
                for lab,z in (('甲 現金',np.zeros(len(d),bool)),('乙 一直放大盤',np.ones(len(d),bool)),('丙 月均線之上才放',up),('丁 大跌未確認時不放',ok)):v,i=overlay(nav,used,z,mk);r,q=quality(v,y);rows.append(dict(期間='2001–2013' if tag=='old' else '2011–2026',策略=nm,起始=st[:7],閒錢=lab,年化=r,最大回撤=q,大盤占比=i.mean()*100))
                if nm=='S1':r,q=quality(np.cumprod(1+mk),y);rows.append(dict(期間='2001–2013' if tag=='old' else '2011–2026',策略='一直持有大盤',起始=st[:7],閒錢='',年化=r,最大回撤=q,大盤占比=100))
        t=pd.DataFrame(rows);t.to_csv(OUT/'s1_idle.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=t.groupby(['期間','策略','閒錢'],sort=False)[['年化','最大回撤','大盤占比']].mean();g['年化÷回撤']=g.年化/g.最大回撤.abs();print(g.round(2).to_string());print(t[t.策略.isin(['S1','一直持有大盤'])].pivot_table(index=['期間','策略','閒錢'],columns='起始',values='年化').round(1).to_string())
    def together(p,use,start,end,extra=None,cap=.6,slots=20,s1=(SPEED['中'],.40),c1=(np.full(720,.30),0)):
        """S1 與 C1 共用一個帳戶，都是一次買足。extra 為 {訊號日位置: 股票清單}。當天賣出的錢隔天才能用。"""
        cash=1.;pos={};due=[];late={};n=end-start+1;nav=np.ones(n);used=np.zeros(n);inC=np.zeros(n);T=[];we=week_end(p.dates);worth=lambda q,x:q['a']*(x/q['e']*.999/1.001-.006)
        for d in range(start,end+1):
            free=cash;eq=nav[d-start-1] if d>start else 1.
            for key,i,amt,t in sorted(due,key=lambda x:x[0][0]!='C'):   # C1 先成交
                if key in pos:continue
                if not p.can[i,d]:
                    if key[0]=='C' and d-t<5:late[key]=(i,amt,t)   # 鎖漲停順延，最多等 5 日
                    continue
                if key[0]=='S' and sum(q['b'] for q in pos.values())+eq/slots>eq*1.0001:continue
                m=amt if key[0]=='C' else eq/slots
                if m>free*1.0001:continue
                free-=m;cash-=m;pos[key]=dict(i=i,t=t,u=d,e=float(p.o[i,d]),a=m,b=m,g=c1[0] if key[0]=='C' else s1[0],S=c1[1] if key[0]=='C' else s1[1])
            due=[(k,*v) for k,v in late.items()];late={}
            for key,q in list(pos.items()):
                i=q['i'];j=d-q['u'];g=q['g'];live=np.isfinite(p.c[i,d]);px=None
                if live:
                    o,h=float(p.o[i,d]),float(p.h[i,d]);goal=q['e']*(1+g[j])
                    if q.get('sell'):px,why=o,'停損'
                    elif h>=goal*(1-EPS):px,why=(max(goal,o) if j and g[j]<g[j-1] else goal),'停利'
                if px is None and j>=len(g)-1:px,why=float(p.last[i,d]),'期滿'
                if px is None and q['S'] and live and we[d] and float(p.c[i,d])<=q['e']*(1-q['S'])*(1+EPS):q['sell']=True
                if px is not None:cash+=worth(q,px);T.append(dict(策略=key[0],i=i,t=q['t'],u=q['u'],x=d,r=COST(px/q['e']),days=j+1,why=why));del pos[key]
            v=[(k[0],worth(q,float(p.last[q['i'],d]))) for k,q in pos.items()];nav[d-start]=cash+sum(x for _,x in v);used[d-start]=1-cash/nav[d-start];inC[d-start]=sum(x for k,x in v if k=='C')/nav[d-start]
            if d<end:
                if extra and d in extra:m=min(cash,cap*nav[d-start])/len(extra[d]);due+=[(('C',int(i)),int(i),m,d) for i in extra[d]]
                if d in use:room=slots-sum(k[0]=='S' for k in pos);due+=[(('S',int(i)),int(i),0.,d) for i in use[d] if ('S',int(i)) not in pos][:room]
        O=pd.DataFrame([dict(策略=k[0],i=q['i'],t=q['t'],u=q['u'],r=COST(float(p.last[q['i'],end])/q['e'])) for k,q in pos.items()]);return nav,pd.DataFrame(T),O,used,inC
    def c1_orders(p):
        """已公布的 C1 名單，換成面板的位置。"""
        a=pd.read_csv(OUT/'c1_gone_trades.csv',encoding='utf-8-sig',dtype={'stock_id':str});b=pd.read_csv(OUT/'c1_trades_30.csv',encoding='utf-8-sig',dtype={'stock_id':str});b=b[b.signal.astype(str).str[:4]=='2009'];x=pd.concat([a[['signal','stock_id']],b[['signal','stock_id']]]);x['stock_id']=x.stock_id.str.replace(r'\.0$','',regex=True);at={c:k for k,c in enumerate(p.codes.astype(str))};out={}
        for day,g in x.groupby('signal'):
            t=int(np.searchsorted(p.dates,day))
            if t<p.n and p.dates[t]==day:out[t]=[at[c] for c in g.stock_id if c in at];miss=[c for c in g.stock_id if c not in at];print(p.tag,'C1',day,'可對應',len(out[t]),'/ 20','略過',miss)
        return out
    if what=='both':
        p=pool(MIX[1]);tag=p.tag;rank=ranking(p,'2010-12' if tag=='new' else '2000-12','2099' if tag=='new' else '2011');use={t:(v[:50] if p.buy[t] else []) for t,v in rank.items()};X=c1_orders(p);rows=[];keep={}
        for t in sorted(rank)[:12:3]:
            a=simulate(p,use,t,p.n-1,0,0,.40,SPEED['中'],960,slots=20,weekly='week');b=together(p,use,t,p.n-1);print(tag,p.dates[t],'S1 單獨，新舊模擬器淨值最大差',float(np.abs(a[0]-b[0]).max()),'交易數',len(a[1]),len(b[1]))
            for nm,u,x,c in (('S1',use,None,.30),('C1，漲 30% 賣',{},X,.30),('S1＋C1，漲 30% 賣',use,X,.30),('S1＋C1，漲 50% 賣',use,X,.50)):
                nav,T,O,us,ic=together(p,u,t,p.n-1,x,c1=(np.full(720,c),0),cap=1. if nm[:2]=='C1' else .6);y=(pd.Timestamp(p.dates[-1])-pd.Timestamp(p.dates[t])).days/365.25;r,q=quality(nav,y);w=T[T.策略=='C'] if len(T) else T;s=T[T.策略=='S'] if len(T) else T;rows.append(dict(期間='2001–2013' if tag=='old' else '2011–2026',做法=nm,起始=p.dates[t][:7],年化=r,最大回撤=q,平均投入=us.mean()*100,C1占比=ic.mean()*100,S1筆數=len(s),S1勝率=(s.r>0).mean()*100 if len(s) else np.nan,C1筆數=len(w),C1勝率=(w.r>0).mean()*100 if len(w) else np.nan,全部每筆=T.r.mean()*100))
                if t==min(rank):keep[nm]=pd.DataFrame(dict(nav=nav,used=us),index=p.dates[t:p.n])
        pd.DataFrame(rows).to_pickle(cache/f'book_mix_both_{tag}.pkl');pd.to_pickle(keep,cache/f'book_mix_curves_{tag}.pkl');print(tag,round(time.time()-t0),'秒')
    if what=='bothshow':t=pd.concat([pd.read_pickle(cache/f'book_mix_both_{k}.pkl') for k in ('old','new')]);t.to_csv(OUT/'s1_c1.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=t.groupby(['期間','做法'],sort=False)[['年化','最大回撤','平均投入','C1占比','S1筆數','S1勝率','C1筆數','C1勝率','全部每筆']].mean();g['年化÷回撤']=g.年化/g.最大回撤.abs();print(g.round(2).to_string());print(t.pivot_table(index=['期間','做法'],columns='起始',values='年化').round(1).to_string())
    if what=='mix':
        # S1＋C1 與大盤的固定比例，每日再平衡。大盤 2011 年起為 0050 含息，2001–2013 為加權指數不含息
        rows=[]
        for tag in ('old','new'):
            K=pd.read_pickle(cache/f'book_mix_curves_{tag}.pkl');a=K['S1＋C1，漲 30% 賣'].nav;d=a.index.to_numpy(str);mk=market_returns(tag,d);r=a.pct_change().fillna(0).to_numpy();y=(pd.Timestamp(d[-1])-pd.Timestamp(d[0])).days/365.25;yr=pd.Series(d).str[:4].to_numpy()
            for w in (1.,.7,.5,.3,0.):v=np.cumprod(1+w*r+(1-w)*mk);q,m=quality(v,y);z=pd.Series(v).groupby(yr).last();g=(z/z.shift(1).fillna(1)-1)*100;rows.append(dict(期間='2001–2013' if tag=='old' else '2011–2026',S1加C1=f'{w*100:.0f}%',大盤=f'{(1-w)*100:.0f}%',年化=q,最大回撤=m,最差年度=g.min(),虧損年數=int((g<0).sum()),年數=len(g)))
            print(tag,d[0],d[-1],'日報酬相關',round(np.corrcoef(r,mk)[0,1],2))
        t=pd.DataFrame(rows);t.to_csv(OUT/'s1_mix.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(1).to_string(index=False))
        for tag in ('old','new'):
            K=pd.read_pickle(cache/f'book_mix_curves_{tag}.pkl');a=K['S1＋C1，漲 30% 賣'].nav;yr=pd.Series(a.index).str[:4].to_numpy();z=pd.Series(a.to_numpy()).groupby(yr).last();mk=pd.Series(np.cumprod(1+market_returns(tag,a.index.to_numpy(str)))).groupby(yr).last();print(tag,'逐年報酬 S1＋C1／大盤',{k:(round((z[k]/z.shift(1).fillna(1)[k]-1)*100),round((mk[k]/mk.shift(1).fillna(1)[k]-1)*100)) for k in z.index})
