import research  # noqa: F401
import unittest

import numpy as np
import pandas as pd

import research_lin_round13 as r13


def bars(o, h, l, c, amt=3e7):
    dates = pd.bdate_range("2024-01-01", periods=len(c))
    parts = {k: pd.DataFrame({"S0": v}, index=dates, dtype=float) for k, v in
             (("o", o), ("h", h), ("l", l), ("c", c))}
    parts["amt"] = pd.DataFrame({"S0": amt}, index=dates)
    parts["vol"] = pd.DataFrame({"S0": 1000.0}, index=dates)
    return pd.concat(parts, axis=1)


class Round13Tests(unittest.TestCase):
    def test_neckline_event_is_first_close_below_the_older_low_with_spacing(self):
        close = np.r_[np.linspace(100, 120, 60), np.full(70, 120.0), [99.0, 98.0, 121.0, 97.0]]
        close[10] = 100.5                                   # older low inside the window
        events = r13.neckline_events(close, lo=120, hi=20, spacing=40)
        self.assertEqual(len(events), 1)
        t, ref = events[0]
        self.assertEqual(close[t], 99.0)
        self.assertLess(ref, t - 20)
        self.assertEqual(close[ref], close[t - 120:t - 19].min())

    def test_held_means_never_closing_below_own_low_around_the_reference_day(self):
        cl = np.array([[10, 10], [9, 9], [10, 10], [11, 11], [10.5, 8.5], [12, 12]], float)
        held = r13.held_mask(cl, t=5, ref=1, pad=1)
        self.assertEqual(held.tolist(), [1.0, 0.0])

    def test_reattack_classifies_depth_known_at_the_trigger(self):
        # long red: open 100, close 110, high 111, low 99 -> midpoint 105
        o = np.array([[100], [109], [107], [108]], float)
        h = np.array([[111], [109.5], [108], [113]], float)
        c = np.array([[110], [108], [107.5], [112]], float)
        shallow_l = np.array([[99], [106], [105.5], [107]], float)
        self.assertEqual(r13.reattack(o, h, shallow_l, c, 0, 0), (3, "shallow"))
        deep_l = np.array([[99], [106], [101], [107]], float)
        self.assertEqual(r13.reattack(o, h, deep_l, c, 0, 0), (3, "deep"))
        broken_c = np.array([[110], [108], [98], [112]], float)
        self.assertEqual(r13.reattack(o, h, deep_l, broken_c, 0, 0), (3, "broken"))
        no_pull = np.array([[110], [112], [113], [114]], float)
        self.assertEqual(r13.reattack(o, h, shallow_l, no_pull, 0, 0), (None, None))

    def test_gap_retest_is_judged_on_the_close_versus_the_gap_bottom(self):
        n = 30
        c = np.r_[np.linspace(90, 100, 22), [106, 107, 105, 103.5, 104, 104, 104, 104]]
        h, l, o = c + 0.5, c - 0.5, c.copy()
        l[22] = 104.0                                       # gap: low 104 > prior high 100.5 * 1.01
        b = bars(o, h, l, c)
        liquid = np.ones((n, 1), bool)
        tests = r13.gap_tests(b, liquid)
        self.assertEqual(tests[0][:2], (22, 25))            # day 25 low 103.0 re-enters the gap
        self.assertEqual(tests[0][3], "held")               # close 103.5 >= gap bottom 100.5

    def test_base_length_looks_beyond_twelve_weeks_and_flags_unknown_history(self):
        weekly = np.r_[[150.0], np.full(30, 100.0), [120.0]]
        self.assertEqual(r13.base_length(weekly, week_pos=31, ceiling=100.0, cap=156), 31)
        flat = np.full(40, 100.0)
        self.assertTrue(np.isnan(r13.base_length(flat, week_pos=39, ceiling=100.0, cap=156)))
        self.assertEqual(r13.base_length(np.full(200, 100.0), week_pos=199, ceiling=100.0, cap=156), 156)
        holiday = np.r_[[150.0], np.full(30, 100.0), [120.0]]
        holiday[10] = np.nan                                # Lunar New Year week: no trades, keep looking
        self.assertEqual(r13.base_length(holiday, week_pos=31, ceiling=100.0, cap=156), 31)
        late = np.r_[np.full(5, np.nan), np.full(40, 100.0)]
        self.assertTrue(np.isnan(r13.base_length(late, week_pos=44, ceiling=100.0, cap=156, first=5)))

    def test_signals_are_assigned_to_the_snapshot_that_owns_the_period(self):
        self.assertEqual(r13.period_of(pd.Timestamp("2016-08-01"), "old"), "2012-16")
        self.assertIsNone(r13.period_of(pd.Timestamp("2016-08-01"), "new"))
        self.assertEqual(r13.period_of(pd.Timestamp("2024-03-01"), "new"), "2024-26")


if __name__ == "__main__":
    unittest.main()
