import research  # noqa: F401
import csv
import hashlib
import unittest
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round121 as q
import research_lin_round121_audit as audit
import research_lin_round121_html as h
from test_research_lin_round53 import Report

SEAL = "38a3c2252d0b9207f4a1863f3adab493cea39a83de05b115dc15c92cbac7b762"


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(), SEAL)

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for phrase in ("買進成本 0.2425%", "賣出 0.3425%", "至少 75% 變好", "每組 200 種買進順序", "年息 1%"):
            self.assertIn(phrase, text)
        self.assertEqual((round(q.FUND_BUY - 1, 6), round(1 - q.FUND_SELL, 6), q.DEPOSIT, q.r61.SHARE, q.r62.N), (.002425, .003425, 1, 75, 200))


class SleeveTest(unittest.TestCase):
    def test_follows_the_two_market_rules(self):
        above = np.array([0, 1, 0, 0, 0, 1, 1, 0], bool)
        bear = np.array([1, 0, 0, 1, 0, 0, 0, 0], bool)
        self.assertEqual(q.follows(above, bear).astype(int).tolist(), [0, 1, 1, 0, 0, 1, 1, 1])
        m = SimpleNamespace(above=above, weak=bear, bear=bear, days=range(8))
        for way in q.WAYS:
            self.assertEqual(q.held(m, way).tolist(), [bool(x) for x in audit.evenings(m, way)])

    def test_the_fund_stands_still_while_it_is_halted(self):
        days = pd.DatetimeIndex(["2025-06-09", "2025-06-10", "2025-06-11", "2025-06-12", "2025-06-13", "2025-06-16", "2025-06-17", "2025-06-18"])
        opening, close, traded = q.fund(days)
        self.assertEqual(traded.tolist(), [True, True] + [False] * 5 + [True])
        self.assertTrue((opening[2:7] == close[1]).all() and (close[2:7] == close[1]).all() and opening[7] != close[1])


class ComparisonTest(unittest.TestCase):
    def walks(self, many=40, seed=3):
        step = np.random.default_rng(seed).normal(.0008, .013, (many, 900))
        return np.column_stack([np.ones(many), np.cumprod(1 + step, axis=1)])

    def test_thinned_is_the_search_of_round_53(self):
        path = self.walks()
        deep = q.r53.falls(path) * np.linspace(.4, 1.2, len(path))
        share, thin = q.thinned(path, deep)
        old, same = q.r53.diluted(path, deep)
        np.testing.assert_allclose(share, old, atol=1e-6)
        np.testing.assert_allclose(thin[:, -1], same[:, -1], rtol=1e-6)
        kept = q.r53.falls(path) >= deep
        self.assertTrue(kept.any() and (share[kept] == 1).all())
        np.testing.assert_allclose(q.r53.falls(thin[~kept]), deep[~kept], atol=1e-6)

    def test_blend(self):
        now, etf = self.walks(5), self.walks(1, 4)[0]
        less = np.full(5, .6)
        part, mix = q.blended(now, etf, less, np.array([.6, .5, .8, 1., 1.2]))
        np.testing.assert_allclose(part, [0, 0, .5, 1, 1])
        np.testing.assert_allclose(mix[:2], now[:2])
        np.testing.assert_allclose(mix[3:], np.stack([etf, etf]))
        r = lambda v: v[1:] / v[:-1] - 1
        np.testing.assert_allclose(r(mix[2]), (r(now[2]) + r(etf)) / 2)


class ResultTest(unittest.TestCase):
    def test_accounts_that_change_nothing(self):
        s, old = q.read("sane"), q.read("same_as_before")
        self.assertEqual((len(s), int(old.runs.sum())), (12, 6000))
        self.assertLess(s[["still", "only_fund"]].max().max(), 1e-9)
        self.assertLess(old[["cagr", "mdd", "entries"]].max().max(), 1e-6)

    def test_comparisons_are_fair(self):
        d = q.read("results").set_index(["who", "n", "segment", "way"])
        self.assertEqual(len(d), 500 * 3 * 7 * 4)
        now, put = d.xs("now", level="way"), d.stock + d.fund
        for rule in q.RULES:
            even, mix, own = (d.xs(w, level="way") for w in (f"{rule}_even", f"{rule}_mix", rule))
            self.assertTrue((even.mdd >= now.mdd - .6).all())                # medians of 200 accounts, each no deeper than its twin
            self.assertLess(((mix.stock + mix.fund) - (own.stock + own.fund)).abs().max(), 3)
            self.assertTrue((own.fund > 0).all() and (own.stock + own.fund <= 100.01).all())
        self.assertTrue((now.fund == 0).all() and (put.xs("always", level="way") > 95).all())


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 14

    def saved(self, name, *keys):
        with open(q.OUT / f"{name}.csv", encoding="utf-8-sig", newline="") as file:
            return {tuple(r[k] for k in keys): r for r in csv.DictReader(file)}

    def test_report_numbers_match_csv(self):
        text, sign = self.text(), lambda v: f"{float(v):+.1f}".replace("-", "−")
        gates, levels = self.saved("gates", "rule", "who", "gate"), self.saved("levels", "who", "way", "segment")
        for who, title in h.WHO_NAME.items():
            for way, name in q.WAYS.items():
                r = levels[who, way, q.FULL]
                row = next(x for x in text.splitlines() if x.startswith(f"| {title}，{name} |"))
                self.assertIn(f" {float(r['cagr']):.1f}% ", row)
                self.assertIn(f" {sign(r['mdd'])}% ", row)
                self.assertIn(f" {float(r['ahead']):.0f}% |", row)
        for rule in q.RULES:
            for who in ("Q", "E2"):
                self.assertIn(f"{sum(v['passed'] == 'True' for k, v in gates.items() if k[:2] == (rule, who))}／7", text)


if __name__ == "__main__":
    unittest.main()
