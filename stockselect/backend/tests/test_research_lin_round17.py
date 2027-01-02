import research  # noqa: F401
from types import SimpleNamespace
import unittest

import numpy as np
import pandas as pd

import research_lin_round17 as r


class Round17Tests(unittest.TestCase):
    def setUp(self):
        self.o,self.h,self.l,self.c = [np.full((7,1),p,dtype=float) for p in (100,105,97,101)]
        self.enter,self.sell = [np.ones((7,1),bool) for _ in range(2)]
        self.bear = np.zeros(7,bool)
        self.x = SimpleNamespace(i=0,j=0,low=95.,d=1,r=3,prio=1,r9_idx=0)
        self.arr = (self.o,self.h,self.l,self.enter,self.sell)

    def trade(self,k=True):
        return r.build_trade(self.x,self.arr,self.c,self.bear,k)

    def test_close_trigger_next_open_costs_by_leg(self):
        self.o[2] = 99
        self.o[4] = 104
        self.bear[4] = True
        self.o[5] = 106
        m,legs = self.trade()
        self.assertEqual((m["d"],m["r"],m["exit"],m["reason"]),(2,4,5,"bear_exit"))
        self.assertEqual(legs[1][0],1)
        np.testing.assert_equal(legs[2][:3],1)
        nav = r.blend(legs,(.3,.3,.4))
        expected = 106*.999/1.001*(.3/100+.3/99+.4/104)-.006
        self.assertAlmostEqual(nav[-1],expected)

    def test_first_open_below_k_skipped(self):
        self.o[1] = 94
        self.assertIsNone(self.trade())
        self.assertIsNotNone(self.trade(False))

    def test_no_add_on_bear_exit(self):
        self.bear[1] = True
        m,legs = self.trade()
        self.assertEqual((m["exit"],len(legs)),(2,1))

    def test_no_second_add_when_first_blocked(self):
        self.enter[2] = False
        m,legs = self.trade()
        self.assertEqual((m["d"],m["r"],len(legs)),(-1,-1,1))

    def test_gap_preempts_add(self):
        self.o[2] = 90.
        self.l[2] = 88.
        m,legs = self.trade()
        self.assertEqual((m["reason"],len(legs)),("gap_stop",1))
        self.assertAlmostEqual(legs[0][-1],90*.999/100.1-.006)

    def test_intraday_stop_after_opening_add(self):
        self.o[2] = 98
        self.l[2] = 93
        m,legs = self.trade()
        self.assertEqual((m["reason"],len(legs)),("stop",2))
        self.assertAlmostEqual(legs[1][-1],95*.999/(98*1.001)-.006)

    def test_exact_touch_counts(self):
        self.l[2] = self.x.low
        self.assertEqual(self.trade()[0]["exit"],2)

    def test_delay_on_locked_day(self):
        self.o[2] = self.l[2] = 93
        self.enter[2] = self.sell[2] = False
        self.o[3] = 91
        m,legs = self.trade()
        self.assertEqual((m["reason"],m["exit"],len(legs)),("delayed_stop",3,1))
        self.assertAlmostEqual(legs[0][-1],91*.999/100.1-.006)

    def test_hard_stop_backstop(self):
        self.x.low = 65
        self.l[1] = 75
        m,legs = self.trade()
        self.assertAlmostEqual(m["stop"],80.08)
        self.assertAlmostEqual(legs[0][-1],.8*.999-.006)

    def test_trail_does_not_reset(self):
        self.c[1] = 120
        self.c[2] = 101
        m,legs = self.trade()
        self.assertEqual((m["reason"],m["exit"],len(legs)),("trail_exit",3,2))

    def test_only_executed_legs_count_as_exposure(self):
        # Reserve 10%, allocate 3%, then another 3%. Exit at a 1% gain on budget.
        q = lambda v: np.array([v])
        exp = r.exposure(np.array([1.,1.,1.,1.001]),q(0),q(.1),q(1),q(3),q(True),q(2),q(-1),
                         (.3,.3,.4),q(1.01))
        np.testing.assert_allclose(exp,[0,3,6,0],atol=1e-10)

    def test_weekly_low_does_not_include_friday(self):
        dates = pd.bdate_range("2024-01-01",periods=65)
        b = pd.DataFrame({("h","a"):110.,("l","a"):100.},index=dates)
        b.iloc[-5] = [120,94]
        b.iloc[-1] = [130,90]
        prev,high,low = r.week_levels(b)
        self.assertEqual((prev[-2,0],high[-2,0],low[-2,0]),(110,120,94))

    def test_first_touch_and_rebreak(self):
        self.l[1:] = 103
        self.l[1] = 99
        self.c[3] = 110
        v = np.ones_like(self.o)
        v[1],v[3] = .8,1.2
        bars = self.o,self.h,self.l,self.c,v,self.enter
        self.assertEqual(r.confirmations(0,0,100,105,bars,7),(1,3))
        v[1] = 1.
        self.assertEqual(r.confirmations(0,0,100,105,bars,7),(-1,-1))

    def test_first_entry_still_unaffected_by_future_legs(self):
        _,legs = self.trade()
        nav = r.blend(legs,(.3,.3,.4))
        self.x.d = self.x.r = -1
        _,only = self.trade()
        self.assertAlmostEqual(nav[0],r.blend(only,(.3,.3,.4))[0])
        self.assertAlmostEqual(r.blend(only,(.3,.3,.4))[-1],.7+.3*only[0][-1])

