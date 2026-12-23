"""Is averaging down worth it? The added unit alone, waiting for a dip instead, every stock, each year, and C1.

Usage: python goal_h2_checks.py second|dip|all|year|c1|c1_trades|c1_account|y2000
"""
import sys
from goal_steps import *
from goal_h2_build import load
from goal_highwin import picks
from goal_data import cache,OUT,dates
E3=['固定30','乙','戊'];DIP=[.05,.10,.15,.20];WAIT=[120,240];NX=[.10,.15,.20,.25,.30]
def second(h,l,o,c,g,x):
    """Net return of the added unit alone. It is sold together with the first."""
    r,d,u,_=play(h,l,o,c,g,x);k=np.where((l<=(1-x)*(1+EPS)).any(axis=1),(l<=(1-x)*(1+EPS)).argmax(axis=1),0);p2=np.minimum(o[np.arange(len(c)),k],1-x);w=u==2;px=(r+1.006)*1.001/.999*2/(1+1/p2);return COST(px[w]/p2[w]),d[w]-k[w]-1
def picks_new():z,_=load();return z[picks(z,z.s.to_numpy(),10)][['t','i','date','L']],z
def dip_new(e,u,i,t,x,w,curves):
    """Limit order at the first open less x, live from the next session for w sessions."""
    from goal_lib import P,close
    L=e*(1-x);lo=P['low'][i,u+1:t+w+1];hit=np.flatnonzero(lo<=L*(1+EPS))
    if not len(hit):return None
    k=u+1+hit[0];f=min(L,P['open'][i,k]) if np.isfinite(P['open'][i,k]) else L;s=slice(k+1,k+H+1);c=pd.Series(np.r_[f,close[i,s]]).ffill().to_numpy()[1:]/f;v=lambda q,z:np.where(np.isfinite(P[q][i,s]),P[q][i,s]/f,z)[None];M=(v('high',-np.inf),v('low',np.inf),v('open',c),c[None]);return {n_:tuple(a[0] for a in play(*M,CURVES[n_])[:2]) for n_ in curves}
def show(rows,by):
    q=pd.DataFrame(rows);return q.groupby(by,sort=False).apply(lambda v:pd.Series(dict(n=len(v),勝率=(v.r>0).mean()*100,均值=v.r.mean()*100,虧損平均=v.r[v.r<=0].mean()*100,最差=v.r.min()*100,天數=v.d.mean())),include_groups=False).round(1)
if __name__=='__main__':
    wide();what=sys.argv[1]
    if what=='second':
        rows=[];nb=[];x,_=picks_new();x=x[x.L>=H];y,ends,pick,path,_,_=old_setup()
        S=[(era(np.array([g.date.iloc[0]]))[0],new_paths(g.i.to_numpy(),int(t))) for t,g in x.groupby('t')]+[('01–10',path(t,pick(t))) for t in ends]
        for tag,M in S:
            for nm in E3:
                r,d=second(*M,CURVES[nm],.15);rows.extend(dict(停利=nm,時期=tag,r=a,d=b) for a,b in zip(r,d))
                for v in NX:r,d,_,_=play(*M,CURVES[nm],v);nb.extend(dict(停利=nm,時期=tag,加碼=f'{v*100:.0f}%',r=a,d=b) for a,b in zip(r,d))
        print('跌 15% 加碼的那一份，單獨計算');q=show(rows,['停利','時期']);print(q.to_string());q.to_csv(OUT/'h2_second_unit.csv',encoding='utf-8-sig')
        print('\n鄰近加碼幅度，整筆');q=show(nb,['停利','加碼','時期'])[['勝率','均值']].unstack('時期');print(q.to_string());q.columns=[b+a for a,b in q.columns];q.to_csv(OUT/'h2_add_neighbours.csv',encoding='utf-8-sig')
    if what=='dip':
        rows=[];total={};x,_=picks_new();nd=len(dates);from goal_lib import fill
        for r in x.itertuples():
            e,u=fill(np.array([r.i]),r.t);e,u=float(e[0]),int(u[0])
            for w in WAIT:
                if r.t+w+H>=nd:continue
                tag=era(np.array([r.date]))[0];total[tag,w]=total.get((tag,w),0)+1
                for v in DIP:
                    z=dip_new(e,u,r.i,r.t,v,w,E3)
                    if z:rows.extend(dict(停利=k,掛低=f'{v*100:.0f}%',等待=w,時期=tag,r=a,d=b) for k,(a,b) in z.items())
        q=show(rows,['停利','等待','掛低','時期']).reset_index();q['成交率']=[k.n/total[k.時期,k.等待]*100 for k in q.itertuples()];q.to_csv(OUT/'h2_wait_for_dip.csv',index=False,encoding='utf-8-sig',float_format='%.4f');print('先不買，掛低價等');print(q[q.停利=='乙'].round(1).to_string(index=False))
    if what=='all':
        _,z=picks_new();z=z[z.L>=H];ts=[(int(t),g.i.to_numpy()) for t,g in z.groupby('t')][::3];rows=[]
        for t,i in ts:
            M=new_paths(i,t);tag=era(np.array([dates[t]]))[0]
            for nm in E3[:2]:r0=play(*M,CURVES[nm])[0];r1,_,u,_=play(*M,CURVES[nm],.15);rows.append(dict(停利=nm,時期=tag,n=len(i),原勝=(r0>0).sum(),加勝=(r1>0).sum(),原和=r0.sum(),加和=r1.sum(),加權和=(r1*u).sum(),份=u.sum(),加碼=(u==2).sum()))
        g=pd.DataFrame(rows).groupby(['停利','時期']).sum();print('全部合格股票，每三個月取一個月底');print(pd.DataFrame(dict(n=g.n,原勝率=g.原勝/g.n*100,加碼後勝率=g.加勝/g.n*100,原均值=g.原和/g.n*100,加碼後均值=g.加和/g.n*100,資金加權=g.加權和/g.份*100,加碼比例=g.加碼/g.n*100)).round(1).to_string())
    if what=='year':
        # H1 against the chosen rule, entry year by entry year, then resampling whole years.
        rows=[];x,_=picks_new();x=x[x.L>=H]
        def work(M,day):
            r0,d0,_,_=play(*M,CURVES['固定30']);one,d3,_,_=play(*M,CURVES['乙']);a,d1,u,_=play(*M,CURVES['乙'],.15);b,d2,v,_=play(*M,CURVES['戊'],.15);rows.append(pd.DataFrame(dict(date=day,原=r0,單乙=one,乙=a,戊=b,原天=d0,單乙天=d3,乙天=d1,戊天=d2,乙份=u,戊份=v)))
        for t,g in x.groupby('t'):work(new_paths(g.i.to_numpy(),int(t)),g.date.iloc[0])
        q1=pd.concat(rows);rows.clear();y,ends,pick,path,_,_=old_setup()
        for t in ends:work(path(t,pick(t)),y.cal[t])
        q0=pd.concat(rows);q1['src']='new';q0['src']='old';q=pd.concat([q0,q1],ignore_index=True);q['y']=np.where((q.src=='new')&(q.date<'2011'),'2011',q.date.str[:4]);q.to_pickle(cache/'h2_years.pkl')
        g=q.groupby('y');T=pd.DataFrame({f'{k}勝率':g[k].agg(lambda v:(v>0).mean()*100) for k in ('原','乙','戊')}|{f'{k}均值':g[k].mean()*100 for k in ('原','乙','戊')});print(T.round(0).astype(int).T.to_string());T.to_csv(OUT/'h2_by_year.csv',encoding='utf-8-sig',float_format='%.4f')
        up=lambda k:(int((T[k+'勝率']>T['原勝率']+.01).sum()),int((T[k+'勝率']<T['原勝率']-.01).sum()));print('進場年度',len(T),'乙＋加碼勝率較高/較低',up('乙'),'戊＋加碼',up('戊'))
        rng=np.random.default_rng(7)
        for src,z in (('2001–2010',q[q.src=='old']),('2011–2023',q[q.src=='new']),('全部',q)):
            ys=sorted(z.y.unique());S={k:z[z.y==k] for k in ys};n_=np.array([len(S[k]) for k in ys]);agg={k:(np.array([(S[a][k]>0).sum() for a in ys]),np.array([S[a][k].sum() for a in ys])) for k in ('原','單乙','乙','戊')};pick=rng.integers(0,len(ys),(5000,len(ys)));N_=n_[pick].sum(1)
            for k in ('單乙','乙','戊'):
                dw=(agg[k][0][pick].sum(1)-agg['原'][0][pick].sum(1))/N_*100;dm=(agg[k][1][pick].sum(1)-agg['原'][1][pick].sum(1))/N_*100;w=agg[k][0][pick].sum(1)/N_*100;u=z[k+'份'] if k!='單乙' else 1
                print(src,k,f"n={len(z)} 勝率 {(z[k]>0).mean()*100:.1f}%（年度重抽95% {np.percentile(w,2.5):.1f}～{np.percentile(w,97.5):.1f}） 均值 {z[k].mean()*100:+.1f}% 虧損平均 {z[k][z[k]<=0].mean()*100:.1f}% 天數 {z[k+'天'].mean():.0f} 資金加權 {((z[k]*u).sum()/(u.sum() if k!='單乙' else len(z)))*100:+.1f}% 加碼 {((u==2).mean()*100 if k!='單乙' else 0):.0f}% | 對原H1 勝率差 {(z[k]>0).mean()*100-(z['原']>0).mean()*100:+.1f}（{np.percentile(dw,2.5):+.1f}～{np.percentile(dw,97.5):+.1f}） 均值差 {(z[k].mean()-z['原'].mean())*100:+.1f}（{np.percentile(dm,2.5):+.1f}～{np.percentile(dm,97.5):+.1f}）")
            print(src,'原',f"勝率 {(z['原']>0).mean()*100:.1f}% 均值 {z['原'].mean()*100:+.1f}% 虧損平均 {z['原'][z['原']<=0].mean()*100:.1f}% 天數 {z['原天'].mean():.0f}")
    if what=='c1':
        import goal_final as gf
        gf.g8.ex=gf.pull("select stock_id::int stock_id,action_date::text action_date,prev_close/ref_price f from corp_action where kind='div' and action_date between '2008-07-01' and '2010-01-04' and stock_id ~ '^[1-9][0-9]{3}$' and prev_close>0 and ref_price>0")
        rows=[]
        for day,M,top,days in gf.sources('confirm'):
            days=np.asarray(days).astype(int);s=days<=H;m=tuple(v[:,s] for v in M);days=days[s]
            for pool,g in (('20檔',top),('全部',np.arange(len(M[3])))):
                h,l,o,c=(v[g] for v in m);idle=(h==l)&(h==c)&(o==c)&(c==np.c_[np.full(len(c),np.nan),c[:,:-1]]);h=np.where(idle,-np.inf,h);l=np.where(idle,np.inf,l)
                for nm in ('固定30','甲','乙','戊'):
                    k=CURVES[nm][days-1];r,j,_,_=play(h,l,o,c,k);a,j2,u,_=play(h,l,o,c,k,.15)
                    for tag,v,d,w in (('不加碼',r,j,np.ones(len(r))),('跌15%加碼',a,j2,u)):rows.append(dict(day=day,pool=pool,停利=nm,加碼=tag,n=len(v),勝率=(v>0).mean()*100,均值=v.mean()*100,虧損和=v[v<=0].sum()*100,虧損數=(v<=0).sum(),最差=v.min()*100,天數=days[d-1].mean(),加權=(v*w).sum()/w.sum()*100,加碼比例=(w==2).mean()*100))
        z=pd.DataFrame(rows);z.to_csv(OUT/'c1_h2_exits.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
        for pool in ('20檔','全部'):print('\nC1',pool,z[z.pool==pool].day.nunique(),'次');g=z[z.pool==pool].groupby(['停利','加碼'],sort=False);print(pd.DataFrame(dict(勝率=g.勝率.mean(),均值=g.均值.mean(),虧損平均=g.虧損和.sum()/g.虧損數.sum(),最差=g.最差.min(),最低勝率=g.勝率.min(),天數=g.天數.mean(),資金加權=g.加權.mean(),加碼比例=g.加碼比例.mean())).round(1).to_string())
        print(z[z.pool=='20檔'].assign(v=lambda a:a.勝率.round(0).astype(int).astype(str)+'/'+a.均值.round(0).astype(int).astype(str)).pivot_table(index='day',columns=['停利','加碼'],values='v',aggfunc='first').to_string())
    if what=='c1_trades':
        # Every C1 trade under the H2 exits, with the entries since 2012 replayed from SQL.
        import goal_final as gf
        import goal_c1 as c1
        from goal_h2_report import replay
        c1.CAP=H;c1.K=('limit',.3,0);tr,src=c1.ledger();full=c1.CAL;pos={d:k for k,d in enumerate(dates)};out=[]
        for tag,nm in (('H2','乙'),('高報酬版','戊')):
            for day,M,top,days in src:
                days=np.asarray(days).astype(int);s=days<=H;h,l,o,c=(v[top][:,s] for v in M);days=days[s];idle=(h==l)&(h==c)&(o==c)&(c==np.c_[np.full(len(c),np.nan),c[:,:-1]]);r,d,u,won=play(np.where(idle,-np.inf,h),np.where(idle,np.inf,l),o,c,CURVES[nm][days-1],.15);e=tr[tr.signal==day].reset_index(drop=True);assert len(e)==len(r)
                for k in range(len(r)):sess=int(days[d[k]-1]);out.append(dict(rule=tag,signal=day,stock_id=e.stock_id[k],name=e.name[k] if not callable(e.name) else e['name'][k],entry_date=e.entry_date[k],exit_date=full[full.index(day)+sess],status='達標' if won[k] else '期滿' if sess>=H-5 else '未平倉',sessions=sess,units=int(u[k]),net_pct=r[k]*100))
        q=pd.DataFrame(out);bad=0;m=0;gone=0
        for v in q[q.signal>'2010'].itertuples():
            p=gf.pull(f"select trade_date::text d,(open*adj_factor)::float8 o,(high*adj_factor)::float8 h,(low*adj_factor)::float8 l,(close*adj_factor)::float8 c from price_daily where stock_id='{v.stock_id}' and trade_date>='{v.entry_date}' and close>0 order by 1 limit {H}");t=pos[v.signal]
            if p.d[0]!=v.entry_date:gone+=1
            book={pos[a]:(b,c_,d_,e_) for a,b,c_,d_,e_ in p.itertuples(index=False) if a in pos and pos[a]<=t+H};ratio,_,_=replay(book,CURVES['乙' if v.rule=='H2' else '戊'],.15,min(book),t);m+=1
            if abs((ratio*.999/1.001-1.006)*100-v.net_pct)>.02:bad+=1;print('不符',v.rule,v.signal,v.stock_id,v.name,round(v.net_pct,2),round((ratio*.999/1.001-1.006)*100,2))
        q.to_csv(OUT/'c1_h2_trades.csv',index=False,encoding='utf-8-sig',float_format='%.4f');print('C1 SQL 逐筆重算',m,'筆，不符',bad,'，順延進場',gone);g=q.groupby(['rule','signal']).net_pct.agg(勝率=lambda v:(v>0).mean()*100,均值='mean',最差='min');print(g.unstack(0).round(1).to_string());print(q.groupby('rule').agg(n=('net_pct','size'),勝率=('net_pct',lambda v:(v>0).mean()*100),均值=('net_pct','mean'),天數=('sessions','mean'),加碼=('units',lambda v:(v==2).mean()*100)).round(1).to_string());print(q.groupby(['rule','status']).size().to_string())
    if what=='y2000':
        # The dot-com bust. Prices start on 2000-01-04, so the high uses 100 to 250 sessions instead of a full year.
        y,ends,pick,path,A,C=old_setup();v=np.isfinite(A['close']);r=np.full_like(C,np.nan);r[:,1:]=C[:,1:]/C[:,:-1]-1;m=pd.Series(y.cal).str[:7];months=[k for k in m.index[m.ne(m.shift(-1))] if 100<=k<250];rows=[];base=[]
        for t in months:
            w=slice(0,t+1);amt=np.nanmean(np.nan_to_num(A['value'][:,t-19:t+1]),axis=1);good=(v[:,w].mean(axis=1)>=.98)&(amt>=2e7)&((np.abs(r[:,t-59:t+1])>.105).sum(axis=1)<1)&np.isfinite(A['open'][:,t+1]);i=np.flatnonzero(good);depth=1-C[i,t]/np.nanmax(C[i][:,w],axis=1);vol=np.nanstd(r[i,t-59:t+1],axis=1);s=pd.Series(-depth).rank(pct=True)+pd.Series(-vol).rank(pct=True);g=i[np.argsort(-s.to_numpy(),kind='stable')[:10]]
            for tag,k in (('H1 選股',g),('全部合格股票',i)):
                M=path(t,k);l=np.where(np.isfinite(M[1]),M[1],M[3])
                for nm,(cv,x) in {'原 H1':('固定30',0.),'H2':('乙',.15),'高報酬版':('戊',.15)}.items():
                    q,d,u,_=play(*M,CURVES[cv],x);low=np.nanmin(np.where(np.arange(l.shape[1])[None]<d[:,None],l,np.nan),axis=1);rows.append(pd.DataFrame(dict(池=tag,規則=nm,月底=y.cal[t],r=q,d=d,u=u,low=low,停=bool(paused([y.cal[t]])[0]))))
        q=pd.concat(rows);f=lambda w:pd.Series(dict(n=len(w),勝率=(w.r>0).mean()*100,均值=w.r.mean()*100,虧損平均=w.r[w.r<=0].mean()*100,最差=w.r.min()*100,天數=w.d.mean(),加碼比例=(w.u==2).mean()*100,曾跌逾30=(w.low<=.7).mean()*100));t=q.groupby(['池','規則'],sort=False).apply(f,include_groups=False);print('2000 年 6 至 12 月底進場，僅存活公司');print(t.round(1).to_string());t.to_csv(OUT/'h2_2000.csv',encoding='utf-8-sig',float_format='%.4f');print('大跌未確認的月底',sorted(q[q.停].月底.unique()));print(q[(q.池=='H1 選股')].groupby(['停','規則'],sort=False).r.agg(n='size',勝率=lambda v:(v>0).mean()*100,均值=lambda v:v.mean()*100).round(1).to_string());print(q[(q.池=='H1 選股')].groupby(['規則','月底'],sort=False).r.agg(勝率=lambda v:(v>0).mean()*100,均值=lambda v:v.mean()*100).round(0).unstack(0).to_string());i=y.idx;print('指數 2000-06-30',round(i[y.cal.index('2000-06-30')]),'最低',round(np.nanmin(i[months[0]:months[0]+720])))
    if what=='c1_account':
        # Main strategy plus C1 on at most 60% of equity since 2016. With averaging down each stock starts at half its budget.
        from goal_c1 import legs_main,account,triggers,index,ma60,chosen,factors,CASES,matrix
        from goal_h2_sim import yearly,deepest,span
        n=len(dates);start=int(np.searchsorted(dates,'2016-01-04'));S=[u for u in (next((u for u in range(t,n-1) if index[u]>ma60[u]),None) for t in triggers(.25) if t>=start) if u];main=legs_main();w=span(dates[start],dates[-1]);o=[]
        def legs(nm,x,cap=.6):
            out=[];busy=[]
            for t in S:
                i=chosen(factors(t),CASES['大型低淨值比']);L=min(H,n-1-t);M=new_paths(i,t,L);r,d,u,_=play(*M,CURVES[nm],x);h,l,op,c=M;W=max(0,cap-sum(v for e,v in busy if e>t))/len(r)
                for k in range(len(r)):
                    one=W/2 if x else W;m=COST(c[k,:d[k]]);a=np.full(d[k],one)
                    if u[k]==2:
                        j=int((l[k]<=(1-x)*(1+EPS)).argmax());p2=min(op[k,j],1-x);avg=2/(1+1/p2);m[j:]=COST(c[k,j:d[k]]/avg);a[j:]=W
                    m[-1]=r[k];out.append((t+1,np.diff(np.nan_to_num(m)*a,prepend=0.),1.));busy.append((t+1+d[k],W))
            return out
        for nm,x,tag in ((None,0,'只用主策略'),('固定30',0.,'主策略＋C1 漲30%賣'),('乙',.15,'主策略＋C1 用 H2 出場'),('戊',.15,'主策略＋C1 用高報酬版')):
            nav,h=account(main+(legs(nm,x) if nm else []),start);o.append(dict(做法=tag,期末=nav[-1]*1e6,年化=yearly(nav,w),最大回撤=deepest(nav)))
        q=pd.DataFrame(o);print([str(dates[t]) for t in S]);print(q.round(1).to_string(index=False));q.to_csv(OUT/'c1_h2_account.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
