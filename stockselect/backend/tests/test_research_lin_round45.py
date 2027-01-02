import research  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_round45 as q


class WeakTest(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(3)
        self.close = 50 * np.cumprod(1 + rng.normal(0, .02, (200, 4)), axis=0)
        self.close[:, 3] = np.nan                                                    # a stock without any price
        self.tw, self.eq = [100 * np.cumprod(1 + rng.normal(0, .01, 200)) for _ in range(2)]
        self.flow = rng.normal(0, 1, (200, 4))
        self.flow[:, 3] = np.nan
        self.when = np.arange(200) % 3 == 0

    def weak(self, **new):
        return q.weak_stocks(**(dict(close=self.close, tw=self.tw, eq=self.eq, flow=self.flow, when=self.when) | new))

    def test_each_definition_by_hand(self):
        w = self.weak()
        for t in (125, 150, 199):
            for j in range(3):
                c = self.close[:, j]
                self.assertEqual(w["line"][t, j], not c[t] > c[t - 59:t + 1].mean())
                self.assertEqual(w["behind"][t, j], not c[t] / c[t - 20] > self.eq[t] / self.eq[t - 20])
                self.assertEqual(w["sold"][t, j], not self.flow[t - 5:t, j].sum() > 0)         # today's foreign trades are not known yet
        for t in np.flatnonzero(self.when[120:]) + 120:
            ref = min(range(t - 120, t - 19), key=lambda d: self.tw[d])
            for j in range(3):
                low = min(self.close[d, j] for d in range(max(0, ref - 3), ref + 4))
                self.assertEqual(w["neck"][t, j], not min(self.close[ref + 4:t + 1, j]) > low)

    def test_what_cannot_be_shown_to_be_strong_is_weak(self):
        w = self.weak()
        for name, x in w.items():
            self.assertTrue(x[:, 3].all(), name)
        self.assertTrue(w["line"][:59].all() and w["behind"][:20].all() and w["sold"][:5].all() and w["neck"][:120].all())
        self.assertTrue(w["neck"][~self.when].all())                                 # not worked out on other days
        gap = self.flow.copy()
        gap[150, 0] = np.nan
        self.assertTrue(self.weak(flow=gap)["sold"][151:156, 0].all())

    def test_neckline_is_at_least_twenty_sessions_old(self):
        tw, c = np.linspace(200, 100, 200), np.full((200, 2), 10.)                    # a market that only falls: the low that counts is 20 sessions ago
        c[127:134], c[140, 0] = 9, 8
        w = self.weak(close=c, tw=tw, flow=np.ones((200, 2)), when=np.arange(200) == 150)["neck"]
        self.assertEqual(list(w[150]), [True, False])

    def test_equal_is_weak(self):
        flat = dict(close=np.full((200, 2), 7.), tw=np.full(200, 5.), eq=np.full(200, 3.), flow=np.zeros((200, 2)), when=np.ones(200, bool))
        for name, x in q.weak_stocks(**flat).items():
            self.assertTrue(x.all(), name)

    def test_later_prices_change_nothing_before(self):
        a = self.weak()
        for cut in (130, 151, 180):
            for up in (.3, 4):
                later = lambda x: np.r_[x[:cut], x[cut:] * up]
                b = self.weak(close=later(self.close), tw=later(self.tw), eq=later(self.eq), flow=np.r_[self.flow[:cut], -self.flow[cut:]])
                for name in a:
                    np.testing.assert_array_equal(a[name][:cut], b[name][:cut], name)


class Market(unittest.TestCase):
    """Four trades, two weak spells of the market (days 4 to 6 and 9 to 11), every price different."""
    def setUp(self):
        n = 16
        self.o = np.column_stack([100 + 3. * np.arange(n), 100 - 2. * np.arange(n), 100 + 5. * np.sin(np.arange(n)), 60 + 1. * np.arange(n)])
        on = lambda *d: np.isin(np.arange(n), d)
        self.now = on(4, 5, 6, 9, 10, 11)
        rows = [(1, 15, 0, False), (4, 13, 1, True), (2, 5, 2, True), (8, 15, 3, False)]
        self.m = SimpleNamespace(key=q.FULL, t0=1, days=pd.bdate_range("2020-01-01", periods=n), arrays=(self.o,), close=self.o + .5, can=np.tile(np.arange(n)[:, None], (1, 4)), sell=dict(now=self.now), last=np.full(4, 15))
        self.m.t = pd.DataFrame(rows, columns=["entry", "exit", "j", "closed"]).assign(stock=list("1234"), core=[True, True, False, True], q=[2, 1, 2, 3], i=[0, 3, 1, 7], origin="ours")
        self.m.paths = [(self.o[e:z + 1, j] + .5) * .999 / (self.o[e, j] * 1.001) - .006 for e, z, j, _ in rows]
        self.m.weak = {}

    def value(self, k, d):
        e, j = self.m.t.entry[k], self.m.t.j[k]
        return self.o[d, j] * .999 / (self.o[e, j] * 1.001) - .006

    def weak(self, *days):
        """Weak days of every trade, given as days of the calendar."""
        return [np.isin(np.arange(e, e + len(x)), d) for e, x, d in zip(self.m.t.entry, self.m.paths, days)]


class SellTest(Market):
    def test_flags(self):
        self.assertTrue(all(x.all() for x in q.flags(self.m, "now")))
        self.assertFalse(any(x.any() for x in q.flags(self.m, "none")))
        self.assertEqual([len(x) for x in q.flags(self.m, "none")], [15, 10, 4, 8])
        self.assertTrue(q.flags(self.m, "loss")[1].all())                            # falls every day
        up = q.flags(self.m, "loss")[0]
        self.assertEqual(list(up[:3]), [True, False, False])                         # the first close does not cover the costs yet
        self.assertEqual([int(x.sum()) for x in q.flags(self.m, "gain20")], [int((x < 1.2).sum()) for x in self.m.paths])
        table = np.arange(16 * 4).reshape(16, 4) % 5 == 0
        self.m.weak = dict(line=table)
        for e, j, got, x in zip(self.m.t.entry, self.m.t.j, q.flags(self.m, "line"), self.m.paths):
            np.testing.assert_array_equal(got, table[e:e + len(x), j])

    def test_decisions(self):
        plan = q.decisions(self.m, self.weak([5, 10], [3, 7, 13], [4], [9, 12]))
        self.assertEqual([(list(i), list(d)) for i, d in plan], [([0, 1, 2], [5, -1, 4]), ([0, 1, 3], [10, -1, 9])])
        late = q.decisions(self.m, self.weak([15], [12], [5], [11]))                  # the third trade ends on day 5 anyway
        self.assertEqual([list(d) for _, d in late], [[-1, -1, -1], [-1, -1, 11]])
        self.m.sell["now"] = np.isin(np.arange(16), (12, 13, 14, 15))
        self.assertEqual([list(i) for i, _ in q.decisions(self.m, self.weak([], [], [], []))], [[0, 1, 3]])
        self.assertEqual(list(q.decisions(self.m, self.weak([15], [13], [], [14]))[0][1]), [-1, -1, 14])   # no open is left after day 15, and the second trade is over on day 13

    def test_a_company_that_left_the_market_is_not_held_any_more(self):
        weak = self.weak([5, 10], [7, 10], [4], [9, 12])
        ask = lambda: [(list(i), list(d)) for i, d in q.decisions(self.m, weak)]
        before = ask()
        self.m.last = np.array([9, 9, 9, 9])                                          # only a company marked as missing has left; the others are merely not traded
        self.assertEqual(ask(), before)
        self.m.t["origin"] = ["absent", "ours", "ours", "ours"]
        self.assertEqual(ask(), [([0, 1, 2], [5, -1, 4]), ([1, 3], [10, 9])])
        self.m.t["origin"], self.m.last = "absent", np.array([9, 15, 15, 15])           # every stock has a last price of its own
        self.assertEqual(ask(), [([0, 1, 2], [5, -1, 4]), ([1, 3], [10, 9])])
        self.m.last[0] = 10                                                           # can still be sold on day 10, so only day 9 is looked at
        self.assertEqual(ask()[1], ([0, 1, 3], [-1, 10, 9]))
        self.assertEqual(list(q.last_day(self.m)), [9, 12, 4, 14])
        self.m.last[0] = 15
        self.assertEqual(ask(), before)

    def test_first_sale_counts(self):
        idx = np.array([0, 1, 2, 3])
        u = q.chosen(self.m, [(idx, np.array([5, -1, 5, -1])), (idx, np.array([9, 12, -1, 15]))])
        self.assertEqual(list(u), [5, 12, 16, 16])                                    # a day after the trade is over sells nothing
        self.assertEqual(list(q.chosen(self.m, [(idx, np.array([9, 9, 4, 9])), (idx, np.array([5, -1, -1, 14]))])), [5, 9, 4, 9])

    def test_trim(self):
        before = [x.copy() for x in self.m.paths]
        self.m.can[6:9, 1] = 9                                                        # locked for three days
        t, legs = q.trim(self.m, np.array([4, 5, 16, 14]))
        self.assertEqual((list(t.exit), list(t.closed)), ([5, 9, 5, 15], [True] * 4))
        for k, d in ((0, 5), (1, 9), (3, 15)):
            self.assertAlmostEqual(legs[k][-1], self.value(k, d))
            np.testing.assert_array_equal(legs[k][:-1], before[k][:len(legs[k]) - 1])
        self.assertIs(legs[2], self.m.paths[2])
        np.testing.assert_allclose(t.ret, [x[-1] - 1 for x in legs])
        for a, b in zip(before, self.m.paths):
            np.testing.assert_array_equal(a, b)
        self.m.can[15, 3] = 16                                                        # cannot be sold any more
        t, legs = q.trim(self.m, np.array([16, 16, 16, 14]))
        self.assertEqual((t.exit[3], t.closed[3]), (15, False))
        self.assertIs(legs[3], self.m.paths[3])

    def test_selling_everything_is_the_rule_of_round_44(self):
        t, legs = q.trim(self.m, q.chosen(self.m, q.decisions(self.m, q.flags(self.m, "now"))))
        a, b = q.p.cut(self.m, self.m.t, self.m.paths, self.now)
        pd.testing.assert_frame_equal(t, a)
        for x, y in zip(legs, b):
            np.testing.assert_allclose(x, y)

    def test_members(self):
        self.assertEqual(list(q.members(self.m, "Q")), [True, False, True, True])
        self.assertEqual(list(q.members(self.m, "E2")), [True, True, False, True])

    def test_lots(self):
        idx = np.arange(40)
        day = np.where(idx % 4 == 0, 5, -1)
        mine = np.arange(50) < 30
        plan = [(idx, day), (idx[:10], day[:10])]
        a, b = q.shuffled(plan, mine, np.random.default_rng(1)), q.shuffled(plan, mine, np.random.default_rng(2))
        for new, (i, old) in zip(a, plan):
            np.testing.assert_array_equal(new[0], i)
            own = mine[i]
            self.assertEqual(sorted(new[1][own]), sorted(old[own]))
            np.testing.assert_array_equal(new[1][~own], old[~own])
        self.assertFalse((a[0][1] == day).all())
        self.assertFalse((a[0][1] == b[0][1]).all())
        np.testing.assert_array_equal(day, np.where(idx % 4 == 0, 5, -1))             # the real choice is left alone


class AccountTest(Market):
    """An account here is the sum of the returns, plus a hundredth for every day a slot is free."""
    def setUp(self):
        super().setUp()
        self.calls = []
        self.m.t["layer"] = 0

        def trades(m, t, legs, rule):
            keep = q.members(m, rule)
            return t[keep].reset_index(drop=True), [x for x, k in zip(legs, keep) if k]

        def measure(m, t, legs, u, slots=10):
            self.assertEqual([len(x) for x in legs], list(t.exit - t.entry + 1))       # every path is as long as its trade
            self.calls.append((list(t.exit), slots, u.shape))
            value = 100 * (t.ret.sum() - .01 * t.exit.sum())
            return pd.DataFrame([dict(segment=s, seed=k, cagr=value + k, mdd=-1.) for s in ("2017-23", q.FULL) for k in range(3)]), np.array([[1.], [2], [9]]) * np.ones(16), np.arange(3 * len(t)).reshape(3, -1) % 2 == 0
        for target, name, new in ((q.b43, "trades", trades), (q.b43, "measure", measure), (q.b43, "luck", lambda t, n: np.zeros((n, len(t)))), (q, "load", lambda key: self.m)):
            x = patch.object(target, name, new)
            x.start()
            self.addCleanup(x.stop)
        table = np.zeros((16, 4), bool)
        table[4, 0] = table[10, 1] = table[9, 3] = True
        self.m.weak = dict(neck=table)

    def total(self, *exits):
        """The account of rule Q for given exits of the trades 0, 2 and 3; None is a trade that runs until its own end."""
        out = 0
        for k, d in zip((0, 2, 3), exits):
            out += (self.m.paths[k][-1] if d is None else self.value(k, d)) - 1 - .01 * (self.m.t.exit[k] if d is None else d)
        return 100 * out

    def test_accounts(self):
        with tempfile.TemporaryDirectory() as d, patch.object(q, "CACHE", Path(d)):
            q.accounts((q.FULL, "neck"))
            got = pd.read_pickle(Path(d) / f"done_{q.FULL}_neck.pkl")
        self.assertEqual([c[0] for c in self.calls], [[5, 5, 10]] * 3 + [[5, 11, 10]] * 3)
        self.assertEqual([c[1:] for c in self.calls], [(10, (1000, 3)), (5, (200, 3)), (20, (200, 3))] * 2)
        x = got["rows"].drop_duplicates(["rule", "setting"])
        self.assertEqual([tuple(r) for r in x[["rule", "setting"]].to_numpy()], [(r, s) for r in q.RULES for s in ("main", "slots5", "slots20")])
        self.assertTrue((got["rows"].way == "neck").all())
        self.assertEqual(list(got["curves"]["Q"]), [2.] * 16)
        self.assertEqual(list(got["trades"]["E2"].stock), ["1", "2", "4"])
        np.testing.assert_allclose(got["trades"]["Q"].taken, [2 / 3, 1 / 3, 2 / 3])

    def test_one_spell_sells_everything(self):
        got = q.put_back((q.FULL, "Q", "neck"))
        got = got[got.segment == q.FULL].set_index("spell").change
        a, b = (str(self.m.days[d].date()) for d in (4, 9))
        self.assertEqual(list(got.index), ["", a, b])
        everything = self.total(5, 5, 10)
        self.m.weak["neck"][4, 0] = False                                             # keeps the first trade through the first spell
        self.m.weak["neck"][10, 0] = True
        self.assertAlmostEqual(got[""], self.total(5, None, 10) - everything)
        got = q.put_back((q.FULL, "Q", "neck"))
        got = got[got.segment == q.FULL].set_index("spell")
        self.assertAlmostEqual(got.change[""], self.total(11, None, 10) - everything)
        self.assertAlmostEqual(got.change[a], 0)
        self.assertAlmostEqual(got.change[b], self.total(10, None, 10) - everything)
        self.assertEqual((set(got.rule), set(got.way)), ({"Q"}, {"neck"}))

    def test_lots_in_the_account(self):
        self.m.weak["neck"][:] = False
        self.m.weak["neck"][10, 0] = True                                             # one of the two trades that are open in the second spell
        real = q.draws((q.FULL, "Q", "neck", -1, 1))
        real = real[real.segment == q.FULL]
        self.assertAlmostEqual(real.cagr.iloc[0], self.total(11, None, None) + 1)
        lots = q.draws((q.FULL, "Q", "neck", 0, 24))
        lots = lots[lots.segment == q.FULL].set_index("set").cagr - 1
        want = {round(self.total(11, None, None), 6), round(self.total(None, None, 11), 6)}
        self.assertEqual({round(x, 6) for x in lots}, want)
        some = q.draws((q.FULL, "Q", "neck", 7, 3))
        np.testing.assert_allclose(some[some.segment == q.FULL].cagr - 1, lots[[7, 8, 9]])      # the batch does not matter
        self.assertEqual((set(some.rule), set(some.way), set(some["set"])), ({"Q"}, {"neck"}, {7, 8, 9}))

    def test_sale_and_new_purchases_apart(self):
        got = q.split((q.FULL, "neck"))
        got = got[got.segment == q.FULL].set_index(["rule", "step"])
        none = sum(self.m.paths[k][-1] - 1 for k in (0, 2, 3))
        sold = self.value(0, 5) + self.m.paths[2][-1] + self.value(3, 10) - 3         # the money waits until day 15 in both sold trades
        end = 100 * .01 * (15 + 5 + 15)
        sale, reuse = got.loc[("Q", "sale")], got.loc[("Q", "reuse")]
        self.assertAlmostEqual(sale.cagr_before, 100 * none - end + 1)
        self.assertAlmostEqual(sale.cagr, 100 * sold - end + 1)
        self.assertAlmostEqual(sale.change, 100 * (sold - none))
        self.assertAlmostEqual(reuse.cagr_before, sale.cagr)
        self.assertAlmostEqual(reuse.cagr, self.total(5, None, 10) + 1)
        self.assertAlmostEqual(reuse.change, 100 * .01 * (10 + 5))                    # ten and five days earlier
        self.assertEqual((set(got.index), set(got.way)), ({(r, k) for r in q.RULES for k in ("sale", "reuse")}, {"neck"}))

    def test_every_set_has_its_own_lots_and_the_real_choice_none(self):
        seen = []

        def record(plan, mine, rng):
            seen.append(rng.random())
            return plan
        with patch.object(q, "shuffled", record):
            q.draws((q.FULL, "Q", "neck", -1, 3))
            q.draws((q.FULL, "Q", "neck", 1, 2))
        self.assertEqual(seen, [np.random.default_rng([q.SEED, n]).random() for n in (0, 1, 1, 2)])

    def test_what_happened_afterwards(self):
        with patch.object(q, "OTHERS", ()):
            e = q.aftermath(q.FULL)
        x = e[e.rule == "Q"].reset_index(drop=True)
        self.assertEqual((list(x.strong), list(x.weak)), ([1, 1], [1, 1]))
        self.assertTrue({"strong_20", "strong_60"}.isdisjoint(e))                    # not twenty sessions of prices
        self.m.close = np.vstack([self.m.close, np.full((30, 4), 200.)])
        self.m.days = pd.bdate_range("2020-01-01", periods=46)
        self.m.arrays = (np.vstack([self.o, np.full((30, 4), 200.)]),)
        self.m.sell["now"] = np.r_[self.now, np.zeros(30, bool)]
        self.m.weak["neck"] = np.vstack([self.m.weak["neck"], np.zeros((30, 4), bool)])
        with patch.object(q, "OTHERS", ()):
            x = q.aftermath(q.FULL)
        x = x[x.rule == "Q"].reset_index(drop=True)
        self.assertAlmostEqual(x.weak_20[0], 100 * (200 / self.o[5, 0] - 1))
        self.assertAlmostEqual(x.strong_20[0], 100 * (200 / self.o[5, 2] - 1))
        self.assertAlmostEqual(x.weak_20[1], 100 * (200 / self.o[10, 3] - 1))
        self.assertNotIn("strong_60", x)


class AnswerTest(unittest.TestCase):
    def test_every_spell_has_one_vote(self):
        e = pd.DataFrame(dict(rule="Q", way="neck", strong_20=[5., 1, np.nan, 3], weak_20=[1., 2, 9, 3], strong_60=[1., 1, 1, 1], weak_60=[0., np.nan, 0, 0]))
        x = q.compare(e).iloc[0]
        self.assertEqual((x.spells_20, x.better_20, x.spells_60, x.better_60), (3, 1, 3, 3))
        self.assertAlmostEqual(x.gap_20, 1)
        self.assertAlmostEqual(x.strong_20, 3)
        self.assertAlmostEqual(x.weak_20, 2)
        pd.testing.assert_series_equal(q.compare(pd.concat([e[:2], e[2:].reset_index(drop=True)])).iloc[0], x)      # two spans put together without new row numbers

    def test_everything_sold_with_the_same_orderings(self):
        rows = [dict(rule=r, way=w, setting=k, segment=s, seed=n, cagr=(5. if r == "Q" else 7.) if (w, k, s) == ("now", "main", q.FULL) and n < q.FEW else 99.)
                for r in q.RULES for w in ("now", "none") for k in ("main", "slots5") for s in ("2012-16", q.FULL) for n in (0, 50, 99, 100, 101, 102, 103)]
        self.assertEqual(q.all_sold(pd.DataFrame(rows)).to_dict(), dict(Q=5., E2=7.))

    def table(self, change=None, deeper=None):
        at = lambda d, r, w, s: next((d[k] for k in ((r, w, s), (r, w), w) if k in d), 0.)
        return pd.DataFrame([dict(rule=r, setting=k, way=w, segment=s, change_now=at(change or {}, r, w, s) if k == "main" else -99., mdd_change_now=at(deeper or {}, r, w, s) if k == "main" else -99.)
                             for r in q.RULES for k in ("main", "slots5") for w in q.WAYS for s in (*q.PERIODS, q.FULL)])

    def single(self, low=None):
        rows = [dict(rule=r, way=w, segment=q.FULL, spell=d, change=(low or {}).get((r, w), 1.) if d == "b" else 2.) for r in q.RULES for w in (q.MAIN, *q.OTHERS) for d in "abc"]
        return pd.DataFrame(rows + [dict(rule="Q", way="neck", segment=q.FULL, spell="", change=-9.), dict(rule="Q", way="neck", segment="2012-16", spell="a", change=-9.)])

    def draw(self, beaten=None):
        rows = []
        for r in q.RULES:
            for w in (q.MAIN, *q.OTHERS):
                k = (beaten or {}).get((r, w), 100)
                rows += [dict(rule=r, way=w, segment=q.FULL, set=-1, cagr=10.)] + [dict(rule=r, way=w, segment=q.FULL, set=n, cagr=9. if n < k else 10.) for n in range(100)]
        return pd.DataFrame(rows + [dict(rule="Q", way="neck", segment="2012-16", set=n, cagr=99.) for n in range(100)])

    def test_all_four_are_needed(self):
        ask = lambda change=None, deeper=None, low=None, beaten=None: q.gates(self.table(change, deeper), self.single(low), self.draw(beaten)).set_index(["rule", "way"])
        good = ask()
        self.assertTrue(good.passed.all())
        self.assertEqual(len(good), 12)
        for what, bad in dict(returns=ask({("Q", "neck", "2017-23"): -.1}), drawdown=ask(deeper={("Q", "neck", "2024-26"): -1.1}), single=ask(low={("Q", "neck"): -.1}), sharp=ask(beaten={("Q", "neck"): 95})).items():
            row = bad.loc[("Q", "neck")]
            self.assertEqual([c for c in ("returns", "drawdown", "single", "sharp") if not row[c]], [what])
            self.assertFalse(row.passed)
            self.assertTrue(bad.drop(index=("Q", "neck")).passed.all())
        self.assertTrue(ask({("Q", "neck", q.FULL): -5}, {("Q", "neck", q.FULL): -9, ("Q", "neck", "2012-16"): -1.}, beaten={("Q", "neck"): 96}).passed.all())
        row = ask(low={("Q", "neck"): -.1}, beaten={("Q", "neck"): 95}).loc[("Q", "neck")]
        self.assertEqual((row.worst_spell, row.beaten, row.real, row.drawn), ("b", 95, 10, 9))


if __name__ == "__main__":
    unittest.main()
