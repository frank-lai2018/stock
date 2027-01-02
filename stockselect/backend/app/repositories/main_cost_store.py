"""主力成本的 PostgreSQL 儲存，以及核對和重算用的行情。原始淨股數與推算部位分開，僅保存已核價的來源資料。"""
from psycopg2.extras import Json, execute_values

from .. import db

SCHEMA = """
CREATE TABLE IF NOT EXISTS main_force_daily (
    stock_id varchar(16) NOT NULL, trade_date date NOT NULL,
    source text NOT NULL, net_shares bigint NOT NULL,
    raw_close numeric NOT NULL CHECK (raw_close > 0),
    observed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (stock_id,trade_date,source)
);
CREATE TABLE IF NOT EXISTS main_cost_daily (
    stock_id varchar(16) NOT NULL, trade_date date NOT NULL,
    source text NOT NULL, net_shares bigint NOT NULL,
    raw_close numeric NOT NULL, inventory_shares bigint NOT NULL CHECK (inventory_shares >= 0),
    excess_sell_shares bigint NOT NULL CHECK (excess_sell_shares >= 0),
    days integer NOT NULL CHECK (days > 0), cost numeric(20,6),
    PRIMARY KEY (stock_id,trade_date)
);
CREATE TABLE IF NOT EXISTS main_cost_state (
    stock_id varchar(16) PRIMARY KEY, as_of date NOT NULL,
    tracked boolean NOT NULL DEFAULT false, summary jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
"""


def ensure():
    db.execute(SCHEMA)


def save_observations(sid, samples):
    """samples 為 (日期,來源,股數,原始收盤)。僅名稱不同的來源可並存。"""
    rows = [(sid, *s) for s in samples]
    return db.execute_many("""
        INSERT INTO main_force_daily AS prior(stock_id,trade_date,source,net_shares,raw_close)
        VALUES %s ON CONFLICT (stock_id,trade_date,source) DO UPDATE
        SET net_shares=excluded.net_shares,raw_close=excluded.raw_close,observed_at=now()
        WHERE (prior.net_shares,prior.raw_close) IS DISTINCT FROM (excluded.net_shares,excluded.raw_close)
    """, rows)


def read(ids=None, history=False):
    if ids == []:
        return {}
    if not db.query("SELECT to_regclass('main_cost_state') AS t")[0]['t']:
        return {}
    where = " WHERE stock_id=ANY(%(ids)s)" if ids is not None else ""
    if not history:
        rows = db.query("SELECT stock_id,summary,tracked FROM main_cost_state" + where, {'ids': ids})
        return {r['stock_id']: dict(r['summary'], tracked=r['tracked']) for r in rows}
    rows = db.query("""SELECT d.*, CASE WHEN d.trade_date=s.as_of THEN s.summary->'missing' END AS missing
        FROM main_cost_daily d JOIN main_cost_state s USING(stock_id)""" + where +
        " ORDER BY stock_id,trade_date", {'ids': ids})
    result = {}
    for r in rows:
        result.setdefault(r['stock_id'], []).append(dict(
            date=str(r['trade_date']), close=float(r['raw_close']), days=r['days'], source=r['source'],
            missing=r['missing'], net=r['net_shares']/1000, lots=r['inventory_shares']/1000,
            excess_sell=r['excess_sell_shares']/1000, cost=float(r['cost']) if r['cost'] else None))
    return result


def observations(sid, day):
    """同日只選一筆。官方 CSV 優先，歷史圖表其次，nStock 補尾端，舊快取最後。"""
    return db.query("""
        SELECT DISTINCT ON (trade_date) trade_date,source,raw_close,net_shares
        FROM main_force_daily WHERE stock_id=%(id)s AND trade_date<=%(day)s
        ORDER BY trade_date, CASE source WHEN 'official_csv' THEN 1 WHEN 'cmoney' THEN 2
                              WHEN 'nstock_top15' THEN 3 ELSE 4 END, source
    """, {'id': sid, 'day': day})


def price_bars(sid, day, start=None):
    """截至 day 每個交易日的行情，由舊到新，沒有行情的日子也有一列；沒有指定 start 時取最近 80 天。"""
    return db.query("""
        WITH dates AS (SELECT DISTINCT trade_date FROM market_index
            WHERE trade_date<=%(day)s AND (%(start)s::date IS NULL OR trade_date>=%(start)s)
            ORDER BY trade_date DESC LIMIT %(limit)s)
        SELECT d.trade_date,p.close,p.high,p.low,p.amount,p.volume FROM dates d
        LEFT JOIN price_daily p ON p.stock_id=%(id)s AND p.trade_date=d.trade_date
        ORDER BY d.trade_date
    """, {'id': sid, 'day': day, 'start': start, 'limit': 80 if start is None else None})


def share_changes(sid, start, end):
    """期間內股數有變動（或無法確認）的日子，主力成本從那天重新起算。"""
    return db.query("""SELECT action_date FROM corp_action WHERE stock_id=%(id)s
        AND action_date BETWEEN %(start)s AND %(end)s AND share_ratio IS DISTINCT FROM 1""",
        {'id':sid, 'start':start, 'end':end})


def sync_brokers(sid, day):
    """合併分點匯入表。只收已知來源，單位維持股，避免零股截斷。"""
    if not db.query("SELECT to_regclass('broker_flow_summary') AS t")[0]['t']:
        return
    rows = db.query("""
        SELECT b.trade_date,b.source,b.top15_net_shares,p.close
        FROM broker_flow_summary b JOIN price_daily p USING(stock_id,trade_date)
        WHERE b.stock_id=%(id)s AND b.trade_date<=%(day)s
        AND b.source IN ('official_csv','nstock_top15') AND b.top15_net_shares IS NOT NULL
        AND p.close>0 AND p.volume>0
    """, {'id': sid, 'day': day})
    save_observations(sid, [(r['trade_date'], r['source'], r['top15_net_shares'], r['close']) for r in rows])


def write(sid, points, summary, tracked, min_days):
    """同一交易提交每日推算和最新狀態。較舊批次不能蓋掉新資料或手動追蹤。"""
    with db._wcursor() as cur:
        cur.execute("""INSERT INTO main_cost_state AS old(stock_id,as_of,tracked,summary)
            VALUES (%s,%s,%s,%s) ON CONFLICT (stock_id) DO UPDATE SET
            as_of=excluded.as_of, tracked=old.tracked OR excluded.tracked, summary=excluded.summary,
            updated_at=now() WHERE old.as_of<=excluded.as_of RETURNING tracked""",
            (sid,summary['date'],tracked,Json(summary)))
        current = cur.fetchone()
        if not current:
            raise ValueError('已存在日期較新的主力成本，拒絕覆寫')
        # 刪除因來源更正而失效的推算點，原始淨額保留。
        cur.execute("""DELETE FROM main_cost_daily WHERE stock_id=%s
                       AND NOT (trade_date=ANY(%s::date[]))""", (sid,[p['date'] for p in points]))
        execute_values(cur, """INSERT INTO main_cost_daily AS old
            (stock_id,trade_date,source,net_shares,raw_close,inventory_shares,excess_sell_shares,days,cost)
            VALUES %s ON CONFLICT (stock_id,trade_date) DO UPDATE SET
            source=excluded.source, net_shares=excluded.net_shares, raw_close=excluded.raw_close,
            inventory_shares=excluded.inventory_shares, excess_sell_shares=excluded.excess_sell_shares,
            days=excluded.days, cost=excluded.cost WHERE old.* IS DISTINCT FROM excluded.*""",
            [(sid,p['date'],p['source'],p['net_shares'],p['close'],p['inventory_shares'],
              p['excess_sell_shares'],p['days'],p['cost'] if p['days']>=min_days else None)
             for p in points],page_size=500)
    return dict(summary, tracked=current['tracked'])
