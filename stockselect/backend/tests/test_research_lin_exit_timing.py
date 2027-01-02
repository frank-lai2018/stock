import research  # noqa: F401
import unittest
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_exit_timing as n
from research_lin_round52 import BUY, COST, SELL, RULES, bits


def one_stock(low, close, opening, bear=(), locked=()):
    """One stock that is bought at the opening of day 1 and never again."""
    T = len(close)
    day = lambda v: np.array(v, float)[:, None]
    return SimpleNamespace(key="2017-26", days=pd.bdate_range("2020-01-01", periods=T), ids=pd.Index(["1101"]), t0=0, t=np.array([0]), pool=np.ones((1, 1), bool), breakout=np.ones((1, 1), bool), revenue=np.ones((1, 1), bool),
                           pattern=np.ones((1, 1), bool), tier=np.zeros((1, 1)), above=np.ones(T, bool), bear=np.isin(np.arange(T), bear), o=day(opening), low=day(low), close=day(close), sell=~np.isin(np.arange(T), locked)[:, None], final=np.array([-1]))


def sold(accounts, m):
    """Day and return of the only trade."""
    log = []
    accounts(m, bits(*RULES), 1, slots=1, loss=.20, fall=.15, log=log)
    (day,), (ret,) = (np.concatenate([part[k] for part in log]) for k in (0, 4))
    return int(day), float(ret)


class ExitTimingTest(unittest.TestCase):
    def after_costs(self, price, paid=100.):
        return price * SELL / (paid * BUY) - COST - 1

    def test_only_the_stop_during_the_day_waits(self):
        later, opening = n.next_morning(), [100, 100, 100, 92, 90]
        plunge = one_stock([100, 99, 70, 91, 90], [100, 100, 95, 92, 90], opening)
        for accounts, day, price in ((n.r52.accounts, 2, 80 * BUY), (later, 3, 92)):
            got = sold(accounts, plunge)
            self.assertEqual(got[0], day)
            self.assertAlmostEqual(got[1], self.after_costs(price))
        gap = one_stock([100, 99, 70, 91, 90], [100, 100, 95, 92, 90], [100, 100, 75, 92, 90])           # opens below the stop: known in the evening only
        self.assertAlmostEqual(sold(n.r52.accounts, gap)[1], self.after_costs(75))
        self.assertAlmostEqual(sold(later, gap)[1], self.after_costs(92))
        for m, day in ((one_stock([100, 99, 84, 83, 80.5], [100, 100, 85, 84, 82], [100, 100, 99, 88, 84]), 3), (one_stock([100] * 5, [100] * 5, [100] * 5, bear=[2]), 3)):
            self.assertEqual(sold(n.r52.accounts, m), sold(later, m))                                     # the two other rules are the same
            self.assertEqual(sold(later, m)[0], day)
        locked = one_stock([100, 99, 70, 70, 71], [100, 100, 95, 70, 72], [100, 100, 100, 70, 71], locked=[3])
        self.assertAlmostEqual(sold(later, locked)[1], self.after_costs(71))                              # no buyers in the morning: the next one

    def test_which_rule_ended_it(self):
        ask = lambda m: n.reason(m, 1, 0, .20, .15)
        self.assertEqual(ask(one_stock([100, 99, 70, 91, 90], [100, 100, 95, 92, 90], [100] * 5)), "stop")
        self.assertEqual(ask(one_stock([100, 99, 84, 83, 80.5], [100, 100, 85, 84, 82], [100] * 5)), "trail")
        self.assertEqual(ask(one_stock([100] * 5, [100] * 5, [100] * 5, bear=[2])), "weak")
        self.assertIsNone(ask(one_stock([100] * 5, [100] * 5, [100] * 5, bear=[4])))
        gone = one_stock([100] * 5, [100] * 5, [100] * 5)
        gone.final[0] = 3
        self.assertEqual(ask(gone), "gone")

    def test_saved_numbers_say_what_the_guide_says(self):
        t = pd.read_csv(n.OUT, encoding="utf-8-sig")
        self.assertEqual(t.groupby("who").size().to_dict(), dict(Q=3, E2=3))
        self.assertLess((t.next_morning_cagr - t.during_day_cagr).abs().max(), .2)
        self.assertLess((t.next_morning_mdd - t.during_day_mdd).abs().max(), .5)
        full = t[t.segment == n.r61.FULL].set_index("who")
        self.assertEqual(full[["during_day_cagr", "next_morning_cagr"]].round(1).loc["Q"].tolist(), [34.3, 34.4])
        self.assertEqual(full[["during_day_cagr", "next_morning_cagr"]].round(1).loc["E2"].tolist(), [24.4, 24.5])
        self.assertTrue((full.stop / full[["trail", "weak", "stop", "gone"]].sum(axis=1) < .02).all())


if __name__ == "__main__":
    unittest.main()
