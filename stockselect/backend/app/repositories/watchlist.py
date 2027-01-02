"""自選股的分類、成員，以及檢視時對照用的行情。"""
import json

from .. import db

_ensured = False


def ensure_tables():
    global _ensured
    if _ensured:
        return
    db.execute(
        "CREATE TABLE IF NOT EXISTS watchlist_category ("
        " id SERIAL PRIMARY KEY,"
        " name VARCHAR(60) NOT NULL UNIQUE,"
        " sort INT DEFAULT 0,"
        " created_at TIMESTAMP DEFAULT now())")
    db.execute(
        "CREATE TABLE IF NOT EXISTS watchlist_item ("
        " id SERIAL PRIMARY KEY,"
        " category_id INT NOT NULL REFERENCES watchlist_category(id) ON DELETE CASCADE,"
        " stock_id VARCHAR(16) NOT NULL,"
        " snapshot JSONB,"                          # 加入當下的型態 {breakout, pattern, pattern_name}
        " note VARCHAR(200),"
        " entry_price NUMERIC,"                      # 加入當下收盤（進場價，用來追蹤持有報酬）
        " entry_date DATE,"                          # 加入當下的資料日
        " created_at TIMESTAMP DEFAULT now(),"
        " UNIQUE(category_id, stock_id))")
    db.execute("ALTER TABLE watchlist_item ADD COLUMN IF NOT EXISTS entry_price NUMERIC")   # 舊表補欄
    db.execute("ALTER TABLE watchlist_item ADD COLUMN IF NOT EXISTS entry_date DATE")
    db.execute("CREATE INDEX IF NOT EXISTS idx_wl_item_cat ON watchlist_item(category_id)")
    _ensured = True


# ---- 分類 ----
def categories():
    """全部分類，n 是成員數。"""
    return db.query(
        "SELECT c.id, c.name, c.sort, "
        " (SELECT count(*) FROM watchlist_item i WHERE i.category_id = c.id) AS n "
        "FROM watchlist_category c ORDER BY c.sort, c.id")


def category_exists(category_id):
    return bool(db.query("SELECT 1 FROM watchlist_category WHERE id = %(id)s", {"id": category_id}))


def name_exists(name):
    return bool(db.query("SELECT 1 FROM watchlist_category WHERE name = %(n)s", {"n": name}))


def name_used_by_others(name, category_id):
    return bool(db.query("SELECT 1 FROM watchlist_category WHERE name = %(n)s AND id <> %(id)s",
                         {"n": name, "id": category_id}))


def add_category(name):
    return db.execute("INSERT INTO watchlist_category (name) VALUES (%(n)s) RETURNING id, name",
                      {"n": name}, returning=True)[0]


def rename_category(category_id, name):
    return db.execute("UPDATE watchlist_category SET name = %(n)s WHERE id = %(id)s",
                      {"n": name, "id": category_id})


def delete_category(category_id):
    return db.execute("DELETE FROM watchlist_category WHERE id = %(id)s", {"id": category_id})  # 連帶刪成員（CASCADE）


# ---- 成員 ----
def items(category_id):
    return db.query(
        "SELECT id, stock_id, snapshot, note, entry_price, entry_date, created_at FROM watchlist_item "
        "WHERE category_id = %(c)s ORDER BY created_at DESC, id DESC", {"c": category_id})


def members(category_id):
    """分類成員，順序同清單檢視（新加入的在前）。"""
    return db.query("SELECT id, stock_id FROM watchlist_item WHERE category_id = %(c)s "
                    "ORDER BY created_at DESC, id DESC", {"c": category_id})


def add_item(category_id, stock_id, snapshot, note, entry_price, entry_date):
    """加入一檔，回傳編號；已經在分類裡就更新型態快照，保留原進場價。"""
    return db.execute(
        "INSERT INTO watchlist_item (category_id, stock_id, snapshot, note, entry_price, entry_date) "
        "VALUES (%(c)s, %(s)s, %(snap)s::jsonb, %(note)s, %(px)s, %(dt)s) "
        "ON CONFLICT (category_id, stock_id) DO UPDATE SET snapshot = EXCLUDED.snapshot "
        "RETURNING id",
        {"c": category_id, "s": stock_id, "snap": json.dumps(snapshot) if snapshot else None,
         "note": note, "px": entry_price, "dt": entry_date}, returning=True)[0]["id"]


def add_bulk_item(category_id, stock_id, snapshot, entry_price, entry_date):
    """批次加入其中一檔；已經在分類裡就更新型態快照（沒有新快照時保留舊的），並保留原進場價。"""
    db.execute(
        "INSERT INTO watchlist_item (category_id, stock_id, snapshot, entry_price, entry_date) "
        "VALUES (%(c)s, %(s)s, %(snap)s::jsonb, %(px)s, %(dt)s) "
        "ON CONFLICT (category_id, stock_id) "
        "DO UPDATE SET snapshot = COALESCE(EXCLUDED.snapshot, watchlist_item.snapshot)",
        {"c": category_id, "s": stock_id, "snap": json.dumps(snapshot) if snapshot else None,
         "px": entry_price, "dt": entry_date})


def delete_item(item_id):
    return db.execute("DELETE FROM watchlist_item WHERE id = %(id)s", {"id": item_id})


# ---- 行情 ----
def snapshot_closes(stock_ids):
    return db.query("SELECT stock_id, close, as_of_date FROM mv_stock_snapshot "
                    "WHERE stock_id = ANY(%(ids)s)", {"ids": stock_ids})


def last_close(stock_id):
    return db.query("SELECT adj_close AS close, trade_date FROM price_daily "
                    "WHERE stock_id = %(s)s ORDER BY trade_date DESC LIMIT 1", {"s": stock_id})


def member_snapshots(stock_ids):
    """沒有訊號的成員要顯示的欄位。"""
    return db.query(
        "SELECT stock_id, name, industry, security_type, close, amt20, as_of_date, eps, gross_margin,"
        " rs_rating, eps_yoy, rev_yoy, per_pctile FROM mv_stock_snapshot WHERE stock_id = ANY(%(ids)s)",
        {"ids": stock_ids})


def bars_since(stock_ids, since):
    return db.query(
        "SELECT stock_id, trade_date, adj_high AS high, adj_low AS low, adj_close AS close "
        "FROM price_daily WHERE stock_id = ANY(%(ids)s) AND trade_date >= %(d)s::date "
        "  AND adj_close IS NOT NULL ORDER BY stock_id, trade_date",
        {"ids": stock_ids, "d": since})


def trading_days():
    return [r["trade_date"] for r in
            db.query("SELECT trade_date FROM market_index WHERE index_id='TWSE' ORDER BY trade_date")]


def backtest_returns():
    """各型態、各持有期的平均報酬和勝率；還沒回測過時是空的。"""
    if not db.query("SELECT to_regclass('public.pattern_backtest') AS t")[0]["t"]:
        return []
    return db.query("SELECT pattern, horizon, avg_ret, win_rate FROM pattern_backtest")
