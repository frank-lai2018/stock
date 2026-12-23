import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("load_to_db", ROOT / "load_to_db.py")
load_to_db = importlib.util.module_from_spec(spec)
spec.loader.exec_module(load_to_db)

CSV = """date,open,high,low,close,volume,amount,adj_open,adj_high,adj_low,adj_close,cumfactor
2026-10-28,10,11,9,10.5,"1,000",10500,5,5.5,4.5,5.25,0.5
bad-date,1,1,1,1,1,1,1,1,1,1,9
2026/10/29,10.5,12,10,11,2000,22000,5.25,6,5,5.5,
2026-10-30,11,11,11,11,--,,5.5,5.5,5.5,5.5,0.5
"""


class LoadPricesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        Path(self.folder, "1234_adj.csv").write_text(CSV, encoding="utf-8")

    def test_incremental_converts_new_rows_and_counts_history(self):
        rows, before = load_to_db.load_prices(self.folder, "1234", "上櫃", "2026-10-30")
        self.assertEqual(rows, [("1234", "2026-10-30", 11.0, 11.0, 11.0, 11.0, None, None, None,
                                 5.5, 5.5, 5.5, 5.5, 0.5)])
        self.assertEqual(before, (2, 0.5))  # 10/29 因子空白算 0；日期格式錯的列不算

    def test_full_load_converts_every_valid_row(self):
        rows, before = load_to_db.load_prices(self.folder, "1234", "上櫃")
        self.assertEqual(before, (0, 0.0))
        self.assertEqual([r[1] for r in rows], ["2026-10-28", "2026-10-29", "2026-10-30"])
        self.assertEqual(rows[0][6:8], (1_000_000, 10_500_000))  # 上櫃：張→股、千元→元
        self.assertIsNone(rows[1][13])

    def test_missing_file_has_no_rows(self):
        self.assertEqual(load_to_db.load_prices(self.folder, "9999", "上市", "2026-10-30"), ([], (0, 0.0)))

    def test_factor_change_triggers_full_reload(self):
        self.assertFalse(load_to_db.factor_changed((0, 0.0), None))
        self.assertFalse(load_to_db.factor_changed((2, 0.5), (2, 0.5 + 1e-9)))
        self.assertTrue(load_to_db.factor_changed((2, 0.5), (2, 0.6)))
        self.assertTrue(load_to_db.factor_changed((2, 0.5), (1, 0.5)))
        self.assertTrue(load_to_db.factor_changed((2, 0.5), None))  # DB 缺歷史列


if __name__ == "__main__":
    unittest.main()
