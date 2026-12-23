"""Synthetic price-path tests and independent sample replay."""
import unittest
from b_engine import *
from b_run import KEY
from engine import select
def example(rule,rows,sell=None):
    n=len(rows)+1
    a=np.full((1,7,n),100.)
    a[0,6,:]=1
    a[0,:4,1:]=np.array(rows).T
    z=np.zeros((1,n),bool)
    if sell is not None:z[0,sell]=True
    return dynamic(np.array([0]),np.array([0]),n,rule,{rule:z} if sell else {},src=a).iloc[0]
class Paths(unittest.TestCase):
    def test_high_not_known(self):
        a=example('B6',[(100,109,95,108),(99,102,94,98)])
        self.assertEqual((a.exit,a.reason),(2,'trailing'))
        self.assertAlmostEqual(a.final,98.1)
    def test_split(self):
        a=example('B7',[(100,110,99,109),(109,119,104,118),(105,115,104,113)])
        self.assertEqual((a.exit,a.halfday,a.halfprice,a.final),(3,2,115,105))
        self.assertAlmostEqual(a.ret,(1.15+1.05)/2*.999/1.001-1-.006)
    def test_split_both_hit(self):
        a=example('B7',[(100,116,90,106)])
        self.assertEqual((a.final,a.halfday),(92,-1))
    def test_split_gap(self):
        a=example('B7',[(100,110,99,109),(116,117,90,105)])
        self.assertEqual((a.final,a.halfday,a.halfprice),(92,2,115))
    def test_late_exit(self):
        a=example('B4',[(100,101,97,98),(88,88,88,88),(84,89,82,87)],1)
        self.assertEqual((a.final,a.reason,a.exit),(84,'deferred',3))
    def test_gap_loss(self):
        for rule in STOPS:
            a=example(rule,[(100,101,98,99),(80,86,78,84)])
            self.assertEqual(a.final,80)
    def test_average(self):
        for rule in ['B4','B5','B8']:
            a=example(rule,[(100,103,96,98),(97,102,95,101)],1)
            self.assertEqual((a.final,a.exit),(97,2))
    def test_swing_lag(self):
        low=np.array([[100,95,90,93,94,80,85]],float)
        p=levels(low)
        self.assertTrue(np.isnan(p[0,:5]).all())
        self.assertEqual(p[0,5],90)
    def test_ma_cross(self):
        a=np.full((1,7,27),100.)
        a[0,6]=1
        a[0,3,24:]=98
        s=features(a)
        for k in ['B4','B5']:self.assertEqual(np.flatnonzero(s[k]).tolist(),[24])
    def test_cutoff(self):
        a=example('B6',[(100,102,98,99)]*124)
        self.assertEqual((a.exit,a.reason),(120,'time'))
def check_path(rule,a):
    """Independent scalar implementation, including swing confirmation without cached signals."""
    from math import floor,ceil
    def unit(p):
        for v,k in [(10,.01),(50,.05),(100,.1),(500,.5),(1000,1.)]:
            if p<v:return k
        return 5.
    take,stop,horizon=FIXED[rule] if rule in FIXED else ((15 if rule=='B7' else 1e6),STOPS[rule],120)
    o,h,l,c,_,_,f=bars[a.i]
    ca=c*f;la=l*f
    cost=o[a.entry]*f[a.entry]
    high=cost
    pending=False
    part=None
    for t in range(a.entry,len(c)):
        target=cost*(1+take*.01)/f[t]
        if np.isfinite(target):target=round(ceil(target/unit(target)-1e-8)*unit(target),2)
        s=cost*(1-stop*.01)
        if rule=='B6' or part is not None:s=max(s,high*.9)
        s/=f[t]
        if np.isfinite(s):s=round(floor(s/unit(s)+1e-8)*unit(s),2)
        time=(t-a.entry+1)>=horizon
        if not np.isfinite(o[t]) or (h[t]==l[t] and o[t]*f[t]<=.905*ca[t-1]):
            pending=pending or time or l[t]<=s
            if np.isfinite(h[t]):high=max(high,h[t]*f[t])
            continue
        if pending:price=o[t];break
        if o[t]>=target and part is None:
            if rule!='B7':price=target;break
            part=target*f[t]
            assert a.halfday==t
        if l[t]<=s:price=min(s,o[t]);break
        if h[t]>=target and part is None:
            if rule!='B7':price=target;break
            part=target*f[t]
            assert a.halfday==t
        if time:price=c[t];break
        high=max(high,h[t]*f[t])
        if rule in ('B4','B5'):
            n=10 if rule=='B4' else 20
            pending=ca[t]<ca[t-n+1:t+1].mean()-1e-9 and ca[t-1]>=ca[t-n:t].mean()-1e-9
        if rule=='B8':
            for k in range(t-3,t-33,-1):
                if la[k]<la[k-2] and la[k]<la[k-1] and la[k]<=la[k+1] and la[k]<=la[k+2]:
                    pending=ca[t]<la[k]-1e-9 and ((c[t]<o[t] and c[t]<=l[t]+(h[t]-l[t])/3+1e-9) or ca[t-1]<la[k]-1e-9)
                    break
    result=price*f[t]
    if part is not None:result=(result+part)*.5
    assert t==a.exit and abs(result*.999/(cost*1.001)-1-.006-a.ret)<1e-8,(rule,a.id,t,a.exit)
def reconcile():
    s=pd.read_csv(OUT/'summary.csv')
    assert len(s)==1320 and not s.duplicated(KEY).any()
    assert s.groupby(KEY[:-1]).paired_n.nunique().max()==1
    s=s.set_index(KEY)
    for phase in ['test','continuous']:
        d=pd.read_csv(OUT/(phase+'_trades.csv'),low_memory=False)
        for key,x in d.groupby(KEY):
            row=s.loc[key]
            assert len(x)==row.n and (x.net_pct>0).sum()==row.wins
            assert abs(x.pnl_ntd.sum()-row.profit_ntd)<.51
            assert (x.entry_date>x.signal_date).all() and (x.exit_date>=x.entry_date).all()
            assert x.groupby('entry_date').size().max()<=2
            assert (x.groupby('stock_id').exit_date.shift().fillna('')<x.entry_date).all()
            if key[-1]!='B7':assert x.half_date.isna().all()
    for rule in RULES:
        d=pd.read_pickle(cache/('exit_'+rule+'.pkl'))
        v=d[d.ok]
        sample=pd.concat([v.iloc[::55],v[v.reason=='deferred'],v.nlargest(5,'ret'),v.nsmallest(5,'ret')]).drop_duplicates('id')
        for a in sample.itertuples():check_path(rule,a)
        print(rule,len(sample),'individual paths verified')
if __name__=='__main__':
    r=unittest.main(exit=False)
    assert r.result.wasSuccessful()
    reconcile()
