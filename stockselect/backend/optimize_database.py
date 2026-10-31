"""選股查詢索引與快照安全替換；--apply 才執行，--rebuild 比對新舊值相同才切換。"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from app.config import DATABASE_URL

INDEXES = [
    ("idx_margin_date_stock", "margin_trading", "trade_date,stock_id"),
    ("idx_valuation_date_stock", "valuation_daily", "trade_date,stock_id"),
    ("idx_shareholding_date", "shareholding", "trade_date"),
    ("idx_decision_pending_version", "decision_signal_log", "model_version,observed_date,stock_id,strategy",
     " WHERE outcome_status='pending'"),
]


def benchmark(cur):
    queries = {
        "融資最新日": "SELECT max(trade_date) FROM margin_trading",
        "估值最新日": "SELECT max(trade_date) FROM valuation_daily",
        "外資最新日": "SELECT max(trade_date) FROM shareholding",
        "最新外資持股": "SELECT s.stock_id,x.* FROM stock s JOIN LATERAL "
        "(SELECT foreign_ratio,shares_issued FROM shareholding h WHERE h.stock_id=s.stock_id ORDER BY trade_date DESC LIMIT 1) x ON TRUE",
    }
    result = {}
    for label, sql in queries.items():
        started = time.monotonic()
        cur.execute("EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) " + sql)
        plan = cur.fetchone()[0][0]
        result[label] = {"execution_ms": plan["Execution Time"], "planning_ms": plan["Planning Time"],
                         "wall_seconds": round(time.monotonic()-started, 3), "plan": plan["Plan"]["Node Type"]}
    return result


def rebuild(conn):
    from psycopg2 import sql as sql_builder
    source = Path(__file__).resolve().parents[1] / "sql" / "mv_stock_snapshot.sql"
    sql = source.read_text(encoding="utf-8")
    select = sql.split("CREATE MATERIALIZED VIEW mv_stock_snapshot AS", 1)[1].split("CREATE UNIQUE INDEX", 1)[0].strip().rstrip(";")
    build = "mv_stock_snapshot_build"
    previous = "mv_stock_snapshot_previous_" + datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    created = False
    with conn.cursor() as c:
        c.execute("SELECT count(*) FROM pg_depend d JOIN pg_rewrite w ON w.oid=d.objid "
                  "WHERE d.refobjid='mv_stock_snapshot'::regclass AND d.classid='pg_rewrite'::regclass "
                  "AND w.ev_class<>'mv_stock_snapshot'::regclass")
        if c.fetchone()[0]:
            raise RuntimeError("另有資料庫視圖相依於快照；需先遷移相依關係，不直接交換OID")
        c.execute("SELECT indexname FROM pg_indexes WHERE schemaname='public' AND tablename='mv_stock_snapshot'")
        old_indexes = [row[0] for row in c.fetchall()]
        c.execute("SELECT CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END,a.privilege_type "
                  "FROM pg_class r CROSS JOIN LATERAL aclexplode(coalesce(r.relacl,acldefault('r',r.relowner))) a "
                  "WHERE r.oid='mv_stock_snapshot'::regclass")
        grants = c.fetchall()
        c.execute("SELECT to_regclass(%s)", (build,))
        if c.fetchone()[0]:
            raise RuntimeError("已有快照建置表，請確認上次作業後再重跑")
        try:
            started = time.monotonic()
            c.execute(f"CREATE MATERIALIZED VIEW {build} AS " + select)
            created = True
            build_seconds = round(time.monotonic()-started, 3)
            c.execute(f"CREATE UNIQUE INDEX ON {build}(stock_id)")
            for col in ("in_universe", "trend_template", "vcp", "mf_accumulate", "mf_distribute", "renko_dir"):
                c.execute(f"CREATE INDEX ON {build}({col})")
            for role, privilege in grants:
                c.execute(sql_builder.SQL("GRANT {} ON {} TO {}").format(sql_builder.SQL(privilege),
                    sql_builder.Identifier(build), sql_builder.SQL("PUBLIC") if role == "PUBLIC" else sql_builder.Identifier(role)))
            c.execute(f"SELECT count(*) FROM ((TABLE mv_stock_snapshot EXCEPT ALL TABLE {build}) "
                      f"UNION ALL (TABLE {build} EXCEPT ALL TABLE mv_stock_snapshot)) d")
            different = c.fetchone()[0]
            if different:
                raise RuntimeError(f"新舊快照有 {different} 列差異；保留原快照，需先檢查資料更新或規則差異")
            conn.autocommit = False
            try:
                c.execute("SET LOCAL lock_timeout='5s'")
                for i, index in enumerate(old_indexes):
                    c.execute(sql_builder.SQL("ALTER INDEX {} RENAME TO {}").format(
                        sql_builder.Identifier(index),sql_builder.Identifier(previous + "_idx_" + str(i))))
                c.execute(f"ALTER MATERIALIZED VIEW mv_stock_snapshot RENAME TO {previous}")
                c.execute(f"ALTER MATERIALIZED VIEW {build} RENAME TO mv_stock_snapshot")
                conn.commit()
                created = False
            except BaseException:
                conn.rollback()
                raise
            finally:
                conn.autocommit = True
            return {"build_seconds": build_seconds, "different_rows": different, "previous_view": previous}
        finally:
            if created:
                c.execute(f"DROP MATERIALIZED VIEW {build}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--rebuild", action="store_true", help="先刷新舊快照，再以新SQL建旁表，比對相同才切換")
    parser.add_argument("--report", default=".local/database_optimization.json")
    args = parser.parse_args()
    if not args.apply:
        print("將以CONCURRENTLY建立日期與pending索引；--apply --rebuild 可驗證並安全替換快照")
        return
    import psycopg2
    conn = psycopg2.connect(DATABASE_URL, connect_timeout=10)
    conn.autocommit = True
    report = {"computed_at": datetime.now(timezone.utc).isoformat()}
    try:
        with conn.cursor() as c:
            c.execute("SET statement_timeout='10min'")
            report["before"] = benchmark(c)
            for name, table, columns, *condition in INDEXES:
                c.execute(f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {name} ON {table}({columns})" + (condition[0] if condition else ""))
                c.execute(f"ANALYZE {table}")
            report["after"] = benchmark(c)
            if args.rebuild:
                started = time.monotonic()
                c.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY mv_stock_snapshot")
                report["old_refresh_seconds"] = round(time.monotonic()-started, 3)
        if args.rebuild:
            report["snapshot"] = rebuild(conn)
        target = Path(args.report)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
