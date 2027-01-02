import research  # noqa: F401
import csv
import hashlib
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_round65 as q
import research_lin_round65_html as h
from test_research_lin_round53 import Report
from test_research_lin_round61 import Both

r58, r60, r61, r62 = q.r58, q.r60, q.r61, q.r62
FULL = q.FULL


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        seal = "9dbb07a664e814a25b0865a6cfbb2fd2ad5d671faddfabc56c2a3d7bc51ecf0b"
        got = hashlib.sha256((q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        self.assertEqual(got, seal)

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for phrase in ("10 場", "營業利益 ≤ 0", "5/15", "8/14", "9/13", "11/14", "3/31",
                       "最新一季本業虧損", "近四季合計本業虧損", "各至少 3 次", "40 個交易日",
                       "250 組", "至少 75% 變好", "隨便少買一樣多檔", "隨機打亂 1,000 次"):
            self.assertIn(phrase, text)
        self.assertEqual((q.FEW, q.FAKES, q.AFTER, q.KINDS), (3, 1000, (5, 20, 40, 60), ("last_q", "four_q")))

    def test_settings(self):
        z, old = q.settings(), r62.settings()
        pd.testing.assert_frame_equal(z[old.columns], old)
        self.assertEqual(z.kind.value_counts().to_dict(), {"last_q": 250, "four_q": 250})
        self.assertTrue((z.groupby("day").kind.nunique() == 2).all())
        pd.testing.assert_frame_equal(z, q.settings())


class OperatingLogicTest(unittest.TestCase):
    def test_units_and_four_quarter_basis_alignment(self):
        """Pre-2013 thousands of NTD are scaled to NTD; crossing 2012->2013 sums consolidated+since or standalone(no-sub)+since without mixing bases."""
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            # Stock 1101: filed consolidated in 2012 (in thousands of NTD), positive 3 quarters + negative Q4, then 2013Q1 in NTD
            # Stock 2202: standalone-only in 2012 (never in t51sb13), 4 quarters in t51sb08 (thousands), then 2013Q1 in NTD
            # Stock 3303: filed consolidated in 2012Q2 and 2012Q4 only (missing Q1/Q3 in t51sb13), has all 4 in t51sb08 -> 2012Q4 4Q uses solo, 2013Q1 4Q must be NaN (no mixed basis!)
            off_rows = [
                # 1101 in t51sb13 (cumulative YTD in thousands): Q1=+100, Q2=+100 (cum 200), Q3=+100 (cum 300), Q4=-500 (cum -200 -> 4Q sum = -200,000 NTD)
                ("t51sb13", "sii", 2012, 1, "1101", 1000., 200., 100.),
                ("t51sb13", "sii", 2012, 2, "1101", 2000., 400., 200.),
                ("t51sb13", "sii", 2012, 3, "1101", 3000., 600., 300.),
                ("t51sb13", "sii", 2012, 4, "1101", 4000., 700., -200.),
                # 2202 in t51sb08 only (cumulative YTD in thousands): each quarter -10 -> -10,000 NTD
                ("t51sb08", "sii", 2012, 1, "2202", 500., 50., -10.),
                ("t51sb08", "sii", 2012, 2, "2202", 1000., 100., -20.),
                ("t51sb08", "sii", 2012, 3, "2202", 1500., 150., -30.),
                ("t51sb08", "sii", 2012, 4, "2202", 2000., 200., -40.),
                # 3303 in t51sb13 only Q2 & Q4, in t51sb08 all 4 quarters (+20 thousand each)
                ("t51sb13", "sii", 2012, 2, "3303", 1000., 100., 50.),
                ("t51sb13", "sii", 2012, 4, "3303", 2000., 200., 100.),
                ("t51sb08", "sii", 2012, 1, "3303", 400., 40., 20.),
                ("t51sb08", "sii", 2012, 2, "3303", 800., 80., 40.),
                ("t51sb08", "sii", 2012, 3, "3303", 1200., 120., 60.),
                ("t51sb08", "sii", 2012, 4, "3303", 1600., 160., 80.),
            ]
            pd.DataFrame(off_rows, columns=["table", "market", "year", "season", "stock", "revenue", "gross", "operating"]).to_pickle(p / "official.pkl")
            db_rows = [
                ("1101", pd.Timestamp("2013-03-31"), 1_500_000., 300_000., 350_000.),   # 2012Q2..2013Q1 = +100k +100k -500k +350k = +50k > 0! (without *1000 it would have been +349,700 even if 2012 loss was huge!)
                ("2202", pd.Timestamp("2013-03-31"), 600_000., 80_000., 25_000.),       # 2012Q2..2013Q1 = -10k -10k -10k +25k = -5k <= 0!
                ("3303", pd.Timestamp("2013-03-31"), 900_000., 90_000., 40_000.),
            ]
            pd.DataFrame(db_rows, columns=["stock", "quarter", "revenue", "gross", "operating"]).to_pickle(p / "database.pkl")
            pd.DataFrame(columns=["stock", "quarter", "Revenue", "GrossProfit", "OperatingIncome"]).to_pickle(p / "delisted.pkl")

            with patch.object(r58, "CACHE", p):
                tabs = q.operating_tables()

        q12_4, q13_1 = pd.Period("2012Q4", freq="Q"), pd.Period("2013Q1", freq="Q")
        self.assertAlmostEqual(tabs["last_q"].at[q12_4, "1101"], -500_000.)
        self.assertAlmostEqual(tabs["four_q"].at[q12_4, "1101"], -200_000.)
        self.assertAlmostEqual(tabs["four_q"].at[q13_1, "1101"], 50_000.)
        self.assertAlmostEqual(tabs["four_q"].at[q13_1, "2202"], -5_000.)               # -30,000 + 25,000 = -5,000 (loss!)
        self.assertAlmostEqual(tabs["four_q"].at[q12_4, "3303"], 80_000.)               # falls back cleanly to 4 standalone quarters
        self.assertTrue(np.isnan(tabs["four_q"].at[q13_1, "3303"]))                     # refuses to mix 2012 standalone with 2013 consolidated

    def test_statutory_deadline_zero_lookahead(self):
        """2020Q1 report (deadline 2020-05-15) is NOT used on 2020-05-15 itself, and IS used on 2020-05-18."""
        quarters = pd.period_range("2019Q1", "2020Q2", freq="Q")
        tab = pd.DataFrame({"1101": [10., 10., 10., 10., -5., 20.]}, index=quarters)
        tables = dict(last_q=tab, four_q=tab)
        days = pd.DatetimeIndex(["2020-05-15", "2020-05-18"])
        aligned = q.align_operating(days, ["1101"], tables)
        # On 2020-05-15, newest strictly past deadline is 2019Q4 (2020-03-31, +10 -> not loss); on 2020-05-18 it is 2020Q1 (-5 -> loss!)
        self.assertEqual(aligned["loss_last_q"][:, 0].tolist(), [False, True])

    def test_quarter_effect_and_fake_shuffle(self):
        rng = np.random.default_rng(7)
        g = pd.DataFrame(dict(
            k=np.repeat(np.arange(15), 8),
            profit_last_q=np.tile([1., 1., 1., 1., 1., 0., 0., np.nan], 15),
        ))
        g["after_40"] = g.k * 2. + 3.5 * g.profit_last_q.fillna(0.) + rng.normal(0, .1, len(g))
        res = q.quarter_effect(g, "profit_last_q", "after_40", 300, np.random.default_rng(1))
        self.assertIsNotNone(res)
        self.assertEqual((res["profit_n"], res["loss_n"]), (75, 30))
        self.assertAlmostEqual(res["value"], 3.5, delta=.1)
        self.assertLess(abs(res["fakes"].mean()), .2)


class AccountSelectionTest(Both):
    def test_unknown_is_kept_and_random_twin_matches_daily_counts(self):
        z = r61.market("Q", FULL, r60.NOW, "daily")
        on = r61.wanted(z)
        rng = np.random.default_rng(11)
        loss_arr = rng.random((len(z.days), len(z.ids))) < .35
        a = dict(ids=np.array(z.ids, str), loss_last_q=loss_arr, loss_four_q=loss_arr)
        losing, some = q.left_out(z, a, "last_q", 5)
        self.assertGreater(int(losing.sum()), 5)
        self.assertFalse((losing & ~on).any() or (some & ~on).any())
        np.testing.assert_array_equal(losing.sum(axis=1), some.sum(axis=1))
        self.assertTrue((losing != some).any())


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 15

    def saved(self, name, *keys):
        with open(q.OUT / f"{name}.csv", encoding="utf-8-sig", newline="") as file:
            return {tuple(r[k] for k in keys) if len(keys) > 1 else r[keys[0]]: r for r in csv.DictReader(file)}

    def test_report_numbers_match_csv(self):
        text = self.text()
        ans = self.saved("answers", "kind")
        against = self.saved("against", "way", "base", "who", "segment")
        gates = pd.read_csv(q.OUT / "gates.csv", encoding="utf-8-sig")
        slips = pd.read_csv(q.OUT / "his_slips.csv", encoding="utf-8-sig")
        same_b = pd.read_csv(q.OUT / "same_as_before.csv", encoding="utf-8-sig")
        self.assertEqual(ans["last_q"]["answer"], "看不出來")
        self.assertEqual(ans["four_q"]["answer"], "看不出來")
        for who, title in h.WHO_NAME.items():
            r = against["profit", "now", who, "2017-26"]
            val = f"{float(r['cagr']):+.1f}".replace("-", "−")
            self.assertIn(f"| {title}，剔除本業虧損股 |", text)
            self.assertIn(f"{val} 點", text)
        self.assertEqual((int(gates[gates.who == "Q"].passed.sum()), int(gates[gates.who == "E2"].passed.sum())), (1, 0))
        self.assertIn("1／6", text)
        self.assertIn("0／6", text)
        self.assertIn(f"最新一季本業虧損的有 {int(slips.loss_last_q.sum())} 筆", text)
        self.assertIn(f"跑 {int(same_b.runs.sum())} 種情況，和第六十二、六十三輪存檔完全相同", text)
        for phrase in ("虧損突破股剔除後反而少賺", "現行做法不改", "他自己的扣訊單也沒有避開虧損股", "虧損股剔除條件不再換口徑重測"):
            self.assertIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
