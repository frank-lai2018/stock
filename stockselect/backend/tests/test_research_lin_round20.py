import research  # noqa: F401
import unittest

import numpy as np
import pandas as pd

import research_lin_round20 as r


class Signals(unittest.TestCase):
    def test_margin_uses_yesterday_only(self):
        m = np.full((24, 4), 10.)
        m[20] = [8, np.nan, 11, 0]
        m[0, 3] = 0
        m[21] = [12, 3, 3, 5]
        valid, down = r.margin_flags(m, np.full(4, 21), np.arange(4))
        np.testing.assert_array_equal(valid, [True, False, True, False])
        np.testing.assert_array_equal(down, [True, False, False, False])

    def test_open_limits(self):
        buy, sell = r.open_masks(np.array([np.nan, 0, 90, 100, 110]), np.full(5, 100))
        np.testing.assert_array_equal(buy, [0, 0, 1, 1, 0])
        np.testing.assert_array_equal(sell, [0, 0, 0, 1, 1])

    def test_placebo_preserves_daily_counts(self):
        days = np.array([3, 5, 5, 5, 5, 8, 8])
        ok = np.array([0, 1, 0, 1, 0, 1, 1], bool)
        for seed in range(20):
            idx = r.placebo(days, ok, seed)
            np.testing.assert_array_equal(days[idx], days[ok])
            self.assertEqual(len(set(idx)), len(idx))
            np.testing.assert_array_equal(idx, r.placebo(days, ok, seed))

    def test_breakout_does_not_use_friday(self):
        dates = pd.bdate_range(end="2026-12-18", periods=100)
        b = pd.DataFrame(10., index=dates, columns=pd.MultiIndex.from_product([["o","h","c","amt"], ["A"]]))
        b[("amt", "A")] = 25e6
        b.loc[dates[-2], ("c", "A")] = 12
        b.loc[dates[-2], ("h", "A")] = 12
        tw = pd.Series(np.arange(100), index=dates)
        x = r.signals(b, tw, 80)
        self.assertEqual(x.i.tolist(), [98])
        b.iloc[-1] = 10000
        pd.testing.assert_frame_equal(r.signals(b, tw, 80), x)

    def test_closed_week_blocks_breakouts_only_in_the_old_way(self):
        dates = pd.bdate_range(end="2026-12-18", periods=105)
        dates = dates[(dates < "2026-11-16") | (dates > "2026-11-20")]          # 整週休市
        b = pd.DataFrame(10., index=dates, columns=pd.MultiIndex.from_product([["o","h","c","amt"], ["A"]]))
        b[("amt", "A")] = 25e6
        b.loc[dates[-2], [("c", "A"), ("h", "A")]] = 12
        tw = pd.Series(np.arange(100), index=dates)
        self.assertEqual(r.signals(b, tw, 80).i.tolist(), [])
        self.assertEqual(r.signals(b, tw, 80, closed="skip").i.tolist(), [98])

    def test_nested_filters_and_ranks(self):
        t = pd.DataFrame(dict(revenue=[True, True, False, True], q=[2, 1, 4, 3],
                              down=[False, True, True, True], ext=[.1, .2, .4, .3]))
        for v, keep in dict(B=[0,1,3], Q=[0,3], QP=[0,3], MP=[0,3], M=[3], NQ=[0,2,3], N=[0,1,2,3]).items():
            np.testing.assert_array_equal(r.select(t, v)[0], keep)
        self.assertGreater(r.select(t, "QP")[1][0], r.select(t, "QP")[1][3])
        self.assertGreater(r.select(t, "MP")[1][3], r.select(t, "MP")[1][0])


class Outputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = pd.read_csv(r.OUT / "seeds.csv")
        cls.pairs = pd.read_csv(r.OUT / "paired.csv")

    def test_replication(self):
        r.check(self.data)

    def test_complete(self):
        counts = self.data.groupby(["pool", "variant", "segment"]).seed.nunique()
        self.assertEqual(len(counts), 88)
        self.assertTrue((counts == 200).all())
        self.assertEqual(len(self.data), 17600)

    def test_pairs(self):
        pd.testing.assert_frame_equal(r.paired(self.data), self.pairs, atol=1e-7, rtol=0)

    def test_verdict(self):
        v = r.verdict(self.pairs)
        self.assertEqual(v.loc[v.passed, ["pool", "variant"]].values.tolist(), [["tech", "Q"]])
        self.assertEqual(v[(v.pool == "market") & (v.variant == "Q")].failed.item(), "periods")

    def test_placebo_is_required(self):
        p = self.pairs.copy()
        p.loc[p.base == "R", "gain"] = 0
        self.assertFalse(r.verdict(p).passed.any())

    def test_year_omissions(self):
        omit = pd.read_csv(r.OUT / "omit_year.csv")
        self.assertEqual(omit.groupby("pool").omit.nunique().tolist(), [10, 10])
        self.assertTrue((omit.gain > 0).all())

    def test_reports(self):
        for suffix in ["html", "md"]:
            t = (r.OUT.parent / ("lin_round20_20261222." + suffix)).read_text(encoding="utf-8")
            for s in ["22.48", "18.28", "2012", "0050", "2026-12-18"]:
                self.assertIn(s, t)
