"""波段成本：計算用的價量、法人和股數變動，以及每晚算好的最新結果（wave_cost_state）。"""
from .. import db

SCHEMA = """CREATE TABLE IF NOT EXISTS wave_cost_state (
    stock_id VARCHAR(16) PRIMARY KEY,
    as_of DATE NOT NULL,
    close NUMERIC(12,4),
    adj_close NUMERIC(12,4),
    trust_cost NUMERIC(12,4),
    trust_adj_cost NUMERIC(12,4),
    trust_lots NUMERIC(14,2),
    trust_gap_pct NUMERIC(10,4),
    trust_rising BOOLEAN,
    foreign_cost NUMERIC(12,4),
    foreign_adj_cost NUMERIC(12,4),
    foreign_lots NUMERIC(14,2),
    foreign_gap_pct NUMERIC(10,4),
    foreign_rising BOOLEAN,
    avwap NUMERIC(12,4),
    avwap_adj NUMERIC(12,4),
    avwap_anchor_date DATE,
    avwap_days SMALLINT,
    avwap_gap_pct NUMERIC(10,4),
    updated_at TIMESTAMP
)"""


def ensure_table():
    """由 wave_cost_etl.py 呼叫；網頁查詢不建立資料表。"""
    db.execute(SCHEMA)
    db.execute("CREATE INDEX IF NOT EXISTS idx_wave_cost_as_of ON wave_cost_state (as_of)")


def states(stock_ids):
    """每檔最新的波段成本；資料表還沒建立時是空的。"""
    if db.query("SELECT to_regclass('public.wave_cost_state') AS t")[0]["t"] is None:
        return []
    return db.query("SELECT * FROM wave_cost_state WHERE stock_id = ANY(%(ids)s)", {"ids": stock_ids})


def share_ratios(stock_ids, start_date, end_date):
    """除權、分割、減資的股數倍數；日期是 None 或空的表示不限。"""
    conds = ["stock_id = ANY(%(ids)s)", "share_ratio IS NOT NULL", "share_ratio > 0", "share_ratio <> 1"]
    params = {"ids": stock_ids}
    if start_date:
        conds.append("action_date >= %(s)s")
        params["s"] = start_date
    if end_date:
        conds.append("action_date <= %(e)s")
        params["e"] = end_date
    return db.query(
        "SELECT stock_id, action_date, share_ratio FROM corp_action WHERE " + " AND ".join(conds),
        params,
    )


def last_bars(stock_ids, limit, start_date, end_date):
    """每檔最近 limit 根價量和三大法人，由舊到新；有 end_date 時只找 start_date 到 end_date 之間的。"""
    params = {"ids": stock_ids, "n": limit}
    end_cond = ""
    if end_date:
        end_cond = " AND p.trade_date BETWEEN %(floor_d)s AND %(e)s"
        params["floor_d"] = start_date
        params["e"] = end_date
    return db.query(
        "SELECT stock_id, trade_date, open, high, low, close, adj_open, adj_high, adj_low, adj_close, "
        "volume, amount, trust_net, foreign_net, foreign_dealer_net FROM ("
        "  SELECT p.stock_id, p.trade_date, p.open, p.high, p.low, p.close, "
        "         p.adj_open, p.adj_high, p.adj_low, p.adj_close, p.volume, p.amount, "
        "         i.trust_net, i.foreign_net, i.foreign_dealer_net, "
        "         row_number() OVER (PARTITION BY p.stock_id ORDER BY p.trade_date DESC) AS rn "
        "  FROM price_daily p "
        "  LEFT JOIN inst_trades i ON i.stock_id = p.stock_id AND i.trade_date = p.trade_date "
        f"  WHERE p.stock_id = ANY(%(ids)s) AND p.adj_close IS NOT NULL{end_cond}"
        ") z WHERE rn <= %(n)s ORDER BY stock_id, trade_date",
        params)


def bars(stock_ids, start_date, end_date):
    """期間內的價量和三大法人，由舊到新；日期是 None 或空的表示不限。"""
    conds = ["p.stock_id = ANY(%(ids)s)", "p.adj_close IS NOT NULL"]
    params = {"ids": stock_ids}
    if start_date:
        conds.append("p.trade_date >= %(s)s")
        params["s"] = start_date
    if end_date:
        conds.append("p.trade_date <= %(e)s")
        params["e"] = end_date
    return db.query(
        "SELECT p.stock_id, p.trade_date, p.open, p.high, p.low, p.close, "
        "p.adj_open, p.adj_high, p.adj_low, p.adj_close, p.volume, p.amount, "
        "i.trust_net, i.foreign_net, i.foreign_dealer_net "
        "FROM price_daily p "
        "LEFT JOIN inst_trades i ON i.stock_id = p.stock_id AND i.trade_date = p.trade_date "
        "WHERE " + " AND ".join(conds) + " ORDER BY p.stock_id, p.trade_date",
        params)
