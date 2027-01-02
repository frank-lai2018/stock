import research  # noqa: F401
import csv
import hashlib
import unittest

import numpy as np
import pandas as pd

import research_lin_round70 as q
import research_lin_round70_audit as audit
import research_lin_round70_html as h
from test_research_lin_round53 import Report

SEAL = "c92be578037444a30115c53cc6a13b07fbe91f1d5f29749b8969f5027d4b35e4"


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(), SEAL)

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for phrase in ("2000 到 2026 年共 27 次農曆年", "20 個交易日以前的收盤比", "60 個交易日以前的收盤比", "重複 10,000 次", "N 取 20、40、60", "1,000 個假世界", "至少 75% 變好"):
            self.assertIn(phrase, text)
        self.assertEqual((len(q.YEARS), tuple(q.CLAIMS), q.DRAWS, q.LENGTHS, q.WORLDS), (27, (20, 60), 10000, (20, 40, 60), 1000))

    def test_settings(self):
        z, old = q.settings(), q.r62.settings()
        pd.testing.assert_frame_equal(z[old.columns], old)
        self.assertTrue(z.length.value_counts().between(166, 167).all() and set(z.length) == set(q.LENGTHS))


class CalendarTest(unittest.TestCase):
    def test_last_day_before_every_lunar_year(self):
        h = q.holidays()
        self.assertTrue(h.agrees.all() and (h.days_closed >= 8).all() and (h["last"] < h.new_year).all() and (h.new_year < h.next).all())
        days, last = q.calendar()
        self.assertEqual((str(days[last[2027]].date()), last[2027]), ("2027-02-01", len(days) - 1))
        self.assertEqual((list(days), {k: int(v) for k, v in last.items()}), audit.calendar())

    def test_window(self):
        days, last = q.calendar()
        for length in q.LENGTHS:
            on = q.before(days, length)
            self.assertEqual(int(on.sum()), 28 * length + min(length, last[1999] + 1))
            for y in (2005, 2027):
                self.assertTrue(on[last[y] - length + 1:last[y] + 1].all() and not on[last[y] - length])
        self.assertFalse(q.before(days, 20)[last[2010] + 1])

    def test_random_stretches_stay_away_from_the_holidays(self):
        days, last = q.calendar()
        for n in (0, 17, 499):
            for length in q.LENGTHS:
                ends = q.random_ends(n, length)
                self.assertEqual(ends, audit.stretches(n, length))
                for y, e in zip(range(2000, 2028), ends):
                    self.assertGreater(e - length + 1, last[y - 1])
                    self.assertLessEqual(e, last[y] - length)
                self.assertFalse((q.window(days, ends, length) & q.before(days, length)).any())


class IndexTest(unittest.TestCase):
    def walk(self, bonus=0., seed=1):
        days, last = q.calendar()
        step = np.random.default_rng(seed).normal(.0002, .01, len(days) - 25)
        for y in q.YEARS:
            step[last[y] - 19:last[y] + 1] += bonus
        return pd.Series(100 * np.exp(np.cumsum(step)), days[:-25])

    def test_a_rally_is_found_and_none_is_not(self):
        self.assertEqual(q.claims(self.walk(.004)).set_index("length").answer[20], "說對了")
        self.assertEqual(q.claims(self.walk(-.004)).set_index("length").answer[20], "說反了")
        self.assertEqual(q.claims(self.walk()).set_index("length").answer[20], "看不出來")

    def test_only_days_with_a_gain_are_drawn(self):
        """The index starts in January 1999: the first days have no close 60 days earlier and must not count."""
        x = self.walk()
        for length in q.LENGTHS:
            pool = q.pools(x, length)
            self.assertTrue(all(np.isfinite(p).all() for p in pool))
            self.assertEqual([p[-1] for p in pool], [q.gains(x, length).iloc[q.calendar()[1][y]] for y in q.YEARS])

    def test_same_as_the_check(self):
        c = q.read("claims").set_index("length")
        for length in q.CLAIMS:
            pools = audit.year_pools(length)
            self.assertAlmostEqual(c.above[length], audit.chance([pools[y][-1][1] for y in q.YEARS], [[v for _, v in pools[y]] for y in q.YEARS], 50000), delta=.015)

    def test_profile(self):
        x, last = self.walk(), q.calendar()[1]
        p = q.profile(x).set_index("start")
        self.assertAlmostEqual(p["mean"][-20], np.mean([100 * (x.iloc[last[y]] / x.iloc[last[y] - 20] - 1) for y in q.YEARS]))
        self.assertEqual(p.years.tolist(), [27] * 12)


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 16

    def saved(self, name, *keys):
        with open(q.OUT / f"{name}.csv", encoding="utf-8-sig", newline="") as file:
            return {tuple(r[k] for k in keys) if len(keys) > 1 else r[keys[0]]: r for r in csv.DictReader(file)}

    def test_report_numbers_match_csv(self):
        text, sign = self.text(), lambda v: f"{float(v):+.1f}".replace("-", "−")
        against, gates, claims = self.saved("against", "way", "base", "who", "segment"), self.saved("gates", "rule", "who", "gate"), self.saved("claims", "length")
        for rule in q.RULES:
            for who, title in h.WHO_NAME.items():
                r = against[rule, "now", who, q.FULL]
                row = next(x for x in text.splitlines() if x.startswith(f"| {title}，{q.WAYS[rule]} |"))
                self.assertIn(f"{sign(r['cagr'])} 點 | {sign(r['mdd'])} 點 | {float(r['better']):.0f}% |", row)
            for who in ("Q", "E2"):
                self.assertIn(f"{sum(v['passed'] == 'True' for k, v in gates.items() if k[:2] == (rule, who))}／6", text)
        for length in ("20", "60"):
            r = claims[length]
            self.assertIn(f"| {sign(r['mean'])}% | {sign(r['usual'])}% | {r['up']}／27 |", text)
            self.assertIn(r["answer"], text)


if __name__ == "__main__":
    unittest.main()
