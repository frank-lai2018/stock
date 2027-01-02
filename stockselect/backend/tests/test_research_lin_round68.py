import research  # noqa: F401
import csv
import hashlib
import unittest

import numpy as np
import pandas as pd

import research_lin_round68 as q
import research_lin_round68_audit as audit
import research_lin_round68_html as h
from test_research_lin_round53 import Report
from test_research_lin_round61 import Both

r61, r62 = q.r61, q.r62
FULL = q.FULL


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(), "c901481976be8a905105a704770eaf2bc8a0f3f53c60519a0c3860c310b69991")

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for phrase in ("近 240 個交易日累計買超股數", "全部用前一個交易日的數字", "抱 40 個交易日", "超過 10% 算 10%，低於 −10% 算 −10%", "門檻 3%、5%、10%", "抱 5、20、60 天", "隨機打亂 1,000 次", "至少 75% 變好"):
            self.assertIn(phrase, text)
        self.assertEqual((q.YEAR, q.FLOORS, q.CAP, q.AFTER, q.FAKES, tuple(q.CLAIMS)), (240, (3, 5, 10), 10, (5, 20, 40, 60), 1000, ("foreign", "trust")))

    def test_settings(self):
        z, old = q.settings(), r62.settings()
        pd.testing.assert_frame_equal(z[old.columns], old)
        self.assertTrue(z.floor.value_counts().between(166, 167).all() and set(z.floor) == {3, 5, 10})
        self.assertEqual({n: x["floor"] for n, x in audit.sets().items()}, dict(zip(z.n, z.floor)))


class HoldingTest(unittest.TestCase):
    def test_only_the_day_before_is_known(self):
        days = pd.bdate_range("2020-01-01", periods=20)
        f = pd.DataFrame({"a": np.arange(20.), "b": [1.] + [np.nan] * 19}, days)
        got = q.before(f, days)
        self.assertTrue(np.isnan(got.a.iloc[0]))
        np.testing.assert_array_equal(got.a.iloc[1:], np.arange(19.))
        self.assertEqual(got.b.notna().sum(), q.STALE + 1)                 # one value counts for the next day and ten more
        self.assertFalse(got.b.iloc[q.STALE + 2:].notna().any())

    def test_a_year_of_trusts(self):
        days = pd.bdate_range("2015-01-01", periods=300)
        rng = np.random.default_rng(1)
        net = pd.DataFrame({"a": rng.normal(0, 1e5, 300), "b": np.r_[[np.nan] * 40, rng.normal(0, 1e5, 260)]}, days)
        net.iloc[100, 0] = np.nan                                          # a day without a row is a day without trades
        issued = pd.DataFrame({"a": np.full(300, 1e8), "b": np.r_[np.full(150, 1e8), np.full(150, 2e8)]}, days)
        got = q.year_of_trusts(net, issued)
        self.assertEqual((got.a.first_valid_index(), got.b.first_valid_index()), (days[239], days[279]))
        for c, i in (("a", 239), ("a", 299), ("b", 279), ("b", 299)):
            self.assertAlmostEqual(got[c].iloc[i], 100 * np.nansum(net[c].iloc[i - 239:i + 1]) / issued[c].iloc[i], places=9)

    def test_together(self):
        np.testing.assert_array_equal(q.together(np.array([10., 10, 10, np.nan]), np.array([2., -3, np.nan, 5])), [12, 10, 10, np.nan])

    def test_no_company_says_zero_although_shares_are_held(self):
        """The rows of the database that said 0% are repaired in the files this round uses."""
        held, bad = pd.read_pickle(q.CACHE / "held.pkl"), pd.read_csv(q.OUT / "zeros.csv", dtype=dict(stock_id=str), parse_dates=["first", "last"])
        self.assertEqual((len(bad), int(bad.rows.sum())), (129, 9576))
        for r in bad.head(6).itertuples():
            g = held[(held.stock_id == r.stock_id) & held.trade_date.between(r.first, r.last)]
            self.assertGreaterEqual(len(g), r.rows)
            self.assertAlmostEqual(g.ratio.max(), r.highest, delta=.011)
            self.assertGreaterEqual(int((g.ratio > 0).sum()), r.rows)


class RegressionTest(unittest.TestCase):
    def table(self, effect):
        rng = np.random.default_rng(19)
        n = 400
        k = np.sort(rng.integers(0, 20, n))
        size, foreign = rng.normal(18., 1.2, n), rng.uniform(0, 80, n)
        foreign += 5 * (size - 18)                                         # foreign investors like what trades a lot
        y = k * 1.5 + 3 * (size - 18) - 1.2 * (size - 18) ** 2 + effect * foreign / 10
        return pd.DataFrame(dict(k=k, size=size, foreign=foreign, trust=rng.normal(0, 8, n), cap=rng.normal(23, 1, n), after_40=y))

    def test_a_planted_effect_is_found(self):
        g = self.table(1.7)
        r = q.quarter(g, "foreign", 40, fakes=300, rng=np.random.default_rng(2))
        self.assertAlmostEqual(r["value"], 1.7, places=8)
        self.assertLess(abs(r["luck"].mean()), .2)

    def test_same_as_one_column_for_every_evening(self):
        g = self.table(.5)
        g["after_40"] += np.random.default_rng(3).normal(0, 4, len(g))
        for name in q.CLAIMS:
            for kind in ("plain", "amount", "cap"):
                mine, theirs = q.quarter(g, name, 40, kind), audit.solved(g, name, 40, kind)
                self.assertEqual((mine["stocks"], mine["evenings"]), theirs[:2])
                self.assertAlmostEqual(mine["value"], theirs[2], places=8)

    def test_trusts_are_cut_at_ten_percent(self):
        g = pd.DataFrame(dict(foreign=[35.], trust=[25.]))
        self.assertEqual((q.feature(g, "foreign")[0], q.feature(g, "trust")[0], q.feature(g.assign(trust=-25.), "trust")[0]), (3.5, 10, -10))


class LeftOutTest(Both):
    def test_what_is_left_out(self):
        z = r61.market("Q", FULL, q.NOW, "daily")
        on, rng = r61.wanted(z), np.random.default_rng(5)
        held = rng.uniform(0, 30, (len(z.days), len(z.ids)))
        held[rng.random(held.shape) < .1] = np.nan
        loose, some = q.left_out(z, held, dict(floor=5, n=4))
        np.testing.assert_array_equal(loose, on & (np.nan_to_num(held[z.t], nan=99) < 5))
        self.assertGreater(int(loose.sum()), 3)
        self.assertFalse((some & ~on).any())
        np.testing.assert_array_equal(loose.sum(axis=1), some.sum(axis=1))
        self.assertTrue((loose != some).any())
        self.assertGreaterEqual(int(q.left_out(z, held, dict(floor=10, n=4))[0].sum()), int(loose.sum()))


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
                r = against[way, base, who, FULL]
                self.assertIn(f"{sign(r['cagr'])} 點 | {sign(r['mdd'])} 點 | {float(r['better']):.0f}% |", next(x for x in text.splitlines() if x.startswith(f"| {title}，{label} |")))
        for who in ("Q", "E2"):
            self.assertIn(f"{sum(v['passed'] == 'True' for k, v in gates.items() if k[0] == who)}／6", text)
        for r in claims.values():
            self.assertIn(f"{sign(r['value'])} 點（{sign(r['low'])} 至 {sign(r['high'])}）", text)
        self.assertIn("129 家公司、9,576 筆", text)


if __name__ == "__main__":
    unittest.main()
