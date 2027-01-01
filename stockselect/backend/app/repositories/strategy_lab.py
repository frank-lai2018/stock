"""研究工作台的本機稽核檔（.local/strategy_lab/audit.sqlite3）和交易帳查詢。稽核檔只追加，不修改舊紀錄。"""
from contextlib import contextmanager
from pathlib import Path
import sqlite3

from .. import db
from ..paths import LOCAL_DIR

LOCAL = LOCAL_DIR / 'strategy_lab'


@contextmanager
def connect(write=False, directory=None):
    """write 會建立檔案並在離開時寫入；唯讀而檔案不存在時是 None。"""
    folder = Path(directory or LOCAL)
    path = folder / 'audit.sqlite3'
    if not write and not path.exists():
        yield None
        return
    if write:
        folder.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path if write else path.resolve().as_uri()+'?mode=ro', uri=not write, timeout=20)
    conn.row_factory = sqlite3.Row
    try:
        if write:
            conn.executescript('CREATE TABLE IF NOT EXISTS evidence (id INTEGER PRIMARY KEY, source TEXT, stock_id TEXT, '
                'observed_at TEXT, published_at TEXT, digest TEXT, payload TEXT, UNIQUE(source,stock_id,digest));'
                'CREATE TABLE IF NOT EXISTS trade_journal (id INTEGER PRIMARY KEY, trade_id INTEGER, created_at TEXT, payload TEXT);'
                'CREATE TABLE IF NOT EXISTS paper (id INTEGER PRIMARY KEY, created_at TEXT, digest TEXT UNIQUE, payload TEXT);')
        yield conn
        if write:
            conn.commit()
    finally:
        conn.close()


# ---- 官方公告 ----
def add_evidence(records, directory=None):
    """一次交易寫入全部 (來源, 股票, 觀測時間, 公布時間, 摘要碼, 內容)；同一版內容不重複。回傳新增筆數。"""
    with connect(True, directory) as conn:
        return sum(conn.execute('INSERT OR IGNORE INTO evidence(source,stock_id,observed_at,published_at,digest,payload) VALUES(?,?,?,?,?,?)',
            record).rowcount for record in records)


def evidence(sid, disposal):
    """最近 200 筆，由新到舊；sid 是空的表示全部股票，disposal 只看處置公告。"""
    clauses=[]
    params=[]
    if sid:
        clauses.append('stock_id=?'); params.append(sid)
    if disposal:
        clauses.append("(source LIKE '%punish' OR source LIKE '%disposal_information')")
    with connect() as conn:
        return conn.execute('SELECT * FROM evidence '+('WHERE '+' AND '.join(clauses)+' ' if clauses else '')+'ORDER BY id DESC LIMIT 200', params).fetchall() if conn else []


# ---- 策略履歷 ----
def add_journal(trade_id, created_at, payload):
    with connect(True) as conn:
        conn.execute('INSERT INTO trade_journal(trade_id,created_at,payload) VALUES(?,?,?)',
                     (trade_id, created_at, payload))


def journals(recent):
    """由新到舊；recent 只取最近 200 筆。"""
    with connect() as conn:
        return conn.execute('SELECT * FROM trade_journal ORDER BY id DESC' + (' LIMIT 200' if recent else '')).fetchall() if conn else []


def trade(trade_id):
    return db.query('SELECT id,stock_id,action,trade_date,shares,price FROM trade_log WHERE id=%(id)s', {'id': trade_id})


def own_trade(trade_id, user_id):
    """不是這個使用者的交易時是空的。"""
    return db.query(
        'SELECT id,stock_id,action,trade_date,shares,price FROM trade_log WHERE id=%(id)s AND user_id=%(uid)s',
        {'id': trade_id, 'uid': user_id},
    )


def trades():
    return db.query('SELECT id,stock_id,action,trade_date,shares,price,fee,tax FROM trade_log ORDER BY trade_date,id')


def own_trades(user_id):
    return db.query(
        'SELECT id,stock_id,action,trade_date,shares,price,fee,tax FROM trade_log WHERE user_id=%(uid)s ORDER BY trade_date,id',
        {'uid': user_id},
    )


# ---- 模擬帳戶 ----
def add_paper(created_at, digest, payload):
    """內容和之前某一次完全相同時不重複寫入。"""
    with connect(True) as conn:
        conn.execute("INSERT OR IGNORE INTO paper(created_at,digest,payload) VALUES(?,?,?)",
                     (created_at, digest, payload))


def latest_paper(identity):
    """最新的模擬帳戶，沒有時是 None。identity 是（規則代號、帳戶版本、模式、篩選），全部相同的優先，並標記 current。"""
    with connect() as conn:
        return conn.execute(
            "SELECT payload,created_at,(json_extract(payload,'$.fingerprint')=? "
            "AND json_extract(payload,'$.paper_version')=? AND json_extract(payload,'$.mode')=? "
            "AND json_extract(payload,'$.gate')=?) AS current FROM paper "
            "ORDER BY COALESCE(current,0) DESC,json_extract(payload,'$.as_of') DESC,id DESC LIMIT 1",
            identity).fetchone() if conn else None
