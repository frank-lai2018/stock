import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import auth, memory_quotes as quotes
from app.routers import memory


HEADER = ",".join(quotes.FIELDS[:-1]) + "\n"
QUOTE = 'slc_1,spot,2025-01-05,2025-01-06 14:40,3.335,"來源, 中文",https://example.com,歷史\n'


class MemoryQuotesTest(unittest.TestCase):
    def test_catalog_and_duplicate_lines(self):
        self.assertEqual(len(quotes.GROUPS), 8)
        self.assertEqual(len(quotes.SERIES), 15)
        self.assertEqual({s for _, _, codes in quotes.GROUPS for s in codes}, set(quotes.ROLES))
        row, = quotes.parse_csv("\ufeff" + HEADER + QUOTE * 2)
        self.assertFalse(row[4])
        self.assertEqual(row[6], "來源, 中文")
        self.assertEqual(str(row[5]), "3.335")
        with self.assertRaisesRegex(ValueError, "不同內容"):
            quotes.parse_csv(HEADER + QUOTE + QUOTE.replace("3.335", "3.336"))

    def test_reject_bad_data_before_writing(self):
        for old, replacement in [
            ("3.335", "NaN"), ("3.335", "0"), ("3.335", "1e5"), ("3.335", "0.0123456"),
            ("2025-01-06 14:40", "2025-01-04"), ("2025-01-06", "2999-01-06"),
            ("slc_1", "other"), ("spot", "outlook"), ("spot", "estimate"),
            ("歷史", "=1+2"), ("https://example.com", "javascript:alert(1)"),
            ("https://example.com", "https://user:pwd@example.com"),
        ]:
            with self.subTest(replacement=replacement), self.assertRaisesRegex(ValueError, "第 3 列"):
                quotes.parse_csv(HEADER + QUOTE + QUOTE.replace(old, replacement))

    def test_outlook_is_never_a_quote(self):
        row, = quotes.parse_csv(HEADER + "nor_256,outlook,2025-01-01,2025-01-02,,觀察,,預估區間\n")
        self.assertIsNone(row[5])
        self.assertTrue(row[4])
        with self.assertRaises(ValueError):
            quotes.parse_csv(HEADER + "nor_256,outlook,2025-01-01,2025-01-02,,觀察,,\n")

    def test_backup_retains_original_time(self):
        raw, = quotes.parse_csv(HEADER + QUOTE)
        with patch.object(quotes.db, "query", return_value=[dict(zip(quotes.COLUMNS.split(","), raw))]):
            backup = quotes.export_csv()
        self.assertEqual(quotes.parse_csv(backup, restore=True), [raw])
        with self.assertRaisesRegex(ValueError, "移機"):
            quotes.parse_csv(backup)

    def test_scan_archives_only_good_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "good.csv").write_text(HEADER + QUOTE, encoding="utf-8")
            (root / "bad.csv").write_text("incorrect", encoding="utf-8")
            with patch.object(quotes, "save", return_value=dict(new=1, skipped=0)) as save:
                result = quotes.scan(root)
                save.assert_called_once()
            self.assertEqual(len(result["errors"]), 1)
            self.assertTrue((root / "bad.csv").exists())
            self.assertEqual(len(list((root / "done").glob("*good.csv"))), 1)

    def test_writes_need_admin_and_default_to_preview(self):
        app = FastAPI()
        app.include_router(memory.router)
        client = TestClient(app)
        with patch.object(quotes, "save", return_value={"new": 1}) as save:
            for user, code in [(None, 401), ({"role": "user"}, 403)]:
                app.dependency_overrides[auth.optional_auth] = lambda: user
                self.assertEqual(client.post("/api/memory/import", json={"content": HEADER + QUOTE}).status_code, code)
                self.assertEqual(client.post("/api/memory/scan").status_code, code)
            save.assert_not_called()
            app.dependency_overrides[auth.optional_auth] = lambda: {"role": "admin"}
            self.assertEqual(client.post("/api/memory/import", json={"content": HEADER + QUOTE}).status_code, 200)
            self.assertTrue(save.call_args.args[1])
            self.assertEqual(client.post("/api/memory/import", json={"content": "bad"}).status_code, 422)

    def test_missing_tables_give_setup_message(self):
        with patch.object(quotes.db, "query", side_effect=[[{"t": None}], [dict.fromkeys(["stock","prices","inst","revenue"])]]):
            board = memory.dashboard()
        self.assertIn("init", board["setup"])
        self.assertFalse(board["history"])
        self.assertEqual(len(board["missing"]), 4)
