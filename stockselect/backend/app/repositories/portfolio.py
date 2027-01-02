"""交易帳（trade_log）和持股頁、交易復盤用的行情。"""
from .. import db
from . import users

_ensured = False


def storage_ready():
    """交易帳建立過了沒有；只讀取的程式不會建立資料表。"""
    return bool(db.query("SELECT to_regclass('public.trade_log') AS t")[0]["t"])


def ensure_tables():
    global _ensured
    if _ensured:
        return
    users.ensure_tables()       # trade_log 的 user_id 對應 app_user
    db.execute(
        "CREATE TABLE IF NOT EXISTS trade_log ("
        " id SERIAL PRIMARY KEY,"
        " stock_id   VARCHAR(16) NOT NULL,"
        " action     VARCHAR(4)  NOT NULL,"       # buy / sell
        " trade_date DATE        NOT NULL,"
        " shares     NUMERIC     NOT NULL,"       # 股數
        " price      NUMERIC     NOT NULL,"       # 每股價
        " fee        NUMERIC,"                    # 手續費（該筆總額）
        " tax        NUMERIC,"                    # 證交稅（賣出）
        " trade_type VARCHAR(20),"               # 交易類別（現股/當沖/融資/融券）
        " pnl        NUMERIC,"                    # 券商申報損益（賣出，匯入用）
        " note       VARCHAR(200),"
        " user_id    INTEGER     REFERENCES app_user(id),"
        " created_at TIMESTAMP DEFAULT now())")
    db.execute("ALTER TABLE trade_log ADD COLUMN IF NOT EXISTS trade_type VARCHAR(20)")  # 舊表補欄
    db.execute("ALTER TABLE trade_log ADD COLUMN IF NOT EXISTS pnl NUMERIC")
    db.execute("ALTER TABLE trade_log ADD COLUMN IF NOT EXISTS user_id INTEGER REFERENCES app_user(id)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_trade_stock ON trade_log(stock_id)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_trade_log_user_stock ON trade_log(user_id, stock_id)")
    _ensured = True


def trades(user_id):
    return db.query(
        "SELECT id, stock_id, action, trade_date, shares, price, fee, tax "
        "FROM trade_log WHERE user_id = %(uid)s",
        {"uid": user_id},
    )


def trades_with_type(user_id):
    return db.query(
        "SELECT id, stock_id, action, trade_date, shares, price, fee, tax, trade_type "
        "FROM trade_log WHERE user_id = %(uid)s",
        {"uid": user_id},
    )


def trade_list(user_id, year, stock_id):
    """交易明細，由新到舊；year 和 stock_id 不給就是全部。"""
    conds, params = ["t.user_id = %(uid)s"], {"uid": user_id}
    if year:
        conds.append("extract(year FROM t.trade_date) = %(y)s")
        params["y"] = year
    if stock_id:
        conds.append("t.stock_id = %(sid)s")
        params["sid"] = stock_id.strip()
    where = "WHERE " + " AND ".join(conds)
    return db.query(
        "SELECT t.id, t.stock_id, s.name, t.action, t.trade_date, t.shares, t.price, "
        "t.fee, t.tax, t.trade_type, t.pnl, t.note "
        "FROM trade_log t LEFT JOIN stock s USING(stock_id) "
        f"{where} ORDER BY t.trade_date DESC, t.id DESC",
        params)


def add_trade(user_id, stock_id, action, trade_date, shares, price, fee, tax, trade_type, note):
    """回傳新紀錄的編號。"""
    return db.execute(
        "INSERT INTO trade_log (stock_id, action, trade_date, shares, price, fee, tax, trade_type, note, user_id) "
        "VALUES (%(id)s, %(act)s, %(d)s::date, %(shares)s, %(price)s, %(fee)s, %(tax)s, %(tt)s, %(note)s, %(uid)s) "
        "RETURNING id",
        {"id": stock_id, "act": action, "d": trade_date, "shares": shares, "price": price,
         "fee": fee, "tax": tax, "tt": trade_type, "note": note, "uid": user_id}, returning=True)[0]["id"]


def delete_trade(trade_id, user_id):
    """只能刪除自己的紀錄；回傳刪除筆數。"""
    return db.execute(
        "DELETE FROM trade_log WHERE id=%(id)s AND user_id=%(uid)s",
        {"id": trade_id, "uid": user_id},
    )


def peaks(stock_ids, since):
    """每檔從各自的起始日到現在的最高價和日期（未還原價，對齊實際成交價）。"""
    return db.query(
        "SELECT DISTINCT ON (p.stock_id) p.stock_id, p.trade_date, p.high FROM price_daily p "
        "JOIN unnest(%(ids)s::text[], %(d0)s::date[]) AS r(sid, d0) "
        "  ON p.stock_id = r.sid AND p.trade_date >= r.d0 "
        "ORDER BY p.stock_id, p.high DESC, p.trade_date",
        {"ids": stock_ids, "d0": since})


def review_prices(stock_ids, starts, ends):
    """每檔交易期間的日線，往前多取 400 天供均線和 52 週高點使用。"""
    return db.query(
        "SELECT p.stock_id, p.trade_date, p.close, p.high, p.low, p.adj_close FROM price_daily p "
        "JOIN unnest(%(ids)s::text[], %(d0)s::date[], %(d1)s::date[]) AS r(sid, a, b) "
        "  ON p.stock_id = r.sid AND p.trade_date BETWEEN r.a - 400 AND r.b "
        "ORDER BY p.stock_id, p.trade_date", {"ids": stock_ids, "d0": starts, "d1": ends})


def review_per(stock_ids, starts, ends):
    return db.query(
        "SELECT v.stock_id, v.trade_date, v.per FROM valuation_daily v "
        "JOIN unnest(%(ids)s::text[], %(d0)s::date[], %(d1)s::date[]) AS r(sid, a, b) "
        "  ON v.stock_id = r.sid AND v.trade_date BETWEEN r.a - 10 AND r.b "
        "ORDER BY v.stock_id, v.trade_date", {"ids": stock_ids, "d0": starts, "d1": ends})
