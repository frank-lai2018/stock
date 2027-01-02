import research  # noqa: F401
import unittest
from unittest import mock

import numpy as np
import pandas as pd

import research_lin_round12 as r12


class Round12Tests(unittest.TestCase):
    def test_every_variant_pairs_with_the_preregistered_parent(self):
        self.assertEqual(r12.parent("T_trail12"), "X_dual60")
        self.assertEqual(r12.parent("ai9np_X"), "X_dual60")     # isolates the priority effect
        self.assertEqual(r12.parent("ai9np_T15"), "ai9np_X")
        self.assertEqual(r12.parent("nonai_T15"), "nonai_X")
        self.assertEqual(r12.parent("drop10_T15"), "drop10_X")
        self.assertEqual(r12.parent("all_X"), "all_X")
        self.assertTrue(set(r12.R11_SAME) <= set(r12.LINE_A))
        self.assertEqual(len(set(r12.VARIANTS)), len(r12.VARIANTS))

    def test_universes_split_tech_stocks_without_overlap(self):
        stocks = pd.Series(["2330", "3081", "2454", "9999"])
        members = {"3081", "2454"}
        ai9 = r12.universe_mask(stocks, "ai9", members)
        nonai = r12.universe_mask(stocks, "nonai", members)
        self.assertEqual(ai9.tolist(), [False, True, True, False])
        self.assertFalse((ai9 & nonai).any())
        self.assertTrue((ai9 | nonai).all())
        self.assertTrue(r12.universe_mask(stocks, "all", members).all())

    def test_untradable_or_last_day_signals_are_dropped(self):
        enter = np.array([[True, True], [True, False], [True, True]])
        cands = pd.DataFrame(dict(i=[0, 0, 1, 2], j=[0, 1, 1, 0], stock=["A", "B", "B", "A"]))
        kept = r12.tradable(cands, enter)
        self.assertEqual(list(zip(kept.i, kept.j)), [(0, 0), (1, 1)])

    def test_top_winners_use_closed_trades_inside_the_account_period_only(self):
        table = pd.DataFrame(dict(
            stock=["A", "A", "B", "C", "D"], closed=[True, True, True, False, True],
            entry=[10, 12, 11, 15, 5], ret=[0.5, 2.0, 1.0, 9.0, 5.0]))
        self.assertEqual(r12.top_winners(table, t0=10, k=2), ["A", "B"])   # C still open, D before t0

    def test_criteria_follow_the_design(self):
        base = dict(ret_pass=True, beat_0050=True, gain_parent_2017_26=1.0)
        verdict = pd.DataFrame({v: base for v in r12.VARIANTS}).T
        verdict["ret_pass"] = verdict.ret_pass.astype(bool)
        verdict["beat_0050"] = verdict.beat_0050.astype(bool)
        with mock.patch.object(r12, "save"):
            self.assertTrue(r12.criteria(verdict).passed.all())
            verdict.loc["T_trail12", "ret_pass"] = False
            verdict.loc["all_T15", "beat_0050"] = False
            verdict.loc["drop10_T15", "gain_parent_2017_26"] = -0.2
            out = r12.criteria(verdict).set_index("line").passed
        self.assertEqual(out.to_dict(), {"A": False, "B1": True, "B2": False, "C": False})


if __name__ == "__main__":
    unittest.main()
