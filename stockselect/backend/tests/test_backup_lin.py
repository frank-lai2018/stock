import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import backup_lin


class LedgerBackup(unittest.TestCase):
    def test_restore_and_failed_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            dest = base / "out"
            for name, tables in backup_lin.FILES.items():
                with closing(sqlite3.connect(base / name)) as db, db:
                    for table in tables:
                        db.execute(f"CREATE TABLE {table}(v TEXT)")
                        db.execute(f"INSERT INTO {table} VALUES ('original')")
            archive = backup_lin.snapshot(base, dest)
            with ZipFile(archive) as z:
                z.extractall(base / "restore")
            for name, tables in backup_lin.FILES.items():
                with closing(sqlite3.connect(base / "restore" / name)) as db:
                    for table in tables:
                        self.assertEqual(db.execute(f"SELECT v FROM {table}").fetchall(), [("original",)])
            (base / "lin_streams.sqlite3").unlink()
            with self.assertRaises(sqlite3.Error):
                backup_lin.snapshot(base, dest)
            self.assertEqual(list(dest.iterdir()), [archive])
