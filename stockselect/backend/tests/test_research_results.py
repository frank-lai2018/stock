import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import rules_version
from app.services.decision import research_results as research
from app.strategies import decision_center, strategy_policy


class ResearchTest(unittest.TestCase):
    def test_drawdown_includes_starting_cash_peak(self):
        result = research.metrics([{'equity': 90}, {'equity': 110}, {'equity': 99}], 100)
        self.assertAlmostEqual(result['max_drawdown'], -.1)
        self.assertAlmostEqual(result['total_return'], -.01)

    def test_old_code_results_are_not_served(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'research.json'
            with patch.object(research, 'RESULT_PATH', path):
                self.assertEqual(research.load_report()['status'], 'unvalidated')
                path.write_text(json.dumps({'fingerprint': 'old', 'variants': [1]}))
                result = research.load_report()
                self.assertEqual(result['status'], 'outdated')
                self.assertEqual(result['variants'], [])
                path.write_text(json.dumps({'fingerprint': research.fingerprint(), 'status': 'in_sample'}))
                self.assertEqual(research.load_report()['status'], 'in_sample')

    def test_fingerprint_covers_strategy_dependencies(self):
        covered = set(research.sources())
        for path in ('backtest_decision_center.py', 'app/strategies/lin_bojin.py', 'app/strategies/weekly_resistance.py',
                     'app/strategies/support_recovery.py', 'app/strategies/pullback_shadow.py',
                     'app/strategies/patterns.py', 'app/strategies/strategy_policy.py',
                     'app/services/decision/daily_decision.py', 'app/services/decision/decision_calibration.py',
                     'app/repositories/decision_rules.py'):
            self.assertIn(path, covered)
        self.assertFalse(covered & research.EXCLUDED)
        # 只供網頁顯示的流程和查詢不列入，改畫面才不會變成新的規則版本。
        for path in ('app/rules_version.py', 'app/services/decision/decision_page.py',
                     'app/services/decision/decision_history.py', 'app/repositories/decision_records.py'):
            self.assertNotIn(path, covered)

    def test_registered_code_keeps_its_version_until_edited(self):
        files = {'app/a.py': b'x = 1\n'}
        with tempfile.TemporaryDirectory() as folder, patch.object(research, 'sources', lambda: files):
            table = Path(folder) / 'rules_versions.json'
            table.write_text(json.dumps({research.source_fingerprint(): {'version': 'a' * 64, 'note': 'moved'}}))
            with patch.object(rules_version, 'PATH', table):
                self.assertEqual(research.fingerprint(), 'a' * 64)
                files['app/a.py'] = b'x = 2\n'
                self.assertNotEqual(research.fingerprint(), 'a' * 64)
                self.assertEqual(research.fingerprint(), research.source_fingerprint())

    def test_validation_requires_matching_lot_and_filters(self):
        settings = {**strategy_policy.model_settings(), "lot_size": 1000, "ranking": "rs",
                    "model_version": decision_center.MOMENTUM_VERSION, "gate": "trend_template"}
        params = {"min_amt": 20_000_000, "recent": 3, "lookback": 5, "expiry": 5}
        report = {"status": "in_sample", "capital": settings["capital"], "signal_start": "2026-06-01",
                  "signal_end": "2026-07-31", "variants": [
                      {"model_version": settings["model_version"], "gate": settings["gate"],
                       "portfolio": {"lot_size": 1}}]}
        with patch.object(research, "load_report", return_value=report) as load:
            self.assertEqual(research.validation_for(settings, params)["status"], "unvalidated")
            report["variants"][0]["portfolio"]["lot_size"] = 1000
            self.assertEqual(research.validation_for(settings, params)["status"], "in_sample")
            load.assert_called_with(1000)
            self.assertEqual(research.validation_for(settings, {**params, "eps_min": 0})["status"], "different_settings")

    def test_nested_and_function_imports_change_fingerprint(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'backend'
            (root / 'app').mkdir(parents=True)
            (root.parent / 'sql').mkdir()
            (root.parent / 'sql' / 'mv_stock_snapshot.sql').write_text('SELECT 1')
            files = {'main.py': 'from app import a\ndef run():\n    import helper\n', 'helper.py': '',
                     'app/a.py': 'from .b import x\n', 'app/b.py': 'from . import (c,\n    skipped)\n',
                     'app/c.py': 'x = 1\n', 'app/skipped.py': '', 'app/unused.py': ''}
            for name, text in files.items():
                (root / name).write_text(text)
            with patch.object(research, 'ROOT', root), patch.object(research, 'ENTRY_POINTS', ('main.py',)), \
                    patch.object(research, 'EXCLUDED', frozenset({'app/skipped.py'})):
                self.assertEqual(list(research.sources()), ['app/a.py', 'app/b.py', 'app/c.py', 'helper.py', 'main.py'])
                before = research.fingerprint()
                (root / 'app' / 'c.py').write_bytes(b'x = 1\r\n')
                self.assertEqual(research.fingerprint(), before)
                (root / 'app' / 'c.py').write_text('x = 2\n')
                self.assertNotEqual(research.fingerprint(), before)
