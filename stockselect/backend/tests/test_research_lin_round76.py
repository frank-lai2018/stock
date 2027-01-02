import research  # noqa: F401
import csv
import hashlib
import unittest

import numpy as np
import pandas as pd

import research_lin_round76 as q
import research_lin_round76_audit as audit
import research_lin_round76_html as h
from test_research_lin_round53 import Report

SEAL = "6569bdb7f98764585c1c0651a82af59bb47937f87f47c56f86137d01251d00b0"
nan = np.nan


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(), SEAL)

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for phrase in ("前一晚的 16 項條件加上這 3 項", "前一晚名單列 50 檔，早上照開盤漲跌排，取最高的 20 檔", "機會不到 2.5%", "至少 50% 在名單上", "五季每季至少三分之一", "從沒標過的 33 筆扣訊單買進，至少三分之一", "前後 60 個交易日內隨機挑一天", "名單 5、10、30、50 檔"):
            self.assertIn(phrase, text)
        self.assertEqual((len(q.EVENING), len(q.KEYS), q.SURE, q.SIZE, q.LONG, q.AROUND, q.EARLY), (16, 19, .025, 20, 50, 60, "09:15"))

    def test_no_condition_hides_another(self):
        """The first run had two conditions of the same name; the weights of one were lost."""
        self.assertEqual(len(set(q.KEYS)), len(q.KEYS))
        self.assertTrue(set(q.KEYS) <= set(q.read("weights").columns))


class OpeningTest(unittest.TestCase):
    last = np.array([[100., 100, 100, 100, 50]])
    high = np.array([[102., 105, 101, nan, 60]])
    opened = np.array([[103., 104, nan, 90, 55]])

    def test_by_hand(self):
        v, pool = q.openings(self.last, self.high, self.opened, np.array([[True, True, True, True, False]]), np.array(["甲", "甲", "甲", "乙", "甲"]))
        np.testing.assert_allclose(v["open_gap"][0], [.03, .04, nan, -.1, .1])
        np.testing.assert_allclose(v["open_above"][0], [1, 0, nan, nan, 0])
        np.testing.assert_allclose(v["open_peers"][0], [.04, .03, .035, nan, .035])                 # without itself, without what did not open or is no candidate
        self.assertEqual(pool[0].tolist(), [True, True, False, True, False])

    def test_the_row_of_the_evening_holds_the_next_opening(self):
        self.assertEqual(q.after(np.array([[1.], [2.], [3.]]))[:2, 0].tolist(), [2, 3])
        self.assertTrue(np.isnan(q.after(np.ones((2, 1)))[-1, 0]))

    def test_fifty_in_the_order_of_their_opening(self):
        evening, gap = -np.arange(60.), np.zeros(60)
        gap[[3, 49, 50, 7]] = .05, .09, .2, nan
        s = q.simple(evening, gap)
        self.assertEqual(np.argsort(-s, kind="stable")[:3].tolist(), [49, 3, 0])                    # the 51st of the evening opens highest and stays out
        self.assertEqual(np.isfinite(s).sum(), 49)

    def test_titles_teach_nothing_about_openings(self):
        m = q.world()
        e = q.lessons(m, m.pool, pd.Period("2025-10", "M"))
        s = q.lesson(m, e, m.y, m.pool)
        title = np.repeat((e.kind == "title").to_numpy(), s.size)
        self.assertTrue(title.any() and not s.x[title][:, len(q.EVENING):].any() and s.x[~title][:, len(q.EVENING):].any())
        self.assertTrue(s.x[title][:, :len(q.EVENING)].any())

    def test_some_purchases_against_the_check(self):
        o = q.read("opened", parse_dates=["day"]).set_index(["day", "stock"])
        w = audit.a74.raw()
        for r in audit.a74.bought()[::15]:
            j = w["at"][r["stock"]]
            self.assertAlmostEqual(o.gap[r["day"], r["stock"]], 100 * (w["adj_open"][r["t"] + 1, j] / w["last"][r["t"], j] - 1), places=5)
            self.assertAlmostEqual(o.day_gain[r["day"], r["stock"]], 100 * (w["last"][r["t"] + 1, j] / w["last"][r["t"], j] - 1), places=5)


class GateTest(unittest.TestCase):
    def test_gates_by_hand(self):
        rows = []
        for k in range(15):
            for way, hit in (("evening", k < 3), ("learned", True), ("simple", k in (0, 1, 2, 5))):
                rows.append(dict(way=way, month=f"{2025 + (9 + k) // 12}-{(9 + k) % 12 + 1:02d}", quarter=q.QUARTERS[k // 3], position=20. if hit else 21., group=q.GROUPS[2 if k == 5 else 0]))
        v = q.verdict(pd.DataFrame(rows)).set_index(["way", "gate"])
        self.assertEqual((v.passed["learned"].tolist(), v.passed["simple"].tolist()), ([True] * 4, [False, False, False, True]))
        self.assertAlmostEqual(v.value["simple", "比前一晚的名單好"], 100 / 15)


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 13

    def test_report_numbers_match_csv(self):
        text = self.text()
        with open(q.OUT / "tests.csv", encoding="utf-8-sig", newline="") as file:
            d = list(csv.DictReader(file))
        with open(q.OUT / "opened.csv", encoding="utf-8-sig", newline="") as file:
            o = list(csv.DictReader(file))
        for name in ("全部", *q.GROUPS):
            cells = []
            for way in ("evening", "learned", "simple"):
                x = [float(r["position"]) <= 20 for r in d if r["way"] == way and name in ("全部", r["group"])]
                cells.append(f"{100 * sum(x) / len(x):.0f}%")
            self.assertIn(f"| {name}（{len(x)} 筆） | {' | '.join(cells)} |", text)
            g = sorted(float(r["gap"]) for r in o if name in ("全部", r["group"]))
            middle = (g[len(g) // 2] + g[(len(g) - 1) // 2]) / 2
            row = next(x for x in text.splitlines() if x.startswith(f"| {name} |"))
            self.assertTrue(row.startswith(f"| {name} | {len(g)} | {middle:+.1f}% |") and f"| {100 * sum(x < 0 for x in g) / len(g):.0f}% | {100 * sum(x >= 3 for x in g) / len(g):.0f}% |" in row, row)

    def test_nothing_passed(self):
        self.assertFalse(q.read("verdict").passed.any())
        self.assertEqual(self.text().count("，沒過 |"), 8)

    def test_gains_without_a_sign_for_nothing(self):
        self.assertEqual([h.plain(x) for x in (-.03, .04, -.06, 1.26)], ["0.0%", "0.0%", "−0.1%", "+1.3%"])


if __name__ == "__main__":
    unittest.main()
