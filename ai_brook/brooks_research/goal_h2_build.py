"""Every exit schedule and fundamentals stop for every eligible stock and month end. About 20 seconds."""
import time
from concurrent.futures import ProcessPoolExecutor
from goal_steps import *
from goal_data import cache,dates
STOPS=['無','EPS轉負','營收衰退','任一'];n=len(dates)
_m=pd.Series(dates).str[:7];MONTHS=_m.index[_m.ne(_m.shift(-1))].to_numpy()[:-1]   # the last session is not a finished month
def known():
    """Trailing EPS and three-month revenue growth as published by each month end. Rows: month, columns: stock."""
    from goal_lib import Q,R,codes
    day=np.array([dates[k] for k in MONTHS]);out=[]
    for frame,col in ((Q,'eps4'),(R,'yoy3')):
        a=np.full((len(day),len(codes)),np.nan);g={k:(v.available_date.astype(str).to_numpy(),v[col].to_numpy(float)) for k,v in frame.groupby('stock_id')}
        for j,c in enumerate(codes):
            if c in g:d,v=g[c];k=np.searchsorted(d,day,side='right')-1;a[:,j]=np.where(k>=0,v[np.maximum(k,0)],np.nan)
        out.append(a)
    return out
def part(ts):
    from goal_lib import ok,fill
    E,Y=np.load(cache/'better_known.npy');out=[]
    for t in ts:
        L=min(H,n-1-t);i=np.flatnonzero(ok[:,t]);_,u=fill(i,t);k=u>0;i,u=i[k],u[k];h,l,o,c=new_paths(i,t,L);r=np.arange(len(i));d=dict(i=i,t=t,L=L)
        # Month ends inside the holding window at a paper loss, sold at the next open.
        w=np.flatnonzero((MONTHS>t)&(MONTHS<t+L));col=MONTHS[w]-t-1;under=(c[:,col]<1)&(MONTHS[w][None]>=u[:,None]);bad={'EPS轉負':E[w][:,i].T<0,'營收衰退':Y[w][:,i].T<-.15};bad['任一']=bad['EPS轉負']|bad['營收衰退'];cut={}
        for s,b in bad.items():
            b=b&under;a=b.any(axis=1) if len(w) else np.zeros(len(i),bool);cut[s]=np.where(a,col[b.argmax(axis=1)]+1,10**6) if len(w) else np.full(len(i),10**6)
        for name,g in CURVES.items():
            x,j,_,won=play(h,l,o,c,g);j=j-1
            for s in STOPS:
                if s=='無':v,q,y=x,j,np.where(won,1,0 if L>=H else 2)
                else:z=cut[s]<=j;q=np.where(z,np.minimum(cut[s],L-1),j);v=np.where(z,COST(o[r,q]),x);y=np.where(z,-1,0)
                d[f'r|{name}|{s}']=v.astype('float32');d[f'd|{name}|{s}']=(q+1).astype('int16');d[f'y|{name}|{s}']=y.astype('int8')
        out.append(pd.DataFrame(d))
    return pd.concat(out,ignore_index=True)
def load():
    """Factors to the latest month end joined with every exit, and the H1 score."""
    from goal_h1_final import full_panel
    from goal_highwin import ranks
    p=full_panel().merge(pd.read_pickle(cache/'goal_better.pkl'),on=['i','t'],validate='one_to_one').sort_values(['t','i']).reset_index(drop=True);R=ranks(p);return p.assign(s=R['離高點跌幅小']+R['波動低']).copy(),R
if __name__=='__main__':
    t0=time.time();from goal_h1_final import full_panel
    from goal_lib import Q,R,last
    from goal_paths import score
    E,Y=known();k=100;assert np.allclose(E[k],last(Q,dates[MONTHS[k]]).eps4.to_numpy(float),equal_nan=True) and np.allclose(Y[k],last(R,dates[MONTHS[k]]).yoy3.to_numpy(float),equal_nan=True);np.save(cache/'better_known.npy',np.stack([E,Y]))
    p=full_panel();ts=[int(t) for t in sorted(p.t.unique())]
    with ProcessPoolExecutor(3) as pool:z=pd.concat(pool.map(part,[ts[k::3] for k in range(3)]),ignore_index=True)
    z.to_pickle(cache/'goal_better.pkl');a=p.merge(z[['i','t','r|固定30|無']],on=['i','t']);f=a.horizon>=H;old=score(a,30,0,H)[0];gap=np.abs(old-a['r|固定30|無'])[f]>1e-5;print('列數',len(z),'與舊出場表的固定30%比對，不同',int(gap.sum()),'筆／',int(f.sum()),round(time.time()-t0),'秒')
