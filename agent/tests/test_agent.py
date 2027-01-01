import contextlib
from copy import deepcopy
from datetime import datetime, timedelta
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "stockselect" / "backend"))

from agent import ai, cli, storage
from agent.research import ResearchError, TAIPEI, build_report, line_text, source_hash, validate_snapshot
from app.services.decision import decision_digest as digest
import notify_daily_decision as notification


def stock(sid="4979", *, ready=False, selected=False, eps=1.29):
    observation = {"eligible": True, "type": "support_recovery", "label": "量縮收復支撐", "turned": False,
                   "signal_date": "2026-08-19", "support": 508, "volume_note": "量縮原因與交易限制待核對"}
    return {"stock_id": sid, "name": "華星光", "state": "ready" if ready else "waiting", "momentum_ok": ready,
            "selected": selected, "eps": eps, "rs_rating": 92, "rev_yoy": 31.01, "gross_margin_chg": 1.2,
            "raw_close": 515, "display_themes": [{"name": "光通訊"}], "selection_reason": "等待買點確認",
            "position_plan": {"suggested_shares": 99999},
            "entry_conditions": [{"strategy": "lin_bojin", "lines": ["等待後續確認；僅列觀察"]}],
            "strategies": [{"key": "lin_bojin", "blockers": ["尚未確認買點"]}],
            "lin_bojin": {"setup_label": "頸線突破" if ready else "量縮收復支撐", "observations": [] if ready else [observation],
                          "checks": [{"label": "RS ≥70", "passed": True, "reason": "RS 92"}]}}


def snapshot(as_of=None, items=None):
    today = datetime.now(TAIPEI).date().isoformat()
    as_of = as_of or today
    return {"version": digest.VERSION, "profile": digest.LIN_PROFILE, "requested_date": as_of,
            "created_at": datetime.now(TAIPEI).isoformat(),
            "response": {"as_of": as_of, "mode": "trend_hold", "gate": "lin_bojin",
                         "lin_bojin_config": {"version": digest.lin_bojin.VERSION},
                         "settings": {"ranking": "rs", "lot_size": 1, "latest_quarter_eps_gt": 0},
                         "market": {"above": True, "close": 40000, "ma": 39000},
                         "holdings": {"secret_account": 1000000}, "scanned": 832,
                         "data_health": {"healthy": True}, "items": items if items is not None else [stock()]}}


def validate(value, **kwargs):
    validate_snapshot(value, requested=value["requested_date"], digest_version=digest.VERSION,
                      profile=digest.LIN_PROFILE, strategy_version=digest.lin_bojin.VERSION, **kwargs)


def completed(output):
    return {"status": "completed", "output": output, "usage": {"input_tokens": 100, "output_tokens": 20}}


def call(name, arguments=None):
    return {"type": "function_call", "name": name, "arguments": json.dumps(arguments or {}), "call_id": name}


def note():
    return {"stock_id": "4979", "explanation": "趨勢通過但仍屬提前觀察。", "watch_for": "等待買點確認並核對交易限制。",
            "evidence_ids": ["4979:signal", "4979:risk"]}


def answer(notes=None):
    return {"type": "message", "content": [{"type": "output_text", "text": json.dumps({"notes": notes or [note()]})}]}


class SnapshotAndTrackingTests(unittest.TestCase):
    def test_valid_snapshot_and_eps_zero_negative_missing_nonfinite_rejected(self):
        validate(snapshot())
        for eps in (0, -1, None, "nan", float("inf")):
            with self.subTest(eps=eps), self.assertRaises(ResearchError):
                validate(snapshot(items=[stock(eps=eps)]))

    def test_old_profile_unhealthy_and_date_mismatch_rejected(self):
        for change in ("profile", "health", "date"):
            value = snapshot()
            if change == "profile":
                value["profile"] = "old"
            elif change == "health":
                value["response"]["data_health"]["healthy"] = False
            else:
                value["response"]["as_of"] = "2026-01-01"
            with self.subTest(change=change), self.assertRaises(ResearchError):
                validate(value)

    def test_unhealthy_snapshot_stops_before_ai_or_history_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            value = snapshot()
            value["response"]["data_health"] = {"healthy": False, "snapshot_date": "2026-10-15"}
            path = Path(tmp) / "source.json"
            path.write_text(json.dumps(value), encoding="utf-8")
            with patch.object(ai, "analyze") as analyze, patch.object(storage, "save_report") as save, \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cli.main(["--snapshot", str(path)]), 1)
            analyze.assert_not_called()
            save.assert_not_called()

    def test_stale_preview_allowed_but_live_rejected(self):
        value = snapshot()
        value["created_at"] = (datetime.now(TAIPEI) - timedelta(hours=13)).isoformat()
        with self.assertRaises(ResearchError):
            validate(value)
        validate(value, historical=True)

    def test_tracking_promotes_observation_without_treating_missing_as_stop(self):
        previous = build_report(snapshot("2026-08-19", [stock(), stock("6672")]))
        result = build_report(snapshot("2026-08-20", [stock(ready=True)]), previous)
        self.assertEqual(result["baseline_date"], "2026-08-19")
        self.assertEqual(result["changes"][0]["kind"], "changed")
        missing = result["changes"][1]
        self.assertEqual(missing["kind"], "not_listed")
        self.assertIn("不能據此宣稱", missing["reason"])
        self.assertNotIn("6672", line_text(result))

    def test_support_turned_change_stays_observation(self):
        first = snapshot("2026-08-19")
        previous = build_report(first)
        current = snapshot("2026-08-20")
        current["response"]["items"][0]["lin_bojin"]["observations"][0]["turned"] = True
        result = build_report(current, previous)
        self.assertEqual(result["changes"][0]["kind"], "changed")
        self.assertEqual(result["stocks"][0]["state"], "observation")

    def test_first_run_has_no_invented_yesterday_and_no_account_data(self):
        result = build_report(snapshot())
        self.assertIsNone(result["baseline_date"])
        self.assertEqual(result["changes"], [])
        raw = json.dumps(result)
        self.assertNotIn("secret_account", raw)
        self.assertNotIn("suggested_shares", raw)
        self.assertEqual(result["stocks"][0]["eps"], 1.29)

    def test_same_day_and_different_version_never_become_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = build_report(snapshot("2026-08-19"))
            path = storage.save_report(first, tmp)
            self.assertTrue(path.exists())
            self.assertIsNone(storage.previous_report(first["profile"], first["as_of"], tmp))
            self.assertEqual(storage.previous_report(first["profile"], "2026-08-20", tmp)["as_of"], "2026-08-19")
            self.assertIsNone(storage.previous_report("another-version", "2026-08-20", tmp))

    def test_concurrent_same_profile_lock_rejected_and_released(self):
        with tempfile.TemporaryDirectory() as tmp:
            with storage.report_lock("p", "2026-08-19", tmp):
                with self.assertRaises(ResearchError):
                    with storage.report_lock("p", "2026-08-19", tmp):
                        pass
            with storage.report_lock("p", "2026-08-19", tmp):
                pass


class AgentToolTests(unittest.TestCase):
    def test_real_tool_loop_preserves_reasoning_and_validates_sources(self):
        report = build_report(snapshot())
        reasoning = {"type": "reasoning", "id": "r", "encrypted_content": "opaque"}
        request = Mock(side_effect=[completed([reasoning, call("get_market_context"), call("list_candidates")]),
                                    completed([call("get_stock_evidence", {"stock_id": "4979"})]), completed([answer()])])
        result = ai.analyze(report, "unused-key", request_fn=request)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(len(result["tool_trace"]), 3)
        self.assertEqual(result["usage"]["input_tokens"], 300)
        self.assertIn(reasoning, request.call_args.args[0]["input"])
        self.assertFalse(request.call_args.args[0]["store"])
        self.assertNotIn("unused-key", json.dumps(request.call_args_list, default=str))

    def test_unknown_tool_and_wrong_stock_are_rejected(self):
        tools = ai.ResearchTools(build_report(snapshot()))
        for name, args in (("send_line", {}), ("get_stock_evidence", {"stock_id": "0000"}), ("list_candidates", {"sql": "DELETE"})):
            with self.subTest(name=name), self.assertRaises(ResearchError):
                tools.call(name, args)

    def test_uninspected_stock_and_fabricated_evidence_rejected(self):
        tools = ai.ResearchTools(build_report(snapshot()))
        with self.assertRaises(ResearchError):
            ai.validate_notes({"notes": [note()]}, tools)
        tools.call("get_stock_evidence", {"stock_id": "4979"})
        invalid = note()
        invalid["evidence_ids"] = ["6672:signal"]
        with self.assertRaises(ResearchError):
            ai.validate_notes({"notes": [invalid]}, tools)

    def test_incomplete_and_runaway_tools_fail_safely(self):
        report = build_report(snapshot())
        with self.assertRaises(ResearchError):
            ai.analyze(report, "k", request_fn=Mock(return_value={"status": "incomplete"}))
        request = Mock(return_value=completed([call("get_market_context")]))
        with self.assertRaises(ResearchError):
            ai.analyze(report, "k", request_fn=request)
        self.assertEqual(request.call_count, ai.MAX_TURNS)

    def test_empty_candidates_never_spend_api(self):
        request = Mock()
        self.assertEqual(ai.analyze(build_report(snapshot(items=[])), "k", request_fn=request)["status"], "skipped")
        request.assert_not_called()


class CliAndNotificationTests(unittest.TestCase):
    def run_cli(self, tmp, args, value=None):
        source = Path(tmp) / "source.json"
        source.write_text(json.dumps(value or snapshot()), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return cli.main(["--snapshot", str(source), "--state-dir", str(Path(tmp) / "state"), *args])

    def test_dry_run_does_not_call_ai_save_or_read_key(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(cli.ai, "analyze") as analyze, \
                patch.object(cli.storage, "save_report") as save, patch("app.services.line_notify.environment_value", return_value="") as env:
            self.assertEqual(self.run_cli(tmp, ["--dry-run"]), 0)
            analyze.assert_not_called()
            save.assert_not_called()
            self.assertNotIn(("OPENAI_API_KEY",), [c.args for c in env.call_args_list])
            self.assertFalse((Path(tmp) / "state").exists())

    def test_ai_failure_still_saves_honest_rule_report(self):
        with tempfile.TemporaryDirectory() as tmp, patch("app.services.line_notify.environment_value", side_effect=lambda n: {
                "STOCK_AGENT_PROVIDER": "openai", "OPENAI_API_KEY": "configured"}.get(n, "")), \
                patch.object(cli.ai, "analyze", side_effect=ResearchError("OpenAI 呼叫失敗（HTTP 429）")):
            output = Path(tmp) / "result.json"
            self.assertEqual(self.run_cli(tmp, ["--output", str(output)]), 0)
            result = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(result["ai"]["status"], "failed")
            self.assertIn("規則報告", result["line_text"])
            self.assertNotIn("configured", output.read_text(encoding="utf-8"))

    def test_missing_api_key_saves_rule_report_without_api(self):
        with tempfile.TemporaryDirectory() as tmp, patch("app.services.line_notify.environment_value", side_effect=lambda n: "openai" if n == "STOCK_AGENT_PROVIDER" else ""), \
                patch.object(ai, "analyze") as analyze:
            output = Path(tmp) / "report.json"
            self.assertEqual(self.run_cli(tmp, ["--output", str(output)]), 0)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["ai"]["status"], "unconfigured")
            analyze.assert_not_called()

    def test_mocked_http401_response_body_never_exposes_key(self):
        from urllib.error import HTTPError
        opener = Mock(side_effect=HTTPError("https://api.openai.com/v1/responses", 401, "secret-key", {}, None))
        with self.assertRaises(ResearchError) as error:
            ai._request({"model": "test"}, "secret-key", opener=opener)
        self.assertIn("401", str(error.exception))
        self.assertNotIn("secret-key", str(error.exception))

    def test_same_day_same_facts_reuses_ai_with_new_snapshot_hash(self):
        with tempfile.TemporaryDirectory() as tmp, patch("app.services.line_notify.environment_value", side_effect=lambda n: {
                "STOCK_AGENT_PROVIDER": "openai", "OPENAI_API_KEY": "k"}.get(n, "")), \
                patch.object(cli.ai, "analyze", return_value={"status": "completed", "model": ai.DEFAULT_MODEL, "notes": [note()]}) as analyze:
            self.assertEqual(self.run_cli(tmp, []), 0)
            second = snapshot()
            output = Path(tmp) / "result.json"
            self.assertEqual(self.run_cli(tmp, ["--output", str(output)], second), 0)
            self.assertEqual(analyze.call_count, 1)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertTrue(report["ai_reused"])
            self.assertEqual(report["source_hash"], source_hash(second))

    def test_line_attachment_bound_to_exact_snapshot_and_utf16_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            value = snapshot()
            report = build_report(value)
            report["line_text"] = "研究🤖" * 1000
            path = Path(tmp) / "report.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            original = "原" * 4500
            result = notification.append_agent_report(original, path, value)
            self.assertTrue(result.startswith(original))
            self.assertLessEqual(len(result.encode("utf-16-le")) // 2, 4900)
            different = deepcopy(value)
            different["response"]["market"]["close"] = 1
            rejected = notification.append_agent_report("原日報", path, different)
            self.assertIn("附件不符", rejected)
            self.assertNotIn("研究🤖", rejected)

    def test_line_cli_attaches_report_but_keeps_existing_notification_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            value = snapshot()
            source = Path(tmp) / "source.json"
            source.write_text(json.dumps(value), encoding="utf-8")
            report = build_report(value)
            report["line_text"] = line_text(report)
            path = Path(tmp) / "report.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            with patch.object(notification.line_notify, "credentials", return_value=("test-token", "test-user")), \
                    patch.object(notification.line_notify, "send_once", return_value={"message": "mocked"}) as send, \
                    patch.object(digest, "render_digest", return_value="原策略日報"), contextlib.redirect_stdout(io.StringIO()):
                rc = notification.main(["--strategy", "lin_bojin", "--snapshot", str(source), "--agent-report", str(path)])
            self.assertEqual(rc, 0)
            self.assertEqual(send.call_args.args[0], f"daily/{value['requested_date']}/{digest.LIN_PROFILE}")
            self.assertIn("原策略日報", send.call_args.args[1])
            self.assertIn("盤後研究與觀察追蹤", send.call_args.args[1])


if __name__ == "__main__":
    unittest.main()
