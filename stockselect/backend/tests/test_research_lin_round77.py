import research  # noqa: F401
import csv
import hashlib
import unittest

import numpy as np
import pandas as pd

import research_lin_round77 as q
import research_lin_round77_audit as audit
import research_lin_round77_html as h
from test_research_lin_round53 import Report

SEAL = "31a066b718c3841dc1fb3c58a3e8ef5c1f49a5e77d195f141a978178ad7afc4d"
SALES = "3e4d182d239cffc4ceed75ec250c9633a99ef117350ec066b6bc944c8cbee8f9"


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        for name, seal in (("design.md", SEAL), ("sells.csv", SALES)):
            self.assertEqual(hashlib.sha256((q.OUT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest(), seal)

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for phrase in ("、".join(q.SELL), "、".join(q.CARE), "和自己之前 60 場比（至少 20 場）", "前 20% 叫「暗示很多的晚上」", "機會不到 5%", "機會不到 2.5%", "至少移 20 場", "200 次裡過關的不能超過一成", "有 **14 天**"):
            self.assertIn(phrase, text)
        self.assertEqual((q.BACK, q.LEAST, q.MANY, q.AHEAD, q.MOVE, q.FAKES, (q.sales().kind != "undated").sum()), (60, 20, 80, 10, 20, 200, 14))


class CountTest(unittest.TestCase):
    def test_words(self):
        n = q.count("今天获利出一半，获利了结，昨天法人调节，出清。", q.SELL)
        self.assertEqual({k: v for k, v in n.items() if v}, dict(获利出=1, 获利了结=1, 调节=1, 出清=1))
        self.assertEqual({k: v for k, v in q.count("不要追高，追高会套牢", q.CARE).items() if v}, dict(不要追=1, 追高=1, 套牢=1))

    def test_the_check_counts_the_same_on_awkward_text(self):
        rng = np.random.default_rng(1)
        for _ in range(200):
            text = "".join(rng.choice([*q.SELL, "获利", "出", "一半", "了", "调", "节"], 30))
            self.assertEqual(audit.times(text), sum(q.count(text, q.SELL).values()), text)

    def test_places(self):
        rate = np.r_[np.arange(20.), 100, -1, 5, 200]
        p = q.placed(rate)
        self.assertTrue(np.isnan(p[:20]).all())
        self.assertEqual((p[20], p[21], p[23]), (100, 0, 100))
        self.assertAlmostEqual(p[22], 100 * (6 + .5) / 22)                          # -1 and 0 to 4 are lower, one is equal
        long = q.placed(np.r_[np.full(100, 9.), np.zeros(60), 1])
        self.assertEqual(long[-1], 100)                                             # only the sixty before it count


class GateTest(unittest.TestCase):
    def test_a_pattern_that_stands_out(self):
        place, at = np.full(220, 10.), np.array([40, 70, 110, 200])
        place[:20] = np.nan
        place[at] = 95
        a = q.heard(place, at)
        self.assertEqual([r["passed"] for r in a], [True, True])
        self.assertAlmostEqual(a[0]["other"], 100 / 200)                            # no other slide does as well
        self.assertEqual([r["passed"] for r in q.heard(np.r_[np.full(20, np.nan), np.full(200, 50.)], at)], [False, False])

    def test_an_evening_without_a_place_is_left_out(self):
        place = np.r_[np.full(20, np.nan), np.full(199, 10.), 100]
        place[[40, 70]] = 95
        a, b = q.heard(place, np.array([18, 40, 70])), q.heard(place, np.array([40, 70]))
        self.assertEqual((a, a[0]["value"], a[1]["value"]), (b, 95, 100))

    def test_weaker(self):
        rng = np.random.default_rng(2)
        flag = rng.random(240) < .2
        x = rng.normal(0, 1, 240)
        now, p, half = q.weaker(flag, x - 2 * flag)
        self.assertTrue(now < -1.5 and p < .01 and max(half) < 0)
        self.assertGreater(q.weaker(flag, x + 2 * flag)[1], .9)

    def test_missing_days_are_left_out(self):
        self.assertAlmostEqual(q.gap(np.array([True, True, False, False]), np.array([1., np.nan, 3., np.nan])), -2)


class SaleTest(unittest.TestCase):
    def test_every_sale_is_on_its_slide_day(self):
        s, streams = q.sales(), pd.read_csv(q.OUT.parent / "lin_round49" / "streams.csv", encoding="utf-8-sig", parse_dates=["day"]).set_index("video").day
        for r in s.itertuples():
            self.assertEqual(streams[r.video], r.shown)
            self.assertLessEqual(r.day, r.shown)

    def test_the_stream_of_a_sale(self):
        c, s = q.read("counts", parse_dates=["day"]), q.sales()
        dated = s[s.kind != "undated"]
        for d, i in zip(dated.day, q.evenings(c.day, s)):
            self.assertTrue(c.day[i] >= d and c.day[i - 1] < d)

    def test_a_few_gains_against_the_check(self):
        m, _ = q.world()
        w, x = audit.a74.raw(), q.read("states", parse_dates=["day"])
        for r in x.itertuples():
            j, t = w["at"][r.stock], w["days"].get_loc(r.day)
            self.assertAlmostEqual(r.r5, 100 * (w["last"][t - 1, j] / w["last"][t - 6, j] - 1), places=5)
            if np.isfinite(r.d10):
                self.assertAlmostEqual(r.d10, 100 * (w["last"][t + 10, j] / w["adj_open"][t, j] - 1), places=5)


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 12

    def test_report_numbers_match_csv(self):
        text = self.text()
        with open(q.OUT / "by_sale.csv", encoding="utf-8-sig", newline="") as file:
            rows = list(csv.DictReader(file))
        self.assertEqual(len(rows), 14)
        for r in rows:
            row = next(x for x in text.splitlines() if x.startswith(f"| {int(r['day'][:4])}/{int(r['day'][5:7])}/{int(r['day'][8:10])} {r['what']} |"))
            self.assertIn(f"| {r['sell']} 次 | {float(r['place']):.0f} |" if r["place"] else f"| {r['sell']} 次 | — |", row)


if __name__ == "__main__":
    unittest.main()
