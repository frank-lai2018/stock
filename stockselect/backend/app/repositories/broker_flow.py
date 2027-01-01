"""券商分點：每日彙總和明細（broker_flow_summary、broker_flow_detail）、匯入時核對用的行情，以及本機的匯入紀錄（imports.sqlite3）。"""
from contextlib import closing, contextmanager
import sqlite3

from .. import db

SUMMARY_SCHEMA = """CREATE TABLE IF NOT EXISTS broker_flow_summary (
    stock_id VARCHAR(16) NOT NULL,
    trade_date DATE NOT NULL,
    source VARCHAR(24) NOT NULL,
    market VARCHAR(8),
    signal VARCHAR(24),
    buy_volume BIGINT,
    sell_volume BIGINT,
    branch_count INT,
    buy_branches INT,
    sell_branches INT,
    branch_diff INT,
    top15_buy_net_shares BIGINT,
    top15_sell_net_shares BIGINT,
    top15_net_shares BIGINT,
    volume_coverage_pct NUMERIC(8,2),
    concentration_pct NUMERIC(10,4),
    daytrade_buy_shares BIGINT,
    daytrade_buy_pct NUMERIC(8,2),
    gov_bank_net_shares BIGINT,
    digest VARCHAR(64),
    source_url TEXT,
    observed_at TIMESTAMPTZ NOT NULL,
    payload JSONB,
    PRIMARY KEY (stock_id, trade_date, source)
)"""

DETAIL_SCHEMA = """CREATE TABLE IF NOT EXISTS broker_flow_detail (
    stock_id VARCHAR(16) NOT NULL,
    trade_date DATE NOT NULL,
    source VARCHAR(24) NOT NULL,
    broker_id VARCHAR(8) NOT NULL,
    broker_name TEXT,
    buy_shares BIGINT NOT NULL,
    sell_shares BIGINT NOT NULL,
    net_shares BIGINT NOT NULL,
    buy_amount NUMERIC(20,2),
    sell_amount NUMERIC(20,2),
    buy_avg_price NUMERIC(12,4),
    sell_avg_price NUMERIC(12,4),
    is_daytrade BOOLEAN NOT NULL DEFAULT FALSE,
    is_gov_bank BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (stock_id, trade_date, source, broker_id)
)"""

_ensured = False


def ensure_tables():
    global _ensured
    if _ensured:
        return
    db.execute(SUMMARY_SCHEMA)
    db.execute("CREATE INDEX IF NOT EXISTS idx_broker_summary_date ON broker_flow_summary (trade_date DESC)")
    db.execute(DETAIL_SCHEMA)
    db.execute("CREATE INDEX IF NOT EXISTS idx_broker_detail_broker ON broker_flow_detail (broker_id, trade_date DESC)")
    _ensured = True


def enabled():
    """有沒有設定資料庫連線；沒有時只使用本機的匯入紀錄。"""
    return bool(db.DATABASE_URL)


def storage_ready():
    return db.query("SELECT to_regclass('public.broker_flow_summary') AS t")[0]['t'] is not None


# ---- 彙總和明細 ----
def save_summary(row):
    """同一檔、同一天、同一來源已經有紀錄時更新。"""
    db.execute(
        "INSERT INTO broker_flow_summary ("
        " stock_id, trade_date, source, market, signal, buy_volume, sell_volume,"
        " branch_count, buy_branches, sell_branches, branch_diff,"
        " top15_buy_net_shares, top15_sell_net_shares, top15_net_shares,"
        " volume_coverage_pct, concentration_pct, daytrade_buy_shares, daytrade_buy_pct,"
        " gov_bank_net_shares, digest, source_url, observed_at, payload"
        ") VALUES ("
        " %(stock_id)s, %(trade_date)s, %(source)s, %(market)s, %(signal)s, %(buy_volume)s, %(sell_volume)s,"
        " %(branch_count)s, %(buy_branches)s, %(sell_branches)s, %(branch_diff)s,"
        " %(top15_buy_net_shares)s, %(top15_sell_net_shares)s, %(top15_net_shares)s,"
        " %(volume_coverage_pct)s, %(concentration_pct)s, %(daytrade_buy_shares)s, %(daytrade_buy_pct)s,"
        " %(gov_bank_net_shares)s, %(digest)s, %(source_url)s, %(observed_at)s, %(payload)s::jsonb"
        ") ON CONFLICT (stock_id, trade_date, source) DO UPDATE SET "
        " market=EXCLUDED.market, signal=EXCLUDED.signal, buy_volume=EXCLUDED.buy_volume,"
        " sell_volume=EXCLUDED.sell_volume, branch_count=EXCLUDED.branch_count,"
        " buy_branches=EXCLUDED.buy_branches, sell_branches=EXCLUDED.sell_branches,"
        " branch_diff=EXCLUDED.branch_diff, top15_buy_net_shares=EXCLUDED.top15_buy_net_shares,"
        " top15_sell_net_shares=EXCLUDED.top15_sell_net_shares, top15_net_shares=EXCLUDED.top15_net_shares,"
        " volume_coverage_pct=EXCLUDED.volume_coverage_pct, concentration_pct=EXCLUDED.concentration_pct,"
        " daytrade_buy_shares=EXCLUDED.daytrade_buy_shares, daytrade_buy_pct=EXCLUDED.daytrade_buy_pct,"
        " gov_bank_net_shares=EXCLUDED.gov_bank_net_shares, digest=EXCLUDED.digest,"
        " source_url=EXCLUDED.source_url, observed_at=EXCLUDED.observed_at, payload=EXCLUDED.payload",
        row,
    )


def replace_detail(stock_id, day, source, rows):
    """先刪除同一檔、同一天、同一來源的舊明細，再寫入新的。"""
    db.execute(
        "DELETE FROM broker_flow_detail WHERE stock_id=%(s)s AND trade_date=%(d)s AND source=%(src)s",
        {'s': stock_id, 'd': day, 'src': source},
    )
    db.execute_many(
        "INSERT INTO broker_flow_detail ("
        " stock_id, trade_date, source, broker_id, broker_name,"
        " buy_shares, sell_shares, net_shares, buy_amount, sell_amount,"
        " buy_avg_price, sell_avg_price, is_daytrade, is_gov_bank"
        ") VALUES %s",
        rows,
    )


def latest_summaries(stock_ids, day):
    """每檔截至 day 最新的一份彙總，同一天優先取官方 CSV；資料表還沒建立時是空的。"""
    if not storage_ready():
        return []
    return db.query(
        "SELECT DISTINCT ON (stock_id) stock_id, source, payload "
        "FROM broker_flow_summary "
        "WHERE trade_date <= %(d)s AND stock_id = ANY(%(ids)s) "
        "ORDER BY stock_id, trade_date DESC, "
        "  CASE WHEN source = 'official_csv' THEN 0 ELSE 1 END, observed_at DESC",
        {'d': day, 'ids': stock_ids},
    )


def recent_summaries(limit):
    """最近的彙總，由新到舊；資料表還沒建立時是空的。"""
    if not storage_ready():
        return []
    return db.query(
        "SELECT stock_id, trade_date, source, payload FROM broker_flow_summary "
        "ORDER BY trade_date DESC, observed_at DESC LIMIT %(n)s",
        {'n': limit},
    )


# ---- 匯入時核對用的行情 ----
def market(stock_id):
    """股票主檔的市場別；沒有這檔股票時是空的。"""
    return db.query("SELECT stock_id, market FROM stock WHERE stock_id=%(s)s", {'s': stock_id})


def daily_volume(stock_id, day):
    """當日成交量和股票主檔的市場別。"""
    return db.query(
        'SELECT p.volume,s.market FROM price_daily p JOIN stock s USING(stock_id) WHERE p.stock_id=%(s)s AND trade_date=%(d)s',
        {'s': stock_id, 'd': day},
    )


def volume(stock_id, day):
    """當日成交量；還沒有行情時是空的。"""
    return db.query(
        "SELECT trade_date, volume FROM price_daily WHERE stock_id=%(s)s AND trade_date=%(d)s",
        {'s': stock_id, 'd': day},
    )


def recent_volumes(stock_id):
    """近 7 個有成交的交易日，由新到舊。"""
    return db.query(
        "SELECT trade_date, volume, low, high FROM price_daily "
        "WHERE stock_id=%(s)s AND volume > 0 ORDER BY trade_date DESC LIMIT 7",
        {'s': stock_id},
    )


def ranking_candidates(day, limit):
    """當日決策候選股加自選股；查詢寫在夜間也會執行的 fetch_broker_rankings.py。"""
    import fetch_broker_rankings as rankings
    return rankings.candidate_stocks(db, day, limit=limit)


# ---- 本機匯入紀錄：directory/imports.sqlite3 ----
@contextmanager
def imports(directory):
    """開啟匯入紀錄，離開時一次寫入，中途失敗就取消。"""
    with closing(sqlite3.connect(directory / 'imports.sqlite3')) as conn, conn:
        conn.execute('CREATE TABLE IF NOT EXISTS imports(stock_id TEXT,trade_date TEXT,digest TEXT,observed_at TEXT,payload TEXT,PRIMARY KEY(stock_id,trade_date,digest))')
        yield conn


def find_import(conn, stock_id, day, digest):
    """同一份檔案匯入過時的內容，沒有時是 None。"""
    return conn.execute('SELECT payload FROM imports WHERE stock_id=? AND trade_date=? AND digest=?', (stock_id, day, digest)).fetchone()


def add_import(conn, stock_id, day, digest, observed_at, payload):
    conn.execute('INSERT INTO imports VALUES(?,?,?,?,?)', (stock_id, day, digest, observed_at, payload))


def _read_imports(directory, sql, params):
    path = directory / 'imports.sqlite3'
    if not path.exists():
        return []
    with closing(sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro', uri=True)) as conn:
        return conn.execute(sql, params).fetchall()


def recent_imports(directory, limit):
    """最近匯入的（股票, 日期, 內容），由新到舊；檔案還沒建立時是空的。"""
    return _read_imports(
        directory,
        'SELECT stock_id, trade_date, payload FROM imports ORDER BY trade_date DESC, observed_at DESC LIMIT ?',
        (limit,))


def imports_until(directory, stock_ids, day):
    """指定股票截至 day 匯入的（股票, 內容），由舊到新；檔案還沒建立時是空的。"""
    return _read_imports(
        directory,
        'SELECT stock_id,payload FROM imports WHERE trade_date<=? AND stock_id IN ('
        + ','.join('?' for _ in stock_ids) + ') ORDER BY trade_date,observed_at',
        (day, *stock_ids))
