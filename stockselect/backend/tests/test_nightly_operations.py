from contextlib import redirect_stdout
from datetime import date,datetime
import importlib.util
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from app import pipeline_health

ROOT=Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))
spec=importlib.util.spec_from_file_location("nightly_operations_under_test",ROOT/"nightly.py")
nightly=importlib.util.module_from_spec(spec)
spec.loader.exec_module(nightly)
import update_prices


class NightlyOperationsTest(unittest.TestCase):
    def test_walk_forward_runs_only_sunday_unless_forced(self):
        def should_run(d,state=None,only=None):
            return next(job[2] for job in nightly.plan_jobs(d,state or {},only) if job[0]=="walkforward")
        self.assertFalse(should_run(date(2026,10,27)))
        self.assertTrue(should_run(date(2026,10,25)))
        self.assertFalse(should_run(date(2026,10,25),{"walkforward":"2026W43"}))
        self.assertTrue(should_run(date(2026,10,27),only="walkforward"))

    def test_lin_forward_runs_every_night_after_notification(self):
        plan={job[0]:job[2] for job in nightly.plan_jobs(date(2026,12,21),{},None)}
        self.assertTrue(plan["lin_forward"])
        self.assertIn("lin_forward",nightly.POST_NOTIFY)
        self.assertFalse(next(job[2] for job in nightly.plan_jobs(date(2026,12,21),{},"etfhold") if job[0]=="lin_forward"))
        self.assertFalse(next(job[2] for job in nightly.plan_jobs(date(2026,12,21),{},None,{"lin_forward"}) if job[0]=="lin_forward"))
        command=nightly.build_cmd("lin_forward",date(2026,12,21),"test-dsn",{})
        self.assertEqual(Path(command[1]).name,"research_lin_forward.py")
        self.assertEqual(command[2],"daily")
        self.assertEqual(command[command.index("--dsn")+1],"test-dsn")

    def test_main_cost_runs_last_so_it_cannot_block_the_others(self):
        ran=[]
        jobs=[(name,"",True,{}) for name in ("main_cost","broker_rankings","lin_forward")]
        with patch.object(nightly,"plan_jobs",return_value=jobs),patch.object(nightly,"load_state",return_value={}),\
             patch.object(nightly,"recording"),patch.object(nightly,"run_cmd",side_effect=lambda cmd,cwd=None:ran.append(Path(cmd[1]).stem) or 0),\
             patch("sys.argv",["nightly.py","--date","2026-12-23","--dsn","postgresql://test@localhost/test","--skip-refresh"]),redirect_stdout(io.StringIO()):
            nightly.main()
        self.assertEqual(ran,["fetch_broker_rankings","research_lin_forward","update_main_cost"])
        planned=[job[0] for job in nightly.plan_jobs(date(2026,12,23),{},None)]
        self.assertEqual(planned[-len(nightly.POST_NOTIFY):],list(nightly.POST_NOTIFY))

    def test_brooks_runs_every_night_and_skips_after_failed_daily_update(self):
        plan={job[0]:job[2] for job in nightly.plan_jobs(date(2026,12,31),{},None)}
        self.assertTrue(plan["brooks"])
        self.assertFalse(next(job[2] for job in nightly.plan_jobs(date(2026,12,31),{},"etfhold") if job[0]=="brooks"))
        command=nightly.build_cmd("brooks",date(2026,12,31),"test-dsn",{})
        self.assertTrue(Path(command[1]).is_file())
        self.assertEqual(Path(command[1]).name,"monthly.py")
        self.assertEqual(command[command.index("--dsn")+1],"test-dsn")
        jobs=[(name,"",True,{}) for name in ("daily","brooks")]
        for daily_rc,expected in ((0,["daily_update","monthly"]),(1,["daily_update"])):
            ran=[]
            def fake(cmd,cwd=None):
                ran.append(Path(cmd[1]).stem)
                return daily_rc if Path(cmd[1]).stem=="daily_update" else 0
            with patch.object(nightly,"plan_jobs",return_value=jobs),patch.object(nightly,"load_state",return_value={}),\
                 patch.object(nightly,"recording"),patch.object(nightly,"run_cmd",side_effect=fake),patch.object(nightly,"daily_flags",return_value=[]),\
                 patch("sys.argv",["nightly.py","--date","2026-12-31","--dsn","postgresql://test@localhost/test","--skip-refresh"]),redirect_stdout(io.StringIO()):
                try:
                    nightly.main()
                except SystemExit:
                    pass
            self.assertEqual(ran,expected)

    def test_lin_forward_skips_after_failed_daily_update(self):
        self.assertTrue(nightly.lin_forward_ready([("daily",True),("theme",False)]))
        self.assertTrue(nightly.lin_forward_ready([]))  # --only lin_forward 手動補跑
        self.assertFalse(nightly.lin_forward_ready([("backfill",True),("daily",False)]))

    def test_temporary_market_closure_does_not_report_a_missing_daily_run(self):
        self.assertEqual(pipeline_health.expected_day(datetime(2026,10,24,15),date(2026,10,22)),date(2026,10,22))

    def test_research_command_uses_the_requested_database(self):
        command=nightly.build_cmd("walkforward",date(2026,10,25),"test-dsn",{})
        self.assertIn("--walk-forward-only",command)
        self.assertEqual(command[command.index("--dsn")+1],"test-dsn")

    def test_daily_requires_data_only_when_market_should_have_published(self):
        trading,closed=lambda d:None,lambda d:"週末休市"
        evening=datetime(2026,11,2,21,20)
        self.assertEqual(nightly.daily_flags(date(2026,11,2),evening,trading),["--require-data","--retries","3"])
        self.assertEqual(nightly.daily_flags(date(2026,11,2),datetime(2026,11,2,10),trading),[])  # 白天手動跑：行情未公布
        self.assertEqual(nightly.daily_flags(date(2026,10,30),evening,trading),["--require-data"])  # 補跑過去日期不重試
        self.assertEqual(nightly.daily_flags(date(2026,11,2),evening,closed),[])
        command=nightly.build_cmd("daily",date(2026,11,2),"test-dsn",{"flags":["--require-data"]})
        self.assertEqual(command[-1],"--require-data")

    def test_backfill_finds_open_days_missing_from_database(self):
        holidays={date(2026,10,23):"颱風停市",date(2026,10,26):"光復節補假"}
        closed=lambda d:"週末休市" if d.weekday()>=5 else holidays.get(d)
        loaded={date(2026,10,20),date(2026,10,21),date(2026,10,22),date(2026,10,28),date(2026,10,29)}
        self.assertEqual(nightly.missing_trading_days(date(2026,10,30),loaded,closed,days=10),[date(2026,10,27)])
        self.assertEqual(next(job[0] for job in nightly.plan_jobs(date(2026,11,2),{},None)),"backfill")

    def test_one_empty_market_is_not_treated_as_a_holiday(self):
        with patch.object(update_prices,"http_get",return_value=b""), \
             patch.object(update_prices,"parse_twse_daily",return_value={"2330":[]}), \
             patch.object(update_prices,"parse_tpex_daily",return_value={}), \
             patch.object(update_prices,"merge") as merge:
            waits=[]
            with self.assertRaises(update_prices.NoData):
                update_prices.run_required("2026-11-02","unused",include_all=True,retries=2,wait=600,sleep=waits.append)
        self.assertEqual(waits,[600,600])
        merge.assert_not_called()

    def test_required_prices_return_once_data_arrives(self):
        with patch.object(update_prices,"run",side_effect=[update_prices.NoData("上櫃 0 筆"),["2330"]]) as run:
            self.assertEqual(update_prices.run_required("2026-11-02",retries=3,sleep=lambda s:None),["2330"])
        self.assertEqual(run.call_count,2)


if __name__=="__main__":
    unittest.main()
