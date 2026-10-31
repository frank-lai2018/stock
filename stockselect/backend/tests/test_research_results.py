import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import research_results as research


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
        for path in ('backtest_decision_center.py', 'app/lin_bojin.py', 'app/weekly_resistance.py',
                     'app/support_recovery.py', 'app/patterns.py', 'app/strategy_policy.py'):
            self.assertIn(path, covered)
        self.assertFalse(covered & research.EXCLUDED)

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
                (root / 'app' / 'c.py').write_text('x = 2\n')
                self.assertNotEqual(research.fingerprint(), before)
