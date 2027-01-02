"""月營收和季報的歷史，供成長次數和營收成長品質計算。"""
from .. import db


def monthly_revenue(stock_ids):
    """每檔最近 7 個月的營收，由新到舊。"""
    return db.query(
        "SELECT stock_id,revenue_month,revenue FROM ("
        " SELECT stock_id,revenue_month,revenue,row_number() OVER "
        " (PARTITION BY stock_id ORDER BY revenue_month DESC) rn FROM monthly_revenue "
        " WHERE stock_id=ANY(%(ids)s)) z WHERE rn<=7 ORDER BY stock_id,revenue_month DESC",
        {"ids": stock_ids})


def quarters(stock_ids):
    """每檔最近 5 季的營收和毛利率，由新到舊。"""
    return db.query(
        "SELECT stock_id,period_date,revenue,gross_margin FROM ("
        " SELECT stock_id,period_date,revenue,gross_margin,row_number() OVER "
        " (PARTITION BY stock_id ORDER BY period_date DESC) rn FROM fundamentals_quarterly "
        " WHERE stock_id=ANY(%(ids)s)) z WHERE rn<=5 ORDER BY stock_id,period_date DESC",
        {"ids": stock_ids})


def known_revenue(stock_ids, as_of):
    """每檔在 as_of 以前已經公布的最近 18 個月營收，由舊到新；不知道公布日的不列入。"""
    return db.query(
        "SELECT stock_id,revenue_month,revenue,available_date FROM ("
        "SELECT stock_id,revenue_month,revenue,available_date,"
        "row_number() OVER(PARTITION BY stock_id ORDER BY revenue_month DESC) rn "
        "FROM monthly_revenue WHERE stock_id=ANY(%(ids)s) AND available_date<%(as_of)s "
        "AND available_date>=revenue_month+interval '1 month' "
        "AND revenue_month<date_trunc('month',%(as_of)s::date)) q "
        "WHERE rn<=18 ORDER BY stock_id,revenue_month", {"ids": stock_ids, "as_of": as_of})
