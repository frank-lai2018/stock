"""Is the +50% / -25% / 720 session trailing exit a plateau or a lucky point?"""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
from goal_hold import *
def matrix(i,t,H):
    """Entry-relative high, low, open and close paths for every filled stock, sessions on axis 1."""
    e,u=fill(i,t);k=np.flatnonzero(u>0);i=np.asarray(i)[k];days=np.arange(t+1,t+H+1);live=days[None]>=u[k][:,None]
    g=lambda x:np.where(live,x[i][:,days]/e[k][:,None],np.nan)
    c=pd.DataFrame(g(close)).ffill(axis=1).to_numpy()   # a suspended stock keeps its last price
    return tuple(np.where(np.isfinite(v),v,c) for v in (g(P['high']),g(P['low']),g(P['open'])))+(c,)
def trail(M,up,back):
    h,l,o,c=M;peak=np.fmax.accumulate(np.where(np.isfinite(h),h,-np.inf),axis=1);before=np.c_[np.full(len(h),-np.inf),peak[:,:-1]]
    hit=(before>=1+up)&(l<=before*(1-back));j=np.where(hit.any(axis=1),hit.argmax(axis=1),h.shape[1]-1);r=np.arange(len(h));px=np.where(hit.any(axis=1),np.minimum(o[r,j],before[r,j]*(1-back)),c[r,j])
    return COST(px),j+1
if __name__=='__main__':
    E=[t for t in triggers(.25) if t+720<n];C=[next(u for u in range(t,n) if index[u]>ma60[u]) for t in E];rows=[]
    for mode,S in (('觸發就買',E),('站上60日線',C)):
        for t in S:
            x=factors(t)
            for pool,i in (('20檔',chosen(x,CASES['大型低淨值比'])),('全部',x.i.to_numpy())):
                full=matrix(i,t,min(960,n-1-t))
                if t==S[0] and pool=='20檔':
                    a=np.sort(trail(tuple(m[:,:720] for m in full),.5,.25)[0]);b=np.sort(outcome2(i,t,'trail',720)[0]);b=b[np.isfinite(b)];assert len(a)-len(b)<=1 and (len(a)!=len(b) or np.allclose(a,b,atol=1e-6))
                for H in (480,600,720,960):
                    if t+H>=n:continue
                    M=tuple(m[:,:H] for m in full)
                    for up in (.3,.4,.5,.6,.8,1.):
                        for back in (.15,.2,.25,.3,.35):
                            r,d=trail(M,up,back);rows.append(dict(mode=mode,crash=dates[t][:4],pool=pool,hold=H,up=up,back=back,win=(r>0).mean()*100,mean=r.mean()*100,days=d.mean()))
    z=pd.DataFrame(rows);z.to_csv(OUT/'trail_neighbours.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
    assert z[['win','mean']].notna().all().all()
    g=z.groupby(['mode','pool','hold','up','back']).agg(win=('win','mean'),mean=('mean','mean'),low=('win','min'),lowmean=('mean','min'),k=('win','size')).reset_index();g['ok']=(g.win>=80)&(g['mean']>=50)
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',220)
    print('每格達標組數（共30組）');print(g.groupby(['mode','pool','hold']).ok.sum().unstack().to_string())
    for mode,pool in (('觸發就買','20檔'),('觸發就買','全部'),('站上60日線','20檔')):
        q=g[(g['mode']==mode)&(g.pool==pool)&(g.hold==720)].assign(v=lambda a:a.win.round(0).astype(int).astype(str)+'% '+a['mean'].round(0).astype(int).map('{:+d}%'.format));print(f'\n{mode} {pool} 最長720日，列=啟動漲幅 欄=回落');print(q.pivot(index='up',columns='back',values='v').to_string())
