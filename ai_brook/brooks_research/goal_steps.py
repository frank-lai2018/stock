"""H2 exits: a profit target that steps down with holding time, plus one averaging-down order.

The published H2 rule is h2(): schedule 乙, one more unit at -15% unless a market crash is unconfirmed, out after 960 sessions.

Paths are entry relative, one row per stock, column 0 = first session after the signal. A suspended session cannot
trade, so its high is -inf and its low is inf. A target is filled at the target price. It is filled at the open only on
the day the target drops, when the open is already above it.
"""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
from functools import lru_cache
import numpy as np,pandas as pd
H=720;LIMIT=960;EPS=1e-7;COST=lambda g:g*.999/1.001-1-.006
STEPS={'固定30':[(1,.30)],'固定20':[(1,.20)],'甲':[(1,.30),(241,.20),(481,.10)],'乙':[(1,.30),(121,.20),(241,.15),(361,.10)],'丙':[(1,.30),(241,.15),(481,.05)],
 '丁':[(1,.20),(241,.15),(481,.10)],'戊':[(1,.50),(241,.30),(481,.10)]}
def curve(k,n=1200):
    if k=='己':return np.r_[np.linspace(.30,.03,H),np.full(n-H,.03)]
    g=np.empty(n)
    for d,v in STEPS[k]:g[d-1:]=v
    return g
CURVES={k:curve(k) for k in [*STEPS,'己']}
def play(h,l,o,c,g,x=0.,after=None,fire=None):
    """One unit at 1 and, if x, one more at 1-x when touched. From the next session the target follows the average cost.

    x      one dip size, or one per session (0 = no order that day)
    after  highest target once the second unit is held
    fire   instead of the dip order, sessions on which the second unit is bought at the open
    Returns net return on the money used, exit day, units and whether the target was hit."""
    N=c.shape[1];g=g[:N];r=np.arange(len(c));x=np.broadcast_to(np.asarray(x,float),(N,));level=np.where(x>0,1-x,-np.inf);dip=l<=level[None]*(1+EPS) if fire is None else fire;a=dip.any(axis=1);k=np.where(a,dip.argmax(axis=1),N+9);m=np.minimum(k,N-1)
    p2=np.where(a,np.minimum(o[r,m],level[m]) if fire is None else o[r,m],1.);avg=2/(1+1/p2);day=np.arange(N)[None];held=day>k[:,None];rate=np.where(held,np.minimum(g,after),g) if after is not None else np.broadcast_to(g,c.shape);goal=np.where(held,avg[:,None],1.)*(1+rate);hit=(h>=goal*(1-EPS))&(day!=k[:,None]);won=hit.any(axis=1);j=np.where(won,hit.argmax(axis=1),N-1)
    moved=np.r_[False,g[1:]<g[:-1]][j]|(j==k+1);px=np.where(won,np.where(moved,np.maximum(goal[r,j],o[r,j]),goal[r,j]),c[r,j]);units=np.where(a&(k<=j),2,1);return COST(px/np.where(units==2,avg,1.)),j+1,units,won
def new_paths(i,t,L=H):
    """Exchange data. Pass only stocks that could be bought."""
    from goal_trail_near import matrix
    from goal_lib import P
    h,l,o,c=matrix(i,t,L);idle=~np.isfinite(P['high'][i][:,t+1:t+L+1]);return np.where(idle,-np.inf,h),np.where(idle,np.inf,l),o,c
def old_setup():
    """Yahoo data 2000-2013: month ends before 2011, a picker and a path builder."""
    import goal_h1_bear as y
    names,A,C,ok,F=y.build();m=pd.Series(y.cal).str[:7];ends=[k for k in m.index[m.ne(m.shift(-1))] if k>=250 and k+H<y.n and y.cal[k]<'2011']
    def path(t,i,L=H):
        e=A['open'][i,t+1][:,None];w=slice(t+1,t+L+1);c=pd.DataFrame(C[i][:,w]/e).ffill(axis=1).to_numpy();f=lambda k,z:np.where(np.isfinite(A[k][i][:,w]),A[k][i][:,w]/e,z);return f('high',-np.inf),f('low',np.inf),f('open',c),c
    return y,ends,(lambda t,k=10:y.month(t,A,C,ok,F,k,'H')[0]),path,A,C
def stats(r,d,u=None):
    l=r[r<=0];q=dict(n=len(r),勝率=(r>0).mean()*100,均值=r.mean()*100,虧損平均=l.mean()*100 if len(l) else np.nan,最差=r.min()*100,天數=d.mean())
    if u is not None:q.update(加碼比例=(u==2).mean()*100,資金加權=(r*u).sum()/u.sum()*100)
    return q
def era(d):return np.where(d<'2017','11–16',np.where(d<'2020','17–19','20–23'))
def wide():pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',230);pd.set_option('display.max_columns',60);pd.set_option('display.max_rows',400)
@lru_cache(maxsize=None)
def crash_state(level=.25,ma=60,reset=.05):
    """{date: (trigger date or None, confirmed)} on the long index. A crash starts 25% below the 250-day high, is confirmed
    by the first close above the 60-day average and ends within 5% of the high."""
    from goal_data import cache
    s=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;draw=(1-s/s.rolling(250,min_periods=120).max()).to_numpy();m=s.rolling(ma).mean().to_numpy();v=s.to_numpy();on=None;ok=False;out={}
    for k in range(120,len(s)):
        if on is None and draw[k]>=level:on=s.index[k];ok=False
        elif on is not None and draw[k]<=reset:on=None
        if on is not None and not ok and v[k]>m[k]:ok=True
        out[s.index[k]]=(on,ok)
    return out
def unconfirmed(days,before=False,**k):
    """True where the index is inside a crash that is not yet confirmed, at the close of each date or of the session before it."""
    st=crash_state(**k);d=np.array(sorted(st));bad=np.array([bool(st[q][0]) and not st[q][1] for q in d]);j=np.searchsorted(d,np.asarray(days,dtype=str),side='left' if before else 'right')-1;return np.where(j>=0,bad[np.maximum(j,0)],False)
def dips(days,x=.15,**k):
    """Averaging-down level for each session: none while a crash is unconfirmed at the previous close."""
    return np.where(unconfirmed(days,True,**k),0.,x)
FINAL={'H2':'乙','高報酬版':'戊'}
def h2(M,days,name='H2'):
    """The published rule on up to LIMIT sessions of paths. days: the session dates of the columns."""
    M=tuple(v[:,:LIMIT] for v in M);return play(*M,CURVES[FINAL[name]],dips(days[:M[3].shape[1]]))
