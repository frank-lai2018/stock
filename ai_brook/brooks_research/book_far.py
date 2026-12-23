"""第十階段：大盤走太遠時，B80 的勝率會不會變差。

用法：python book_far.py run | show
"""
import sys,time
from book_stop import *
MEASURE=['高出五年均價','高出20月均線','連續幾月在均線上','近12個月漲幅','距一年高點回落']
def market(dates,close):
    """每個交易日的五個大盤指標。月線只用已完成的月份。"""
    s=pd.Series(np.asarray(close,float),index=dates);d=pd.DataFrame(index=s.index);d[MEASURE[0]]=(s/s.rolling(1200,min_periods=1000).mean()-1)*100;m=pd.Series(s.index).str[:7].to_numpy();last=np.r_[m[1:]!=m[:-1],False];c=s[last];e=c.ewm(span=20,adjust=False,min_periods=20).mean();run=[];k=0
    for a,b in zip(c,e):k=k+1 if a>b else 0;run.append(k if np.isfinite(b) else np.nan)
    d[MEASURE[1]]=((c/e-1)*100).reindex(s.index).ffill();d[MEASURE[2]]=pd.Series(run,index=c.index).reindex(s.index).ffill();d[MEASURE[3]]=(s/s.shift(245)-1)*100;d[MEASURE[4]]=(1-s/s.rolling(250,min_periods=120).max())*100;return d
def since(dates,close,k=20):
    """距離最近一次長走勢（連續 k 個月以上）結束幾個月。結束當月為 0，沒有則為 999。"""
    s=pd.Series(np.asarray(close,float),index=dates);m=pd.Series(s.index).str[:7].to_numpy();c=s[np.r_[m[1:]!=m[:-1],False]];e=c.ewm(span=20,adjust=False,min_periods=20).mean();run=0;gap=999;o=[]
    for a,b in zip(c,e):
        if np.isfinite(b) and a>b:run+=1;gap=min(gap+1,999)
        else:gap=0 if run>=k else min(gap+1,999);run=0
        o.append(gap)
    return pd.Series(o,index=c.index).reindex(s.index).ffill().fillna(999)
def can_buy(dates,close,k=20,wait=10):
    """B80 的大盤條件：不在連續 k 個月以上的長走勢中，而且距離上次長走勢結束至少 wait 個月。"""
    d=np.asarray(dates,dtype=str);return ~(market(d,close)[MEASURE[2]].to_numpy()>=k)&(since(d,close,k).to_numpy()>=wait)
if __name__=='__main__':
    table();t0=time.time()
    if sys.argv[1]=='run':
        out=[];s=pd.read_csv(cache/'index_1997.csv')
        for what in ('tw','us'):
            for p,i,t,e in groups(what):
                g=p.entry(i,t,480);i,t=i[g],t[g];va=np.lib.stride_tricks.sliding_window_view(np.r_[p.allow,np.ones(480,bool)],480);vw=np.lib.stride_tricks.sliding_window_view(np.r_[week_end(p.dates),np.zeros(480,bool)],480);r=np.concatenate([plan_stop(p.paths(i[k:k+3000],t[k:k+3000],480),va[t[k:k+3000]+1],vw[t[k:k+3000]+1],.15,2,.30,GOALS['20%'],'week')[0] for k in range(0,len(i),3000)]);m=market(s.trade_date.to_numpy(str),s.close) if what=='tw' else market(p.dates,p.index);d=p.dates[t];x=m.reindex(d).reset_index(drop=True);x['r']=r;x['date']=d;x['市場']='台股' if what=='tw' else '美股';out.append(x)
        pd.concat(out,ignore_index=True).to_pickle(cache/'book_far.pkl');print(round(time.time()-t0),'秒')
    if sys.argv[1]=='show':
        z=pd.read_pickle(cache/'book_far.pkl');z['段']=np.where(z.市場=='台股',np.where(z.date<'2011','台 01–10','台 11–24'),np.where(z.date<'2005','美 85–04','美 05–24'));B=['台 01–10','台 11–24','美 85–04','美 05–24'];rows=[]
        for q in MEASURE:
            x=z[z[q].notna()].copy();x['組']=x.groupby('市場')[q].transform(lambda v:pd.qcut(v.rank(method='first'),3,labels=['低','中','高']).astype(str));far='低' if q==MEASURE[4] else '高';cut=x.groupby('市場')[q].quantile(1/3 if far=='低' else 2/3).round(1).to_dict();w=x.groupby(['段','組']).r.agg(lambda v:(v>0).mean()*100).unstack()[['低','中','高']];o={b:(w.loc[b,far]-(x[(x.段==b)&(x.組!=far)].r>0).mean()*100) for b in B};rows.append(dict(指標=q,門檻=str(cut),**{b+' 差':o[b] for b in B},合格=all(v<=-5 for v in o.values())));print(f'\n{q}（走最遠的一組為「{far}」）');print(w.reindex(B).round(1).T.to_string())
        print();print(pd.DataFrame(rows).round(1).to_string(index=False));pd.DataFrame(rows).to_csv(OUT/'book_far.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
    if sys.argv[1]=='rule':
        z=pd.read_pickle(cache/'book_far.pkl');z['段']=np.where(z.市場=='台股',np.where(z.date<'2011','台 01–10','台 11–24'),np.where(z.date<'2005','美 85–04','美 05–24'));B=['台 01–10','台 11–24','美 85–04','美 05–24'];q=MEASURE[2];x=z.copy();x['長度']=pd.cut(x[q],[-1,0,6,12,20,30,48,400],labels=['0','1–6','7–12','13–20','21–30','31–48','49+']);t=x.groupby(['長度','段'],observed=False).r.agg(勝率=lambda v:(v>0).mean()*100,月份=lambda v:len(v)//10).unstack();print('依連續月數分組的勝率與月份數');print(t.round(0).to_string());rows=[]
        # 滾動切點：每個市場只用當月以前的月份，至少 60 個月
        roll_=pd.Series(False,index=x.index)
        for m,v in x.groupby('市場'):
            u=v.drop_duplicates('date').set_index('date')[q];cut=u.expanding(60).quantile(2/3).shift(1);roll_.loc[v.index]=(v[q].to_numpy()>v.date.map(cut).to_numpy())
        for nm,skip in [('不設條件',pd.Series(False,index=x.index))]+[(f'連續 {k} 個月以上不買',x[q]>=k) for k in (12,16,20,24,30)]+[('滾動三分之一切點',roll_)]:
            y=x[~skip];rows.append(dict(規則=nm,**{b:f"{(y[y.段==b].r>0).mean()*100:.1f}/{y[y.段==b].r.mean()*100:+.1f}" for b in B},**{'保留 '+b:round(y[y.段==b].date.nunique()/x[x.段==b].date.nunique()*100) for b in B},台股合計=f"{(y[y.市場=='台股'].r>0).mean()*100:.1f}/{y[y.市場=='台股'].r.mean()*100:+.1f}",美股合計=f"{(y[y.市場=='美股'].r>0).mean()*100:.1f}/{y[y.市場=='美股'].r.mean()*100:+.1f}"))
        t=pd.DataFrame(rows);print(t.to_string(index=False));t.to_csv(OUT/'book_far_rule.csv',index=False,encoding='utf-8-sig')
        y=x[x[q]>=20];print('\n被排除的進場年份與勝率');print(y.groupby(['市場',y.date.str[:4]]).r.agg(筆數='size',勝率=lambda v:round((v>0).mean()*100)).T.to_string())
    if sys.argv[1]=='account':
        s=pd.read_csv(cache/'index_1997.csv');far=market(s.trade_date.to_numpy(str),s.close)[MEASURE[2]];rows=[];P={'B80':(.15,2,.30,'20%',480,'week'),'寬停損':(.20,1,.60,'20%',960,False),'H2':(.15,1,0,'遞減30→10',960,False)};part=int(sys.argv[2])
        for tg,lo,hi in (('new','2010-12','2099'),('old','2000-12','2011')):
            p=Panel(tg);rank=ranking(p,lo,hi);skip={t for t in rank if far.get(p.dates[t],0)>=20};ends=sorted(rank)[:12:3]
            for nm,(R,K,S,g,L,wk) in list(P.items())[part:part+1]:
                for lab,use in (('不設條件',rank),('連續20個月以上不買',{t:([] if t in skip else v) for t,v in rank.items()})):
                    for t in ends:nav,T,O,u=simulate(p,use,t,p.n-1,R,K,S,GOALS[g],L,weekly=wk);rows.append(dict(期間=tg,做法=nm,條件=lab,起始=p.dates[t][:7],**line(nav,T,O,u,p.dates)))
        pd.DataFrame(rows).to_pickle(cache/f'book_far_acc_{part}.pkl');print(part,round(time.time()-t0),'秒')
    if sys.argv[1]=='accshow':
        t=pd.concat([pd.read_pickle(cache/f'book_far_acc_{k}.pkl') for k in range(3)]);t.to_csv(OUT/'book_far_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=t.groupby(['期間','做法','條件'],sort=False)[['年化','最大回撤','已結束','勝率','每筆','虧損平均','最差','平均投入']].mean();print('四個起始月的平均');print(g.round(1).to_string())
    if sys.argv[1]=='now':
        from goal_status import series
        s=series(None);d=market(s.index.to_numpy(str),s);m=pd.Series(s.index).str[:7].to_numpy();c=s[np.r_[m[1:]!=m[:-1],True]];e=c.ewm(span=20,adjust=False,min_periods=20).mean();x=pd.DataFrame(dict(月底=c.index,收盤=c.round(0).to_numpy(),均線=e.round(0).to_numpy()));x['在均線上']=x.收盤>x.均線;k=0;run=[]
        for a in x.在均線上:k=k+1 if a else 0;run.append(k)
        x['連續月數']=run;print(x.tail(24).to_string(index=False));print('最後一列是尚未完成的月份');print('過去達到 20 個月以上的時期：');y=x[x.連續月數>=20];g=(y.連續月數.diff()!=1).cumsum()
        for _,v in y.groupby(g):print('  ',v.月底.iloc[0][:7],'至',v.月底.iloc[-1][:7],'最長',int(v.連續月數.max()),'個月')
    if sys.argv[1]=='world':
        # 8 個海外指數加台股大盤，每個月底買指數一次，依連續月數分組
        from goal_e1_world import MARKETS,closes,blocked
        rows=[]
        for nm,s in [(b,closes(a)) for a,b in MARKETS.items()]+[('台股',pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close)]:
            v=s.to_numpy(float);d=s.index.to_numpy(str);n=len(v);run=market(d,s)[MEASURE[2]].to_numpy();al=np.r_[~blocked(v),np.ones(960,bool)];we=np.r_[week_end(d),np.zeros(960,bool)];m=pd.Series(d).str[:7].to_numpy();T=np.flatnonzero(np.r_[m[1:]!=m[:-1],False]);T=T[(T>=250)&(T+481<n)&np.isfinite(run[T])]
            W=np.stack([v[t+1:t+481]/v[t] for t in T]).astype('float32');O=np.c_[np.ones(len(T),'float32'),W[:,:-1]];A=np.stack([al[t+1:t+481] for t in T]);E=np.stack([we[t+1:t+481] for t in T]);b=plan_stop((W,W,O,W),A,E,.15,2,.30,GOALS['20%'],'week')[0];e=np.full(len(T),np.nan);g=np.flatnonzero(T+961<n);W2=np.stack([v[t+1:t+961]/v[t] for t in T[g]]).astype('float32');x=np.stack([np.where(al[t+1:t+961],.15,0) for t in T[g]]).astype('float32');e[g]=h2_exit((W2,W2,np.c_[np.ones(len(g),'float32'),W2[:,:-1]],W2),x,GOALS['遞減30→10'])[0]
            rows.append(pd.DataFrame(dict(市場=nm,date=d[T],run=run[T],b80=b,e1=e,跌=(W[:,:245].min(axis=1)-1)*100,漲=(W[:,244]-1)*100)))
        z=pd.concat(rows,ignore_index=True);z.to_csv(OUT/'book_far_world.csv',index=False,encoding='utf-8-sig',float_format='%.4f');z['組']=np.where(z.run>=20,'20 個月以上','不到 20 個月');o=[]
        for nm,x in [*z.groupby('市場',sort=False),('海外合計',z[z.市場!='台股'])]:
            a,b=x[x.run<20],x[x.run>=20];f=lambda q,k:(q[k].dropna()>0).mean()*100;o.append(dict(市場=nm,月份=len(x),達20月比例=len(b)/len(x)*100,B80不到20=f(a,'b80'),B80超過20=f(b,'b80'),B80差=f(b,'b80')-f(a,'b80'),E1不到20=f(a,'e1'),E1超過20=f(b,'e1'),E1差=f(b,'e1')-f(a,'e1'),一年內最深跌_不到20=a.跌.mean(),一年內最深跌_超過20=b.跌.mean(),一年漲幅_不到20=a.漲.mean(),一年漲幅_超過20=b.漲.mean()))
        t=pd.DataFrame(o);print(t.round(1).to_string(index=False));t.to_csv(OUT/'book_far_world_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f');w=z[z.市場!='台股'];w=w.assign(長度=pd.cut(w.run,[-1,0,6,12,19,30,48,72,400],labels=['0','1–6','7–12','13–19','20–30','31–48','49–72','73+']),期=np.where(w.date<'1990','1928–1989','1990 起'));print('\n海外合計，依連續月數');print(w.groupby('長度',observed=False).agg(月份=('run','size'),B80勝率=('b80',lambda v:(v>0).mean()*100),B80平均=('b80',lambda v:v.mean()*100),E1勝率=('e1',lambda v:(v.dropna()>0).mean()*100),最深跌=('跌','mean')).round(1).T.to_string());print(w.groupby(['期','組'],sort=False).agg(月份=('run','size'),B80勝率=('b80',lambda v:(v>0).mean()*100),E1勝率=('e1',lambda v:(v.dropna()>0).mean()*100)).round(1).to_string())
    if sys.argv[1]=='final':
        # B80 加上大盤條件後的逐期與逐年結果。沒有資料可判斷的早期月份視為可以買
        z=pd.read_pickle(cache/'book_far.pkl');d=z.date;z['e']=np.where(z.市場=='台股',np.where(d>='2023','2023–24',era(d.to_numpy(str))),np.select([d<'1995',d<'2003',d<'2010',d<'2017'],['1985–94','1995–02','2003–09','2010–16'],'2017–24'));ok=~(z[MEASURE[2]]>=20);f=lambda x:dict(筆數=len(x),勝率=(x.r>0).mean()*100,每筆平均=x.r.mean()*100,虧損平均=x.r[x.r<=0].mean()*100,最差=x.r.min()*100);o=[]
        for (m,e),x in [*z.groupby(['市場','e']),(('台股','合計'),z[z.市場=='台股']),(('美股','合計'),z[z.市場=='美股'])]:y=x[ok[x.index]];o.append(dict(市場=m,時期=e,原勝率=(x.r>0).mean()*100,原平均=x.r.mean()*100,**f(y),保留月份=y.date.nunique()/x.date.nunique()*100))
        t=pd.DataFrame(o);print(t.round(1).to_string(index=False));t.to_csv(OUT/'b80_final.csv',index=False,encoding='utf-8-sig',float_format='%.2f');y=z[ok].assign(年=z.date.str[:4]);y=pd.DataFrame([dict(市場=m,年=k,**f(x)) for (m,k),x in y.groupby(['市場','年'])]);y.to_csv(OUT/'b80_by_year.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
        for m,v in y.groupby('市場'):print(m,'逐年勝率',' '.join(f'{a[2:]}:{b:.0f}' for a,b in zip(v.年,v.勝率)))
