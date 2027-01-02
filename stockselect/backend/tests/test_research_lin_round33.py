import research  # noqa: F401
import unittest
import numpy as np
import pandas as pd
import research_lin_round33 as r


class TestMatching(unittest.TestCase):
    def test_peer_pool(self):
        raw = np.tile([0., 0., -.1, 20e6], (7, 1))
        raw[5, 3] -= 1
        raw[6, 1] = np.nan
        ids = np.array(["A", "B", "D", "C", "X", "E", "F"])
        p, pool = r.match(raw, np.array(list("aaaabaa")), ids, [0, 1])
        self.assertEqual(set(pool), {2, 3, 4})
        for j in [0, 1]:
            self.assertEqual(p[j][0], 3)
            self.assertEqual(list(p[j][2]), [3, 2])
            np.testing.assert_array_equal(p[j][1], np.zeros(4))

    def test_no_peer(self):
        raw = np.tile([0., 0., -.1, 20e6], (2, 1))
        self.assertEqual(r.match(raw, np.array(["a","b"]), np.array(["X","Y"]), [0])[0], {})

    def test_features_asof(self):
        b = pd.concat({"c":pd.DataFrame(np.arange(1., 75)), "amt":pd.DataFrame([30e6]*74)}, axis=1)
        np.testing.assert_allclose([v[59,0] for v in r.features(b)],
                                   [v[-1,0] for v in r.features(b.iloc[:60])])
        self.assertTrue(np.isnan(r.features(b)[2][58,0]))

    def test_spacing_boundary(self):
        x = pd.DataFrame(dict(day=list("abcde"), i=[10,71,72,73,74], action=["buy"]*3+["skip","buy"],
                              period=["p"]*4+["q"]))
        self.assertEqual(r.spaced_days(x), list("acde"))

    def test_no_replacement(self):
        idx = pd.bdate_range("2020-01-01", periods=122)
        base = pd.DataFrame(10., index=idx, columns=list("ABC"))
        b = pd.concat(dict(c=base, o=base, h=base+1, l=base-1, amt=base*3e6, vol=base*100), axis=1)
        b.loc[idx[60],("h","B")] = 9.
        ev = pd.DataFrame([dict(i=59, j=0, action="buy")])
        out = r.study(b, {"sector":["x"]*3}, ev, "x", 121)
        self.assertEqual(out.peer.iloc[0], "B")
        self.assertEqual(out.status.iloc[0], "incomplete")
        self.assertEqual(r.study(b, {"sector":["x"]*3}, ev, "x", 120).status.iloc[0], "short")


class TestResearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hist = pd.read_csv(r.OUT/"history.csv", dtype={"stock":str, "peer":str})
        cls.summary = pd.read_csv(r.OUT/"summary.csv")
        cls.live = pd.read_csv(r.OUT/"forward_posthoc.csv")

    def test_no_same_day_signal_as_peer(self):
        for _, x in self.hist.groupby("day"):
            self.assertFalse(set(x.stock) & set(x.peer.dropna()))
            self.assertTrue(x["count"].eq(len(x)).all())

    def test_weight_and_interval(self):
        buy = self.hist.query("action == 'buy' and status == 'paired'")
        day = buy.groupby("day").delta.mean().reset_index()
        main = self.summary.query("period == 'all' and method == 'main' and action == 'buy'").iloc[0]
        self.assertEqual((main.pairs, main.days), (291, 113))
        self.assertEqual((main.ahead, main.tied), (54, 16))
        self.assertAlmostEqual(main.positive_days, 100*54/113)
        self.assertAlmostEqual(main.delta, day.delta.mean())
        self.assertNotAlmostEqual(main.delta, buy.delta.mean())
        np.testing.assert_allclose([main.low, main.high], r.bootstrap(day), atol=1e-8)
        self.assertLess(main.low, 0)

    def test_round6(self):
        baseline = pd.read_csv(r.OUT/"round6_check.csv")
        for row in baseline.itertuples():
            x = self.hist.query("period == @row.period and action == @row.action and trade == 'closed'")
            independent = r.f.g.independent(x.sort_values("i", kind="stable"))
            self.assertEqual(len(independent), row.n)
            self.assertAlmostEqual(round(independent.signal.mean(),2), row.mean)

    def test_observations(self):
        self.assertTrue(self.live.period.eq("posthoc").all())
        buy = self.live[self.live.action=="buy"]
        self.assertEqual(len(buy), 80)
        self.assertEqual(buy.peer.nunique(), 66)
        self.assertTrue(buy.right.eq("2026-12-16").all())
        self.assertTrue(buy.confirmed.eq("2026-12-21").all())
        self.assertEqual(buy.left.eq("2026-11-23").sum(), 72)
        self.assertTrue(self.live[self.live.trade=="pending"].delta.isna().all())
        self.assertFalse(self.live.trade.eq("closed").any())
        self.assertAlmostEqual(buy.delta.mean(), -.001988, places=5)
