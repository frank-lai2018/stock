"""資料健康檢查的查詢。每一句最多等 3 秒，避免資料庫忙碌時拖住頁面。

table 和 column 直接放進 SQL，只能使用程式裡寫好的名稱。
"""
from .. import db


def price_counts(day):
    """day 和前 5 個交易日，上市、上櫃各有幾檔行情。"""
    return db.query(
        "WITH recent AS (SELECT trade_date FROM market_index WHERE index_id='TWSE' "
        "AND trade_date<%(d)s ORDER BY trade_date DESC LIMIT 5), "
        "dates AS (SELECT %(d)s::date AS trade_date UNION ALL SELECT trade_date FROM recent) "
        "SELECT p.trade_date, CASE WHEN s.market LIKE '上市%%' THEN '上市' ELSE '上櫃' END AS market,"
        " count(*) AS n FROM dates JOIN price_daily p USING (trade_date) JOIN stock s USING (stock_id) "
        "WHERE s.security_type='stock' AND s.market IN ('上市','上市臺灣創新板','上櫃') "
        "AND p.adj_close>0 GROUP BY p.trade_date,2", {"d": day}, timeout_ms=3000)


def latest(table, column, twse_only=False):
    """資料表的最新日期；資料表還沒建立或沒有資料時是 None。twse_only 只看加權指數。"""
    if not db.query("SELECT to_regclass(%(t)s) AS t", {"t": table}, timeout_ms=3000)[0]["t"]:
        return None
    where = " WHERE index_id='TWSE'" if twse_only else ""
    rows = db.query(f"SELECT {column} AS d FROM {table}{where} ORDER BY {column} DESC LIMIT 1", timeout_ms=3000)
    return rows[0]["d"] if rows else None


def coverage(table, column, day):
    """day 那一期有幾檔股票（主動 ETF 持股則是幾檔 ETF）。"""
    key = "etf_id" if table == "etf_snapshot" else "stock_id"
    return db.query(f"SELECT count(DISTINCT {key})::int AS n FROM {table} WHERE {column}=%(d)s",
                    {"d": day}, timeout_ms=3000)[0]["n"]
