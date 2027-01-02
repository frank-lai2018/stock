import research  # noqa: F401
import csv
import hashlib
import itertools
import unittest
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round74 as q
import research_lin_round74_audit as audit
import research_lin_round74_html as h
from test_research_lin_round53 import Report

SEAL = "7ba8c34ae8263f97788df81ab9d67c4b6e6d80188d1afb6805395850ed9b6ed5"


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(), SEAL)

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for phrase in ("取最高的 20 檔", "懲罰值也只在學的資料裡選（0.3、1、3、10、30）", "隨機翻正負 10,000 次", "機會不到 5%", "至少 50% 在前 20 名", "五季每季至少三分之一", "3 個交易日內，第一次漲 9% 以上", "前 5 個交易日內已經有扣訊單的不重複算", "前 20 場都沒標過", "名單改成 10、30、50 檔"):
            self.assertIn(phrase, text)
        self.assertEqual((q.SIZE, q.RIDGES, q.DRAWS, q.HOT, q.BEFORE, q.RECENT, q.SIZES, len(q.QUARTERS)), (20, (.3, 1., 3., 10., 30.), 10000, .09, 5, 20, (10, 20, 30, 50), 5))
        self.assertEqual((len(q.OLD), len(q.CHIPS), len(q.POCKET), len(q.PEERS), len(set(q.NEW))), (11, 8, 3, 2, 24))


class LearnTest(unittest.TestCase):
    def made(self, w, events=400, size=12, seed=1):
        """Evenings of `size` stocks; his stock is drawn with chances given by w and put first."""
        rng, blocks = np.random.default_rng(seed), []
        for _ in range(events):
            x = rng.uniform(-1, 1, (size, len(w)))
            p = np.exp(x @ w)
            j = rng.choice(size, p=p / p.sum())
            blocks.append(np.r_[x[[j]], np.delete(x, j, axis=0)])
        return SimpleNamespace(x=np.concatenate(blocks), start=np.arange(events) * size, size=np.full(events, size), month=np.repeat(["2026-01", "2026-02", "2026-03", "2026-04"], events // 4), n=events)

    def test_a_planted_taste_is_found(self):
        s = self.made(np.array([2., -1., 0.]))
        np.testing.assert_allclose(q.fit(s.x, s, .3), [2., -1., 0.], atol=.35)

    def test_the_slope_is_zero_and_no_other_weights_do_better(self):
        s, ridge = self.made(np.array([1., 0., -2.]), events=60), 3.
        w = q.fit(s.x, s, ridge)
        worth = lambda v: sum(s.x[i] @ v - np.log(np.exp(s.x[i:i + 12] @ v).sum()) for i in s.start) - ridge * (v @ v) / 2
        for k, step in itertools.product(range(3), (-1e-3, 1e-3)):
            self.assertGreater(worth(w), worth(w + step * np.eye(3)[k]))

    def test_far_away_starts_settle_in_the_same_place(self):
        s = self.made(np.array([2., -1., 0.]), events=80)
        np.testing.assert_allclose(q.fit(s.x, s, 1., np.array([40., 40., -40.])), q.fit(s.x, s, 1.), atol=1e-6)

    def test_left_out_events_do_not_count(self):
        s = self.made(np.array([2., -1.]), events=80)
        on = s.month != "2026-04"
        other = SimpleNamespace(x=s.x.copy(), start=s.start, size=s.size, month=s.month, n=s.n)
        other.x[np.repeat(~on, s.size)] *= -1
        np.testing.assert_allclose(q.fit(s.x, s, 1., on=on), q.fit(other.x, other, 1., on=on), atol=1e-8)

    def test_noise_gets_the_strongest_penalty(self):
        self.assertEqual(q.tuned(*(lambda s: (s.x, s))(self.made(np.zeros(6), events=80))), 30.)

    def test_chances_add_up_to_one(self):
        s = self.made(np.array([2., -1.]), events=8)
        np.testing.assert_allclose(np.add.reduceat(q.chances(s.x, s, np.array([5., 3.])), s.start), 1)


class ListTest(unittest.TestCase):
    def test_places(self):
        s = np.array([[3., 1., 2., 2., -np.inf]])
        self.assertEqual([q.position(s, 0, j) for j in range(5)], [1, 4, 2.5, 2.5, 9999])

    def test_ranks(self):
        pool = np.array([[True, True, True, True, False]])
        x = q.standings(dict(a=np.array([[10., 30., 20., np.nan, 99.]]), b=np.array([[1., 0., 0., 1., 5.]])), pool)
        np.testing.assert_allclose(x[0, :, 0], [-1, 1, 0, 0, 0])
        np.testing.assert_allclose(x[0, :4, 1], [2 / 3, -2 / 3, -2 / 3, 2 / 3])

    def test_chance(self):
        rng = lambda: np.random.default_rng(1)
        self.assertAlmostEqual(q.by_chance([1, 1, 1, 1], rng()), 1 / 16, delta=.01)              # only one pattern of sixteen reaches four
        self.assertAlmostEqual(q.by_chance([3, 0, 0], rng()), .5, delta=.02)
        self.assertGreater(q.by_chance([1, -1], rng()), .7)

    def test_gates_by_hand(self):
        def table(new, old, title):
            rows = [dict(kind="slip", way=w, month=f"{2025 + (9 + k) // 12}-{(9 + k) % 12 + 1:02d}", quarter=q.QUARTERS[k // 3], position=1. if k in hit else 99.) for w, hit in (("new", new), ("old", old)) for k in range(15)]
            return pd.DataFrame(rows + [dict(kind="title", way="new", month="2026-01", quarter="2026Q1", position=p) for p in title])
        v = q.verdict(table(set(range(15)), set(), (1, 50, 60)))
        self.assertEqual((v.value.round(6).tolist(), v.passed.tolist()), ([100, 100, 100, round(100 / 3, 6)], [True] * 4))
        v = q.verdict(table({0, 3, 6, 9}, {0, 3, 6}, (21, 50, 60)))                                 # nothing in the last quarter, one more than the old way
        self.assertEqual((v.value.round(6).tolist(), v.passed.tolist()), ([round(100 / 15, 6), round(400 / 15, 6), 0, 0], [False] * 4))


class HisStocksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = audit.raw()
        cls.e = pd.DataFrame(audit.happened())
        cls.saved = q.read("events", parse_dates=["day", "known"])

    def test_the_same_purchases_and_titles_as_the_check(self):
        key = lambda d: sorted(zip(d.kind, d.stock, d.day, d.known))
        self.assertEqual(key(self.saved), key(self.e))
        self.assertEqual(self.saved.kind.value_counts()["slip"], 120)

    def test_only_the_evening_before_is_used(self):
        self.assertTrue((self.saved.known >= self.saved.day).all())
        for r in self.e.itertuples():
            self.assertLess(self.w["days"][r.t], r.day)

    def test_named_before(self):
        """Named in the last twenty streams, or ever, counted from the titles for every event."""
        want = {(r.kind, r.stock, r.day): (r.named, r.ever) for r in self.saved.itertuples()}
        for r in self.e.itertuples():
            aired = [s for d, s in self.w["shows"] if d <= self.w["days"][r.t]]
            self.assertEqual(want[r.kind, r.stock, r.day], (any(r.stock in s for s in aired[-20:]), any(r.stock in s for s in aired)), (r.stock, r.day))

    def test_lessons_come_from_the_past(self):
        for r in q.read("weights").itertuples():
            past = self.saved[self.saved.ready & (self.saved.known < pd.Timestamp(r.month + "-01"))]
            self.assertEqual(getattr(r, "events"), len(past), (r.way, r.month))
        self.assertEqual(q.read("weights").groupby("way").size().tolist(), [15] * len(q.WAYS))

    def test_three_purchases_by_hand(self):
        """Whether the stock had risen 9% on a day until it was in a title, from the raw closing prices."""
        o = q.read("order", parse_dates=["day"])
        some = o[o.title_wait.notna()].iloc[[0, len(o) // 2, -1]]
        for r in some.itertuples():
            j, t = self.w["at"][r.stock], self.w["days"].get_loc(r.day)
            c = self.w["last"][t - 1:t + int(r.title_wait) + 1, j]
            self.assertEqual(float((c[1:] / c[:-1] - 1 >= .09).any()), r.rose)
            self.assertAlmostEqual(100 * (c[-1] / c[0] - 1), r.gain, places=5)


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 18

    def saved(self, name, *keys):
        with open(q.OUT / f"{name}.csv", encoding="utf-8-sig", newline="") as file:
            return {tuple(r[k] for k in keys) if len(keys) > 1 else r[keys[0]]: r for r in csv.DictReader(file)}

    def test_report_numbers_match_csv(self):
        text, d = self.text(), list(csv.DictReader(open(q.OUT / "tests.csv", encoding="utf-8-sig", newline="")))
        yes = lambda r, k: r[k] == "True"
        parts = {"全部": lambda r: True, "近 20 場標過的": lambda r: yes(r, "named"), "更早以前標過的": lambda r: yes(r, "ever") and not yes(r, "named"), "從沒標過的": lambda r: not yes(r, "ever")}
        for kind, name, f in [*(("slip", k, v) for k, v in parts.items()), ("title", "標題新標的", lambda r: True)]:
            cells = []
            for way in ("amount", "old", "pocket", "new"):
                x = [float(r["position"]) <= 20 for r in d if r["kind"] == kind and r["way"] == way and f(r)]
                cells.append(f"{100 * sum(x) / len(x):.0f}%")
            self.assertIn(f"| {name}（{len(x)} {'筆' if kind == 'slip' else '檔'}） | {' | '.join(cells)} |", text)
        w = self.saved("followed", "quarter")
        for k in ("全部", *q.QUARTERS):
            self.assertIn(f"| {k} | " + " | ".join(f"{float(w[k][c]):+.1f}%".replace("-", "−") for c in ("new", "every", "etf")) + " |", text)
        for r in self.saved("tonight", "stock").values():
            self.assertIn(f"| {r['place']}. {r['name']} {r['stock']} | {r['industry']} |", text)

    def test_judgements(self):
        v = self.saved("verdict", "gate")
        self.assertEqual([r["passed"] for r in v.values()], ["True", "False", "False", "False"])
        for k, r in v.items():
            row = next(x for x in self.text().splitlines() if x.startswith(f"| {h.GATES[k]} |"))
            self.assertTrue(row.endswith("| 過 |" if r["passed"] == "True" else "| 沒過 |"))


if __name__ == "__main__":
    unittest.main()
