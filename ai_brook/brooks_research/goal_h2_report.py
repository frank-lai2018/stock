"""Official H2 ledgers, checked trade by trade against SQL, with sensitivity to size and start month.

Usage: python goal_h2_report.py ledger|size|start|combo|recent|pause
"""
from goal_h2_sim import *
from goal_highwin import picks
RULE={'H2':('乙',.15),'高報酬版':('戊',.15)}
def line(q):return f"{len(q)} 筆 勝率 {(q.r>0).mean()*100:.1f}% 均值 {q.r.mean()*100:+.1f}% 獲利均 {q.r[q.r>0].mean()*100:+.1f}% 虧損均 {q.r[q.r<=0].mean()*100:+.1f}% 最差 {q.r.min()*100:+.1f}% 天數 {q.days.mean():.0f} 加碼 {(q.units==2).mean()*100:.0f}% 資金加權 {(q.r*q.units).sum()/q.units.sum()*100:+.1f}%"
def replay(p,g,x,first,signal):
    """Plain loop over SQL rows, written separately from the simulator. Days count market sessions after the signal."""
    e=p[first][0];avg=e;added=None;keys=sorted(k for k in p if k>=first)
    for d in keys:
        o,h,l,c=p[d];j=d-signal;goal=avg*(1+g[j-1])
        if added is None and l<=e*(1-x)*(1+EPS):b=min(o,e*(1-x));avg=2*e*b/(e+b);added=d;continue
        if h>=goal*(1-EPS):
            moved=(j>1 and g[j-2]>g[j-1]) or added==d-1;return (max(o,goal) if moved else goal)/avg,d,added
        if j>=720:break
    return c/avg,d,added
if __name__=='__main__':
    from goal_data import codes,members,raw
    from goal_lib import P
    names=members.set_index('stock_id').name;A,look,first,z=modern();s=int(np.searchsorted(dates,'2011-01-01'));e=len(dates)-1;sig={t:look[t] for t in look if dates[t]>='2011'};yrs=span(dates[s],dates[e]);what=sys.argv[1]
    if what=='ledger':
        from goal_snapshot import pull
        pos={d:k for k,d in enumerate(dates)}
        for tag,(c,x) in RULE.items():
            nav,q,_=simulate(A,sig,first,CURVES[c],x,20,40,s,e);done=q[q.why!='未平倉'];print('\n'+tag,c);print('已結束',line(done));print('含未平倉',line(q),q.why.value_counts().to_dict());m=q.merge(z[['i','t','L']],on=['i','t']);bad=0
            for t,g in m[m.L>=H].groupby('t'):
                i=g.i.to_numpy();r,d,u,_=play(*new_paths(i,int(t)),CURVES[c],x);bad+=int((np.abs(r-g.r.to_numpy())>1e-5).sum()+(d!=g.days.to_numpy()).sum()+(u!=g.units.to_numpy()).sum())
            print('與逐筆函式不符',bad,'筆，核對',int((m.L>=H).sum()));ids=','.join(f"'{codes[i]}'" for i in sorted(set(q.i)));w=pull(f"select stock_id::int stock_id,trade_date::text d,(open*adj_factor)::float8 o,(high*adj_factor)::float8 h,(low*adj_factor)::float8 l,(close*adj_factor)::float8 c from price_daily where stock_id in ({ids}) and trade_date>='2011-01-01' and close>0");w['k']=w.d.map(pos);w=w.dropna();book={k:dict(zip(g.k.astype(int),zip(g.o,g.h,g.l,g.c))) for k,g in w.groupby('stock_id')};worst=0;miss=0
            for v in q.itertuples():
                p={k:b for k,b in book[int(codes[v.i])].items() if v.u<=k<=min(v.t+720,e)};ratio,d,ad=replay(p,CURVES[c],x,v.u,v.t);r=ratio*.999/1.001-1.006;same=abs(r-v.r)<2e-4 and (d==v.x or v.why!='達標') and (ad if ad is None else int(ad))==(None if pd.isna(v.k) else int(v.k));miss+=not same;worst=max(worst,abs(r-v.r))
                if not same:print('  不符',codes[v.i],dates[v.t],dates[v.x],v.why,round(v.r*100,2),round(r*100,2),dates[d])
            print('SQL 逐筆重算',len(q),'筆，不符',miss,'最大差',round(worst*100,4),'個百分點')
            y=pd.DataFrame(dict(signal=[dates[t] for t in q.t],stock_id=codes[q.i],name=[names.get(int(k),'') for k in codes[q.i]],entry_date=[dates[u] for u in q.u],add_date=[dates[int(k)] if pd.notna(k) else '' for k in q.k],exit_date=[dates[k] for k in q.x],status=q.why,sessions=q.days,units=q.units,net_pct=q.r*100)).sort_values(['signal','stock_id']);y.to_csv(OUT/('h2_trades.csv' if tag=='H2' else 'h2_high_trades.csv'),index=False,encoding='utf-8-sig',float_format='%.4f')
            yy=y.assign(y=y.signal.str[:4]).groupby('y').net_pct.agg(['size',lambda v:(v>0).mean()*100,'mean']).round(0).astype(int);print(yy.T.to_string());print(y.nsmallest(6,'net_pct')[['signal','stock_id','name','status','units','net_pct']].round(1).to_string(index=False))
            if tag=='H2':
                o=q[q.why=='未平倉'].copy();f=np.array([P['close'][i,e]/raw[i,3,e] if np.isfinite(P['close'][i,e]) else np.nan for i in o.i]);g=CURVES[c][np.minimum(o.days.to_numpy(),719)];t=pd.DataFrame(dict(stock_id=codes[o.i],name=[names.get(int(k),'') for k in codes[o.i]],signal=[dates[k] for k in o.t],sessions=o.days.to_numpy(),units=o.units.to_numpy(),avg_cost=(o.avg/f).round(2),close=(o.px/f).round(2),net_pct=(o.r*100).round(1),target_pct=(g*100).round(0),target=(o.avg*(1+g)/f).round(2),add_at=np.where(o.units==1,(o.e*(1-x)/f).round(2),np.nan)));t.to_csv(OUT/'h2_open.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False))
            print(f'帳戶 年化 {yearly(nav,yrs):.1f}% 回撤 {deepest(nav):.1f}%');np.save(cache/f'h2_nav_{tag}.npy',nav)
    if what=='size':
        full=(z.L>=H).to_numpy();rows=[]
        for k in (5,10,20,30):
            m=picks(z,z.s.to_numpy(),k)&full
            for t,g in z[m].groupby('t'):
                M=new_paths(g.i.to_numpy(),int(t))
                for tag,(c,x) in RULE.items():r,d,u,_=play(*M,CURVES[c],x);rows.append(pd.DataFrame(dict(檔數=k,規則=tag,r=r,d=d,u=u,date=dates[int(t)])))
        q=pd.concat(rows);q['era']=np.where(q.date<'2017','11–16',np.where(q.date<'2020','17–19','20–23'));print(q.groupby(['規則','檔數','era']).r.agg(勝率=lambda v:(v>0).mean()*100,均值=lambda v:v.mean()*100).unstack().round(1).to_string())
    if what=='start':
        c,x=RULE['H2'];rows=[]
        for t0 in [t for t in sig][:36:3]:
            g={t:v for t,v in sig.items() if t>=t0};nav,q,_=simulate(A,g,first,CURVES[c],x,20,40,t0,e);y=span(dates[t0],dates[e]);d=q[q.why!='未平倉'];rows.append(dict(起始=dates[t0],n=len(q),已結束勝率=(d.r>0).mean()*100,已結束均值=d.r.mean()*100,含未平倉勝率=(q.r>0).mean()*100,含未平倉均值=q.r.mean()*100,年化=yearly(nav,y),回撤=deepest(nav)))
        q=pd.DataFrame(rows);print(q.round(1).to_string(index=False));q.to_csv(OUT/'h2_start_month.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    if what=='combo':
        # Main strategy (at most 40% of equity) with H2 on the other 60%, both from January 2016. Daily returns are added.
        from goal_account import legs_main,account
        a=int(np.searchsorted(dates,'2016-01-04'));w=span(dates[a],dates[e]);main,_=account(legs_main(),a);sg={t:v for t,v in sig.items() if t>=a-1};step=lambda v:np.r_[v[0]-1,v[1:]/v[:-1]-1];o=[dict(做法='只用主策略',年化=yearly(main,w),回撤=deepest(main),期末=main[-1]*1e6)]
        for tag,(c,x) in RULE.items():
            for U in (40,25):nav,q,_=simulate(A,sg,first,CURVES[c],x,20,U,a,e);both=np.cumprod(1+step(main)+.6*step(nav));size=f'每檔 {100/U:g}%＋{100/U:g}%';o+=[dict(做法=f'只用 {tag} {size}',年化=yearly(nav,w),回撤=deepest(nav),期末=nav[-1]*1e6),dict(做法=f'主策略＋{tag}（六成資金，{size}）',年化=yearly(both,w),回撤=deepest(both),期末=both[-1]*1e6)]
        q=pd.DataFrame(o);print(q.round(1).to_string(index=False));q.to_csv(OUT/'h2_with_main.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    if what=='recent':
        # Entries since 2024 are mostly unfinished, so open trades are valued at the last close. Then the paper loss on the way.
        m=picks(z,z.s.to_numpy(),10);x=z[m&(z.date>='2024').to_numpy()];o=[]
        for t,g in x.groupby('t'):
            M=new_paths(g.i.to_numpy(),int(t),int(g.L.iloc[0]))
            for tag,(c,a) in {'原 H1':('固定30',0.),**RULE}.items():r,d,u,won=play(*M,CURVES[c],a);o.append(pd.DataFrame(dict(規則=tag,半年=g.date.iloc[0][:4]+('上' if g.date.iloc[0][5:7]<'07' else '下'),r=r,d=d,won=won,open=~won&(g.L.iloc[0]<H))))
        q=pd.concat(o);f=lambda v:pd.Series(dict(n=len(v),已達標=v.won.mean()*100,未平倉=v.open.mean()*100,已結束勝率=(v.r[~v.open]>0).mean()*100,含未平倉勝率=(v.r>0).mean()*100,含未平倉均值=v.r.mean()*100));print('每月 10 檔，2024 年起進場，截至',dates[e]);print(q.groupby('規則',sort=False).apply(f,include_groups=False).round(1).to_string());print(q[q.規則=='H2'].groupby('半年').apply(f,include_groups=False).round(1).to_string());q.groupby(['規則','半年'],sort=False).apply(f,include_groups=False).round(2).to_csv(OUT/'h2_recent.csv',encoding='utf-8-sig')
        y,ends,pick,path_,_,_=old_setup();x=z[m&(z.L>=H).to_numpy()];S=[('2011–2023',new_paths(g.i.to_numpy(),int(t))) for t,g in x.groupby('t')]+[('2001–2010',path_(t,pick(t))) for t in ends];o=[]
        for tag,M in S:
            r,d,u,_=play(*M,CURVES['乙'],.15);l=np.where(np.isfinite(M[1]),M[1],M[3]);day=np.arange(l.shape[1])[None];low=np.nanmin(np.where(day<d[:,None],l,np.nan),axis=1);o.append(pd.DataFrame(dict(時期=tag,r=r,low=low,u=u)))
        q=pd.concat(o);print('\nH2 賣出前，盤中曾較首筆成本低多少（％的交易）');print(q.groupby('時期').low.agg(**{f'跌逾{k}%':(lambda v,k=k:(v<=1-k/100).mean()*100) for k in (5,10,15,20,30,40,50)}).round(1).to_string());print('曾跌 15% 而加碼的交易，最後勝率');print(q[q.u==2].groupby('時期').r.agg(n='size',勝率=lambda v:(v>0).mean()*100,均值=lambda v:v.mean()*100).round(1).to_string())
    if what=='pause':
        # After the fact: skip new buys while a crash is unconfirmed. Averaging down of held stocks goes on.
        c,x=RULE['H2'];o=[];A2,sig2,first2,y=past();s2=min(sig2);e2=y.n-1
        for tag,a_,g_,f_,s_,e_,cal in (('2011–2026',A,sig,first,s,e,list(dates)),('2001–2013',A2,sig2,first2,s2,e2,y.cal)):
            stop=dict(zip(g_,paused([str(cal[t]) for t in g_])))
            for U in (40,25):
                for nm,h in (('每月都買',g_),('大跌未確認時暫停',{t:v for t,v in g_.items() if not stop[t]})):nav,q,_=simulate(a_,h,f_,CURVES[c],x,20,U,s_,e_);d=q[q.why!='未平倉'];o.append(dict(期間=tag,每檔=f'{100/U:g}%＋{100/U:g}%',做法=nm,暫停月數=len(g_)-len(h),已結束=len(d),勝率=(d.r>0).mean()*100,均值=d.r.mean()*100,年化=yearly(nav,span(cal[s_],cal[e_])),回撤=deepest(nav)))
        q=pd.DataFrame(o);print(q.round(1).to_string(index=False));q.to_csv(OUT/'h2_pause.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
