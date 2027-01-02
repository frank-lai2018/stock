"""選股頁面用的股票清單、快照（mv_stock_snapshot）、日線和型態回測統計。"""
from .. import db
from .filters import SORT_WHITELIST, build_where


def search(text, limit):
    return db.query(
        "SELECT stock_id, name, market, industry FROM stock "
        "WHERE stock_id LIKE %(pfx)s OR name LIKE %(kw)s "
        "ORDER BY CASE WHEN stock_id LIKE %(pfx)s THEN 0 ELSE 1 END, stock_id "
        "LIMIT %(n)s",
        {"pfx": text + "%", "kw": "%" + text + "%", "n": limit})


def industries():
    return db.query(
        "SELECT DISTINCT industry FROM mv_stock_snapshot "
        "WHERE in_universe AND industry IS NOT NULL AND industry <> '' ORDER BY industry")


def snapshots(filters, sort, desc, limit):
    """條件選股；不在白名單的條件和排序欄位不會生效。"""
    where, params = build_where(filters)
    sort = sort if sort in SORT_WHITELIST else "ret_3m"
    order = "DESC" if desc else "ASC"
    return db.query(f"SELECT * FROM mv_stock_snapshot{where} "
                    f"ORDER BY {sort} {order} NULLS LAST LIMIT {limit}", params)


def growth_ranking(sort, desc, min_amt, security_type, industry, accel, theme_codes, limit):
    """財報成長排行。sort 直接放進 SQL，呼叫前必須確認是允許的欄位。"""
    cond = ["in_universe = true", "amt20 >= %(amt)s", f"{sort} IS NOT NULL"]
    params = {"amt": min_amt, "n": limit}
    if theme_codes:
        cond.append(
            "stock_id IN (SELECT st.stock_id FROM stock_theme st JOIN theme t USING (theme_id) "
            "WHERE (t.code = ANY(%(tcodes)s) OR t.parent_code = ANY(%(tcodes)s)) AND t.is_active "
            "AND st.valid_to IS NULL AND ((t.layer = 2 AND st.status = 'confirmed') "
            "OR (t.layer = 3 AND st.status IN ('confirmed', 'seed'))))"
        )
        params["tcodes"] = theme_codes
    if security_type in ("stock", "etf"):
        cond.append("security_type = %(st)s")
        params["st"] = security_type
    if industry:
        cond.append("industry = %(ind)s")
        params["ind"] = industry
    if accel in ("qoq", "both"):
        cond.append("eps_accel")
    if accel in ("yoy", "both"):
        cond.append("eps_yoy_accel")
    return db.query(
        "SELECT stock_id, name, industry, security_type, close, ret_3m, rs_rating, "
        "  eps, eps_ttm, eps_qoq, eps_qoq_prev, eps_yoy, eps_yoy_prev, eps_accel, eps_yoy_accel, "
        "  gross_margin, gross_margin_chg, op_margin, op_margin_chg, net_margin, roe, rev_yoy, "
        "  per, per_pctile, per_med3y, as_of_date "
        f"FROM mv_stock_snapshot WHERE {' AND '.join(cond)} "
        f"ORDER BY {sort} {'DESC' if desc else 'ASC'} NULLS LAST LIMIT %(n)s", params)


def last_bars(stock_ids):
    """每檔最近 24 根還原日線，含約一個月趨勢回看。"""
    return db.query(
        "SELECT stock_id, trade_date, adj_open AS open, adj_high AS high, adj_low AS low, adj_close AS close "
        "FROM (SELECT stock_id, trade_date, adj_open, adj_high, adj_low, adj_close, "
        "  row_number() OVER (PARTITION BY stock_id ORDER BY trade_date DESC) AS rn "
        "  FROM price_daily WHERE stock_id = ANY(%(ids)s)) z "
        "WHERE rn <= 24 ORDER BY stock_id, trade_date", {"ids": stock_ids})


def recent_eps(stock_ids, quarters):
    return db.query(
        "SELECT stock_id, eps FROM (SELECT stock_id, period_date, eps, "
        "  row_number() OVER (PARTITION BY stock_id ORDER BY period_date DESC) AS rn "
        "  FROM fundamentals_quarterly WHERE stock_id = ANY(%(ids)s)) z "
        "WHERE rn <= %(n)s ORDER BY stock_id, period_date DESC", {"ids": stock_ids, "n": quarters})


# ---- 型態突破 ----
def breakout_snapshots(stock_ids, security_type, min_amt):
    """指定股票的快照；沒有指定時是母體內、成交金額足夠的股票。"""
    if stock_ids:
        cond, params = ["stock_id = ANY(%(sids)s)"], {"sids": stock_ids}
    else:
        cond = ["in_universe = true", "amt20 >= %(amt)s"]
        params = {"amt": min_amt}
        if security_type in ("stock", "etf"):
            cond.append("security_type = %(st)s")
            params["st"] = security_type
    return db.query(f"SELECT * FROM mv_stock_snapshot WHERE {' AND '.join(cond)}", params)


def breakout_bars(stock_ids):
    """每檔最近 150 根還原日線。"""
    return db.query(
        "SELECT stock_id, trade_date, adj_high AS high, adj_low AS low, adj_close AS close, volume "
        "FROM (SELECT stock_id, trade_date, adj_high, adj_low, adj_close, volume, "
        "  row_number() OVER (PARTITION BY stock_id ORDER BY trade_date DESC) AS rn "
        "  FROM price_daily WHERE stock_id = ANY(%(ids)s)) z "
        "WHERE rn <= 150 ORDER BY stock_id, trade_date", {"ids": stock_ids})


def backtest_stats():
    """各型態、各持有期的回測統計；還沒算過時是空的。"""
    return db.query("SELECT pattern, horizon, n, win_rate, avg_ret, median_ret, "
                    "avg_excess, win_excess, computed_at "
                    "FROM pattern_backtest ORDER BY pattern, horizon") \
        if db.query("SELECT to_regclass('public.pattern_backtest') AS t")[0]["t"] else []


def backtest_stats_20d():
    return db.query(
        "SELECT pattern,n,win_rate,avg_ret,median_ret,avg_excess "
        "FROM pattern_backtest WHERE horizon=20") \
        if db.query("SELECT to_regclass('public.pattern_backtest') AS t")[0]["t"] else []


def backtest_events(pattern, limit):
    if not db.query("SELECT to_regclass('public.pattern_event') AS t")[0]["t"]:
        return []
    return db.query(
        "SELECT e.stock_id, s.name, s.industry, e.trigger_date, e.dir, e.rets, e.excess "
        "FROM pattern_event e LEFT JOIN stock s ON s.stock_id = e.stock_id "
        "WHERE e.pattern = %(p)s ORDER BY e.trigger_date DESC, e.stock_id LIMIT %(n)s",
        {"p": pattern, "n": limit})


# ---- K 棒型態、裸 K 決策 ----
def month_bars():
    """全部股票近 40 天的還原日線，約一個月趨勢回看。"""
    return db.query(
        "SELECT stock_id, adj_open AS open, adj_high AS high, adj_low AS low, adj_close AS close "
        "FROM price_daily WHERE trade_date > (SELECT max(trade_date)-40 FROM price_daily) "
        "ORDER BY stock_id, trade_date")


def pattern_snapshots(stock_ids, limit):
    return db.query(
        "SELECT stock_id, name, industry, close, ret_1m, ret_3m, per, per_pctile, inst_net_20d, "
        "  big1000_pct, big1000_up_weeks, rs_rating, eps_accel, eps_yoy_accel, eps_yoy "
        "FROM mv_stock_snapshot WHERE stock_id = ANY(%(ids)s) AND in_universe "
        "ORDER BY amt20 DESC NULLS LAST LIMIT %(n)s",
        {"ids": stock_ids, "n": limit})


def price_action_snapshots(stock_ids, security_type, min_amt, eps_min):
    """指定股票的快照；沒有指定時是母體內、成交金額和 EPS 足夠的股票。"""
    if stock_ids:
        cond, params = ["stock_id = ANY(%(sids)s)"], {"sids": stock_ids}
    else:
        cond = ["in_universe", "amt20 >= %(amt)s"]
        params = {"amt": min_amt}
        if security_type in ("stock", "etf"):
            cond.append("security_type = %(st)s"); params["st"] = security_type
        if eps_min is not None:
            cond.append("eps >= %(eps_min)s"); params["eps_min"] = eps_min
    return db.query(
        "SELECT stock_id,name,industry,security_type,close,amt20,as_of_date,"
        " eps,eps_ttm,eps_qoq,eps_yoy,rev_mom,rev_yoy,gross_margin,gross_margin_chg "
        f"FROM mv_stock_snapshot WHERE {' AND '.join(cond)}", params)


def price_action_bars(stock_ids):
    """每檔最近 140 根還原日線。"""
    return db.query(
        "SELECT stock_id,trade_date,adj_open AS open,adj_high AS high,adj_low AS low,"
        " adj_close AS close,volume "
        "FROM (SELECT stock_id,trade_date,adj_open,adj_high,adj_low,adj_close,volume,"
        " row_number() OVER (PARTITION BY stock_id ORDER BY trade_date DESC) rn "
        "FROM price_daily WHERE stock_id=ANY(%(ids)s)) z WHERE rn<=140 ORDER BY stock_id,trade_date",
        {"ids": stock_ids})


# ---- 週線突破 ----
def weekly_snapshots(stock_ids, security_type, min_amt):
    """指定股票的快照；沒有指定時是母體內、成交金額足夠的股票。"""
    if stock_ids:
        cond, params = ["stock_id = ANY(%(sids)s)"], {"sids": stock_ids}
    else:
        cond, params = ["in_universe", "amt20 >= %(amt)s"], {"amt": min_amt}
        if security_type in ("stock", "etf"):
            cond.append("security_type = %(st)s")
            params["st"] = security_type
    return db.query(f"SELECT * FROM mv_stock_snapshot WHERE {' AND '.join(cond)}", params)


def weekly_bars(stock_ids, bars, since):
    return db.query(
        "SELECT stock_id,trade_date,adj_open AS open,adj_high AS high,adj_low AS low,"
        " adj_close AS close,close AS raw_close,volume FROM ("
        " SELECT stock_id,trade_date,adj_open,adj_high,adj_low,adj_close,close,volume,"
        " row_number() OVER (PARTITION BY stock_id ORDER BY trade_date DESC) rn"
        " FROM price_daily WHERE stock_id=ANY(%(ids)s) AND trade_date>=%(since)s) z"
        " WHERE rn<=%(n)s ORDER BY stock_id,trade_date",
        {"ids": stock_ids, "n": bars, "since": since})


def data_dates():
    """快照和行情各自的最新日期。"""
    return db.query("SELECT (SELECT max(as_of_date) FROM mv_stock_snapshot) AS snapshot,"
                    "(SELECT max(trade_date) FROM price_daily) AS price")[0]
