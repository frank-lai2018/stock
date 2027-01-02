import research  # noqa: F401
import csv
import hashlib
import unittest
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round75 as q
import research_lin_round75_audit as audit
import research_lin_round75_html as h
import research_lin_round75_seen as seen
from test_research_lin_round53 import Report

SEAL = "dcf4fc10610d60533f499ed44664b86b10a845951aeace81c44a01a0757ecd70"


class DesignTest(unittest.TestCase):
    def test_nothing_changed_after_the_results(self):
        self.assertEqual(hashlib.sha256((q.OUT / "design.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(), SEAL)

    def test_the_numbers_of_the_design(self):
        text = (q.OUT / "design.md").read_text(encoding="utf-8")
        for phrase in ("條件 18 項", "2 × ln(1＋場數) ÷ ln(1＋最多場數)", "機會不到 2.5%", "至少 50% 在名單上", "五季每季至少三分之一", "33 筆扣訊單買進加上 50 檔標題新標的", "滿 20 筆時", "名單改成 10、30、50 檔"):
            self.assertIn(phrase, text)
        self.assertEqual((len(q.WAYS["screen"]), len(q.TASTE), q.MOST, q.SURE, q.SIZE, q.SIZES), (18, 12, dict(named20=20, seen20=20, seen5=5, ever=1, seen_ever=1, slip=1), .025, 20, (10, 20, 30, 50)))


class ReadingTest(unittest.TestCase):
    names = seen.book([("3163", "波若威"), ("2330", "台積電"), ("3661", "世芯-KY"), ("2303", "聯電"), ("2327", "國巨*"), ("4908", "前鼎"), ("2408", "南亞科"), ("1303", "南亞")])
    codes = {s: n for n, s in names.items()}

    def test_lines(self):
        for line, want in (("前鼎(4908)", {"4908"}), ("前鼎", {"4908"}), ("世芯-KY", {"3661"}), ("世芯KY (3661)", {"3661"}), ("联電", {"2303"}), ("3163波若威143%", {"3163"}), ("2327 國巨", {"2327"}), ("南亞科", {"2408"}), ("6770力積電42.4", set()),
                           ("聯電今天漲停，恭喜會員", set()), ("台積電法說會", set()), ("2330", set()), ("2303台積電", {"2330"}), ("1303 南亞科 2408", {"2408"})):
            self.assertEqual(seen.on_line(line, self.names, self.codes), want, line)

    def test_one_line_per_stream_and_stock(self):
        x = q.read("seen")
        self.assertFalse(x.duplicated(["video", "stock"]).any())
        self.assertTrue((x.slides > 0).all() and 290 <= x.video.nunique() <= 296)


class CountTest(unittest.TestCase):
    def test_counts_by_hand(self):
        """Three streams on days 0, 1 and 1; then 21 more, one a day."""
        days = pd.bdate_range("2026-01-05", periods=30)
        m = SimpleNamespace(days=days, shows=[SimpleNamespace(day=days[k]) for k in (0, 1, 1, *range(2, 23))])
        on = np.zeros((24, 2), bool)
        on[[0, 2, 23], 0] = True
        c = q.counts(m, on)
        self.assertEqual(c["seen20"][:3, 0].tolist(), [1, 2, 2])                       # both streams of the second evening are over by then
        self.assertEqual(c["seen5"][[1, 3, 4, 5, 6, 22], 0].tolist(), [2, 2, 1, 1, 0, 1])
        self.assertEqual(c["seen20"][[18, 19, 20, 21, 22, 29], 0].tolist(), [2, 1, 1, 0, 1, 1])
        self.assertEqual((c["seen_ever"][:, 0].min(), c["seen_ever"][:, 1].max()), (1, 0))

    def test_scale(self):
        np.testing.assert_allclose(q.scaled("seen20", np.array([0, 20])), [0, 2])
        np.testing.assert_allclose(q.scaled("ever", np.array([0, 1])), [0, 2])
        self.assertGreater(q.scaled("named20", np.array([1]))[0], 2 / 20)

    def test_two_halves(self):
        first, second = np.array([9., 8, 7, 1, 0, -np.inf]), np.array([5., 1, 9, 8, 7, -np.inf])
        order = np.argsort(-q.both(first, second, 4), kind="stable").tolist()
        self.assertEqual(order, [0, 1, 2, 3, 4, 5])                                      # two from the first list, then the best others of the second
        self.assertEqual(np.argsort(-q.both(first, second, 2), kind="stable").tolist(), [0, 2, 3, 4, 1, 5])
        self.assertEqual(second.tolist(), [5., 1, 9, 8, 7, -np.inf])

    def test_the_screen_is_counted_like_the_check(self):
        """Ten purchases, from the saved table against the lists of the checking program."""
        x = q.read("screened", parse_dates=["day"])
        for r in x.iloc[::12].itertuples():
            before = [k for k in audit.screens() if k[0] < r.day]
            self.assertEqual((r.seen20, r.times), (sum(r.stock in k[1] for k in before[-20:]), sum(r.stock in k[1] for k in before)), (r.day, r.stock))


class GateTest(unittest.TestCase):
    def test_gates_by_hand(self):
        rows = []
        for k in range(15):
            for way, hit in (("before", k < 3), ("screen", True), ("two", k in (0, 1, 2, 5))):
                rows.append(dict(kind="slip", way=way, month=f"{2025 + (9 + k) // 12}-{(9 + k) % 12 + 1:02d}", quarter=q.QUARTERS[k // 3], in20=hit, ever=k != 5))
        v = q.verdict(pd.DataFrame(rows)).set_index(["way", "gate"])
        self.assertEqual(v.passed["screen"].tolist(), [True] * 4)
        self.assertEqual(v.passed["two"].tolist(), [False, False, False, True])           # one more than before is not enough
        self.assertAlmostEqual(v.value["two", "抓得到一半"], 400 / 15)
        self.assertEqual(v.value["two", "每一季都穩定"], 0)


class ReportTest(Report, unittest.TestCase):
    h, n, links = h, q, 16

    def test_report_numbers_match_csv(self):
        text = self.text()
        with open(q.OUT / "tests.csv", encoding="utf-8-sig", newline="") as file:
            d = list(csv.DictReader(file))
        yes = lambda r, k: r[k] == "True"
        for name, f in (("全部", lambda r: True), ("近 20 場標過", lambda r: yes(r, "named")), ("更早標過", lambda r: yes(r, "ever") and not yes(r, "named")), ("從沒標過", lambda r: not yes(r, "ever"))):
            cells = []
            for way in ("before", "screen", "two"):
                x = [yes(r, "in20") for r in d if r["kind"] == "slip" and r["way"] == way and f(r)]
                cells.append(f"{100 * sum(x) / len(x):.0f}%")
            self.assertIn(f"| {name}（{len(x)} 筆） | {' | '.join(cells)} |", text)
        with open(q.OUT / "screened.csv", encoding="utf-8-sig", newline="") as file:
            s = list(csv.DictReader(file))
        for name in h.GROUPS:
            x = [r for r in s if r["group"] == name]
            self.assertIn(f"| {name} | {len(x)} | {sum(int(r['seen20']) > 0 for r in x)} | {sum(int(r['times']) > 0 for r in x)} |", text)

    def test_nothing_passed(self):
        self.assertFalse(q.read("verdict").passed.any())
        self.assertEqual(self.text().count("，沒過 |"), 8)


if __name__ == "__main__":
    unittest.main()
