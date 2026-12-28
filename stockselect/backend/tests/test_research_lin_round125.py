import hashlib
import unittest

import numpy as np

import research_lin_round125 as q


class GroupTest(unittest.TestCase):
    def test_mixed_up_keeps_the_sizes(self):
        code = np.array([[0, 0, 1, 2, -1, -1], [0, 0, 1, 2, 1, -1], [0, 1, 1, 2, 1, -1]])
        got = q.mixed_up(code, np.random.default_rng(3))
        self.assertTrue((got == got[0]).all())                                   # for good
        self.assertEqual(sorted(got[0].tolist()), [-1, 0, 1, 1, 1, 2])           # the latest industries, dealt again
        self.assertEqual(got[0, 5], -1)

    def test_caps_are_dealt_evenly(self):
        self.assertEqual(q.settings().cap.value_counts().to_dict(), {2: 250, 3: 250})


class BooksTest(unittest.TestCase):
    """A small market with one evening on which seven stocks break out."""

    def market(self, T=12, J=7):
        from types import SimpleNamespace
        import pandas as pd
        yes = np.ones((1, J), bool)
        price = np.full((T, J), 10.)
        return SimpleNamespace(days=pd.bdate_range("2024-01-01", periods=T), t=np.array([2]), t0=3, pool=yes, breakout=yes, revenue=yes, pattern=yes, tier=np.zeros((1, J), int), above=np.ones(T, bool), bear=np.zeros(T, bool),
                               o=price, close=price, low=price, sell=np.ones((T, J), bool), final=np.full(J, -1))

    def play(self, groups, cap, slots=5):
        m = self.market()
        order = np.array([[7., 6, 5, 4, 3, 2, 1]]) / 10                          # the first stock comes first
        return q.books(m, dict(slots=slots, stop=20, trail=15), lambda k: (np.arange(7), np.tile(order, (4, 1))), groups, cap, n=4)

    def test_limit(self):
        code = np.tile([0, 0, 0, 1, 0, 1, -1], (12, 1))
        _, bought, passed = self.play([None, code], 2)
        self.assertEqual(bought[:, 0, 3].tolist(), [5, 5])                       # 0 1 _ 3 _ 5 6: the places go to stocks further down the list
        self.assertEqual(passed[:, 0, 3].tolist(), [0, 2])
        _, bought, passed = self.play([None, np.zeros_like(code)], 2)
        self.assertEqual(bought[:, 0, 3].tolist(), [5, 2])                       # one industry only: the other places stay empty
        self.assertEqual(passed[1, 0, 3], 5)

    def test_unknown_industry_is_never_full(self):
        _, bought, passed = self.play([None, np.full((12, 7), -1)], 1)
        self.assertEqual((bought[1, 0, 3], passed.sum()), (5, 0))


class DesignTest(unittest.TestCase):
    def test_design_is_the_committed_one(self):
        text = (q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(hashlib.sha256(text).hexdigest(), "3ec361cdc18248251649a0a3812bea7e3e6f01cf67a7a2ac582023b06d117958")


if __name__ == "__main__":
    unittest.main()
