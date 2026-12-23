"""First-hit days for every profit target and stop, so any exit can be scored without replaying prices."""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
import numpy as np,pandas as pd
from concurrent.futures import ProcessPoolExecutor
TP=[10,15,20,25,30,40,50];SL=[20,30,40];DAYS=[120,240,360,480,720];NONE=9999
def first(hit):return np.where(hit.any(axis=1),hit.argmax(axis=1)+1,NONE)
def table(i,t):
    """One row per filled stock. Days count from the session after the signal."""
    from goal_trail_near import matrix,fill,close,n
    H=min(720,n-1-t);i=np.asarray(i);e,u=fill(i,t);i=i[u>0];h,l,o,c=matrix(i,t,H);r=np.arange(len(i));d=dict(i=i,t=t,horizon=H)
    for p in TP:d[f'tp{p}']=first(h>=1+p/100)
    for s in SL:
        k=first(l<=1-s/100);j=np.minimum(k,H)-1;d[f'sl{s}']=k;d[f'slpx{s}']=np.where(k<NONE,np.minimum(o[r,j],1-s/100),np.nan)
    low=np.fmin.accumulate(np.where(np.isfinite(l),l,np.inf),axis=1)
    for D in DAYS:d[f'c{D}']=c[:,D-1] if D<=H else np.nan;d[f'low{D}']=low[:,min(D,H)-1]
    return pd.DataFrame(d)
def score(p,tp,sl,D):
    """Net return, exit day and outcome for one exit setting. Rows without a full horizon are missing."""
    k=p[f'tp{tp}'].to_numpy();c=p[f'c{D}'].to_numpy();win=k<=D;price=np.where(win,1+tp/100,c);day=np.where(win,k,D);why=np.where(win,1,0)
    if sl:
        s=p[f'sl{sl}'].to_numpy();x=(s<=D)&(s<=k);price=np.where(x,p[f'slpx{sl}'],price);day=np.where(x,s,day);why=np.where(x,-1,why)
    r=price*.999/1.001-1-.006;r=np.where(p.horizon.to_numpy()>=D,r,np.nan);return r,day,why
def part(ts):
    from goal_lib import ok
    return pd.concat([table(np.flatnonzero(ok[:,t]),t) for t in ts],ignore_index=True)
if __name__=='__main__':
    from goal_data import dates,cache
    m=pd.Series(dates).str[:7];ends=[int(k) for k in m.index[m.ne(m.shift(-1))] if 250<=k<len(dates)-121]
    with ProcessPoolExecutor(3) as pool:p=pd.concat(pool.map(part,[ends[k::3] for k in range(3)]),ignore_index=True).sort_values(['t','i']).reset_index(drop=True)
    p.to_pickle(cache/'goal_paths.pkl');print('月數',len(ends),'列數',len(p),dates[ends[0]],dates[ends[-1]])
    for tp in (20,50):
        r,d,_=score(p,tp,0,720);g=np.isfinite(r);print(f'全部股票 漲{tp}%賣 最長720日',round((r[g]>0).mean()*100,1),round(r[g].mean()*100,1),'平均天數',round(d[g].mean()))
