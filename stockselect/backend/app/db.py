"""PostgreSQL 連線池 + 唯讀查詢輔助（psycopg2）。"""
from contextlib import contextmanager
import random
import time
from threading import BoundedSemaphore, Lock

from psycopg2 import errors
from psycopg2.extras import RealDictCursor, execute_values
from psycopg2.pool import ThreadedConnectionPool

from .config import DATABASE_URL

_pool = None
_pool_lock = Lock()
_slots = BoundedSemaphore(8)


def _get_pool():
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                if not DATABASE_URL:
                    raise RuntimeError("DATABASE_URL 未設定（請填 backend/.env）")
                _pool = ThreadedConnectionPool(1, 8, dsn=DATABASE_URL, connect_timeout=10)
    return _pool


@contextmanager
def _connection():
    if not _slots.acquire(timeout=15):
        raise TimeoutError("資料庫忙碌，請稍後重試")
    pool, conn = None, None
    try:
        pool = _get_pool()
        conn = pool.getconn()
        yield conn
    finally:
        if conn is not None:
            pool.putconn(conn)
        _slots.release()


@contextmanager
def _cursor():
    with _connection() as conn:
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                yield cur
        finally:
            conn.rollback()        # 查詢失敗也不能把中止交易留回連線池


def query(sql, params=None, timeout_ms=None):
    """執行唯讀查詢，回傳 list[dict]。params 用具名參數 %(key)s。"""
    with _cursor() as cur:
        if timeout_ms is not None:
            cur.execute("SELECT set_config('statement_timeout', %s, true)", (str(int(timeout_ms)),))
        cur.execute(sql, params or {})
        return cur.fetchall()


@contextmanager
def _wcursor():
    with _connection() as conn:
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                yield cur
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def execute(sql, params=None, returning=False):
    """執行寫入（INSERT/UPDATE/DELETE），commit。returning=True 時回傳 RETURNING 結果。"""
    with _wcursor() as cur:
        cur.execute(sql, params or {})
        if returning:
            return cur.fetchall()
        return cur.rowcount


def execute_many(sql, rows, template=None, page_size=1000, advisory_lock=None, deadlock_retries=0):
    """批次寫入（psycopg2 execute_values）。sql 內含一個 %s 佔位，rows 為 tuple 序列。
    大量 INSERT 用此比逐筆 execute 快很多。advisory_lock 可讓共用資源的寫入在交易期間序列化；
    deadlock_retries 只重試 PostgreSQL 40P01，且每次都從全新的交易開始。回傳寫入筆數。"""
    if not rows:
        return 0
    for attempt in range(deadlock_retries + 1):
        try:
            with _wcursor() as cur:
                if advisory_lock is not None:
                    cur.execute("SELECT pg_advisory_xact_lock(%s)", (int(advisory_lock),))
                execute_values(cur, sql, rows, template=template, page_size=page_size)
                return len(rows)
        except errors.DeadlockDetected:
            if attempt >= deadlock_retries:
                raise
            time.sleep(0.05 * (2 ** attempt) + random.uniform(0, 0.05))
