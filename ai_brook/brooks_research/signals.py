"""Daily close signals. Axis 0 = stock, axis 1 = market session."""
from pathlib import Path
import numpy as np
import pandas as pd
root=Path(__file__).resolve().parent
cache=root/'cache'
index=pd.read_csv(cache/'index.csv')
dates=index.trade_date.to_numpy()
codes=np.load(cache/'codes.npy')
bars=np.load(cache/'bars.npy',mmap_mode='r')
m=index.close.to_numpy()
def lag(x,n=1):
    a=np.roll(x,n,axis=-1)
    a[...,:n]=False if x.dtype==bool else np.nan
    return a
def roll(x,n,k='mean'):
    return getattr(pd.DataFrame(x.T).rolling(n),k)().to_numpy().T
def hi(x,n):return roll(x,n,'max')
def lo(x,n):return roll(x,n,'min')
def ema(x,n):
    return pd.DataFrame(x.T).ewm(span=n,adjust=False,min_periods=n).mean().to_numpy().T
bull=m>pd.Series(m).rolling(60).mean().to_numpy()
panic=(m/lag(m,5)<.95)|(m/lag(m)<.975)
def compute(a):
    o,h,l,c,v,amt,f=a.transpose(1,0,2)
    raw=c
    o,h,l,c=[x*f for x in [o,h,l,c]]
    prev=lag(c)
    avg=roll(amt,20)
    valid=(lo(np.isfinite(c),125)>0)&(avg>=2e7)&(raw>=10)&(h>l)&(hi(abs(c/prev-1),60)<=.105)
    e=ema(c,20)
    slow=roll(c,60)
    atr=roll(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev))),14)
    pos=(c-l)/np.maximum(h-l,1e-9)
    up=(c>o)&(pos>=.65)
    rising=(e>lag(e,5))&(e>slow)&(slow>lag(slow,10))
    ph=lag(hi(h,20))
    pl=lag(lo(l,20))
    down5=c/lag(c,5)-1
    b20=lag(roll(v,20))
    near=(l<=1.02*e)&(c>=e)
    breakout=(c>ph)&up&((c-o)>.65*atr)
    # Last completed breakout's level, carried forward only 8 bars.
    level=pd.DataFrame(np.where(breakout,ph,np.nan).T).ffill(limit=7).to_numpy().T
    level=lag(level)
    # H2 proxy: lower highs interrupted by one higher high, then another dip and turn.
    swing=(h>lag(h))&(lag(h)<=lag(h,2))
    second=swing&(roll(lag(swing),6,'sum')==1)&(h<ph)&(lo(l,5)<=e*1.02)
    bottom=(l<pl)&(c>pl)&(c<pl+(ph-pl)*.4)
    rangebound=(abs(slow/lag(slow,15)-1)<.045)&(ph/pl>1.10)
    deep=(c/ph<=.85)&(c<e)&(l<=lag(lo(l,10)))
    # Prior 20-day low, upswing and retest, approximated with non-overlapping windows.
    floor=lag(lo(l,20),8)
    bounce=lag(hi(h,6),2)
    retest=(lag(c,28)>floor*1.1)&(bounce>floor*1.08)&(lag(hi(c/e,6),2)>1)&(l>=floor*.99)&(l<=floor*1.05)&(l<=lag(lo(l,3)))
    sets={
      'H2':rising&second&up,
      'GAP20':(lag(lo(l/e,20))>1)&(l<=e)&(c>e)&up,
      'EMA':rising&near&up&(lag(c)>lag(e))&(lag(l)>lag(e)),
      'BO':breakout&(v>=b20*1.5),
      'BOP':(abs(l/level-1)<=.02)&(c>level)&up&(e>slow),
      'TR':bottom&rangebound&up,
      'MTR':retest&up,
      'HV':(prev<lag(e))&(prev/lag(c,21)<.88)&(v>=5*b20)&up,
      'CLX':deep&(down5<=-.08)&(pos>=.55)&(v>=b20*1.5),
      'WASH':deep&(down5<=-.08)&(pos>=.55),
      'FLUSH':deep&(down5<=-.10)&(pos<.55)&(v>=1.5*b20),
      'PANIC':(c/ph<=.87)&(down5<=-.08)&panic,
      'RECLAIM':lag(deep)&up&(c>lag(h)),
      'FLAG':(lag(c,5)/lag(c,25)>1.20)&(down5<=-.05)&(c>slow)&(pos>.5),
      'PULL':(lag(c,5)/lag(c,25)>1.15)&(down5<=-.08)&(c>slow),
      'LOW':(c/ph<=.85)&(down5<=-.08)&(c<e),
      'TREND':rising&near&(l<=lag(lo(l,5))),
    }
    return {k:x&valid for k,x in sets.items()},avg,atr/c,valid
def generate():
    batches=[]
    for i in range(0,len(codes),80):
        sets,avg,vol,valid=compute(bars[i:i+80])
        for name,mask in sets.items():
            r,t=np.nonzero(mask)
            batches.append(pd.DataFrame(dict(rule=name,i=i+r,t=t,amount=avg[r,t],atr=vol[r,t])))
    df=pd.concat(batches,ignore_index=True)
    df.to_pickle(cache/'signals.pkl')
    print(df.groupby('rule').size())
if __name__=='__main__':generate()
