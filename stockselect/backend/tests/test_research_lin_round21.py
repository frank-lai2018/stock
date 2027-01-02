import research  # noqa: F401
import unittest
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round21 as s


class InputClock(unittest.TestCase):
    def setUp(self):
        self.x = pd.DataFrame({"A": np.arange(10., 42.)}, index=pd.date_range("2010-01", periods=32, freq="MS"))

    def flags(self):
        return s.sales_flags(self.x, [self.x.index[29]], ["A"]).iloc[0]

    def test_windows_and_future(self):
        a = self.flags()
        self.assertEqual([a.H12, a.H24, a.HR, a.G3, a.ACC], [1, 1, 1, 1, 0])
        self.x.iloc[30:] = 1e6
        pd.testing.assert_series_equal(a, self.flags())

    def test_equal_peak_is_not_a_new_high(self):
        self.x.iloc[5] = self.x.iloc[29]
        a = self.flags()
        self.assertEqual([a.H12, a.H24, a.HR], [1, 0, 0])

    def test_history_start_and_gap(self):
        self.x.iloc[1] = np.nan
        a = self.flags()
        self.assertTrue(np.isnan(a.HR))
        self.assertEqual(a.H24, 1)
        self.x.iloc[9] = np.nan
        self.assertTrue(np.isnan(self.flags().H24))

    def test_available_month(self):
        self.assertEqual(s.r.g.sales_month(pd.Timestamp("2025-01-15")), pd.Timestamp("2024-11-01"))
        self.assertEqual(s.r.g.sales_month(pd.Timestamp("2025-01-16")), pd.Timestamp("2024-12-01"))

    def test_chips_lag_and_missing(self):
        dates = pd.bdate_range("2022-01-01", periods=23)
        c = pd.DataFrame({"A": np.arange(1., 24.)}, index=dates)
        b = SimpleNamespace(index=dates, c=c)
        t = pd.DataFrame({"i":[21], "stock":["A"]})
        chips = {k:np.ones((23,1)) for k in ["f_net", "t_net", "m_bal"]}
        chips["m_bal"][20] = .95
        own = {(dates[k].strftime("%Y-%m-%d"), "A"):v for k,v in [(0,3.),(20,4.)]}
        for v in chips.values():
            v[21:] = -100
        flags = s.chip_flags(t, dates, b, chips, own)
        self.assertTrue(flags.eq(1).all().all())
        chips["t_net"][18] = np.nan
        flags = s.chip_flags(t, dates, b, chips, {})
        self.assertTrue(flags[["T3","FT5","OWN"]].isna().all().all())
        self.assertEqual(flags.F3.item(), 1)


class Outcomes(unittest.TestCase):
    def test_incomplete_fast_exits_excluded(self):
        x = s.fixed_window([np.array([.7]), np.array([1.8]), np.array([1.,2.,3.,4.])],
                           np.array([7,8,7]), 10, 3)
        np.testing.assert_allclose(x, [-.3, np.nan, 2.])

    def test_nonoverlap(self):
        ok = s.nonoverlap(["A","B","A","A","A"], np.array([5,6,124,125,126]))
        np.testing.assert_array_equal(ok,[1,1,0,1,0])

    def test_missing_not_a_control(self):
        x = pd.DataFrame(dict(day=[1,1,2,2,2], net120=[.5,0,1.,1.,1.], MD=[1,0,1,0,np.nan],
                              stock=list("ABCDE"), first120=True, up=[1,1,1,0,1]))
        e = s.event_comparison(x, "MD")
        self.assertEqual([e[k] for k in ("n","control","unknown","n100","shared_days","date_gap")],
                         [2,1,1,1,1,100.])

    def test_filters_separate_from_priority(self):
        t = pd.DataFrame({"H24":[1,0,np.nan,1],"F3":[0,1,1,1]})
        np.testing.assert_array_equal(s.select(t, "H24")[1], [1,0,0,1])
        np.testing.assert_array_equal(s.select(t, "only_H24")[0], [0,3])
        np.testing.assert_array_equal(s.select(t, "both_only")[0], [3])
        np.testing.assert_array_equal(s.select(t, "high_then_flow")[1], [0,1])


class Reports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = pd.read_csv(s.OUT / "seeds.csv")
        cls.acc = pd.read_csv(s.OUT / "accounts.csv")

    def test_match_round20(self):
        s.replication(self.data)

    def test_paired_accounts(self):
        self.assertEqual(len(self.data), 21000)
        pd.testing.assert_frame_equal(s.compare(self.data), self.acc, rtol=0, atol=1e-7)
        gates = s.decisions(self.acc)
        self.assertEqual(gates.loc[gates.passed, "variant"].tolist(), ["F3"])

    def test_event_counts(self):
        ev = pd.read_csv(s.OUT / "events.csv")
        self.assertTrue((ev.complete == ev.n+ev.control+ev.unknown).all())
        self.assertTrue((ev.n100 <= ev.n50).all())
        x = ev[(ev.pool=="tech") & (ev.signal=="F3") & (ev.segment=="2012-26")].iloc[0]
        self.assertEqual((x.n,x.n50,x.n100),(1038,73,21))

    def test_joint_groups(self):
        df = pd.read_csv(s.OUT / "joint.csv")
        totals = df.groupby(df.segment=="2012-26")[["n","n50","n100"]].sum()
        np.testing.assert_array_equal(totals.iloc[0],totals.iloc[1])
        self.assertFalse(any("both" in task[-1] for task in s.tasks()))

    def test_stress(self):
        df = pd.read_csv(s.OUT / "stress.csv")
        self.assertEqual(len(df), 24)
        self.assertTrue(df.gain.gt(0).all())

    def test_report_metadata(self):
        for ext in ("md", "html"):
            text = (s.OUT.parent / ("lin_round21_20261222." + ext)).read_text(encoding="utf-8")
            for label in ["2026-12-18", "26.62", "29.67", "2012", "事後"]:
                self.assertIn(label, text)
