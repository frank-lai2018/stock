"""籌碼：集保股權分散的每週彙總，以及法人、融資、借券和當沖的每日資料。"""
from .. import db

# 借券和當沖；由 update_market_activity.py 建立並更新
SCHEMA = '''CREATE TABLE IF NOT EXISTS stock_market_activity (
 stock_id text NOT NULL, trade_date date NOT NULL,
 short_balance_shares bigint, daytrade_volume_shares bigint,
 short_observed_at timestamptz, daytrade_observed_at timestamptz,
 PRIMARY KEY(stock_id,trade_date))'''


def holders(stock_ids, weeks, as_of, known_at, with_prices):
    """每檔截至 as_of 最近幾週的股權分散，由舊到新。

    known_at 只取當時已經取得的版本，None 表示不限制；with_prices 另外附上資料日當時的收盤價。
    """
    price_select = ", p.close, p.trade_date AS price_date" if with_prices else ""
    price_join = (" LEFT JOIN LATERAL (SELECT close, trade_date FROM price_daily p WHERE p.stock_id=z.stock_id "
                  "AND p.trade_date<=z.data_date ORDER BY trade_date DESC LIMIT 1) p ON true") if with_prices else ""
    return db.query("""
      WITH grouped AS (
        SELECT h.stock_id, h.data_date,
          count(*) FILTER (WHERE level BETWEEN 1 AND 15) AS level_count,
          count(*) FILTER (WHERE level BETWEEN 1 AND 15 AND holders>=0 AND shares>=0 AND pct BETWEEN 0 AND 100) AS valid_count,
          sum(shares) FILTER (WHERE level BETWEEN 1 AND 15) AS graded_shares,
          sum(holders) FILTER (WHERE level BETWEEN 1 AND 15) AS graded_holders,
          max(shares) FILTER (WHERE level=17) AS official_shares,
          max(holders) FILTER (WHERE level=17) AS official_holders,
          max(shares) FILTER (WHERE level=16) AS adjustment_shares,
          sum(pct) FILTER (WHERE level=15) AS big1000_pct,
          sum(holders) FILTER (WHERE level BETWEEN 1 AND 2) AS small_holders,
          sum(shares) FILTER (WHERE level=15) AS big1000_shares,
          sum(holders) FILTER (WHERE level=15) AS big1000_holders,
          sum(pct) FILTER (WHERE level BETWEEN 12 AND 15) AS big400_pct,
          sum(shares) FILTER (WHERE level BETWEEN 12 AND 15) AS big400_shares,
          sum(holders) FILTER (WHERE level BETWEEN 12 AND 15) AS big400_holders,
          sum(pct) FILTER (WHERE level BETWEEN 4 AND 11) AS mid_pct,
          sum(pct) FILTER (WHERE level BETWEEN 1 AND 3) AS retail_pct,
          max(holders) FILTER (WHERE level=12) AS holders_400_600,
          max(holders) FILTER (WHERE level=13) AS holders_600_800,
          max(holders) FILTER (WHERE level=14) AS holders_800_1000,
          o.first_seen_at, o.values_seen_at, o.published_at,
          greatest(o.first_seen_at, o.values_seen_at, o.published_at) AS available_at
        FROM shareholding_dist h LEFT JOIN shareholding_observation o USING (stock_id, data_date)
        WHERE h.stock_id=ANY(%(ids)s) AND h.data_date<=%(d)s
          AND (%(known)s::timestamptz IS NULL OR
               greatest(o.first_seen_at,o.values_seen_at,o.published_at)<=%(known)s::timestamptz)
        GROUP BY h.stock_id,h.data_date,o.first_seen_at,o.values_seen_at,o.published_at
      ), ranked AS (
        SELECT *, row_number() OVER (PARTITION BY stock_id ORDER BY data_date DESC) AS rn FROM grouped
      ) SELECT z.*
    """ + price_select + " FROM ranked z" + price_join + " WHERE rn<=%(n)s ORDER BY z.stock_id,z.data_date",
        {"ids": stock_ids, "n": weeks, "d": as_of, "known": known_at})


def daily(stock_ids, day):
    """每檔截至 day 最近 21 個交易日的成交量和籌碼，由新到舊；沒有資料的日子也有一列，借券和當沖還沒建表時是空值。"""
    has_activity = db.query("SELECT to_regclass('public.stock_market_activity') AS t")[0]['t'] is not None
    activity_fields = ',a.short_balance_shares,a.daytrade_volume_shares' if has_activity else \
        ',NULL::bigint AS short_balance_shares,NULL::bigint AS daytrade_volume_shares'
    activity_join = ' LEFT JOIN stock_market_activity a USING(stock_id,trade_date)' if has_activity else ''
    return db.query('''WITH days AS (SELECT DISTINCT trade_date FROM market_index
        WHERE trade_date<=%(d)s ORDER BY trade_date DESC LIMIT 21), ids AS
        (SELECT unnest(%(ids)s::text[]) AS stock_id)
        SELECT ids.stock_id,days.trade_date,p.volume,i.foreign_net,i.trust_net,m.margin_balance'''
        + activity_fields + ''' FROM ids CROSS JOIN days LEFT JOIN price_daily p USING(stock_id,trade_date)
        LEFT JOIN inst_trades i USING(stock_id,trade_date)
        LEFT JOIN margin_trading m USING(stock_id,trade_date)''' + activity_join +
        ' ORDER BY ids.stock_id,days.trade_date DESC', {'ids': stock_ids, 'd': day})
