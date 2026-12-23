"""跟電腦有關的路徑：.env 解析、取值順序、BAT 與 Python 讀到相同的值，以及程式沒有再寫死磁碟代號。"""
import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import stock_paths

# 中文註解、中文與空白路徑、引號、等號旁有空白、密碼特殊字元
ENV = r"""# 這台電腦的設定，中文註解不可以吃掉下一行
STOCK_DATA_DIR=D:\股票 資料\data
# 備份最好在另一顆硬碟
STOCK_BACKUP_DIR="D:\backup\new"
# 許功蓋
STOCK_PYTHON = C:\Users\王小明\Python 3\python.exe
STOCK_PG_BIN=
DATABASE_URL=postgresql://postgres:p%40s&s^w!d=1#x@localhost:5432/twstock
"""
VALUES = {
    "STOCK_DATA_DIR": r"D:\股票 資料\data",
    "STOCK_BACKUP_DIR": r"D:\backup\new",
    "STOCK_PYTHON": r"C:\Users\王小明\Python 3\python.exe",
    "DATABASE_URL": "postgresql://postgres:p%40s&s^w!d=1#x@localhost:5432/twstock",
}
FORMATS = {"LF": ENV.encode(), "CRLF": ENV.replace("\n", "\r\n").encode(), "BOM": ENV.encode("utf-8-sig")}


class StockPathsTest(unittest.TestCase):
    def test_env_file_formats(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ".env"
            self.assertEqual(stock_paths.read_env(path), {})
            for name, content in FORMATS.items():
                with self.subTest(name):
                    path.write_bytes(content)
                    self.assertEqual({k: v for k, v in stock_paths.read_env(path).items() if v}, VALUES)

    def test_environment_then_file_then_default(self):
        with patch.dict(stock_paths.FILE, {"STOCK_X": "file"}, clear=True), patch.dict(os.environ, {"STOCK_X": "env"}):
            self.assertEqual(stock_paths.setting("STOCK_X", "default"), "env")
            os.environ["STOCK_X"] = ""
            self.assertEqual(stock_paths.setting("STOCK_X", "default"), "file")
            self.assertEqual(stock_paths.setting("STOCK_Y", "default"), "default")

    def test_relative_folder_is_under_project(self):
        with patch.dict(stock_paths.FILE, {"STOCK_X": "rclone", "STOCK_Y": ""}, clear=True):
            self.assertEqual(stock_paths.folder("STOCK_X"), os.path.join(str(ROOT), "rclone"))
            self.assertEqual(stock_paths.folder("STOCK_Y"), "")

    @unittest.skipUnless(os.name == "nt", "BAT 只在 Windows 執行")
    def test_bat_reads_the_same_values(self):
        def run(command, env):          # 獨立主控台：chcp 會影響同一主控台的其他行程，平行測試會互相干擾
            return subprocess.run(f'cmd /d /c "{command}"', env=env, capture_output=True, encoding="utf-8",
                                  errors="replace", creationflags=subprocess.CREATE_NO_WINDOW).stdout

        clean = {k: v for k, v in os.environ.items() if not k.startswith("STOCK_") and k != "DATABASE_URL"}
        with tempfile.TemporaryDirectory() as folder:
            bat = shutil.copy(ROOT / "load_env.bat", folder)
            for name, content in FORMATS.items():
                (Path(folder) / ".env").write_bytes(content)
                for codepage in (950, 65001):
                    with self.subTest(name, codepage=codepage):
                        out = run(f'chcp {codepage} >nul & call "{bat}" & set', clean)
                        seen = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
                        self.assertEqual({k: seen.get(k) for k in VALUES}, VALUES)
            out = run(f'call "{bat}" & set STOCK_', {**clean, "STOCK_DATA_DIR": r"X:\env"})
            self.assertIn("STOCK_DATA_DIR=X:\\env\n", out)          # 既有環境變數優先，和 stock_paths.py 一致

    def test_no_hardcoded_drive_letters(self):
        """新程式要用 stock_paths 的常數；只有 stock_paths.py 可以保留預設磁碟。"""
        drive = re.compile(r"[A-Za-z]:[\\/]")
        found = []
        for base in (ROOT, ROOT / "us_stock", ROOT / "agent", ROOT / "stockselect/backend",
                     ROOT / "stockselect/backend/app", ROOT / "stockselect/backend/app/routers"):
            for path in base.glob("*.py"):
                source = path.read_text(encoding="utf-8-sig")
                if path.name == "stock_paths.py" or not drive.search(source):
                    continue
                found += [f"{path.relative_to(ROOT)}:{node.lineno} {node.value}" for node in ast.walk(ast.parse(source))
                          if isinstance(node, ast.Constant) and isinstance(node.value, str) and drive.match(node.value)]
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
