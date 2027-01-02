import research  # noqa: F401
import hashlib
import unittest
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round123 as q
import research_lin_round123_html as h
from test_research_lin_round53 import Report


class CustodyTest(unittest.TestCase):
    def setUp(self):
        self.days, self.ids = pd.bdate_range("2024-01-01", periods=20), ["1111", "2222"]
        z = [("1111", "2024-01-03", "2024-01-05"), ("1111", "2024-01-08", "2024-01-09"), ("1111", "2024-01-15", "2024-01-16"), ("9999", "2024-01-03", "2024-01-05")]
        self.z = pd.DataFrame(z, columns=["stock", "start", "end"]).assign(start=lambda v: pd.to_datetime(v.start), end=lambda v: pd.to_datetime(v.end))
        self.inside = q.custody(self.z, self.days, self.ids)

    def test_custody_joins_spells_that_touch(self):
        self.assertEqual(np.flatnonzero(self.inside[:, 0]).tolist(), [2, 3, 4, 5, 6, 10, 11])          # Friday and the Monday after it are neighbours
        self.assertFalse(self.inside[:, 1].any())

    def test_events(self):
        low, close, line = np.full((20, 2), 10.), np.full((20, 2), 12.), np.full((20, 2), 9.)
        line[[3, 4], 0], line[11, 0] = 11, 11
        close[3, 0] = 10.5                                                       # touched, but closed below: does not count
        low[8, 0], line[8, 0] = 10, 11                                           # touched while free: does not count
        e = q.events(self.inside, low, close, line)
        self.assertEqual({k: np.flatnonzero(v[:, 0]).tolist() for k, v in e.items()}, dict(released=[6, 11], touched=[4, 11], locked=[1, 9]))
        line[5, 0] = 11                                                          # a second touch in the same spell
        self.assertEqual(np.flatnonzero(q.events(self.inside, low, close, line)["touched"][:, 0]).tolist(), [4, 11])
        still = np.vstack([self.inside[:-1], [[True, True]]])
        self.assertFalse(q.events(still, low, close, line)["released"][-1].any())                     # still locked on the last day of the data

    def market(self):
        T, J = 20, 40
        t = np.arange(T - 1)
        yes = np.ones((T - 1, J), bool)
        breakout = np.zeros_like(yes)
        breakout[:, :10] = True
        return SimpleNamespace(t=t, days=self.days, pool=yes, revenue=yes, pattern=yes, breakout=breakout, above=np.r_[np.ones(15, bool), np.zeros(5, bool)])

    def test_rules(self):
        inside = np.zeros((20, 40), bool)
        inside[4:7, [0, 20]] = True                                              # one stock that breaks out, one that does not
        z = self.market()
        got, n = q.versions(z, inside, 1)
        change = lambda way: got[way].breakout.astype(int) - z.breakout
        self.assertEqual([tuple(map(int, v)) for v in np.argwhere(change("skip"))], [(3, 0), (4, 0), (5, 0)])          # bought on the next morning, so the evening before every locked day
        self.assertEqual([tuple(map(int, v)) for v in np.argwhere(change("again") > 0)], [(k, 20) for k in range(6, 6 + q.FRESH)])
        self.assertEqual(n, dict(wanted=150, locked=3, more=5))
        for way, sign in (("skip", -1), ("again", 1)):
            self.assertEqual((change(way) * sign).sum(axis=1).tolist(), (change(f"{way}_random") * sign).sum(axis=1).tolist())
        self.assertFalse((change("again_random") > 0)[:, 20].any())
        self.assertTrue((q.versions(z, inside, 1)[0]["skip_random"].breakout == got["skip_random"].breakout).all())
        self.assertFalse((q.versions(z, inside, 2)[0]["again_random"].breakout == got["again_random"].breakout).all())

    def test_nothing_is_added_below_the_line(self):
        inside = np.zeros((20, 40), bool)
        inside[13:15, 20] = True
        got, n = q.versions(self.market(), inside, 1)
        self.assertEqual(n["more"], 1)                                           # released on day 14, the last evening above the line

    def test_design_is_the_committed_one(self):
        text = (q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(hashlib.sha256(text).hexdigest(), "1934505d6c72581b2285304f7f20c4b66554198bc7ac44beb95b772453dbf693")

    def test_dates(self):
        self.assertEqual(q.day_of(" 115/11/25"), pd.Timestamp("2026-11-25"))

    def test_answers(self):
        """Yearly gaps that are clearly above zero in both groups count as right, a single group does not."""
        rows = [dict(who=w, name=c, after=20, year=y, events=20, stocks=9, value=v + .1 * (y % 3), mean=1.) for w in q.GROUPS for c, v in (("released", 3), ("touched", 3 if w == "others" else -.1), ("locked", -3)) for y in range(2012, 2027)]
        luck = [dict(who=r["who"], name=r["name"], year=r["year"], value=np.array([5., -5.])) for r in rows]
        got = q.judged(q.summed(pd.DataFrame(rows)), luck).set_index("claim")
        self.assertEqual(got.answer.to_dict(), dict(released="說對了", touched="只在非電子股對", locked="說反了"))
        self.assertTrue((got.both_luck == 50).all())


class ResultTest(unittest.TestCase):
    def test_nothing_is_missing(self):
        d, s, g = q.read("results"), q.read("same_as_before"), q.read("yearly_gaps")
        self.assertEqual((len(d), int(s.runs.sum())), (500 * 3 * 5 * 4, 6000))
        self.assertLess(s[["cagr", "mdd", "entries"]].max().max(), 1e-6)
        self.assertFalse(d.duplicated(["who", "way", "n", "segment"]).any() or g.duplicated(["who", "name", "after", "year"]).any())
        self.assertTrue((g.events >= q.FEW).all())


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 18


if __name__ == "__main__":
    unittest.main()
