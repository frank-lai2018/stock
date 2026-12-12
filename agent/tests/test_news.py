from copy import deepcopy
from datetime import datetime, timedelta
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from agent import cli, codex_ai, news, storage
from agent.research import ResearchError, TAIPEI, build_report, markdown
from test_agent import snapshot, note
from test_codex import environment


NOW = datetime(2026, 11, 29, 10, tzinfo=TAIPEI)
URL = "https://money.udn.com/money/story/123/456"


def events():
    return [{"type": "item.completed", "item": {"type": "web_search", "query": "4979 華星光 新聞",
             "action": {"type": "search"}, "results": [{"ref_id": "turn0search0", "url": URL,
             "title": "華星光消息", "snippet": "2026-11-28 媒體報導，細節仍待公告。"}]}}]


def groups():
    return [{"stock_id": "4979", "window_days": 7, "status": "found", "items": [{
        "source_ref": "turn0search0", "url": URL, "published_date": "2026-11-28", "kind": "report",
        "summary": "據報導出現新消息，仍待核對公告。", "relevance": "僅屬最新資訊補充，原訊號仍待確認。", "watch_for": "核對公司公告。"}]}]


def validate(value=None, trace=None):
    return news.validate(groups() if value is None else value, [note()], events() if trace is None else trace,
                         searched_at=NOW.isoformat(), as_of="2026-11-27")


def ai_result():
    return {"status": "completed", "provider": "codex", "model": codex_ai.DEFAULT_MODEL,
            "analysis_version": codex_ai.ANALYSIS_VERSION, "notes": [note()], "news": validate()}


class NewsValidationTests(unittest.TestCase):
    def test_real_source_url_and_market_date_are_preserved(self):
        result = validate()
        item = result["stocks"][0]["items"][0]
        self.assertEqual(item["title"], "華星光消息")
        self.assertEqual(item["url"], URL)
        self.assertTrue(item["after_market_date"])
        self.assertEqual(item["coverage"], "search_excerpt")
        self.assertEqual(result["market_as_of"], "2026-11-27")
        self.assertEqual(result["search_trace"][0]["query"], "4979 華星光 新聞")

    def test_fabricated_source_mismatched_url_old_and_future_dates_are_dropped(self):
        for field, value in (("source_ref", "invented"), ("url", "https://example.com/fabricated"),
                             ("url", "javascript:alert(1)"), ("url", "http://127.0.0.1/private"),
                             ("published_date", "2026-11-30"), ("published_date", "2026-10-01"),
                             ("published_date", "yesterday"), ("summary", "")):
            with self.subTest(field=field, value=value):
                value_groups = groups()
                value_groups[0]["items"][0][field] = value
                result = validate(value_groups)
                self.assertEqual(result["rejected_items"], 1)
                self.assertEqual(result["stocks"][0]["status"], "partial")
                self.assertFalse(result["stocks"][0]["items"])

    def test_unknown_dates_are_explicit_and_not_treated_as_market_day_facts(self):
        value = groups()
        value[0]["items"][0]["published_date"] = None
        item = validate(value)["stocks"][0]["items"][0]
        self.assertIsNone(item["published_date"])
        self.assertIsNone(item["after_market_date"])

    def test_no_search_or_wrong_stock_and_empty_selection_are_rejected(self):
        with self.assertRaises(ResearchError):
            validate(trace=[])
        value = groups()
        value[0]["stock_id"] = "2330"
        with self.assertRaises(ResearchError):
            validate(value)
        with self.assertRaises(ResearchError):
            news.validate([], [], events(), searched_at=NOW.isoformat(), as_of="2026-11-27")

    def test_missing_news_differs_from_unavailable_and_invalid(self):
        for status in ("no_recent", "unavailable"):
            value = [{"stock_id": "4979", "window_days": 30, "status": status, "items": []}]
            result = validate(value)
            self.assertEqual(result["stocks"][0]["status"], status)
            self.assertEqual(result["status"], "completed" if status == "no_recent" else "partial")

    def test_canonical_urls_remove_tracking_and_duplicates(self):
        value = groups()
        duplicate = deepcopy(value[0]["items"][0])
        duplicate["url"] += "?utm_source=copy#fragment"
        value[0]["items"].append(duplicate)
        result = validate(value)
        self.assertEqual(len(result["stocks"][0]["items"]), 1)
        self.assertEqual(result["rejected_items"], 1)

    def test_cache_expires_at_one_hour_new_day_or_partial_results(self):
        result = ai_result()
        self.assertTrue(news.cache_valid(result, requested=True, now=NOW + timedelta(minutes=59)))
        self.assertFalse(news.cache_valid(result, requested=True, now=NOW + timedelta(hours=1)))
        self.assertFalse(news.cache_valid(result, requested=True, now=NOW - timedelta(seconds=1)))
        result["news"]["searched_at"] = NOW.replace(hour=23, minute=55).isoformat()
        self.assertFalse(news.cache_valid(result, requested=True, now=NOW.replace(hour=23, minute=55) + timedelta(minutes=10)))
        result["news"]["status"] = "partial"
        self.assertFalse(news.cache_valid(result, requested=True, now=NOW))
        self.assertFalse(news.cache_valid(result, requested=False, now=NOW))

    def test_refresh_mode_change_and_old_pipeline_do_not_reuse_news(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(news, "cache_valid", return_value=True), \
                patch.object(codex_ai, "analyze", side_effect=lambda *a, **k: ai_result()) as analyze:
            first = cli.generate_report(snapshot(), state_dir=folder, use_ai=True, environment=environment())
            storage.save_report(first, folder)
            cached = cli.generate_report(snapshot(), state_dir=folder, use_ai=True, environment=environment())
            self.assertTrue(cached["ai_reused"])
            refreshed = cli.generate_report(snapshot(), state_dir=folder, use_ai=True, environment=environment(), refresh_news=True)
            self.assertNotIn("ai_reused", refreshed)
            first["ai"].pop("analysis_version")
            storage.save_report(first, folder)
            cli.generate_report(snapshot(), state_dir=folder, use_ai=True, environment=environment())
            self.assertEqual(analyze.call_count, 3)
        self.assertFalse(news.cache_valid(ai_result(), requested=False))

    def test_markdown_keeps_news_links_and_timestamps(self):
        report = build_report(snapshot())
        report["ai"] = ai_result()
        text = markdown(report)
        self.assertIn(URL, text)
        self.assertIn(NOW.isoformat(), text)
        self.assertIn("行情日後消息", text)

    def test_live_search_is_enabled_and_sources_are_bound_in_codex_path(self):
        seen = {}

        def run(command, **kwargs):
            if "login" in command:
                return subprocess.CompletedProcess(command, 0, "Logged in using ChatGPT", "")
            seen.update(command=command, **kwargs)
            value = groups()
            value[0]["items"][0]["published_date"] = datetime.now(TAIPEI).date().isoformat()
            payload = {"notes": [note()], "news": value}
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(payload), encoding="utf-8")
            output = events() + [{"type": "turn.completed", "usage": {"input_tokens": 123}}]
            return subprocess.CompletedProcess(command, 0, "\n".join(json.dumps(x) for x in output), "")

        with patch.object(codex_ai, "find_codex", return_value="codex.exe"), patch.object(codex_ai, "_run", side_effect=run):
            result = codex_ai.analyze(build_report(snapshot()))
        self.assertEqual(result["news"]["status"], "completed")
        self.assertIn('web_search="live"', seen["command"])
        self.assertEqual(seen["timeout"], codex_ai.NEWS_TIMEOUT_SECONDS)
        self.assertEqual(result["news"]["stocks"][0]["items"][0]["url"], URL)


if __name__ == "__main__":
    unittest.main()
