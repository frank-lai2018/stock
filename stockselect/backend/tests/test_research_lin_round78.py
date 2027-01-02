import research  # noqa: F401
import csv
import hashlib
import unittest

import numpy as np
import pandas as pd

import research_lin_round78 as q
import research_lin_round78_audit as audit
import research_lin_round78_html as h
import research_lin_round78_names as names
from test_research_lin_round53 import Report

SEAL = "3ad2b53be9cb9437935e0c37d96129b3486c8aebb9353fca1473c6f438ac3bec"


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(), SEAL)

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for phrase in ("買進前第 60 場到第 6 場，每連續 5 場當一組", "抽 10,000 次", "至少一半的股票聽得到，而且比平常多 20 點以上", "機會不到 5%", "比平常多 20 點以上", "重做 200 次"):
            self.assertIn(phrase, text)
        self.assertEqual((q.NEAR, q.FAR, q.DRAWS, q.FAKES), (5, 60, 10_000, 200))


class NameTest(unittest.TestCase):
    def test_sounds_that_are_mixed_up(self):
        for a, b in (("zhang", "zan"), ("shi", "si"), ("chen", "ceng"), ("nan", "lan"), ("fa", "ha"), ("nv", "lv")):
            self.assertEqual(names.plain(a), names.plain(b))
        for a, b in (("an", "ang"), ("ying", "yin")):
            self.assertEqual(names.plain(a), names.plain(b))
        self.assertNotEqual(names.plain("ba"), names.plain("pa"))

    def test_the_check_mixes_up_the_same_sounds(self):
        all_ = [a + b for a in ("", "b", "p", "zh", "z", "ch", "c", "sh", "s", "n", "l", "f", "h", "g") for b in ("a", "an", "ang", "en", "eng", "in", "ing", "ong", "u", "ui", "v")]
        for a in all_:
            for b in all_:
                self.assertEqual(names.plain(a) == names.plain(b), audit.letter(a) == audit.letter(b), (a, b))

    def test_endings_of_names(self):
        for a, b in (("世芯-KY", "世芯"), ("國巨*", "國巨"), ("聯華控股", "聯華"), ("精測科技", "精測"), ("科技", "")):
            self.assertEqual(names.TAIL.sub("", a), b)


class WindowTest(unittest.TestCase):
    def test_by_hand(self):
        on = np.zeros(100, bool)
        on[[30, 77, 82]] = True
        usual, before, after = q.windows(on, 80)                                   # runs start at 20 to 70, five of them hold stream 30
        self.assertAlmostEqual(usual, 5 / 51)
        self.assertEqual((before, after), (True, True))
        on[:] = False
        on[[74, 75, 85]] = True
        self.assertEqual(q.windows(on, 80), (1 / 51, True, False))                 # 74 is the last stream that counts as usual, 75 the first before the purchase
        self.assertTrue(np.isnan(q.windows(on, 15)[0]))
        self.assertEqual(q.windows(on, 100)[2], False)

    def test_luck(self):
        rng = np.random.default_rng(1)
        chance = [10, 30, 50, 20, 60, 5]
        for k in range(7):
            before = np.arange(6) < k
            self.assertAlmostEqual(q.by_luck(before, chance, rng), audit.by_luck([c / 100 for c in chance], k), delta=.02)

    def test_gates(self):
        n = 40
        p = pd.DataFrame(dict(group=[q.GROUPS[k % 2] for k in range(n)], hearable=True, usual=10., before=[k < 30 for k in range(n)], after=True))
        self.assertEqual(q.verdict(p).passed.tolist(), [True, True, True])
        p["before"] = [k < 4 for k in range(n)]
        self.assertEqual(q.verdict(p).passed.tolist(), [True, False, False])
        p["after"] = False
        self.assertFalse(q.verdict(p).passed.any())
        self.assertEqual(len(q.asked(p.assign(usual=np.nan))), 0)


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 8

    def test_report_numbers_match_csv(self):
        text = self.text()
        with open(q.OUT / "summary.csv", encoding="utf-8-sig", newline="") as file:
            rows = list(csv.DictReader(file))
        self.assertEqual([r["group"] for r in rows], ["全部", *q.GROUPS])
        for r in rows:
            row = next(x for x in text.splitlines() if x.startswith(f"| {r['group']} |"))
            self.assertIn(f"| {r['purchases']} | {float(r['usual']):.0f}% | {float(r['before']):.0f}% | {float(r['after']):.0f}% |", row)


if __name__ == "__main__":
    unittest.main()
