"""第十一階段：長走勢結束後，何時才適合再買。

用法：python book_state.py world | stocks | ten | near | account 0/1 | final
"""
import sys,time
from book_robust import *
STATE=['過頭','剛結束','一般偏弱','正常']
def states(dates,close,k=20):
    """每個交易日對應的大盤狀態，只用已完成的月線。均線資料不足時為空字串。"""
    s=pd.Series(np.asarray(close,float),index=dates);m=pd.Series(s.index).str[:7].to_numpy();c=s[np.r_[m[1:]!=m[:-1],False]];e=c.ewm(span=20,adjust=False,min_periods=20).mean();run=0;last=0;o=[]
    for a,b in zip(c,e):
        if not np.isfinite(b):o.append('');continue
        if a>b:run+=1;o.append('過頭' if run>=k else '正常')
        else:last=run or last;run=0;o.append('剛結束' if last>=k else '一般偏弱')
        if run:last=0   # 重新站上均線後，上一段走勢就不再計算
    return pd.Series(o,index=c.index).reindex(s.index).ffill().fillna('')
if __name__=='__main__':
    table();t0=time.time()
    if sys.argv[1]=='world':
        from goal_e1_world import MARKETS,closes
        z=pd.read_csv(OUT/'book_far_world.csv');src={b:closes(a) for a,b in MARKETS.items()};src['台股']=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;z['狀態']=''
        for nm,x in z.groupby('市場'):s=src[nm];z.loc[x.index,'狀態']=states(s.index.to_numpy(str),s).reindex(x.date).to_numpy()
        z=z[z.狀態!=''];f=lambda v:(v.dropna()>0).mean()*100;o=[]
        for nm,x in [*z.groupby('市場',sort=False),('海外合計',z[z.市場!='台股'])]:a=x[x.狀態=='剛結束'];b=x[x.狀態.isin(['一般偏弱','正常'])];o.append(dict(市場=nm,剛結束月數=len(a),次數=int((a.index.to_series().diff()!=1).sum()),B80剛結束=f(a.b80),B80其他=f(b.b80),B80差=f(a.b80)-f(b.b80),E1剛結束=f(a.e1),E1其他=f(b.e1),E1差=f(a.e1)-f(b.e1)))
        t=pd.DataFrame(o);print(t.round(1).to_string(index=False));t.to_csv(OUT/'book_state_world.csv',index=False,encoding='utf-8-sig',float_format='%.2f');w=z[z.市場!='台股'];print('\n海外合計，四種狀態');print(w.groupby('狀態').agg(月份=('b80','size'),B80勝率=('b80',f),B80平均=('b80',lambda v:v.mean()*100),E1勝率=('e1',f),E1平均=('e1',lambda v:v.mean()*100),一年內最深跌=('跌','mean')).reindex(STATE).round(1).to_string())
        x=t[~t.市場.isin(['台股','海外合計'])];print('第一步：較低的指數',int((x.B80差<0).sum()),'/8（B80）',int((x.E1差<0).sum()),'/8（E1）')
    RULES={'甲 現行，避開過頭':lambda q,c:q!='過頭','乙 再避開剛結束':lambda q,c:~np.isin(q,['過頭','剛結束']),'丙 只在正常買':lambda q,c:np.isin(q,['正常','']),'丁 甲再避開大跌未確認':lambda q,c:(q!='過頭')&~c}
    def marked():
        """三個面板的月底名單、大盤狀態與是否處於大跌未確認。"""
        w=pd.read_csv(cache/'index_1997.csv');tw=states(w.trade_date.to_numpy(str),w.close)
        for p in panels():p.state=(states(p.dates,p.index) if p.name=='美股' else tw.reindex(p.dates).fillna('')).to_numpy(str);yield p
    if sys.argv[1]=='stocks':
        rows=[]
        for p in marked():R=calm_at(p,month_ends(p),10);T=[t for t in R if p.lo<=p.dates[t]<p.hi and t+481<p.n];i=np.concatenate([R[t] for t in T]);t=np.repeat(T,[len(R[k]) for k in T]);g=p.entry(i,t,480);i,t=i[g],t[g];x=b80(p,i,t);x['e']=label(p,t);x['市場']=p.name;x['date']=p.dates[t];x['q']=p.state[t];x['c']=~p.allow[np.minimum(t+1,p.n-1)];rows.append(x)
        z=pd.concat(rows,ignore_index=True);z.to_pickle(cache/'book_state.pkl');z['段']=np.where(z.市場=='台股',np.where(z.date<'2011','台 01–10','台 11–24'),np.where(z.date<'2005','美 85–04','美 05–24'));print('各狀態的勝率／每筆平均／月份數');print(z.groupby(['q','段']).apply(lambda v:f'{(v.r>0).mean()*100:.0f}/{v.r.mean()*100:+.1f}/{v.date.nunique()}',include_groups=False).unstack().reindex(STATE).to_string());o=[]
        for nm,f in RULES.items():
            y=z[f(z.q.to_numpy(str),z.c.to_numpy())];r=dict(規則=nm)
            for b in ('台 01–10','台 11–24','美 85–04','美 05–24'):v=y[y.段==b];r[b]=f'{(v.r>0).mean()*100:.1f}/{v.r.mean()*100:+.1f}';r['保留 '+b]=round(v.date.nunique()/z[z.段==b].date.nunique()*100)
            for m in ('台股','美股'):v=y[y.市場==m];r[m]=f'{(v.r>0).mean()*100:.1f}/{v.r.mean()*100:+.1f}';r[m+'筆數']=len(v)
            for a,b in (('台股','2008'),('美股','2008'),('美股','2019')):v=y[(y.市場==a)&(y.date.str[:4]==b)];r[a+b]=f'{(v.r>0).mean()*100:.0f}({len(v)})' if len(v) else '—'
            o.append(r)
        t=pd.DataFrame(o);print(t.to_string(index=False));t.to_csv(OUT/'book_state_rule.csv',index=False,encoding='utf-8-sig');y=z[RULES['乙 再避開剛結束'](z.q.to_numpy(str),z.c.to_numpy())];z['規則']='甲';print('\n乙規則，十段時期');E=['2001–10','2011–15','2016–19','2020 起','2023–24','美 85–94','美 95–02','美 03–09','美 10–16','美 17–24'];print('  '.join(f'{e} {(y[y.e==e].r>0).mean()*100:.1f}/{y[y.e==e].r.mean()*100:+.1f}({(y.e==e).sum()})' for e in E));q=z[z.q=='剛結束'];print('\n剛結束的進場年份');print(q.groupby(['市場',q.date.str[:4]]).r.agg(筆數='size',勝率=lambda v:round((v>0).mean()*100)).T.to_string())
    if sys.argv[1]=='ten':
        from goal_e1_world import MARKETS,closes
        z=pd.read_csv(OUT/'book_far_world.csv');src={b:closes(a) for a,b in MARKETS.items()};src['台股']=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;z['g']=np.nan
        for nm,x in z.groupby('市場'):s=src[nm];z.loc[x.index,'g']=since(s.index.to_numpy(str),s).reindex(x.date).to_numpy()
        f=lambda v:(v.dropna()>0).mean()*100;z=z[z.run<20];o=[dict(市場=nm,月份=int((x.g<10).sum()),B80十個月內=f(x[x.g<10].b80),B80其他=f(x[x.g>=10].b80),E1十個月內=f(x[x.g<10].e1),E1其他=f(x[x.g>=10].e1)) for nm,x in [*z.groupby('市場',sort=False),('海外合計',z[z.市場!='台股'])]];print(pd.DataFrame(o).round(1).to_string(index=False));w=z[z.市場!='台股'];print('海外依結束後月數的 B80 勝率',w.groupby(pd.cut(w.g,[-1,2,5,9,14,19,29,998,999],labels=['0–2','3–5','6–9','10–14','15–19','20–29','30+','沒有']),observed=False).b80.agg(勝率=f,月份='size').round(0).T.to_string())
        z=pd.read_pickle(cache/'book_state.pkl');tw=pd.read_csv(cache/'index_1997.csv');p=Panel('us');G={'台股':since(tw.trade_date.to_numpy(str),tw.close),'美股':since(p.dates,p.index)};z['g']=999.
        for m,x in z.groupby('市場'):z.loc[x.index,'g']=G[m].reindex(x.date).to_numpy()
        z['段']=np.where(z.市場=='台股',np.where(z.date<'2011','台 01–10','台 11–24'),np.where(z.date<'2005','美 85–04','美 05–24'));b=z[z.q!='過頭'];o=[]
        for nm,y in (('甲 現行',b),('戊 結束後 10 個月不買',b[b.g>=10])):r=dict(規則=nm,**{k:f'{(v.r>0).mean()*100:.1f}/{v.r.mean()*100:+.1f}' for k,v in y.groupby('段')},**{'保留 '+k:round(v.date.nunique()/b[b.段==k].date.nunique()*100) for k,v in y.groupby('段')},**{m:f'{(v.r>0).mean()*100:.1f}/{v.r.mean()*100:+.1f}' for m,v in y.groupby('市場')});o.append(r)
        print(pd.DataFrame(o).to_string(index=False));q=b[b.g<10];print('被排除的進場年份');print(q.groupby(['市場',q.date.str[:4]]).r.agg(筆數='size',勝率=lambda v:round((v>0).mean()*100)).T.to_string())
    if sys.argv[1]=='account':
        w=pd.read_csv(cache/'index_1997.csv');d=w.trade_date.to_numpy(str);A=pd.Series(~(market(d,w.close)[MEASURE[2]].to_numpy()>=20),index=d);B=pd.Series(can_buy(d,w.close),index=d);rows=[];tg=('new','old')[int(sys.argv[2])];p=Panel(tg);rank=ranking(p,'2010-12' if tg=='new' else '2000-12','2099' if tg=='new' else '2011')
        for nm,c,n in (('甲 現行，20 檔',A,20),('戊 等 10 個月，20 檔',B,20),('戊 等 10 個月，50 檔名單買滿 20 檔',B,20),('戊 每檔 10%，10 檔',B,10)):
            use={t:(v[:50] if c.get(p.dates[t],True) else []) for t,v in rank.items()}
            for t in sorted(rank)[:12:3]:rows.append(dict(期間=tg,做法=nm,起始=p.dates[t][:7],**line(*simulate(p,use,t,p.n-1,.15,2,.30,GOALS['20%'],480,slots=n,weekly='week'),p.dates)))
        t=pd.DataFrame(rows);t.to_pickle(cache/f'book_state_acc_{tg}.pkl');print(t.groupby(['期間','做法'],sort=False)[['年化','最大回撤','已結束','勝率','每筆','虧損平均','最差','平均投入']].mean().round(1).to_string());m=[t for t in rank];print(tg,'可買月份',sum(bool(B.get(p.dates[t],True)) for t in m),'/',len(m),'，甲',sum(bool(A.get(p.dates[t],True)) for t in m))
    if sys.argv[1]=='final':
        # B80 最終版的逐期與逐年結果
        z=pd.read_pickle(cache/'book_state.pkl');tw=pd.read_csv(cache/'index_1997.csv');p=Panel('us');G={'台股':pd.Series(can_buy(tw.trade_date.to_numpy(str),tw.close),index=tw.trade_date),'美股':pd.Series(can_buy(p.dates,p.index),index=p.dates)};z['買']=False
        for m,x in z.groupby('市場'):z.loc[x.index,'買']=G[m].reindex(x.date).to_numpy(bool)
        f=lambda x:dict(筆數=len(x),勝率=(x.r>0).mean()*100,每筆平均=x.r.mean()*100,虧損平均=x.r[x.r<=0].mean()*100,最差=x.r.min()*100,天數=x.days.mean(),加碼比例=(x.units>1).mean()*100,資金加權=(x.r*x.units).sum()/x.units.sum()*100);o=[];y=z[z.買]
        for m,e in [('台股',e) for e in ('2001–10','2011–15','2016–19','2020 起','2023–24','合計')]+[('美股',e) for e in ('美 85–94','美 95–02','美 03–09','美 10–16','美 17–24','合計')]:a=z[(z.市場==m)&((z.e==e)|(e=='合計'))];b=a[a.買];o.append(dict(市場=m,時期=e,不設條件勝率=(a.r>0).mean()*100,不設條件平均=a.r.mean()*100,**f(b),保留月份=b.date.nunique()/a.date.nunique()*100))
        t=pd.DataFrame(o);print(t.round(1).to_string(index=False));t.to_csv(OUT/'b80_final.csv',index=False,encoding='utf-8-sig',float_format='%.2f');q=pd.DataFrame([dict(市場=m,年=k,**f(x)) for (m,k),x in y.groupby(['市場',y.date.str[:4]])]);q.to_csv(OUT/'b80_by_year.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
        for m,v in q.groupby('市場'):print(m,'逐年勝率',' '.join(f'{a[2:]}:{b:.0f}' for a,b in zip(v.年,v.勝率)));print('  低於 80%：',v[v.勝率<80][['年','筆數','勝率','每筆平均']].round(0).values.tolist())
        w=y[y.市場=='台股'];print('台股淨賺 9% 以上的比例',round((w.r>=.09).mean()*100,1))
    if sys.argv[1]=='near':
        # 鄰近設定：走勢 16、20、24 個月，結束後等 0 至 16 個月，看 B80 是否只在 10 個月有效
        z=pd.read_pickle(cache/'book_state.pkl');tw=pd.read_csv(cache/'index_1997.csv');p=Panel('us');z['段']=np.where(z.市場=='台股',np.where(z.date<'2011','台 01–10','台 11–24'),np.where(z.date<'2005','美 85–04','美 05–24'));o=[]
        for k in (16,20,24):
            for w in (0,4,6,8,10,12,14,16):
                G={'台股':pd.Series(can_buy(tw.trade_date.to_numpy(str),tw.close,k,w),index=tw.trade_date),'美股':pd.Series(can_buy(p.dates,p.index,k,w),index=p.dates)};ok=np.zeros(len(z),bool)
                for m in G:q=(z.市場==m).to_numpy();ok[q]=G[m].reindex(z.date[q]).to_numpy(bool)
                y=z[ok];o.append(dict(走勢月數=k,等待月數=w,**{b:f'{(v.r>0).mean()*100:.1f}/{v.r.mean()*100:+.1f}' for b,v in y.groupby('段')},**{m:f'{(v.r>0).mean()*100:.1f}/{v.r.mean()*100:+.1f}' for m,v in y.groupby('市場')},**{m+'保留月份':round(v.date.nunique()/z[z.市場==m].date.nunique()*100) for m,v in y.groupby('市場')}))
        t=pd.DataFrame(o);print(t.to_string(index=False));t.to_csv(OUT/'b80_wait.csv',index=False,encoding='utf-8-sig')
