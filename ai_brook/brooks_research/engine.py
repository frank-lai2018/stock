"""Event study. All times are offsets on the TWSE session calendar."""
from signals import *
PHASES={'train':('2016','2021'),'validation':('2021','2024'),'test':('2024','2027')}
EXITS=[(4,8,15),(5,8,20),(6,10,20),(8,8,20),(10,8,20),(4,10,20),(6,12,30)]
def load(phase,buffer=32):
    start,end=PHASES[phase]
    t0,t1=dates.searchsorted([start,end])
    df=pd.read_pickle(cache/'signals.pkl')
    df=df[(df.t>=t0)&(df.t<t1-buffer)].copy()
    df['id']=df.i*len(dates)+df.t
    return df,t1
def tick(x):
    return np.select([x<10,x<50,x<100,x<500,x<1000],[.01,.05,.1,.5,1.],default=5.)
def simulate(i,t,end,take,loss,days,delay=1,src=bars):
    b=t+delay
    def quote(k,j):return src[i,k,j]*src[i,6,j]
    buy=quote(0,b)
    gap=buy/quote(3,b-1)-1
    ok=np.isfinite(gap)&(abs(gap)<.095)
    pending=np.zeros(len(i),bool)
    sell=np.full(len(i),np.nan)
    out=np.full(len(i),end,int)
    why=np.full(len(i),'open',dtype='<U8')
    live=ok.copy()
    for j in range(end-b.min()):
        u=b+j
        live &= u<end
        if not live.any():break
        ix=np.flatnonzero(live)
        u=u[ix]
        a=src[i[ix],:,u]
        f=a[:,6]
        o,h,l,c=a[:,:4].T
        ref=src[i[ix],3,u-1]*src[i[ix],6,u-1]/f
        # Suspensions and near-limit locked losses: keep an outstanding sell order.
        can=np.isfinite(o)&~((h==l)&(o<=ref*.905))
        tp=buy[ix]*(1+take/100)/f
        sl=buy[ix]*(1-loss/100)/f
        tp=np.ceil(tp/tick(tp)-1e-8)*tick(tp)
        sl=np.floor(sl/tick(sl)+1e-8)*tick(sl)
        stop=l<=sl
        target=h>=tp
        due=(j+1>=days)
        wait=pending[ix]
        hit=can&(wait|stop|target|due)
        # A gap through the target precedes any intraday low. No price improvement on profits.
        win=(o>=tp)|(target&~stop)
        price=np.where(wait,o,np.where(win,tp,np.where(stop,np.minimum(sl,o),c)))
        reason=np.where(wait,'deferred',np.where(win,'target',np.where(stop,'stop','time')))
        done=ix[hit]
        sell[done]=(price*f)[hit]
        out[done]=u[hit]
        why[done]=reason[hit]
        live[done]=False
        pending[ix]|=(~can)&(stop|due)
    ret=sell*.999/(buy*1.001)-1-.006
    return pd.DataFrame(dict(id=i*len(dates)+t,entry=b,exit=out,ret=ret,reason=why,gap=gap,ok=ok))
def single(df,config,end,delay=1):
    u=df.drop_duplicates('id')
    s=simulate(u.i.to_numpy(),u.t.to_numpy(),end,*config,delay=delay)
    return df.merge(s,on='id',validate='many_to_one')
def select(df,cap=0,slots=0):
    d=df.sort_values(['t','amount','i'],ascending=[True,False,True])
    busy=np.zeros(len(codes),int)
    keep=[]
    last=-1
    held=[]
    for idx,i,t,b,x,ok in d[['i','t','entry','exit','ok']].itertuples(index=True,name=None):
        if last!=t:
            last=t
            used=0
            held=[j for j in held if j>t]
            room=slots-len(held) if slots else 10**6
        if t<busy[i] or used>=room or (cap and used>=cap):continue
        used+=1
        if not ok:continue
        keep.append(idx)
        busy[i]=x
        if slots:held.append(x)
    return d.loc[keep].copy()
def stats(x):
    r=x.ret.dropna()
    return dict(n=len(r),wins=int((r>0).sum()),win=(r>0).mean()*100,mean=r.mean()*100,
                pf=r[r>0].sum()/max(1e-9,-r[r<0].sum()),days=x.t.nunique(),open=x.ret.isna().sum())
def grid(phase):
    df,end=load(phase)
    rows=[]
    for cfg in EXITS:
        z=single(df,cfg,end)
        for k,g in z.groupby('rule'):
            for cap in [0,3]:
                x=select(g,cap,10 if cap else 0)
                rows.append(dict(rule=k,cap=cap,config=str(cfg),**stats(x)))
    summary=pd.DataFrame(rows)
    summary.to_csv(root/(phase+'.csv'),index=False)
    print(summary.query("cap==3 and n>=60").sort_values('mean',ascending=False).drop_duplicates('rule').round(2).to_string(index=False))
if __name__=='__main__':
    import sys
    grid(sys.argv[1])
