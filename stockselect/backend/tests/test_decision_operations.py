import contextlib
from copy import deepcopy
from datetime import date, datetime, timedelta
import tempfile
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from psycopg2 import errors
from app import auth, db
from app.main import app
from app.repositories import decision_rules, pipeline_monitor
from app.services.decision import (daily_decision, decision_calibration, decision_history, decision_page,
                                   decision_snapshots, walk_forward)
from app.strategies import execution, strategy_policy


def stock():
    return {"stock_id":"TEST", "name":"測試", "industry":"測試業", "close":100, "raw_close":100,
            "amt20":100_000_000, "rs_rating":90, "trend_template":True,
            "strategies":[{"key":"breakout", "label":"突破", "score":88, "status":"priority",
                "signal_state":"triggered", "entry":100, "stop":92, "target":120, "pattern":"double_bottom",
                "parts":{}, "notes":[], "blockers":[], "pattern_prior":None}]}


class DecisionReadOnlyTest(unittest.TestCase):
    def test_explicit_recalculation_skips_both_caches_and_warms_latest_result(self):
        from app.services.scan_cache import ScanCache
        generation={'snapshot':date(2026,10,30),'price':date(2026,10,30)}
        params={'min_amt':20000000,'recent':3}
        with patch.object(decision_page,'_scan_cache',ScanCache()),patch.object(db,'query',return_value=[generation]), \
             patch.object(decision_snapshots,'reuse_scan',return_value={'source':'nightly'}) as saved, \
             patch.object(daily_decision,'scan_market',return_value={'source':'fresh'}) as scan:
            self.assertEqual(decision_page._cached_scan(**params)['source'],'nightly')
            self.assertEqual(decision_page._cached_scan(force=True,**params)['source'],'fresh')
            self.assertEqual(decision_page._cached_scan(**params)['source'],'fresh')
            saved.assert_called_once()
            scan.assert_called_once_with(**params)

    def test_nightly_scan_reuse_reapplies_filters_and_removes_unused_strategy(self):
        positive=stock()
        positive.update(eps=1, rev_yoy=10, gross_margin_chg=2)
        positive["strategies"].append({**positive["strategies"][0],"key":"lin_bojin"})
        loss=deepcopy(positive)
        loss.update(stock_id="LOSS",eps=-1)
        source={"as_of":"2026-10-22","items":[positive,loss],"scanned":2,"data_health":{"healthy":True}}
        original=deepcopy(source)
        params=dict(min_amt=20_000_000,recent=3,lookback=5,expiry=5,eps_min=0,include_lin_bojin=False)
        with patch.object(db,"query",side_effect=[[{"t":"decision_capture"}],[{"scan":source}],[{"n":1}]]):
            reused=decision_snapshots.reuse_scan(params,(date(2026,10,22),date(2026,10,22)))
        self.assertEqual([r["stock_id"] for r in reused["items"]],["TEST"])
        self.assertEqual(reused["items"][0]["consensus_count"],1)
        self.assertEqual(reused["items"][0]["lead_strategy"],"breakout")
        self.assertEqual(source,original)

    def test_custom_pattern_parameters_or_stale_snapshot_do_not_reuse_default_scan(self):
        with patch.object(db,"query") as query:
            self.assertIsNone(decision_snapshots.reuse_scan({"lookback":6},(date(2026,10,22),date(2026,10,22))))
            self.assertIsNone(decision_snapshots.reuse_scan({},(date(2026,10,21),date(2026,10,22))))
        query.assert_not_called()

    def run_query(self, kind="personal", mode="momentum", gate="trend_template", expected=date(2026,10,22), otc_count=100):
        source={"as_of":"2026-10-22", "items":[stock()], "scanned":1, "data_health":{"healthy":True}}
        held={"items":[{"stock_id":"TEST"}], "stock_ids":{"TEST"}, "industry_counts":{"測試業":1}, "risk_amount":8000}
        coverage = [{"market": market, "trade_date": date(2026,10,day), "n": otc_count if market == "上櫃" and day == 22 else 100}
                    for market in ("上市", "上櫃") for day in (19,20,21,22)]
        app.dependency_overrides[auth.optional_auth] = lambda: {"id":1, "username":"frank", "role":"admin"}
        self.addCleanup(app.dependency_overrides.clear)
        with patch.object(decision_page,"_cached_scan",return_value=source), \
             patch.object(decision_page.pipeline_health,"expected_day",return_value=expected), \
             patch.object(decision_page.main_cost,"attach_scan",side_effect=lambda scan:scan), \
             patch.object(decision_page.wave_cost,"attach_scan",side_effect=lambda scan,conditions:scan), \
             patch.object(db,"query",return_value=coverage), \
             patch.object(daily_decision,"calibration_rows",return_value=[]), \
             patch.object(daily_decision,"current_holdings",return_value=held) as holdings, \
             patch.object(daily_decision,"market_regime",return_value={"above":True}), \
             patch.object(decision_snapshots,"latest",return_value=None), \
             patch.object(decision_page.decision_themes,"attach_display_themes"), \
             patch.object(decision_page.entry_conditions,"attach"), \
             patch.object(db,"execute",side_effect=AssertionError("GET不應寫DB")), \
             patch.object(db,"execute_many",side_effect=AssertionError("GET不應批次寫入")), \
             patch.object(daily_decision,"settle_pending",side_effect=AssertionError("GET不應結算")):
            response=TestClient(app).get("/api/screen/daily-decision", params=dict(
                account_kind=kind, mode=mode, gate=gate, capital=50_000, available_capital=0, lot_size=1000))
            self.assertEqual(response.status_code,200,response.text)
            return response.json(),holdings.call_count

    def test_get_is_read_only_and_model_does_not_read_personal_holdings(self):
        model,calls=self.run_query("model")
        self.assertEqual(calls,0)
        self.assertEqual(model["settings"]["capital"],1_000_000)
        self.assertEqual(model["settings"]["lot_size"],1)
        self.assertEqual(model["summary"]["selected"],1)
        self.assertTrue(model["tracking"]["read_only"])
        personal,calls=self.run_query("personal")
        self.assertEqual(calls,1)
        self.assertEqual(personal["summary"]["selected"],0)

    def test_old_but_consistent_prices_cannot_allocate(self):
        response,_=self.run_query("model", expected=date(2026,10,23))
        self.assertFalse(response["data_health"]["healthy"])
        self.assertEqual(response["summary"]["selected"],0)
        self.assertEqual(response["items"][0]["position_plan"]["suggested_shares"],0)
        self.assertIn("2026-10-23",response["items"][0]["selection_reason"])

    def test_one_market_with_partial_prices_cannot_allocate(self):
        response,_=self.run_query("model", otc_count=94)
        self.assertEqual(response["summary"]["selected"],0)
        self.assertIn("上櫃行情涵蓋率不足",response["items"][0]["selection_reason"])
        self.assertEqual([row["ratio"] for row in response["data_health"]["coverage"]],[100.0,94.0])

    def test_disabled_strategy_cannot_allocate(self):
        response,_=self.run_query("model", "classic")
        self.assertEqual(response["summary"]["selected"],0)
        self.assertEqual(response["items"][0]["position_plan"]["suggested_shares"],0)
        self.assertEqual(response["strategy_policy"]["status"],"disabled")
        self.assertFalse(strategy_policy.policy("trend_hold","w_bottom")["can_allocate"])

    def test_same_day_settlement_is_skipped_by_database_predicate(self):
        with patch.object(decision_rules,"ensure_tables"),patch.object(db,"query",return_value=[]) as query, \
             patch.object(db,"execute_many") as write, patch.object(execution,"simulate") as simulate:
            self.assertEqual(daily_decision.settle_pending("2026-10-22"),0)
        write.assert_not_called()
        simulate.assert_not_called()
        self.assertIn("settled_as_of<%(cutoff)s",query.call_args.args[0])
        self.assertEqual(query.call_args.args[1]["cutoff"],date(2026,10,22))

    def test_history_does_not_initialize_or_settle(self):
        with patch.object(decision_rules,"ensure_tables",side_effect=AssertionError("讀取不建表")), \
             patch.object(daily_decision,"settle_pending",side_effect=AssertionError("讀取不結算")), \
             patch.object(db,"query",side_effect=[[{"d":date(2026,10,22)}],[{"total":0}],[],[]]):
            self.assertEqual(decision_history.history()["items"],[])


class CalibrationTest(unittest.TestCase):
    def test_many_signals_on_few_dates_do_not_produce_an_interval(self):
        days = [{"n": 150, "positive_n": 90}] * 21
        self.assertEqual(decision_calibration.positive_interval(days, 20), (None, None))
        self.assertEqual(decision_calibration.positive_interval(days * 4, 20), (60.0, 60.0))


class DatabaseTransactionsTest(unittest.TestCase):
    @contextlib.contextmanager
    def connection(self, conn):
        yield conn

    def test_read_error_rolls_back_before_connection_reuse(self):
        conn=MagicMock()
        with patch.object(db,"_connection",side_effect=lambda:self.connection(conn)):
            with self.assertRaises(ValueError):
                with db._cursor():
                    raise ValueError("查詢失敗")
        conn.rollback.assert_called_once()
        conn.commit.assert_not_called()

    def test_deadlock_rolls_back_and_retries_whole_batch(self):
        conn=MagicMock()
        with patch.object(db,"_connection",side_effect=lambda:self.connection(conn)), \
             patch.object(db,"execute_values",side_effect=[errors.DeadlockDetected(),None]) as batch, \
             patch.object(db.time,"sleep"):
            self.assertEqual(db.execute_many("UPDATE t",[(1,),(2,)],advisory_lock=123,deadlock_retries=2),2)
        self.assertEqual(batch.call_count,2)
        conn.rollback.assert_called_once()
        conn.commit.assert_called_once()

    def test_non_deadlock_is_not_retried(self):
        conn=MagicMock()
        with patch.object(db,"_connection",side_effect=lambda:self.connection(conn)), \
             patch.object(db,"execute_values",side_effect=errors.InsufficientPrivilege()) as batch:
            with self.assertRaises(errors.InsufficientPrivilege):
                db.execute_many("UPDATE t",[(1,)],deadlock_retries=2)
        self.assertEqual(batch.call_count,1)


class PipelineJournalTest(unittest.TestCase):
    def test_failure_is_persisted_and_credentials_are_redacted(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"jobs.sqlite3"
            with self.assertRaises(RuntimeError):
                with pipeline_monitor.recording("2026-10-22",path):
                    with pipeline_monitor.track("daily"):
                        raise RuntimeError("連線 postgresql://user:password@host/database 失敗")
            run=pipeline_monitor.recent(path=path)[0]
            self.assertEqual(run["status"],"failed")
            self.assertEqual(run["steps"][0]["status"],"failed")
            self.assertNotIn("password",str(run))
            self.assertIsNotNone(run["steps"][0]["duration_seconds"])

    def test_missing_journal_read_does_not_create_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"absent.sqlite3"
            self.assertEqual(pipeline_monitor.recent(path=path),[])
            self.assertFalse(path.exists())


class WalkForwardTest(unittest.TestCase):
    def test_windows_do_not_overlap_and_have_sixty_day_embargo(self):
        days=[date(2024,1,1)+timedelta(days=i) for i in range(180)]
        result=walk_forward.folds(days,40,20,60)
        self.assertGreater(len(result),1)
        for f in result:
            self.assertEqual((f["test_start"]-f["train_end"]).days,61)
        self.assertLess(result[0]["test_end"],result[1]["test_start"])

    def test_training_never_sees_test_bars_and_no_positive_model_stays_cash(self):
        days=[date(2024,1,1)+timedelta(days=i) for i in range(100)]
        seen=[]
        def simulate(calendar,signals,bars,markets,mode,gate,capital,lot_size):
            seen.append((max(calendar),max(r["trade_date"] for r in bars["TEST"])))
            return {"curve":[{"date":d,"equity":capital*(1-(i+1)*.001),"exposure":.2} for i,d in enumerate(calendar)],
                    "trades":[{}]*10,"skipped":[],"open_positions":0}
        with patch.object(walk_forward.portfolio_sim,"run",side_effect=simulate):
            report=walk_forward.build(days,{d:[stock()] for d in days},{"TEST":[{"trade_date":d} for d in days]},
                                      {},[("momentum","breakout")],train_days=20,test_days=10,min_train_trades=1)
        self.assertTrue(all(cutoff==last_bar for cutoff,last_bar in seen))
        self.assertTrue(all(f["selected"] is None for f in report["folds"]))
        self.assertEqual(report["portfolio"]["total_return"],0)

    def test_future_test_performance_does_not_change_training_selection(self):
        days=[date(2024,1,1)+timedelta(days=i) for i in range(100)]
        boundary=days[19]
        def simulate(calendar,signals,bars,markets,mode,gate,capital,lot_size):
            is_train=max(calendar)<=boundary
            rate=.001 if mode=="momentum" else -.001
            if not is_train: rate=-.01 if mode=="momentum" else .01
            return {"curve":[{"date":d,"equity":capital*(1+rate*(i+1)**1.1),"exposure":.2} for i,d in enumerate(calendar)],
                    "trades":[{}]*10,"skipped":[],"open_positions":0}
        with patch.object(walk_forward.portfolio_sim,"run",side_effect=simulate):
            report=walk_forward.build(days,{d:[stock()] for d in days},{"TEST":[{"trade_date":d} for d in days]},
                       {},[("momentum","breakout"),("trend_hold","breakout")],train_days=20,test_days=10,
                       min_train_trades=1,max_folds=1)
        self.assertEqual(report["folds"][0]["selected"]["mode"],"momentum")
        self.assertLess(report["folds"][0]["test"]["total_return"],0)

    def test_regime_uses_only_present_and_past_market(self):
        days=[date(2024,1,1)+timedelta(days=i) for i in range(3)]
        markets={days[0]:{"above":True,"ma":100},days[1]:{"above":True,"ma":101},days[2]:{"above":False,"ma":99}}
        labels=walk_forward.regimes(markets,days)
        self.assertEqual(labels[days[1]],"bull")
        markets[days[2]]={"above":True,"ma":200}
        self.assertEqual(walk_forward.regimes(markets,days)[days[1]],labels[days[1]])


if __name__=="__main__":
    unittest.main()
