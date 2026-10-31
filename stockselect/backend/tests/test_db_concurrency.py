"""選用的真實PG並行回歸測試：只使用隨機命名的測試表，結束即清除。"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import os
import threading
import time
import unittest
from unittest.mock import patch
import uuid

import psycopg2
from psycopg2 import sql
from psycopg2.extras import execute_values
from psycopg2.pool import ThreadedConnectionPool
from app import db


@unittest.skipUnless(os.environ.get("STOCKSELECT_TEST_DSN"), "需明確設定STOCKSELECT_TEST_DSN才執行PG並行測試")
class PostgreSQLConcurrencyTest(unittest.TestCase):
    def test_reversed_batches_are_serialized_before_the_first_row_lock(self):
        dsn=os.environ["STOCKSELECT_TEST_DSN"]
        table="codex_concurrency_test_"+uuid.uuid4().hex[:12]
        pool=ThreadedConnectionPool(1,2,dsn=dsn)
        with closing(psycopg2.connect(dsn)) as conn:
            conn.autocommit=True
            with conn.cursor() as cur:
                cur.execute(sql.SQL("CREATE TABLE {}(id integer PRIMARY KEY,value integer NOT NULL)").format(sql.Identifier(table)))
                cur.execute(sql.SQL("INSERT INTO {} VALUES(1,0),(2,0)").format(sql.Identifier(table)))
            try:
                barrier=threading.Barrier(2)
                statement=sql.SQL("UPDATE {} d SET value=d.value+v.delta FROM (VALUES %s) v(id,delta) WHERE d.id=v.id").format(sql.Identifier(table)).as_string(conn)
                def interleave(cur,query,rows,template=None,page_size=1):
                    for row in rows:
                        execute_values(cur,query,[row],template=template,page_size=1)
                        time.sleep(.02)
                def writer(rows):
                    barrier.wait(timeout=5)
                    return db.execute_many(statement,rows,page_size=1,advisory_lock=731_904_221,deadlock_retries=0)
                with patch.object(db,"_get_pool",return_value=pool),patch.object(db,"execute_values",side_effect=interleave):
                    with ThreadPoolExecutor(max_workers=2) as executor:
                        a=executor.submit(writer,[(1,1),(2,1)])
                        b=executor.submit(writer,[(2,1),(1,1)])
                        self.assertEqual(a.result(timeout=10),2)
                        self.assertEqual(b.result(timeout=10),2)
                with conn.cursor() as cur:
                    cur.execute(sql.SQL("SELECT value FROM {} ORDER BY id").format(sql.Identifier(table)))
                    self.assertEqual(cur.fetchall(),[(2,),(2,)])
            finally:
                pool.closeall()
                with conn.cursor() as cur:
                    cur.execute(sql.SQL("DROP TABLE {}").format(sql.Identifier(table)))


if __name__=="__main__":
    unittest.main()
