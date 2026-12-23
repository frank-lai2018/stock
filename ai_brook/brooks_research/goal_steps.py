"""H2 exits: a profit target that steps down with holding time, plus one averaging-down order.

Paths are entry relative, one row per stock, column 0 = first session after the signal. A suspended session cannot
trade, so its high is -inf and its low is inf. A target is filled at the target price. It is filled at the open only on
the day the target drops, when the open is already above it.
"""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
import numpy as np,pandas as pd
H=720;EPS=1e-7;COST=lambda g:g*.999/1.001-1-.006
STEPS={'固定30':[(1,.30)],'固定20':[(1,.20)],'甲':[(1,.30),(241,.20),(481,.10)],'乙':[(1,.30),(121,.20),(241,.15),(361,.10)],'丙':[(1,.30),(241,.15),(481,.05)],
 '丁':[(1,.20),(241,.15),(481,.10)],'戊':[(1,.50),(241,.30),(481,.10)]}
def curve(k):
    if k=='己':return np.linspace(.30,.03,H)
    g=np.empty(H)
    for d,v in STEPS[k]:g[d-1:]=v
    return g
CURVES={k:curve(k) for k in [*STEPS,'己']}
def play(h,l,o,c,g,x=0.):
    """One unit at 1 and, if x, one more at 1-x when touched. From the next session the target follows the average cost.
    Returns net return on the money used, exit day, units and whether the target was hit."""
    N=c.shape[1];g=g[:N];r=np.arange(len(c));dip=l<=(1-x)*(1+EPS) if x else np.zeros(c.shape,bool);a=dip.any(axis=1);k=np.where(a,dip.argmax(axis=1),N+9)
    p2=np.where(a,np.minimum(o[r,np.minimum(k,N-1)],1-x),1.);avg=2/(1+1/p2);day=np.arange(N)[None];goal=np.where(day>k[:,None],avg[:,None],1.)*(1+g[None]);hit=(h>=goal*(1-EPS))&(day!=k[:,None]);won=hit.any(axis=1);j=np.where(won,hit.argmax(axis=1),N-1)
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
    def path(t,i):
        e=A['open'][i,t+1][:,None];w=slice(t+1,t+H+1);c=pd.DataFrame(C[i][:,w]/e).ffill(axis=1).to_numpy();f=lambda k,z:np.where(np.isfinite(A[k][i][:,w]),A[k][i][:,w]/e,z);return f('high',-np.inf),f('low',np.inf),f('open',c),c
    return y,ends,(lambda t,k=10:y.month(t,A,C,ok,F,k,'H')[0]),path,A,C
def stats(r,d,u=None):
    l=r[r<=0];q=dict(n=len(r),勝率=(r>0).mean()*100,均值=r.mean()*100,虧損平均=l.mean()*100 if len(l) else np.nan,最差=r.min()*100,天數=d.mean())
    if u is not None:q.update(加碼比例=(u==2).mean()*100,資金加權=(r*u).sum()/u.sum()*100)
    return q
def era(d):return np.where(d<'2017','11–16',np.where(d<'2020','17–19','20–23'))
def wide():pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',230);pd.set_option('display.max_columns',60);pd.set_option('display.max_rows',400)
def crash_state():
    """{date: (trigger date or None, confirmed)} on the long index. A crash starts 25% below the 250-day high, is confirmed
    by the first close above the 60-day average and ends within 5% of the high."""
    from goal_data import cache
    s=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;draw=(1-s/s.rolling(250,min_periods=120).max()).to_numpy();ma=s.rolling(60).mean().to_numpy();v=s.to_numpy();on=None;ok=False;out={}
    for k in range(120,len(s)):
        if on is None and draw[k]>=.25:on=s.index[k];ok=False
        elif on is not None and draw[k]<=.05:on=None
        if on is not None and not ok and v[k]>ma[k]:ok=True
        out[s.index[k]]=(on,ok)
    return out
def paused(days):
    """True for the dates inside a crash that is not yet confirmed."""
    st=crash_state();d=sorted(st);return np.array([(lambda a:bool(a[0]) and not a[1])(st[d[np.searchsorted(d,x,side='right')-1]]) for x in days])
