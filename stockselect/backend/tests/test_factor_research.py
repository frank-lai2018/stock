from datetime import date, timedelta
import unittest
from unittest.mock import patch

import backtest_factors
from app.services.decision import factor_research as study


class FactorResearchTest(unittest.TestCase):
    def test_comparison_holds_calendar_and_available_universe_constant(self):
        start = date(2026, 10, 1)
        dates = [start + timedelta(days=i) for i in range(25)]
        signals = {dates[0]: [{"stock_id": "A"}, {"stock_id": "B"}, {"stock_id": "C"}],
                   dates[1]: [{"stock_id": "C"}], dates[2]: [{"stock_id": "A"}]}
        flags = {dates[0]: {"A": True, "B": False}, dates[2]: {"A": False}}
        runs = []

        def simulate(calendar, selected, *args, **kwargs):
            runs.append((calendar, {d: [x["stock_id"] for x in items] for d, items in selected.items()}))
            return {"curve": [{"equity": study.CAPITAL, "exposure": 0} for _ in calendar],
                    "trades": [{"notional": 1000}], "skipped": [], "open_positions": 0}

        with patch.object(study, "MIN_SIGNAL_DAYS", 2), patch.object(study, "MIN_CONTROL_TRADES", 1), \
             patch.object(study.portfolio_sim, "run", side_effect=simulate):
            result = study.compare(dates, signals, flags, {}, {})
        self.assertEqual(result["status"], "historical")
        self.assertEqual(runs, [
            (dates[:23], {dates[0]: ["A", "B"], dates[2]: ["A"]}),
            (dates[:23], {dates[0]: ["A"], dates[2]: []}),
            (dates[:23], {dates[0]: ["A", "B", "C"], dates[2]: ["A"]}),
        ])

    def test_insufficient_data_is_not_displayed_as_a_cash_return(self):
        day = date(2026, 10, 1)
        with patch.object(study.portfolio_sim, "run") as run:
            result = study.compare([day], {day: [{"stock_id": "A"}]}, {}, {}, {})
        run.assert_not_called()
        self.assertEqual(result["status"], "insufficient_days")
        self.assertNotIn("factor_rs", result)

    def test_holder_revision_observed_after_cutoff_cannot_complete_a_window(self):
        day = date(2026, 10, 30)
        rows = [{"data_date": day - timedelta(weeks=4-i), "available_at": study.cutoff(day).isoformat(),
                 "quality_ok": True, "big1000_pct": 20+i, "big400_pct": 30+i} for i in range(5)]
        signals = {day: [{"stock_id": "A"}]}
        with patch.object(backtest_factors.holder_data, "series", return_value={"A": rows}):
            self.assertEqual(backtest_factors.holder_flags(signals, day), {day: {"A": True}})
            rows[-1]["available_at"] = (study.cutoff(day) + timedelta(minutes=1)).isoformat()
            self.assertEqual(backtest_factors.holder_flags(signals, day), {day: {}})

    def test_etf_consensus_counts_issuers_and_excludes_snapshots_fetched_late(self):
        prior, held, signal = (date(2026, 10, d) for d in (5, 6, 7))
        signals = {signal: [{"stock_id": "A"}, {"stock_id": "B"}]}
        pairs = [{"etf_id": sid, "as_of": held, "prev_as_of": prior, "issuer": issuer, "stocks": ["A"],
                  "known_at": study.cutoff(signal) + timedelta(minutes=delay)}
                 for sid, issuer, delay in (("1", "甲", 0), ("2", "甲", 0), ("3", "乙", 1), ("4", "丙", 0))]
        flows = [{"etf_id": sid, "trade_date": held, "prev_date": prior, "stock_id": "A", "active_amount": value}
                 for sid, value in (("1", 100), ("2", 100), ("3", 100), ("4", -10))]
        with patch.object(backtest_factors.db, "query", side_effect=[pairs, flows, pairs, flows]):
            self.assertEqual(backtest_factors.etf_flags(signals, [prior, held, signal]), {signal: {"A": False}})
            pairs[2]["known_at"] = study.cutoff(signal)
            self.assertEqual(backtest_factors.etf_flags(signals, [prior, held, signal]), {signal: {"A": True}})
