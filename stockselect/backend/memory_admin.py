"""記憶體報價的增量安裝、批次更新與移機。預設讀專案根目錄 .env 的 DATABASE_URL。"""
import argparse
import hashlib
from pathlib import Path
import sys

from dotenv import dotenv_values
import psycopg2
from psycopg2 import sql
from psycopg2.extensions import parse_dsn

BACKEND = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND.parents[1]))
import stock_paths

DEFAULT = stock_paths.setting("DATABASE_URL")
from app import db, memory_quotes as quotes


def install(role):
    with db._wcursor() as cur:
        cur.execute((BACKEND.parent / "sql/memory_quote.sql").read_text(encoding="utf-8"))
        if role:
            cur.execute(sql.SQL("GRANT SELECT, INSERT ON public.memory_quote TO {}").format(sql.Identifier(role)))
        cur.execute("SELECT current_database() AS name")
        print("資料表已就緒", cur.fetchone()["name"], "／ 網站授權", role or "沿用現有權限")
    quotes.INBOX.mkdir(parents=True, exist_ok=True)
    print("每晚掃描", quotes.INBOX)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "status", "scan", "export", "preview", "import", "verify"])
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--dsn", default=DEFAULT, help=argparse.SUPPRESS)
    parser.add_argument("--web-role", help="網站帳號，預設讀取 backend/.env")
    args = parser.parse_args()
    if args.action in ("export", "preview", "import", "verify") and not args.file:
        parser.error("請指定 CSV 路徑")
    if not args.dsn:
        parser.error("請在根目錄 .env 設定 DATABASE_URL")
    db.DATABASE_URL = args.dsn
    if args.action == "init":
        web = dotenv_values(BACKEND / ".env").get("DATABASE_URL")
        if not args.web_role and web:
            target, api = parse_dsn(args.dsn), parse_dsn(web)
            if target.get("dbname") != api.get("dbname"):
                parser.error("根目錄與 backend/.env 指向不同資料庫，請先檢查設定")
        install(args.web_role or (parse_dsn(web).get("user") if web else None))
    if args.action == "scan":
        if not quotes.INBOX.is_dir() and not db.query("SELECT to_regclass('public.memory_quote') AS t")[0]["t"]:
            print("尚未安裝記憶體報價，略過掃描。啟用請執行 memory_admin.py init")
            return 0
        result = quotes.scan()
        print(result)
        return int(bool(result["errors"]))
    if args.action in ("preview", "import", "verify"):
        rows = quotes.parse_csv(args.file.read_text(encoding="utf-8-sig"), restore=True)
        stats = quotes.save(rows, preview=args.action != "import")
        print(stats)
        if args.action == "verify":
            if stats["new"]:
                raise ValueError("目標庫缺少資料，請先匯入")
            print("核對通過，所有來源報價及其公布版本皆已存在")
        if args.action == "preview":
            return 0
    content = quotes.export_csv()
    if args.action == "export":
        with args.file.open("x", encoding="utf-8-sig", newline="") as stream:
            stream.write(content)
        print("已匯出", args.file)
    print("總版本數", content.count("\n")-1, "／ SHA256", hashlib.sha256(content.encode()).hexdigest())
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except psycopg2.Error as exc:
        sys.exit(f"資料庫操作失敗（{type(exc).__name__}），請確認連線、init 與權限")
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
