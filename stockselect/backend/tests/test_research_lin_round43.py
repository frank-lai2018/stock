import research  # noqa: F401
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_round43 as q
import research_lin_round43_fetch as f


class Sheet:
    def __init__(self, rows):
        self.rows, self.nrows = rows, len(rows)

    def row_values(self, r):
        return self.rows[r]


def archive(rows):
    x = pd.DataFrame(rows, columns=["month", "stock", "name", "industry", "revenue", "last_year"])
    return x.assign(month=pd.to_datetime(x.month), market="twse", last_month=1., ytd=1.)


class FetchTest(unittest.TestCase):
    def test_rows_keep_the_industry_header_above_them(self):
        got = f.rows_of(Sheet([["SALES", "", "", "", ""], ["24  半導體業類", 9., 9., 9., 9.], ["  Semiconductor", "", "", "", ""],
                               ["2325  矽 品", 5., 7., 12., 4.], ["26  光電業類", 1., 1., 1., 1.], ["2384  勝華", "NA", "NA", "NA", "NA"]]), 1)
        self.assertEqual([r[:3] for r in got], [("2325", "矽品", "半導體業類"), ("2384", "勝華", "光電業類")])
        self.assertEqual(got[0][3:], (7., 5., 4., 12.))                    # this month, last month, last year, year to date
        self.assertTrue(np.isnan(got[1][3]))

    def test_company_list_without_revenue(self):
        got = f.names_of(Sheet([["P/E", ""], [44834., ""], ["", "9.74"], [24., "半導體業類"], ["", "Semiconductor"], [3661., "世芯-KY"], ["2881A", "特別股"], [25., "電腦及周邊設備業類"], ["2353", "宏 碁"], ["註"], [2330.]]))
        self.assertEqual([r[:3] for r in got], [("3661", "世芯-KY", "半導體業類"), ("2353", "宏碁", "電腦及周邊設備業類")])
        self.assertTrue(np.isnan(got[0][3:]).all())

    def test_file_signatures(self):
        self.assertTrue(f.good(b"PK\x03\x04..", "twse") and f.good(b"PK\x03\x04..", "value") and f.good(b"\xd0\xcf\x11\xe0..", "tpex"))
        self.assertFalse(f.good(b"<!DO", "tpex") or f.good(b"\xd0\xcf\x11\xe0", "twse"))

    def test_numbers(self):
        self.assertEqual(f.number("1,234.5"), 1234.5)
        self.assertEqual(f.number(-3), -3.)
        self.assertTrue(np.isnan(f.number("NA")))

    def test_archive_drops_innovation_board_and_managed_stocks(self):
        x = archive([("2024-01-01", "1111", "甲", "半導體業類", 1., 1.), ("2024-01-01", "2222", "乙-創", "半導體業", 1., 1.),
                     ("2024-01-01", "3333", "丙", "管理股票", 1., 1.), ("2024-01-01", "4444", "丁", "電腦及周邊設備業類", 1., 1.),
                     ("2024-01-01", "5555", "戊", "水泥工業類", 1., 1.)])
        with tempfile.TemporaryDirectory() as folder, patch.object(f, "CACHE", Path(folder)):
            x.to_pickle(Path(folder) / "archive.pkl")
            got = f.archive()
        self.assertEqual(list(got.stock), ["1111", "4444", "5555"])
        self.assertEqual(list(got.tech), [True, True, False])
        self.assertEqual(got.industry[1], "電腦及週邊設備業")

    def test_labels_of_the_misprinted_valuation_file_are_not_used(self):
        rows = [("2021-11-01", "a", "其他"), ("2021-12-01", "a", "資訊服務業"), ("2022-01-01", "a", "其他"),      # the usual case
                ("2021-11-01", "b", "汽車工業"), ("2021-12-01", "b", "資訊服務業"),                                # its last month
                ("2021-12-01", "c", "資訊服務業"), ("2022-01-01", "c", "光電業"),                                  # its first month
                ("2021-12-01", "d", "資訊服務業"),                                                               # its only month: nothing better
                ("2021-10-01", "e", "其他"), ("2021-11-01", "e", "光電業"), ("2021-12-01", "e", "光電業")]
        x = archive([(m, s, s, v, 1., 1.) for m, s, v in rows]).assign(market="value")
        other = archive([("2021-11-01", "f", "f", "其他", 1., 1.), ("2021-12-01", "f", "f", "資訊服務業", 1., 1.), ("2021-11-01", "g", "g", "其他", 1., 1.),
                         ("2022-01-01", "6854", "錼創科技", "半導體業", 1., 1.), ("2022-01-01", "7823", "奧義賽博-KY創", "資訊服務業", 1., 1.)])
        x = pd.concat([x, other])
        with tempfile.TemporaryDirectory() as folder, patch.object(f, "CACHE", Path(folder)):
            x.to_pickle(Path(folder) / "archive.pkl")
            got = f.archive()
        self.assertEqual({s: list(d.industry) for s, d in got.groupby("stock")},
                         dict(a=["其他"] * 3, b=["汽車工業"] * 2, c=["光電業"] * 2, d=["資訊服務業"], e=["其他", "光電業", "光電業"], f=["其他", "資訊服務業"], g=["其他"]))
        self.assertEqual(list(got[got.stock == "b"].tech), [False, False])
        self.assertTrue(got.month.is_monotonic_increasing)

    def test_gaps_need_trading_before_and_after(self):
        days = pd.date_range("2020-01-01", "2020-06-30")
        c = pd.DataFrame(1., index=days, columns=["a", "b", "c"])
        c.loc["2020-03", "a"] = np.nan
        c.loc["2020-05":, "b"] = np.nan                                    # stopped trading, not a gap
        c.loc["2020-04-02":"2020-04-29", "c"] = np.nan                     # still two prices in the month
        self.assertEqual(f.gaps(c), [("a", "2020-03")])

    def test_early_history_is_missing_when_the_list_is_months_ahead_of_the_first_price(self):
        days = pd.date_range("2020-01-01", "2020-06-30")
        c = pd.DataFrame(1., index=days, columns=["a", "b", "c", "d"])
        c.loc[:"2020-04-14", "a"] = np.nan                                 # listed all along, first price in April
        c.loc[:"2020-03-10", "b"] = np.nan                                 # two months: the list runs ahead of the listing
        c["d"] = np.nan                                                    # not a single price
        every = [f"2020-0{k}" for k in range(1, 7)]
        got = f.late_start(c, {"a": every, "b": every, "c": every, "d": every[3:], "e": every[4:]})
        self.assertEqual(got, [("a", m) for m in every[:3]] + [("d", m) for m in every[3:]])

    def test_the_plan_keeps_the_three_kinds_apart(self):
        import research_lin_growth as g
        every = [f"2020-{k:02d}-01" for k in range(1, 7)]
        x = archive([(m, s, s, "半導體業" if s != "5555" else "水泥工業", 1., 1.) for s in ("1111", "2222", "3333", "4444", "5555") for m in every])
        days = pd.date_range("2020-01-01", "2020-06-30")
        c = pd.DataFrame(1., index=days, columns=["1111", "2222", "4444", "5555"])
        c.loc["2020-03", "1111"] = np.nan
        c.loc[:"2020-04-14", ["2222", "5555"]] = np.nan
        bars = c.rename_axis("trade_date").reset_index().melt("trade_date", var_name="stock_id", value_name="adj_close").dropna()
        def tables(folder, name, *_):
            if name == "sector":
                return pd.DataFrame(dict(stock_id=["1111", "2222"], industry=["半導體業", "水泥工業"]))
            return bars if Path(folder).name != "early" else bars[bars.stock_id != "4444"]
        with tempfile.TemporaryDirectory() as folder, patch.object(f, "CACHE", Path(folder)), patch.object(f, "FIRST", "2020-01-01"), patch.object(g, "read_csv", side_effect=tables):
            x.to_pickle(Path(folder) / "archive.pkl")
            with contextlib.redirect_stdout(io.StringIO()):
                f.plan()
            got = pd.read_csv(Path(folder) / "plan.csv", dtype=str)
        self.assertEqual({k: sorted(set(d.stock)) for k, d in got.groupby("why")}, dict(absent=["3333"], gap=["1111"], late=["2222", "4444"]))
        self.assertEqual(list(got[got.stock == "2222"].month), ["2020-01", "2020-02", "2020-03"])      # both spans, listed once; cement is left alone
        self.assertEqual(len(got[got.stock == "4444"]), 6)                                             # one of the two spans has nothing at all

    def test_which_companies_are_asked_for(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(f, "CACHE", Path(folder)), patch.object(f, "FM", Path(folder)):
            pd.DataFrame([("1", "", "absent"), ("2", "2020-01", "gap"), ("2", "2019-01", "late"), ("3", "2019-01", "late"), ("3", "2019-02", "late")],
                         columns=["stock", "month", "why"]).to_csv(Path(folder) / "plan.csv", index=False)
            with patch.object(f, "finmind", return_value=[]) as asked, contextlib.redirect_stdout(io.StringIO()):
                f.fetch_prices()
            self.assertEqual([(c.args[0][11:16], c.args[1]) for c in asked.call_args_list], [("Price", "1"), ("Insti", "1"), ("Price", "2"), ("Price", "3")])
            x = archive([(m, s, s, "半導體業", 1., 1.) for s, m in (("1", "2015-03-01"), ("1", "2015-04-01"), ("2", "2016-01-01"), ("3", "2011-04-01"), ("4", "2016-01-01"))])
            with patch.object(f, "archive", return_value=x), patch.object(f, "first_day", side_effect=lambda s, month, market: month + pd.Timedelta(days=9)), \
                    contextlib.redirect_stdout(io.StringIO()):
                f.fetch_listed()
            got = pd.read_csv(Path(folder) / "listed.csv", dtype=str)
        self.assertEqual(list(got.itertuples(index=False, name=None)), [("1", "2015-03-10"), ("2", "2016-01-10")])      # the third was listed before the data starts

    def test_saved_answers_are_not_fetched_again(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(f, "FM", Path(folder)), \
                patch.object(f, "get", return_value='{"status":200,"data":[{"a":1}]}'.encode()) as get:
            for _ in range(2):
                self.assertEqual(f.finmind("X", "1111", "2020-01-01", "2020-02-01", pause=0), [{"a": 1}])
            self.assertEqual(get.call_count, 1)
            self.assertNotIn("@", get.call_args[0][0])


class PriceTest(unittest.TestCase):
    def setUp(self):
        self.days = pd.DatetimeIndex(["2020-01-30", "2020-01-31", "2020-02-03", "2020-02-04", "2020-03-02", "2020-03-03"])

    def frame(self, close):
        c = pd.Series(close, index=self.days, dtype=float)
        return pd.DataFrame(dict(o=c, h=c + 1, l=c - 1, c=c, amt=c * 10, vol=c * 0 + 7))

    def test_patch_fills_only_listed_months_at_the_next_known_level(self):
        nan = np.nan
        mine = self.frame([10, nan, nan, nan, 20, 21])                     # database: half the public level afterwards
        got = q.patch(mine, self.frame([18, 19, 30, 32, 40, 42]), {"2020-02"})
        self.assertEqual(list(got.index), list(self.days[2:4]))
        np.testing.assert_allclose(got.c, [15, 16])
        np.testing.assert_allclose(got.h, [15.5, 16.5])
        np.testing.assert_allclose(got.amt, [300, 320])                    # turnover and volume are never rescaled
        np.testing.assert_allclose(got.vol, [7, 7])

    def test_patch_fills_everything_before_the_first_price(self):
        nan = np.nan
        public = self.frame([18, 19, 30, nan, 40, 42])
        got = q.patch(self.frame([nan, nan, nan, nan, 20, 21]), public, start=self.days[4])
        self.assertEqual(list(got.index), list(self.days[:3]))
        np.testing.assert_allclose(got.c, [9, 9.5, 15])
        self.assertEqual(len(q.patch(self.frame([nan, nan, 5, nan, 20, 21]), self.frame([18, 19, 30, 32, 40, 42]), start=self.days[2])), 2)      # a hole later on is not its business
        both = q.patch(self.frame([nan, 10, nan, nan, 20, 21]), self.frame([18, 20, 30, 32, 40, 42]), {"2020-02"}, self.days[1])
        self.assertEqual(list(both.index), [self.days[0], self.days[2], self.days[3]])
        whole = q.patch(self.frame([nan] * 6), public, start=self.days[-1] + pd.Timedelta(days=1))                 # nothing to match: its own level
        np.testing.assert_allclose(whole.c, [18, 19, 30, 40, 42])

    def test_patch_never_touches_existing_prices(self):
        got = q.patch(self.frame([1, 2, 3, 4, 5, 6]), self.frame([9, 9, 9, 9, 9, 9]), {"2020-02"})
        self.assertEqual(len(got), 0)

    def test_quotes_drop_days_without_trades(self):
        rows = [dict(date=d, stock_id="1", Trading_Volume=v, Trading_money=v * 2, open=p, max=p * 1.1, min=p * .9, close=p, spread=0, Trading_turnover=1)
                for d, v, p in [("2020-01-02", 5, 10), ("2020-01-03", 0, 0), ("2020-01-06", 6, 11)]]
        with patch.object(f, "finmind", return_value=rows):
            got = q.quotes("1")
        self.assertEqual(list(got.date), ["2020-01-02", "2020-01-06"])
        self.assertEqual(list(got.volume), [5, 6])
        np.testing.assert_allclose(got[["low", "high"]], [[9, 11], [9.9, 12.1]])

    def test_adjusted_applies_official_events_backwards(self):
        rows = [dict(date=str(d.date()), Trading_Volume=1, Trading_money=1, open=p, max=p, min=p, close=p) for d, p in zip(self.days, [100, 100, 80, 80, 80, 80])]
        with patch.object(f, "finmind", return_value=rows):
            tools = (q.corporate()[0], {"1": [("2020-02-03", "div", .8)]}, {})
            got = q.adjusted("1", self.days, tools)
        np.testing.assert_allclose(got.c, [80] * 6)

    def test_prices_before_listing_are_dropped(self):
        rows = [dict(date=str(d.date()), Trading_Volume=1, Trading_money=1, open=9, max=9, min=9, close=9) for d in self.days]
        with patch.object(f, "finmind", return_value=rows):
            got = q.adjusted("1", self.days, (q.corporate()[0], {}, {}), "2020-02-03")
            kept = q.adjusted("1", self.days, (q.corporate()[0], {}, {}), None, "2020-02-04")
            none = q.adjusted("1", self.days, (q.corporate()[0], {}, {}), "2020-02-05", "2020-02-05")
        self.assertEqual(list(got.c.notna()), [False, False, True, True, True, True])
        self.assertEqual(list(kept.c.notna()), [True, True, True, False, False, False])
        self.assertTrue(none.c.isna().all())

    def test_reductions_outside_the_official_table(self):
        rows = [dict(date=str(d.date()), Trading_Volume=1, Trading_money=1, open=p, max=p, min=p, close=p) for d, p in zip(self.days, [10, 10, 40, 44, 40, 40])]
        with patch.object(f, "finmind", return_value=rows):
            got = q.adjusted("1", self.days, (q.corporate()[0], {"1": [("2020-02-04", "div", .5)]}, {}), extra=[("2020-02-03", 4.)])
        np.testing.assert_allclose(got.c, [20, 20, 20, 44, 40, 40])
        table = pd.DataFrame(dict(stock=["1", "1", "2", "3"], day=["2020-02-03", "2020-02-05", "2020-02-04", "2020-02-04"], ratio=[2., 4., 0., .5]))
        q.reductions.cache_clear()
        with patch.object(q, "read", return_value=table):
            level = q.rescaled(self.days, ["1", "2"])
            self.assertEqual(q.reductions()["3"], [("2020-02-04", .5)])     # refused cases stay out, stocks outside the table do no harm
            self.assertNotIn("2", q.reductions())
        q.reductions.cache_clear()
        np.testing.assert_allclose(level["1"], [1, 1, .5, .5, .125, .125])
        np.testing.assert_allclose(level["2"], 1)

    def test_foreign_nets_buys_and_sells(self):
        rows = [dict(date="2020-01-30", name="Foreign_Investor", buy=10, sell=4), dict(date="2020-01-30", name="Foreign_Dealer_Self", buy=99, sell=0),
                dict(date="2020-02-03", name="Foreign_Investor", buy=1, sell=5)]
        with patch.object(f, "finmind", return_value=rows):
            got = q.foreign("1", self.days)
        np.testing.assert_equal(got, [6, np.nan, -4, np.nan, np.nan, np.nan])


class ReductionTest(unittest.TestCase):
    days = pd.bdate_range("2012-01-02", "2012-03-30")

    def rows(self, quotes):
        return pd.DataFrame([(self.days[k], c, d, p) for k, c, d, p in quotes], columns=["day", "close", "change", "plain"])

    def test_raw_files_of_both_markets(self):
        listed = '"101年02月 1111 甲"\r\n"日期","成交股數","收盤價","漲跌價差","註記",\r\n"101/02/01","1,000","1,010.5","+10.50","",\r\n"101/02/02","0","--"," 0.00","",\r\n"101/02/03","5","99.0","X0.00","",\r\n"說明:"\r\n'
        counter = "日期,成交股數(張),收盤,漲跌,成交筆數\n101/03/01,3,6.00,-0.45,5\n"
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "1111").mkdir()
            (Path(folder) / "1111" / "1111_201202.csv").write_bytes(listed.encode("cp950"))
            (Path(folder) / "1111" / "1111_201203.csv").write_bytes(counter.encode("utf-8-sig"))
            got = f.raw_rows("1111", pd.date_range("2012-01-01", "2012-03-01", freq="MS"), Path(folder))
        self.assertEqual([str(d.date()) for d in got.day], ["2012-02-01", "2012-02-02", "2012-02-03", "2012-03-01"])
        np.testing.assert_equal(got.close.to_numpy(), [1010.5, np.nan, 99, 6])
        np.testing.assert_equal(got.change.to_numpy(), [10.5, 0, 0, -.45])
        self.assertEqual(list(got.plain), [True, True, False, True])

    def test_public_rows_keep_quiet_days(self):
        with patch.object(f, "finmind", return_value=[dict(date="2012-01-02", close=5, spread=.1, open=5), dict(date="2012-01-03", close=0, spread=0, open=0)]):
            got = f.public_rows("1")
        np.testing.assert_equal(got.close.to_numpy(), [5, np.nan])
        self.assertTrue(got.plain.all())

    def test_a_suspension_has_no_lines_at_all(self):
        nan = np.nan
        x = self.rows([(0, 10, 0, True), (6, 21, 1, True), (7, nan, 0, True), (8, nan, 0, True), (14, 20, -1, True), (19, 30, 5, True)])
        got = f.resumptions(x, self.days)
        self.assertEqual([(str(r["day"].date()), r["sessions"], r["quiet"], r["last"], r["reference"]) for r in got], [("2012-01-10", 6, 0, 10, 20), ("2012-01-20", 8, 2, 21, 21)])
        self.assertEqual(len(f.resumptions(x, self.days, [pd.Timestamp("2012-01-10")])), 1)      # already on record
        self.assertEqual(len(f.resumptions(x, self.days, [pd.Timestamp("2012-01-02")])), 2)      # an older event does not explain it
        self.assertEqual(f.resumptions(self.rows([(0, 10, 0, True), *[(k, nan, 0, True) for k in range(1, 9)], (9, 15, 1, True)]), self.days), [])      # listed, nobody traded
        blank = f.resumptions(self.rows([(0, 10, 0, True), (9, 55, 0, False)]), self.days)
        self.assertTrue(np.isnan(blank[0]["reference"]))

    def test_first_fall_in_the_share_register(self):
        x = pd.Series([90, 100, 100, 50, 40, 60], index=pd.to_datetime(["2010-01-01", "2011-12-01", "2012-01-10", "2012-02-01", "2012-06-01", "2012-07-01"]))
        self.assertEqual(f.shares_cut(x, pd.Timestamp("2012-01-15"), pd.Timestamp("2012-01-30")), (100, 50))
        self.assertEqual(f.shares_cut(x, pd.Timestamp("2010-06-01"), pd.Timestamp("2010-12-20")), (0, 0))       # more than a year later: something else
        self.assertEqual(f.shares_cut(x.iloc[:3], pd.Timestamp("2012-01-15"), pd.Timestamp("2012-01-30")), (0, 0))
        self.assertEqual(f.shares_cut(x.iloc[3:], pd.Timestamp("2014-01-15"), pd.Timestamp("2014-01-30")), (0, 0))

    def test_which_reference_prices_are_events(self):
        case = lambda **k: f.decide(dict(last=10., close=21., reference=20., quiet=0, shares_before=0, shares_after=0) | k)
        self.assertEqual(case(), 2)
        self.assertEqual(case(reference=10.4, close=11.), 0)                                      # too small to matter
        self.assertEqual(case(quiet=3), 0)                                                        # limit-up days without a trade look the same
        self.assertEqual(case(quiet=3, shares_before=100, shares_after=50), 2)
        self.assertEqual(case(reference=np.nan, shares_before=100, shares_after=25), 4)
        self.assertEqual(case(reference=np.nan), 0)
        self.assertEqual(case(reference=np.nan, close=10.5, shares_before=100, shares_after=25), 0)
        self.assertEqual(case(reference=11., close=11.), 0)                                       # change of zero: not printed
        self.assertEqual(case(reference=21.), 2.1)
        self.assertEqual(case(reference=9., close=9., shares_before=100, shares_after=90), .9)

    def test_managed_stocks_have_left_the_exchange(self):
        x = archive([("2017-10-01", "1", "甲", "半導體業", 1., 1.), ("2017-11-01", "1", "甲", "管理股票", 1., 1.), ("2017-12-01", "1", "甲", "管理股票類", 1., 1.), ("2017-12-01", "2", "乙", "半導體業", 1., 1.)])
        with tempfile.TemporaryDirectory() as folder, patch.object(f, "CACHE", Path(folder)):
            x.to_pickle(Path(folder) / "archive.pkl")
            self.assertEqual(f.managed().to_dict(), {"1": pd.Timestamp("2017-11-01")})

    def test_first_day_on_the_exchange(self):
        book = {"2012-04": [], "2012-05": ["2012-05-21", "2012-05-22"], "2012-06": ["2012-06-01"], "2012-07": ["2012-07-02"]}
        look = lambda s, month, market: [pd.Timestamp(d) for d in book.get(month.strftime("%Y-%m"), [])]
        with patch.object(f, "traded", side_effect=look):
            for month in ("2012-03-01", "2012-05-01", "2012-07-01"):                              # the official file can be early or late
                self.assertEqual(f.first_day("1", pd.Timestamp(month), "tpex"), pd.Timestamp("2012-05-21"))
            with self.assertRaises(LookupError):
                f.first_day("1", pd.Timestamp("2013-01-01"), "tpex")

    def test_exchange_tables_are_kept(self):
        bodies = dict(twse=b'{"data": [["101/05/10", "1"], ["101/05/09", "2"]]}', tpex=b'{"tables": [{"data": [["101/05/21", "1"]]}]}')
        with tempfile.TemporaryDirectory() as folder, patch.object(f, "CACHE", Path(folder)):
            for market, body in bodies.items():
                with patch.object(f, "get", return_value=body) as asked:
                    first = f.traded("1", pd.Timestamp("2012-05-01"), market, pause=0)
                    self.assertEqual(f.traded("1", pd.Timestamp("2012-05-01"), market, pause=0), first)
                self.assertEqual(asked.call_count, 1)
                self.assertIn("20120501" if market == "twse" else "2012%2F05%2F01", asked.call_args[0][0])
                self.assertEqual(first[0], pd.Timestamp("2012-05-09" if market == "twse" else "2012-05-21"))


class RevenueTest(unittest.TestCase):
    def setUp(self):
        self.months = pd.date_range("2010-01-01", "2015-12-01", freq="MS")

    def test_growth_uses_pairs_from_the_same_file(self):
        now = pd.DataFrame({"a": [100., 120., 150., 180.]})
        ago = pd.DataFrame({"a": [100., 100., 100., 90.]})
        y, y3 = q.growth(now, ago)
        self.assertAlmostEqual(y.a[3], 100.)
        self.assertAlmostEqual(y3.a[3], (450 / 290 - 1) * 100)

    def test_two_year_high_needs_the_full_window(self):
        s = pd.DataFrame({"a": np.arange(1., 73)}, index=self.months)
        got = q.two_year_high(s).a
        self.assertFalse(got.iloc[23])
        self.assertTrue(got.iloc[24])

    def test_consolidation_alone_is_not_a_new_high(self):
        """Flat business; from 2013 the published figure doubles only because subsidiaries are included."""
        now = pd.DataFrame({"a": np.where(self.months < q.CHANGE, 100., 200.)}, index=self.months)
        ago = pd.DataFrame({"a": np.where(self.months < q.CHANGE, 100., 200.)}, index=self.months)
        self.assertTrue(q.two_year_high(now).a["2013-01-01"])              # what the old data believed
        self.assertFalse(q.two_year_high_same_basis(now, ago).a.any())

    def test_same_basis_still_sees_a_real_high_and_uses_only_known_figures(self):
        now = pd.DataFrame({"a": np.where(self.months < q.CHANGE, 100., 200.)}, index=self.months)
        ago = now.copy()
        ago["a"] = np.where(self.months < q.CHANGE, 100., 200.)
        now.loc["2013-05-01", "a"] = 260.
        now.loc["2014-06-01", "a"] = 300.
        got = q.two_year_high_same_basis(now, ago).a
        self.assertEqual(list(got[got].index.strftime("%Y-%m")), ["2013-05", "2014-06"])
        later = ago.copy()
        later.loc["2013-08-01":"2013-12-01", "a"] = 900.                   # not published yet in May 2013
        self.assertTrue(q.two_year_high_same_basis(now, later).a["2013-05-01"])

    def test_a_fall_hidden_by_the_change_is_not_a_high(self):
        """Consolidated sales fall from 300 to 200, but the parent-only figure of 2012 was 150."""
        now = pd.DataFrame({"a": np.where(self.months < q.CHANGE, 150., 200.)}, index=self.months)
        ago = pd.DataFrame({"a": np.where(self.months < q.CHANGE, 150., 300.)}, index=self.months)
        ago.loc["2014-01-01":, "a"] = 200.
        now.loc["2014-06-01", "a"] = 210.
        self.assertFalse(q.two_year_high_same_basis(now, ago).a.any())
        self.assertTrue(q.two_year_high(now).a["2014-06-01"])

    def test_same_basis_needs_every_month_of_the_window(self):
        now = pd.DataFrame({"a": np.arange(1., 73)}, index=self.months)
        ago = now.shift(12)
        now.loc["2012-03-01", "a"] = np.nan
        ago.loc["2013-03-01", "a"] = np.nan
        got = q.two_year_high_same_basis(now, ago).a
        self.assertFalse(got["2013-01":"2014-03"].any())
        self.assertTrue(got["2014-04-01"])

    def test_same_basis_equals_the_plain_rule_when_nothing_changed(self):
        rng = np.random.default_rng(1)
        now = pd.DataFrame(rng.uniform(50, 150, (72, 6)), index=self.months)
        ago = now.shift(12)
        pd.testing.assert_frame_equal(q.two_year_high_same_basis(now, ago), q.two_year_high(now))

    def test_labels_follow_the_file_that_was_out(self):
        x = archive([("2020-04-01", "1", "甲", "半導體業", 1., 1.), ("2020-05-01", "1", "甲", "建材營造", 1., 1.),
                     ("2020-05-01", "2", "乙", "光電業", 1., 1.)]).assign(tech=[True, False, True])
        with patch.object(f, "archive", return_value=x):
            got = q.labels(pd.DatetimeIndex(["2020-06-15", "2020-06-16"]), ["1", "2", "3"])
        np.testing.assert_array_equal(got, [[True, False, False], [False, True, False]])


class MarketTest(unittest.TestCase):
    """Three companies: one of ours with a filled cell, one missing, one whose label changed."""
    def setUp(self):
        self.days = pd.bdate_range("2020-01-01", periods=90)
        rng = np.random.default_rng(3)
        ids = pd.Index(["1111", "2222", "3333"])
        c = pd.DataFrame(100 * np.cumprod(1 + rng.normal(0, .01, (90, 3)), axis=0), index=self.days, columns=ids)
        c.iloc[60:, 1] = np.nan
        data = dict(o=c * .99, h=c * 1.01, l=c * .98, c=c, amt=c * 0 + 3e7, vol=c * 0 + 1e6)
        filled = np.zeros((90, 3), bool)
        filled[10:15, 0] = True
        then = np.ones((90, 3), bool)
        then[50:, 1:] = False
        then[70:, 0] = False
        months = pd.date_range("2010-01-01", "2020-06-01", freq="MS")
        level = pd.DataFrame(1., index=months, columns=ids)
        sales = SimpleNamespace(hist=level, now=level * 2, ago=level)
        rescale = np.ones((90, 3))
        rescale[80:, 0] = .5
        self.d = SimpleNamespace(days=self.days, ids=ids, t0=5, tw=c["1111"], origin=np.array(["ours", "absent", "other"]), data=data, flow=np.ones((90, 3)),
                                 filled=filled, level=rescale, then=then, names=np.array(["甲", "乙", "丙"]), sales=sales)

    def step(self, name):
        with patch.object(q, "load", return_value=self.d):
            return q.market("2017-26", name)

    def simple(self):
        """Everybody is a member, grows 30%, is at a two-year high, is bought by foreigners and can be traded."""
        m, yes = self.step("revenue"), lambda: np.ones((90, 3), bool)
        m.member, m.silent, m.high, m.bear = yes(), ~yes(), yes(), np.zeros(90, bool)
        m.y, m.y3, m.flow = np.full((90, 3), 30.), np.full((90, 3), 30.), np.ones((90, 3))
        m.arrays = (*m.arrays[:3], yes(), m.arrays[4])
        return m

    def test_steps_add_up(self):
        got = {s: self.step(s) for s in q.STEPS}
        self.assertEqual([list(got[s].ids) for s in q.STEPS], [["1111"], ["1111"], ["1111", "2222"], ["1111", "2222", "3333"], ["1111", "2222", "3333"]])
        self.assertTrue(got["original"].b.c["1111"].iloc[10:15].isna().all())
        self.assertTrue(got["months"].b.c["1111"].notna().all())
        for name, x in self.d.data.items():                                        # unadjusted reductions are repaired from the first step on
            np.testing.assert_allclose(got["original"].b[name]["1111"].iloc[80:], x["1111"].iloc[80:])
            np.testing.assert_allclose(got["months"].b[name]["1111"], x["1111"] * (self.d.level[:, 0] if name in ("o", "h", "l", "c") else 1))
        self.assertTrue(got["companies"].member[:, 0].all())                       # today's label until the labels step
        np.testing.assert_array_equal(got["labels"].member[:, 0], np.arange(90) < 70)
        self.assertFalse(got["companies"].member[50:, 1].any())
        self.assertFalse(got["labels"].member[50:, 2].any())
        self.assertAlmostEqual(np.nanmax(got["labels"].y), 0.)
        self.assertAlmostEqual(np.nanmax(got["revenue"].y), 100.)

    def test_trades_that_saw_broken_prices(self):
        self.d.level[:, 2] = np.where(np.arange(90) < 60, .5, .1)                       # one event at 60; the starting level is none
        t = pd.DataFrame([("1111", 20, 79), ("1111", 20, 80), ("1111", 73, 75), ("1111", 74, 75), ("1111", 75, 76), ("3333", 60, 61), ("3333", 59, 60), ("3333", 5, 59)], columns=["stock", "i", "exit"])
        with patch.object(q, "load", return_value=self.d), patch.object(q, "LABEL", {"2017-26": "new"}), patch.object(q.pd, "read_pickle", return_value=dict(trades=dict(Q=t))):
            got = q.touched().iloc[0]
        self.assertEqual([got.trades, got.signal_reduction, got.held_reduction, got.signal_gap, got.held_gap], [8, 1, 2, 3, 0])

    def test_filled_cells_are_not_changed_in_the_shared_data(self):
        self.step("original")
        self.assertTrue(self.d.data["c"]["1111"].notna().all())

    def test_only_missing_companies_can_be_silent(self):
        self.assertFalse(self.step("revenue").silent[30:].any())                   # their revenue is known here
        self.d.sales.now = self.d.sales.now * np.nan
        m = self.step("revenue")
        self.assertTrue(m.silent[:50, 1].all())
        self.assertFalse(m.silent[50:, 1].any() or m.silent[:, [0, 2]].any())

    def test_candidates_need_revenue_unless_it_is_assumed(self):
        m = self.simple()
        m.y3[40, 1], m.y[40, 2], m.member[41, 0] = 19.9, 0., False
        m.arrays[3][43, 0] = False                                             # cannot be bought on day 43
        points = pd.DataFrame([(40, 0), (40, 1), (40, 2), (41, 0), (42, 0), (44, 0)], columns=["i", "j"])
        points["stock"], points["ext"] = m.ids[points.j], 0.
        bars = dict(O=1., H=1., L=1., C=1., M=1.)
        def run(**k):
            with patch.object(q.r, "signals", return_value=points), patch.object(q.r19, "attack_bars", return_value=bars), \
                    patch.object(q.r19, "pre_quality", side_effect=lambda *a: dict(q_score=np.full(len(a[6]), 2))), patch.object(q, "ai_list", return_value=({"1111"}, set())):
                return q.candidates(m, **k)[0]
        self.assertEqual(list(zip(run().i, run().j)), [(40, 0), (44, 0)])
        m.silent[40, 1] = True
        self.assertEqual(list(zip(run().i, run().j)), [(40, 0), (44, 0)])
        self.assertEqual(list(zip(run(assume=True).i, run(assume=True).j)), [(40, 0), (40, 1), (44, 0)])

    def test_layers_need_three_days_of_foreign_buying_before_the_signal(self):
        m = self.simple()
        m.flow[37, 0], m.flow[40, 0], m.flow[48, 0], m.flow[59, 0], m.high[62, 0] = -1, -9, np.nan, -1, False
        points = pd.DataFrame([(40, 0), (41, 0), (50, 0), (62, 0), (63, 0)], columns=["i", "j"])
        points["stock"], points["ext"] = m.ids[points.j], 0.
        with patch.object(q.r, "signals", return_value=points), patch.object(q.r19, "attack_bars", return_value={}), \
                patch.object(q.r19, "pre_quality", side_effect=lambda *a: dict(q_score=np.full(len(a[6]), 2))), patch.object(q, "ai_list", return_value=(set(), set())):
            t = q.candidates(m)[0]
        self.assertEqual(list(t.tier), [0, 0, 0, 0, 2])

    def test_last_session(self):
        self.assertEqual(list(self.step("companies").last), [89, 59])

    def test_regime_ignores_companies_that_are_not_members(self):
        m = self.step("labels")
        a = q.regime(m.b, m.tw, m.member)[1]
        wild = m.b.copy()
        wild.loc[self.days[51]:, (slice(None), "3333")] *= np.linspace(1, 9, 39)[:, None]
        np.testing.assert_array_equal(q.regime(wild, m.tw, m.member)[1], a)

    def test_selling_needs_both_indexes_below_their_lines(self):
        m = self.step("labels")
        above, bear, gap = q.regime(m.b, m.tw, m.member)
        np.testing.assert_array_equal(bear, ~above & ~(gap > 0))
        self.assertTrue(np.isnan(gap[:59]).all() and np.isfinite(gap[59:]).all())
        up = m.b.copy()
        up["c"] = up["c"] * np.linspace(1, 3, 90)[:, None]
        self.assertGreater(q.regime(up, m.tw, m.member)[2][-1], gap[-1])


    def test_flows_are_rebuilt_when_the_companies_change(self):
        frame = pd.concat({"c": pd.DataFrame(1., index=self.days, columns=["1", "2"])}, axis=1)
        def prepare(cache, labels):
            made.append(labels)
            shape = pd.read_pickle(cache / f"{labels[0]}.pkl").c.shape
            np.savez(cache / f"{labels[0]}_chips.npz", f_net=np.full(shape, float(len(made))))
        made = []
        with tempfile.TemporaryDirectory() as folder, patch.object(q, "CACHE", Path(folder)), patch.object(q.pf.data, "prepare_chips", side_effect=prepare):
            self.assertEqual(q.chips_of(frame, "old").iloc[0, 0], 1)
            self.assertEqual(q.chips_of(frame, "old").iloc[0, 0], 1)                       # same companies: kept
            wide = pd.concat({"c": pd.DataFrame(1., index=self.days, columns=["1", "2", "3"])}, axis=1)
            got = q.chips_of(wide, "old")
        self.assertEqual((len(made), list(got.columns), got.iloc[0, 2]), (2, ["1", "2", "3"], 2))

    def test_exit_days_of_every_step_on_the_completed_data(self):
        m = self.step("revenue")
        m.bear, m.t0 = np.zeros(90, bool), 5
        flags = {s: np.isin(np.arange(90), days) for s, days in zip(q.STEPS, ([1, 7], [7, 8], [], [], []))}
        seen = []
        def account(m, s, legs, ranks):
            seen.append(m.bear.sum())
            return pd.DataFrame(dict(segment="x", cagr=[1., 2., 9.], mdd=[-1., -2., -3.])), None, None
        t = pd.DataFrame(dict(layer=[0], stock=["1111"], day=[self.days[9]]))
        with patch.object(q, "market", return_value=m) as asked, patch.object(q.pd, "read_pickle", side_effect=lambda p: dict(bear=flags[Path(p).stem.split("_")[-1]])), \
                patch.object(q, "candidates", return_value=(None, None)), patch.object(q, "trades", return_value=(t, [])), patch.object(q, "measure", side_effect=account):
            got = q.swapped("2017-26")
        self.assertEqual(asked.call_args.args, ("2017-26", "revenue"))
        self.assertEqual(seen, [2, 2, 0, 0, 0])
        self.assertEqual(list(got.exit_days_of), list(q.STEPS))
        self.assertEqual(list(got.different_days), [1, 2, 0, 0, 0])                        # day 1 lies before the account starts
        self.assertEqual(set(got.cagr), {2.})


    def test_trades_moved_by_a_single_exit_day(self):
        trade = lambda rows: pd.DataFrame(rows, columns=["stock", "i", "exit", "ret"])
        flags = lambda *on: np.isin(np.arange(90), on)
        old = trade([("1", 10, 41, .10), ("2", 10, 60, .30), ("3", 10, 50, .20), ("4", 10, 61, .0)])
        new = trade([("1", 10, 41, .10), ("2", 10, 41, .04), ("3", 10, 41, .02), ("5", 10, 41, .5), ("4", 10, 62, .1)])
        book = {s: dict(days=self.days, t0=5, gap=np.arange(90.), bear=flags(2, 30), trades=dict(Q=old, E2=old[:1])) for s in q.STEPS}
        for s in q.STEPS[2:]:
            book[s] = dict(days=self.days, t0=5, gap=-np.arange(90.), bear=flags(30, 40), trades=dict(Q=new, E2=new[:1]))      # day 2 is before the account starts
        with patch.object(q, "LABEL", {"2017-26": "new"}), patch.object(q.pd, "read_pickle", side_effect=lambda p: book[Path(p).stem.split("_")[-1]]):
            got = q.flips()
        self.assertEqual(len(got), 1)
        x = got.iloc[0]
        self.assertEqual((x.step, x.day, x.sell, x.Q_moved, x.E2_moved), ("companies", self.days[40].date(), True, 2, 0))
        self.assertEqual((x.gap_before, x.gap_after), (40, -40))
        self.assertAlmostEqual(x.Q_before, 25)
        self.assertAlmostEqual(x.Q_after, 3)


    def test_trades_behind_a_step(self):
        day = self.days[:4]
        frame = lambda rows: pd.DataFrame(rows, columns=["stock", "day", "name", "ret", "taken"])
        old = frame([("1", day[0], "甲", .5, .2), ("2", day[1], "乙", .1, 1.), ("3", day[2], "丙", -.4, 1.)])
        new = frame([("1", day[0], "甲", .5, 1.), ("2", day[1], "乙", .1, .9), ("4", day[3], "丁", 1., .3), ("5", day[3], "戊", -.9, .5)])
        book = {s: dict(trades=dict(Q=old)) for s in q.STEPS[:4]} | {"revenue": dict(trades=dict(Q=new))}
        with patch.object(q, "LABEL", {"2017-26": "new"}), patch.object(q.pd, "read_pickle", side_effect=lambda p: book[Path(p).stem.split("_")[-1]]):
            got = q.movers(top=4)
        got = got[got.step == "revenue"]
        self.assertEqual((got.stock.iloc[0], set(got.stock[1:3])), ("5", {"1", "3"}))        # losses count as much as gains
        np.testing.assert_allclose(got.effect, [-45, 40, 40, 30])
        self.assertEqual(list(got.name[got.stock == "4"]), ["丁"])

    def test_counts_of_what_was_put_back(self):
        x = archive([("2020-01-01", "1", "甲", "半導體業", 1., 1.), ("2020-01-01", "2", "乙", "半導體業", 1., 1.), ("2020-02-01", "2", "乙", "半導體業", 1., 1.), ("2020-02-01", "9", "丙", "半導體業", 1., 1.)])
        plan = pd.DataFrame([("1", None, "absent"), ("9", None, "absent"), ("2", "2020-01", "gap"), ("2", "2020-02", "gap"), ("3", "2019-01", "late")], columns=["stock", "month", "why"])
        with patch.object(q, "read_cache", return_value=plan), patch.object(f, "archive", return_value=x), patch.object(q, "reductions", return_value={"7": [("a", 2.), ("b", 3.)], "8": [("c", 2.)]}):
            got = q.repairs().set_index("kind")
        self.assertEqual(got.companies.to_dict(), dict(absent=2, gap=1, late=1, listed=1, reductions=2))
        self.assertEqual(got.months.to_dict(), dict(absent=0, gap=2, late=1, listed=0, reductions=3))


class TradeTest(unittest.TestCase):
    def setUp(self):
        self.m = SimpleNamespace(key="2017-26", days=pd.bdate_range("2020-01-01", periods=10), last=np.array([9, 5]))
        self.t = pd.DataFrame(dict(j=[0, 1, 1], entry=[2, 2, 1], exit=[9, 9, 3], closed=[False, False, True], reason=["open", "open", "trail_exit"],
                                   ret=[.7, .3, -.1], hold_days=0, origin=["ours", "absent", "absent"], stock=["1", "2", "2"]))
        self.paths = [np.linspace(1, 1.7, 8), np.array([1., 1.1, 1.2, 1.3, 1.3, 1.3, 1.3, 1.3]), np.array([1., .95, .9])]

    def test_missing_company_is_sold_at_its_last_close(self):
        t, paths = q.close_out(self.m, self.t, self.paths)
        np.testing.assert_allclose(paths[1], [1, 1.1, 1.2, 1.3])
        self.assertEqual(list(t.exit), [9, 5, 3])
        self.assertEqual(list(t.reason), ["open", "delisted", "trail_exit"])
        np.testing.assert_allclose(t.ret, [.7, .3, -.1])
        self.assertEqual(list(t.hold_days), [8, 4, 3])
        self.assertEqual(len(self.paths[1]), 8)                             # the input is left alone

    def test_worst_case_writes_off_only_those(self):
        t, _ = q.close_out(self.m, self.t, self.paths, worthless=True)
        np.testing.assert_allclose(t.ret, [.7, -1, -.1])

    def test_our_own_companies_are_treated_as_before(self):
        t, paths = q.close_out(self.m, self.t.assign(origin="ours"), self.paths)
        self.assertEqual([len(p) for p in paths], [8, 8, 3])

    def test_rules_choose_their_own_trades_and_layers(self):
        t = pd.DataFrame(dict(q=[1, 2, 3], core=[True, False, True], tier=[0, 1, 2], seeded=[1, 0, 0], entry=[1, 1, 1], j=0, exit=1, closed=True, reason="", origin="ours", stock="1"))
        paths = [np.array([1., 1 + k / 10]) for k in range(3)]
        m = SimpleNamespace(days=self.m.days, last=np.array([9]))
        s, legs = q.trades(m, t, paths, "Q")
        self.assertEqual((list(s.layer), [round(p[-1], 1) for p in legs]), ([1, 2], [1.1, 1.2]))
        s, legs = q.trades(m, t, paths, "E2")
        self.assertEqual((list(s.layer), [round(p[-1], 1) for p in legs]), ([1, 0], [1., 1.2]))

    def test_buying_order_does_not_depend_on_the_other_candidates(self):
        t = pd.DataFrame(dict(stock=["1111", "2222", "1111"], day=pd.to_datetime(["2020-01-02", "2020-01-02", "2020-01-09"])))
        a, b = q.luck(t, 50), q.luck(t.iloc[[2, 1]], 50)
        np.testing.assert_array_equal(a[:, [2, 1]], b)
        self.assertGreater(np.abs(a[:, 0] - a[:, 2]).max(), .1)


class SummaryTest(unittest.TestCase):
    def test_grades_follow_the_design(self):
        self.assertEqual([q.grade(v) for v in (-1.01, -1, 0, .99, 1, 3, 3.01)], ["understated", "none", "none", "none", "mild", "mild", "severe"])

    def rows(self, value):
        out = []
        for rule in q.RULES:
            for step in q.STEPS:
                for seg in (*q.PERIODS, q.FULL):
                    out += [dict(rule=rule, step=step, segment=seg, seed=k, setting="main", cagr=value(rule, step, seg) + k, mdd=-20. - k, entries=5, average=1.,
                                 absent=0, absent_average=np.nan, exposure=50.) for k in range(3)]
        return pd.DataFrame(out)

    def etf(self, v=10.):
        return pd.DataFrame(dict(etf=v, etf_mdd=-30.), index=[*q.PERIODS, q.FULL])

    def test_change_is_against_the_original_step(self):
        s = q.steps_table(self.rows(lambda rule, step, seg: 20. - q.STEPS.index(step)), self.etf())
        x = s[(s.rule == "Q") & (s.segment == q.FULL)]
        self.assertEqual(list(x.step), list(q.STEPS))
        np.testing.assert_allclose(x.change, [0, -1, -2, -3, -4])
        np.testing.assert_allclose(x.paired, [0, -1, -2, -3, -4])
        np.testing.assert_allclose(x.higher, 0)

    def test_verdict_checks_every_statement(self):
        value = lambda rule, step, seg: (12. if rule == "Wide30" else 11.) - (5. if step == "revenue" and seg == q.FULL else 0.)
        s = q.steps_table(self.rows(value), self.etf())
        sets = pd.DataFrame([dict(segment=q.FULL, real=11., beaten=98.)])
        v = q.verdict(s, sets).iloc[0]
        self.assertEqual((round(v.puff, 6), v.grade), (5., "severe"))
        self.assertTrue(v.beats_etf_2017_26_before and v.beats_etf_2012_16_after and v.wide30_after and v.shallower_after and v.bias_shown)
        self.assertFalse(v.beats_etf_2017_26_after)

    def test_the_wide_exit_has_to_lead_in_every_period(self):
        sets = pd.DataFrame([dict(segment=q.FULL, real=11., beaten=90.)])
        for seg in q.PERIODS:
            s = q.steps_table(self.rows(lambda rule, step, x: 10.5 if rule == "Wide30" and x == seg else 12. if rule == "Wide30" else 11.), self.etf())
            v = q.verdict(s, sets).iloc[0]
            self.assertFalse(v.wide30_before or v.wide30_after or v.bias_shown)

    def test_luck_compares_with_random_bans(self):
        m = pd.DataFrame(dict(segment=q.FULL, set=[-1, 0, 1, 2, 3], cagr=[5., 1., 2., 3., 9.], mdd=0., banned=[40, 10, 20, 30, 40]))
        x = q.luck_table(m).iloc[0]
        self.assertEqual((x.real, x.sets, x.beaten, x.banned_real), (5., 4, 75., 40))


if __name__ == "__main__":
    unittest.main()
