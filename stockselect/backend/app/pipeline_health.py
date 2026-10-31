"""唯讀資料健康檢查。低頻資料分別顯示涵蓋率，不冒充每日最新資料。"""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
import json

from . import db, pipeline_monitor
from .line_notify import LOCAL_DIR
from .scan_cache import ScanCache
from .notification_calendar import confirmed_closures

_cache = ScanCache(ttl=30, max_entries=1)
DAILY = [("股價", "price_daily", "trade_date"), ("加權指數", "market_index", "trade_date"),
         ("法人", "inst_trades", "trade_date"), ("融資融券", "margin_trading", "trade_date"),
         ("估值", "valuation_daily", "trade_date"), ("選股快照", "mv_stock_snapshot", "as_of_date"),
         ("族群熱度", "theme_daily", "trade_date")]
LOW = [("集保", "shareholding_dist", "data_date", 14),
       ("月營收", "monthly_revenue", "revenue_month", 75),
       ("季報", "fundamentals_quarterly", "period_date", 200),
       ("主動ETF持股", "etf_snapshot", "as_of", 7)]


def expected_day(now, actual):
    """只使用本機已取得的休市表；不在GET發出網路請求或寫快取。"""
    holidays = {}
    try:
        cached = json.loads((LOCAL_DIR / "holiday_schedule.json").read_text(encoding="utf-8"))
        if cached.get("year") == now.year:
            holidays = cached.get("holidays", {})
    except (OSError, ValueError, TypeError):
        pass
    holidays.update(confirmed_closures())
    d = now.date() if now.time() >= time(20) else now.date() - timedelta(days=1)
    for _ in range(20):
        if d.weekday() < 5 and d.isoformat() not in holidays:
            break
        d -= timedelta(days=1)
    # 沒有臨時停市公告時，顯示待確認，避免把資料庫自洽誤判成當日完整。
    return d


def _latest(table, column, index_id=None):
    if not db.query("SELECT to_regclass(%(t)s) AS t", {"t": table}, timeout_ms=3000)[0]["t"]:
        return None
    where = " WHERE index_id='TWSE'" if index_id else ""
    rows = db.query(f"SELECT {column} AS d FROM {table}{where} ORDER BY {column} DESC LIMIT 1", timeout_ms=3000)
    return rows[0]["d"] if rows else None


def inspect():
    now = datetime.now(ZoneInfo("Asia/Taipei"))
    rows = []
    actual = None
    for label, table, column in DAILY:
        try:
            latest = _latest(table, column, table == "market_index")
            if table == "price_daily":
                actual = latest
            rows.append({"label": label, "table": table, "latest": latest, "frequency": "daily"})
        except Exception:
            rows.append({"label": label, "table": table, "latest": None, "frequency": "daily", "error": "查詢失敗或逾時"})
    expected = expected_day(now, actual)
    for r in rows:
        r["status"] = "missing" if r["latest"] is None else ("ok" if r["latest"] >= expected else "needs_check")
    for label, table, column, max_age in LOW:
        try:
            latest = _latest(table, column)
            coverage = None
            if latest is not None:
                key = "etf_id" if table == "etf_snapshot" else "stock_id"
                coverage = db.query(f"SELECT count(DISTINCT {key})::int AS n FROM {table} WHERE {column}=%(d)s",
                                    {"d": latest}, timeout_ms=3000)[0]["n"]
            rows.append({"label": label, "table": table, "latest": latest, "frequency": "periodic",
                         "coverage": coverage,
                         "status": "missing" if latest is None else ("ok" if (now.date()-latest).days <= max_age else "needs_check")})
        except Exception:
            rows.append({"label": label, "table": table, "latest": None, "frequency": "periodic", "status": "unknown", "error": "查詢失敗或逾時"})
    core_ok = all(r["status"] == "ok" for r in rows if r["frequency"] == "daily")
    try:
        runs = pipeline_monitor.recent()
    except Exception:
        runs = []
    return {"ok": core_ok, "checked_at": now, "expected_date": expected, "data": rows, "runs": runs,
            "note": "臨時停市未在本機休市表時標示待確認；未記錄的舊nightly不推定成功"}


def status():
    return _cache.get(inspect)
