"""Protocol section 10: the H2 outcome of every eligible stock, so any selection rule can be scored at once.

Usage: python goal_h2_select.py build | scan | limit | near
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from goal_steps import *
from goal_data import cache,OUT,dates
G=CURVES['乙'];LONG=1200;TERMS=(480,600,720,960,1200);ERAS=['00下','01–10','11–16','17–19','20–23']
def risk(C,r,mkt,i,t):
    """Price-only risk measures at the close of session t. C and r: close and daily return, mkt: index return."""
    w=slice(t-249,t+1) if t>=250 else slice(1,t+1);c=C[i][:,w];x=r[i][:,w];m=mkt[w];ok=np.isfinite(x)&np.isfinite(m)[None];mm=np.where(ok,m[None],np.nan);xm=np.nanmean(np.where(ok,x,np.nan),axis=1,keepdims=True);bm=np.nanmean(mm,axis=1,keepdims=True)
    f=dict(depth250=1-C[i,t]/np.nanmax(c,axis=1),depth120=1-C[i,t]/np.nanmax(C[i][:,max(0,t-119):t+1],axis=1),beta=np.nansum((x-xm)*(mm-bm),axis=1)/np.nansum((mm-bm)**2,axis=1),down=np.sqrt(np.nanmean(np.minimum(np.where(ok,x,np.nan),0)**2,axis=1)),fall=-np.nanmin(c/np.fmax.accumulate(c,axis=1)-1,axis=1),big=(x<=-.05).sum(axis=1)/ok.sum(axis=1));z=x[:,-120:]
    for k in (4,6,7):f[f'big{k}']=(x<=-k/100).sum(axis=1)/ok.sum(axis=1)
    f['big120']=(z<=-.05).mean(axis=1)
    for n_ in (20,60,120,250):f[f'vol{n_}']=np.nanstd(r[i][:,max(1,t-n_+1):t+1],axis=1)
    return f
def part(ts):
    from goal_lib import ok,fill,close,daily,index
    n=len(dates);mkt=np.r_[np.nan,index[1:]/index[:-1]-1];out=[]
    for t in ts:
        i=np.flatnonzero(ok[:,t]);_,u=fill(i,t);i=i[u>0];L=min(LONG,n-1-t);M=new_paths(i,t,L);x=dips(dates[t+1:t+L+1]);g=G;d=dict(t=t,i=i,date=dates[t],L=L,era=era(np.array([dates[t]]))[0],**risk(close,daily,mkt,i,t))
        for D in TERMS:
            if D>L:continue
            r,k,q,_=play(*(m[:,:D] for m in M),g[:D],x[:D]);d[f'r{D}']=r;d[f'd{D}']=k;d[f'u{D}']=q
        out.append(pd.DataFrame(d))
    return pd.concat(out,ignore_index=True)
def old():
    y,ends,pick,path,A,C=old_setup();r=np.full_like(C,np.nan);r[:,1:]=C[:,1:]/C[:,:-1]-1;mkt=np.r_[np.nan,y.idx[1:]/y.idx[:-1]-1];v=np.isfinite(A['close']);m=pd.Series(y.cal).str[:7];out=[]
    def add(tag,t,i):
        L=min(LONG,y.n-1-t);M=path(t,i,L);x=dips(y.cal[t+1:t+L+1]);g=G;d=dict(t=t,i=i,date=y.cal[t],L=L,era=tag,**risk(C,r,mkt,i,t))
        for D in TERMS:
            if D>L:continue
            q,k,u,_=play(*(a[:,:D] for a in M),g[:D],x[:D]);d[f'r{D}']=q;d[f'd{D}']=k;d[f'u{D}']=u
        out.append(pd.DataFrame(d))
    for t in ends:add('01–10',t,np.array(pick(t,10**4)))
    for t in [k for k in m.index[m.ne(m.shift(-1))] if 100<=k<250]:
        amt=np.nanmean(np.nan_to_num(A['value'][:,t-19:t+1]),axis=1);good=(v[:,:t+1].mean(axis=1)>=.98)&(amt>=2e7)&((np.abs(r[:,t-59:t+1])>.105).sum(axis=1)<1)&np.isfinite(A['open'][:,t+1]);add('00下',t,np.flatnonzero(good))
    return pd.concat(out,ignore_index=True)
def load():
    """One frame for both data sets. key keeps the two calendars apart."""
    a=pd.read_pickle(cache/'h2_all_new.pkl');b=pd.read_pickle(cache/'h2_all_old.pkl');a['key']=a.t+10**6;b['key']=b.t;q=pd.concat([b,a[a.L>=H]],ignore_index=True).sort_values(['key','i']).reset_index(drop=True);return q
def low(q,c):return (-q[c]).groupby(q.key).rank(pct=True).fillna(0).to_numpy()
def top(q,s,k=10):
    o=np.lexsort((-s,q.key));v=q.key.to_numpy()[o];p=np.arange(len(o))-np.searchsorted(v,v);m=np.zeros(len(q),bool);m[o[p<k]]=True;return m
def line(q,D=720):
    r,d,u=(q[f'{a}{D}'].to_numpy(float) for a in 'rdu');e=q.era.to_numpy();o={}
    for x in ERAS:w=e==x;o[x+'勝率']=(r[w]>0).mean()*100 if w.any() else np.nan;o[x+'均值']=r[w].mean()*100 if w.any() else np.nan
    w=e!='00下';v=r[w];o.update(總勝率=(v>0).mean()*100,總均值=v.mean()*100,虧損平均=v[v<=0].mean()*100,總天數=d[w].mean(),加碼=(u[w]==2).mean()*100,資金加權=(v*u[w]).sum()/u[w].sum()*100);return o
if __name__=='__main__':
    wide();what=sys.argv[1]
    if what=='build':
        from goal_h1_final import full_panel
        ts=[int(t) for t in sorted(full_panel().t.unique())]
        with ProcessPoolExecutor(3) as pool:f=pool.submit(old);w=[pool.submit(part,ts[k::2]) for k in range(2)];f.result().to_pickle(cache/'h2_all_old.pkl');pd.concat([v.result() for v in w],ignore_index=True).to_pickle(cache/'h2_all_new.pkl')
        q=load();print('列數',len(q),q.era.value_counts().to_dict());sys.exit()
    q=load();near,vol=low(q,'depth250'),low(q,'vol60');rows=[]
    if what=='scan':
        S={'H2':near+vol};S.update({f'波動 {n_} 日':near+low(q,f'vol{n_}') for n_ in (20,120,250)});S['高點 120 日']=low(q,'depth120')+vol
        for k,c in (('beta 低','beta'),('下跌波動低','down'),('最大回撤小','fall'),('大跌日少','big')):S['改用'+k]=near+low(q,c);S['加入'+k]=near+vol+low(q,c)
        for k,s in S.items():rows.append(dict(選股=k,**line(q[top(q,s)])))
        z=pd.DataFrame(rows);b=z.iloc[0];z['合格']=[(r['11–16勝率']>b['11–16勝率'])&all(r[e+'勝率']>=b[e+'勝率']-.5 for e in ('01–10','17–19','20–23')) for _,r in z.iterrows()];print(z[['選股']+[e+'勝率' for e in ERAS]+[e+'均值' for e in ERAS]+['總勝率','總均值','虧損平均','總天數','加碼','資金加權','合格']].round(1).to_string(index=False));z.to_csv(OUT/'h2_select.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    if what=='limit':
        for D in TERMS[3:]:
            y=q[q.L>=D];y=y[top(y,low(y,'depth250')+low(y,'vol60'))]
            for E in [H,*[k for k in TERMS[3:] if k<=D]]:rows.append(dict(月份=f'有 {D} 日資料',期限=E,月數=y.key.nunique(),**line(y,E)))
        y=q[top(q,near+vol)]
        for D in TERMS[:3]:rows.append(dict(月份='全部',期限=D,月數=y.key.nunique(),**line(y,D)))
        z=pd.DataFrame(rows);print(z[['月份','期限','月數']+[e+'勝率' for e in ERAS]+[e+'均值' for e in ERAS]+['總勝率','總均值','虧損平均','總天數','資金加權']].round(1).to_string(index=False));z.to_csv(OUT/'h2_limit.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    if what=='near':
        base=q[top(q,near+vol)]
        for k,c in (('H2',None),('跌逾 4%','big4'),('跌逾 5%','big'),('跌逾 6%','big6'),('跌逾 7%','big7'),('跌逾 5%，120 日','big120')):
            for n_ in (5,10,20):y=q[top(q,near+vol+(low(q,c) if c else 0),n_)];rows.append(dict(加入=k,每月=n_,**line(y)))
        z=pd.DataFrame(rows);print(z[['加入','每月']+[e+'勝率' for e in ERAS]+['總勝率','總均值','虧損平均','資金加權']].round(1).to_string(index=False));z.to_csv(OUT/'h2_big_drop.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
        rng=np.random.default_rng(11)
        def boot(a,b,D1,D2,tag):   # resample entry years, difference b - a
            ya,yb=(v.date.astype(str).str[:4].where(~((v.key>=10**6)&(v.date.astype(str)<'2011')),'2011').to_numpy() for v in (a,b));Y=sorted(set(ya)|set(yb));t=lambda v,yy,D:np.array([[len(k:=v[f'r{D}'].to_numpy(float)[yy==j]),(k>0).sum(),k.sum()] for j in Y]);A,B_=t(a,ya,D1),t(b,yb,D2);p=rng.integers(0,len(Y),(5000,len(Y)));A,B_=A[p].sum(1),B_[p].sum(1);w=(B_[:,1]/B_[:,0]-A[:,1]/A[:,0])*100;m=(B_[:,2]/B_[:,0]-A[:,2]/A[:,0])*100;print(tag,f'勝率差 95% {np.percentile(w,2.5):+.1f}～{np.percentile(w,97.5):+.1f}，大於 0 的比例 {(w>0).mean()*100:.0f}%；均值差 {np.percentile(m,2.5):+.1f}～{np.percentile(m,97.5):+.1f}，年度數 {len(Y)}')
        e=base[base.era!='00下'];b=q[top(q,near+vol+low(q,'big'))];boot(e,b[b.era!='00下'],720,720,'加入大跌日少');y=e[e.L>=960];boot(y,y,720,960,'期限 960 日');same=len(e.merge(b,on=['key','i']));print('與 H2 名單相同的比例',round(same/len(e)*100))
