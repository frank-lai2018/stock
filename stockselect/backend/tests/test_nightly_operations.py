from contextlib import contextmanager,redirect_stdout
from datetime import date,datetime
import importlib.util
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from app.services import pipeline_health

ROOT=Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))
spec=importlib.util.spec_from_file_location("nightly_operations_under_test",ROOT/"nightly.py")
nightly=importlib.util.module_from_spec(spec)
spec.loader.exec_module(nightly)
import update_prices


class NightlyOperationsTest(unittest.TestCase):
    def test_memory_inbox_is_independent(self):
        day = date(2026, 12, 29)
        jobs = nightly.plan_jobs(day, {}, "memory")
        self.assertEqual([job[0] for job in jobs if job[2]], ["memory"])
        cmd = nightly.build_cmd("memory", day, "local-test", {})
        self.assertEqual(Path(cmd[1]).name, "memory_admin.py")
        self.assertEqual(cmd[2:], ["scan", "--dsn", "local-test"])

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
        self.assertEqual(ran,["fetch_broker_rankings","research_lin_forward","backup_lin","update_main_cost"])
        planned=[job[0] for job in nightly.plan_jobs(date(2026,12,23),{},None)]
        self.assertEqual(planned[-len(nightly.POST_NOTIFY):],list(nightly.POST_NOTIFY))

    def test_messages_after_the_daily_reports(self):
        def ran(day,*options,broken=()):
            steps=[]
            def fake(cmd,cwd=None):
                steps.append(Path(cmd[1]).stem)
                if steps[-1].startswith("notify_"):
                    dsn=[] if steps[-1]=="notify_lin_weekly" else ["--dsn","postgresql://test@localhost/test"]
                    self.assertEqual(cmd[2:],[*dsn,"--date",day])
                    self.assertTrue(Path(cmd[1]).is_file())
                    self.assertEqual(cwd,nightly.BACKTEST_DIR)
                return int(steps[-1] in broken)
            jobs=lambda d,state,only,skip:[(name,"",(only in (None,name)) and name not in skip,{}) for name in ("daily","lin_forward","main_cost")]
            with patch.object(nightly,"plan_jobs",side_effect=jobs),patch.object(nightly,"load_state",return_value={}),\
                 patch.object(nightly,"recording"),patch.object(nightly,"run_cmd",side_effect=fake),patch.object(nightly,"daily_flags",return_value=[]),\
                 patch.object(nightly,"refresh_snapshot",return_value=(True,None)),patch.object(nightly,"capture_and_notify",side_effect=lambda *a,**k:steps.append("line")),\
                 patch("sys.argv",["nightly.py","--date",day,"--dsn","postgresql://test@localhost/test",*options]),redirect_stdout(io.StringIO()) as shown:
                try:
                    nightly.main()
                    code=0
                except SystemExit as stop:
                    code=stop.code
            return steps,code,shown.getvalue()
        thursday,wednesday="2026-12-31","2026-12-30"
        steps,code,shown=ran(thursday)
        self.assertEqual((steps,code),(["daily_update","line","research_lin_forward","backup_lin","notify_lin_exits","notify_lin_weekly","notify_holdings","update_main_cost"],0))
        for name in ("lin_exits","lin_weekly","holdings"):
            self.assertIn(f"line_{name} ✓",shown)
        self.assertEqual(ran(wednesday)[0],["daily_update","line","research_lin_forward","backup_lin","notify_lin_exits","notify_holdings","update_main_cost"])      # 賣出提醒和持股診斷每晚都檢查
        for options in (("--skip-line",),("--skip-refresh",),("--only","lin_forward")):
            self.assertFalse([s for s in ran(thursday,*options)[0] if s.startswith("notify_")],options)
        self.assertEqual([s for s in ran(thursday,"--skip","lin_forward")[0] if s.startswith("notify_")],["notify_holdings"])                             # 持股診斷用不到強哥的資料
        steps,code,_=ran(thursday,broken=("daily_update",))                    # 行情失敗：不登錄，但要提醒名單沒有更新、賣出沒有檢查
        self.assertEqual((steps,code),(["daily_update","line","backup_lin","notify_lin_exits","notify_lin_weekly","notify_holdings","update_main_cost"],1))
        steps,code,_=ran(thursday,broken=("backup_lin",))
        self.assertEqual(code,1)
        self.assertIn("notify_lin_weekly",steps)
        for name in ("lin_exits","lin_weekly","holdings"):                     # 一則發不出去，不影響後面的工作
            steps,code,shown=ran(thursday,broken=("notify_"+name,))
            self.assertEqual((steps[-3:],code),(["notify_lin_weekly","notify_holdings","update_main_cost"],1))
            self.assertIn(f"line_{name} ✗",shown)
        shown=ran(thursday,"--plan")[2]
        for name in ("line_lin_exits","line_lin_weekly","line_holdings"):
            self.assertIn(name,shown)
        shown=ran(wednesday,"--plan")[2]
        self.assertIn("line_lin_exits",shown)
        self.assertNotIn("line_lin_weekly",shown)
        self.assertIn("line_holdings",shown)
        shown=ran(thursday,"--plan","--skip-line")[2]
        self.assertNotIn("line_lin",shown)
        self.assertNotIn("line_holdings",shown)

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

    def test_moved_module_keeps_its_name_in_the_run_record(self):
        """首頁的更新明細和過去的紀錄都叫 app.paper_account，模組換資料夾後不能變成另一個名稱。"""
        names=[]
        @contextmanager
        def track(name):
            names.append(name)
            yield {}
        with patch.object(nightly,"track",track),redirect_stdout(io.StringIO()):
            code=nightly.run_cmd([sys.executable,"-m","app.services.decision.paper_account","--help"],cwd=nightly.BACKTEST_DIR)
        self.assertEqual((names,code),(["app.paper_account"],0))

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

    def test_incomplete_chips_are_judged_by_database_rows(self):
        rows=[(date(2026,7,17),2269,1879,1846,1970),(date(2026,8,17),2268,2209,2203,2204),(date(2026,8,18),2257,0,0,0),
              (date(2026,12,21),2270,2173,2215,884),(date(2026,12,22),2268,2042,2215,2196)]
        short=nightly.incomplete_chips(rows)
        self.assertEqual(list(short),[date(2026,7,17),date(2026,8,18),date(2026,12,21)])   # 九成（2042/2268）以上算完整
        self.assertEqual(len(short[date(2026,7,17)]),3)                             # 只少 ETF 也要抓到
        self.assertEqual(short[date(2026,8,18)],["法人 0/2257 檔","融資 0/2257 檔","外資持股 0/2257 檔"])
        self.assertEqual(short[date(2026,12,21)],["外資持股 884/2270 檔"])

    def test_chip_counts_cover_fourteen_days_up_to_the_given_day(self):
        with patch("psycopg2.connect") as connect:
            cursor=connect.return_value.cursor.return_value
            self.assertIs(nightly.chip_counts(date(2026,12,23),"test-dsn"),cursor.fetchall.return_value)
        sql,params=cursor.execute.call_args.args
        self.assertIn("trade_date > %s AND trade_date <= %s",sql)
        self.assertEqual(params,(date(2026,12,9),date(2026,12,23)))
        order=[sql.index(table) for table in nightly.CHIP_TABLES]
        self.assertEqual(order,sorted(order))                                       # 筆數欄位與名稱對得上
        connect.return_value.close.assert_called_once()

    def refill(self,*counts):
        ran=[]
        with patch.object(nightly,"chip_counts",side_effect=counts) as query,redirect_stdout(io.StringIO()) as shown,\
             patch.object(nightly,"run_cmd",side_effect=lambda cmd,cwd=None:ran.append(cmd) or 0):
            code=nightly.refill_chips(date(2026,12,22),"test-dsn")
        self.assertEqual({call.args for call in query.call_args_list},{(date(2026,12,22),"test-dsn")})
        return code,ran,shown.getvalue()

    def test_refill_fetches_only_the_incomplete_days(self):
        good=[(date(2026,12,18),2268,2162,2216,2197),(date(2026,12,21),2268,2173,2215,2196),(date(2026,12,22),2268,2115,2215,2196)]
        bad=[good[0],(date(2026,12,21),2268,2173,2215,884),good[2]]
        code,ran,_=self.refill(bad,good)
        self.assertEqual(code,0)
        self.assertEqual([(Path(cmd[1]).name,cmd[2:]) for cmd in ran],[("update_chips.py",["--date","2026-12-21","--dsn","test-dsn"])])
        self.assertEqual(self.refill(good)[:2],(0,[]))
        self.assertEqual(self.refill([])[:2],(0,[]))                                # 休市期間沒有股價，不必抓

    def test_refill_reports_failure_even_when_the_download_exits_normally(self):
        bad=[(date(2026,12,21),2268,0,0,0),(date(2026,12,22),2268,2115,2215,0)]
        half=[(date(2026,12,21),2268,2173,2215,2196),bad[1]]
        code,ran,shown=self.refill(bad,half)
        self.assertEqual((code,len(ran)),(1,2))
        self.assertIn("已補齊 1 天",shown)
        self.assertIn("2026-12-22 仍不完整：外資持股 0/2268 檔",shown)

    def test_chips_check_runs_right_after_daily_and_only_warns(self):
        planned=[job[0] for job in nightly.plan_jobs(date(2026,12,23),{},None) if job[2]]
        self.assertEqual(planned[:3],["backfill","daily","chips"])
        self.assertEqual([job[0] for job in nightly.plan_jobs(date(2026,12,23),{},"chips") if job[2]],["chips"])
        sent=[]
        results=[("daily",True),("chips",False),("quarterly",True),("refresh",True)]
        with patch.object(nightly,"run_cmd",return_value=0),redirect_stdout(io.StringIO()),\
             patch.object(nightly,"run_line_notify",side_effect=lambda dsn,day,done,extra,strategy="breakout":sent.append(extra) or 0):
            nightly.capture_and_notify("test-dsn",date(2026,12,23),results)
        self.assertTrue(dict(results)["decision"])                                  # 選股照常保存
        self.assertEqual([extra[extra.index("--warning-jobs")+1] for extra in sent],["chips","chips"])

    def test_manual_chips_run_touches_nothing_else(self):
        ran=[]
        with patch.object(nightly,"refill_chips",side_effect=lambda *a:ran.append(a) or 0),patch.object(nightly,"load_state",return_value={}),\
             patch.object(nightly,"recording"),patch.object(nightly,"run_cmd",side_effect=AssertionError),\
             patch.object(nightly,"refresh_snapshot",side_effect=AssertionError),patch.object(nightly,"capture_and_notify",side_effect=AssertionError),\
             patch("sys.argv",["nightly.py","--only","chips","--date","2026-08-20","--dsn","postgresql://test@localhost/test"]),redirect_stdout(io.StringIO()):
            nightly.main()
        self.assertEqual(ran,[(date(2026,8,20),"postgresql://test@localhost/test")])

    def test_lagging_etf_is_reminded_at_intervals_not_every_night(self):
        def notices(lag):
            rows=[("00400A",date(2026,12,10),lag),("00981A",date(2026,12,23),0),("00987A",date(2026,12,22),1)]
            with patch.object(nightly,"stale_etfs",return_value=rows),redirect_stdout(io.StringIO()) as shown:
                return nightly.etf_notices(date(2026,12,23),"test-dsn"),shown.getvalue()
        self.assertEqual([lag for lag in range(15) if notices(lag)[0]],[3,8,13])
        self.assertEqual(notices(3)[0],["主動 ETF 持股（00400A 停在 12/10）"])
        self.assertIn("00400A 持股停在 2026-12-10，落後 9 個交易日",notices(9)[1])      # log 每晚都看得到
        self.assertNotIn("00987A",notices(9)[1])                                       # 晚一天公布是常態
        with patch.object(nightly,"stale_etfs",side_effect=RuntimeError),redirect_stdout(io.StringIO()):
            self.assertEqual(nightly.etf_notices(date(2026,12,23),"test-dsn"),[])       # 檢查失敗不可中斷排程

    def test_lagging_etf_reaches_line_although_the_job_succeeded(self):
        notice="主動 ETF 持股（00400A 停在 12/10）"
        sent=[]
        with patch.object(nightly,"run_cmd",return_value=0),redirect_stdout(io.StringIO()),\
             patch.object(nightly,"run_line_notify",side_effect=lambda dsn,day,done,extra,strategy="breakout":sent.append(extra) or 0):
            nightly.capture_and_notify("test-dsn",date(2026,12,23),[("daily",True),("chips",False),("etfhold",True),("refresh",True)],notices=[notice])
        self.assertEqual([extra[extra.index("--warning-jobs")+1] for extra in sent],["chips,"+notice]*2)
        dsn="postgresql://test@localhost/test"
        with patch.object(nightly,"run_cmd",return_value=0),patch.object(nightly,"load_state",return_value={}),patch.object(nightly,"recording"),\
             patch.object(nightly,"track"),patch.object(nightly,"refresh_snapshot",return_value=(True,None)),\
             patch.object(nightly,"etf_notices",return_value=[notice]) as check,patch.object(nightly,"capture_and_notify") as capture,\
             patch("sys.argv",["nightly.py","--only","etfhold","--date","2026-12-23","--dsn",dsn]),redirect_stdout(io.StringIO()):
            nightly.main()
        check.assert_called_once_with(date(2026,12,23),dsn)
        self.assertEqual(capture.call_args.kwargs["notices"],[notice])
        self.assertEqual(capture.call_args.args[2],[("etfhold",True),("refresh",True)])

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
