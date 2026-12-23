"""E1, H2 and C1 side by side since 2011, and fixed mixes of the three.

Usage: python goal_mix.py
"""
from goal_h2_sim import *
from goal_h2_etf import etf,cycle
from goal_c1 import account,triggers,index,ma60,chosen,factors,CASES
if __name__=='__main__':
    wide();A,look,first,z=modern();cal=[str(d) for d in dates];s=int(np.searchsorted(dates,'2011-01-28'));e=len(cal)-1;w=span(cal[s],cal[e]);n=len(cal)
    h=run(A,{t:v for t,v in look.items() if t>=s},first,cal,'H2',20,40,s,e)[0]
    q=etf('0050');nav,T,k0=cycle(q.d.tolist(),*(q[k].to_numpy() for k in 'ohlc'),cal[s]);x=pd.Series(nav,index=q.d.iloc[k0:]).reindex(cal[s:]).ffill().to_numpy();hold=(q.set_index('d').c/q.set_index('d').c[cal[s]]).reindex(cal[s:]).ffill().to_numpy()
    S=[u for u in (next((u for u in range(t,n-1) if index[u]>ma60[u]),None) for t in triggers(.25) if t>=s) if u];legs=[];busy=[]
    for t in S:
        i=chosen(factors(t),CASES['大型低淨值比']);L=min(H,n-1-t);M=new_paths(i,t,L);r,d,_,_=play(*M,CURVES['固定30']);W=max(0,1.-sum(v for k,v in busy if k>t))/len(r)
        for k in range(len(r)):m=COST(M[3][k,:d[k]]);m[-1]=r[k];legs.append((t+1,np.diff(np.nan_to_num(m),prepend=0.),W));busy.append((t+1+d[k],W))
    c=account(legs,s)[0];step=lambda v:np.r_[0.,v[1:]/v[:-1]-1];N={'E1':step(x),'H2':step(h),'C1':step(c)};o=[];print('C1 進場',[cal[t] for t in S]);print('日報酬相關',pd.DataFrame(N).corr().round(2).to_string())
    for a in ((100,0,0),(0,100,0),(0,0,100),(50,50,0),(70,30,0),(60,0,40),(40,30,30),(50,25,25)):v=np.cumprod(1+sum(p/100*N[k] for p,k in zip(a,N)));o.append(dict(E1=a[0],H2=a[1],C1=a[2],年化=yearly(v,w),最大回撤=deepest(v),期末=v[-1]*1e6))
    o.append(dict(E1='一直抱著 0050',年化=yearly(hold,w),最大回撤=deepest(hold),期末=hold[-1]*1e6));t=pd.DataFrame(o);t['年化／回撤']=t.年化/t.最大回撤.abs();print(t.round(2).to_string(index=False));t.to_csv(OUT/'mix.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
