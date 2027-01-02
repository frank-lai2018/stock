import research  # noqa: F401
import csv
import hashlib
import unittest

import numpy as np
import pandas as pd

import research_lin_round122 as q
import research_lin_round122_html as h
from research_lin_round121 import thinned
from test_research_lin_round53 import Report

SEAL = "5d1d124be137ac99f7d51312aeee980bf6ee2714e6df71aaf2f5d5327178b2f3"


class SplitTest(unittest.TestCase):
    def setUp(self):
        self.days = pd.bdate_range("2019-12-20", "2022-03-01")
        self.rng = np.random.default_rng(1)

    def walks(self, n, t0=3):
        v = np.exp(np.cumsum(self.rng.normal(.0004, .015, (n, len(self.days))), axis=1))
        v[:, :t0] = 1
        return v

    def test_design_is_the_committed_one(self):
        text = (q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(hashlib.sha256(text).hexdigest(), SEAL)

    def test_turns(self):
        self.assertEqual([str(self.days[i].date()) for i in q.turns(self.days, 3)], ["2020-01-01", "2021-01-01", "2022-01-03"])
        self.assertEqual([str(self.days[i].date()) for i in q.turns(self.days, 8)], ["2021-01-01", "2022-01-03"])      # starts on the first day of 2020: nothing to set back

    def test_groups_use_every_setting_once(self):
        g = q.groups()
        self.assertEqual((g.shape, len(np.unique(g))), ((100, 5), 500))
        self.assertTrue((g == q.groups()).all())

    def test_split_by_hand(self):
        """Money followed day by day in plain numbers."""
        a, b, when = self.walks(3), self.walks(1), q.turns(self.days, 3)
        got, lost = q.split([a, b], [.6, .4], [q.RULE, q.ETF], 3, when)
        for i in range(3):
            x, y, paid = .6, .4 / 1.002425, 0
            for d in range(3, len(self.days)):
                x, y = x * a[i, d] / a[i, d - 1], y * b[0, d] / b[0, d - 1]
                total = x + y
                if d in when:
                    over = x - .6 * total                                        # what the account of the rules holds too much of
                    cost = over * .007 + over * .002425 if over > 0 else -over * .003425 - over * .007
                    paid += cost / total
                    total -= cost
                    x, y = .6 * total, .4 * total
                self.assertAlmostEqual(got[i, d], total, places=10)
            self.assertAlmostEqual(lost[i], paid, places=10)

    def test_splits_that_change_nothing(self):
        a, b, when, free = self.walks(4), self.walks(1), q.turns(self.days, 3), (0., 0.)
        np.testing.assert_allclose(q.split([a, a], [.5, .5], [free, free], 3, when)[0], a)
        np.testing.assert_allclose(q.split([a, b], [1, 0], [q.RULE, q.ETF], 3, when)[0], a)
        np.testing.assert_allclose(q.split([a, b], [0, 1], [q.RULE, q.ETF], 3, when)[0][:, 3:], np.repeat(b[:, 3:], 4, axis=0) / 1.002425)

    def test_as_deep(self):
        a, b = self.walks(6), self.walks(6) ** 1.6
        x, y = q.as_deep(a, b)
        fall = q.r53.falls
        np.testing.assert_allclose(fall(x), np.maximum(fall(a), fall(b)), atol=1e-6)
        np.testing.assert_allclose(fall(y), np.maximum(fall(a), fall(b)), atol=1e-6)
        calm = fall(a) >= fall(b)
        np.testing.assert_array_equal(x[calm], a[calm])                          # the shallower one stays as it is
        np.testing.assert_array_equal(y[~calm], b[~calm])
        want = q.r53.diluted(b[calm], fall(a[calm]))
        np.testing.assert_allclose(thinned(b[calm], fall(a[calm]), q.STEPS)[1][:, -1], (want[1] if isinstance(want, tuple) else want)[:, -1], rtol=1e-5)

    def test_yearly_growth(self):
        a = self.walks(3)
        g = q.yearly_growth(self.days, a)
        self.assertEqual(list(g), [2019, 2020, 2021, 2022])
        self.assertAlmostEqual(sum(g.values()), 100 * float(np.log(a[:, -1] / a[:, 0]).mean()), places=8)


class ResultTest(unittest.TestCase):
    def test_accounts_that_change_nothing(self):
        s, old = q.read("sane"), q.read("same_as_before")
        self.assertEqual((len(s), int(old.runs.sum())), (12, 6000))
        self.assertLess(s[["halves", "nothing", "everything"]].max().max(), 1e-6)
        self.assertLess(old[["cagr", "mdd", "entries"]].max().max(), 1e-4)

    def test_nothing_is_missing(self):
        d, p, y = q.read("results"), q.read("pairs"), q.read("years")
        self.assertEqual((len(d), len(p), len(y)), (500 * 4 * (3 * 6 + 1), 500 * 4 * (3 * 3 + 2), 15 * 11))
        self.assertFalse(d.duplicated(["who", "n", "segment", "way"]).any() or p.duplicated(["who", "n", "segment", "way", "base"]).any() or d.isna().any().any() or p.isna().any().any())


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 12

    def saved(self, name, *keys):
        with open(q.OUT / f"{name}.csv", encoding="utf-8-sig", newline="") as file:
            return {tuple(r[k] for k in keys): r for r in csv.DictReader(file)}

    def test_report_numbers_match_csv(self):
        text, sign = self.text(), lambda v: f"{float(v):+.1f}".replace("-", "−")
        gates, levels, against = self.saved("gates", "way", "who", "gate"), self.saved("levels", "who", "way", "segment"), self.saved("against", "who", "way", "base", "segment")
        row = lambda start: next(x for x in text.splitlines() if x.startswith(start))
        for who, title in h.WHO_NAME.items():
            for way in ("now", "half", "five"):
                r, line = levels[who, way, q.FULL], row(f"| {title}，{q.WAYS[way]} |")
                for part in (f" {float(r['cagr']):.1f}% ", f" {sign(r['mdd'])}% ", f" {float(r['low']):.1f}% ", f" {float(r['ahead']):.0f}% |"):
                    self.assertIn(part, line)
            self.assertIn(f" {sign(against[who, 'half', 'now', q.FULL]['gain'])} 點 ", row(f"| {title}，一半抱 0050，和只照規則比 |"))
        done = [sum(v["passed"] == "True" for k, v in gates.items() if k[:2] == c) for c in h.COMBOS]
        self.assertEqual(row("| 通過項數 |").strip("| ").split(" | ")[1:], [f"{d}／{sum(k[:2] == c for k in gates)}" for d, c in zip(done, h.COMBOS)])


if __name__ == "__main__":
    unittest.main()
