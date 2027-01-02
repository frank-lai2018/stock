import research  # noqa: F401
import csv
import hashlib
import unittest

import numpy as np
import pandas as pd

import research_lin_round73 as q
import research_lin_round73_audit as audit
import research_lin_round73_html as h
from test_research_lin_round53 import Report

SEAL = "6c135301ed7e6d8441d6d75e132c4705bab5a8b1326a48ac67aac6012b6f0ebc"


def days(*rows):
    """Candles after sixty quiet days around 100."""
    quiet = [(100., 101., 99., 100.)] * 65
    return pd.DataFrame([*quiet, *rows], pd.bdate_range("2020-01-01", periods=65 + len(rows)), ["open", "high", "low", "close"], dtype=float)


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(), SEAL)

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for phrase in ("第 20 個交易日收盤", "過去 3 天大盤漲跌差不多", "重複 10,000 次", "每句的門檻設 1%", "機會不到 5% 才算整套有用", "1,000 個假世界", "實體至少 2%，下影線不到 5%，上影線不到 20%", "實體不到 10%，上下影線各至少 20%", "60 日最高點的 98% 以上", "上影線至少 50%，下影線不到 20%"):
            self.assertIn(phrase, text)
        for name in q.NAMES.values():
            self.assertIn(f"| {name} |", text)
        self.assertEqual((q.AHEAD, q.PAST, q.DRAWS, q.SURE, q.ALL_SURE, q.WORLDS, len(q.NAMES)), (20, 3, 10000, .01, .05, 1000, 8))


class PatternTest(unittest.TestCase):
    def last(self, *rows):
        s = q.patterns(days(*rows)).iloc[-1]
        return set(s.index[s])

    def test_one_red_eats_three_blacks(self):
        falling = [(100., 100.5, 97, 98.), (98., 98.5, 95, 96.), (96., 96.5, 93, 94.)]
        self.assertIn("eats", self.last(*falling, (94., 98, 93.5, 97.)))               # back to the middle of 100 and 94
        self.assertNotIn("eats", self.last(*falling, (94., 98, 93.5, 96.9)))
        self.assertNotIn("eats", self.last(falling[0], (96., 98.5, 95, 97.5), falling[2], (94., 98.5, 93.5, 98.)))

    def test_three_jumps(self):
        up = [(102., 103, 101.5, 102.5), (104., 105, 103.5, 104.5), (106., 107, 105.5, 106.5)]
        self.assertIn("jumps", self.last(*up))
        self.assertNotIn("jumps", self.last(up[0], (102.8, 104, 102.5, 103.), up[2]))

    def test_single_candles(self):
        self.assertIn("flat", self.last((100., 102.6, 100, 102.3)))
        self.assertNotIn("flat", self.last((100., 102.6, 99.5, 102.3)))
        self.assertIn("cross", self.last((96., 97, 95, 96.05)))
        self.assertNotIn("cross", self.last((100., 101, 99, 100.05)))                   # in the middle of the sixty days
        self.assertIn("tee", self.last((100.9, 101.1, 99.5, 101.)))
        self.assertIn("star", self.last((101., 103, 100.9, 101.3)))
        self.assertNotIn("star", self.last((100., 100.9, 99.9, 100.2)))                 # no new high

    def test_island_and_sandwich(self):
        self.assertIn("island", self.last((96., 97, 95, 96.), (95., 96, 94, 95.), (98., 99, 97.5, 98.5)))
        self.assertNotIn("island", self.last((99.5, 100, 95, 96.), (95., 96, 94, 95.), (98., 99, 97.5, 98.5)))    # no gap on the way down
        self.assertIn("sandwich", self.last((101., 101, 99, 100.), (99.5, 101, 99, 100.5), (100., 100.5, 98, 99.)))
        self.assertNotIn("sandwich", self.last((101., 101, 99, 100.), (99.5, 101, 99, 100.5), (100., 100.5, 98, 99.8)))

    def test_same_days_as_the_check(self):
        s = q.patterns(q.r71.candles())
        self.assertEqual({k: np.flatnonzero(s[k]).tolist() for k in q.NAMES}, audit.found())

    def test_the_days_he_named(self):
        s = q.patterns(q.r71.candles())
        self.assertTrue(all(s.loc[d, k] for k, d in q.NAMED.items()))


class ClaimTest(unittest.TestCase):
    def test_comparable_days(self):
        x = q.r71.candles()
        past = (100 * (x.close / x.close.shift(3) - 1)).to_numpy()
        for name in q.NAMES:
            events, pools, v = q.asked(x, name)
            self.assertTrue(np.isfinite(v[events]).all() and (np.diff(events) > 20).all())
            for i, p in zip(events, pools):
                self.assertTrue(i in p and len(p) >= 10 and (x.index[p].year == x.index[i].year).all())
                self.assertTrue(len(p) == 10 or (abs(past[p] - past[i]) <= 1).all())

    def test_words(self):
        self.assertEqual([q.judged(*v) for v in ((.005, .995), (.995, .005), (.02, .98))], ["說對了", "說反了", "看不出來"])
        self.assertEqual(q.judged(.04, .96, q.ALL_SURE), "說對了")


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 9

    def test_report_numbers_match_csv(self):
        text, sign = self.text(), lambda v: f"{float(v):+.1f}".replace("-", "−")
        with open(q.OUT / "claims.csv", encoding="utf-8-sig", newline="") as file:
            for r in csv.DictReader(file):
                self.assertIn(f"| {q.NAMES[r['pattern']]} | {'漲' if r['says'] == '1' else '跌'} | {r['as_said']}／{r['times']} | {sign(r['mean'])}% | {sign(r['usual'])}% | {100 * float(r['right']):.1f}% | {r['answer']} |", text)


if __name__ == "__main__":
    unittest.main()
