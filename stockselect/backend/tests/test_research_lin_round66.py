import research  # noqa: F401
import csv
import hashlib
import unittest

import numpy as np
import pandas as pd

import research_lin_round66 as q
import research_lin_round66_html as h
from test_research_lin_round53 import Report
from test_research_lin_round61 import Both

r60, r61, r62 = q.r60, q.r61, q.r62
FULL = q.FULL


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        seal = "909fdd8bab8fd557f1d14d50ff371e2bd6cbc83370701dae9ddcf1fbc7a509c7"
        got = hashlib.sha256((q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        self.assertEqual(got, seal)

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for phrase in ("當日成交金額 ÷ 當日成交股數", "前 20 日平均成交金額的對數（一次方與二次方）",
                       "30 元以上 vs 不到 30 元銅板股", "log2(實際股價)", "20、30、50 元",
                       "隨便少買一樣多檔", "至少 75% 變好", "隨機打亂 1,000 次"):
            self.assertIn(phrase, text)
        self.assertEqual((q.FLOORS, q.CUTS, q.AFTER, q.CLAIMS, q.FAKES), ((20, 30, 50), (20, 30, 50, 100), (5, 20, 40, 60), ("above_30", "double"), 1000))

    def test_settings(self):
        z, old = q.settings(), r62.settings()
        pd.testing.assert_frame_equal(z[old.columns], old)
        self.assertEqual(sorted(z.floor.unique()), [20, 30, 50])
        self.assertTrue(z.floor.value_counts().between(166, 167).all())
        self.assertTrue((z.groupby("day").floor.nunique() == 3).all())
        pd.testing.assert_frame_equal(z, q.settings())


class PriceAndRegressionTest(Both):
    def test_unadjusted_price_from_turnover_and_volume(self):
        px = q.unadjusted_price(self.m)
        amt = self.m.b.amt.to_numpy(float)
        vol = self.m.b.vol.to_numpy(float)
        ok = (amt > 0) & (vol > 0)
        np.testing.assert_allclose(px[ok], amt[ok] / vol[ok], rtol=1e-12)
        self.assertTrue(np.isnan(px[~ok]).all())

    def test_quarter_reg_matches_explicit_lstsq_and_Recovers_planted_effect(self):
        rng = np.random.default_rng(19)
        n = 400
        k = np.sort(rng.integers(0, 20, n))
        size = rng.normal(18., 1.2, n)
        price = np.exp(rng.normal(3.6, .9, n) + .35 * (size - 18.))
        # Outcome depends nonlinearly on size and evening, plus +2.4 on (price >= 30)
        y_cut = k * 1.5 + 3.0 * (size - 18.) - 1.2 * (size - 18.) ** 2 + 2.4 * (price >= 30.)
        g = pd.DataFrame(dict(k=k, price=price, size=size, after_40=y_cut, y_log=k * 1.5 - .9 * (size - 18.) ** 2 + 1.75 * np.log2(price)))

        res_cut = q.quarter_reg(g, "cut", 30, "after_40", use_ctrl=True, n_fakes=200, rng=np.random.default_rng(2))
        self.assertAlmostEqual(res_cut["value"], 2.4, places=7)
        self.assertLess(abs(res_cut["fakes"].mean()), .2)

        # Compare against direct one-hot lstsq on noisy data
        g["noisy"] = y_cut + rng.normal(0, 2., n)
        got = q.quarter_reg(g, "cut", 30, "noisy", use_ctrl=True)["value"]
        ev_d = (k[:, None] == np.unique(k)).astype(float)
        s = size - size.mean()
        X = np.column_stack([(price >= 30.).astype(float), ev_d, s, s * s])
        want = float(np.linalg.lstsq(X, g.noisy.to_numpy(float), rcond=None)[0][0])
        self.assertAlmostEqual(got, want, places=7)

        res_log = q.quarter_reg(g, "double", 0, "y_log", use_ctrl=True)
        self.assertAlmostEqual(res_log["value"], 1.75, places=7)

    def test_left_out_and_random_twin(self):
        z = r61.market("Q", FULL, r60.NOW, "daily")
        on = r61.wanted(z)
        rng = np.random.default_rng(5)
        px = rng.uniform(10., 120., (len(z.days), len(z.ids)))
        a = dict(ids=np.array(z.ids, str), price=px)
        low_px, some = q.left_out(z, a, 30, 4)
        self.assertGreater(int(low_px.sum()), 3)
        self.assertFalse((low_px & ~on).any() or (some & ~on).any())
        np.testing.assert_array_equal(low_px.sum(axis=1), some.sum(axis=1))
        self.assertTrue((low_px != some).any())
        self.assertGreaterEqual(int(q.left_out(z, a, 50, 4)[0].sum()), int(low_px.sum()))


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 16

    def saved(self, name, *keys):
        with open(q.OUT / f"{name}.csv", encoding="utf-8-sig", newline="") as file:
            return {tuple(r[k] for k in keys) if len(keys) > 1 else r[keys[0]]: r for r in csv.DictReader(file)}

    def test_report_numbers_match_csv(self):
        text = self.text()
        ans = self.saved("answers", "claim")
        against = self.saved("against", "way", "base", "who", "segment")
        gates = pd.read_csv(q.OUT / "gates.csv", encoding="utf-8-sig")
        hs = self.saved("his_summary", "group")
        same_b = pd.read_csv(q.OUT / "same_as_before.csv", encoding="utf-8-sig")
        self.assertEqual(ans["above_30"]["answer"], "看不出來")
        self.assertEqual(ans["double"]["answer"], "看不出來")
        for who, title in h.WHO_NAME.items():
            r = against["no_low", "now", who, "2017-26"]
            val = f"{float(r['cagr']):+.1f}".replace("-", "−")
            self.assertIn(f"| {title}，不買低價股 |", text)
            self.assertIn(f"{val} 點", text)
        self.assertEqual((int(gates[gates.who == "Q"].passed.sum()), int(gates[gates.who == "E2"].passed.sum())), (1, 1))
        self.assertIn("1／6", text)
        self.assertLess(float(hs["his_slips"]["median"]), float(hs["candidates_2025_26"]["median"]))
        self.assertIn(f"跑 {int(same_b.runs.sum())} 種情況，和第六十二、六十三輪存檔完全相同", text)
        for phrase in ("高價突破股沒有比較會漲", "現行做法不改", "股價高低門檻不再換數字重測"):
            self.assertIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
