"""LINE 通知的本機紀錄（.local/line_notifications.sqlite3）：防止重複發送的紀錄，以及網頁上的總開關。

發通知的程式在設定好資料庫連線之前就會載入這個檔案，所以不能使用 config 和 db。
"""
from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3

from ..paths import LOCAL_DIR

STATE = LOCAL_DIR / "line_notifications.sqlite3"


@contextmanager
def opened(path=None):
    """開啟紀錄檔；沒有 commit 的修改在離開時取消。"""
    path = Path(path or STATE)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE IF NOT EXISTS notifications ("
                     "recipient_hash TEXT NOT NULL, event_key TEXT NOT NULL, payload TEXT NOT NULL,"
                     "retry_key TEXT NOT NULL, status TEXT NOT NULL, started_at REAL NOT NULL,"
                     "lease_until REAL NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0,"
                     "last_error TEXT, accepted_at REAL, PRIMARY KEY(recipient_hash,event_key))")
        conn.execute("CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL)")
        conn.commit()
        yield conn


# ---- 總開關 ----
def switch(path=None):
    """on 或 off；沒有設定過時是 None。"""
    with opened(path) as conn:
        row = conn.execute("SELECT value FROM settings WHERE name='switch'").fetchone()
    return row["value"] if row else None


def set_switch(value, path=None):
    with opened(path) as conn:
        conn.execute("INSERT OR REPLACE INTO settings VALUES ('switch',?)", (value,))
        conn.commit()


# ---- 發送紀錄：同一位收件人、同一個事件只有一筆 ----
def lock(conn):
    """鎖定紀錄檔直到 commit，避免兩個程式同時發送同一則。"""
    conn.execute("BEGIN IMMEDIATE")


def find(conn, recipient, event_key):
    return conn.execute("SELECT * FROM notifications WHERE recipient_hash=? AND event_key=?",
                        (recipient, event_key)).fetchone()


def add(conn, recipient, event_key, payload, retry_key, started_at, lease_until):
    """新增一筆發送中的紀錄。"""
    conn.execute("INSERT INTO notifications "
                 "(recipient_hash,event_key,payload,retry_key,status,started_at,lease_until) "
                 "VALUES (?,?,?,?,?,?,?)", (recipient, event_key, payload, retry_key,
                                          "sending", started_at, lease_until))


def resume(conn, recipient, event_key, lease_until):
    """上次沒有發成功，沿用原本的內容和 retry_key 再發一次。"""
    conn.execute("UPDATE notifications SET status='sending', lease_until=? "
                 "WHERE recipient_hash=? AND event_key=?", (lease_until, recipient, event_key))


def count_attempt(conn, recipient, event_key):
    conn.execute("UPDATE notifications SET attempts=attempts+1 WHERE recipient_hash=? AND event_key=?",
                 (recipient, event_key))


def accept(conn, recipient, event_key, accepted_at):
    conn.execute("UPDATE notifications SET status='accepted', accepted_at=?, lease_until=0,"
                 "last_error=NULL WHERE recipient_hash=? AND event_key=?",
                 (accepted_at, recipient, event_key))


def fail(conn, recipient, event_key, error):
    conn.execute("UPDATE notifications SET status='failed', last_error=?, lease_until=0 "
                 "WHERE recipient_hash=? AND event_key=?", (error, recipient, event_key))
