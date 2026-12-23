from engine import *
from swing import groups
CASES={'A':('pressure_steady',(10,10,60)), 'A40':('pressure_steady',(8,12,40)),
       'A60':('pressure_steady',(10,15,60)),'A80':('pressure_steady',(12,18,80)),
       'B':('break_stable',(12,18,80)), 'C':('PANIC',(6,10,20))}
def pools():
    fn=cache/'base.npy'
    if not fn.exists():
        pool=np.zeros((len(codes),len(dates)),np.int8)
        for j in range(0,len(codes),100):
            a=bars[j:j+100]
            o,h,l,c,v,amt,f=a.transpose(1,0,2)
            raw=c
            h,l,c=[x*f for x in [h,l,c]]
            prev=lag(c)
            valid=(lo(np.isfinite(c),125)>0)&(roll(amt,20)>=2e7)&(raw>=10)&(h>l)&(hi(abs(c/prev-1),60)<=.105)
            atr=roll(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev))),14)
            pool[j:j+len(a)]=valid.astype(np.int8)*(1+(atr/c<=.035).astype(np.int8))
        np.save(fn,pool)
    return np.load(fn)
def control(x,cfg,end,threshold):
    pool=pools()
    times=x.t.unique()
    i,j=np.nonzero(pool[:,times]>=threshold)
    t=times[j]
    r=simulate(i,t,end,*cfg)
    r['t']=t
    return r.groupby('t').ret.mean()
def ci(x):
    months=[d[:7] for d in dates[x.t]]
    z=pd.DataFrame(dict(mon=months,win=(x.ret.to_numpy()>0),ret=x.ret.to_numpy()*100,excess=(x.ret-x.base).to_numpy()*100,n=1))
    a=z.groupby('mon').sum().to_numpy()
    rng=np.random.default_rng(2812)
    res=a[rng.integers(0,len(a),(5000,len(a)))].sum(axis=1)
    limits=np.percentile(res[:,:3]/res[:,3:]*[100,1,1],[2.5,97.5],axis=0)
    return {k+lab:limits[r,j] for j,k in enumerate(['win','mean','excess']) for r,lab in enumerate(['_lo','_hi'])}
def universe(phase,case,buffer=None):
    name,cfg=CASES[case]
    df,end=load(phase,buffer if buffer else (32 if case=='C' else 82))
    if case=='C':return df[df.rule==name],end
    return next(g for k,g in groups(df) if k==name),end
def details(phase,case,control_on=True):
    cfg=CASES[case][1]
    g,end=universe(phase,case)
    cap=3 if case=='C' else 2
    all_trades=single(g,cfg,end)
    x=select(all_trades,cap,10)
    x['base']=x.t.map(control(x,cfg,end,1 if case=='C' else 2)) if control_on else 0.
    x['stock_id']=codes[x.i]
    x['phase']=phase
    x['case']=case
    x['signal_date']=dates[x.t]
    x['entry_date']=dates[x.entry]
    x['exit_date']=[dates[t] if t<end else '' for t in x.exit]
    x['entry_raw']=bars[x.i,0,x.entry]
    x['exit_raw']=(1+x.ret+.006)*1.001/.999*x.entry_raw*bars[x.i,6,x.entry]/bars[x.i,6,np.minimum(x.exit,end-1)]
    x['hold']=x.exit-x.entry+1
    x['index_return']=m[np.minimum(x.exit,end-1)]/m[x.t]-1
    x['year']=[d[:4] for d in x.signal_date]
    jumps=[]
    for a in x.itertuples():
        c=bars[a.i,3,a.t:a.exit+1]*bars[a.i,6,a.t:a.exit+1]
        jumps.append((abs(c[1:]/c[:-1]-1)>.105).any())
    x['jump']=jumps
    rows=[]
    def append(k,z):
        rows.append(dict(phase=phase,case=case,variant=k,**stats(z)))
    append('standard',x)
    rows[0].update(base=x.base.mean()*100,excess=(x.ret-x.base).mean()*100,index=x.index_return.mean()*100,
        winners=x.loc[x.ret>0,'ret'].mean()*100,losers=x.loc[x.ret<=0,'ret'].mean()*100,avg_hold=x.hold.mean(),
        unique=x.i.nunique(),jumps=x.jump.sum(),**ci(x.dropna(subset=['ret'])))
    for yr,z in x.groupby('year'):append(yr,z)
    append('uncapped',select(all_trades))
    append('extra_40bp',x.assign(ret=x.ret-.004))
    if phase=='test':
        append('delay',select(single(g,cfg,end,delay=2),cap,10))
        append('no_jump',x[~x.jump])
        append('one_daily',select(all_trades,1,10))
        append('three_daily',select(all_trades,3,10))
    return rows,x
if __name__=='__main__':
    rows=[]
    trades=[]
    for phase in PHASES:
        for case in CASES:
            rr,x=details(phase,case)
            rows+=rr
            trades.append(x)
            print(phase,case,stats(x),flush=True)
    pd.DataFrame(rows).to_csv(root/'evaluation.csv',index=False)
    pd.concat(trades,ignore_index=True).to_csv(root/'trades.csv',index=False)
