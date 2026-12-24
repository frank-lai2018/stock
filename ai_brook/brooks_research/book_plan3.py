"""第六十一階段：台灣投資人每月照做一次的完整帳戶。規則見 goal80/protocol.md 的亥之六十一。

用法：python book_plan3.py save | run | log
save 把 G1 台股版每個月底的走勢存檔，2015 年起用實際 ETF，之前用換算新台幣的指數
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
P3=sys.argv[1:];sys.argv=['book_g1tw.py','_']
from book_g1tw import *
from book_lib import COST
net=lambda q:q*.999/1.001-.006;GOAL3=np.repeat([.30,.25,.20,.20,.15,.15,.15,.15],120)
def calendar():a=pd.read_csv(cache/'index_1990.csv').trade_date;b=pd.read_csv(cache/'index_1997.csv');x=pd.read_csv(cache/'index_1990.csv').set_index('trade_date').close;y=b.set_index('trade_date').close;s=pd.concat([x[x.index<'2000'],y[y.index>='2000']]);return s[~s.index.duplicated()].sort_index()
class Basket:
    """一籃：買進日起每天的收盤與開盤倍數。"""
    def __init__(s,kind,dates,c,o,names=''):s.kind,s.d,s.c,s.o,s.names=kind,np.asarray(dates).astype(str),np.asarray(c,float),np.asarray(o,float),names
    def close(s,day):k=int(np.searchsorted(s.d,day,side='right'))-1;return float(s.c[k]) if k>=0 else 1.   # 買進當天國外休市時還沒有價格變動
    def open(s,day):k=int(np.searchsorted(s.d,day));return float(s.o[k]) if k<len(s.d) and s.d[k]==day else s.close(day)
def sources():
    """每個月可以買的籃子：S1、C1、G1 台股版。鍵為月份。"""
    from book_crate import load_
    S1={};C1={};N={}
    for nm,lo,hi in (('台股90','1993','2000-12'),('台股old','2000-12','2010-12'),('台股new','2010-12','2099')):
        z=load_(nm);D=np.asarray(z['dates']).astype(str)
        for r in z['m'].itertuples():
            m=r.date[:7]
            if lo<=m<hi:B,O=z['K'][r.t];N[m]=r.good;S1[m]=Basket('S1',D[r.t+1:r.t+1+len(B)],B,O)
    a=pd.read_csv(cache/'index_1990.csv').trade_date;D=calendar().index.to_numpy(str)
    for k in range(7):
        for e in pd.read_pickle(cache/f'book_c1_paths_{k}.pkl'):
            if e['市場']=='台股':t=int(np.searchsorted(D,e['日'],side='right'));C1[e['日'][:7]]=Basket('C1',D[t:t+len(e['B'])],e['B'],e['O'])
    return S1,N,C1,pd.read_pickle(cache/'book_plan3_g1.pkl')
def run3(cal,S1,good,C1,G1,start,end,plan):
    """plan：甲 只做 S1、乙 一次一籃三種輪流、丙 S1 七成加其他三成、丁 只做 G1。回傳 日期、淨值、買賣明細。"""
    days=[d for d in cal if start<=d[:7]<=end];ends={d for d,e in zip(days,days[1:]+['9999']) if d[:7]!=e[:7]};cash=1.;H={};nav=[];log=[];todo=None;share={'甲':{'主':1.},'乙':{'主':1.},'丙':{'主':.7,'輔':.3},'丁':{'主':1.}}[plan]
    for d in days:
        if todo:
            for k in todo[0]:b,a,day0=H.pop(k);x=b.open(d);cash+=a*net(x);log.append(dict(策略=b.kind,買進=day0,賣出=d,天數=int(np.searchsorted(b.d,d))+1,報酬=COST(x)*100,名單=b.names))
            for k,b in todo[1]:
                w=cash+sum(a*net(q.close(d)) for q,a,_ in H.values());a=min(share[k]*w,cash)
                if a>1e-6 and abs((pd.Timestamp(b.d[0])-pd.Timestamp(d)).days)<=10:cash-=a;H[k]=(b,a,d)
            todo=None
        v=cash+sum(a*net(b.close(d)) for b,a,_ in H.values());nav.append(v)
        if d in ends:
            m=d[:7];sell=[]
            for k,(b,a,day0) in H.items():
                j=int(np.searchsorted(b.d,d,side='right'))-1
                if j>=0 and (b.close(d)>=(1+GOAL3[min(j,959)])*(1-1e-7) or j>=959):sell.append(k)
            buy=[];ok=m in S1 and good.get(m,False);busy=set(H)-set(sell)
            if plan in '甲' and '主' not in busy and ok:buy=[('主',S1[m])]
            if plan=='乙' and '主' not in busy:b=S1[m] if ok else C1.get(m) or G1.get(m);buy=[('主',b)] if b is not None else []
            if plan=='丁' and '主' not in busy and m in G1:buy=[('主',G1[m])]
            if plan=='丙':
                if '主' not in busy and ok:buy.append(('主',S1[m]))
                if '輔' not in busy:
                    b=C1.get(m) or G1.get(m)
                    if b is not None:buy.append(('輔',b))
            todo=(sell,buy)
    for k,(b,a,day0) in H.items():log.append(dict(策略=b.kind,買進=day0,賣出='持有中',天數=int(np.searchsorted(b.d,days[-1],side='right')),報酬=COST(b.close(days[-1]))*100,名單=b.names))
    return days,np.array(nav),pd.DataFrame(log)
if __name__=='__main__':
    table()
    if P3[0]=='save':
        from goal_h2_etf import etf
        G={};cal,nm,X=panel9();S=states(cal,X);mo=pd.Series(cal).str[:7].to_numpy()
        for t in np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]):
            if '1992-12'<=mo[t]<'2015-01':
                c,_=pick9(X,S,t,mo[t])
                if c:B=(X[c,t+1:t+963]/X[c,t][:,None]).mean(0);G[mo[t]]=Basket('G1',cal[t+1:t+1+len(B)],B,B,' '.join(nm[q] for q in c))
        D=pd.read_csv(cache/'index_1997.csv').trade_date.to_numpy(str);D=D[D>='2010'];nm=list(LISTED);C=np.full((9,len(D)),np.nan);O=C.copy()
        for q,k in enumerate(nm):
            for code in LISTED[k]:
                e=etf(code).drop_duplicates('d').set_index('d');c=e.c.reindex(D).to_numpy(float);o=e.o.reindex(D).to_numpy(float)
                if code!=LISTED[k][0]:j=np.isfinite(C[q])&np.isfinite(c);f=C[q][j][0]/c[j][0];c,o=c*f,o*f
                w=~np.isfinite(C[q]);C[q][w]=c[w];O[q][w]=o[w]
        L=pd.DataFrame(C.T).ffill().to_numpy().T;S=states(D,L);mo=pd.Series(D).str[:7].to_numpy()
        for t in np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]):
            if mo[t]>='2015-01':
                c,_=pick9(L,S,t,mo[t])
                if c:o=np.where(np.isfinite(O[c,t+1:]),O[c,t+1:],L[c,t+1:]);e=np.where(np.isfinite(O[c,t+1]),O[c,t+1],L[c,t])[:,None];G[mo[t]]=Basket('G1',D[t+1:t+963],(L[c,t+1:]/e).mean(0)[:962],(o/e).mean(0)[:962],' '.join(nm[q] for q in c))
        import __main__;pd.to_pickle({k:(b.kind,b.d,b.c,b.o,b.names) for k,b in G.items()},cache/'book_plan3_g1.pkl');print('G1 月份',len(G),min(G),max(G))
    if P3[0] in ('run','log'):
        ix=calendar();cal=ix.index.tolist();S1,good,C1,g=sources();G1={k:Basket(*v) for k,v in g.items()};PER=[('1993–2000','1993-01','2000-12'),('2001–2013','2000-12','2013-12'),('2011–2026','2010-12','2026-12'),('2001–2026','2000-12','2026-12')];N={'甲':'甲 只做 S1 籃','乙':'乙 S1、C1、G1 輪流，一次一籃','丙':'丙 S1 七成，C1 與 G1 三成','丁':'丁 只做 G1 台股版'};R=[];shift=lambda m,k:(pd.Period(m,'M')+k).strftime('%Y-%m')
        for lab,a,b in PER:
            for k in (0,3,6,9):
                s=shift(a,k)
                for p in N:d,nav,log=run3(cal,S1,good,C1,G1,s,b,p);y=(pd.Timestamp(d[-1])-pd.Timestamp(d[0])).days/365.25;done=log[log.賣出!='持有中'] if len(log) else log;R.append(dict(期間=lab,做法=N[p],起始=s,**dict(zip(('年化','回撤'),quality(nav,y))),筆數=len(done),獲利=W_(done.報酬) if len(done) else np.nan,每筆=done.報酬.mean() if len(done) else np.nan))
                v=ix[(ix.index.str[:7]>=s)&(ix.index.str[:7]<=b)];y=(pd.Timestamp(v.index[-1])-pd.Timestamp(v.index[0])).days/365.25;R.append(dict(期間=lab,做法='一直持有加權指數',起始=s,**dict(zip(('年化','回撤'),quality((v/v.iloc[0]).to_numpy(),y)))))
                if a>='2010':
                    from goal_h2_etf import etf
                    e=etf('0050');e=e[(e.d.str[:7]>=s)&(e.d.str[:7]<=b)];R.append(dict(期間=lab,做法='一直持有 0050，含息',起始=s,**dict(zip(('年化','回撤'),quality((e.c/e.c.iloc[0]).to_numpy(float),y)))))
        t=pd.DataFrame(R);t.to_csv(OUT/'plan3.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=t.groupby(['期間','做法'],sort=False)[['年化','回撤','筆數','獲利','每筆']].mean();g['比']=g.年化/g.回撤.abs();print(g.round(2).to_string());A=g.xs(N['甲'],level='做法')
        for p in '乙丙':x=g.xs(N[p],level='做法');d=(x-A).loc[['2001–2013','2011–2026']];print(N[p],'年化差',d.年化.round(2).to_dict(),'回撤差',d.回撤.round(2).to_dict(),'通過',bool((d.年化>=0).all() and d.年化.sum()>=1 and (d.回撤>=-2).all()))
        L=[]
        for p in '甲乙丙丁':d,nav,log=run3(cal,S1,good,C1,G1,'2000-12','2026-12',p);L.append(log.assign(做法=N[p]))
        L=pd.concat(L);L.to_csv(OUT/'plan3_log.csv',index=False,encoding='utf-8-sig',float_format='%.1f')
        if P3[0]=='log':print(L.drop(columns='名單').round(1).to_string(index=False))
