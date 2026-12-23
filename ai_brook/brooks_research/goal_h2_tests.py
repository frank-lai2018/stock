"""Hand-worked paths for the step-down target, the averaging-down order and the account simulator."""
import unittest
import numpy as np
from goal_steps import *
N=6
def path(base=1.,**change):
    """Flat at base unless a (row, day) is given, e.g. h2=1.3. Day 1 is the first session held."""
    m={k:np.full((1,N),float(base)) for k in 'hloc'}
    for k,v in change.items():m[k[0]][0,int(k[1:])-1]=v
    return m['h'],m['l'],m['o'],m['c']
class Exits(unittest.TestCase):
    g=np.array([.30,.30,.20,.20,.10,.10])
    def go(self,x=0.,**k):r,d,u,won=play(*path(**k),self.g,x);return float(r[0]),int(d[0]),int(u[0]),bool(won[0])
    def same(self,got,gross,day,units=1,won=True):self.assertAlmostEqual(got[0],COST(gross),places=6);self.assertEqual(got[1:],(day,units,won))
    def test_first_target(self):self.same(self.go(h2=1.31),1.30,2)
    def test_exact_touch_counts(self):self.same(self.go(h2=float(np.float32(1.3))),1.30,2)
    def test_lower_target_later(self):self.same(self.go(h2=1.25,h4=1.21),1.20,4)
    def test_open_above_on_drop_day(self):self.same(self.go(h2=1.28,h3=1.27,o3=1.26),1.26,3)
    def test_open_above_on_other_day_gets_target(self):self.same(self.go(h4=1.27,o4=1.26),1.20,4)
    def test_expiry(self):self.same(self.go(c6=.93),.93,6,won=False)
    def test_suspended_day_cannot_sell(self):
        """The price froze at 1.25 on day 2 and the target fell to 1.20 while suspended. The sale waits for day 5."""
        k=dict(c2=1.25,h2=1.25,h3=-np.inf,l3=np.inf,c3=1.25,o3=1.25,h4=-np.inf,l4=np.inf,c4=1.25,o4=1.25,h5=1.18,o5=1.15);self.same(self.go(**k),1.15,5)
    def test_no_dip_matches_plain(self):self.same(self.go(.15,h4=1.21,l2=.86),1.20,4)
    def test_add_lowers_average(self):avg=2/(1+1/.85);self.same(self.go(.15,l2=.84,h4=1.11),1.20,4,2);self.assertLess(avg*1.2,1.11)
    def test_gap_below_fills_at_open(self):avg=2/(1+1/.80);self.same(self.go(.15,base=.9,o2=.80,l2=.78),.90/avg,6,2,False)
    def test_no_sale_on_add_day(self):avg=2/(1+1/.85);self.same(self.go(.15,base=.9,l2=.80,h2=1.35),.9/avg,6,2,False)
    def test_day_after_add_can_fill_at_open(self):avg=2/(1+1/.85);self.same(self.go(.15,l2=.85,h3=1.40,o3=1.25),1.25/avg,3,2)
    def test_dip_after_sale_is_ignored(self):self.same(self.go(.15,h2=1.30,l4=.50),1.30,2)
    def test_schedules(self):
        for k,days,want in (('乙',(1,120,121,240,241,360,361,720),(.3,.3,.2,.2,.15,.15,.1,.1)),('戊',(1,240,241,480,481,720),(.5,.5,.3,.3,.1,.1))):self.assertEqual([round(float(CURVES[k][d-1]),2) for d in days],list(want));self.assertEqual(len(CURVES[k]),H)
class Account(unittest.TestCase):
    """Two stocks, two slots, four units of equity, checked by hand."""
    def test_cash_and_marks(self):
        from goal_h2_sim import simulate
        o=np.full((2,8),10.);h=o.copy();l=o.copy();c=o.copy();h[0,3]=13.;l[1,3]=8.;c[1,3:]=9.;o[1,4:]=9.;h[1,4:]=9.;l[1,4:]=9.
        nav,q,short=simulate((o,h,l,c),{0:[0,1]},lambda i,t:(10.,t+1),np.full(H,.30),.15,2,4,0,7);a=q.set_index('i');avg=2*10*8.5/18.5
        self.assertAlmostEqual(a.r[0],COST(1.3),places=9);self.assertEqual((a.why[0],a.days[0],a.units[0]),('達標',3,1));self.assertAlmostEqual(a.avg[1],avg,places=9);self.assertEqual((a.why[1],a.units[1]),('未平倉',2));self.assertAlmostEqual(a.r[1],COST(9/avg),places=9)
        self.assertAlmostEqual(nav[-1],1+.25*COST(1.3)+.5*COST(9/avg),places=9);self.assertAlmostEqual(nav[1],1+.5*COST(1.),places=9);self.assertEqual(short,0)
if __name__=='__main__':unittest.main(verbosity=1)
