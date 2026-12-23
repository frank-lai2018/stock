"""The unchanged main strategy on years it has never seen: 2011-2015 from the database, 2006-2010 from Yahoo and the exchange.

Entry signals and exits reuse the published functions. Industry strength, the trust cost line, slot selection and the
account are written again here and must first reproduce the published 2016-2026 trades.

Usage: python goal_main_oos.py check | db | overlap | yahoo
"""
import sys,json,warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
from collections import deque
import numpy as np,pandas as pd
import signals as sg
from signals import compute,lag
from b_engine import dynamic,FIXED
from factor_data import TECH
from goal_steps import wide,crash_state
from pathlib import Path
root=Path(__file__).resolve().parent;cache=root/'cache';OUT=root/'goal80';FIXED['grid']=(80,12,120);POOL=TECH|{'金融保險業','生技醫療業'};DRAWS=500
def trust_line(close,vwap,net,ratio,window=240,least=1000.):
    """Average cost of the estimated trust position, first in first out, in adjusted prices. One stock, one value per session."""
    out=np.full(len(close),np.nan);lots=deque();k=-1
    for j in np.flatnonzero(np.isfinite(close)):
        k+=1
        for d in [d for d in ratio if d==j]:
            for a in lots:a[1]*=ratio[d]
        while lots and lots[0][0]<=k-window:lots.popleft()
        q=net[j]
        if np.isfinite(q) and np.isfinite(vwap[j]) and vwap[j]>0:
            if q>0:lots.append([k,float(q),float(vwap[j])])
            elif q<0:
                q=-q
                while q>1e-9 and lots:
                    a=lots[0];x=min(q,a[1]);a[1]-=x;q-=x
                    if a[1]<=1e-6:lots.popleft()
        s=sum(a[1] for a in lots)
        if s>=least:out[j]=sum(a[1]*a[2] for a in lots)/s
    return out
def candidates(p):
    """Every signal of the published entry rule. p: bars (stock, 7, session), index, industry, trust, ratio."""
    bars,m,ind=p['bars'],p['index'],np.asarray(p['industry']);rows=[];sg.panic=np.zeros(len(m),bool)   # only an unused rule needs it
    for i in range(0,len(bars),80):
        s,avg,vol,_=compute(bars[i:i+80]);r,t=np.nonzero(s['TREND']);rows.append(pd.DataFrame(dict(i=i+r,t=t,amount=avg[r,t],atr=vol[r,t])))
    d=pd.concat(rows,ignore_index=True);ma=lambda n:pd.Series(m).rolling(n).mean().to_numpy();good=(m>ma(60))&(ma(20)>lag(ma(20),5));d=d[good[d.t]&(d.atr<=.035)&np.isin(ind[d.i],list(POOL))]
    price=bars[:,3]*bars[:,6];r20=pd.DataFrame(price/lag(price,20)-1);g=r20.groupby(ind);med=g.median().where(g.count()>=5);rank=med.rank(pct=True);k=med.index.get_indexer(ind[d.i]);d=d[(med.to_numpy()[k,d.t]>0)&(rank.to_numpy()[k,d.t]>=.70)].copy()
    o,h,l,c,v,a,f=(bars[:,q] for q in range(7));raw=a/np.where(v>0,v,np.nan);typical=(h+l+c)/3;vwap=np.where((raw>=l-.01)&(raw<=h+.01),raw,typical)*f if p.get('vwap',True) else typical*f;line=np.full(len(d),np.nan)
    for i,w in d.groupby('i').indices.items():line[w]=trust_line(price[i],vwap[i],p['trust'][i],p['ratio'].get(i,{}))[d.t.to_numpy()[w]]
    d['line']=line;d['price']=price[d.i,d.t];d['pass']=d.price>d.line;return d.sort_values(['t','amount','i'],ascending=[True,False,True]).reset_index(drop=True)
def outcome(p,d):d=d[d.t<p['bars'].shape[2]-1].reset_index(drop=True);z=dynamic(d.i.to_numpy(),d.t.to_numpy(),p['bars'].shape[2],'grid',{},src=p['bars']);return d.join(z.drop(columns='id'))
def choose(order,d,cap=2,slots=10):
    """At most two buys a day and ten positions, one per stock. A cancelled order still uses the day's slot."""
    i,t,z,ok=(d[c].tolist() for c in ('i','t','exit','ok'));busy={};held=[];keep=[];last=-1
    for k in order:
        if t[k]!=last:last=t[k];used=0;held=[e for e in held if e>last];room=slots-len(held)
        if last<busy.get(i[k],0) or used>=room or used>=cap:continue
        used+=1
        if ok[k]:keep.append(k);busy[i[k]]=z[k];held.append(z[k])
    return keep
def pnl(p,x):
    out=[]
    for i,b,z,r,ok in x[['i','entry','exit','ret','ok']].itertuples(index=False,name=None):
        if not ok:out.append(None);continue
        w=p['bars'][i,3,b:z+1]*p['bars'][i,6,b:z+1];ref=p['bars'][i,0,b]*p['bars'][i,6,b];m=pd.Series(w).ffill().fillna(ref).to_numpy()*.999/(ref*1.001)-1.006;m[-1]=r;out.append(np.diff(m,prepend=0.))
    return out
def grow(keep,b,z,step,ret,w,start,end):
    """Account with w of the previous close's equity per buy, limited to cash."""
    flow=np.zeros(end);gain=real=0.;seen=0;held=[]
    for k in keep:
        gain+=flow[seen:b[k]].sum();seen=b[k];real+=sum(a*r for e,a,r in held if e<b[k]);held=[h for h in held if h[0]>=b[k]];a=min(w*(1+gain),max(1+real-sum(h[1] for h in held),0.));flow[b[k]:z[k]+1]+=a*step[k];held.append((z[k],a,ret[k]))
    return 1+np.cumsum(flow[start:])
def report(p,d,a,b,tag):
    """Signals from session a to b (exclusive). The ranked replay, then random same-day picks."""
    days=p['dates'];x=d[(d.t>=a)&(d.t<b)&d['pass']].reset_index(drop=True);step=pnl(p,x);B,Z,R=x.entry.tolist(),x.exit.tolist(),x.ret.tolist();end=int(x.exit[x.ok].max())+1;yrs=(pd.Timestamp(days[end-1])-pd.Timestamp(days[a])).days/365.25;run=lambda o:choose(o,x);keep=run(range(len(x)));r=x.ret.to_numpy()[keep];line=lambda v:f'{len(v)} 筆 勝率 {(v>0).mean()*100:.1f}% 均值 {v.mean()*100:+.2f}% 獲利均 {v[v>0].mean()*100:+.1f}% 虧損均 {v[v<=0].mean()*100:+.1f}%'
    print(f'\n{tag}　訊號 {days[a]}～{days[b-1]}　合格訊號 {len(x)}');print('照成交額排序',line(r),x.reason[keep].value_counts().to_dict(),'平均天數',round((x.exit-x.entry+1)[keep].mean(),1));print('全部訊號都買',line(x.ret[x.ok].to_numpy()))
    mock=[]
    for s in range(1,DRAWS+1):o=np.lexsort((np.random.default_rng(9000+s).random(len(x)),x.t)).tolist();k=run(o);v=x.ret.to_numpy()[k];n4=grow(k,B,Z,step,R,.04,a,end);mock.append(dict(n=len(k),win=(v>0).mean()*100,mean=v.mean()*100,cagr=(n4[-1]**(1/yrs)-1)*100,mdd=(n4/np.maximum.accumulate(n4)-1).min()*100))
    q=pd.DataFrame(mock);print('隨機挑股 500 次',{c:tuple(np.percentile(q[c],[2.5,50,97.5]).round(1).tolist()) for c in q},'雙門檻比例',round(((q.win>=60)&(q['mean']>=10)).mean()*100,1));out=[]
    for w in (.04,.10):nav=grow(keep,B,Z,step,R,w,a,end);i=p['index'][a:end]/p['index'][a];out.append(dict(每檔=f'{w*100:.0f}%',年化=(nav[-1]**(1/yrs)-1)*100,最大回撤=(nav/np.maximum.accumulate(nav)-1).min()*100,指數年化=(i[-1]**(1/yrs)-1)*100,指數回撤=(i/np.maximum.accumulate(i)-1).min()*100))
    print(pd.DataFrame(out).round(1).to_string(index=False));z=pd.DataFrame(out);row={'期間':tag[:9],'筆數':len(r),'勝率':(r>0).mean()*100,'均值':r.mean()*100,'隨機勝率':q.win.median(),'隨機均值':q['mean'].median(),'隨機勝率低':q.win.quantile(.025),'隨機勝率高':q.win.quantile(.975),'雙門檻':((q.win>=60)&(q['mean']>=10)).mean()*100,'全部訊號':int(x.ok.sum()),'全部勝率':(x.ret[x.ok]>0).mean()*100,'全部均值':x.ret[x.ok].mean()*100,'年化4':z.年化[0],'回撤4':z.最大回撤[0],'年化10':z.年化[1],'回撤10':z.最大回撤[1],'指數年化':z.指數年化[0],'指數回撤':z.指數回撤[0],'平均天數':(x.exit-x.entry+1)[keep].mean()};f=OUT/'main_oos.csv';old=pd.read_csv(f) if f.exists() else pd.DataFrame(columns=['期間']);pd.concat([old[old.期間!=row['期間']],pd.DataFrame([row])]).sort_values('期間').to_csv(f,index=False,encoding='utf-8-sig',float_format='%.4f');g=x.loc[keep].assign(y=[str(days[t])[:4] for t in x.t[keep]]).groupby('y').ret.agg(['size',lambda v:(v>0).mean()*100,lambda v:v.mean()*100]).round(1);g.columns=['筆數','勝率','均值'];g['全部訊號筆數']=x[x.ok].assign(y=[str(days[t])[:4] for t in x.t[x.ok]]).groupby('y').size();g['全部訊號勝率']=(x[x.ok].assign(y=[str(days[t])[:4] for t in x.t[x.ok]]).groupby('y').ret.agg(lambda v:(v>0).mean()*100)).round(1);g['全部訊號均值']=(x[x.ok].assign(y=[str(days[t])[:4] for t in x.t[x.ok]]).groupby('y').ret.mean()*100).round(1);print(g.T.to_string());g.to_csv(OUT/f'main_years_{tag[:4]}.csv',encoding='utf-8-sig',float_format='%.4f');return x,keep
def official():
    """The snapshot behind the published 220 trades."""
    from signals import bars,codes,dates,m
    ind=pd.read_csv(cache/'members.csv').set_index('stock_id').industry.reindex(codes).fillna('').to_numpy();at={d:k for k,d in enumerate(dates)};row={int(c):k for k,c in enumerate(codes)};net=np.full((len(codes),len(dates)),np.nan)
    for c in pd.read_csv(cache/'flows.csv',usecols=['stock_id','trade_date','trust_net'],chunksize=400000):
        k=c.trade_date.map(at);ok=k.notna()&c.stock_id.isin(row);net[c.stock_id[ok].map(row).to_numpy(),k[ok].astype(int).to_numpy()]=c.trust_net[ok].to_numpy()
    ratio={}
    for s,d,r in pd.read_csv(cache/'ratios.csv')[['stock_id','action_date','share_ratio']].itertuples(index=False):
        if d in at and s in row:q=ratio.setdefault(row[s],{});q[at[d]]=q.get(at[d],1)*r
    return dict(bars=bars,index=m,dates=dates,industry=ind,trust=net,ratio=ratio,codes=codes)
def exchange(net,ids,days):
    """Listed companies before 2012-05-02 come from the exchange. The database only has over-the-counter ones then."""
    row={int(k):j for j,k in enumerate(ids)};at={str(d):k for k,d in enumerate(days)};seen=np.zeros(len(days),bool)
    for f in sorted((cache/'twse_trust').glob('*.json')):
        t=json.loads(f.read_text());k=at.get(f.stem)
        if k is None or not t or f.stem>='2012-05-02':continue
        seen[k]=True;day={}
        for c,v in t:
            if c.isdigit() and int(c) in row:day[int(c)]=day.get(int(c),0.)+float(v)
        for c,v in day.items():net[row[c],k]=v
    return seen
def pivot(q,cols,ids,days):
    r=np.searchsorted(ids,q.stock_id.to_numpy());k=pd.Index(days).get_indexer(q.d);ok=k>=0;out=[]
    for c in cols:v=np.full((len(ids),len(days)),np.nan);v[r[ok],k[ok]]=q[c].to_numpy(float)[ok];out.append(v)
    return out
def database(first='2010-01-01',last='2016-07-31'):
    """Prices, trust flow and share changes straight from the database, cached locally."""
    f=cache/'oos_db.npz'
    if not f.exists():
        from goal_snapshot import pull
        w="from {t} p join stock s using(stock_id) where s.security_type='stock' and s.market in ('上市','上櫃') and p.stock_id ~ '^[0-9]{{4}}$' and p.{d} between '"+first+"' and '"+last+"'"
        q=pull("select p.stock_id::int stock_id,p.trade_date::text d,p.open::float8 o,p.high::float8 h,p.low::float8 l,p.close::float8 c,p.volume::float8 v,p.amount::float8 a,p.adj_factor::float8 f "+w.format(t='price_daily',d='trade_date')+" order by 1,2");n=q.groupby('d').size();days=np.array(sorted(n[n>=300].index));ids=np.array(sorted(q.stock_id.unique()));q.loc[~(q.c>0),['o','h','l','c']]=np.nan
        bars=np.stack(pivot(q,list('ohlcvaf'),ids,days),axis=1);z=pull("select p.stock_id::int stock_id,p.trade_date::text d,p.trust_net::float8 n "+w.format(t='inst_trades',d='trade_date'));z=z[z.stock_id.isin(ids)];net=pivot(z,['n'],ids,days)[0]
        e=pull("select p.stock_id::int stock_id,p.action_date::text d,p.share_ratio::float8 r "+w.format(t='corp_action',d='action_date')+" and p.share_ratio>0 and p.share_ratio<>1");m=pull("select stock_id::int stock_id,industry from stock where security_type='stock' and stock_id ~ '^[0-9]{4}$'").drop_duplicates('stock_id').set_index('stock_id').industry.reindex(ids).fillna('').to_numpy(str);np.savez(f,bars=bars,net=net,days=days.astype(str),ids=ids,ind=m,er=e[['stock_id','r']].to_numpy(float),ed=e.d.to_numpy(str))
    z=np.load(f);days,ids=z['days'],z['ids'];at={d:k for k,d in enumerate(days)};row={int(c):k for k,c in enumerate(ids)};ratio={}
    for (c,r),d in zip(z['er'],z['ed']):
        if d in at and int(c) in row:q=ratio.setdefault(row[int(c)],{});q[at[d]]=q.get(at[d],1)*r
    i=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;net=z['net'];seen=exchange(net,ids,days);return dict(bars=z['bars'],index=i.reindex(days).ffill().to_numpy(),dates=days,industry=z['ind'],trust=net,ratio=ratio,codes=ids,seen=seen|(days>='2012-05-02'))
def yahoo():
    """Yahoo prices of surviving listed companies with exchange trust flow to April 2012 and database flow afterwards.

    Prices are already adjusted, so they are scaled by 1000 with factor 1/1000: ticks and the 10-dollar floor then have no
    effect. The daily average price is the mean of high, low and close. Gaps of up to three sessions are filled flat."""
    import goal_h1_bear as y
    from goal_snapshot import pull
    names,A,_,_,_=y.build();days=np.array(y.cal);K=1000.;c=pd.DataFrame(A['close'].T).ffill(limit=3).to_numpy(float).T;g=lambda k:np.where(np.isfinite(A[k]),A[k],c)*K;bars=np.stack([g('open'),g('high'),g('low'),c*K,np.nan_to_num(A['value'])/np.where(c>0,c,np.nan),np.nan_to_num(A['value']),np.full(c.shape,1/K)],axis=1).astype(float);row={int(k):j for j,k in enumerate(names)};at={d:k for k,d in enumerate(days)};net=np.zeros(c.shape)
    ids=','.join(f"'{int(k)}'" for k in names);z=pull(f"select stock_id::int s,trade_date::text d,trust_net::float8 n from inst_trades where trade_date between '2010-01-01' and '2013-12-31' and stock_id in ({ids})");k=z.d.map(at);ok=k.notna()&z.n.notna();net[z.s[ok].map(row).to_numpy(),k[ok].astype(int).to_numpy()]=z.n[ok].to_numpy();seen=exchange(net,names,days)|(days>='2012-05-02')
    ratio={}
    for s_,d,r in pull(f"select stock_id::int s,action_date::text d,share_ratio::float8 r from corp_action where stock_id in ({ids}) and action_date between '2004-01-01' and '2013-12-31' and share_ratio>0 and share_ratio<>1").itertuples(index=False):
        if d in at:q=ratio.setdefault(row[s_],{});q[at[d]]=q.get(at[d],1)*r
    ind=pull("select stock_id::int stock_id,industry from stock where security_type='stock' and stock_id ~ '^[0-9]{4}$'").drop_duplicates('stock_id').set_index('stock_id').industry.reindex(names).fillna('').to_numpy(str);return dict(bars=bars,index=np.asarray(y.idx,float),dates=days,industry=ind,trust=net,ratio=ratio,codes=names,vwap=False,seen=seen)
def save(p,x,keep,name):
    t=x.loc[keep];d=p['dates'];pd.DataFrame(dict(stock_id=p['codes'][t.i],signal_date=d[t.t],entry_date=d[t.entry],exit_date=d[t.exit],reason=t.reason,net_pct=t.ret*100)).to_csv(OUT/name,index=False,encoding='utf-8-sig',float_format='%.4f')
if __name__=='__main__':
    wide();what=sys.argv[1]
    if what=='check':
        import gi_grid as gg
        p=official();d=outcome(p,candidates(p));days=p['dates'];a,b=np.searchsorted(days,['2016','2027']);b=b-122;w=d[(d.t>=a)&(d.t<b)&d['pass']];pub=gg.signals();pub=pub[(pub.t>=a)&(pub.t<b)&pub.expanded];k1=set(zip(w.i,w.t));k2=set(zip(pub.i,pub.t));print('訊號 本程式',len(k1),'官方',len(k2),'只在本程式',len(k1-k2),'只在官方',len(k2-k1))
        x,keep=report(p,d,a,b,'2016–2026 重現');q=next(gg.select(v,2,10) for ph,po,v,_,_ in gg.split(gg.replay(gg.signals(),80,12)) if (ph,po)==('continuous','expanded'));t=x.loc[keep];print('官方',len(q),'筆',round((q.ret>0).mean()*100,2),round(q.ret.mean()*100,2),'相同交易',len(set(zip(q.i,q.t))&set(zip(t.i,t.t))),'報酬最大差',np.abs(q.sort_values(['t','i']).ret.to_numpy()-t.sort_values(['t','i']).ret.to_numpy()).max() if len(q)==len(t) else '筆數不同')
    if what=='db':
        p=database();w=(p['dates']>='2010')&(p['dates']<'2012-05-02');print('2010 至 2012-04 有上市投信資料的交易日',int((w&p['seen']).sum()),'/',int(w.sum()));print('股票',len(p['codes']),'交易日',len(p['dates']),p['dates'][0],p['dates'][-1],'有投信資料的股票',int(np.isfinite(p['trust']).any(axis=1).sum()));d=outcome(p,candidates(p));days=p['dates'];x,keep=report(p,d,*np.searchsorted(days,['2011','2016']),'2011–2015，沒看過的資料');save(p,x,keep,'main_2011_2015.csv')
        # The two years shared with the published snapshot must agree with it.
        o=official();e=outcome(o,candidates(o));k=lambda q,v:{(int(q['codes'][i]),str(q['dates'][t])) for i,t,g in v[['i','t','pass']].itertuples(index=False,name=None) if g and '2015-07'<=str(q['dates'][t])<'2016-06'};u,v=k(p,d),k(o,e);print('與官方快照重疊的 2015-07 至 2016-05 訊號：本次',len(u),'官方',len(v),'相同',len(u&v))
    if what=='overlap':
        # How good is the Yahoo approximation? Both panels cover 2011-2012.
        p,o=yahoo(),database();d,e=outcome(p,candidates(p)),outcome(o,candidates(o));names=set(map(int,p['codes']));k=lambda q,v:{(int(q['codes'][i]),str(q['dates'][t])):r for i,t,g,r in v[['i','t','pass','ret']].itertuples(index=False,name=None) if g and '2011-01'<=str(q['dates'][t])<'2013' and int(q['codes'][i]) in names};u,v=k(p,d),k(o,e);both=set(u)&set(v);r=np.array([u[x]-v[x] for x in both]);print('2011–2012 同樣股票的訊號：Yahoo',len(u),'資料庫',len(v),'相同',len(both),'相同訊號的報酬差中位數',round(float(np.nanmedian(np.abs(r)))*100,2),'個百分點')
        for nm,w in (('Yahoo',u),('資料庫',v)):z=np.array([x for x in w.values() if np.isfinite(x)]);print(nm,len(z),f'{(z>0).mean()*100:.1f}% {z.mean()*100:+.2f}%')
    if what=='yahoo':
        p=yahoo();days=p['dates'];w=(days>='2005-01-01')&(days<'2011');print('股票',len(p['codes']),'2005–2010 交易日',int(w.sum()),'有投信資料',int((w&p['seen']).sum()));d=outcome(p,candidates(p));x,keep=report(p,d,*np.searchsorted(days,['2006','2011']),'2006–2010，沒看過的資料');save(p,x,keep,'main_2006_2010.csv')
