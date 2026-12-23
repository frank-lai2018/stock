"""Protocol sections 5 and 6 for H1: pick on 2011-2016 entries, then read the untouched periods.

Usage: python goal_h2_scan.py steps|third|stop|gate|market|add|now
"""
import sys
from goal_steps import *
from goal_h2_build import load,STOPS
from goal_highwin import picks,SPLIT
from goal_data import cache,OUT
from goal_lib import RULES
USE=['固定30','甲','乙','戊'];ADDS=[.15,.20,.25];TAG={'dev':'11–16','mid':'17–19','late':'20–23'}
def rows(z,masks,curves=CURVES,stops=('無',)):
    full=(z.L>=H).to_numpy();date=z.date.to_numpy();out=[]
    for label,m in masks.items():
        for c in curves:
            for s in stops:
                r=z[f'r|{c}|{s}'].to_numpy(float);d=z[f'd|{c}|{s}'].to_numpy(float);y=z[f'y|{c}|{s}'].to_numpy();o=dict(選股=label,停利=c,停損=s)
                for tag,a,b in SPLIT:
                    w=m&full&(date>=a)&(date<b);o.update({TAG[tag]+k:v for k,v in stats(r[w],d[w]).items()});o[TAG[tag]+'停損%']=(y[w]==-1).mean()*100
                w=m&full;o.update({'全'+k:v for k,v in stats(r[w],d[w]).items()});out.append(o)
    return pd.DataFrame(out)
def cols(q,keys,lead):return q[lead+[a+k for k in keys for a in TAG.values()]].round(1).to_string(index=False)
def early(z):
    y,ends,pick,path,_,_=old_setup();return y,[(t,pick(t),path(t,pick(t))) for t in ends]
if __name__=='__main__':
    wide();what=sys.argv[1];z,R=load();base=z.s.to_numpy();m0=picks(z,base,10)
    if what=='steps':
        q=rows(z,{'H1':m0});print('2011–2023');print(q[['停利']+['全'+k for k in ('n','勝率','均值','虧損平均','最差','天數')]].round(1).to_string(index=False));print(cols(q,('勝率','均值','天數'),['停利']));y,S=early(z);o=[]
        for k,g in CURVES.items():v=[play(*M,g) for _,_,M in S];o.append(dict(停利=k,**stats(np.concatenate([a[0] for a in v]),np.concatenate([a[1] for a in v]).astype(float))))
        print('\n2001–2010，沒參與挑選');print(pd.DataFrame(o).round(1).to_string(index=False));e=pd.DataFrame(o).set_index('停利');q=q.set_index('停利').drop(columns=['選股','停損']);q[['01–10勝率','01–10均值','01–10天數']]=e[['勝率','均值','天數']];q.to_csv(OUT/'h2_steps.csv',encoding='utf-8-sig',float_format='%.4f')
    if what=='third':
        M={'原 H1':m0}|{'＋'+r:picks(z,base+R[r],10) for r in RULES if r not in ('離高點跌幅小','波動低','離高點跌幅大','波動高')};q=rows(z,M);q.to_csv(OUT/'h2_third_factor.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
        for c in USE:
            v=q[q.停利==c].set_index('選股');b=v.loc['原 H1'];w=v.drop('原 H1');print(f'\n{c}：19 個條件中，11–16 勝率高於原 H1 的有',int((w['11–16勝率']>b['11–16勝率']+.01).sum()),'；三段都不低於原 H1 的有',int(((w['11–16勝率']>=b['11–16勝率'])&(w['17–19勝率']>=b['17–19勝率'])&(w['20–23勝率']>=b['20–23勝率'])).sum()));print(cols(q[q.停利==c].sort_values('11–16勝率',ascending=False).head(4),('勝率','均值'),['選股']))
    if what=='stop':
        q=rows(z,{'H1':m0},USE,STOPS);print(cols(q,('勝率','均值','虧損平均','停損%'),['停利','停損']));q.to_csv(OUT/'h2_fundamental_stop.csv',index=False,encoding='utf-8-sig',float_format='%.4f');print(cols(rows(z,{'全部股票':np.ones(len(z),bool)},['固定30'],STOPS),('勝率','均值'),['選股','停損']))
    if what=='gate':
        e=z.eps4.to_numpy()>0;pb=z.pbr.to_numpy()<3;G={'有盈餘':e,'有配息':z['yield'].to_numpy()>0,'盈餘正＋營收增':e&(z.yoy3.to_numpy()>0),'成交額≥5千萬':z.amount.to_numpy()>=5e7,'淨值比<3':pb,'有盈餘＋淨值比<3':e&pb,'非電子':~z.tech.to_numpy(bool),'近250日上漲':z.ret250.to_numpy()>0};o=[]
        for k,g in G.items():
            m=picks(z,np.where(g,base,-9.),10)&g;same=z.t.isin(set(z.t[m])).to_numpy()   # compare the same months only
            for c in USE:
                a=rows(z,{'x':m},[c]).iloc[0];b=rows(z,{'x':m0&same},[c]).iloc[0];o.append(dict(停利=c,門檻=k,**{t+'勝率差':a[t+'勝率']-b[t+'勝率'] for t in TAG.values()},**{t+'均值差':a[t+'均值']-b[t+'均值'] for t in TAG.values()},n=a['11–16n']))
        q=pd.DataFrame(o);print('同樣月份與原 H1 的差距（百分點）');print(q[q.停利.isin(['固定30','乙'])].round(1).to_string(index=False));q.to_csv(OUT/'h2_gates.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    if what=='market':
        s=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;st=pd.DataFrame(dict(above240=s/s.rolling(240).mean()-1,draw=1-s/s.rolling(250).max(),five=s/s.rolling(1220).mean()-1));x=z[m0&(z.L>=H).to_numpy()];x=pd.concat([pd.DataFrame(dict(date=x.date,era=era(x.date.to_numpy()),**{c:x[f'r|{c}|無'] for c in USE}))]);y,S=early(z);x=pd.concat([pd.DataFrame(dict(date=y.cal[t],era='01–10',**{c:play(*M,CURVES[c])[0] for c in USE})) for t,_,M in S]+[x],ignore_index=True);x=x.join(st.reindex(sorted(set(st.index)|set(x.date))).ffill(),on='date')
        W={'全部':x.above240>-9,'240日線上':x.above240>=0,'240日線下':x.above240<0,'回落≥10%':x.draw>=.1,'回落<10%':x.draw<.1,'高於五年均價<20%':x.five<.2,'高於五年均價≥20%':x.five>=.2,'高於五年均價<30%':x.five<.3,'高於五年均價≥30%':x.five>=.3};o=[]
        for c in ('固定30','乙'):
            for k,w in W.items():
                a=dict(停利=c,大盤=k)
                for e_ in ('01–10','11–16','17–19','20–23'):v=x[w&(x.era==e_)][c];a[e_+'月數']=len(v)//10;a[e_+'勝率']=(v>0).mean()*100 if len(v) else np.nan
                o.append(a)
        q=pd.DataFrame(o);print(q.round(1).to_string(index=False));q.to_csv(OUT/'h2_market.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    if what=='add':
        o=[];keep=[];x=z[m0&(z.L>=H).to_numpy()]
        S=[(era(np.array([g.date.iloc[0]]))[0],new_paths(g.i.to_numpy(),int(t))) for t,g in x.groupby('t')];y,E=early(z);S+=[('01–10',M) for _,_,M in E]
        for c in USE:
            for v in (0,*ADDS):
                a=[(e,*play(*M,CURVES[c],v)[:3]) for e,M in S]
                for e_ in ('01–10','11–16','17–19','20–23','11–23'):
                    w=[k for k in a if k[0]==e_ or (e_=='11–23' and k[0]!='01–10')];r,d,u=(np.concatenate([k[j] for k in w]).astype(float) for j in (1,2,3));o.append(dict(停利=c,加碼=f'跌{v*100:.0f}%' if v else '不加碼',時期=e_,**stats(r,d,u)))
        q=pd.DataFrame(o);q.to_csv(OUT/'h2_add.csv',index=False,encoding='utf-8-sig',float_format='%.4f');print(q.round(1).to_string(index=False));b=q[(q.時期=='11–16')&(q.均值>=10)].sort_values('勝率',ascending=False);print('依規則挑選，2011–2016 勝率前四');print(b.head(4).round(2).to_string(index=False))
    if what=='now':
        # The published rule by the state of the index at the month end of the purchase, 2001 to 2022.
        from goal_data import dates
        cal=[str(d) for d in dates];n=len(cal);y,ends,pick,path,_,_=old_setup();x=z[m0];S=[(y.cal[t],path(t,pick(t),LIMIT),y.cal[t+1:t+LIMIT+1]) for t in ends if t+LIMIT<y.n]+[(cal[int(t)],new_paths(g.i.to_numpy(),int(t),LIMIT),cal[int(t)+1:int(t)+LIMIT+1]) for t,g in x.groupby('t') if int(t)+LIMIT<n];st=crash_state();D=np.array(sorted(st));o=[]
        for d,M,days in S:
            a,c=st[D[np.searchsorted(D,d,side='right')-1]];l=np.where(np.isfinite(M[1]),M[1],M[3])
            for nm in FINAL:r,k,u,_=h2(M,days,nm);low=np.nanmin(np.where(np.arange(l.shape[1])[None]<k[:,None],l,np.nan),axis=1);o.append(pd.DataFrame(dict(規則=nm,date=d,era='01–10' if d<'2010-12' else '11–22',狀態='大跌未確認' if a and not c else '大跌已確認' if a else '其他',起點=a or '',r=r,k=k,u=u,low=low)))
        q=pd.concat(o);f=lambda w:pd.Series(dict(月數=w.date.nunique(),n=len(w),勝率=(w.r>0).mean()*100,均值=w.r.mean()*100,最差=w.r.min()*100,天數=w.k.mean(),加碼比例=(w.u==2).mean()*100,**{f'曾跌逾{v}':(w.low<=1-v/100).mean()*100 for v in (15,30,50)}));t=q.groupby(['規則','狀態'],sort=False).apply(f,include_groups=False);print(t.round(1).to_string());t.to_csv(OUT/'h2_crash_state.csv',encoding='utf-8-sig',float_format='%.4f');print(q[(q.狀態=='大跌未確認')&(q.規則=='H2')].groupby('起點').apply(f,include_groups=False).round(1).to_string());print(q[q.規則=='H2'].groupby('era').apply(f,include_groups=False).round(1).to_string());print('最近狀態',D[-1],st[D[-1]])
