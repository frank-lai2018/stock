import research  # noqa: F401
import unittest
import numpy as np
import pandas as pd
import research_lin_round34 as s
import research_lin_round34_results as stats


class TestRules(unittest.TestCase):
    def test_first_cross_and_window(self):
        l,c = np.full(25,8.),np.full(25,10.)
        c[21]=11
        self.assertEqual(s.wait_signal(l,c,0,8,10),("timeout",-1))
        c[20]=10.1
        self.assertEqual(s.wait_signal(l,c,0,8,10),("break",20))
        c[2]=11
        self.assertEqual(s.wait_signal(l,c,0,8,10),("break",2))
        self.assertEqual(s.wait_signal(l[:2],c[:2],0,8,10),("short",-1))

    def test_invalid_before_break(self):
        l,c = np.full(25,8.),np.full(25,10.)
        c[3]=11
        l[3]=7.99
        self.assertEqual(s.wait_signal(l,c,0,8,10),("broken",-1))
        l[2]=np.nan
        self.assertEqual(s.wait_signal(l,c,0,8,10),("missing",-1))

    def test_cash_and_mark(self):
        c = np.full((6,1),100.)
        mask = np.ones_like(c,dtype=bool)
        arrays = (c,c,c,mask,mask)
        self.assertEqual(s.net_at(arrays,c,-1,0,4),(0.,False))
        val,entered = s.net_at(arrays,c,0,0,4)
        self.assertTrue(entered)
        self.assertAlmostEqual(val,100*(.999/1.001-1-.006))
        mask[1]=False
        self.assertEqual(s.net_at(arrays,c,0,0,4),(0.,False))

    def test_price_and_index_flags(self):
        eq = pd.Series(np.full(65,100.))
        eq.iloc[60]=90
        eq.iloc[63]=95
        c = pd.DataFrame(np.full((65,2),20.))
        c.iloc[63]=[21,19]
        b = pd.concat({"c":c,"o":c*1.01},axis=1)
        e = pd.DataFrame(dict(i=[63,63],j=[0,1],p1=[15,15],p2=[60,60],L1=[1,1],L2=[2,1]))
        got = s.flags(eq,e.copy(),b)
        self.assertEqual(got.higher.tolist(),[True,False])
        self.assertEqual(got.red.tolist(),[True,False])
        self.assertFalse(got.body.any() or got.today.any())
        eq.iloc[64]=1
        pd.testing.assert_frame_equal(got,s.flags(eq,e.copy(),b))
        eq.iloc[1]=90
        self.assertFalse(s.flags(eq,e.copy(),b).higher.any())

    def test_collapse_triggers(self):
        e = pd.DataFrame(dict(i=[1,2,3],j=[0,0,0],trigger_i=[4,4,-1],
                              up=False,down=True,red=True,higher=False))
        t = s.candidates(e)
        self.assertEqual(t.variant.value_counts().to_dict(),dict(down=3,red=3,down_wait=1,red_wait=1))


class TestOutputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.e = s.read("events")
        cls.seeds = s.read("seeds")

    def test_reconcile_history(self):
        old = pd.read_csv(s.OUT.parent/"lin_round33"/"history.csv",dtype={"stock":str})
        keys = ["day","stock"]
        pd.testing.assert_frame_equal(self.e.set_index(keys)[["signal","delta"]].sort_index(),
                                      old.set_index(keys)[["signal","delta"]].sort_index())
        self.assertEqual(len(self.e),439)
        self.assertTrue((self.e.right < self.e.day).all())
        k = self.e.query("trigger_i >= 0")
        self.assertTrue((k.trigger_i-k.i).between(1,20).all())

    def test_full_denominator(self):
        for r in s.read("waiting").itertuples():
            self.assertEqual(r.n,r.triggers+r.broken+r.missing+r.timeout)
            self.assertEqual(r.triggers,r.bought+r.unfilled)
            self.assertAlmostEqual(r.waited*r.n,r.bought*r.wait_if_filled,places=6)
            self.assertAlmostEqual(r.waited-r.immediate,r.gain,places=7)

    def test_matched_days_only(self):
        x = self.e[self.e.down].groupby(["day","red"]).signal.mean().unstack().dropna()
        d = s.read("comparisons").query("period=='all' and test=='red' and metric=='signal'").iloc[0]
        self.assertEqual((len(x),d.paired_days),(11,11))
        self.assertAlmostEqual((x[True]-x[False]).mean(),d["diff"])
        self.assertTrue(d.low<0<d.high)

    def test_formal_e2(self):
        s.check_base(self.seeds)
        self.assertTrue(self.seeds.groupby(["variant","segment"]).size().eq(200).all())
        self.assertEqual(len(self.seeds),6400)

    def test_gate_and_paired_statistics(self):
        out, verdict = stats.account_stats(self.seeds)
        self.assertFalse(verdict.passed.any())
        g = out.query("variant=='higher_wait' and segment=='2017-26'").iloc[0]
        self.assertTrue(g.win == 100 and g.risk < 0)
        self.assertNotAlmostEqual(g.gain,g.cagr-out.query("variant=='E2' and segment=='2017-26'").iloc[0].cagr)

    def test_snapshot_separate(self):
        x = s.read("snapshot")
        self.assertEqual(len(x),90)
        self.assertTrue(x.classification.eq("posthoc").all())
        self.assertFalse(x.higher.any())
        self.assertEqual(x[x.day=="2026-12-22"].red.sum(),8)
        self.assertLess(self.e.day.max(),"2026-12-21")

    def test_omit_trigger_year(self):
        t = s.read("omit_year").set_index("variant")
        self.assertEqual(set(t.index), {"E2","higher_wait","omit_2018","omit_2021","omit_2022","omit_2025","omit_2026"})
        a = s.read("accounts").query("segment=='2017-26' and variant=='higher_wait'").iloc[0]
        self.assertAlmostEqual(t.loc["higher_wait","gain"],a.gain)
        self.assertTrue((t.loc[["omit_2018","omit_2022"],"gain"] < a.gain).all())
