"""記憶體報價（memory_quote），以及相關台股的行情、營收和法人買賣。"""
from psycopg2 import errors

from .. import db

NOT_READY = (errors.UndefinedTable, errors.InsufficientPrivilege)    # 資料表還沒建立，或帳號沒有權限


def storage_ready():
    return bool(db.query("SELECT to_regclass('public.memory_quote') AS t")[0]["t"])


def history():
    """同一報價日只取最後一次公布的版本；完整版本留給備份與稽核。"""
    return db.query("""SELECT DISTINCT ON (series,kind,quoted_on)
        series, kind, quoted_on AS day, usd, source, url, note,
        to_char(published_at, CASE WHEN date_only THEN 'YYYY-MM-DD'
            ELSE 'YYYY-MM-DD HH24:MI' END) AS published
        FROM public.memory_quote
        WHERE published_at <= (now() AT TIME ZONE 'Asia/Taipei')
        ORDER BY series,kind,quoted_on,published_at DESC""")


# ---- 相關台股 ----
def tables():
    """用到的資料表，不存在的是 None。"""
    return db.query("""SELECT to_regclass('public.stock') AS stock,
    to_regclass('public.price_daily') AS prices, to_regclass('public.inst_trades') AS inst,
    to_regclass('public.monthly_revenue') AS revenue""")[0]


def monthly_revenue(stock_ids, today):
    """各股在 today 已經公布的最新月營收。"""
    return db.query("""SELECT DISTINCT ON (stock_id) stock_id,revenue_month,revenue,yoy_pct
    FROM monthly_revenue WHERE stock_id=ANY(%(ids)s)
    AND coalesce(available_date, (revenue_month + interval '1 month 9 days')::date) <= %(today)s
    ORDER BY stock_id, revenue_month DESC""", {"ids": stock_ids, "today": today})


def last_trading_days(today):
    """today 以前的最近 5 個交易日，由新到舊。"""
    return [r["d"] for r in db.query("""SELECT DISTINCT trade_date AS d FROM price_daily
    WHERE trade_date <= %(today)s ORDER BY d DESC LIMIT 5""", {"today": today})]


def prices(stock_ids, today):
    """近三年的收盤價，由舊到新。"""
    return db.query("""SELECT stock_id,trade_date,close,adj_close FROM price_daily
    WHERE stock_id=ANY(%(ids)s) AND close>0
    AND trade_date BETWEEN %(today)s - interval '3 years 1 month' AND %(today)s
    ORDER BY stock_id,trade_date""", {"ids": stock_ids, "today": today})


def inst_flows(stock_ids, dates):
    """三大法人在這 5 個交易日的買賣超（張）；缺任何一天就不算。"""
    return db.query("""SELECT stock_id, count(*) AS days,
    CASE WHEN count(trust_net)=5 THEN sum(trust_net)/1000.0 END AS trust,
    CASE WHEN count(foreign_net)=5 THEN sum(foreign_net)/1000.0 END AS foreign_net,
    CASE WHEN count(dealer_self_net+dealer_hedge_net)=5
         THEN sum(dealer_self_net+dealer_hedge_net)/1000.0 END AS dealer
    FROM inst_trades WHERE stock_id=ANY(%(ids)s) AND trade_date=ANY(%(dates)s)
    GROUP BY stock_id""", {"ids": stock_ids, "dates": dates})
