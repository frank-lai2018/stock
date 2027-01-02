import research  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_round44 as q


class CalendarTest(unittest.TestCase):
    """Fifty-nine flat days and a strong one, then both indexes leave their lines on chosen days."""
    def closes(self, tw, eq):
        return [np.r_[np.full(59, 100.), 101., x] for x in (tw, eq)]

    def test_both_indexes_have_to_be_below_their_lines(self):
        sell = q.calendars(*self.closes([90, 110, 90, 90, 90], [90, 90, 110, 90, 90]))
        self.assertEqual(list(sell["now"][60:]), [True, False, False, True, True])
        self.assertFalse(sell["none"].any())

    def test_waiting_needs_days_in_a_row(self):
        low, high = 90., 130.
        x = [low, high, low, low, high, low, low, low, low]
        sell = q.calendars(*self.closes(x, x))
        self.assertEqual(list(np.flatnonzero(sell["now"][60:])), [0, 2, 3, 5, 6, 7, 8])
        self.assertEqual(list(np.flatnonzero(sell["two"][60:])), [3, 6, 7, 8])
        self.assertEqual(list(np.flatnonzero(sell["three"][60:])), [7, 8])

    def test_depth_counts_for_both(self):
        sell = q.calendars(*self.closes([98.5, 98.5, 97, 97, 99.5], [98.5, 99.4, 98.5, 97, 96]))
        for name, days in dict(now=[0, 1, 2, 3, 4], deep1=[0, 2, 3], deep2=[3]).items():
            self.assertEqual(list(np.flatnonzero(sell[name][60:])), days, name)

    def test_a_tenth_below_the_high_needs_a_weak_market_too(self):
        sell = q.calendars(*self.closes([90, 90, 130, 90], [91, 90.5, 80, 85]))
        self.assertEqual(list(np.flatnonzero(sell["drop10"][60:])), [1, 3])

    def test_day_on_the_line_is_weak(self):
        sell = q.calendars(np.full(70, 5.), np.full(70, 5.))
        self.assertTrue(sell["now"].all())
        self.assertFalse(sell["deep1"].any())

    def test_later_prices_change_nothing_before(self):
        rng = np.random.default_rng(0)
        tw, eq = [100 * np.cumprod(1 + rng.normal(0, .02, 200)) for _ in range(2)]
        a = q.calendars(tw, eq)
        for cut in range(100, 200, 4):
            for up in (.2, 5):
                b = q.calendars(np.r_[tw[:cut], tw[cut:] * up], np.r_[eq[:cut], eq[cut:] * up])
                for name in a:
                    np.testing.assert_array_equal(a[name][:cut], b[name][:cut])

    def test_index_is_the_plain_average_of_those_that_count(self):
        nan = np.nan
        ret = np.array([[nan, nan, nan], [.10, nan, .20], [nan, .02, -.04]])
        np.testing.assert_allclose(q.index_of(ret), [1, 1.15, 1.15 * .99])
        np.testing.assert_allclose(q.index_of(ret, np.array([True, False, False])), [1, 1.2, 1.2 * .99])
        self.assertAlmostEqual(ret[1, 0], .10)

    def test_spells(self):
        x = np.array([1, 1, 0, 1, 0, 0, 1, 1], bool)
        self.assertEqual([(int(a), int(z)) for a, z in q.spells(x)], [(0, 1), (3, 3), (6, 7)])
        self.assertEqual([(int(a), int(z)) for a, z in q.spells(x, 1)], [(1, 1), (3, 3), (6, 7)])      # what began earlier starts with the account
        self.assertEqual(q.spells(np.zeros(5, bool)), [])

    def test_random_dates_keep_number_and_distance(self):
        weak = np.zeros(40, bool)
        weak[[12, 13, 20, 30, 31, 32]] = True
        got = np.flatnonzero(q.shifted(weak, 10, 15))
        self.assertEqual(list(got), [15, 27, 35])                                    # 12, 20 and 30 move on; the last one comes round again
        self.assertEqual(list(np.flatnonzero(q.shifted(weak, 10, 0))), [12, 20, 30])


class CutTest(unittest.TestCase):
    def setUp(self):
        n = 12
        self.o = np.column_stack([np.linspace(100, 111, n), np.linspace(50, 61, n)])
        self.close = self.o + .5
        sellable = np.ones((n, 2), bool)
        sellable[6, 0] = False
        self.m = SimpleNamespace(days=pd.bdate_range("2020-01-01", periods=n), arrays=(self.o, None, None, None, sellable))
        can = np.where(sellable, np.arange(n)[:, None], n)
        self.m.can = np.minimum.accumulate(can[::-1], axis=0)[::-1]
        self.t = pd.DataFrame(dict(entry=[2, 4], exit=[9, 11], j=[0, 1], closed=[True, False]))
        self.paths = [self.close[2:10, 0] * .999 / (self.o[2, 0] * 1.001) - .006, self.close[4:12, 1] * .999 / (self.o[4, 1] * 1.001) - .006]
        self.paths[0][-1] = .8                                                       # stopped out during day 9

    def sell(self, *on):
        return np.isin(np.arange(12), on)

    def value(self, d, k):
        e, j = self.t.entry[k], self.t.j[k]
        return self.o[d, j] * .999 / (self.o[e, j] * 1.001) - .006

    def test_sold_at_the_next_open(self):
        t, p = q.cut(self.m, self.t, self.paths, self.sell(4))
        self.assertEqual((list(t.exit), list(t.closed)), ([5, 5], [True, True]))
        np.testing.assert_allclose(p[0], [*self.paths[0][:3], self.value(5, 0)])
        np.testing.assert_allclose(p[1], [self.paths[1][0], self.value(5, 1)])
        np.testing.assert_allclose(t.ret, [p[0][-1] - 1, p[1][-1] - 1])

    def test_the_entry_day_counts_but_not_the_days_before(self):
        t, _ = q.cut(self.m, self.t, self.paths, self.sell(1, 2))
        self.assertEqual(list(t.exit), [3, 11])

    def test_a_locked_stock_waits_for_the_next_day(self):
        t, p = q.cut(self.m, self.t, self.paths, self.sell(5))
        self.assertEqual(list(t.exit), [7, 6])
        self.assertAlmostEqual(p[0][-1], self.value(7, 0))
        self.assertEqual(len(p[0]), 6)

    def test_the_open_comes_before_a_stop_later_that_day(self):
        t, p = q.cut(self.m, self.t, self.paths, self.sell(8))
        self.assertEqual(list(t.exit), [9, 9])
        self.assertAlmostEqual(p[0][-1], self.value(9, 0))

    def test_too_late_or_never(self):
        t, p = q.cut(self.m, self.t, self.paths, self.sell(9))                       # the first trade is over by then
        self.assertEqual((list(t.exit), list(t.closed)), ([9, 10], [True, True]))
        self.assertEqual(p[0][-1], .8)
        t, p = q.cut(self.m, self.t, self.paths, self.sell(11))                      # no open left to sell at
        self.assertEqual((list(t.exit), list(t.closed)), ([9, 11], [True, False]))
        t, p = q.cut(self.m, self.t, self.paths, self.sell())
        self.assertIs(p[1], self.paths[1])

    def test_input_is_left_alone(self):
        before = [x.copy() for x in self.paths]
        q.cut(self.m, self.t, self.paths, self.sell(4))
        for a, b in zip(before, self.paths):
            np.testing.assert_array_equal(a, b)

    def test_halves(self):
        a, b = q.halves([np.array([1., 1.2]), np.array([1., .9, .8])], [np.array([1., 1.3, 1.5, 1.6]), np.array([1., .9, .8])])
        np.testing.assert_allclose(a, [1, 1.25, 1.35, 1.4])                           # the first half stays at 1.2
        np.testing.assert_allclose(b, [1, .9, .8])

    def test_every_way_uses_its_own_calendar(self):
        self.m.t, self.m.paths = self.t, self.paths
        sell = {w: self.sell(*d) for w, d in dict(now=(4, 5), two=(5,), none=()).items()}
        with patch.object(q.b43, "trades", side_effect=lambda m, t, p, rule: (t, p)):
            exits = {w: list(q.run(self.m, w, sell)[0].exit) for w in ("now", "two", "none")}
            t, p = q.run(self.m, "half", sell)
            np.testing.assert_array_equal(self.m.bear, sell["two"])
        self.assertEqual(exits, dict(now=[5, 5], two=[7, 6], none=[9, 11]))
        self.assertEqual(list(t.exit), [7, 6])
        np.testing.assert_allclose(p[1], [self.paths[1][0], (self.value(5, 1) + self.paths[1][1]) / 2, (self.value(5, 1) + self.value(6, 1)) / 2])


class StressTest(unittest.TestCase):
    """Three trades and two weak spells (day 4, days 8 to 10). An account is simply the sum of the returns."""
    def setUp(self):
        n = 16
        self.o = np.column_stack([100 + 3. * np.arange(n), 100 - 2. * np.arange(n), 100 + 5. * np.sin(np.arange(n))])
        on = lambda *d: np.isin(np.arange(n), d)
        self.m = SimpleNamespace(key=q.FULL, t0=1, days=pd.bdate_range("2020-01-01", periods=n), arrays=(self.o,), can=np.tile(np.arange(n)[:, None], (1, 3)),
                                 sell=dict(now=on(4, 8, 9, 10), none=on(), two=on(9, 10), three=on(10)), tw=100. + np.arange(n), eq=np.full(n, 7.))
        self.m.t = pd.DataFrame(dict(entry=[1, 6, 2], exit=[15, 12, 3], j=[0, 1, 2], closed=[False, True, True], stock=["1", "2", "3"]))
        self.m.paths = [(self.o[e:z + 1, j] + .5) * .999 / (self.o[e, j] * 1.001) - .006 for e, z, j in ((1, 15, 0), (6, 12, 1), (2, 3, 2))]
        self.calls = []

        def measure(m, t, legs, u, slots=10):
            self.calls.append((list(t.exit), slots))
            np.testing.assert_allclose(t.ret, [p[-1] - 1 for p in legs])
            return pd.DataFrame([dict(segment=s, seed=k, cagr=100 * t.ret.sum(), mdd=-1.) for s in ("2017-23", q.FULL) for k in range(2)]), np.ones((2, n)) * [[1.], [3.]], np.array([[1, 0, 1], [1, 1, 0]], bool)
        for name, new in dict(trades=lambda m, t, p, rule: (t.assign(layer=[1, 0, 1]), p), luck=lambda t, k: np.full((k, len(t)), .25), measure=measure).items():
            x = patch.object(q.b43, name, new)
            x.start()
            self.addCleanup(x.stop)
        x = patch.object(q, "load", lambda key: self.m)
        x.start()
        self.addCleanup(x.stop)

    def value(self, k, d):
        e, j = self.m.t.entry[k], self.m.t.j[k]
        return self.o[d, j] * .999 / (self.o[e, j] * 1.001) - .006

    def single(self, way):
        d = q.one_by_one((q.FULL, way))
        self.assertTrue((d.way == way).all())
        self.assertEqual(set(d.segment), {"2017-23", q.FULL})
        return d[d.segment == q.FULL].set_index("spell").change

    def test_ignoring_one_spell_at_a_time(self):
        got, (a, b) = self.single("now"), (str(self.m.days[d].date()) for d in (4, 8))
        self.assertEqual(list(got.index), ["", a, b])
        self.assertAlmostEqual(got[""], 0)
        self.assertAlmostEqual(got[a], 100 * (self.value(0, 9) - self.value(0, 5)))
        self.assertAlmostEqual(got[b], 100 * (self.m.paths[1][-1] - self.value(1, 9)))
        self.assertEqual(list(np.flatnonzero(self.m.sell["now"])), [4, 8, 9, 10])               # the real calendar is untouched

    def test_putting_one_spell_back_to_the_current_rule(self):
        a, b = (str(self.m.days[d].date()) for d in (4, 8))
        first, second = 100 * (self.value(0, 10) - self.value(0, 5)), 100 * (self.value(1, 10) - self.value(1, 9))
        got = self.single("two")
        self.assertAlmostEqual(got[""], first + second)
        self.assertAlmostEqual(got[a], second)
        self.assertAlmostEqual(got[b], 100 * (self.value(0, 9) - self.value(0, 5)))             # day 8 sells what day 4 did not
        half = self.single("half")
        self.assertAlmostEqual(half[""], (first + second) / 2)
        self.assertAlmostEqual(half[a], second / 2)
        self.assertEqual(list(np.flatnonzero(self.m.sell["two"])), [9, 10])

    def test_wrong_dates_sell_once_per_spell(self):
        real = q.random_dates((q.FULL, -1, 1))
        self.assertEqual((set(real["set"]), set(real.moved)), ({-1}, {0}))
        self.assertAlmostEqual(real[real.segment == q.FULL].cagr.iloc[0], self.single("now")[""] + 100 * (self.value(0, 5) + self.value(1, 9) + self.m.paths[2][-1] - 3))
        self.m.t0 = -100                                                                        # room for the smallest move of twenty sessions
        with patch.object(q, "shifted", side_effect=lambda weak, t0, by: np.zeros(16, bool)) as f:
            got = q.random_dates((q.FULL, 0, 30))
            again = q.random_dates((q.FULL, 10, 5))
        moves = [c.args[2] for c in f.call_args_list]
        self.assertTrue(all(20 <= x < 96 for x in moves))
        self.assertGreater(len(set(moves[:30])), 15)
        self.assertEqual(moves[30:], moves[10:15])                                              # the batch does not matter
        self.assertEqual(sorted(set(got["set"])), list(range(30)))
        self.assertAlmostEqual(again.cagr.iloc[0], 100 * (sum(p[-1] for p in self.m.paths) - 3))

    def test_leaving_companies_out_of_the_index(self):
        self.m.ret, self.m.tw = np.zeros((16, 400)), np.arange(16.)
        seen = []

        def index(ret, out):
            seen.append(out.copy())
            return out
        with patch.object(q, "index_of", index), patch.object(q, "calendars", lambda tw, eq: {w: self.m.sell["now"] if w != "two" or not eq.any() else self.m.sell["three"] for w in q.WAYS}):
            real, got = q.noise((q.FULL, -1, 1)), q.noise((q.FULL, 0, 3))
            q.noise((q.FULL, 2, 1))
        self.assertEqual([int(x.sum()) for x in seen], [0, 40, 40, 40, 40])
        np.testing.assert_array_equal(seen[3], seen[4])
        self.assertFalse((seen[1] == seen[2]).all())
        self.assertEqual(set(real.way), set(q.WAYS) - {"none"})
        self.assertEqual((set(real["set"]), sorted(set(got["set"]))), ({-1}, [0, 1, 2]))
        self.assertTrue((got.days_changed == 0).all())
        x = got[(got.segment == q.FULL) & (got["set"] == 0)].set_index("way").cagr
        self.assertAlmostEqual(x["two"] - x["now"], 100 * (self.value(0, 11) - self.value(0, 5) + self.value(1, 11) - self.value(1, 9)))

    def test_what_every_spell_sold(self):
        self.m.sell["now"][14] = True                                                           # nothing is left to sell by then
        with tempfile.TemporaryDirectory() as d, patch.object(q, "CACHE", Path(d)):
            q.accounts((q.FULL, "now"))
            got = q.events(q.FULL)
            kept = pd.read_pickle(Path(d) / f"done_{q.FULL}_now.pkl")
        self.assertEqual(list(got.days), [1, 3, 1])
        self.assertEqual(list(got.trades), [1, 1, 0])
        self.assertEqual(list(got.held), [1, .5, 0])                                            # both accounts had the first trade, one the second
        for k, (row, d) in enumerate(((got.iloc[0], (5, 9, 10)), (got.iloc[1], (9, None, 10)))):
            want = [self.value(k, x) if x else self.m.paths[k][-1] for x in d]
            np.testing.assert_allclose([row.sold, row.ignored, row.waited], [100 * (x - 1) for x in want])
        self.assertTrue(np.isnan(got.sold.iloc[2]))
        self.assertAlmostEqual(got.taiex_5.iloc[0], 100 * (109 / 104 - 1))
        self.assertAlmostEqual(got.taiex_20.iloc[0], 100 * (115 / 104 - 1))                     # as far as there are prices
        self.assertEqual(list(got.open_at_end), [False] * 3)
        self.assertEqual(list(kept["curve"]), [2.] * 16)

    def test_where_the_gain_comes_from(self):
        a, b = q.parked([np.array([1., 1.2, .9, 1.4]), np.array([1., 1.1])], [np.array([1., 1.3]), np.array([1., 1.1])])
        np.testing.assert_allclose(a, [1, 1.3, 1.3, 1.3])                                       # sold on the second day, then only cash
        np.testing.assert_allclose(b, [1, 1.1])
        self.m.base, self.m.close, asked = None, None, []

        def fixed(base, arrays, close, *, bear_exit, horizon, gain, loss):
            asked.append((int(bear_exit.sum()), horizon, gain, loss))
            z = 7 if bear_exit.any() else 9
            return pd.DataFrame(dict(entry=[1, 6, 2], exit=[z, z, 3], closed=True)), [np.full(z, 1.), np.full(z - 5, 1.), np.full(2, 1. + z / 100)]
        usual = q.b43.measure

        def busy(m, t, legs, u):
            """An account that earns one more point for every day a slot is free."""
            d, *rest = usual(m, t, legs, u)
            return d.assign(cagr=d.cagr - t.exit.sum()), *rest
        with patch.object(q.r11, "build_paths", fixed), patch.object(q.b43, "measure", busy):
            split, years = q.explain((q.FULL, "Q"))
        self.assertEqual(asked, [(0, 60, .2, .2), (4, 60, .2, .2)])
        x = split[split.segment == q.FULL].set_index("step")
        self.assertTrue((x.candidates == 3).all())
        gone = 100 * (self.value(0, 5) + self.value(1, 9) - self.m.paths[0][-1] - self.m.paths[1][-1])
        for step, want in dict(sale=gone, reuse=13, both=gone + 13, fixed=-2 + 4).items():      # 30 days against 17, and 21 against 17
            self.assertAlmostEqual(x.change[step], want, msg=step)
        self.assertEqual(self.calls[0][0], self.calls[1][0])                                    # money that waits keeps its slot
        self.assertEqual(self.calls[2][0], [5, 9, 3])
        self.assertEqual(self.calls[4][0], [7, 7, 3])

    def test_what_the_freed_money_bought(self):
        self.m.t["day"], self.m.t["name"] = self.m.days[[0, 5, 1]], ["a", "b", "c"]
        real, later = q.b43.measure, []

        def measure(m, t, legs, u):
            """The second call is the one in which the spell is ignored."""
            later.append(1)
            d, eq, filled = real(m, t, legs, u)
            return d, eq, filled if len(later) % 2 else np.zeros_like(filled)
        with patch.object(q.b43, "measure", measure):
            got = q.bought_after(str(self.m.days[4].date()))
            self.assertEqual((list(got.stock), list(got.taken), list(got.taken_ignored)), (["2"], [.5], [0.]))
            self.assertAlmostEqual(got.ret.iloc[0], self.value(1, 9) - 1)
            self.assertEqual(self.calls[1][0], [9, 9, 3])                                       # the later spell still sells
            self.assertEqual(len(q.bought_after(str(self.m.days[4].date()), within=1)), 0)
            self.assertEqual(len(q.bought_after(str(self.m.days[4].date()), within=2)), 1)
            self.assertEqual(len(q.bought_after(str(self.m.days[8].date()))), 0)
            self.m.t.loc[1, "entry"] = 9
            self.m.paths[1] = self.m.paths[1][:4]
            got = q.bought_after(str(self.m.days[8].date()))
        self.assertAlmostEqual(got.ret.iloc[0], self.value(1, 10) - 1)
        self.assertAlmostEqual(got.ret_ignored.iloc[0], self.m.paths[1][-1] - 1)

    def test_one_fund_in_and_out(self):
        o, c = np.array([10., 11, 12, 13, 14, 15, 16]), np.array([10.5, 11.5, 12.5, 13.5, 14.5, 15.5, 16.5])
        v, sales = q.in_and_out(o, c, np.array([0, 0, 1, 1, 0, 0, 1], bool), 1)
        buy, sell = 11 * 1.001, 13 * .999 * .996
        np.testing.assert_allclose(v, [1, 11.5 / buy, 12.5 / buy, sell / buy, sell / buy, sell / buy * 15.5 / 15.015, sell / buy * 16.5 / 15.015])
        self.assertEqual(sales, 1)
        v, sales = q.in_and_out(o, c, np.ones(7, bool), 1)                                       # weak from the start: never bought
        self.assertEqual((list(v), sales), ([1.] * 7, 0))

    def test_fund_uses_each_calendar(self):
        self.m.days = pd.bdate_range("2017-01-02", periods=16)
        e = pd.DataFrame(dict(adj_open=[np.nan, *np.arange(2., 17)], adj_close=np.arange(1., 17)))
        with patch.object(q.b43.b40.b.r29, "etf", lambda days: e), patch.object(q.b43, "spans_of", lambda key: [(key, "2017", "2017")]), \
                patch.object(q.b43.pf, "seg_metrics", lambda v, days, a, z: dict(cagr=v[-1], mdd=0., sharpe=9.)):
            got = q.fund(q.FULL).set_index("way")
        self.assertEqual(list(got.sales), [0, 2, 1])
        self.assertAlmostEqual(got.cagr["none"], 16 / 2.002)
        self.assertAlmostEqual(got.cagr["two"], 11 * .999 * .996 / 2.002 * 16 / 13.013)                 # out on day 10, back on day 12

    def test_years_start_from_the_close_before(self):
        n = 6
        self.m.days, self.m.t0 = pd.DatetimeIndex(["2019-12-30", "2019-12-31", "2020-01-02", "2020-12-31", "2021-01-04", "2021-01-05"]), 1
        self.m.base = self.m.close = None
        curves = iter([np.array([[1, 1, 1.5, 2, 2, 3.], [1, 1, 1, 1, 1, 1.5], [1, 1, 1, 1.5, 1, 1.5]]), np.ones((3, n)),
                       np.array([[1, 1.1, 2, 2.2, 1, 1.1], [1, 1, 1, 4, 1, 2.], [1, 1, 1, 1.6, 1, 2.4]]), *[np.ones((3, n))] * 2])
        table = pd.DataFrame(dict(segment=q.FULL, seed=[0, 1], cagr=0., mdd=0.))
        with patch.object(q.b43, "measure", lambda *a: (table, next(curves), None)), patch.object(q.r11, "build_paths", lambda *a, **k: (self.m.t, self.m.paths)), \
                patch.object(q, "run", lambda *a: (self.m.t.assign(layer=0), self.m.paths)):
            y = q.explain((q.FULL, "Q"))[1].set_index("year")
        self.assertEqual(list(y.index), [2019, 2020, 2021])
        np.testing.assert_allclose(y.loc[2019, ["none", "now", "change", "better"]].astype(float), [0, 0, 0, 100 / 3])
        np.testing.assert_allclose(y.loc[2020, ["none", "now", "change", "better"]].astype(float), [50, 100, 10, 200 / 3])      # 100, 0, 50 before and 100, 300, 60 now
        np.testing.assert_allclose(y.loc[2021, ["none", "now", "change", "better"]].astype(float), [50, -50, -100, 100 / 3])

    def test_accounts_and_side_views(self):
        with tempfile.TemporaryDirectory() as d, patch.object(q, "CACHE", Path(d)):
            q.accounts((q.FULL, "two"))
            got = pd.read_pickle(Path(d) / f"done_{q.FULL}_two.pkl")
        x = got["rows"].drop_duplicates(["rule", "setting"])[["rule", "setting"]]
        self.assertEqual([tuple(r) for r in x.to_numpy()], [("Q", "main"), ("Q", "slots5"), ("Q", "slots20"), ("Wide30", "main"), ("E2", "main")])
        self.assertEqual([s for _, s in self.calls], [10, 5, 20, 10, 10])
        self.assertEqual(self.calls[0][0], [10, 10, 3])
        self.assertTrue((got["rows"].way == "two").all())
        self.assertEqual(list(got["trades"].taken), [1, .5, .5])

    def test_layers_come_before_luck(self):
        with patch.object(q.b43, "luck", lambda t, k: np.array([[0., .9, .5]])):
            self.assertEqual(list(q.ranks(pd.DataFrame(dict(layer=[1, 0, 1])), 1).argsort(axis=1)[0]), [1, 0, 2])


class AnswerTest(unittest.TestCase):
    segments = (*q.PERIODS, q.FULL)

    def rows(self, change, deeper=None):
        """Three orderings; every way adds `change` points a year and `deeper` points of drawdown to the current rule."""
        out = []
        for w in q.WAYS:
            for seg in self.segments:
                for k in range(3):
                    out.append(dict(rule="Q", setting="main", segment=seg, way=w, seed=k, cagr=10. + k + change.get((w, seg), change.get(w, 0.)),
                                    mdd=-20. - k + (deeper or {}).get((w, seg), (deeper or {}).get(w, 0.)), entries=5, average=1., exposure=50.))
        etf = pd.DataFrame(dict(etf=5., etf_mdd=-30.), index=self.segments)
        return q.summary_table(pd.DataFrame(out), etf)

    def table(self, change, deeper=None):
        """The same as `rows`, without the accounts in between."""
        at = lambda d, w, seg: (d or {}).get((w, seg), (d or {}).get(w, 0.))
        return pd.DataFrame([dict(rule="Q", setting="main", way=w, segment=s, change_now=at(change, w, s), mdd_change_now=at(deeper, w, s), change_none=at(change, w, s) - at(change, "none", s),
                                  mdd_change_none=at(deeper, w, s) - at(deeper, "none", s)) for w in q.WAYS for s in self.segments])

    def test_the_short_way_to_a_summary_is_the_same(self):
        change, deeper = {"none": -2., "two": 1., ("two", "2017-23"): -.5}, {"none": -5., ("half", q.FULL): .5}
        a, b = (x.set_index(["way", "segment"]).sort_index() for x in (self.rows(change, deeper), self.table(change, deeper)))
        for c in ("change_now", "mdd_change_now", "change_none", "mdd_change_none"):
            np.testing.assert_allclose(a[c], b[c], atol=1e-12)

    def dates(self, beaten):
        return pd.DataFrame([dict(segment=q.FULL, set=-1, cagr=10.)] + [dict(segment=q.FULL, set=n, cagr=9. if n < beaten else 11.) for n in range(100)])

    def test_changes_compare_the_same_ordering(self):
        s = self.rows(dict(none=-2., two=1.)).set_index(["way", "segment"])
        self.assertAlmostEqual(s.change_now[("two", q.FULL)], 1)
        self.assertAlmostEqual(s.change_none[("now", q.FULL)], 2)
        self.assertEqual((s.better_none[("now", q.FULL)], s.better_now[("now", q.FULL)]), (100, 0))

    def test_first_question(self):
        ask = lambda change, deeper, beaten=99: q.usefulness(self.table(change, deeper), self.dates(beaten)).iloc[0]
        got = ask(dict(none=-1.), dict(none=-5.))
        self.assertEqual((got.answer, got.timing), ("useful", True))
        self.assertEqual(ask(dict(none=1.), dict(none=-5.)).answer, "insurance")
        self.assertEqual(ask(dict(none=-1.), {"none": -5., ("none", "2012-16"): .5}).answer, "useless")          # deeper in one period is enough
        self.assertEqual(ask({"none": 1., ("none", q.FULL): 0.}, dict(none=0.)).answer, "useful")
        got = ask(dict(none=-1.), dict(none=-5.), 95)
        self.assertEqual((got.dates_beaten, got.timing), (95, False))

    def spread(self, **wide):
        base = {w: 1. for w in q.WAYS} | wide
        return pd.DataFrame([dict(segment=q.FULL, way=w, set=n, cagr=v * n) for w, v in base.items() for n in range(11)] + [dict(segment=q.FULL, way="two", set=-1, cagr=999.)])

    def single(self, **low):
        rows = [dict(segment=q.FULL, way=w, spell=d, change=low.get(w, 1.) if d == "b" else 2.) for w in (q.MAIN, *q.OTHERS) for d in "abc"]
        return pd.DataFrame(rows + [dict(segment=q.FULL, way="two", spell="", change=-9.), dict(segment="2012-16", way="two", spell="a", change=-9.)])

    def test_second_question_needs_all_four(self):
        good = dict(two=1.)
        ask = lambda change=good, deeper=None, single=None, spread=None: q.gates(self.table(change, deeper), self.single() if single is None else single, self.spread() if spread is None else spread).set_index("way").loc["two"]
        self.assertTrue(ask().passed)
        self.assertFalse(ask({"two": 1., ("two", "2017-23"): -.1}).returns)
        self.assertTrue(ask({"two": 1., ("two", q.FULL): -.1}).returns)                          # the whole span is not one of the three periods
        self.assertTrue(ask(deeper=dict(two=-1.)).drawdown)
        got = ask(deeper={("two", "2024-26"): -1.1})
        self.assertEqual((got.returns, got.drawdown, got.passed), (True, False, False))
        got = ask(single=self.single(two=-.2))
        self.assertEqual((got.single, got.worst_spell, got.passed), (False, "b", False))
        got = ask(spread=self.spread(two=1.01))
        self.assertEqual((got.steady, got.passed), (False, False))
        self.assertAlmostEqual(got.spread_now, 9.)

    def test_every_other_way_is_judged_too(self):
        got = q.gates(self.table({}), self.single(), self.spread())
        self.assertEqual(list(got.way), [q.MAIN, *q.OTHERS])


if __name__ == "__main__":
    unittest.main()
