import research  # noqa: F401
import unittest

import numpy as np
import pandas as pd

import research_lin_round18 as r


class DefenseTests(unittest.TestCase):
    def setUp(self):
        self.days = pd.bdate_range("2024-01-01",periods=30)
        self.o,self.low,self.c = [np.full((30,1),x,dtype=float) for x in (105,102,104)]
        self.sell = np.ones_like(self.c,bool)
        self.black = np.zeros_like(self.sell)
        self.line = np.array([100.])
        self.sub = pd.DataFrame([dict(entry=1,exit=15,closed=True,j=0,stop=84.,reason="trail_exit",stock="1")])
        self.legs = [[np.ones(15)]]

    def scan(self):
        return r.scan(self.sub,self.line,self.o,self.low,self.c,self.black,
                      r.week_end(self.days),self.sell,r.next_sale(self.sell))

    def apply(self,rule):
        return r.adjusted(self.sub,self.legs,self.line,self.scan(),rule,self.o)

    def event(self):
        return r.event_frame(self.sub,self.line,self.scan()["event"],self.days,
                             (self.c,self.o,np.ones_like(self.c),self.black,np.zeros(len(self.c))),
                             "week","2017-26","W").iloc[0]

    def test_equal_is_touch_not_break(self):
        self.low[1] = self.c[1] = 100
        self.assertEqual(self.scan()["I"][0],1)
        self.assertEqual(self.scan()["event"][0],30)
        self.assertEqual(self.apply("C")[0].exit.iloc[0],15)

    def test_intraday_and_next_open(self):
        self.low[2] = 98
        self.c[2] = 99
        self.o[3] = 93
        self.low[3] = 90
        for code,t,price in [("I",2,100),("C",3,93)]:
            s,p = self.apply(code)
            self.assertEqual(s.exit.iloc[0],t)
            self.assertAlmostEqual(p[0][-1],price*.999/(105*1.001)-.006)
        self.assertEqual(self.apply("D")[0].exit.iloc[0],15)

    def test_next_close_below_confirms(self):
        self.c[1:3] = self.low[1:3] = 99
        self.assertEqual(self.apply("D")[0].exit.iloc[0],3)
        self.c[2] = np.nan
        self.c[3] = 99
        self.assertEqual(self.apply("D")[0].exit.iloc[0],15)

    def test_delayed_until_sellable(self):
        self.c[2] = self.low[2] = 92
        self.sell[2:5] = False
        self.o[5] = 103
        for code in ("I","C"):
            s,p = self.apply(code)
            self.assertEqual(s.exit.iloc[0],5)
            self.assertAlmostEqual(p[0][-1],103*.999/(105*1.001)-.006)

    def test_gap_and_rejection(self):
        self.o[1] = self.low[1] = 98
        self.assertTrue(self.apply("I")[0].empty)
        self.assertFalse(self.apply("D")[0].empty)
        self.o[1] = self.low[1] = 104
        self.o[3] = self.low[3] = 95
        self.assertAlmostEqual(self.apply("I")[1][0][-1],95*.999/(104*1.001)-.006)

    def test_volume_and_week_end(self):
        self.c[1:5] = self.low[1:5] = 97
        self.black[2] = True
        self.assertEqual(self.apply("V")[0].exit.iloc[0],3)
        self.assertEqual(self.apply("F")[0].exit.iloc[0],5)
        self.assertTrue(r.week_end(self.days.delete(4))[3])

    def test_existing_stop_precedence(self):
        self.sub["reason"] = "stop"
        self.c[14] = self.low[14] = 91
        self.assertEqual(self.apply("C")[0].reason.iloc[0],"defense")
        self.sub["reason"] = "bear_exit"
        self.assertEqual(self.apply("C")[0].reason.iloc[0],"bear_exit")
        self.line[0] = np.nan
        self.assertEqual(self.apply("I")[0].exit.iloc[0],15)

    def test_no_future_recovery_used_for_trigger(self):
        self.low[2] = 95
        self.c[2:4] = 99
        self.c[4:] = 98
        before = self.apply("D")
        self.assertEqual(self.event().recovery,6)
        self.c[5] = 101
        self.assertEqual(self.event().recovery,3)
        self.assertFalse(self.event().held5)
        self.assertEqual(self.event().state,"below")
        np.testing.assert_equal(before[1][0],self.apply("D")[1][0])

    def test_same_day_reclaim_forward_horizon(self):
        self.low[1] = 94
        self.o[3] = 110
        self.o[23] = 121
        x = self.event()
        self.assertAlmostEqual(x.raw,.1)
        self.assertEqual((x.recovery,x.state),(0,"same"))
        self.c[4] = np.nan
        self.assertFalse(self.event().valid)
        self.assertAlmostEqual(self.event().raw,.1)

    def test_confirmation_and_expiry_of_pivot(self):
        low = pd.DataFrame([10.,10.,5.]+[10.]*65)
        level = r.pivot_price(low)
        self.assertTrue(pd.isna(level.iloc[3,0]))
        self.assertEqual(level.iloc[4,0],5.)
        self.assertEqual(level.iloc[62,0],5.)
        self.assertTrue(pd.isna(level.iloc[63,0]))

    def test_no_friday_leak_into_thursday(self):
        dates = pd.bdate_range("2024-01-01",periods=65)
        b = pd.DataFrame({("o","x"):102.,("c","x"):103.,("h","x"):104.,("l","x"):100.},index=dates)
        b.iloc[-5] = [105,106,107,98]
        b.iloc[-2] = [108,111,113,107]
        b.iloc[-1] = [50,51,180,30]
        lines = r.levels(b,"week",pd.DataFrame([dict(i=63,j=0)]),r.pivot_price(b.l).to_numpy())
        self.assertEqual([lines[x][0] for x in "LWMP"],[107,98,108,104])

    def test_verdict_requires_both_subperiods(self):
        s = pd.DataFrame(dict(segment=r.SEGS,gain=[-1.,0,2,1],risk=[-2,0,0,0]))
        self.assertTrue(r.decision(s))
        s.loc[1,"gain"] = -.01
        self.assertFalse(r.decision(s))

