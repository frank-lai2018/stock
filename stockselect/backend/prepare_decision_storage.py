"""部署時／nightly前執行的決策表遷移；API查詢不再自動建表。"""
import argparse
from pathlib import Path

from dotenv import dotenv_values
from psycopg2 import sql
from psycopg2.extensions import parse_dsn

from app import db
from app.services.decision import decision_snapshots
from app.strategies import decision_center


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reader-role", default="", help="另外授予新表SELECT的API角色；預設讀backend/.env")
    args = parser.parse_args()
    decision_center.ensure_tables()
    decision_snapshots.prepare()
    role = args.reader_role
    if not role:
        value = dotenv_values(Path(__file__).resolve().parent / ".env").get("DATABASE_URL")
        if value:
            role = parse_dsn(value).get("user")
    if role:
        with db._wcursor() as cur:
            cur.execute(sql.SQL("GRANT SELECT ON decision_capture,decision_scan_snapshot,decision_signal_log,mv_stock_snapshot TO {}").format(sql.Identifier(role)))
    print("決策資料表與模型／個人配置儲存已就緒；讀取權限已設定")


if __name__ == "__main__":
    main()
