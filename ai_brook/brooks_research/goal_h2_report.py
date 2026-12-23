"""Official H2 ledgers checked trade by trade against SQL, and everything the report quotes about accounts.

Usage: python goal_h2_report.py ledger|size|start|recent|begin|eras|money
"""
from goal_h2_sim import *
from goal_highwin import picks
def line(q):return f"{len(q)} 筆 勝率 {(q.r>0).mean()*100:.1f}% 均值 {q.r.mean()*100:+.1f}% 獲利均 {q.r[q.r>0].mean()*100:+.1f}% 虧損均 {q.r[q.r<=0].mean()*100:+.1f}% 最差 {q.r.min()*100:+.1f}% 天數 {q.days.mean():.0f} 加碼 {(q.units==2).mean()*100:.0f}% 資金加權 {(q.r*q.units).sum()/q.units.sum()*100:+.1f}%"
def replay(p,g,x,first,signal,limit=H,blocked=()):
    """Plain loop over SQL rows, written separately from the simulator. Days count market sessions after the signal.
    p: {session: (open, high, low, close)}. No averaging down on blocked sessions."""
    e=p[first][0];avg=e;added=None;keys=sorted(k for k in p if k>=first)
    for d in keys:
        o,h,l,c=p[d];j=d-signal;goal=avg*(1+g[j-1])
        if added is None and d not in blocked and l<=e*(1-x)*(1+EPS):b=min(o,e*(1-x));avg=2*e*b/(e+b);added=d;continue
        if h>=goal*(1-EPS):
            moved=(j>1 and g[j-2]>g[j-1]) or added==d-1;return (max(o,goal) if moved else goal)/avg,d,added
        if j>=limit:break
    return c/avg,d,added
def dotcom(y,A,C):
    """Month ends of late 2000, when less than a year of prices exists: every eligible stock, best first."""
    v=np.isfinite(A['close']);r=np.full_like(C,np.nan);r[:,1:]=C[:,1:]/C[:,:-1]-1;m=pd.Series(y.cal).str[:7];out={}
    for t in [k for k in m.index[m.ne(m.shift(-1))] if 100<=k<250]:
        amt=np.nanmean(np.nan_to_num(A['value'][:,t-19:t+1]),axis=1);good=(v[:,:t+1].mean(axis=1)>=.98)&(amt>=2e7)&((np.abs(r[:,t-59:t+1])>.105).sum(axis=1)<1)&np.isfinite(A['open'][:,t+1]);i=np.flatnonzero(good);s=pd.Series(-(1-C[i,t]/np.nanmax(C[i][:,:t+1],axis=1))).rank(pct=True)+pd.Series(-np.nanstd(r[i,t-59:t+1],axis=1)).rank(pct=True);out[t]=i[np.argsort(-s.to_numpy(),kind='stable')]
    return out
if __name__=='__main__':
    from goal_data import codes,members,raw
    from goal_lib import P
    wide();what=sys.argv[1];names=members.set_index('stock_id').name;A,look,first,z=modern();cal=[str(d) for d in dates];s=int(np.searchsorted(dates,'2011-01-01'));e=len(cal)-1;sig={t:look[t] for t in look if cal[t]>='2011'};yrs=span(cal[s],cal[e])
    if what=='ledger':
        from goal_snapshot import pull
        pos={d:k for k,d in enumerate(cal)};stop=set(np.flatnonzero(unconfirmed(cal,True)))
        for tag,c in FINAL.items():
            nav,q,_=run(A,sig,first,cal,tag,20,40,s,e);done=q[q.why!='未平倉'];print('\n'+tag,c);print('已結束',line(done));print('含未平倉',line(q),q.why.value_counts().to_dict());full=q[q.t+LIMIT<=e];bad=0
            for t,g in full.groupby('t'):t=int(t);r,d,u,_=h2(new_paths(g.i.to_numpy(),t,LIMIT),cal[t+1:t+LIMIT+1],tag);bad+=int((np.abs(r-g.r.to_numpy())>1e-5).sum()+(d!=g.days.to_numpy()).sum()+(u!=g.units.to_numpy()).sum())
            print('與逐筆函式不符',bad,'筆，核對',len(full));ids=','.join(f"'{codes[i]}'" for i in sorted(set(q.i)));w=pull(f"select stock_id::int stock_id,trade_date::text d,(open*adj_factor)::float8 o,(high*adj_factor)::float8 h,(low*adj_factor)::float8 l,(close*adj_factor)::float8 c from price_daily where stock_id in ({ids}) and trade_date>='2011-01-01' and close>0");w['k']=w.d.map(pos);w=w.dropna();book={k:dict(zip(g.k.astype(int),zip(g.o,g.h,g.l,g.c))) for k,g in w.groupby('stock_id')};worst=0;miss=0
            for v in q.itertuples():
                p={k:b for k,b in book[int(codes[v.i])].items() if v.u<=k<=min(v.t+LIMIT,e)};ratio,d,ad=replay(p,CURVES[c],.15,v.u,v.t,LIMIT,stop);r=ratio*.999/1.001-1.006;same=abs(r-v.r)<2e-4 and (d==v.x or v.why!='達標') and (ad if ad is None else int(ad))==(None if pd.isna(v.k) else int(v.k));miss+=not same;worst=max(worst,abs(r-v.r))
                if not same:print('  不符',codes[v.i],cal[v.t],cal[v.x],v.why,round(v.r*100,2),round(r*100,2),cal[d])
            print('SQL 逐筆重算',len(q),'筆，不符',miss,'最大差',round(worst*100,4),'個百分點')
            y=pd.DataFrame(dict(signal=[cal[t] for t in q.t],stock_id=codes[q.i],name=[names.get(int(k),'') for k in codes[q.i]],entry_date=[cal[u] for u in q.u],add_date=[cal[int(k)] if pd.notna(k) else '' for k in q.k],exit_date=[cal[k] for k in q.x],status=q.why,sessions=q.days,units=q.units,net_pct=q.r*100)).sort_values(['signal','stock_id']);y.to_csv(OUT/('h2_trades.csv' if tag=='H2' else 'h2_high_trades.csv'),index=False,encoding='utf-8-sig',float_format='%.4f')
            yy=y.assign(y=y.signal.str[:4]).groupby('y').net_pct.agg(['size',lambda v:(v>0).mean()*100,'mean']).round(0).astype(int);print(yy.T.to_string());print(y.nsmallest(6,'net_pct')[['signal','stock_id','name','status','units','net_pct']].round(1).to_string(index=False))
            if tag=='H2':
                o=q[q.why=='未平倉'].copy();f=np.array([P['close'][i,e]/raw[i,3,e] if np.isfinite(P['close'][i,e]) else np.nan for i in o.i]);g=CURVES[c][np.minimum(o.days.to_numpy(),LIMIT-1)];t=pd.DataFrame(dict(stock_id=codes[o.i],name=[names.get(int(k),'') for k in codes[o.i]],signal=[cal[k] for k in o.t],sessions=o.days.to_numpy(),units=o.units.to_numpy(),avg_cost=(o.avg/f).round(2),close=(o.px/f).round(2),net_pct=(o.r*100).round(1),target_pct=(g*100).round(0),target=(o.avg*(1+g)/f).round(2),add_at=np.where(o.units==1,(o.e*.85/f).round(2),np.nan)));t.to_csv(OUT/'h2_open.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False))
            print(f'帳戶 年化 {yearly(nav,yrs):.1f}% 回撤 {deepest(nav):.1f}%')
    if what=='size':
        rows=[];ok=(z.t+LIMIT<=e).to_numpy()
        for k in (5,10,20,30):
            for t,g in z[picks(z,z.s.to_numpy(),k)&ok].groupby('t'):
                t=int(t);M=new_paths(g.i.to_numpy(),t,LIMIT)
                for tag in FINAL:r,d,u,_=h2(M,cal[t+1:t+LIMIT+1],tag);rows.append(pd.DataFrame(dict(檔數=k,規則=tag,r=r,era=era(np.array([cal[t]]))[0])))
        q=pd.concat(rows);t=q.groupby(['規則','檔數','era']).r.agg(勝率=lambda v:(v>0).mean()*100,均值=lambda v:v.mean()*100).unstack();print(t.round(1).to_string());t.columns=[b+a for a,b in t.columns];t.to_csv(OUT/'h2_size.csv',encoding='utf-8-sig',float_format='%.4f')
    if what=='start':
        rows=[]
        for t0 in [t for t in sig][:36:3]:nav,q,_=run(A,{t:v for t,v in sig.items() if t>=t0},first,cal,'H2',20,40,t0,e);d=q[q.why!='未平倉'];rows.append(dict(起始=cal[t0],n=len(q),已結束勝率=(d.r>0).mean()*100,已結束均值=d.r.mean()*100,含未平倉勝率=(q.r>0).mean()*100,含未平倉均值=q.r.mean()*100,年化=yearly(nav,span(cal[t0],cal[e])),回撤=deepest(nav)))
        q=pd.DataFrame(rows);print(q.round(1).to_string(index=False));q.to_csv(OUT/'h2_start_month.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    if what=='recent':
        # Entries too recent for a full holding period, valued at the last close.
        x=z[picks(z,z.s.to_numpy(),10)&(z.date>='2023').to_numpy()];o=[]
        for t,g in x.groupby('t'):
            t=int(t);L=min(LIMIT,e-t);M=new_paths(g.i.to_numpy(),t,L)
            for tag in ('原版 H1',*FINAL):r,d,u,won=h2(M,cal[t+1:t+L+1],tag) if tag in FINAL else play(*(v[:,:H] for v in M),CURVES['固定30']);o.append(pd.DataFrame(dict(規則=tag,年=cal[t][:4],r=r,won=won,open=~won&(L<(LIMIT if tag in FINAL else H)))))
        q=pd.concat(o);f=lambda v:pd.Series(dict(n=len(v),已達標=v.won.mean()*100,未平倉=v.open.mean()*100,含未平倉勝率=(v.r>0).mean()*100,含未平倉均值=v.r.mean()*100));t=q.groupby(['規則','年'],sort=False).apply(f,include_groups=False);print('每月 10 檔，截至',cal[e]);print(t.round(1).to_string());print(q[q.年>='2024'].groupby('規則',sort=False).apply(f,include_groups=False).round(1).to_string());t.to_csv(OUT/'h2_recent.csv',encoding='utf-8-sig',float_format='%.4f')
    if what=='begin':
        # A new account opened at the first month end of each crash, against one that waits for the 60-day average.
        A2,sig2,first2,y=past();_,_,_,_,B2,C2=old_setup();sig2={**{t:[int(v) for v in i] for t,i in dotcom(y,B2,C2).items()},**sig2};st=crash_state();ev=[];rows=[]
        for d in sorted(st):
            if st[d][0] and st[d][0]>='2000' and st[d][0] not in ev:ev.append(st[d][0])   # stock prices start in 2000
        for v in ev:
            a,g,f,c=(A2,sig2,first2,y.cal) if v<'2010' else (A,look,first,cal);last=len(c)-1;t0=next((t for t in sorted(g) if c[t]>=v),None);ok_=next((d for d in sorted(st) if d>=v and st[d]==(v,True)),None)
            if t0 is None or ok_ is None:print(v,'沒有可比較的月底');continue
            t1=next((t for t in sorted(g) if c[t]>=ok_),None);end=min(t0+480,last)
            for tag,t in (('觸發後第一個月底',t0),('站上 60 日線後第一個月底',t1)):
                gg={k:w for k,w in g.items() if t<=k<end};nav,q,_=run(a,gg,f,c,'H2',20,40,t0,end);rows.append(dict(觸發日=v,確認日=ok_,開始=tag,月底=c[t],一年=(nav[min(240,len(nav)-1)]-1)*100,兩年=(nav[-1]-1)*100,最深=(nav.min()-1)*100,最大回撤=deepest(nav),交易日=end-t0))
        q=pd.DataFrame(rows);print(q.round(1).to_string(index=False));q.to_csv(OUT/'h2_when_to_begin.csv',index=False,encoding='utf-8-sig',float_format='%.4f');print(q.groupby('開始',sort=False)[['一年','兩年','最深','最大回撤']].mean().round(1).to_string())
    if what=='eras':
        # A fresh account in each period, buying until the last month end and valued at the last close of the period.
        A2,sig2,first2,y=past();rows=[]
        for lo,hi in (('2001','2006'),('2006','2011'),('2011','2016'),('2016','2021'),('2021','2027')):
            a,g,f,c=(A2,sig2,first2,y.cal) if lo<'2010' else (A,look,first,cal);v=np.array(c,dtype=str);b0,b1=np.searchsorted(v,lo),np.searchsorted(v,hi)-1;w=span(c[b0],c[b1]);i=(np.asarray(y.idx,float) if lo<'2010' else pd.read_csv(cache/'long_index.csv').close.to_numpy(float))[b0:b1+1]
            for tag in FINAL:nav,q,_=run(a,{t:x for t,x in g.items() if b0-1<=t<b1},f,c,tag,20,40,b0-1 if b0 else 0,b1);d=q[q.why!='未平倉'];rows.append(dict(期間=f'{c[b0][:4]}–{c[b1][:4]}',規則=tag,買進=len(q),已結束=len(d),已結束勝率=(d.r>0).mean()*100,已結束均值=d.r.mean()*100,含未平倉勝率=(q.r>0).mean()*100,含未平倉均值=q.r.mean()*100,年化=yearly(nav,w),回撤=deepest(nav),指數年化=yearly(i/i[0],w),指數回撤=deepest(i)))
        q=pd.DataFrame(rows);print(q.round(1).to_string(index=False));q.to_csv(OUT/'h2_eras.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    if what=='money':
        # How much per stock? Slots and first-buy size, with averaging down only while cash is left.
        A2,sig2,first2,y=past();o=[]
        for N,U in ((20,40),(20,30),(20,25),(20,20),(30,40),(30,30),(40,40)):
            r=dict(名額=N,每次買進=f'{100/U:.1f}%',加滿需要=f'{200*N/U:.0f}%')
            for tag,a,g,f,c,b0,b1 in (('11–26',A,sig,first,cal,s,e),('01–13',A2,sig2,first2,y.cal,min(sig2),y.n-1)):nav,q,k=run(a,g,f,c,'H2',N,U,b0,b1);d=q[q.why!='未平倉'];r.update({f'{tag}勝率':(d.r>0).mean()*100,f'{tag}均值':d.r.mean()*100,f'{tag}年化':yearly(nav,span(c[b0],c[b1])),f'{tag}回撤':deepest(nav),f'{tag}現金不足':k})
            o.append(r)
        q=pd.DataFrame(o);print(q.round(1).to_string(index=False));q.to_csv(OUT/'h2_money.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
