"""強哥研究用的行情，以及兩個本機資料檔：買進對帳（lin_predictions.sqlite3）和直播標題（lin_streams.sqlite3）。"""
from contextlib import closing, contextmanager
import sqlite3

from .. import db
from ..paths import LOCAL_DIR
from . import portfolio

PREDICTIONS = LOCAL_DIR / "lin_predictions.sqlite3"
STREAMS = LOCAL_DIR / "lin_streams.sqlite3"


# ---- 深度回檔 ----
def strong_stocks(day):
    """day 當天 RS 90 以上，而且已公布的最近一季 EPS 為正的股票。"""
    return db.query("""
        SELECT s.stock_id,s.name,s.rs_rating,f.eps
        FROM mv_stock_snapshot s
        CROSS JOIN LATERAL (
            SELECT eps::float8 FROM fundamentals_quarterly
            WHERE stock_id=s.stock_id AND available_date<=%(day)s
            ORDER BY period_date DESC LIMIT 1
        ) f
        WHERE s.as_of_date=%(day)s AND s.security_type='stock' AND s.rs_rating>=90 AND f.eps>0
        ORDER BY s.stock_id
    """, {"day": day})


def last_bars(stock_ids, day, bars):
    """每檔截至 day 最近 bars 根日線（還原價，raw_close 是原始收盤），由舊到新。"""
    return db.query("""
        SELECT * FROM unnest(%(ids)s::text[]) AS s(stock_id)
        CROSS JOIN LATERAL (
            SELECT trade_date,adj_open::float8 AS open,adj_high::float8 AS high,
                   adj_low::float8 AS low,adj_close::float8 AS close,close::float8 AS raw_close,
                   volume,amount::float8 AS amount
            FROM price_daily WHERE stock_id=s.stock_id AND trade_date<=%(day)s
            ORDER BY trade_date DESC LIMIT %(n)s
        ) p ORDER BY s.stock_id,trade_date
    """, {"ids": stock_ids, "day": day, "n": bars})


# ---- 賣出檢查 ----
def trades(user_id, until):
    """一個使用者截至 until 的交易；沒有指定時只看管理者的（LINE 收件人是這台電腦的主人，不能收到別人的持股）。交易帳還沒建立時是空的。"""
    if not portfolio.storage_ready():
        return []
    who = "t.user_id = %(user)s" if user_id is not None else "(t.user_id IS NULL OR u.role = 'admin')"
    return db.query(
        "SELECT t.id, t.user_id, t.stock_id, t.action, t.trade_date, t.shares, t.price, t.fee, t.tax "
        f"FROM trade_log t LEFT JOIN app_user u ON u.id = t.user_id WHERE {who} "
        "AND (%(until)s::date IS NULL OR t.trade_date <= %(until)s) ORDER BY t.trade_date, t.id",
        {"user": user_id, "until": until})


def price_date(until):
    """截至 until 的最新行情日；until 是 None 表示不限。"""
    return db.query("SELECT max(trade_date) AS d FROM price_daily WHERE %(until)s::date IS NULL OR trade_date <= %(until)s", {"until": until})[0]["d"]


def securities(stock_ids):
    """{股票: 名稱和類別}"""
    return {r["stock_id"]: r for r in db.query("SELECT stock_id, name, security_type FROM stock WHERE stock_id = ANY(%(ids)s)", {"ids": stock_ids})}


def exit_bars(stock_ids, since, as_of):
    """檢查出場用的還原低點和收盤，raw_* 是未還原的價格；由舊到新。"""
    return db.query("SELECT stock_id, trade_date, adj_low AS low, adj_close AS close, low AS raw_low, high AS raw_high, close AS raw_close FROM price_daily "
                    "WHERE stock_id = ANY(%(ids)s) AND trade_date BETWEEN %(since)s AND %(as_of)s ORDER BY stock_id, trade_date",
                    {"ids": stock_ids, "since": since, "as_of": as_of})


# ---- 買進預測 ----
def foreign_net(start, end):
    """全市場的最高、最低價和外資買賣超。"""
    return db.query("""
        SELECT p.stock_id, p.trade_date, p.high, p.low, i.foreign_net
        FROM price_daily p LEFT JOIN inst_trades i USING (stock_id,trade_date)
        WHERE p.trade_date BETWEEN %(start)s AND %(end)s
    """, {"start": start, "end": end})


@contextmanager
def predictions(begin=None):
    """開啟對帳檔，離開時一次寫入全部修改，中途失敗就全部取消。

    begin 是 BEGIN 時，每次讀取都看到同一個時間點；BEGIN IMMEDIATE 先鎖定，檢查完再寫入。
    """
    PREDICTIONS.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(PREDICTIONS, timeout=15)) as con, con:
        con.row_factory = sqlite3.Row
        con.executescript("""
            CREATE TABLE IF NOT EXISTS sessions(day TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS snapshots(
                day TEXT PRIMARY KEY, recorded TEXT, genuine INTEGER, ranks TEXT, warning TEXT);
            CREATE TABLE IF NOT EXISTS snapshot_context(
                day TEXT PRIMARY KEY REFERENCES snapshots(day), payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS slips(
                id INTEGER PRIMARY KEY, day TEXT, stock TEXT, act TEXT, shown TEXT,
                video TEXT, second INTEGER, recorded TEXT, author TEXT, voided TEXT, void_by TEXT);
            CREATE UNIQUE INDEX IF NOT EXISTS one_buy ON slips(day,stock) WHERE voided IS NULL;
        """)
        if begin:
            con.execute(begin)
        yield con


def add_sessions(con, days):
    con.executemany("INSERT OR IGNORE INTO sessions VALUES (?)", [(d,) for d in days])


def sessions(con):
    """已經更新過的交易日，由舊到新。"""
    return [r[0] for r in con.execute("SELECT day FROM sessions ORDER BY day")]


def has_session(con, day):
    return bool(con.execute("SELECT 1 FROM sessions WHERE day=?", (day,)).fetchone())


def add_snapshot(con, day, recorded, genuine, ranks, warning):
    """封存當天的名單；已經封存過的不覆蓋，回傳 0。"""
    return con.execute("INSERT OR IGNORE INTO snapshots VALUES (?,?,?,?,?)",
                       (day, recorded, genuine, ranks, warning)).rowcount


def add_context(con, day, payload):
    con.execute("INSERT INTO snapshot_context VALUES (?,?)", (day, payload))


def snapshots(con):
    """每天的封存紀錄，不含名單，由新到舊。"""
    return [dict(r) for r in con.execute(
        "SELECT day,recorded,genuine,warning FROM snapshots ORDER BY day DESC")]


def snapshot(con, day):
    """名單 ranks 和當時的候選範圍 payload；沒有封存時是 None，較早的封存沒有候選範圍。"""
    return con.execute("""SELECT ranks, payload FROM snapshots
                          LEFT JOIN snapshot_context USING(day) WHERE day=?""", (day,)).fetchone()


def is_frozen(day):
    with predictions() as con:
        return bool(con.execute("SELECT 1 FROM snapshots WHERE day=?", (day,)).fetchone())


def context(day):
    """當天封存的候選範圍；檔案還沒建立、沒有封存或沒有候選範圍時是 None。"""
    if not PREDICTIONS.exists():
        return None
    with predictions() as con:
        return con.execute("""SELECT genuine, payload, warning FROM snapshots
                              JOIN snapshot_context USING(day) WHERE day=?""", (day,)).fetchone()


def add_slip(con, day, stock, act, shown, video, second, recorded, author):
    """同一檔同一天已經登錄過時不寫入，回傳 False。"""
    try:
        con.execute("""INSERT INTO slips(day,stock,act,shown,video,second,recorded,author)
                       VALUES(?,?,?,?,?,?,?,?)""",
                    (day, stock, act, shown, video, second, recorded, author))
    except sqlite3.IntegrityError:
        return False
    return True


def void_slip(slip_id, voided, void_by):
    """撤銷一筆登錄；找不到或已經撤銷時回傳 0。"""
    with predictions() as con:
        return con.execute("UPDATE slips SET voided=?,void_by=? WHERE id=? AND voided IS NULL",
                           (voided, void_by, slip_id)).rowcount


def slips(con):
    """有效的登錄，由舊到新。"""
    return [dict(r) for r in con.execute(
        "SELECT id,day,stock,act,shown,video,second FROM slips WHERE voided IS NULL ORDER BY day,stock")]


def disclosures():
    """有效登錄的（首次公開日, 股票）；檔案還沒建立時是空的。"""
    if not PREDICTIONS.exists():
        return []
    with predictions() as con:
        return con.execute("SELECT shown,stock FROM slips WHERE voided IS NULL").fetchall()


# ---- 直播標題 ----
def stock_names():
    """{股票: 名稱}，只有個股。"""
    return {r["stock_id"]: r["name"] for r in db.query(
        "SELECT stock_id,name FROM stock WHERE security_type='stock'")}


def replay_bars(stock_ids, start, end):
    """還原日線，raw_* 是未還原的價格；由舊到新。"""
    return db.query("""
        SELECT stock_id,trade_date,open::float8 raw_open,high::float8 raw_high,low::float8 raw_low,
               close::float8 raw_close,adj_open::float8 AS open,adj_high::float8 AS high,
               adj_low::float8 AS low,adj_close::float8 AS close,volume,amount
        FROM price_daily WHERE stock_id=ANY(%(ids)s) AND trade_date BETWEEN %(lo)s AND %(hi)s
        ORDER BY stock_id,trade_date""", {"ids": stock_ids, "lo": start, "hi": end})


@contextmanager
def streams():
    """開啟直播標題檔，離開時一次寫入全部修改，中途失敗就全部取消。"""
    STREAMS.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(STREAMS)) as con, con:
        con.execute("""CREATE TABLE IF NOT EXISTS episodes (
            video TEXT PRIMARY KEY, payload TEXT NOT NULL, captured_at TEXT NOT NULL)""")
        yield con


def add_episode(con, video, payload, captured_at):
    """已經收錄過的不覆蓋，回傳 0。"""
    return con.execute("INSERT OR IGNORE INTO episodes VALUES(?,?,?)",
                       (video, payload, captured_at)).rowcount


def episode(con, video):
    return con.execute("SELECT payload FROM episodes WHERE video=?", (video,)).fetchone()[0]


def episodes():
    """全部收錄過的（影片, 內容）；檔案還沒建立時是空的。"""
    if not STREAMS.exists():
        return []
    with closing(sqlite3.connect(STREAMS)) as con:
        return con.execute("SELECT video,payload FROM episodes").fetchall()
