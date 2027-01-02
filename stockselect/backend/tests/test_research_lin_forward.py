import research  # noqa: F401
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

import research_lin_forward as fw
import research_lin_growth as g


def bars(c, h=None, l=None, start="2026-01-05"):
    """單一或多檔寬表（o=前一日收盤），成交額足以通過流動性門檻。"""
    c = np.atleast_2d(np.asarray(c, float).T).T if np.ndim(c) == 1 else np.asarray(c, float)
    ids = [f"S{j}" for j in range(c.shape[1])]
    dates = pd.bdate_range(start, periods=len(c))
    o = np.vstack([c[:1], c[:-1]])
    h = c * 1.01 if h is None else h
    l = c * 0.99 if l is None else l
    parts = {k: pd.DataFrame(v, index=dates, columns=ids) for k, v in
             (("o", np.maximum(np.minimum(o, h), l)), ("h", h), ("l", l), ("c", c))}
    parts["amt"] = pd.DataFrame(3e7, index=dates, columns=ids)
    parts["vol"] = pd.DataFrame(1000.0, index=dates, columns=ids)
    return pd.concat(parts, axis=1)


class TestForwardOutcome(unittest.TestCase):
    def test_matches_backtest_simulator_when_window_complete(self):
        rng = np.random.default_rng(2330)
        c = 100 * np.exp(np.cumsum(rng.normal(0, 0.035, (160, 4)), axis=0))
        c[70, 2] = c[69, 2] * 0.9          # 第三檔第 70 日一字跌停鎖死，驗證延後停損
        h, l = c * 1.012, c * 0.988
        h[70, 2] = l[70, 2] = c[70, 2]
        b = bars(c, h, l)
        arrays = g.market_arrays(b)
        close = b.c.to_numpy()
        reasons = set()
        for j in range(c.shape[1]):
            for i in range(0, 160 - 62):
                ref = g.simulate(arrays, i, j, fw.RULE, len(c))
                got = fw.forward_outcome(arrays, close, i, j)
                if ref[0] == "skip":
                    self.assertEqual(got["status"], "untradable")
                    continue
                self.assertEqual(got["status"], "closed")
                self.assertEqual((got["reason"], got["exit_i"]), ref[:2])
                self.assertAlmostEqual(got["net"], ref[2], places=10)
                reasons.add(ref[0])
        self.assertTrue({"stop", "target", "time"} <= reasons, reasons)

    def test_pending_and_open_positions_are_not_censored(self):
        c = np.full(30, 100.0)
        b = bars(c)
        arrays, close = g.market_arrays(b), b.c.to_numpy()
        self.assertEqual(fw.forward_outcome(arrays, close, 29, 0), {"status": "pending"})
        got = fw.forward_outcome(arrays, close, 9, 0)
        self.assertEqual(got["status"], "open")
        self.assertEqual(got["held"], 20)
        self.assertAlmostEqual(got["mark"], 100 * (100 * .999 / (100 * 1.001) - 1 - .006))
        # 回測模擬器在持有期未滿時一律設限，前瞻對帳不行
        self.assertEqual(g.simulate(arrays, 9, 0, fw.RULE, len(c))[0], "censored")

    def test_e2_trail15_and_dual_ma60_bear_exit_work_without_lookahead(self):
        # 訊號日 i=0 -> entry_i=1 (open=100)。先漲至 180 (+80%)，第 4 日收 150 (回落 16.7% >= 15%) -> 第 5 日開盤出場。
        c = np.array([100.0, 110.0, 145.0, 180.0, 150.0, 148.0, 140.0])
        b = bars(c)
        arrays, close = g.market_arrays(b), b.c.to_numpy()
        got = fw.forward_outcome(arrays, close, 0, 0, rule=fw.E2_RULE, trail=fw.E2_TRAIL)
        self.assertEqual((got["status"], got["reason"], got["exit_i"]), ("closed", "trail_exit", 5))
        open5 = float(b.o.iloc[5, 0])
        buy1 = float(b.o.iloc[1, 0]) * 1.001
        self.assertAlmostEqual(got["net"], 100 * (open5 * .999 / buy1 - 1 - .006), places=9)

        # 若第 2 日收盤即觸發雙破季線 (bear_exit[2]=True)，應於第 3 日開盤提早以 bear_exit 清倉
        bear = np.array([False, False, True, False, False, False, False])
        got_bear = fw.forward_outcome(arrays, close, 0, 0, rule=fw.E2_RULE, bear_exit=bear, trail=fw.E2_TRAIL)
        self.assertEqual((got_bear["status"], got_bear["reason"], got_bear["exit_i"]), ("closed", "bear_exit", 3))


class TestRegistration(unittest.TestCase):
    def test_genuine_only_before_next_open_and_without_later_bars(self):
        tz = fw.TZ
        fri = "2026-12-18"
        self.assertTrue(fw.is_genuine(fri, fri, datetime(2026, 12, 20, 10, 0, tzinfo=tz)))
        self.assertTrue(fw.is_genuine(fri, fri, datetime(2026, 12, 21, 8, 59, tzinfo=tz)))
        self.assertFalse(fw.is_genuine(fri, fri, datetime(2026, 12, 21, 9, 0, tzinfo=tz)))
        self.assertFalse(fw.is_genuine(fri, "2026-12-21", datetime(2026, 12, 20, 10, 0, tzinfo=tz)))

    def test_append_only_never_rewrites_existing_rows(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "log.csv"
            keys = ["signal_day", "engine", "stock"]
            first = pd.DataFrame(dict(signal_day=["2026-12-18"], engine=["E1"], stock=["3533"], action=["skip"]))
            self.assertEqual(fw.append_only(path, first, keys), 1)
            again = pd.DataFrame(dict(signal_day=["2026-12-18", "2026-12-21"], engine=["E1", "E1"],
                                      stock=["3533", "3563"], action=["buy", "buy"]))
            self.assertEqual(fw.append_only(path, again, keys), 1)
            self.assertEqual(fw.append_only(path, first.iloc[:0], keys), 0)
            out = pd.read_csv(path, dtype={"stock": str})
            self.assertEqual(out.stock.tolist(), ["3533", "3563"])
            self.assertEqual(out.action.tolist(), ["skip", "buy"])     # 第一筆不被改成 buy

    def test_existing_bytes_are_never_rewritten(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "log.csv"
            keys = ["signal_day", "stock"]
            # 這個浮點數經 read_csv／to_csv 來回會變成 ...523，重寫整檔就會改到舊紀錄
            fw.append_only(path, pd.DataFrame(dict(signal_day=["2026-12-18"], stock=["3533"], yoy3=[14.581415437289525])), keys)
            before = path.read_bytes()
            fw.append_only(path, pd.DataFrame(dict(signal_day=["2026-12-18"], stock=["3533"], yoy3=[0.0])), keys)
            self.assertEqual(path.read_bytes(), before)
            fw.append_only(path, pd.DataFrame(dict(stock=["3563"], signal_day=["2026-12-21"], yoy3=[78.2])), keys)
            self.assertTrue(path.read_bytes().startswith(before))
            out = pd.read_csv(path, dtype={"stock": str})
            self.assertEqual(out.columns.tolist(), ["signal_day", "stock", "yoy3"])   # 依舊檔欄序附加
            self.assertEqual(out.stock.tolist(), ["3533", "3563"])
            with self.assertRaises(ValueError):
                fw.append_only(path, pd.DataFrame(dict(signal_day=["2026-12-22"], stock=["1"], extra=[1])), keys)


class TestEngineOne(unittest.TestCase):
    def setUp(self):
        self.b = bars(np.full(5, 100.0))
        self.calls = []

    def detect(self, b, y, y3, start, stop, chips=None):
        self.calls.append((start, stop))
        return pd.DataFrame(dict(kind=["trend", "trend", "confirm"], i=[4, 3, 4], stock=["A", "B", "C"],
                                 L1=[10.0] * 3, L2=[11.0] * 3, neck=[15.0] * 3, over_neck=[-0.1] * 3,
                                 yoy3=[30.0] * 3, growth=[True] * 3, fm20=[False] * 3,
                                 f5=[2500.0] * 3, m0=[90.0] * 3, m20=[100.0] * 3))

    def run_rule(self, dd, up, age2=False):
        mt = pd.DataFrame(dict(mkt_dd=dd, eq_up=up, eq_age2_up=age2), index=self.b.index)
        return fw.engine1_rows(self.b, {"y": None, "y3": None}, mt, 4, detect=self.detect)

    def test_only_todays_trend_events_and_down_day_is_skipped(self):
        rows = self.run_rule(-0.27, False)
        self.assertEqual([(r["stock"], r["action"], r["reason"]) for r in rows], [("A", "skip", "大盤收黑")])
        self.assertEqual(self.calls, [(self.b.index[4], None)])
        self.assertEqual(rows[0]["f5_lots"], 2.5)
        rows = self.run_rule(-0.27, True, age2=True)
        self.assertEqual((rows[0]["action"], rows[0]["robust_ok"]), ("buy", True))

    def test_engine_off_without_pullback(self):
        self.assertEqual(self.run_rule(-0.05, True), [])
        self.assertEqual(self.calls, [])


class TestEngineTwo(unittest.TestCase):
    def test_breakout_after_a_closed_week_is_listed(self):
        from unittest.mock import patch
        dates = pd.bdate_range("2025-09-01", "2026-03-12")
        dates = dates[(dates < "2026-02-16") | (dates > "2026-02-20")]           # 農曆年整週休市
        b = bars(np.full((len(dates), 3), 100.0))
        b.index = dates
        b.loc[dates[-1], [(k, s) for k in ("h", "c") for s in ("S0", "S1", "S2")]] = 110.0
        months = pd.date_range("2024-01-01", "2026-02-01", freq="MS")
        grow = lambda x: np.where(np.arange(len(months)) >= 14, x, 100.0)            # 近 12 個月才成長
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            pd.concat([pd.DataFrame(dict(stock_id=s, revenue_month=months, revenue=grow(x), available_date=months + pd.DateOffset(months=1, days=9)))
                       for s, x in (("S0", 130.0), ("S1", 110.0), ("S2", 130.0))]).to_csv(folder / "sales.csv", index=False)
            pd.DataFrame(dict(stock_id=["S0", "S1", "S2"], industry="半導體業")).to_csv(folder / "sector.csv", index=False)
            themes = {c: {"S0", "S1"} for c in fw.ai.AI_HARDWARE_9}
            with patch.object(fw.ai, "load_l3_themes", return_value=(themes, {c: {"S0"} for c in themes}, None)):
                run = lambda up: fw.engine2_rows(b, pd.DataFrame(dict(tw_above60=up), index=dates), len(dates) - 1, folder)
                rows = run(True)
                self.assertEqual([(r["stock"], r["action"], r["seed"]) for r in rows], [("S0", "buy", True)])   # S1 營收只增一成，S2 不在名單
                self.assertEqual([(r["action"], r["reason"]) for r in run(False)], [("skip", "加權在季線下")])


class TestLatestReport(unittest.TestCase):
    def test_blank_reason_read_back_as_nan_is_not_printed(self):
        from unittest.mock import patch
        mrow = dict(signal_day="2026-12-21", recorded_at="2026-12-21T21:46:54+08:00", genuine=True, mkt_dd_pct=-25.2,
                    eq_chg_pct=2.7, eq_low10_day="2026-12-15", eq_age2_up=True, tw_above60=False, tw=39520.69,
                    twse_last="2026-12-21", m_dd60_pct=-26.4, engine1="on", engine2="not_thursday")
        today = pd.DataFrame([dict(engine="E1", stock="2308", name="台達電", action="buy", reason=np.nan, robust_ok=True,
                                   L1=864.0, L2=870.0, neck=1305.0, to_neck_pct=-14.9, close=1110.0, yoy3=29.0,
                                   f5_lots=5391.0, fm20=True, seed=False),
                              dict(engine="E1", stock="2327", name="國巨", action="skip", reason="大盤收黑", robust_ok=True,
                                   L1=288.5, L2=301.0, neck=416.0, to_neck_pct=-14.7, close=355.0, yoy3=49.0,
                                   f5_lots=9880.0, fm20=True, seed=False)])
        with TemporaryDirectory() as folder, patch.object(fw, "LATEST", Path(folder) / "latest.md"):
            fw.write_latest(mrow, today, None)
            text = fw.LATEST.read_text(encoding="utf-8")
        self.assertNotIn("nan", text)
        self.assertIn("| 列入・穩健版亦符合 |", text)
        self.assertIn("跳過（大盤收黑）", text)


class TestRefreshConnection(unittest.TestCase):
    def test_nightly_dsn_overrides_env_file(self):
        from unittest.mock import patch
        from app import db
        seen = []
        with TemporaryDirectory() as folder, patch.object(db, "DATABASE_URL", "original"), \
                patch.object(g, "extract", side_effect=lambda *a: seen.append(db.DATABASE_URL)), \
                patch.object(fw.data, "prepare_bars"), patch.object(fw.data, "prepare_chips"):
            env = Path(folder) / ".env"
            env.write_text("", encoding="utf-8")
            fw.refresh(env_file=env, folder=Path(folder), dsn="postgresql://nightly")
            fw.refresh(folder=Path(folder))
        self.assertEqual(seen, ["postgresql://nightly", "postgresql://nightly"])


if __name__ == "__main__":
    unittest.main()
