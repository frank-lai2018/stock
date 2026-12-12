from threading import Event
import unittest
from unittest.mock import Mock, patch

from agent.service import AgentRunner, check_data_ready, manual_research
from agent import web
from agent.research import ResearchError
from fastapi import HTTPException
from pydantic import ValidationError


class ManualAgentTests(unittest.TestCase):
    def test_reading_status_or_existing_report_never_starts_worker(self):
        worker = Mock()
        previous = {"as_of": "2026-10-15"}
        latest = Mock(return_value=previous)
        runner = AgentRunner(worker=worker, latest=latest)
        first = runner.status()
        self.assertEqual(first["status"], "idle")
        self.assertEqual(first["report"], previous)
        first["report"]["as_of"] = "changed"
        self.assertEqual(runner.status()["report"], previous)
        worker.assert_not_called()
        latest.assert_called_once()

    def test_only_start_runs_worker_and_duplicate_click_cannot_start_twice(self):
        started, release, finished = Event(), Event(), Event()

        def worker(use_ai, search_news=True, refresh_news=False):
            started.set()
            release.wait(2)
            finished.set()
            return {"as_of": "2026-10-15", "ai": {"status": "disabled"}}

        fake_worker = Mock(side_effect=worker)
        runner = AgentRunner(worker=fake_worker, latest=Mock(return_value=None))
        self.assertEqual(runner.start()["status"], "running")
        self.assertTrue(started.wait(1))
        with self.assertRaises(ResearchError):
            runner.start(use_ai=True)
        fake_worker.assert_called_once_with(False, search_news=True, refresh_news=False)
        release.set()
        self.assertTrue(finished.wait(2))

    def test_research_failure_message_is_safe_and_can_retry(self):
        runner = AgentRunner(worker=Mock(side_effect=RuntimeError("secret-dsn")), latest=lambda: None)
        runner._run(False)
        self.assertEqual(runner.status()["status"], "failed")
        self.assertNotIn("secret-dsn", runner.status()["message"])
        runner.worker = Mock(return_value={"ai": {"status": "failed"}})
        runner._run(True)
        self.assertEqual(runner.status()["status"], "completed")
        self.assertIn("規則報告", runner.status()["message"])

    def test_ai_is_opt_in_and_payload_is_strict(self):
        self.assertFalse(web.RunRequest().use_ai)
        self.assertTrue(web.RunRequest().search_news)
        self.assertTrue(web.RunRequest(use_ai=True).use_ai)
        for payload in ({"use_ai": "true"}, {"use_ai": False, "auto_run": True},
                        {"use_ai": True, "search_news": "true"}, {"refresh_news": True},
                        {"use_ai": True, "search_news": False, "refresh_news": True}):
            with self.assertRaises(ValidationError):
                web.RunRequest(**payload)

    def test_get_route_never_starts_and_post_forwards_explicit_mode(self):
        runner = Mock()
        with patch.object(web, "runner", runner):
            web.agent_status()
            runner.status.assert_called_once()
            runner.start.assert_not_called()
            web.run_agent(web.RunRequest())
            runner.start.assert_called_once_with(use_ai=False, search_news=True, refresh_news=False)
            runner.start.reset_mock()
            web.run_agent(web.RunRequest(use_ai=True, refresh_news=True))
            runner.start.assert_called_once_with(use_ai=True, search_news=True, refresh_news=True)
            runner.start.side_effect = ResearchError("busy")
            with self.assertRaises(HTTPException) as exc:
                web.run_agent(web.RunRequest(use_ai=True))
            self.assertEqual(exc.exception.status_code, 409)
        methods = {route.path: route.methods for route in web.router.routes}
        self.assertEqual(methods["/api/agent/status"], {"GET"})
        self.assertEqual(methods["/api/agent/run"], {"POST"})

    def test_manual_worker_health_gate_prevents_ai_and_history_writes(self):
        digest = Mock()
        value = {"response": {"as_of": "2026-10-15"}}
        with patch("agent.service.backend_modules", return_value=(digest, Mock())), \
                patch("agent.service.check_data_ready"), \
                patch("agent.service.read_snapshot", return_value=value), \
                patch("agent.service.validate_snapshot", side_effect=ResearchError("資料未更新")), \
                patch("agent.service.generate_report") as generate, patch("agent.service.storage.save_report") as save:
            with self.assertRaises(ResearchError):
                manual_research(True)
            generate.assert_not_called()
            save.assert_not_called()

    def test_stale_snapshot_rejected_before_market_scan(self):
        row = {"latest": "2026-10-16", "snapshot_min": "2026-10-15", "snapshot_max": "2026-10-15", "candidates": 800}
        with patch("app.db.query", return_value=[row]), patch("agent.service.backend_modules", return_value=(Mock(), Mock())), \
                patch("agent.service.read_snapshot") as scan:
            with self.assertRaises(ResearchError) as error:
                manual_research(False)
            self.assertIn("2026-10-16", str(error.exception))
            self.assertIn("2026-10-15", str(error.exception))
            scan.assert_not_called()
        row.update(snapshot_min="2026-10-16", snapshot_max="2026-10-16")
        with patch("app.db.query", return_value=[row]):
            check_data_ready()


if __name__ == "__main__":
    unittest.main()
