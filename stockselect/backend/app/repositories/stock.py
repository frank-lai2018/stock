"""個股頁的快照、K 線、籌碼、股利和財報，以及其他功能共用的股票名稱查詢。"""
from .. import db


def exists(stock_id):
    return bool(db.query("SELECT 1 FROM stock WHERE stock_id=%(id)s", {"id": stock_id}))


def existing(stock_ids):
    return {r["stock_id"] for r in
            db.query("SELECT stock_id FROM stock WHERE stock_id = ANY(%(ids)s)", {"ids": stock_ids})}


def name(stock_id):
    """股票名稱；沒有這檔股票時回傳代號。"""
    rows = db.query("SELECT name FROM stock WHERE stock_id=%(id)s", {"id": stock_id})
    return rows[0]["name"] if rows else stock_id


def names(stock_ids):
    """{股票: 名稱}"""
    return {r["stock_id"]: r["name"] for r in
            db.query("SELECT stock_id, name FROM stock WHERE stock_id = ANY(%(ids)s)", {"ids": stock_ids})}


def profile(stock_id):
    """名稱和產業；沒有這檔股票時是空的。"""
    return db.query("SELECT name, industry FROM stock WHERE stock_id=%(i)s", {"i": stock_id})


def profiles(stock_ids):
    """{股票: 名稱和產業}"""
    return {r["stock_id"]: r for r in
            db.query("SELECT stock_id, name, industry FROM stock WHERE stock_id = ANY(%(ids)s)", {"ids": stock_ids})}


def snapshot(stock_id):
    return db.query("SELECT * FROM mv_stock_snapshot WHERE stock_id=%(id)s", {"id": stock_id})


def snapshots(stock_ids):
    """{股票: 完整快照}"""
    return {r["stock_id"]: r for r in
            db.query("SELECT * FROM mv_stock_snapshot WHERE stock_id = ANY(%(ids)s)", {"ids": stock_ids})}


# ---- K 線 ----
def latest_price_date():
    return db.query("SELECT max(trade_date) AS d FROM price_daily")[0]["d"]


def latest_snapshot_date():
    return db.query("SELECT max(as_of_date) AS d FROM mv_stock_snapshot")[0]["d"]


def _ohlc(adjusted):
    return (("adj_open", "adj_high", "adj_low", "adj_close") if adjusted
            else ("open", "high", "low", "close"))   # 白名單欄位，安全內插


def daily_prices(stock_id, bars, adjusted, with_raw):
    """日 K，由舊到新；with_raw 另外附上未還原收盤 raw_price。"""
    o, h, l, c = _ohlc(adjusted)
    extra = ", close AS raw_price" if with_raw else ""
    return db.query(f"SELECT * FROM (SELECT trade_date, {o} AS open, {h} AS high, {l} AS low, "
                    f"{c} AS close, volume{extra} FROM price_daily WHERE stock_id=%(id)s "
                    f"ORDER BY trade_date DESC LIMIT %(n)s) z ORDER BY trade_date", {"id": stock_id, "n": bars})


def period_prices(stock_id, unit, bars, adjusted, with_raw):
    """由日線合併的週 K、月 K，由舊到新；with_raw 另外附上期末日期 last_day 和未還原收盤 raw_price。"""
    o, h, l, c = _ohlc(adjusted)
    extra = (", max(trade_date) AS last_day, (array_agg(close ORDER BY trade_date DESC))[1] AS raw_price"
             if with_raw else "")
    return db.query(f"SELECT * FROM ("
                    f"  SELECT date_trunc(%(u)s, trade_date)::date AS trade_date,"
                    f"         (array_agg({o} ORDER BY trade_date))[1] AS open,"
                    f"         max({h}) AS high, min({l}) AS low,"
                    f"         (array_agg({c} ORDER BY trade_date DESC))[1] AS close,"
                    f"         sum(volume) AS volume{extra}"
                    f"  FROM price_daily WHERE stock_id=%(id)s GROUP BY 1 ORDER BY 1 DESC LIMIT %(n)s"
                    f") z ORDER BY trade_date", {"id": stock_id, "u": unit, "n": bars})


def closes(stock_id, unit, bars, adjusted):
    """收盤價，由舊到新；unit 是 None 表示日線，其他週期取期末收盤。"""
    col = "adj_close" if adjusted else "close"
    if unit is None:
        return db.query(
            f"SELECT * FROM (SELECT trade_date, {col} AS close FROM price_daily WHERE stock_id=%(id)s "
            "ORDER BY trade_date DESC LIMIT %(n)s) z ORDER BY trade_date", {"id": stock_id, "n": bars})
    return db.query(
        "SELECT * FROM (SELECT date_trunc(%(u)s, trade_date)::date AS trade_date, "
        f"  (array_agg({col} ORDER BY trade_date DESC))[1] AS close "
        "  FROM price_daily WHERE stock_id=%(id)s GROUP BY 1 ORDER BY 1 DESC LIMIT %(n)s) z "
        "ORDER BY trade_date", {"id": stock_id, "u": unit, "n": bars})


def level_bars(stock_id, unit, bars):
    """找壓力和支撐用的還原高低收，由舊到新；unit 是 None 表示日線。"""
    if unit is None:
        return db.query(
            "SELECT * FROM (SELECT trade_date, adj_high AS h, adj_low AS l, adj_close AS c "
            "FROM price_daily WHERE stock_id=%(id)s ORDER BY trade_date DESC LIMIT %(n)s) z "
            "ORDER BY trade_date", {"id": stock_id, "n": bars})
    return db.query(
        "SELECT * FROM ("
        "  SELECT date_trunc(%(u)s, trade_date)::date AS trade_date,"
        "         max(adj_high) AS h, min(adj_low) AS l,"
        "         (array_agg(adj_close ORDER BY trade_date DESC))[1] AS c"
        "  FROM price_daily WHERE stock_id=%(id)s GROUP BY 1 ORDER BY 1 DESC LIMIT %(n)s"
        ") z ORDER BY trade_date", {"id": stock_id, "u": unit, "n": bars})


def candles(stock_id, bars):
    """還原日 K，由新到舊。"""
    return db.query(
        "SELECT trade_date, adj_open AS open, adj_high AS high, adj_low AS low, adj_close AS close "
        "FROM price_daily WHERE stock_id=%(id)s ORDER BY trade_date DESC LIMIT %(n)s",
        {"id": stock_id, "n": bars})


def candles_with_volume(stock_id, bars):
    """還原日 K 和成交量，由新到舊。"""
    return db.query(
        "SELECT trade_date, adj_open AS open, adj_high AS high, adj_low AS low, "
        "adj_close AS close, volume FROM price_daily WHERE stock_id=%(id)s "
        "ORDER BY trade_date DESC LIMIT %(n)s",
        {"id": stock_id, "n": bars})


def close_on(stock_id, day):
    return db.query("SELECT close FROM price_daily WHERE stock_id=%(id)s AND trade_date=%(d)s",
                    {"id": stock_id, "d": day})


def latest_close(stock_id):
    return db.query("SELECT close FROM price_daily WHERE stock_id=%(id)s "
                    "ORDER BY trade_date DESC LIMIT 1", {"id": stock_id})


def latest_trade(stock_id):
    """個股在最新交易日的成交；不是個股或當天沒有成交時是空的。"""
    return db.query("SELECT trade_date FROM price_daily JOIN stock USING(stock_id) "
                    "WHERE stock_id=%(id)s AND security_type='stock' AND volume>0 "
                    "AND trade_date=(SELECT max(trade_date) FROM price_daily)", {"id": stock_id})


# ---- 籌碼 ----
def inst_trades(stock_id, days):
    return db.query(
        "SELECT trade_date, "
        "(coalesce(foreign_net,0)+coalesce(trust_net,0)+coalesce(dealer_self_net,0)"
        "+coalesce(dealer_hedge_net,0)+coalesce(foreign_dealer_net,0)) AS inst_net, "
        "foreign_net, trust_net "
        "FROM inst_trades WHERE stock_id=%(id)s ORDER BY trade_date DESC LIMIT %(n)s",
        {"id": stock_id, "n": days})


def margin_balances(stock_id, days):
    return db.query(
        "SELECT trade_date, margin_balance, short_balance FROM margin_trading "
        "WHERE stock_id=%(id)s ORDER BY trade_date DESC LIMIT %(n)s",
        {"id": stock_id, "n": days})


def margin(stock_id, unit, bars):
    """融資融券餘額、增減、券資比和使用率，由舊到新；unit 是 None 表示日線，其他週期取期末餘額。"""
    params = {"id": stock_id, "n": bars}
    base = ("SELECT m.trade_date, m.margin_balance, m.short_balance, sh.shares_issued "
            "FROM margin_trading m "
            "LEFT JOIN shareholding sh ON sh.stock_id = m.stock_id AND sh.trade_date = m.trade_date "
            "WHERE m.stock_id=%(id)s")
    if unit is None:
        src = base
    else:
        params["u"] = unit
        src = ("SELECT date_trunc(%(u)s, trade_date)::date AS trade_date, "
               "(array_agg(margin_balance ORDER BY trade_date DESC))[1] AS margin_balance, "
               "(array_agg(short_balance ORDER BY trade_date DESC))[1] AS short_balance, "
               "(array_agg(shares_issued ORDER BY trade_date DESC) "
               "   FILTER (WHERE shares_issued IS NOT NULL))[1] AS shares_issued "
               f"FROM ({base}) b GROUP BY 1")
    return db.query(
        "SELECT trade_date, margin_balance, short_balance, margin_chg, short_chg, "
        "       short_margin_ratio, margin_util FROM ("
        "  SELECT trade_date, margin_balance, short_balance, "
        "    margin_balance - lag(margin_balance) OVER (ORDER BY trade_date) AS margin_chg, "
        "    short_balance - lag(short_balance) OVER (ORDER BY trade_date) AS short_chg, "
        "    CASE WHEN margin_balance>0 THEN round(short_balance::numeric/margin_balance*100,4) END AS short_margin_ratio, "
        "    CASE WHEN shares_issued>0 "
        "         THEN round(margin_balance::numeric/(shares_issued/1000.0*0.25)*100,2) END AS margin_util, "
        "    row_number() OVER (ORDER BY trade_date DESC) AS rn "
        f"  FROM ({src}) g"
        ") z WHERE rn <= %(n)s ORDER BY trade_date", params)


def inst(stock_id, unit, bars):
    """三大法人買賣超（張和股），由舊到新；unit 是 None 表示日線，其他週期加總。"""
    params = {"id": stock_id, "n": bars}
    fo = "(coalesce(foreign_net,0)+coalesce(foreign_dealer_net,0))"
    de = "(coalesce(dealer_self_net,0)+coalesce(dealer_hedge_net,0))"
    tr = "coalesce(trust_net,0)"
    if unit is None:
        src = (f"SELECT trade_date, {fo} AS fo, {tr} AS tr, {de} AS de "
               "FROM inst_trades WHERE stock_id=%(id)s")
    else:
        params["u"] = unit
        src = (f"SELECT date_trunc(%(u)s, trade_date)::date AS trade_date, "
               f"sum({fo}) AS fo, sum({tr}) AS tr, sum({de}) AS de "
               "FROM inst_trades WHERE stock_id=%(id)s GROUP BY 1")
    return db.query(
        "SELECT trade_date, "
        "  round(fo/1000.0) AS foreign_lots, round(tr/1000.0) AS trust_lots, "
        "  round(de/1000.0) AS dealer_lots, round((fo+tr+de)/1000.0) AS total_lots, "
        "  fo AS foreign_shares, tr AS trust_shares, de AS dealer_shares, "
        "  (fo+tr+de) AS total_shares FROM ("
        "  SELECT trade_date, fo, tr, de, row_number() OVER (ORDER BY trade_date DESC) AS rn "
        f"  FROM ({src}) g"
        ") z WHERE rn <= %(n)s ORDER BY trade_date", params)


# ---- ETF、股利、財報、估值 ----
def etf_daily(stock_id):
    return db.query(
        "SELECT trade_date, nav, prev_nav, units, aum, nav_chg_pct FROM etf_daily "
        "WHERE stock_id=%(id)s ORDER BY trade_date DESC LIMIT 60", {"id": stock_id})


def dividends(stock_id):
    return db.query(
        "SELECT announce_date, year_label, cash_dividend, stock_dividend, "
        "ex_cash_date, ex_stock_date, cash_pay_date FROM dividend "
        "WHERE stock_id=%(id)s ORDER BY COALESCE(ex_cash_date, announce_date) DESC LIMIT 36",
        {"id": stock_id})


def cash_dividend_ttm(stock_id):
    """近 12 個月現金配息合計（以除息日為準）"""
    return db.query(
        "SELECT COALESCE(sum(cash_dividend),0) AS ttm_cash, count(*) AS n "
        "FROM dividend WHERE stock_id=%(id)s AND ex_cash_date >= "
        "(SELECT max(trade_date) FROM price_daily) - 365", {"id": stock_id})


def monthly_revenue(stock_id):
    return db.query(
        "SELECT revenue_month, revenue, yoy_pct, mom_pct FROM monthly_revenue "
        "WHERE stock_id=%(id)s ORDER BY revenue_month DESC LIMIT 24", {"id": stock_id})


def quarterly_fundamentals(stock_id):
    return db.query(
        "SELECT period_date, revenue, gross_profit, operating_income, net_income, eps, roe, "
        "  gross_margin, op_margin, net_margin, debt_ratio "
        "FROM fundamentals_quarterly WHERE stock_id=%(id)s ORDER BY period_date DESC LIMIT 12",
        {"id": stock_id})


def profitability(stock_id, quarters):
    """近幾季的獲利能力，由舊到新。"""
    return db.query(
        "SELECT * FROM (SELECT period_date, eps, gross_margin, op_margin, net_margin, roe, "
        "  revenue, gross_profit, operating_income, net_income "
        "  FROM fundamentals_quarterly WHERE stock_id=%(id)s "
        "  ORDER BY period_date DESC LIMIT %(n)s) z ORDER BY period_date",
        {"id": stock_id, "n": quarters})


def valuations(stock_id, days):
    return db.query(
        "SELECT * FROM (SELECT v.trade_date, v.per, v.pbr, v.dividend_yield, p.close "
        "  FROM valuation_daily v JOIN price_daily p "
        "    ON p.stock_id = v.stock_id AND p.trade_date = v.trade_date "
        "  WHERE v.stock_id=%(id)s AND v.trade_date > (SELECT max(trade_date) FROM price_daily) - %(d)s "
        "  ORDER BY v.trade_date DESC) z ORDER BY trade_date",
        {"id": stock_id, "d": days})
