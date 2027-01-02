import research  # noqa: F401
import unittest
import numpy as np
import pandas as pd

import research_lin_round35 as s
import research_lin_round35_results as stats


class TestSignals(unittest.TestCase):
    def test_retest_window(self):
        low = np.full(22,104.)
        close = np.full(22,105.)
        low[0]=low[21]=100.
        self.assertEqual(s.retest(low,close,0,100,80),(-1,"timeout"))
        low[20]=103.
        self.assertEqual(s.retest(low,close,0,100,80),(20,"held"))
        low[2],close[2] = 99.,100.
        self.assertEqual(s.retest(low,close,0,100,80),(2,"held"))
        self.assertEqual(s.retest(low[:2],close[:2],0,100,80),(-1,"short"))

    def test_invalidation_precedes_entry(self):
        low,close = np.array([100.,96.,99.]),np.array([110.,97.,101.])
        self.assertEqual(s.retest(low,close,0,100,90),(2,"held"))
        close[1] = 96.99
        self.assertEqual(s.retest(low,close,0,100,90),(-1,"broken"))
        close[1],low[1] = 101.,89.
        self.assertEqual(s.retest(low,close,0,100,90),(-1,"broken"))
        close[1]=np.nan
        self.assertEqual(s.retest(low,close,0,100,90),(-1,"missing"))

    def test_volume_cutoffs(self):
        self.assertEqual([s.volume_group(x) for x in [.99,1,2.99,3,np.nan]],
                         ["thin","normal","normal","burst","missing"])

    def test_choose(self):
        x = s.read("events")
        for rule in s.RULES:
            a = s.choose(x,rule)
            self.assertFalse(a.duplicated().any())
            self.assertTrue((a.i>=0).all())
        self.assertTrue(s.choose(x,"E2").empty)
        self.assertEqual(len(s.choose(x,"break")),63)
        for rule in s.CAPS:
            pd.testing.assert_frame_equal(s.choose(x,rule),s.choose(x,"break"))


class TestCap(unittest.TestCase):
    def run_book(self,rows,cap):
        t = pd.DataFrame(rows,columns=["engine","entry","j","values"])
        legs = [np.array(v) for v in t["values"]]
        t["exit"] = [k+len(p)-1 for k,p in zip(t.entry,legs)]
        t["ret"] = [p[-1]-1 for p in legs]
        ranks = np.arange(len(t),0,-1,dtype=float)[None,:]
        return s.capped(t,legs,ranks,1,7,cap)

    def test_new_budget_and_e2(self):
        _,_,a = self.run_book([("E1",1,0,[1,1]),("E1",1,1,[1,1]),("E2",1,2,[1,1])],.1)
        np.testing.assert_allclose(a,[[.1,0,.1]])

    def test_partial_and_no_forced_sale(self):
        _,_,a = self.run_book([("E1",1,0,[1.3,2,1]),("E1",2,1,[1,1]),
                               ("E1",3,2,[1,1]),("E1",4,3,[1])],.2)
        self.assertAlmostEqual(a[0,1],.2*1.03-.13)
        self.assertEqual(a[0,2],0)
        self.assertAlmostEqual(a[0,3],.1)

    def test_one_stock_and_release_next_day(self):
        _,_,a = self.run_book([("E1",1,0,[1,1]),("E1",2,0,[1]),("E1",3,0,[1])],.3)
        np.testing.assert_allclose(a,[[.1,0,.1]])


class TestResearch(unittest.TestCase):
    def test_reproduction(self):
        seeds = s.read("seeds")
        self.assertEqual(len(seeds),11*4*200)
        s.verify(seeds)

    def test_same_denominator(self):
        x = s.read("events")
        y = x[x.higher & x.mature]
        self.assertEqual((len(y),y.day.nunique()),(60,49))
        self.assertTrue(y.loc[y.bought.eq(False),"wait"].eq(0).all())
        self.assertEqual(y.status.value_counts().to_dict(),{"held":48,"broken":8,"timeout":4})
        summary = s.read("waiting").query("pool=='higher' and period=='all'").iloc[0]
        self.assertAlmostEqual(y.groupby("day").gain.mean().mean(),summary.gain_day)
        self.assertAlmostEqual(y.gain.mean(),summary.gain)
        self.assertLess(summary.low,0)
        self.assertGreater(summary.high,0)

    def test_coverage_and_intervals(self):
        x = s.read("events")
        self.assertEqual(len(x),222)
        self.assertEqual(len(x.drop_duplicates(["day","stock"])),220)
        self.assertTrue(x.loc[~x.mature,"gain"].isna().all())
        self.assertTrue((x[x.status=="held"].eval("retest_i-k")).between(1,20).all())
        for row in s.read("waiting").itertuples():
            self.assertEqual(row.n,row.bought+row.timeout+row.broken+row.missing+row.unfilled)

    def test_paired_gates(self):
        a = stats.account_stats(s.read("seeds"))
        v = stats.gates(a)
        self.assertEqual(v[v.promote].variant.tolist(),["retest"])
        self.assertTrue(v[v.variant=="ma60"].vs_e2.item())
        full = a.query("variant=='retest' and segment=='2017-26'").iloc[0]
        self.assertAlmostEqual(full.risk,0)
        self.assertGreater(full.b_gain,0)

    def test_exclusion_effect(self):
        d = s.read("audit").query("segment=='2017-26'").set_index("variant")
        self.assertTrue((d.loc[["retest_no2355","retest_no3715","retest_old"],"vs_break"]<0).all())
        self.assertEqual(d.loc["retest","worse"],91)
        recent = s.read("recent")
        self.assertEqual(recent[recent.status=="open"].stock.tolist(),["3715"])
        self.assertEqual(recent.mature.sum(),2)
