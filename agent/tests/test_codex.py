import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from agent import ai, cli, codex_ai, storage
from agent.research import ResearchError, build_report
from test_agent import snapshot, note


def environment(**values):
    return Mock(environment_value=lambda name: values.get(name, ""))


class CodexTests(unittest.TestCase):
    def test_default_uses_account_without_reading_api_key(self):
        env = Mock()
        env.environment_value.side_effect = lambda name: "secret" if name == "OPENAI_API_KEY" else ""
        with tempfile.TemporaryDirectory() as folder, patch.object(codex_ai, "analyze", return_value={
                "status": "completed", "provider": "codex", "model": codex_ai.DEFAULT_MODEL, "notes": [note()]
        }) as account, patch.object(ai, "analyze") as api:
            report = cli.generate_report(snapshot(), state_dir=folder, use_ai=True, environment=env)
        account.assert_called_once()
        api.assert_not_called()
        self.assertNotIn(("OPENAI_API_KEY",), [c.args for c in env.environment_value.call_args_list])
        self.assertEqual(report["ai"]["provider"], "codex")

    def test_account_failure_keeps_rule_report_without_api_fallback(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(codex_ai, "analyze", side_effect=ResearchError("帳號額度不足")), \
                patch.object(ai, "analyze") as api:
            report = cli.generate_report(snapshot(), state_dir=folder, use_ai=True, environment=environment())
        self.assertEqual(report["ai"]["status"], "failed")
        self.assertTrue(report["stocks"])
        self.assertIn("規則報告", report["ai"]["message"])
        api.assert_not_called()

    def test_cache_is_separate_for_account_and_api(self):
        with tempfile.TemporaryDirectory() as folder:
            report = build_report(snapshot())
            report["ai"] = {"status": "completed", "provider": "openai", "model": codex_ai.DEFAULT_MODEL, "notes": []}
            storage.save_report(report, folder)
            with patch.object(codex_ai, "analyze", return_value={"status": "completed", "provider": "codex",
                                                                 "model": codex_ai.DEFAULT_MODEL, "notes": [note()],
                                                                 "analysis_version": codex_ai.ANALYSIS_VERSION,
                                                                 "news": {"status": "disabled"}}) as account:
                first = cli.generate_report(snapshot(), state_dir=folder, use_ai=True, environment=environment(), search_news=False)
                self.assertNotIn("ai_reused", first)
                storage.save_report(first, folder)
                second = cli.generate_report(snapshot(), state_dir=folder, use_ai=True, environment=environment(), search_news=False)
                self.assertTrue(second["ai_reused"])
                account.assert_called_once()

    def test_environment_excludes_api_keys_and_parent_session(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "secret", "OPENAI_BASE_URL": "custom",
                                     "CODEX_API_KEY": "secret", "CODEX_THREAD_ID": "parent",
                                     "CODEX_HOME": "login-home", "PATH": "binary-path"}, clear=True):
            self.assertEqual(codex_ai._environment(), {"CODEX_HOME": "login-home", "PATH": "binary-path"})

    def test_api_login_is_rejected_before_inference(self):
        run = Mock(return_value=subprocess.CompletedProcess([], 0, "", "Logged in using an API key"))
        with patch.object(codex_ai, "find_codex", return_value="codex.exe"), patch.object(codex_ai, "_run", run):
            with self.assertRaisesRegex(ResearchError, "ChatGPT"):
                codex_ai.analyze(build_report(snapshot()))
        self.assertEqual(run.call_count, 1)

    def test_structured_account_result_uses_only_bounded_facts(self):
        seen = {}

        def run(command, **kwargs):
            if "login" in command:
                return subprocess.CompletedProcess(command, 0, "", "Logged in using ChatGPT")
            seen.update(command=command, **kwargs)
            output = Path(command[command.index("--output-last-message") + 1])
            output.write_text(json.dumps({"notes": [note()]}), encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, json.dumps({"type": "turn.completed", "usage": {"input_tokens": 123}}), "")

        with patch.object(codex_ai, "find_codex", return_value="codex.exe"), patch.object(codex_ai, "_run", side_effect=run):
            result = codex_ai.analyze(build_report(snapshot()), search_news=False)
        self.assertEqual(result["billing"], "chatgpt_account")
        self.assertEqual(result["notes"], [note()])
        self.assertEqual(result["usage"]["input_tokens"], 123)
        self.assertIn('forced_login_method="chatgpt"', seen["command"])
        self.assertIn("--ignore-user-config", seen["command"])
        self.assertIn("features.shell_tool=false", seen["command"])
        self.assertIn("features.apps=false", seen["command"])
        self.assertNotIn("secret_account", seen["prompt"])
        self.assertNotIn("suggested_shares", seen["prompt"])
        self.assertEqual(seen["command"][-1], "-")

    def test_bad_evidence_and_failed_execution_are_not_accepted(self):
        def run(command, **kwargs):
            if "login" in command:
                return subprocess.CompletedProcess(command, 0, "Logged in using ChatGPT", "")
            if failure:
                return subprocess.CompletedProcess(command, 1, "", "secret-credentials")
            value = note()
            value["evidence_ids"] = ["invented"]
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps({"notes": [value]}), encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, "", "")

        for failure in (False, True):
            with self.subTest(failure=failure), patch.object(codex_ai, "find_codex", return_value="codex.exe"), \
                    patch.object(codex_ai, "_run", side_effect=run), self.assertRaises(ResearchError) as caught:
                codex_ai.analyze(build_report(snapshot()))
            self.assertNotIn("secret-credentials", str(caught.exception))

    def test_timeout_is_safe_and_empty_candidates_skip_cli(self):
        with patch.object(codex_ai.subprocess, "run", side_effect=subprocess.TimeoutExpired("secret", 1)):
            with self.assertRaisesRegex(ResearchError, "逾時"):
                codex_ai._run(["codex.exe"], cwd=".", env={})
        with patch.object(codex_ai, "find_codex") as find:
            self.assertEqual(codex_ai.analyze(build_report(snapshot(items=[])))["status"], "skipped")
            find.assert_not_called()


if __name__ == "__main__":
    unittest.main()
