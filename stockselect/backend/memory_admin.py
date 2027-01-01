"""記憶體報價的增量安裝、免費報價自動抓取、批次更新與移機。預設讀專案根目錄 .env。"""
import argparse
from datetime import datetime
import hashlib
from pathlib import Path
import sys

from dotenv import dotenv_values
import psycopg2
from psycopg2 import sql
from psycopg2.extensions import parse_dsn

BACKEND = Path(__file__).resolve().parent
ROOT = BACKEND.parents[1]
sys.path.insert(0, str(ROOT))
import stock_paths

DEFAULT = stock_paths.setting("DATABASE_URL")
from app import db
from app.services import memory_fetch, memory_quotes as quotes


def ensure_env_settings(env_file=ROOT / ".env"):
    """換電腦或初始化時，若根目錄 .env 尚未包含記憶體設定則自動補上，不改動既有密碼與設定。"""
    if not env_file.is_file():
        return []
    text = env_file.read_text(encoding="utf-8-sig")
    existing = stock_paths.read_env(str(env_file))
    added = []
    lines = []
    if "MEMORY_INBOX_DIR" not in existing and "MEMORY_INBOX_DIR=" not in text:
        lines.extend([
            "# 記憶體報價 CSV 收件夾。留空＝STOCK_DATA_DIR 底下的 MemoryInbox",
            "MEMORY_INBOX_DIR=",
        ])
        added.append("MEMORY_INBOX_DIR")
    if "MEMORY_AUTO_FETCH" not in existing and "MEMORY_AUTO_FETCH=" not in text:
        lines.extend([
            "# 記憶體免費報價自動抓取：all（官方API＋公開網頁）、api（僅官方API）、web（僅公開網頁）、off（關閉）",
            "MEMORY_AUTO_FETCH=all",
        ])
        added.append("MEMORY_AUTO_FETCH")
    if lines:
        sep = "" if text.endswith("\n") else "\n"
        env_file.write_text(text + sep + "\n".join(lines) + "\n", encoding="utf-8")
    return added


def install(role):
    with db._wcursor() as cur:
        cur.execute((BACKEND.parent / "sql/memory_quote.sql").read_text(encoding="utf-8"))
        if role:
            cur.execute(sql.SQL("GRANT SELECT, INSERT ON public.memory_quote TO {}").format(sql.Identifier(role)))
        cur.execute("SELECT current_database() AS name")
        print("資料表已就緒", cur.fetchone()["name"], "／ 網站授權", role or "沿用現有權限")
    added = ensure_env_settings()
    if added:
        print("已寫入 .env 設定項", "、".join(added))
    quotes.INBOX.mkdir(parents=True, exist_ok=True)
    print("每晚掃描", quotes.INBOX, "／ 自動抓價模式", stock_paths.MEMORY_AUTO_FETCH)


def run_fetch(mode, *, dry_run=False, allow_source_switch=False, to_inbox=False):
    if to_inbox:
        collected = memory_fetch.collect_quotes(mode=mode)
        keys, latest, dates = memory_fetch._existing_state()
        accepted, skipped, notices = memory_fetch.filter_candidates(
            collected["items"], keys, latest, dates, allow_source_switch=allow_source_switch
        )
        out_path = None
        if accepted and not dry_run:
            quotes.INBOX.mkdir(parents=True, exist_ok=True)
            out_path = quotes.INBOX / f"auto_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            out_path.write_text("\ufeff" + memory_fetch.to_standard_csv(accepted), encoding="utf-8")
        report = {
            "mode": mode,
            "fetched": len(collected["items"]),
            "queued": len(accepted),
            "skipped": skipped,
            "file": str(out_path) if out_path else None,
            "sources": collected["sources"],
            "notices": notices,
            "errors": collected["errors"],
        }
        print("線上抓價轉收件夾", report)
        return report

    report = memory_fetch.sync_online(
        mode=mode,
        preview=dry_run,
        allow_source_switch=allow_source_switch,
    )
    print("線上抓價結果", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "status", "scan", "fetch", "export", "preview", "import", "verify"])
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--dsn", default=DEFAULT, help=argparse.SUPPRESS)
    parser.add_argument("--web-role", help="網站帳號，預設讀取 backend/.env")
    parser.add_argument(
        "--mode",
        choices=memory_fetch.MODES,
        default=stock_paths.MEMORY_AUTO_FETCH if stock_paths.MEMORY_AUTO_FETCH in memory_fetch.MODES else "all",
        help="自動抓價模式：all（官方API＋公開網頁）、api、web 或 off",
    )
    parser.add_argument("--dry-run", action="store_true", help="只預覽線上抓價結果，不寫入資料庫")
    parser.add_argument("--allow-source-switch", action="store_true", help="允許寫入不同口徑來源（如 CFM 覆蓋既有非 CFM 序列）")
    parser.add_argument("--to-inbox", action="store_true", help="將抓到的新報價存成標準 CSV 放入收件夾")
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
    if args.action == "fetch":
        if not db.query("SELECT to_regclass('public.memory_quote') AS t")[0]["t"]:
            sys.exit("尚未安裝記憶體報價資料表，請先執行 memory_admin.py init")
        report = run_fetch(
            "all" if args.mode == "off" else args.mode,
            dry_run=args.dry_run,
            allow_source_switch=args.allow_source_switch,
            to_inbox=args.to_inbox,
        )
        return int(report["fetched"] == 0 and bool(report["errors"]))
    if args.action == "scan":
        has_table = bool(db.query("SELECT to_regclass('public.memory_quote') AS t")[0]["t"])
        if not quotes.INBOX.is_dir() and not has_table:
            print("尚未安裝記憶體報價，略過掃描。啟用請執行 memory_admin.py init")
            return 0
        if has_table and args.mode != "off":
            run_fetch(args.mode, allow_source_switch=args.allow_source_switch)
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
