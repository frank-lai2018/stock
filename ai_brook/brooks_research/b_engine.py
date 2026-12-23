"""Daily exit simulation for A and B comparisons. Times are TWSE session indices."""
from engine import bars,dates,codes,cache,root,simulate,tick,lag,roll
import numpy as np
import pandas as pd
OUT=root/'b_exits'
OUT.mkdir(exist_ok=True)
FIXED={'A40':(8,12,40),'A80':(12,18,80),'B1':(20,8,120),'B2':(30,10,120),'B3':(50,12,120)}
STOPS={'B4':8,'B5':10,'B6':10,'B7':8,'B8':10}
RULES=[*FIXED,*STOPS]
def levels(low):
    """At close t the swing at t-2 is knowable. Use the most recent in 30 confirmations."""
    mid=lag(low,2)
    pivot=(mid<lag(low,3))&(mid<lag(low,4))&(mid<=lag(low))&(mid<=low)
    known=pd.DataFrame(np.where(pivot,mid,np.nan).T).ffill(limit=29).to_numpy().T
    return lag(known)
def features(src=bars):
    o,h,l,c=[src[:,k]*src[:,6] for k in range(4)]
    out={}
    for n in [10,20]:
        avg=roll(c,n)
        out['B4' if n==10 else 'B5']=(c<avg-1e-9)&(lag(c)>=lag(avg)-1e-9)
    piv=levels(l)
    out['B8']=(c<piv-1e-9)&(((c<o)&(c<=l+(h-l)/3+1e-9))|(lag(c)<piv-1e-9))
    return out
def dynamic(i,t,end,rule,signals,src=bars):
    """Pending close decisions fill at the next tradable open. High-water mark lags one bar."""
    b=t+1
    buy=src[i,0,b]*src[i,6,b]
    gap=buy/(src[i,3,t]*src[i,6,t])-1
    ok=np.isfinite(gap)&(abs(gap)<.095)
    n=len(i)
    active=ok.copy()
    out=np.full(n,end,int)
    why=np.full(n,'open',dtype='<U14')
    final=np.full(n,np.nan)
    pending=np.full(n,'',dtype='<U14')
    halfday=np.full(n,-1,int)
    halfprice=np.full(n,np.nan)
    peak=buy.copy()
    target,loss,maxday=FIXED[rule] if rule in FIXED else (15,STOPS[rule],120)
    floor=buy*(1-loss*.01)
    for j in range(end-b.min()):
        ix=np.flatnonzero(active&(b+j<end))
        if not ix.size:break
        u=b[ix]+j
        s=i[ix]
        o,h,l,c,_,_,f=src[s,:,u].T
        ref=src[s,3,u-1]*src[s,6,u-1]/f
        can=np.isfinite(o)&~((h==l)&(o<=ref*.905))
        due=j+1>=maxday
        wait=pending[ix]!=''
        protect=floor[ix]
        trail=(rule=='B6')|((rule=='B7')&(halfday[ix]>=0))
        limit=np.where(trail,np.maximum(protect,peak[ix]*.9),protect)/f
        limit=np.round(np.floor(limit/tick(limit)+1e-8)*tick(limit),2)
        stop=l<=limit
        # If the open already reaches the half-sale limit, it precedes an intraday stop.
        if rule=='B7' or rule in FIXED:
            tp=buy[ix]*(1+target*.01)/f
            tp=np.round(np.ceil(tp/tick(tp)-1e-8)*tick(tp),2)
        if rule=='B7':
            half=can&~wait&(halfday[ix]<0)&((o>=tp)|(~stop&(h>=tp)))
            halfday[ix[half]]=u[half]
            halfprice[ix[half]]=tp[half]*f[half]
        stopname=np.where(trail&(peak[ix]*.9>protect),'trailing','stop')
        done=can&(wait|stop|due)
        price=np.where(wait,o,np.where(stop,np.minimum(o,limit),c))
        reason=np.where(wait,pending[ix],np.where(stop,stopname,'time'))
        if rule in FIXED:
            profit=can&~wait&((o>=tp)|(~stop&(h>=tp)))
            done|=profit
            price[profit]=tp[profit]
            reason[profit]='target'
        out[ix[done]]=u[done]
        final[ix[done]]=(price*f)[done]
        why[ix[done]]=reason[done]
        active[ix[done]]=False
        blocked=~can&(stop|due|wait)
        pending[ix[blocked]]='deferred'
        if rule in signals:
            trigger=signals[rule][s,u]&~done&~blocked
            pending[ix[trigger]]={'B4':'ma10','B5':'ma20','B8':'structure'}[rule]
        peak[ix]=np.fmax(peak[ix],h*f)
    gross=np.where(halfday>=0,(halfprice+final)/2,final)/buy
    ret=gross*.999/1.001-1-.006
    return pd.DataFrame(dict(id=i*len(dates)+t,entry=b,exit=out,ret=ret,reason=why,gap=gap,ok=ok,
                             halfday=halfday,halfprice=halfprice,final=final))
def fills(g,rule,signals):
    i,t=g.i.to_numpy(),g.t.to_numpy()
    z=dynamic(i,t,len(dates),rule,signals)
    assert not (z.ok&z.ret.isna()).any()
    return g.merge(z,on='id',validate='one_to_one')
def generate():
    g=pd.read_pickle(cache/'factor_features.pkl')
    g=g[(g.t>=dates.searchsorted('2016'))&(g.t<len(dates)-122)].copy()
    sig=features()
    for rule in RULES:
        x=fills(g,rule,sig)
        x.to_pickle(cache/('exit_'+rule+'.pkl'))
        print(rule,len(x),int(x.ok.sum()),int((x.halfday>=0).sum()),flush=True)
if __name__=='__main__':generate()
