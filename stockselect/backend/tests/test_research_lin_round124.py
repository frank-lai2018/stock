import research  # noqa: F401
import hashlib
import unittest
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round124 as q
import research_lin_round124_html as h
from test_research_lin_round53 import Report


class RankTest(unittest.TestCase):
    def test_ranks(self):
        """Only profitable stocks of the pool count as neighbours, but a profitable stock outside it gets its place too."""
        per = np.r_[np.arange(1., 41), 0, np.nan, 20.5][None]
        pool = np.r_[np.ones(42, bool), False][None]
        r = q.ranks(per, pool)[0]
        self.assertTrue(np.isnan(r[40:42]).all())
        self.assertAlmostEqual(r[0], .5 / 40)
        self.assertAlmostEqual(r[39], 39.5 / 40)
        self.assertAlmostEqual(r[42], .5)
        self.assertTrue(np.isnan(q.ranks(per[:, :20], pool[:, :20])).all())      # too few neighbours to say

    def test_versions(self):
        T, J = 12, 40
        yes = np.ones((T - 1, J), bool)
        z = SimpleNamespace(t=np.arange(T - 1), days=pd.bdate_range("2024-01-01", periods=T), pool=yes, revenue=yes, pattern=yes, breakout=yes & (np.arange(J) < 10), above=np.r_[np.ones(6, bool), np.zeros(6, bool)])
        rank = np.tile(np.r_[np.nan, np.linspace(.1, .9, 9), np.ones(30)], (T, 1))
        ways, count = q.versions(z, rank, .7, 5)
        gone = z.breakout & ~ways["fair"].breakout
        self.assertEqual(np.flatnonzero(gone[0]).tolist(), [7, 8, 9])            # .7, .8 and .9; a company without a ratio stays
        self.assertEqual(count, dict(wanted=60, out=18))
        self.assertFalse(gone[6:].any())                                         # nothing is bought below the line anyway
        self.assertEqual((z.breakout & ~ways["fair_random"].breakout).sum(axis=1).tolist(), gone.sum(axis=1).tolist())

    def test_cuts_are_dealt_evenly(self):
        self.assertEqual(sorted(q.settings().cut.value_counts().tolist()), [166, 167, 167])


class DesignTest(unittest.TestCase):
    def test_design_is_the_committed_one(self):
        text = (q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(hashlib.sha256(text).hexdigest(), "35938c296e7a5af93f6bade6470965795d5bc2f178b27a4c63adda911fa36b7d")


class ResultTest(unittest.TestCase):
    def test_nothing_is_missing(self):
        d, s, x = q.read("results"), q.read("same_as_before"), q.read("quarters")
        self.assertEqual((len(d), int(s.runs.sum())), (500 * 3 * 3 * 4, 6000))
        self.assertLess(s[["cagr", "mdd", "entries"]].max().max(), 1e-6)
        self.assertFalse(d.duplicated(["who", "way", "n", "segment"]).any() or x.duplicated(["who", "kind", "hold", "quarter"]).any())

    def test_a_third_is_a_third(self):
        """A stock at exactly one third is not among the cheapest third; 1 - 2/3 is a little more than 1/3."""
        self.assertFalse(1 / 3 < q.LOW)
        self.assertTrue(1 / 3 < 1 - q.HIGH)


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 18


if __name__ == "__main__":
    unittest.main()
