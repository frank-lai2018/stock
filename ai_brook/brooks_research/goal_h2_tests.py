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
        for k,days,want in (('乙',(1,120,121,240,241,360,361,720),(.3,.3,.2,.2,.15,.15,.1,.1)),('戊',(1,240,241,480,481,720),(.5,.5,.3,.3,.1,.1))):self.assertEqual([round(float(CURVES[k][d-1]),2) for d in days],list(want));self.assertGreaterEqual(len(CURVES[k]),LIMIT)
    def test_no_add_while_blocked(self):
        """The dip comes on day 2, the order is live from day 4 and the open is already lower."""
        r,d,u,won=play(*path(base=.8,h1=1.,o1=1.,c1=1.,l1=1.,l2=.8,o4=.78),self.g,np.array([.15,0,0,.15,.15,.15]));avg=2/(1+1/.78);self.assertAlmostEqual(float(r[0]),COST(.8/avg),places=6);self.assertEqual((int(d[0]),int(u[0]),bool(won[0])),(6,2,False))
    def test_blocked_dip_that_recovers_is_not_bought(self):r,d,u,_=play(*path(l2=.80),self.g,np.array([.15,0,0,.15,.15,.15]));self.assertEqual((int(d[0]),int(u[0])),(6,1))
    def test_target_cap_after_add(self):avg=2/(1+1/.85);r,d,u,_=play(*path(base=.9,l1=.85,h2=avg*1.06),self.g,.15,after=.05);self.assertAlmostEqual(float(r[0]),COST(1.05),places=6);self.assertEqual((int(d[0]),int(u[0])),(2,2))
    def test_crash_calendar(self):
        self.assertEqual(unconfirmed(['2008-07-01','2008-07-02','2008-12-31','2009-01-05','2026-11-20','2026-12-22']).tolist(),[False,True,True,False,True,True]);self.assertEqual(unconfirmed(['2008-07-02','2008-07-03','2009-01-05','2009-01-06'],True).tolist(),[False,True,True,False])
class Account(unittest.TestCase):
    """Two stocks, two slots, four units of equity, checked by hand."""
    def test_cash_and_marks(self):
        from goal_h2_sim import simulate
        o=np.full((2,8),10.);h=o.copy();l=o.copy();c=o.copy();h[0,3]=13.;l[1,3]=8.;c[1,3:]=9.;o[1,4:]=9.;h[1,4:]=9.;l[1,4:]=9.
        nav,q,short=simulate((o,h,l,c),{0:[0,1]},lambda i,t:(10.,t+1),np.full(H,.30),.15,2,4,0,7);a=q.set_index('i');avg=2*10*8.5/18.5
        self.assertAlmostEqual(a.r[0],COST(1.3),places=9);self.assertEqual((a.why[0],a.days[0],a.units[0]),('達標',3,1));self.assertAlmostEqual(a.avg[1],avg,places=9);self.assertEqual((a.why[1],a.units[1]),('未平倉',2));self.assertAlmostEqual(a.r[1],COST(9/avg),places=9)
        self.assertAlmostEqual(nav[-1],1+.25*COST(1.3)+.5*COST(9/avg),places=9);self.assertAlmostEqual(nav[1],1+.5*COST(1.),places=9);self.assertEqual(short,0)
    def test_blocked_add_waits(self):
        """The same dip as above, but adding is blocked on day 3 and the next open is lower."""
        from goal_h2_sim import simulate
        o=np.full((1,8),10.);h=o.copy();l=o.copy();c=o.copy();l[0,3]=8.;c[0,3:]=8.;o[0,4:]=8.;h[0,4:]=8.;l[0,4:]=8.;no=np.zeros(8,bool);no[3]=True;a=dict(start=0,end=7)
        nav,q,_=simulate((o,h,l,c),{0:[0]},lambda i,t:(10.,t+1),np.full(H,.30),.15,1,4,noadd=no,**a);self.assertAlmostEqual(q.avg[0],2*10*8/18,places=9);self.assertEqual(int(q.k[0]),4)
    def test_holding_limit(self):
        from goal_h2_sim import simulate
        o=np.full((1,8),10.);nav,q,_=simulate((o,o,o,o),{0:[0]},lambda i,t:(10.,t+1),np.full(H,.30),.15,1,4,0,7,hold=3);self.assertEqual((q.why[0],int(q.days[0])),('期滿',3))
class Cycle(unittest.TestCase):
    def test_one_position_at_a_time(self):
        """Buy after the January month end, sell at +30%, start again after the next month end and stay open."""
        from goal_h2_etf import cycle
        days=['2005-01-28','2005-01-31','2005-02-01','2005-02-02','2005-02-28','2005-03-01','2005-03-02','2005-03-31','2005-04-01'];c=np.array([10.,10,10,13,13,13,13,13,13]);h=c.copy();h[3]=13.1;nav,T,_=cycle(days,c.copy(),h,c.copy(),c.copy(),'2005',add=False,share=1.)
        self.assertEqual(T.訊號.tolist(),['2005-01-31','2005-02-28']);self.assertEqual(T.狀態.tolist(),['達標','未平倉']);self.assertAlmostEqual(T.報酬[0],COST(1.3)*100,places=6);self.assertAlmostEqual(nav[-1],(1+COST(1.3))*(1+COST(1.)),places=6)
class Status(unittest.TestCase):
    def test_levels_follow_the_rule(self):
        """Bought at 100, dips to 84 on day 2, so the average is 91.89 and the target 30% above it."""
        import pandas as pd
        from goal_status import position
        d=['2005-01-03','2005-01-04','2005-01-05'];q=pd.DataFrame(dict(d=d,o=[100.,95,90],h=[101.,96,91],l=[99.,84,89],c=[100.,90,90],f=1.));m=pd.DataFrame(dict(on=[None]*4,ok=[None]*4),index=['2004-12-31',*d],dtype=object);text=position(q,d[0],m);self.assertIn('平均成本 91.89',text);self.assertIn('停利價 119.46',text);self.assertIn('已在 2005-01-04 加碼',text);self.assertIn('第 3 個交易日',text)
        m.loc['2005-01-03':,'on']='2005-01-03';self.assertIn('加碼價 85.00 元，目前大跌未確認',position(q,d[0],m))
if __name__=='__main__':unittest.main(verbosity=1)
