import research  # noqa: F401
import unittest

import numpy as np
import pandas as pd

import research_lin_round15 as r


def candles(rows, high=False):
    pre = np.linspace(130, 100, 65)
    raw = [(p, p + 1, p - 1, p) for p in pre] + rows
    if high:
        raw = [(200-o, 200-l, 200-h, 200-c) for o, h, l, c in raw]
    frames = [pd.DataFrame(x, dtype=float) for x in zip(*raw)]
    return [*frames, frames[0].notna()]


def hit(rows, high=False):
    return {k for k, v in r.signals(*candles(rows, high)).items() if v.iloc[-1, 0]}


class TestRound15(unittest.TestCase):
    def test_long_and_breakout(self):
        for high, keys in [(False, {"S1", "T1"}), (True, {"S2", "T2"})]:
            self.assertTrue(keys <= hit([(100, 104.5, 99.5, 104)], high))
        self.assertNotIn("T1", hit([(100, 102, 99, 101)]))
        self.assertNotIn("S1", hit([(100, 105, 99.5, 104)]))

    def test_shadow_and_steps(self):
        rows = [(99, 100.5, 94, 100), (100, 103, 99, 102), (102, 105, 101, 104)]
        for high, steps in enumerate(r.STEPS.values()):
            for i, key in enumerate(steps):
                self.assertIn(key, hit(rows[:i+1], high))
            self.assertNotIn(steps[2], hit([rows[0], (100, 103, 99, 100), rows[2]], high))
            bars = candles(rows, high)
            bars[-1].iloc[-3] = False
            self.assertFalse(r.signals(*bars)[steps[2]].iloc[-1, 0])

    def test_spindle(self):
        self.assertIn("S5", hit([(99.5, 101, 98, 100)], True))
        self.assertNotIn("S5", hit([(99.5, 101, 98, 100)]))
        self.assertNotIn("S5", hit([(100, 100, 100, 100)], True))

    def test_engulf_and_pierce(self):
        first = (100, 101, 94, 95)
        for high, engulf, pierce in [(False, "T3", "T5"), (True, "T4", "T6")]:
            self.assertIn(engulf, hit([first, (95, 100, 94, 100)], high))
            self.assertNotIn(engulf, hit([first, (96, 100, 94, 100)], high))
            self.assertIn(pierce, hit([first, (93, 99, 92, 98)], high))
            self.assertNotIn(pierce, hit([first, (94, 99, 92, 98)], high))

    def test_stars_and_sequences(self):
        stars = [(100, 101, 94, 95), (94, 95, 93, 94.5), (95, 99, 95, 98)]
        three = [(100, 102, 99, 102), (101, 104, 100, 103.5), (103, 106, 103, 106)]
        for high, star, seq in [(False, "R1", "R3"), (True, "R2", "R4")]:
            self.assertIn(star, hit(stars, high))
            self.assertNotIn(star, hit([stars[0], (94.5, 96, 93, 95), stars[2]], high))
            self.assertIn(seq, hit(three, high))
            self.assertNotIn(seq, hit([*three[:2], (104, 106, 103, 106)], high))

    def test_four_bars_and_sandwich(self):
        rows = [(100, 101, 97, 98), (99, 101, 96, 97), (98, 100, 95, 96), (95, 101, 94, 101)]
        self.assertIn("R5", hit(rows))
        self.assertNotIn("R5", hit(rows[1:]))
        self.assertIn("R6", hit([(100, 103, 99, 102), (102, 103, 100, 101), (101, 104, 100, 103)], True))

    def test_only_past_data(self):
        a = candles([(99, 100.5, 94, 100), (100, 103, 99, 102)])
        b = [f.copy() for f in a]
        for f in b[:4]:
            f.iloc[-1] = np.nan
        before, after = r.signals(*a), r.signals(*b)
        for k in r.NAMES:
            pd.testing.assert_frame_equal(before[k].iloc[:-1], after[k].iloc[:-1])
        self.assertFalse(after["B2"].iloc[-1, 0])

    def test_entry_and_control(self):
        o = pd.DataFrame(100., index=range(8), columns=list("abc"))
        o.loc[1, "a"] = 110.
        o.loc[6] = [121., 99., 200.]
        liq = o.notna()
        liq["c"] = False
        masks = {"S1": liq & (o == 100)}
        masks["S1"]["b"] = False
        d = r.daily(o, o * 0 + 100, liq, masks)
        five = d[d.hold == 5]
        self.assertEqual(len(five), 1)
        self.assertAlmostEqual(five.iloc[0].raw, .1)
        self.assertAlmostEqual(five.iloc[0].excess, .055)
        self.assertAlmostEqual(d[d.hold == 0].iloc[0].excess, .05)
        self.assertFalse((d.hold == 20).any())

    def test_matched_excludes_hit_and_other_bins(self):
        o = pd.DataFrame(100., index=range(7), columns=list("abc"))
        o.iloc[-1] = [110., 105., 120.]
        hit_mask = o < 0
        hit_mask.iloc[0, 0] = True
        bucket = o * 0
        bucket["c"] = 1
        d = r.matched(o, {"S1": hit_mask}, {"S1": (o.notna(), bucket, bucket)})
        self.assertAlmostEqual(d.iloc[0].excess, .05)

    def test_date_weight_and_direction(self):
        dates = pd.date_range("2012-01-01", periods=2)
        frame = pd.DataFrame(dict(day=dates, n=[50, 1], code="S1", raw=[.1, -.05],
                                  excess=[.1, -.05], hold=5, period="2012-16"))
        summary = r.summarize(frame, dates)
        row = summary.query("code=='S1' and hold==5 and period=='2012-26'").iloc[0]
        self.assertAlmostEqual(row.excess, .025)
        self.assertAlmostEqual(row.t, 1/3)
        self.assertFalse(r.decisions(summary).passed.any())
        summary.loc[summary.code.isin(["S1", "S2"]), ["excess", "t"]] = [-.02, -3.]
        verdict = r.decisions(summary).set_index("code")
        self.assertTrue(verdict.loc["S2", "passed"])
        self.assertFalse(verdict.loc["S1", "passed"])

