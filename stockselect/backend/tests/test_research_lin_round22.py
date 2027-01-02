import research  # noqa: F401
import unittest
from fractions import Fraction
import numpy as np
import pandas as pd

import research_lin_round22 as s
from research_lin_round22_stress import exact_drawdown


class Signals(unittest.TestCase):
    def test_streak_requires_all_three(self):
        np.testing.assert_equal(s.streak(np.array([[1,1,1],[1,0,1],[1,np.nan,1]])),
                                np.array([1.,0.,np.nan]))

    def test_weight_by_volume(self):
        f = np.array([[10,0],[10,-5],[1,0],[11,1],[2,np.nan]])
        v = np.array([[10,90],[10,90],[10,0],[10,90],[10,90]])
        np.testing.assert_allclose(s.net_percent(f,v),[10,5,np.nan,np.nan,np.nan])

    def test_timing_complete_only(self):
        f = np.zeros((20,6))
        f[2:5,[0,2]] = 1
        f[7:10,[1,2]] = 1
        f[11,4] = np.nan
        k = np.full(6,7)
        i = np.array([12,12,12,12,12,11])
        expected = ["before","after","both","neither","missing","short"]
        np.testing.assert_array_equal(s.timing(f,i,np.arange(6),k),expected)
        f[12:] = 1
        np.testing.assert_array_equal(s.timing(f,i,np.arange(6),k),expected)

    def test_hierarchy(self):
        t = pd.DataFrame(dict(F3=[1.,1,1,0,np.nan],HF=[1.,1,0,0,np.nan],HFL=[1.,0,0,0,np.nan],
                              V5=[1.,1,0,0,np.nan],V10=[0.,1,0,0,np.nan]))
        np.testing.assert_equal(s.priority(t,"Layer"),[2,2,1,0,0])
        np.testing.assert_equal(s.priority(t,"LayerL"),[3,2,1,0,0])
        np.testing.assert_equal(s.priority(t,"Vrank"),[2,3,1,0,0])

    def test_random_count(self):
        t = pd.DataFrame(dict(i=[2,2,4,4,4], F3=[1.,0,0,1,1]))
        for k in range(20):
            x = s.priority(t,"R3",k)
            self.assertEqual((x[:2].sum(), x[2:].sum()),(1,2))

    def test_date_matching(self):
        df = pd.DataFrame(dict(day=[1,1,2,2,2,3],net120=[1,0,2,2,0,3],a=[10,0,0,2,1,9]))
        a, d = s.matching(df,"a")
        self.assertEqual((a["days"],a["winners"],a["others"],a["delta"]),(2,3,2,5))
        np.testing.assert_equal(d.to_numpy(),[10,0])

    def test_exact_ratio(self):
        # 10% invested at par, half the position value lost by the trough
        self.assertEqual(exact_drawdown((1,2,0),[(1,0)],[2],[[1.,.5]]), Fraction(-5))
        self.assertEqual(exact_drawdown((1,2,0),[(1,0),(1,1)],[2,2],[[1.,.5],[1.,.75]]),Fraction(-15,2))


class Files(unittest.TestCase):
    def read(self, name):
        return pd.read_csv(s.OUT / (name+".csv"))

    def test_previous(self):
        seeds = self.read("seeds")
        self.assertEqual(len(seeds),15000)
        s.verify(seeds)

    def test_scorecard(self):
        acc = self.read("accounts")
        self.assertTrue(s.plateau(acc))
        pd.testing.assert_frame_equal(s.compare(self.read("seeds")),acc,rtol=0,atol=1e-7)

    def test_no_rounded_sign_override(self):
        raw = self.read("raw_risk")
        a = self.read("accounts")
        np.testing.assert_array_equal(a.variant,raw.variant)
        a["risk_F3"] = raw.risk_F3
        self.assertFalse(s.verdict(a).passed.any())
        prec = self.read("precision")
        self.assertEqual(prec.exact_tie.sum(),11)
        self.assertEqual(prec.delta.median(),0)
        self.assertEqual((prec.delta>0).sum(),92)
        self.assertTrue(self.read("layer_audit").passed.item())

    def test_events(self):
        hit = self.read("events")
        hit = hit[hit.segment==s.ALL]
        self.assertEqual(hit[hit.test=="ratio"].n.sum(),1038)
        self.assertEqual(hit[hit.test=="seq16"].n.sum(),1288)
        self.assertEqual(hit[hit.test=="seq16_common"].n.sum(), hit[hit.test=="seq11_common"].n.sum())
        q = hit[hit.test=="Q"].iloc[0]
        self.assertEqual((q.n,q.n100,q.n50),(3876,57,222))

    def test_cases(self):
        ep = self.read("episodes")
        self.assertEqual(len(ep),4248)
        self.assertEqual(ep[ep.net120>=1].stock.nunique(),34)
        x = self.read("matched")
        self.assertTrue((x.days>=x.clean_days).all())

    def test_replay(self):
        x = self.read("stress").set_index("scenario")
        self.assertTrue(x.gain.gt(0).all())
        self.assertEqual(len(x),12)
        self.assertAlmostEqual(x.loc["base","gain"],2.54317,places=5)

    def test_reports(self):
        for ext in ("html","md"):
            html = (s.OUT.parent / ("lin_round22_20261222."+ext)).read_text(encoding="utf8")
            for label in ["2026-12-18","29.14","26.62","分層","120","精確"]:
                self.assertIn(label,html)
