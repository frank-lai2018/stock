from importlib.util import find_spec
from unittest import TestCase, skipUnless

if find_spec("pandas"):
    import numpy as np
    import pandas as pd
    import research_lin_growth as g


@skipUnless(find_spec("pandas"), "離線研究需安裝 pandas")
class GrowthStudyTest(TestCase):
    def test_breakout_ignores_future_friday_and_enforces_past_high(self):
        days = pd.bdate_range("2023-09-01","2024-01-05")
        fields = ["o","h","l","c","amt","vol"]
        bars = pd.DataFrame(100., index=days, columns=pd.MultiIndex.from_product([fields, ["A"]]))
        bars["amt"] = 25_000_000.
        bars.loc["2024-01-04", ("c","A")] = 110.
        bars.loc["2024-01-04", ("h","A")] = 112.
        bars.loc["2024-01-05", ("h","A")] = 120.
        sectors = pd.Series({"A": "test"})
        m = pd.DataFrame({"A": [21.]}, index=[pd.Timestamp("2023-11-01")])
        snapshot = g.signals(bars, sectors, (m,m), start_year=2024)
        self.assertEqual(snapshot.setup.tolist(), ["breakout"])
        self.assertEqual(snapshot.yoy3.tolist(), [21.])
        bars.loc["2023-12-29", ("h","A")] = 110.
        self.assertTrue(g.signals(bars, sectors, (m,m), start_year=2024).empty)

    def test_filters_do_not_count_unavailable_growth(self):
        frame = pd.DataFrame(dict(setup=["breakout"]*5, rank_pct=[.5,.6,.7,.49,.5],
                                  sector_ret=[1,1,1,1,0], yoy=[1,0,1,1,1],
                                  yoy3=[20,30,np.nan,40,50]))
        self.assertEqual(g.screen(frame, g.LOCKED).index.tolist(), [0])
        self.assertEqual(g.screen(frame, g.LOCKED,"sector").index.tolist(), [0,1,2])
        self.assertEqual(g.screen(frame, g.LOCKED,"sales").index.tolist(), [0,3,4])

    def test_release_lag_and_missing_month(self):
        months = pd.date_range("2020-01-01", periods=15, freq="MS")
        sales = pd.DataFrame(dict(stock_id="A", revenue_month=months,
                                  available_date=months+pd.DateOffset(months=1, days=9),
                                  revenue=[100]*12+[80,120,160]))
        single, rolling = g.growth_table(sales)
        self.assertAlmostEqual(rolling.iloc[-1,0], 20.)
        self.assertAlmostEqual(single.iloc[-1,0], 60.)
        self.assertEqual(g.sales_month(pd.Timestamp("2021-04-15")), months[-2])
        self.assertEqual(g.sales_month(pd.Timestamp("2021-04-16")), months[-1])
        self.assertTrue(pd.isna(g.growth_table(sales.drop(1))[1].iloc[-1,0]))
        sales.loc[14,"available_date"] = pd.Timestamp("2021-04-18")
        self.assertTrue(pd.isna(g.growth_table(sales)[0].iloc[-1,0]))

    def test_sector_is_historical_and_small_groups_are_excluded(self):
        closing = pd.DataFrame(100., index=range(22), columns=range(11))
        closing.loc[20,:4] = 110.
        closing.loc[21,:4] = 30.
        returns, rank = g.sector_ranks(closing, pd.Series(["A"]*5+["B"]*5+["C"]))
        self.assertAlmostEqual(returns.loc[20,"A"], 10.)
        self.assertEqual(rank.loc[20,"A"], 1.)
        self.assertTrue(pd.isna(rank.loc[20,"C"]))

    def test_exit_order_costs_and_censoring(self):
        o = np.full((65,1), 100.)
        h, l = o+1, o-1
        ok = np.ones_like(o, dtype=bool)
        arrays = o,h,l,ok.copy(),ok.copy()
        rule = g.EXITS["60d_12_15"]
        self.assertEqual(g.simulate(arrays,0,0,rule,61)[0], "censored")
        result = g.simulate(arrays,0,0,rule,62)
        self.assertEqual(result[1], 61)
        self.assertAlmostEqual(result[2], 100*(.999/1.001-1-.006))
        h[1], l[1] = 120., 80.
        self.assertEqual(g.simulate(arrays,0,0,rule,62)[0], "stop")
        arrays[3][1] = False
        self.assertEqual(g.simulate(arrays,0,0,rule,62)[0], "skip")

    def test_limit_down_and_gap(self):
        o = np.full((65,1), 100.)
        o[2:4] = 80.
        ok = np.ones_like(o, dtype=bool)
        arrays = o,o+1,o-1,ok.copy(),ok.copy()
        rule = g.EXITS["60d_12_15"]
        self.assertEqual(g.simulate(arrays,0,0,rule,62)[:2], ("gap_stop",2))
        arrays[4][2] = False
        self.assertEqual(g.simulate(arrays,0,0,rule,62)[:2], ("delayed_stop",3))

    def test_no_double_entry(self):
        events = pd.DataFrame(dict(i=[1,2,3,4], stock=["A","A","B","A"],
                                   exit_i=[4,5,6,7], reason="time"))
        self.assertEqual(g.independent(events).i.tolist(), [1,3,4])
