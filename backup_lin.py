"""Local, atomic, verified snapshots of the two live SQLite ledgers."""
from contextlib import closing
from datetime import datetime
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

SOURCE = Path(__file__).resolve().parent / "stockselect/backend/.local"
DEST = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "StockSelect/lin_backups"
FILES = {"lin_predictions.sqlite3": {"sessions", "snapshots", "slips"},
         "lin_streams.sqlite3": {"episodes"}}


def snapshot(source=SOURCE, dest=DEST):
    if not any((source / name).exists() for name in FILES):
        raise FileNotFoundError("找不到強哥對帳及直播帳本")
    dest.mkdir(parents=True, exist_ok=True)
    result = dest / datetime.now().strftime("lin_%Y%m%d_%H%M%S_%f.zip")
    with TemporaryDirectory(dir=dest) as tmp:
        archive = Path(tmp) / result.name
        with ZipFile(archive, "w", compression=ZIP_DEFLATED) as z:
            for name, expected in FILES.items():
                uri = (source / name).resolve().as_uri() + "?mode=ro"
                target = Path(tmp) / name
                with closing(sqlite3.connect(uri, uri=True)) as src, closing(sqlite3.connect(target)) as db:
                    src.backup(db)
                    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                    if not expected <= tables or db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                        raise ValueError(f"帳本檢查未通過 {name}")
                z.write(target, name)
        with ZipFile(archive) as z:
            if z.testzip() or set(z.namelist()) != set(FILES):
                raise ValueError("強哥備份壓縮檔檢查未通過")
        archive.replace(result)
    return result


if __name__ == "__main__":
    print("強哥帳本已備份", snapshot())
