import research  # noqa: F401
import unittest

import numpy as np
import pandas as pd

import research_lin_round16 as r


def sample(n=30):
    dates = pd.bdate_range("2017-01-02", periods=n)
    return pd.DataFrame({(k, "1234"): v for k, v in dict(o=104., h=106., l=103., c=105., vol=100.,
                                                          amt=25e6).items()}, index=dates)


def scan(b, ratio, starts=(0,)):
    start = b.c < 0
    start.iloc[list(starts)] = True
    return r.paths(b, start, b.c*0+100., ratio, b.c.notna())


class Round16(unittest.TestCase):
    def setUp(self):
        self.b = sample()
        self.ratio = self.b.c*0 + 1.
        self.b.iloc[2] = [102., 104., 98., 100., 80., 25e6]
        self.b.iloc[4] = [105., 110., 104., 108., 120., 25e6]
        self.ratio.iloc[2] = .8
        self.ratio.iloc[4] = 1.2

    def test_first_touch_then_rebreak(self):
        m, rows = scan(self.b, self.ratio)
        self.assertEqual(rows, [(0, 0, 2, 4, 2, "filled")])
        for k, t in zip("PDR", [0, 2, 4]):
            self.assertEqual(np.where(m[k].to_numpy())[0].tolist(), [t])
        self.assertEqual(m["D0"].sum().sum(), 1)

    def test_no_second_chance_for_volume(self):
        self.b.iloc[1] = self.b.iloc[2]
        m, rows = scan(self.b, self.ratio)
        self.assertEqual(rows[0][2:], (None, None, 1, "volume"))
        self.assertTrue(m["D-"].iloc[1, 0])
        self.assertFalse(m["D"].any().any())

    def test_fail_or_missing_before_touch(self):
        for low, last, reason in [(97.99, 101, "failed"), (99, 99.99, "failed"), (np.nan, 101, "missing")]:
            self.b.iloc[1] = [101, 103, low, last, 90, 25e6]
            _, rows = scan(self.b, self.ratio)
            self.assertEqual(rows[0][2:], (None, None, None, reason))

    def test_stop_after_touch_never_removes_d(self):
        self.b.iloc[3] = [101., 103., 98., 99., 80., 25e6]
        _, rows = scan(self.b, self.ratio)
        self.assertEqual(rows[0][2:4], (2, None))

    def test_rebreak_requires_first_close_and_volume(self):
        self.b.iloc[3] = self.b.iloc[4]
        _, rows = scan(self.b, self.ratio)
        self.assertEqual(rows[0][2:4], (2, None))

    def test_windows_and_cooldown(self):
        for touch, again, expected in [(10, 15, (10, 15)), (11, 15, (None, None)), (10, 16, (10, None))]:
            b = sample()
            b.iloc[[touch, again]] = self.b.iloc[[2, 4]].to_numpy()
            vol = b.c*0+1
            vol.iloc[touch] = .7
            vol.iloc[again] = 1.5
            _, rows = scan(b, vol, (0, 1, 20, 21))
            self.assertEqual([x[1] for x in rows], [0, 21])
            self.assertEqual(rows[0][2:4], expected)

    def test_same_exit_and_skipped_trades(self):
        b = self.b
        b.iloc[1, 0], b.iloc[3, 0], b.iloc[21, 0] = 100, 110, 121
        _, rows = scan(b, self.ratio)
        rec = r.same_start(b.o, rows).iloc[0]
        self.assertAlmostEqual(rec.P_net, .21-r.COST)
        self.assertAlmostEqual(rec.D_net, .10-r.COST)
        self.assertAlmostEqual(rec.R_net, 121/104-1-r.COST)
        self.ratio.iloc[2] = 1.1
        _, rows = scan(b, self.ratio)
        rec = r.same_start(b.o, rows).iloc[0]
        self.assertEqual(rec.D_net, 0)
        self.assertAlmostEqual(rec.unfiltered_net, .10-r.COST)

    def test_missing_entry_price_drops_all(self):
        _, rows = scan(self.b, self.ratio)
        o = self.b.o.copy()
        o.iloc[3] = np.nan
        self.assertTrue(r.same_start(o, rows).empty)
        self.assertTrue(r.same_start(self.b.o.iloc[:21], rows).empty)

    def test_volume_excludes_current_bar_and_market_alignment(self):
        b = sample(70)
        b.iloc[-1] = [104, 110, 103, 110, 150, 25e6]
        market = pd.Series(100., index=b.index)
        market.iloc[-1] = 98.
        m, _, p, hi, ratio = r.features(b, market)
        self.assertEqual(ratio.iloc[-1, 0], 1.5)
        self.assertEqual(hi.iloc[-1, 0], 106)
        for f in (p, m["A"], m["E"]):
            self.assertTrue(f.iloc[-1, 0])
        b.iloc[-1, 4] = 149
        m, _, p, _, _ = r.features(b, market)
        self.assertFalse(p.iloc[-1, 0])
        self.assertTrue(m["A-"].iloc[-1, 0])
        self.assertTrue(m["E-"].iloc[-1, 0])

    def test_high_runup_and_two_black(self):
        b = sample(70)
        b.iloc[-4] = [135, 137, 134, 136, 100, 25e6]
        b.iloc[-3] = [136, 136, 131, 134, 60, 25e6]
        b.iloc[-2] = [134, 135, 130, 132, 60, 25e6]
        b.iloc[-1] = [132, 140, 131, 139, 200, 25e6]
        m = r.features(b, b.c.iloc[:, 0])[0]
        self.assertTrue(m["B"].iloc[-1, 0])
        self.assertTrue(m["F"].iloc[-1, 0])
        self.assertFalse(m["A"].iloc[-1, 0])

    def test_support_before_bar(self):
        b = sample(70)
        b.iloc[-3:-1] = [106, 110, 105, 109, 100, 25e6]
        b.iloc[-1] = [109, 110, 105, 109.5, 80, 25e6]
        m = r.features(b, b.c.iloc[:, 0])[0]
        self.assertTrue(m["C"].iloc[-1, 0])
        b.iloc[-1, 2] = 100
        self.assertFalse(r.features(b, b.c.iloc[:, 0])[0]["C"].iloc[-1, 0])

    def test_paired_means_are_same_day_only(self):
        data = pd.DataFrame(dict(code=["D","D-","D"], day=[1,1,2], n=[1,10,5], hold=5, raw=[.2,.1,.8]))
        diff = r.contrast(data)
        self.assertEqual(len(diff), 1)
        self.assertAlmostEqual(diff.delta.iloc[0], .1)

    def test_diagnosis_weights_days_not_stocks(self):
        frame = pd.DataFrame(dict(period="2012-16", day=[1,1,2], reason=["failed","failed","untouched"],
                                  D_net=[0,0,0], P_net=[-.1,-.2,.3], unfiltered_net=[0,0,0]))
        x = r.diagnose(frame)
        self.assertAlmostEqual(x[x.period==r.ALL].delta.sum(), -.075)

