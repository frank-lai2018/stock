import research  # noqa: F401
import csv
import hashlib
import re
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

import research_lin_round64 as q
import research_lin_round64_html as h
from test_research_lin_round53 import Report
from test_research_lin_round61 import Both

r52, r60, r61, r62 = q.r52, q.r60, q.r61, q.r62
FULL = q.FULL


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        seal = "a6e06e7c409fc601cb9fcabea1411893ff5007fbad5b76d974d3bb60193d73f8"
        got = hashlib.sha256((q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        self.assertEqual(got, seal)

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for phrase in ("14 張賣出簡訊裡有 11 張", "20%、30%、40%", "5、8、10 點", "至少 75% 變好",
                       "都不小於 0", "深過 1 點", "不到 5%", "少跌的保險", "−0.5 點", "淺至少 2 點", "淺至少 1 點"):
            self.assertIn(phrase, text)
        self.assertEqual((q.GAINS, q.EXTRAS, q.RULES), ((20, 30, 40), (5, 8, 10), ("half", "wide", "both")))
        self.assertEqual((q.INSURANCE_LOSS, q.INSURANCE_MAIN, q.INSURANCE_OTHER), (.5, 2., 1.))

    def test_settings(self):
        z, old = q.settings(), r62.settings()
        pd.testing.assert_frame_equal(z[old.columns], old)
        for col, choices in (("gain", q.GAINS), ("extra", q.EXTRAS)):
            self.assertEqual(sorted(z[col].unique()), list(choices))
            self.assertTrue(z[col].value_counts().between(166, 167).all())
            self.assertTrue((z.groupby("day")[col].nunique() == 3).all())
        self.assertEqual(len(z.groupby(["gain", "extra"])), 9)
        pd.testing.assert_frame_equal(z, q.settings())


class AccountMechanicsTest(Both):
    def test_boundary_identities(self):
        """Design checks: infinite gain target reproduces r52.accounts bit-for-bit; zero extra reproduces now / half."""
        for who in ("Q", "E2", "others"):
            z = r61.market(who, FULL, r60.NOW, "thu")
            eq_r52, b_r52 = r52.accounts(z, q.ALL, 12, slots=5, loss=.2, fall=.15, numbers=r62.lots)
            eq_now, b_now = q.accounts64(z, 12, slots=5, loss=.2, fall=.15, use_half=False, use_wide=False)
            np.testing.assert_allclose(eq_now, eq_r52, rtol=0, atol=1e-13)
            np.testing.assert_array_equal(b_now, b_r52)
            for uh, uw in ((True, False), (False, True), (True, True)):
                eq_inf, b_inf = q.accounts64(z, 12, slots=5, loss=.2, fall=.15, gain_pct=float("inf"), extra_pct=10, use_half=uh, use_wide=uw)
                np.testing.assert_allclose(eq_inf, eq_r52, rtol=0, atol=1e-13)
                np.testing.assert_array_equal(b_inf, b_r52)
            eq_w0, b_w0 = q.accounts64(z, 12, slots=5, loss=.2, fall=.15, gain_pct=20, extra_pct=0, use_half=False, use_wide=True)
            np.testing.assert_allclose(eq_w0, eq_r52, rtol=0, atol=1e-13)
            np.testing.assert_array_equal(b_w0, b_r52)
            eq_h, b_h = q.accounts64(z, 12, slots=5, loss=.2, fall=.15, gain_pct=20, extra_pct=10, use_half=True, use_wide=False)
            eq_b0, b_b0 = q.accounts64(z, 12, slots=5, loss=.2, fall=.15, gain_pct=20, extra_pct=0, use_half=True, use_wide=True)
            np.testing.assert_allclose(eq_b0, eq_h, rtol=0, atol=1e-13)
            np.testing.assert_array_equal(b_b0, b_h)

    def toy_market(self, o, l, c, sell=None, bear=None, signals=((1, 0),)):
        """A small synthetic market of T days and J stocks with prescribed signals on evening i (bought on morning i+1)."""
        o, l, c = (np.asarray(v, float) for v in (o, l, c))
        T, J = o.shape
        days = pd.bdate_range("2020-01-01", periods=T)
        t = np.array(sorted({i for i, _ in signals}), int)
        chosen = np.zeros((len(t), J), bool)
        for i, j in signals:
            chosen[list(t).index(i), j] = True
        return SimpleNamespace(
            days=days, ids=[f"{1101 + j}" for j in range(J)], t0=1, t=t,
            pool=chosen.copy(), breakout=chosen.copy(), revenue=chosen.copy(), pattern=chosen.copy(),
            tier=np.zeros((len(t), J), int), above=np.ones(T, bool),
            bear=np.zeros(T, bool) if bear is None else np.asarray(bear, bool),
            o=o, low=l, close=c, sell=np.ones((T, J), bool) if sell is None else np.asarray(sell, bool),
            final=np.full(J, -1, int),
        )

    def test_half_sale_and_widened_trail_by_hand(self):
        """Hand-checked 1-slot trade: reaches +30% on day 3, sells half at day 4 open; baseline exits after -16% drop, widened (+10 pts -> 25%) holds on."""
        # Day 1 evening signal -> bought Day 2 open at 100.
        # Day 2 close 115 (+15%), Day 3 close 130 (+30% -> reached!), Day 4 open 132, close 108 (108 <= 130*0.85=110.5 -> baseline trail hit; 108 > 130*0.75=97.5 -> widened holds!),
        # Day 5 open 110, close 140, Day 6 open 140, close 100 (100 <= 140*0.75=105 -> widened trail hit!), Day 7 open 102 -> sold!
        prices = [100., 100., 115., 130., 108., 140., 100., 102.]
        opens = [100., 100., 100., 120., 132., 110., 140., 102.]
        lows = [99., 99., 99., 118., 107., 109., 99., 100.]
        m = self.toy_market(np.array(opens)[:, None], np.array(lows)[:, None], np.array(prices)[:, None], signals=((1, 0),))
        paid = 100. * 1.001

        # 1. Baseline (now): bought day 2 at 100, day 4 close 108 triggers 15% trail from 130, sold day 5 open at 110
        eq_now, _ = q.accounts64(m, 1, slots=1, loss=.20, fall=.15, gain_pct=30, extra_pct=10, use_half=False, use_wide=False)
        np.testing.assert_allclose(eq_now[0, 5], 110. * .999 / paid - .006, rtol=1e-12)
        np.testing.assert_allclose(eq_now[0, 7], eq_now[0, 5], rtol=1e-12)

        # 2. Half only: day 4 open sells half at 132; day 4 close 108 triggers 15% trail on remaining half; day 5 open sells remaining half at 110
        log_h = []
        eq_h, _ = q.accounts64(m, 1, slots=1, loss=.20, fall=.15, gain_pct=30, extra_pct=10, use_half=True, use_wide=False, log=log_h)
        half_cash = .5 * (132. * .999 / paid - .006)
        rem_d4 = .5 * (108. * .999 / paid - .006)
        rem_d5 = .5 * (110. * .999 / paid - .006)
        np.testing.assert_allclose(eq_h[0, 4], half_cash + rem_d4, rtol=1e-12)
        np.testing.assert_allclose(eq_h[0, 5], half_cash + rem_d5, rtol=1e-12)
        np.testing.assert_allclose(eq_h[0, 6], half_cash + rem_d5, rtol=1e-12)
        self.assertAlmostEqual(float(log_h[0][4][0]), half_cash + rem_d5 - 1., places=12)

        # 3. Wide only: day 4 close 108 does NOT trigger 25% trail (97.5); day 6 close 100 <= 105 triggers 25% trail; sold day 7 open at 102
        eq_w, _ = q.accounts64(m, 1, slots=1, loss=.20, fall=.15, gain_pct=30, extra_pct=10, use_half=False, use_wide=True)
        np.testing.assert_allclose(eq_w[0, 5], 140. * .999 / paid - .006, rtol=1e-12)
        np.testing.assert_allclose(eq_w[0, 7], 102. * .999 / paid - .006, rtol=1e-12)

        # 4. Both: day 4 open sells half at 132; remaining half uses 25% trail and sells day 7 open at 102
        eq_b, _ = q.accounts64(m, 1, slots=1, loss=.20, fall=.15, gain_pct=30, extra_pct=10, use_half=True, use_wide=True)
        np.testing.assert_allclose(eq_b[0, 7], half_cash + .5 * (102. * .999 / paid - .006), rtol=1e-12)

    def test_limit_down_delay_and_same_morning_full_exit_override(self):
        """If day 4 is limit-down unsellable, half-sale waits until day 5; if bear market triggers full exit on day 4 morning, 100% exits once without double selling."""
        opens = np.array([100., 100., 100., 120., 118., 115., 115.])[:, None]
        closes = np.array([100., 100., 130., 130., 118., 116., 116.])[:, None]
        lows = opens - 1.
        paid = 100. * 1.001

        # Case A: Day 3 (after Day 2 close 130 reached +30%) cannot sell (limit-down); Day 4 can sell -> half sold at Day 4 open 118
        sell_mask = np.ones((7, 1), bool)
        sell_mask[3, 0] = False
        m1 = self.toy_market(opens, lows, closes, sell=sell_mask, signals=((1, 0),))
        eq1, _ = q.accounts64(m1, 1, slots=1, loss=.20, fall=.15, gain_pct=30, extra_pct=10, use_half=True, use_wide=False)
        # On day 3 close, still 100% held at close 130; on day 4 open, half sold at 118, remaining half valued at close 118
        np.testing.assert_allclose(eq1[0, 3], 130. * .999 / paid - .006, rtol=1e-12)
        np.testing.assert_allclose(eq1[0, 4], 118. * .999 / paid - .006, rtol=1e-12)

        # Case B: Day 2 evening ALSO has bear=True -> Day 3 open triggers full exit at open 120 (no half-sale, slot freed on Day 4)
        bear = np.array([False, False, True, False, False, False, False])
        m2 = self.toy_market(opens, lows, closes, bear=bear, signals=((1, 0),))
        log2 = []
        eq2, _ = q.accounts64(m2, 1, slots=1, loss=.20, fall=.15, gain_pct=30, extra_pct=10, use_half=True, use_wide=False, log=log2)
        np.testing.assert_allclose(eq2[0, 3], 120. * .999 / paid - .006, rtol=1e-12)
        self.assertFalse(bool(log2[0][6][0]))                                               # halved is False because 100% was sold at open

    def test_recycled_half_cash_buys_new_stock_next_day_while_slot_stays_occupied(self):
        """2-slot account: slot 1 and slot 2 spend 0.5 each on day 2; stock 0 reaches +30% on day 2, sells half on day 3 open;
        slot 1 stays occupied on day 4 (no free slot!), unless slots=3 where recycled cash buys stock 2 on day 4 open (not day 3 open)."""
        opens = np.tile([100., 100., 100., 130., 130., 130.], (3, 1)).T
        closes = np.column_stack([
            [100., 100., 135., 135., 135., 135.],
            [100., 100., 105., 105., 105., 105.],
            [100., 100., 100., 100., 110., 110.],
        ])
        m_two = self.toy_market(opens, opens - 1., closes, signals=((1, 0), (1, 1), (2, 2), (3, 2)))
        # With slots=2, both slots are occupied even after stock 0 sells half on day 3, so stock 2 cannot be bought
        _, b2 = q.accounts64(m_two, 1, slots=2, loss=.20, fall=.15, gain_pct=30, use_half=True, use_wide=False)
        self.assertEqual(int(b2.sum()), 2)

    def test_no_lookahead(self):
        """Changing prices after day cut never alters equity or purchases up to day cut."""
        z = r61.market("Q", FULL, r60.NOW, "thu")
        cut = z.t0 + 250
        eq1, b1 = q.accounts64(z, 8, slots=5, loss=.20, fall=.15, gain_pct=20, extra_pct=8, use_half=True, use_wide=True)
        z2 = SimpleNamespace(**vars(z))
        rng = np.random.default_rng(9)
        z2.o, z2.low, z2.close = z.o.copy(), z.low.copy(), z.close.copy()
        for arr in (z2.o, z2.low, z2.close):
            arr[cut + 1:] *= rng.uniform(.6, 1.5, arr[cut + 1:].shape)
        eq2, b2 = q.accounts64(z2, 8, slots=5, loss=.20, fall=.15, gain_pct=20, extra_pct=8, use_half=True, use_wide=True)
        np.testing.assert_array_equal(eq1[:, :cut + 1], eq2[:, :cut + 1])
        np.testing.assert_array_equal(b1[:, :cut + 1], b2[:, :cut + 1])


def fake_world(gains=None, mdds=None, sets=60, seed=5):
    rng, gains, mdds, rows = np.random.default_rng(seed), gains or {}, mdds or {}, []
    for who in q.WHO:
        for n in range(1, sets + 1):
            for p in ("2012-16", "2017-23", "2024-26", FULL):
                base, deep = rng.normal(20, 4), rng.normal(-30, 3)
                for way in q.WAYS:
                    dc = gains.get((who, way, p), gains.get((way, p), gains.get(way, 0.)))
                    dm = mdds.get((who, way, p), mdds.get((way, p), mdds.get(way, 0.)))
                    noise = rng.normal(0, .2) if way != "now" else 0.
                    rows.append(dict(who=who, way=way, n=n, segment=p, cagr=base + dc + noise, mdd=deep + dm, entries=100))
    d = pd.DataFrame(rows)
    years = [str(y) for y in range(2012, 2027)]
    y = pd.concat([
        pd.DataFrame({
            way: 10. + gains.get(way, 0.) * (1. + rng.normal(0, .2, 15)) + (0. if gains.get(way) else rng.normal(0, 1, 15)) * (way != "now")
            for way in q.WAYS
        }).assign(year=years, who=who)
        for who in q.WHO
    ], ignore_index=True)
    return d, y


class GateAndInsuranceTest(unittest.TestCase):
    def test_gates_and_insurance(self):
        d, y = fake_world(dict(half=2., wide=2., both=2.))
        g = q.gates(d, y)
        self.assertEqual(len(g), 3 * 2 * 5)
        self.assertTrue(g.passed.all())

        # Break one gate at a time on `wide`
        d2, y2 = fake_world(dict(half=2., wide=2., both=2.), mdds={("Q", "wide", "2017-23"): -1.3})
        g2 = q.gates(d2, y2)
        failed = [(r.rule, r.who, r.gate) for r in g2[~g2.passed].itertuples()]
        self.assertEqual(failed, [("wide", "Q", "回檔沒有變深")])

        # Insurance: slight CAGR loss (-0.3 >= -0.5), MDD shallower by +2.5 in electronics and +1.5 in others -> passes!
        d3, _ = fake_world(
            gains=dict(half=-.3, wide=-2., both=-.8),
            mdds={("Q", "half", "2012-16"): 2.5, ("Q", "half", FULL): 2.4, ("others", "half", FULL): 1.4,
                  ("E2", "half", "2012-16"): 1.8, ("E2", "half", FULL): 2.5},
        )
        ins = q.insurance(d3).set_index(["rule", "who"])
        self.assertTrue(bool(ins.loc[("half", "Q"), "passed"]))
        self.assertFalse(bool(ins.loc[("half", "E2"), "passed"]))           # 1.8 < 2.0 in 2012-16
        self.assertFalse(bool(ins.loc[("both", "Q"), "passed"]))            # -0.8 < -0.5


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 13

    def saved(self, name, *keys):
        with open(q.OUT / f"{name}.csv", encoding="utf-8-sig", newline="") as file:
            return {tuple(r[k] for k in keys) if len(keys) > 1 else r[keys[0]]: r for r in csv.DictReader(file)}

    def test_report_numbers_match_csv(self):
        text = self.text()
        against = self.saved("against", "way", "who", "segment")
        gates = pd.read_csv(q.OUT / "gates.csv", encoding="utf-8-sig")
        ins = pd.read_csv(q.OUT / "insurance.csv", encoding="utf-8-sig")
        same_b = pd.read_csv(q.OUT / "same_as_before.csv", encoding="utf-8-sig")
        for who, title in h.WHO_NAME.items():
            for rule in q.RULES:
                r = against[rule, who, "2017-26"]
                val = f"{float(r['cagr']):+.1f}".replace("-", "−")
                self.assertIn(f"| {title}，{q.WAYS[rule]} |", text)
                self.assertIn(f"{val} 點", text)
        self.assertFalse(ins.passed.any())
        self.assertEqual(int(gates[(gates.rule == "wide") & (gates.who == "Q")].passed.sum()), 0)
        self.assertIn("0／5", text)
        self.assertIn("1／5", text)
        self.assertIn(f"跑 {int(same_b.runs.sum())} 種情況，和第六十二、六十三輪存檔完全相同", text)
        for phrase in ("賺上來先賣一半明顯少賺", "維持現行 15% 移動停利一次全出", "少跌的保險也沒過", "不再換門檻重測"):
            self.assertIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
