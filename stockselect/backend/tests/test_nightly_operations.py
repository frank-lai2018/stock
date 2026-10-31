from datetime import date,datetime
import importlib.util
from pathlib import Path
import sys
import unittest

from app import pipeline_health

ROOT=Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))
spec=importlib.util.spec_from_file_location("nightly_operations_under_test",ROOT/"nightly.py")
nightly=importlib.util.module_from_spec(spec)
spec.loader.exec_module(nightly)


class NightlyOperationsTest(unittest.TestCase):
    def test_walk_forward_runs_only_sunday_unless_forced(self):
        def should_run(d,state=None,only=None):
            return next(job[2] for job in nightly.plan_jobs(d,state or {},only) if job[0]=="walkforward")
        self.assertFalse(should_run(date(2026,10,27)))
        self.assertTrue(should_run(date(2026,10,25)))
        self.assertFalse(should_run(date(2026,10,25),{"walkforward":"2026W43"}))
        self.assertTrue(should_run(date(2026,10,27),only="walkforward"))

    def test_temporary_market_closure_does_not_report_a_missing_daily_run(self):
        self.assertEqual(pipeline_health.expected_day(datetime(2026,10,24,15),date(2026,10,22)),date(2026,10,22))

    def test_research_command_uses_the_requested_database(self):
        command=nightly.build_cmd("walkforward",date(2026,10,25),"test-dsn",{})
        self.assertIn("--walk-forward-only",command)
        self.assertEqual(command[command.index("--dsn")+1],"test-dsn")


if __name__=="__main__":
    unittest.main()
