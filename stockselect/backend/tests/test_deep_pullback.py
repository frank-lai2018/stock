from datetime import date, timedelta
import unittest
from unittest.mock import patch

from app.services.decision import daily_decision
from app.services.lin import deep_pullback as dp
from app.strategies import decision_center as dc
import validate_deep_pullback as replay


def history():
    bars = [dict(trade_date=date(2024, 1, 1) + timedelta(days=i),
                 open=94., high=96., low=92., close=95., raw_close=95.,
                 volume=1000, amount=20_000_000) for i in range(90)]
    bars[-32].update(low=78.)
    bars[-11].update(high=100.)
    bars[-2].update(low=78., open=84., high=86., close=80., raw_close=80.)
    bars[-1].update(low=79., open=80., high=83., close=82., raw_close=41.)
    return bars


class DeepPullbackTests(unittest.TestCase):
    def test_turn_below_ma_raw_price_and_boundaries(self):
        bars = history()
        hit = dp.detect(bars, 90, .01)
        self.assertEqual(hit["pullback_pct"], 20)
        self.assertEqual(hit["support"], 39)
        self.assertEqual(hit["reasons"], ["紅K"])
        self.assertFalse(hit["above_ma50"])
        for rank, eps in [(None, 1), (89, 1), (99, None), (99, 0), (99, -1)]:
            self.assertIsNone(dp.detect(bars, rank, eps))
        bars[-1]["amount"] -= 1
        self.assertIsNone(dp.detect(bars, 90, .01))

    def test_peak_excludes_signal_and_deep_or_shallow_rejected(self):
        bars = history()
        bars[-1]["high"] = 150.
        self.assertTrue(dp.detect(bars, 99, 2))
        bars[-11]["high"] = 125.
        self.assertIsNone(dp.detect(bars, 99, 2))
        bars[-11]["high"] = 100.
        bars[-2].update(close=86.)
        bars[-1].update(close=87.)
        self.assertIsNone(dp.detect(bars, 99, 2))

    def test_no_self_confirming_pivot_or_future_week(self):
        bars = history()
        bars[-32]["low"] = 92.
        bars[-3]["low"] = 78.
        self.assertIsNone(dp.detect(bars, 99, 2))
        bars[-8]["low"] = 78.
        self.assertTrue(dp.detect(bars, 99, 2))
        bars[-1]["close"] = 80.
        self.assertIsNone(dp.detect(bars, 99, 2))

    def test_requires_recovery_and_confirmation(self):
        bars = history()
        bars[-1].update(open=83., high=90., low=81., close=82.)
        self.assertIsNone(dp.detect(bars, 99, 2))
        bars[-1].update(volume=800)
        self.assertEqual(dp.detect(bars, 99, 2)["reasons"], ["量縮"])
        bars[-1].update(low=70.)
        self.assertIsNone(dp.detect(bars, 99, 2))

    def test_original_wins_ties_and_market_blocks_experiment(self):
        today = history()[-1]["trade_date"]
        item = replay.experiment(dict(stock_id="1234", raw_close=41., price_factor=2,
                                      price_date=today, rs_rating=95, eps=1.), 82.)
        base = {"stock_id": "1234"}
        self.assertEqual(replay.combine({today: [base]}, {today: [item]}), {today: [base]})
        for above in (False, None, True):
            result = dc.build_decision_response(
                {"items": [item], "as_of": str(today), "scanned": 1}, [], {}, mode="trend_hold",
                lot_size=1, gate="lin_bojin", market={"above": above})
            self.assertEqual(result["items"][0]["selected"], above is True)

    def test_stale_snapshot_stops_scan(self):
        with patch("app.db.query", side_effect=[[{"d": date(2026, 1, 6)}], [{"d": date(2026, 1, 5)}]]), \
             patch.object(daily_decision, "market_regime", return_value={"above": True}):
            result = dp.scan_latest()
        self.assertIn("warning", result)
        self.assertEqual(result["items"], [])

    def test_replay_does_not_use_unpublished_eps_or_future_bars(self):
        bars = history()
        days = [b["trade_date"] for b in bars]
        today = days[-1]
        future = today + timedelta(days=1)
        bars.append(dict(bars[-1], trade_date=future, high=500.))
        meta = dict(stock_id="1234", name="test", industry="test")
        for old, new, count in [(0, 1, 0), (-1, 2, 0), (2, -1, 1)]:
            _, _, hits, _ = replay.scan_one((bars, today, days + [future], {today},
                                              {today: 95}, [(future, new), (today, old)], meta))
            self.assertEqual(len(hits), count)
            if count:
                self.assertEqual(hits[0][0], today)
                self.assertEqual(hits[0][1]["eps"], old)

    def test_pivots_need_confirmation_before_support_test(self):
        bars = history()
        for i, b in enumerate(bars):
            b.update(high=96., low=92., close=95.)
        bars[35].update(high=102., low=84.)
        weeks = set(dp._levels(bars, bars[-1]["trade_date"]))
        self.assertIn((84., "週線前低"), weeks)
        self.assertNotIn((102., "突破前高"), weeks)
        bars[55].update(close=103., high=105.)
        self.assertIn((102., "突破前高"), set(dp._levels(bars, bars[-1]["trade_date"])))

