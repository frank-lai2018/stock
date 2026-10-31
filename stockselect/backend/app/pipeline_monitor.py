"""夜間工作執行帳；使用本機 SQLite，PostgreSQL故障時仍能記下失敗。"""
from contextlib import closing, contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
import json
import re
import sqlite3
import time

PATH = Path(__file__).resolve().parents[1] / ".local" / "pipeline.sqlite3"
_active = ContextVar("nightly_journal", default=None)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def redact(value):
    return re.sub(r"postgres(?:ql)?://[^\s]+", "[已隱藏連線字串]", str(value))[-500:]


class Journal:
    def __init__(self, requested_date, path=PATH):
        self.path, self.requested_date = Path(path), str(requested_date)
        self.run_id = None

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=5)) as connection:
            with connection:
                yield connection

    def start(self):
        with self.connect() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS pipeline_run (
                    id INTEGER PRIMARY KEY, requested_date TEXT NOT NULL, started_at TEXT NOT NULL,
                    finished_at TEXT, status TEXT NOT NULL, details TEXT);
                CREATE TABLE IF NOT EXISTS pipeline_step (
                    id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, name TEXT NOT NULL, started_at TEXT NOT NULL,
                    finished_at TEXT, duration_seconds REAL, returncode INTEGER, status TEXT NOT NULL, error TEXT);
            """)
            self.run_id = c.execute("INSERT INTO pipeline_run(requested_date,started_at,status) VALUES(?,?,?)",
                                    (self.requested_date, stamp(), "running")).lastrowid
        return self

    @contextmanager
    def step(self, name):
        started = time.monotonic()
        with self.connect() as c:
            sid = c.execute("INSERT INTO pipeline_step(run_id,name,started_at,status) VALUES(?,?,?,?)",
                            (self.run_id, name, stamp(), "running")).lastrowid
        outcome = {"returncode": 0, "error": None}
        try:
            yield outcome
        except BaseException as exc:
            outcome.update(returncode=1, error=redact(exc))
            raise
        finally:
            rc = outcome["returncode"]
            with self.connect() as c:
                c.execute("UPDATE pipeline_step SET finished_at=?,duration_seconds=?,returncode=?,status=?,error=? WHERE id=?",
                          (stamp(), round(time.monotonic()-started, 3), rc, "success" if rc == 0 else "failed",
                           redact(outcome["error"]) if outcome["error"] else (None if rc == 0 else f"子程序回傳 {rc}"), sid))

    def finish(self, results=None, error=None):
        with self.connect() as c:
            failed = c.execute("SELECT count(*) FROM pipeline_step WHERE run_id=? AND status<>'success'", (self.run_id,)).fetchone()[0]
            c.execute("UPDATE pipeline_run SET finished_at=?,status=?,details=? WHERE id=?",
                      (stamp(), "failed" if failed or error else "success",
                       json.dumps({"results": results or [], "error": redact(error) if error else None}, ensure_ascii=False), self.run_id))


@contextmanager
def recording(requested_date, path=PATH):
    journal = Journal(requested_date, path).start()
    token = _active.set(journal)
    try:
        yield journal
    except BaseException as exc:
        journal.finish(error=exc)
        raise
    finally:
        _active.reset(token)


@contextmanager
def track(name):
    journal = _active.get()
    if journal is None:
        yield {"returncode": 0, "error": None}
    else:
        with journal.step(name) as result:
            yield result


def recent(limit=10, path=PATH):
    path = Path(path)
    if not path.exists():
        return []
    # 查詢連不存在的檔案都不建立。
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)) as c:
        c.row_factory = sqlite3.Row
        runs = [dict(r) for r in c.execute("SELECT * FROM pipeline_run ORDER BY id DESC LIMIT ?", (min(max(limit, 1), 50),))]
        for run in runs:
            run["steps"] = [dict(r) for r in c.execute("SELECT * FROM pipeline_step WHERE run_id=? ORDER BY id", (run["id"],))]
            run["scope"] = "manual_check" if any("/bootstrap" in s["name"] for s in run["steps"]) else "nightly"
        return runs
