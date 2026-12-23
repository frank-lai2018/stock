"""Is averaging down worth it? The added unit alone, waiting for a dip instead, every stock, each year, and C1.

Usage: python goal_h2_checks.py second|dip|all|year|c1|c1_trades|c1_account|y2000|offset 0|5|10|15|show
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
        # The published rule against H1 and the first H2, entry year by entry year, on months with a full holding period.
        NM=['原版 H1','H2 前一版','H2','高報酬版'];rows=[];n=len(dates);x,_=picks_new();cal=[str(d) for d in dates]
        def work(M,days,tag,day):
            S=tuple(v[:,:H] for v in M);R=[play(*S,CURVES['固定30']),play(*S,CURVES['乙'],.15),h2(M,days),h2(M,days,'高報酬版')];rows.append(pd.DataFrame({**dict(date=day,era=tag),**{f'{a}{k}':R[k][j] for k in range(4) for j,a in enumerate('rdu')}}))
        y,ends,pick,path,_,_=old_setup()
        for t in ends:
            if t+LIMIT<y.n:work(path(t,pick(t),LIMIT),y.cal[t+1:t+LIMIT+1],'01–10',y.cal[t])
        for t,g in x.groupby('t'):
            t=int(t)
            if t+LIMIT<n:work(new_paths(g.i.to_numpy(),t,LIMIT),cal[t+1:t+LIMIT+1],era(np.array([cal[t]]))[0],cal[t])
        q=pd.concat(rows,ignore_index=True);q['y']=np.where((q.era!='01–10')&(q.date<'2011'),'2011',q.date.str[:4]);q.to_pickle(cache/'h2_years.pkl')
        def line(v,k):r,d,u=(v[f'{a}{k}'].to_numpy(float) for a in 'rdu');return {**stats(r,d,u),'淨賺≥9%':(r>=.09).mean()*100,'期滿比例':(d>=(LIMIT if k>1 else H)).mean()*100}
        o=[dict(做法=NM[k],時期=e,**line(q if e=='合計' else q[q.era==e],k)) for k in range(4) for e in ('01–10','11–16','17–19','20–23','合計')];t=pd.DataFrame(o);print(t.round(1).to_string(index=False));t.to_csv(OUT/'h2_by_era.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
        g=q.groupby('y');T=pd.DataFrame({f'{NM[k]}勝率':g[f'r{k}'].agg(lambda v:(v>0).mean()*100) for k in range(4)}|{f'{NM[k]}均值':g[f'r{k}'].mean()*100 for k in range(4)});T['筆數']=g.size();print(T.round(0).astype(int).T.to_string());T.to_csv(OUT/'h2_by_year.csv',encoding='utf-8-sig',float_format='%.4f')
        for k in (2,3):w=T[f'{NM[k]}勝率']-T['原版 H1勝率'];print(NM[k],'勝率較高／相同／較低的年度',int((w>.01).sum()),int((w.abs()<=.01).sum()),int((w<-.01).sum()))
        rng=np.random.default_rng(7);Y=sorted(q.y.unique());S={v:q[q.y==v] for v in Y};c=np.array([len(S[v]) for v in Y]);p=rng.integers(0,len(Y),(5000,len(Y)));den=c[p].sum(1);A={k:((np.array([(S[v][f'r{k}']>0).sum() for v in Y])[p].sum(1)/den*100),(np.array([S[v][f'r{k}'].sum() for v in Y])[p].sum(1)/den*100)) for k in range(4)};ci=lambda v:f'{np.percentile(v,2.5):+.1f}～{np.percentile(v,97.5):+.1f}'
        for k in (2,3):print(NM[k],'勝率95%',ci(A[k][0]),'｜對原版 H1 勝率差',ci(A[k][0]-A[0][0]),'均值差',ci(A[k][1]-A[0][1]),'｜對前一版 勝率差',ci(A[k][0]-A[1][0]),'均值差',ci(A[k][1]-A[1][1]))
        for k in (2,3):v=q[q[f'u{k}']==2][f'r{k}'];w=q[q[f'u{k}']==1][f'r{k}'];print(NM[k],f'加碼 {len(v)} 筆 {(v>0).mean()*100:.1f}% {v.mean()*100:+.1f}%｜未加碼 {len(w)} 筆 {(w>0).mean()*100:.1f}% {w.mean()*100:+.1f}%')
        # Paper loss on the way, against the first cost.
        o=[]
        for r in ('01–10','11–23'):v=q[(q.era=='01–10')==(r=='01–10')];o.append(dict(時期=r,筆數=len(v)))
        print(pd.DataFrame(o).to_string(index=False))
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
        from goal_h2_report import dotcom
        y,_,_,path,A,C=old_setup();rows=[]
        for t,i in dotcom(y,A,C).items():
            days=y.cal[t+1:t+LIMIT+1];stop=bool(unconfirmed([y.cal[t]])[0])
            for tag,k in (('H2 選股',i[:10]),('全部合格股票',i)):
                M=path(t,k,LIMIT);l=np.where(np.isfinite(M[1]),M[1],M[3])
                for nm,(q,d,u,_) in {'原版 H1':play(*(v[:,:H] for v in M),CURVES['固定30']),'H2 前一版':play(*(v[:,:H] for v in M),CURVES['乙'],.15),'H2':h2(M,days),'高報酬版':h2(M,days,'高報酬版')}.items():low=np.nanmin(np.where(np.arange(l.shape[1])[None]<d[:,None],l,np.nan),axis=1);rows.append(pd.DataFrame(dict(池=tag,規則=nm,月底=y.cal[t],停=stop,r=q,d=d,u=u,low=low)))
        q=pd.concat(rows);f=lambda w:pd.Series(dict(n=len(w),勝率=(w.r>0).mean()*100,均值=w.r.mean()*100,虧損平均=w.r[w.r<=0].mean()*100,最差=w.r.min()*100,天數=w.d.mean(),加碼比例=(w.u==2).mean()*100,曾跌逾30=(w.low<=.7).mean()*100));t=q.groupby(['池','規則'],sort=False).apply(f,include_groups=False);print('2000 年 6 至 12 月底進場，僅存活公司');print(t.round(1).to_string());t.to_csv(OUT/'h2_2000.csv',encoding='utf-8-sig',float_format='%.4f');v=q[q.池=='H2 選股'];print('大跌未確認的月底',sorted(v[v.停].月底.unique()));print(v.groupby(['停','規則'],sort=False).apply(f,include_groups=False).round(1).to_string());print(v.groupby(['規則','月底'],sort=False).r.agg(勝率=lambda k:(k>0).mean()*100,均值=lambda k:k.mean()*100).round(0).unstack(0).to_string());i=y.idx;print('指數 2000-06-30',round(i[y.cal.index('2000-06-30')]),'其後最低',round(np.nanmin(i[y.cal.index('2000-06-30'):y.cal.index('2000-06-30')+LIMIT])))
    if what=='offset':
        # Is the month end special? The same rule some sessions later. Give the delay as the second argument, or show.
        if sys.argv[2]=='show':
            q=pd.concat([pd.read_pickle(cache/f'h2_offset_{w}.pkl') for w in (0,5,10,15)]);t=q.groupby(['延後','era']).r.agg(勝率=lambda v:(v>0).mean()*100,均值=lambda v:v.mean()*100).unstack();t.columns=[b+a for a,b in t.columns];t['總勝率']=q.groupby('延後').r.agg(lambda v:(v>0).mean()*100);t['總均值']=q.groupby('延後').r.mean()*100;t['筆數']=q.groupby('延後').size();print(t.round(1).to_string());t.to_csv(OUT/'h2_offset.csv',encoding='utf-8-sig',float_format='%.4f');sys.exit()
        from goal_lib import ok,fill,close,daily
        w=int(sys.argv[2]);n=len(dates);cal=[str(d) for d in dates];mm=pd.Series(cal).str[:7];ends=[int(k) for k in mm.index[mm.ne(mm.shift(-1))] if 250<=k<n-1];y,old,pick,path,_,_=old_setup();rows=[]
        for t in ends:
            t+=w
            if t+LIMIT>=n:continue
            i=np.flatnonzero(ok[:,t]);i=i[fill(i,t)[1]>0];c=close[i,t-249:t+1];s_=pd.Series(-(1-c[:,-1]/np.nanmax(c,axis=1))).rank(pct=True).fillna(0)+pd.Series(-np.nanstd(daily[i,t-59:t+1],axis=1)).rank(pct=True).fillna(0);g=i[np.argsort(-s_.to_numpy(),kind='stable')[:10]];r,d,_,_=h2(new_paths(g,t,LIMIT),cal[t+1:t+LIMIT+1]);rows.append(pd.DataFrame(dict(延後=w,era=era(np.array([cal[t]]))[0],r=r,d=d)))
        for t in old:
            t+=w
            if t+LIMIT<y.n:r,d,_,_=h2(path(t,pick(t),LIMIT),y.cal[t+1:t+LIMIT+1]);rows.append(pd.DataFrame(dict(延後=w,era='01–10',r=r,d=d)))
        pd.concat(rows).to_pickle(cache/f'h2_offset_{w}.pkl');print(w,'完成')
