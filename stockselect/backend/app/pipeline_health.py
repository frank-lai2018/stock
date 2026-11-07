"""唯讀資料健康檢查。低頻資料分別顯示涵蓋率，不冒充每日最新資料。"""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
import json
from statistics import median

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


def expected_day(now, actual=None):
    """只使用本機已取得的休市表；不在GET發出網路請求或寫快取。"""
    holidays = {}
    try:
        cached = json.loads((LOCAL_DIR / "holiday_schedule.json").read_text(encoding="utf-8"))
        if isinstance(cached, dict) and isinstance(cached.get("holidays"), dict):
            holidays = cached["holidays"]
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


def decision_health(scan, now=None):
    """即時新倉門檻。每次取用掃描快照時重查，歷史回測不經此處。"""
    expected = expected_day(now or datetime.now(ZoneInfo("Asia/Taipei")))
    health = {**scan.get("data_health", {}), "expected_date": expected.isoformat()}
    as_of = scan.get("as_of")
    if not as_of or str(as_of) < expected.isoformat():
        health.update(healthy=False, reason=f"行情落後：應有 {expected}，目前 {as_of or '無資料'}，暫停新倉")
    elif health.get("healthy") is True:
        try:
            rows = db.query(
                "WITH recent AS (SELECT trade_date FROM market_index WHERE index_id='TWSE' "
                "AND trade_date<%(d)s ORDER BY trade_date DESC LIMIT 5), "
                "dates AS (SELECT %(d)s::date AS trade_date UNION ALL SELECT trade_date FROM recent) "
                "SELECT p.trade_date, CASE WHEN s.market LIKE '上市%%' THEN '上市' ELSE '上櫃' END AS market,"
                " count(*) AS n FROM dates JOIN price_daily p USING (trade_date) JOIN stock s USING (stock_id) "
                "WHERE s.security_type='stock' AND s.market IN ('上市','上市臺灣創新板','上櫃') "
                "AND p.adj_close>0 GROUP BY p.trade_date,2", {"d": as_of}, timeout_ms=3000)
        except Exception:
            health.update(healthy=False, reason="無法查核上市及上櫃行情涵蓋率，暫停新倉")
        else:
            coverage = []
            for market in ("上市", "上櫃"):
                counts = {str(row["trade_date"]): row["n"] for row in rows if row["market"] == market}
                current = counts.pop(str(as_of), 0)
                baseline = median(counts.values()) if len(counts) >= 3 else 0
                coverage.append({"market": market, "count": current, "baseline": baseline,
                                 "ratio": round(current / baseline * 100, 1) if baseline else None,
                                 "ok": bool(baseline and current >= baseline * 0.95)})
            health["coverage"] = coverage
            incomplete = [row["market"] for row in coverage if not row["ok"]]
            if incomplete:
                health.update(healthy=False, reason=f"{'、'.join(incomplete)}行情涵蓋率不足或缺少比較基準，暫停新倉")
    else:
        health.update(healthy=False, reason=health.get("reason") or "選股快照尚未就緒，暫停新倉")
    return {**scan, "data_health": health}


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
