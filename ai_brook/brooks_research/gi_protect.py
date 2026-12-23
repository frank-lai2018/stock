"""Exit overlay study on the existing B3 / sector + trust basis signal snapshot."""
from gi_grid import np,pd,root,bars,dates,signals,split,select,describe,replay,product
from engine import tick

OUT=root/'gi_protect'
OUT.mkdir(exist_ok=True)
TRAILS=[(0,0),*product([20,30,40],[10,15,20])]
BREAKS=[0,10,20,30]
PARTS=[0,20,30,40]
BASE='T0-0_P0_B0'
KEY=['phase','pool','rule']
contexts=[('train','expanded'),('validation','expanded'),('test','expanded'),('continuous','expanded')]
def name(t,w,p,b):return f'T{t}-{w}_P{p}_B{b}'
def sample(t,w,p,b):return (t,w) in [(0,0),(30,15)] and p in (0,30) and b in (0,20)
def quote(x,up=False):
    unit=tick(x)
    return np.round((np.ceil(x/unit-1e-8) if up else np.floor(x/unit+1e-8))*unit,2)
def exits(d,t,w,b,src=bars,cap=80,parts=PARTS):
    # Selling a half does not affect the final stop, expiry, ranking or slot occupancy.
    i=d.i.to_numpy();day=d.entry.to_numpy()
    buy=src[i,0,day]*src[i,6,day]
    n=len(i);live=d.ok.to_numpy().copy();peak=buy.copy()
    out=np.full(n,src.shape[-1],int);final=np.full(n,np.nan)
    why=np.full(n,'open',dtype='<U12');wait=np.zeros(n,bool)
    halfday=np.full((n,len(parts)-1),-1,int);halfprice=np.full((n,len(parts)-1),np.nan)
    for j in range(src.shape[-1]-day.min()):
        ix=np.flatnonzero(live)
        if not len(ix):break
        k=i[ix];u=day[ix]+j
        assert u.max()<src.shape[-1]
        o,h,l,c,_,_,f=src[k,:,u].T
        can=np.isfinite(o)&~((h==l)&(o<=.905*(src[k,3,u-1]*src[k,6,u-1]/f)))
        prev=peak[ix];cost=buy[ix];pending=wait[ix]
        sl=quote(cost*.88/f)
        label=np.full(len(ix),'stop',dtype='<U12')
        if b:
            be=quote(cost*1.006*1.001/.999/f,True)
            mask=(prev>=cost*(1+b*.01))&(be>sl)
            sl[mask]=be[mask];label[mask]='breakeven'
        if t:
            line=quote(prev*(1-w*.01)/f)
            mask=(prev>=cost*(1+t*.01))&(line>sl)
            sl[mask]=line[mask];label[mask]='trailing'
        stop=l<=sl
        tp=quote(cost*(1+cap*.01)/f,True) if cap else np.full(len(ix),np.inf)
        target=(o>=tp)|((h>=tp)&~stop)
        # An opening fill has priority. Ambiguous intraday bars stop first.
        levels=quote(cost[:,None]*(1+np.array(parts[1:])*.01)/f[:,None],True)
        sell=(can&~pending)[:,None]&(halfday[ix]<0)&((o[:,None]>=levels)|((h[:,None]>=levels)&~stop[:,None]))
        y,z=np.nonzero(sell)
        halfday[ix[y],z]=u[y];halfprice[ix[y],z]=levels[y,z]*f[y]
        due=j>=119
        done=can&(pending|stop|target|due)
        price=np.where(pending,o,np.where(target,tp,np.where(stop,np.minimum(o,sl),c)))
        reason=np.where(pending,'deferred',np.where(target,'target',np.where(stop,label,'time')))
        take=ix[done]
        out[take]=u[done];final[take]=(price*f)[done];why[take]=reason[done];live[take]=False
        wait[ix]|=~can&(stop|due)
        peak[ix]=np.fmax(prev,h*f)
    assert not live.any()
    g=d.copy()
    g['exit']=out;g['reason']=why;g['final']=final
    for col,p in enumerate(parts):
        z=g.copy()
        if p:
            z['halfday']=halfday[:,col-1];z['halfprice']=halfprice[:,col-1]
        else:
            z['halfday']=-1;z['halfprice']=np.nan
        gross=np.where(z.halfday>=0,(z.halfprice+final)/2,final)/buy
        z['ret']=gross*.999/1.001-1-.006
        assert not (z.ok&z.ret.isna()).any()
        yield p,z

def run():
    d=signals()
    base=replay(d,80,12)
    same={(phase,pool):select(a,2,10).index for phase,pool,a,_,_ in split(base)}
    rows=[]
    for (t,w),b in product(TRAILS,BREAKS):
        for p,g in exits(d,t,w,b):
            if not (p or t or b):
                for col in ['exit','reason','final','ret','halfday']:
                    pd.testing.assert_series_equal(g[col],base[col],check_dtype=False)
            if not p:chosen={(ph,po):(select(a,2,10).index,start,end) for ph,po,a,start,end in split(g)}
            for (ph,po),(idx,start,end) in chosen.items():
                x=g.loc[idx]
                stats,_,_=describe(x,start,end)
                paired=g.loc[same[ph,po]]
                rows.append(dict(phase=ph,pool=po,rule=name(t,w,p,b),family=('T' if t else '')+('P' if p else '')+('B' if b else '') or 'base',
                    trail=t,draw=w,partial=p,be=b,standard=sample(t,w,p,b),**stats,
                    trailing_n=(x.reason=='trailing').sum(),be_n=(x.reason=='breakeven').sum(),half_n=(x.halfday>=0).sum(),
                    over1=(x.ret>.01).mean()*100,tiny=((x.ret>0)&(x.ret<=.01)).sum(),
                    fixed_win=(paired.ret>0).mean()*100,fixed_mean=paired.ret.mean()*100,shared=len(x.index.intersection(paired.index))))
        if b==BREAKS[-1]:print('complete',t,w,flush=True)
    s=pd.DataFrame(rows)
    assert not s.duplicated(KEY).any() and len(s)==1920
    old=pd.read_csv(root/'gi_exits/summary.csv').query('tp==80 and sl==12').set_index(KEY[:2]).sort_index()
    ref=s.query('rule==@BASE').set_index(KEY[:2]).sort_index()
    for k in ['n','wins','mean','win','profit_ntd','total','mdd','worst','median']:
        assert np.allclose(old[k],ref[k]),k
        s['delta_'+k]=s[k]-s.join(ref[k].rename('prior'),on=KEY[:2]).prior
    s['passes']=(s.win>=60)&(s['mean']>=10)
    # Each family is shortlisted on the early sample, before consulting later data.
    a=s.query("phase=='train' and pool=='expanded' and win>=60").sort_values(['mean','mdd','rule'],ascending=[False,False,True])
    s['early_pick']=s.rule.isin(a.drop_duplicates('family').rule)
    s.to_csv(OUT/'summary.csv',index=False,encoding='utf-8-sig')
    print('baselines matched',len(ref))
    print(s.query("pool=='expanded' and phase=='continuous' and standard")[['rule','n','win','mean','over1','profit_ntd','mdd']].round(3).to_string(index=False))
if __name__=='__main__':run()
