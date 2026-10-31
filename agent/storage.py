"""本機 SQLite 以策略版本與行情日隔離；重跑不會把當日當作前日。"""
from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3

from . import VERSION
from .research import ResearchError, markdown

LOCAL_DIR = Path(__file__).resolve().parent / ".local"


@contextmanager
def _connect(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(directory / "research.sqlite3", timeout=10)) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS reports (version TEXT, profile TEXT, as_of TEXT, data TEXT NOT NULL, "
                     "PRIMARY KEY(version,profile,as_of))")
        conn.commit()
        yield conn


@contextmanager
def report_lock(profile, as_of, directory=LOCAL_DIR):
    """行程退出時由 OS 釋放鎖，防止同日同策略並行重複呼叫 API。"""
    import hashlib
    import os
    folder = Path(directory) / "locks"
    folder.mkdir(parents=True, exist_ok=True)
    tag = hashlib.sha256(f"{VERSION}/{profile}/{as_of}".encode()).hexdigest()
    with (folder / (tag + ".lock")).open("a+b") as handle:
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ResearchError("另一個行程正在處理本日同策略研究，請稍後重試") from None
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _read_report(profile, as_of, *, previous, directory):
    path = Path(directory) / "research.sqlite3"
    if not path.exists():
        return None
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)) as conn:
        comparison = "<" if previous else "="
        row = conn.execute(f"SELECT data FROM reports WHERE version=? AND profile=? AND as_of{comparison}? "
                           "ORDER BY as_of DESC LIMIT 1", (VERSION, profile, as_of)).fetchone()
        return json.loads(row[0]) if row else None


def previous_report(profile, as_of, directory=LOCAL_DIR):
    return _read_report(profile, as_of, previous=True, directory=directory)


def same_day_report(profile, as_of, directory=LOCAL_DIR):
    return _read_report(profile, as_of, previous=False, directory=directory)


def latest_report(profile, directory=LOCAL_DIR):
    return _read_report(profile, "9999-12-31", previous=True, directory=directory)


def save_report(report, directory=LOCAL_DIR):
    directory = Path(directory)
    encoded = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    with _connect(directory) as conn:
        conn.execute("INSERT OR REPLACE INTO reports VALUES (?,?,?,?)", (VERSION, report["profile"], report["as_of"], encoded))
        conn.commit()
    # 日期與固定 profile 摘要作檔名，不接受股票／模型文字作路徑。
    import hashlib
    tag = hashlib.sha256(report["profile"].encode()).hexdigest()[:10]
    folder = directory / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    stem = folder / f"{report['as_of']}-{tag}"
    for suffix, content in ((".json", encoded), (".md", markdown(report))):
        target = stem.with_suffix(suffix)
        temp = target.with_suffix(suffix + ".tmp")
        temp.write_text(content, encoding="utf-8")
        temp.replace(target)
    return stem.with_suffix(".md")
