"""Do any of the seventeen daily Brooks signals work in all three periods?

Usage: python goal_brooks_oos.py signals new|old, then run new|old, then show
"""
import sys,time
from concurrent.futures import ProcessPoolExecutor
from goal_steps import *
from goal_data import cache,OUT
SAMPLE=40   # random eligible stocks per session, the comparison group
def signals(tag):
    """Signal rows and eligibility for one panel. Volume is turnover divided by the close."""
    import signals as sg
    if tag=='new':
        from goal_data import raw,index
        get=lambda k:np.asarray(raw[k],float);m=np.asarray(index,float);N=raw.shape[2];n=raw.shape[0]
        def bars(k):x=get(k);return np.stack([x[:,0],x[:,1],x[:,2],x[:,3],x[:,4]/x[:,3],x[:,4],x[:,5]],axis=1)
    else:
        y,_,_,_,A,_=old_setup();K=1000.;c=pd.DataFrame(A['close'].T).ffill(limit=3).to_numpy(float).T;m=np.asarray(y.idx,float);n,N=c.shape
        def bars(k):g=lambda q:np.where(np.isfinite(A[q][k]),A[q][k],c[k])*K;v=np.nan_to_num(A['value'][k]);return np.stack([g('open'),g('high'),g('low'),c[k]*K,v/np.where(c[k]>0,c[k],np.nan),v,np.full(c[k].shape,1/K)],axis=1)
    sg.panic=(m/sg.lag(m,5)<.95)|(m/sg.lag(m)<.975);S=[];V=[];names=None
    for a in range(0,n,60):
        s,_,_,valid=sg.compute(bars(slice(a,a+60)));names=names or list(s)
        for j,k in enumerate(names):r,t=np.nonzero(s[k]);S.append(np.c_[np.full(len(r),j),a+r,t])
        V.append(valid)
    np.savez_compressed(cache/f'brooks_sig_{tag}.npz',s=np.concatenate(S).astype('int32'),v=np.concatenate(V),names=names)
def work(a):
    tag,part,parts=a;z=np.load(cache/f'brooks_sig_{tag}.npz');s,V,names=z['s'],z['v'],z['names'];lo,hi=('2011','2023') if tag=='new' else ('2001','2011')
    if tag=='new':
        from goal_data import dates
        from goal_lib import fill
        days=[str(d) for d in dates];paths=lambda i,t:new_paths(i,t,LIMIT);can=lambda i,t:fill(i,t)[1]==t+1
    else:y,_,_,path,A,_=old_setup();days=y.cal;paths=lambda i,t:path(t,i,LIMIT);can=lambda i,t:np.isfinite(A['open'][i,t+1])
    n=len(days);rng=np.random.default_rng(100+part);s=s[np.argsort(s[:,2],kind='stable')];cut=np.searchsorted(s[:,2],np.arange(n+1));out=[]
    for t in range(part,n-LIMIT-1,parts):
        q=s[cut[t]:cut[t+1]]
        if not (lo<=days[t]<hi) or not len(q):continue
        v=np.flatnonzero(V[:,t]);pick=rng.choice(v,min(SAMPLE,len(v)),replace=False);i=np.unique(np.r_[q[:,1],pick]);i=i[can(i,t)]
        if not len(i):continue
        M=paths(i,t);h,l,o,c=M;r=np.arange(len(i));r2,d2,_,_=h2(M,days[t+1:t+LIMIT+1]);a_,b_=h[:,:120]>=1.3*(1-EPS),l[:,:120]<=.9*(1+EPS);ka=np.where(a_.any(1),a_.argmax(1),999);kb=np.where(b_.any(1),b_.argmax(1),999);r1=COST(np.where((kb<=ka)&(kb<999),np.minimum(o[r,np.minimum(kb,119)],.9),np.where(ka<999,1.3,c[:,119])));at=np.full(len(V),-1);at[i]=r
        g=np.r_[np.c_[np.full(len(pick),-1),pick],q[:,:2]];x=at[g[:,1]];g=g[x>=0];x=x[x>=0];out.append(pd.DataFrame(dict(k=g[:,0],t=t,date=days[t],r1=r1[x].astype('float32'),r2=r2[x].astype('float32'),d2=d2[x].astype('int16'))))
    return pd.concat(out,ignore_index=True)
if __name__=='__main__':
    wide();what=sys.argv[1];t0=time.time()
    if what=='signals':signals(sys.argv[2]);print(sys.argv[2],round(time.time()-t0),'秒')
    if what=='run':
        with ProcessPoolExecutor(3) as pool:q=pd.concat(pool.map(work,[(sys.argv[2],k,3) for k in range(3)]),ignore_index=True)
        q.to_pickle(cache/f'brooks_{sys.argv[2]}.pkl');print(sys.argv[2],len(q),round(time.time()-t0),'秒')
    if what=='show':
        names=np.load(cache/'brooks_sig_new.npz')['names'];q=pd.concat([pd.read_pickle(cache/'brooks_old.pkl'),pd.read_pickle(cache/'brooks_new.pkl')],ignore_index=True);q['era']=np.where(q.date<'2011','01–10',np.where(q.date<'2016','11–15','16–22'));b=q[q.k<0].groupby(['era','t']).agg(w1=('r1',lambda v:(v>0).mean()),m1=('r1','mean'),w2=('r2',lambda v:(v>0).mean()),m2=('r2','mean')).reset_index();z=q[q.k>=0].merge(b,on=['era','t']);E=('01–10','11–15','16–22');o=[]
        for k,g in z.groupby('k'):
            r=dict(訊號=names[k])
            for e in E:
                v=g[g.era==e];r[e+'筆數']=len(v)
                for x in '12':w=(v['r'+x]>0).mean();r.update({f'{e}{x}勝率':w*100,f'{e}{x}均值':v['r'+x].mean()*100,f'{e}{x}勝率差':(w-v['w'+x].mean())*100,f'{e}{x}均值差':(v['r'+x].mean()-v['m'+x].mean())*100})
            o.append(r)
        y=pd.DataFrame(o);c=q[q.k<0].groupby('era').agg(n=('r1','size'),a勝率=('r1',lambda v:(v>0).mean()*100),a均值=('r1',lambda v:v.mean()*100),b勝率=('r2',lambda v:(v>0).mean()*100),b均值=('r2',lambda v:v.mean()*100));print('對照：隨機股票');print(c.round(1).to_string())
        for x,nm in (('1','停利30／停損10／120日'),('2','H2 出場')):y['耐用'+x]=[all(r[f'{e}筆數']>=200 and r[f'{e}{x}勝率差']>=3 and r[f'{e}{x}均值差']>=0 for e in E) for _,r in y.iterrows()];print('\n'+nm);print(y.sort_values('16–22'+x+'勝率差',ascending=False)[['訊號']+[e+'筆數' for e in E]+[f'{e}{x}{k}' for k in ('勝率','均值','勝率差','均值差') for e in E]+['耐用'+x]].round(1).to_string(index=False))
        y.to_csv(OUT/'brooks_signals_eras.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
