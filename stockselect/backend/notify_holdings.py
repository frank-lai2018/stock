"""持股診斷（LINE）：每個交易日晚上檢查交易帳上每一筆還沒賣的買進，自成一則，不和其他通知放在一起。

規則和兩份選股日報的出場條件相同：成交價下 8% 停損、收盤低於 50 日線、第 60 個交易日到期。
和強哥規則的賣出提醒（notify_lin_exits.py）是不同的規則，兩邊各自計算。
nightly.py 最後才發這一則。手上沒有股票、休市，或行情還沒更新到當天時不發。只讀資料庫；盤後檢查，不是盤中監控。

    python notify_holdings.py --dry-run [--date 2026-12-24]   # 只預覽；日期可以是過去任何一個交易日
    python notify_holdings.py                                 # 當天才會發，同一天只發一次
"""
import argparse
import os
import sys
from datetime import date, datetime, timedelta, timezone

from app.services import line_notify, notification_calendar

TAIPEI = timezone(timedelta(hours=8))


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(description="持股診斷 LINE 推播")
    ap.add_argument("--dsn", default="")
    ap.add_argument("--date", help="檢查日期 YYYY-MM-DD，預設今天；不是今天時只能搭配 --dry-run")
    ap.add_argument("--dry-run", action="store_true", help="只預覽，不發 LINE")
    args = ap.parse_args(argv)
    if args.dsn:
        os.environ["DATABASE_URL"] = args.dsn
    try:
        today = datetime.now(TAIPEI).date()
        day = date.fromisoformat(args.date) if args.date else today
        auth = None if args.dry_run else line_notify.credentials()
        if not args.dry_run and auth is None:
            print("未設定 LINE 環境變數，略過通知。")
            return 0
        if not args.dry_run and day != today:
            print("歷史或未來日期，略過 LINE 推播。")
            return 0
        from app import db       # 連線字串設定好以後才能載入
        from app.services.decision import decision_digest as digest
        if db.query("SELECT max(trade_date) AS d FROM price_daily WHERE trade_date<=%(d)s", {"d": day})[0]["d"] != day:
            closed = notification_calendar.closed_reason(day)
            print(f"{closed}，今天不發持股診斷。" if closed else "行情還沒有更新到今天，不發持股診斷；資料補上以後，當天可以再執行一次。")
            return 0 if closed else 2
        checks = digest.load_holding_checks(day)
        if not checks:
            print("交易帳上沒有還沒賣的股票，不發持股診斷。")
            return 0
        text = digest.render_holdings(checks, day)
        if args.dry_run:
            print("[預覽：未推播]\n" + text)
        else:
            print(line_notify.send_once(f"holdings/{day}", text, auth=auth)["message"])
        return 0
    except line_notify.NotificationError as exc:
        print("LINE 通知：" + str(exc), file=sys.stderr)
        return 1
    except Exception as exc:                # 不回顯內容，避免把連線字串或持股印進日誌
        print(f"LINE 通知：處理失敗（{type(exc).__name__}），持股診斷沒有發出。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
