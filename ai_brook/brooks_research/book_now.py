"""第三十階段：兩個和目前大盤有關的問題。規則見 goal80/protocol.md 的亥之三十。

(1) 長走勢差一點滿 20 個月就結束，之後十個月內能不能買。(2) 大跌已觸發、還沒站上 60 日線時，S1 要不要等。
用法：python book_now.py run 樣本 | near | wait | each　樣本為 台股old、台股new、台股90、美股、日本、英國、歐陸、香港、澳洲、加拿大
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
NOW=sys.argv[1:];sys.argv=['book_unify.py','_']
from book_unify import *
from book_us import crash
from book_far import since
ALL=['台股old','台股new','台股90','美股','日本','英國','歐陸','香港','澳洲','加拿大'];ONE=lambda nm:'台股' if nm[:2]=='台股' else nm
def months(dates,close,least=20):
    """每個月底的狀態：連續幾月在 EMA 之上、距離 20 個月以上長走勢結束幾月、上一段走勢的長度與結束後幾月、大跌是否觸發與是否站上 60 日線。"""
    s=pd.Series(np.asarray(close,float),index=np.asarray(dates,dtype=str));mo=pd.Series(s.index).str[:7].to_numpy();last=np.r_[mo[1:]!=mo[:-1],True];c=s[last];e=c.ewm(span=20,adjust=False,min_periods=20).mean();run=0;gap=g15=g10=999;prev=0;ago=999;R=[]
    for a,b in zip(c,e):
        if np.isfinite(b) and a>b:run+=1;gap=min(gap+1,999);ago=min(ago+1,999);g15=min(g15+1,999);g10=min(g10+1,999)
        else:
            g15=0 if run>=15 else min(g15+1,999);g10=0 if run>=10 else min(g10+1,999)   # 中間夾短暫站回時，仍從長走勢結束起算
            if run:prev,ago=run,0
            else:ago=min(ago+1,999)
            gap=0 if run>=least else min(gap+1,999);run=0
        R.append((run,gap,prev,ago,g15,g10))
    d=pd.DataFrame(R,columns=['run','gap','prev','ago','gap15','gap10'],index=c.index);dd=(1-s/s.rolling(250,min_periods=120).max()).to_numpy();m=s.rolling(60).mean().to_numpy();v=s.to_numpy();on=ok=False;k0=-1;S=[]
    for k in range(len(v)):
        if not on and dd[k]>=.25:on,ok,k0=True,False,k
        elif on and dd[k]<=.05:on=False
        if on and not ok and v[k]>m[k]:ok=True
        S.append((on,on and ok,s.index[k0] if on else ''))
    q=pd.DataFrame(S,columns=['on','ok','crash'],index=s.index);return d.join(q)
def sample_(nm):
    """面板、指數日期與收盤。"""
    if nm=='台股90':
        w=pd.read_csv(cache/'index_1990.csv');p=Panel('n90');p.allow=np.ones(p.n,bool);p.buy=pd.Series(can_buy(w.trade_date.to_numpy(str),w.close),index=w.trade_date.to_numpy(str)).reindex(p.dates).fillna(True).to_numpy(bool);p.lo,p.hi,p.name='1993','2000-06','台股';return p,w.trade_date.to_numpy(str),w.close.to_numpy(float)
    if nm[:2]=='台股':w=pd.read_csv(cache/'index_1997.csv');return pool(nm[2:]),w.trade_date.to_numpy(str),w.close.to_numpy(float)
    if nm=='美股':p=pool('us');return p,p.dates.astype(str),p.index.astype(float)
    p=Panel(f'x{ALL.index(nm)-4}');p.allow=~crash(p.index);p.buy=can_buy(p.dates,p.index);p.lo,p.hi,p.name='1990','2099',nm;return p,p.dates.astype(str),p.index.astype(float)
def deepest(p,i,t,d):
    """賣出前盤中最深的帳面虧損。"""
    v=[]
    for a in range(0,len(i),1500):w=slice(a,a+1500);l=p.paths(i[w],t[w],960)[1];l=np.where(np.isfinite(l),l,9.);v.append(np.minimum.accumulate(l,axis=1)[np.arange(len(l)),d[w]-1]-1)
    return np.concatenate(v)
if __name__=='__main__':
    table();t0=time.time();what=NOW[0]
    if what=='run':
        nm=NOW[1];p,d,v=sample_(nm);i,t=trades(p,960,free=True);r,n,_,_,h=full(p,i,t,SPEED['中'],.40);z=pd.DataFrame(dict(樣本=nm,市場=ONE(nm),date=p.dates[t],r=r,days=n,how=h,low=deepest(p,i,t,n),can=p.buy[t]));q=months(d,v);q.index=q.index.str[:7];z['m']=z.date.str[:7];z=z.join(q,on='m');z.to_pickle(cache/f'book_now_{ALL.index(nm)}.pkl');print(nm,len(z),'月份',z.date.nunique(),'缺狀態',int(z.run.isna().sum()),round(time.time()-t0),'秒');sys.exit()
    z=pd.concat([pd.read_pickle(cache/f'book_now_{k}.pkl') for k in range(len(ALL))],ignore_index=True);z['w']=z.r>0;M=['台股','美股',*ALL[4:]];f=lambda x:f'{x.w.mean()*100:.1f}/{x.r.mean()*100:+.1f}' if len(x) else '—'
    ok=z[z.can&(z.run<20)&(z.gap>=10)].copy()
    if what=='near':
        ok['組']=np.select([ok.gap15<10,ok.gap10<10],['15–19 個月','10–14 個月'],'其他可以買的月份');y=z[(z.gap<10)&(z.run<20)&~z.can].copy();y['組']='20 個月以上';x=pd.concat([ok,y]);x['起算']=np.select([x.組=='15–19 個月',x.組=='10–14 個月',x.組=='20 個月以上'],[x.gap15,x.gap10,x.gap],999);x['結束']=[str(pd.Period(u[:7],'M')-int(k)) if k<900 else '' for u,k in zip(x.date,x.起算)];C=['15–19 個月','10–14 個月','20 個月以上','其他可以買的月份'];rows=[]
        for m in [*M,'合計']:
            y=x if m=='合計' else x[x.市場==m];o=dict(市場=m)
            for c in C:q=y[y.組==c];o[c]=f(q);o[c+' 月份']=len(q.drop_duplicates(['市場','date']))
            rows.append(o)
        t=pd.DataFrame(rows);t.to_csv(OUT/'now_near.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False));a,b=x[x.組==C[0]],x[x.組==C[3]];g=(a.groupby('市場').w.mean()-b.groupby('市場').w.mean()).dropna()*100;print('15–19 個月減其他，各市場',g.round(1).to_dict(),'低 5 點以上',int((g<=-5).sum()),'/',len(g),'｜合計低於 80%',bool(a.w.mean()<.8))
        e=x[x.組.isin(C[:3])].groupby(['組','市場','結束']).agg(長度=('prev','first'),月份=('date','nunique'),勝率=('w',lambda q:q.mean()*100),每筆=('r',lambda q:q.mean()*100),最深中位=('low',lambda q:q.median()*100)).reset_index();e.to_csv(OUT/'now_runs.csv',index=False,encoding='utf-8-sig',float_format='%.1f');print(e[e.組==C[0]].round(1).to_string(index=False));print(e.groupby('組').agg(走勢數=('勝率','size'),走勢平均勝率=('勝率','mean'),走勢平均每筆=('每筆','mean'),低於七成的走勢=('勝率',lambda q:int((q<70).sum()))).round(1).to_string())
    if what=='wait':
        ok['組']=np.where(~ok.on.astype(bool),'沒有大跌',np.where(ok.ok.astype(bool),'大跌，已站上 60 日線','大跌，還沒站上'));C=['沒有大跌','大跌，還沒站上','大跌，已站上 60 日線'];rows=[]
        for m in [*M,'合計']:
            y=ok if m=='合計' else ok[ok.市場==m];o=dict(市場=m)
            for c in C:q=y[y.組==c];o[c]=f(q);o[c+' 月份']=q[['市場','date']].drop_duplicates().shape[0];o[c+' 最深中位']=round(q.low.median()*100,1) if len(q) else np.nan
            rows.append(o)
        t=pd.DataFrame(rows);t.to_csv(OUT/'now_wait.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False));z.to_pickle(cache/'book_now_all.pkl')
        # 以每次大跌為單位：未確認時就買，和站上後第一個允許買的月底才買
        o=[]
        for (m,c),y in ok[ok.on.astype(bool)].groupby(['市場','crash']):
            a=y[~y.ok.astype(bool)];b=y[y.ok.astype(bool)];b=b[b.date==b.date.min()] if len(b) else b;o.append(dict(市場=m,大跌=c,未確認月份=a.date.nunique(),未確認=f(a),未確認最深=a.low.median()*100 if len(a) else np.nan,站上後第一個月底=b.date.min() if len(b) else '',站上後=f(b),站上後最深=b.low.median()*100 if len(b) else np.nan,_a=a.w.mean()*100,_ar=a.r.mean()*100,_b=b.w.mean()*100,_br=b.r.mean()*100))
        o=pd.DataFrame(o);both=o[(o.未確認月份>0)&(o.站上後第一個月底!='')];print(o.drop(columns=['_a','_ar','_b','_br']).round(1).to_string(index=False));o.drop(columns=['_a','_ar','_b','_br']).to_csv(OUT/'now_events.csv',index=False,encoding='utf-8-sig',float_format='%.1f');print('兩種都有的大跌',len(both),'次，事件平均　未確認就買',f'{both._a.mean():.1f}/{both._ar.mean():+.1f}','最深',round(both.未確認最深.mean(),1),'｜等站上',f'{both._b.mean():.1f}/{both._br.mean():+.1f}','最深',round(both.站上後最深.mean(),1),'｜等站上較好的次數，每筆',int((both._br>both._ar).sum()))
    if what=='index':
        # 同一個月、同樣 S1 出場，買當地指數。股票含息，指數除 DAX 外不含息
        z=z[z.can];rows=[];w=pd.read_csv(cache/'index_1997.csv');n9=pd.read_csv(cache/'index_1990.csv');g=SPEED['中'];pc=lambda r:f'{(r>0).mean()*100:.1f}/{r.mean()*100:+.1f}'
        for nm in ALL:
            if nm=='台股90':q=n9[n9.trade_date.isin(np.load(cache/'book_n90.npz')['dates'])];d,v=q.trade_date.to_numpy(str),q.close.to_numpy(float)
            elif nm[:2]=='台股':d,v=w.trade_date.to_numpy(str),w.close.to_numpy(float)
            else:q=np.load(cache/('book_us.npz' if nm=='美股' else f'book_x{ALL.index(nm)-4}.npz'));d,v=q['dates'].astype(str),q['index'].astype(float)
            x=z[z.樣本==nm];we=week_end(d);R=[]
            for day in sorted(set(x.date)):
                k=int(np.searchsorted(d,day,side='right'))-1
                if k+961>len(v):continue
                p=v[k+1:k+961]/v[k];M=tuple(a[None].astype('float32') for a in (p,p,np.r_[1.,p[:-1]],p));R.append((day,play(M,np.ones((1,960),bool),we[None,k+1:k+961],None,(g,g),0,None,S=.40)[0][0]))
            R=pd.DataFrame(R,columns=['date','ix']).set_index('date').ix;m=x.groupby('date').r.agg(['mean',lambda q:(q>0).mean()]);m.columns=['r','w'];m=m.join(R,how='inner');y=x[x.date.isin(m.index)];rows.append(dict(樣本=nm,月份=len(m),S1=pc(y.r),買指數=pc(m.ix),指數較好的月份=round((m.ix>m.r).mean()*100),兩者都賺的月份=round(((m.ix>0)&(m.r>0)).mean()*100),指數賺挑股賠=round(((m.ix>0)&(m.r<=0)).mean()*100),指數賠挑股賺=round(((m.ix<=0)&(m.r>0)).mean()*100),_s=(y.r>0).mean()*100,_i=(m.ix>0).mean()*100,_sr=y.r.mean()*100,_ir=m.ix.mean()*100))
        t=pd.DataFrame(rows);t.to_csv(OUT/'now_index.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.drop(columns=['_s','_i','_sr','_ir']).to_string(index=False));print('十個樣本等權　S1',round(t._s.mean(),1),round(t._sr.mean(),1),'買指數',round(t._i.mean(),1),round(t._ir.mean(),1),'｜指數勝率較高的樣本',int((t._i>t._s).sum()),'每筆較高',int((t._ir>t._sr).sum()))
    if what=='rule':
        # 大盤條件加上「15 至 19 個月的走勢結束後也等 10 個月」前後
        a=ok;b=ok[ok.gap15>=10];f2=lambda x:f'{len(x)} 筆 {x.w.mean()*100:.1f}/{x.r.mean()*100:+.1f}';rows=[]
        for nm,q in [(k,(lambda x,k=k:x[x.樣本==k])) for k in ALL]+[('六個新市場',lambda x:x[x.市場.isin(ALL[4:])]),('台股 2001–2022',lambda x:x[x.樣本.isin(ALL[:2])]),('全部',lambda x:x)]:rows.append(dict(樣本=nm,現行=f2(q(a)),加上後=f2(q(b)),少掉月份=len(q(a).drop_duplicates(['市場','date']))-len(q(b).drop_duplicates(['市場','date']))))
        t=pd.DataFrame(rows);t.to_csv(OUT/'now_rule.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False))
    if what=='account':
        # 同樣的 S1 規則、同樣四個起始月，一邊 20 檔挑股（已算好），一邊全部資金買當地指數，一次一筆
        from book_mix import market_returns,quality
        g=SPEED['中'];rows=[];old=pd.read_csv(OUT/'s1_accounts_world.csv',encoding='utf-8-sig');n9=pd.read_csv(OUT/'nineties_account.csv',encoding='utf-8-sig')
        for nm in ALL:
            if nm=='台股90':q=pd.read_csv(cache/'index_1990.csv');D=np.load(cache/'book_n90.npz')['dates'];q=q[q.trade_date.isin(D)];d,v=q.trade_date.to_numpy(str),q.close.to_numpy(float);w=pd.read_csv(cache/'index_1990.csv');buy=pd.Series(can_buy(w.trade_date.to_numpy(str),w.close),index=w.trade_date).reindex(d).to_numpy(bool)
            elif nm[:2]=='台股':d=np.load(cache/f'book_{nm[2:]}.npz')['dates'];v=np.cumprod(1+market_returns(nm[2:],d));w=pd.read_csv(cache/'index_1997.csv');buy=pd.Series(can_buy(w.trade_date.to_numpy(str),w.close),index=w.trade_date).reindex(d).ffill().fillna(True).to_numpy(bool)
            else:q=np.load(cache/('book_us.npz' if nm=='美股' else f'book_x{ALL.index(nm)-4}.npz'));d,v=q['dates'].astype(str),q['index'].astype(float);buy=can_buy(d,v)
            m=pd.Series(d).str[:7].to_numpy();ends=np.flatnonzero(np.r_[m[1:]!=m[:-1],False]);we=week_end(d);src=n9[n9.期間=='至 2000 年底'] if nm=='台股90' else old[old.樣本==nm]
            for r in src.itertuples():
                a=next(k for k in ends if d[k][:7]==r.起始);z=int(np.flatnonzero(d<'2001')[-1]) if nm=='台股90' else len(d)-1;nav=np.ones(z-a+1);cash=1.;pos=None;T=[]
                for k in range(a,z+1):
                    if pos is not None and k>pos[0]:
                        j=k-pos[0]-1;x=v[k]/v[pos[0]];o=v[k-1]/v[pos[0]];goal=1+g[j];px=None
                        if pos[1]:px=o
                        elif x>=goal*(1-EPS):px=max(goal,o) if j and g[j]<g[j-1] else goal
                        elif j==959:px=x
                        elif we[k] and x<=.6*(1+EPS):pos[1]=True
                        if px is not None:cash*=1+COST(px);T.append(COST(px));pos=None
                        else:nav[k-a]=cash*(1+COST(x))
                    if pos is None:nav[k-a]=cash
                    if pos is None and k in set(ends[(ends>=k)&(ends<=k)]) and buy[k] and k<z:pos=[k,False]
                y=(pd.Timestamp(d[z])-pd.Timestamp(d[a])).days/365.25;q,b=quality(nav,y);s,c=(r.年化,r.最大回撤) if nm=='台股90' else (r.S1年化,r.S1回撤);h,e=r.指數年化,r.指數回撤;rows.append(dict(樣本=nm,起始=r.起始,挑股年化=s,挑股回撤=c,大盤版年化=q,大盤版回撤=b,大盤版筆數=len(T),大盤版勝率=(np.array(T)>0).mean()*100 if T else np.nan,持有年化=h,持有回撤=e))
        t=pd.DataFrame(rows);t.to_csv(OUT/'now_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');x=t.groupby('樣本',sort=False).mean(numeric_only=True);print(x.round(1).to_string());print('十個樣本平均',x.mean().round(1).to_dict());print('挑股回撤較小',int((x.挑股回撤>x.大盤版回撤).sum()),'挑股年化較高',int((x.挑股年化>x.大盤版年化).sum()))
