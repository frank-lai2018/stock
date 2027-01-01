"""券商分點：匯入時核對用的行情，以及要抓分點排行的股票。"""
from .. import db


def daily_volume(stock_id, day):
    """當日成交量和股票主檔的市場別。"""
    return db.query(
        'SELECT p.volume,s.market FROM price_daily p JOIN stock s USING(stock_id) WHERE p.stock_id=%(s)s AND trade_date=%(d)s',
        {'s': stock_id, 'd': day},
    )


def ranking_candidates(day, limit):
    """當日決策候選股加自選股；查詢寫在夜間也會執行的 fetch_broker_rankings.py。"""
    import fetch_broker_rankings as rankings
    return rankings.candidate_stocks(db, day, limit=limit)
