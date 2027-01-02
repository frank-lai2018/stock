import research  # noqa: F401
import csv
import hashlib
import unittest

import numpy as np
import pandas as pd

import research_lin_round69 as q
import research_lin_round69_audit as audit
import research_lin_round69_html as h
from test_research_lin_round53 import Report
from test_research_lin_round61 import Both

SEAL = "436e6a33927b26431c2936a71f407c68aefa79f7f37d62add1bc9217e0a88242"
r61, r62 = q.r61, q.r62


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(), SEAL)

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for phrase in ("超過 140 天沒有新財報", "低於 0.1% 算 0.1%，高於 50% 算 50%", "多兩成以上的，減掉沒有多兩成的", "門檻 0%、20%、50%", "只跑 2017–26 年", "2019 到 2026 年這 8 年", "隨機打亂 1,000 次", "至少 75% 變好"):
            self.assertIn(phrase, text)
        self.assertEqual((q.FRESH, q.LOWEST, q.HIGHEST, q.MORE, q.FLOORS, q.SINCE, q.FAKES, tuple(q.CLAIMS)), (140, .1, 50, 20, (0, 20, 50), 2019, 1000, ("much", "more")))

    def test_settings(self):
        z, old = q.settings(), r62.settings()
        pd.testing.assert_frame_equal(z[old.columns], old)
        self.assertTrue(z.least.value_counts().between(166, 167).all() and set(z.least) == set(q.FLOORS))
        self.assertEqual({n: x["least"] for n, x in audit.sets().items()}, dict(zip(z.n, z.least)))


class OrdersTest(unittest.TestCase):
    def test_compared_with_a_year_ago(self):
        got = q.compared(np.array([12., 5, 0, 7, np.nan, 7]), np.array([10., 0, 0, np.nan, 3, 14]))
        np.testing.assert_array_equal(got, [1.2, np.inf, 0, np.nan, np.nan, .5])

    def test_a_report_counts_from_the_day_after_its_deadline(self):
        x = pd.DataFrame({"a": [100., 110, 120, 130, 150]}, pd.period_range("2018Q1", periods=5, freq="Q"))
        days = pd.DatetimeIndex(["2018-05-15", "2018-05-16", "2019-05-15", "2019-05-16", "2019-10-02", "2019-10-03"])
        revenue = pd.DataFrame({"a": 100.}, pd.date_range("2016-01-01", "2020-12-01", freq="MS"))
        got = q.evenings(x, revenue, days, ["a", "b"])
        np.testing.assert_allclose(got["level"][:, 0], [np.nan, 100 * 100 / 1200, 100 * 130 / 1200, 100 * 150 / 1200, 100 * 150 / 1200, np.nan])
        np.testing.assert_allclose(got["ratio"][:, 0], [np.nan, np.nan, np.nan, 1.5, 1.5, np.nan])
        np.testing.assert_allclose(got["added"][3, 0], 100 * 50 / 1200)
        self.assertTrue(np.isnan(got["level"][:, 1]).all())                # a company without the item stays unknown

    @unittest.skipUnless(any(q.CACHE.glob("orders_*.npz")), "Round 69 local orders cache not generated yet")
    def test_the_other_program_agrees_on_every_cell(self):
        for grp in q.GROUPS:
            o = audit.orders_of(grp)
            with np.load(q.CACHE / f"orders_{grp}.npz") as f:
                for c in q.KEEP:
                    np.testing.assert_array_equal(np.isnan(f[c]), np.isnan(o[c]))
                    fine = np.isfinite(o[c])
                    np.testing.assert_allclose(f[c][fine], o[c][fine], rtol=1e-9, atol=1e-9)


class RegressionTest(unittest.TestCase):
    def table(self, effect, step):
        rng = np.random.default_rng(19)
        n = 400
        k, size, level, ratio = np.sort(rng.integers(0, 20, n)), rng.normal(18., 1.2, n), np.exp(rng.normal(.5, 1.5, n)), rng.uniform(.3, 2.5, n)
        y = k * 1.5 + 3 * (size - 18) - 1.2 * (size - 18) ** 2 + effect * np.log2(np.clip(level, .1, 50)) + step * (ratio >= 1.2)
        return pd.DataFrame(dict(k=k, size=size, level=level, ratio=ratio, added=rng.normal(0, 8, n), cap=rng.normal(23, 1, n), after_40=y))

    def test_planted_effects_are_found(self):
        for name, g, want in (("much", self.table(.9, 0), .9), ("more", self.table(0, 2.4), 2.4)):
            r = q.quarter(g, name, 40, fakes=300, rng=np.random.default_rng(2))
            self.assertAlmostEqual(r["value"], want, places=8)
            self.assertLess(abs(r["luck"].mean()), .25)

    def test_same_as_one_column_for_every_evening(self):
        g = self.table(.5, 1)
        g["after_40"] += np.random.default_rng(3).normal(0, 4, len(g))
        g.loc[::7, "ratio"] = np.nan
        for name in (*q.CLAIMS, *q.OTHERS):
            for kind in ("plain", "amount", "cap"):
                mine, theirs = q.quarter(g, name, 40, kind), audit.solved(g, name, 40, kind)
                self.assertEqual((mine["stocks"], mine["evenings"]), theirs[:2])
                self.assertAlmostEqual(mine["value"], theirs[2], places=8)


class LeftOutTest(Both):
    def test_what_is_left_out(self):
        z = r61.market("Q", q.FULL, q.NOW, "daily")
        on, rng = r61.wanted(z), np.random.default_rng(5)
        ratio = rng.uniform(.3, 2.5, (len(z.days), len(z.ids)))
        ratio[rng.random(ratio.shape) < .3] = np.nan
        ratio[rng.random(ratio.shape) < .02] = np.inf
        loose, some = q.left_out(z, ratio, dict(least=20, n=4))
        np.testing.assert_array_equal(loose, on & (np.nan_to_num(ratio[z.t], nan=99, posinf=99) < 1.2))
        self.assertGreater(int(loose.sum()), 3)
        self.assertFalse((some & ~on).any())
        np.testing.assert_array_equal(loose.sum(axis=1), some.sum(axis=1))
        self.assertTrue((loose != some).any())


@unittest.skipUnless(h.REPORT.with_suffix(".md").exists() or (q.OUT / "claims.csv").exists(),
                     "Round 69 data collection pending; report fixtures not generated yet")
class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 16

    def saved(self, name, *keys):
        with open(q.OUT / f"{name}.csv", encoding="utf-8-sig", newline="") as file:
            return {tuple(r[k] for k in keys) if len(keys) > 1 else r[keys[0]]: r for r in csv.DictReader(file)}

    def test_report_numbers_match_csv(self):
        text, sign = self.text(), lambda v: f"{float(v):+.1f}".replace("-", "−")
        against, gates, claims = self.saved("against", "way", "base", "who", "segment"), self.saved("gates", "who", "gate"), self.saved("claims", "claim", "who")
        for who, title in h.WHO_NAME.items():
            for way, base, label in h.PAIRS:
                r = against[way, base, who, q.FULL]
                self.assertIn(f"{sign(r['cagr'])} 點 | {sign(r['mdd'])} 點 | {float(r['better']):.0f}% |", next(x for x in text.splitlines() if x.startswith(f"| {title}，{label} |")))
        for who in ("Q", "E2"):
            self.assertIn(f"{sum(v['passed'] == 'True' for k, v in gates.items() if k[0] == who)}／6", text)
        for r in claims.values():
            self.assertIn(f"{sign(r['value'])} 點（{sign(r['low'])} 至 {sign(r['high'])}）", text)


if __name__ == "__main__":
    unittest.main()
