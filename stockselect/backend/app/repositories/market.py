"""大盤的指數、漲跌家數、融資融券、產業表現和漲跌榜，以及各功能共用的交易日。"""
from .. import db

# 近 15 日視窗內、每檔最新一日的當日漲跌（用還原價算，等同交易所漲跌幅參考）
_LATEST = (
    "SELECT stock_id, trade_date, close, amount, "
    "  adj_close/NULLIF(lag(adj_close) OVER (PARTITION BY stock_id ORDER BY trade_date),0)-1 AS chg, "
    "  row_number() OVER (PARTITION BY stock_id ORDER BY trade_date DESC) AS rn "
    "FROM price_daily WHERE trade_date > (SELECT max(trade_date)-15 FROM price_daily)"
)


def trading_days(start, end):
    """start 到 end 的交易日，由舊到新。"""
    return [r["trade_date"] for r in db.query(
        "SELECT trade_date FROM market_index WHERE index_id='TWSE' "
        "AND trade_date BETWEEN %(start)s AND %(end)s ORDER BY trade_date", {"start": start, "end": end})]


def trading_days_after(day, end):
    """day 之後（不含當天）到 end 的交易日。"""
    return [r["trade_date"] for r in db.query(
        "SELECT trade_date FROM market_index WHERE index_id='TWSE' AND trade_date>%(s)s AND trade_date<=%(e)s",
        {"s": day, "e": end})]


def last_two_closes(index_id):
    return db.query("SELECT trade_date, close FROM market_index "
                    "WHERE index_id=%(id)s ORDER BY trade_date DESC LIMIT 2", {"id": index_id})


def index_series(index_id, days):
    """由舊到新。"""
    return db.query(
        "SELECT * FROM (SELECT trade_date, close FROM market_index "
        "WHERE index_id=%(id)s ORDER BY trade_date DESC LIMIT %(n)s) z ORDER BY trade_date",
        {"id": index_id, "n": days})


def breadth():
    """最新一日的漲跌家數和總成交金額。"""
    return db.query(
        "SELECT max(trade_date) AS as_of, "
        "count(*) FILTER (WHERE chg>0) AS up, "
        "count(*) FILTER (WHERE chg<0) AS down, "
        "count(*) FILTER (WHERE chg=0) AS flat, "
        "sum(amount) AS total_amount "
        f"FROM ({_LATEST}) z WHERE rn=1")


def last_two_margin_totals():
    """全市場融資餘額，最近兩天（新到舊）。"""
    return db.query(
        "SELECT trade_date, sum(margin_balance) AS lots FROM margin_trading "
        "WHERE trade_date > (SELECT max(trade_date)-15 FROM margin_trading) "
        "GROUP BY trade_date ORDER BY trade_date DESC LIMIT 2")


def margin(market, days):
    """單一市場的信用交易，由新到舊。"""
    return db.query(
        "SELECT trade_date, margin_amt_k, margin_lots, short_lots, maint_ratio "
        "FROM market_margin WHERE market=%(m)s ORDER BY trade_date DESC LIMIT %(n)s",
        {"m": market, "n": days})


def margin_total(days):
    """上市加上櫃的信用交易，由新到舊；維持率以融資金額加權平均。"""
    return db.query(
        "SELECT trade_date, sum(margin_amt_k) AS margin_amt_k, sum(margin_lots) AS margin_lots, "
        " sum(short_lots) AS short_lots, "
        " round(sum(maint_ratio*margin_amt_k)/NULLIF(sum(margin_amt_k) FILTER (WHERE maint_ratio IS NOT NULL),0),2) AS maint_ratio "
        "FROM market_margin GROUP BY trade_date ORDER BY trade_date DESC LIMIT %(n)s",
        {"n": days})


def _market_like(market):
    return "上市%" if market == "上市" else "上櫃"     # 上市含臺灣創新板


def sectors(market):
    """各產業當日平均漲跌，以及漲最多的代表股。"""
    return db.query(
        "SELECT s.industry, round(avg(z.chg*100)::numeric,2) AS avg_pct, count(*) AS n, "
        "(array_agg(s.stock_id ORDER BY z.chg DESC))[1] AS top_id, "
        "(array_agg(s.name ORDER BY z.chg DESC))[1] AS top_name, "
        "round((max(z.chg)*100)::numeric,2) AS top_pct "
        f"FROM ({_LATEST}) z JOIN stock s USING(stock_id) "
        "WHERE z.rn=1 AND z.chg IS NOT NULL AND s.market LIKE %(mkt)s AND s.industry IS NOT NULL "
        "GROUP BY s.industry ORDER BY avg_pct DESC", {"mkt": _market_like(market)})


def moneyflow(market):
    """各產業的成交值佔比，以及和前一日相比的變化。"""
    return db.query(
        "SELECT industry, "
        "round((today_amt::numeric / NULLIF(sum(today_amt) OVER (),0) * 100),2) AS share_pct, "
        "round(((today_amt::numeric/NULLIF(sum(today_amt) OVER (),0)) "
        "     - (prev_amt::numeric/NULLIF(sum(prev_amt) OVER (),0)))*100,2) AS chg_pct "
        "FROM (SELECT s.industry, "
        "        sum(p.amount) FILTER (WHERE p.rn=1) AS today_amt, "
        "        sum(p.amount) FILTER (WHERE p.rn=2) AS prev_amt "
        "      FROM (SELECT stock_id, amount, row_number() OVER (PARTITION BY stock_id ORDER BY trade_date DESC) rn "
        "            FROM price_daily WHERE trade_date > (SELECT max(trade_date)-15 FROM price_daily)) p "
        "      JOIN stock s USING(stock_id) "
        "      WHERE s.market LIKE %(mkt)s AND s.industry IS NOT NULL AND p.rn<=2 "
        "      GROUP BY s.industry) z "
        "ORDER BY share_pct DESC", {"mkt": _market_like(market)})


def movers(kind, limit):
    """漲幅榜 gainers、跌幅榜 losers 或成交額榜 active；其他值當作漲幅榜。"""
    order = {"gainers": "chg DESC", "losers": "chg ASC",
             "active": "amount DESC NULLS LAST"}.get(kind, "chg DESC")   # 白名單
    return db.query(
        "SELECT z.stock_id, s.name, s.industry, round((z.chg*100)::numeric,2) AS chg_pct, "
        "z.close, z.amount "
        f"FROM ({_LATEST}) z JOIN stock s USING(stock_id) "
        "WHERE z.rn=1 AND z.amount >= 20000000 AND z.chg IS NOT NULL "
        f"ORDER BY {order} LIMIT %(n)s", {"n": limit})
