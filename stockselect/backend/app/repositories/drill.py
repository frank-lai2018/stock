"""看圖練習的題目和作答（drill_attempt），以及出題、揭曉用的還原日 K。"""
from .. import db

_ensured = False


def ensure_tables():
    global _ensured
    if _ensured:
        return
    db.execute(
        "CREATE TABLE IF NOT EXISTS drill_attempt ("
        " id SERIAL PRIMARY KEY,"
        " stock_id VARCHAR(16) NOT NULL,"      # 不加 stock 外鍵：frank 角色無 REFERENCES 權限
        " as_of DATE NOT NULL,"                # 題目截斷日 T
        " bars_before INT, horizon INT,"
        " created_at TIMESTAMP DEFAULT now(),"
        # ---- 作答 ----
        " answered_at TIMESTAMP,"
        " ans_dir VARCHAR(8),"                 # bull / bear / neutral
        " ans_support NUMERIC, ans_resistance NUMERIC,"
        " ans_entry BOOLEAN, ans_stop NUMERIC,"
        " ans_confidence SMALLINT,"            # 1~5
        " ans_note VARCHAR(300),"
        # ---- 揭曉 ----
        " revealed_at TIMESTAMP,"
        " base_close NUMERIC,"                 # T 日收盤（還原）
        " fwd_ret NUMERIC, fwd_high_pct NUMERIC, fwd_low_pct NUMERIC,"
        " correct BOOLEAN)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_drill_answered ON drill_attempt(answered_at)")
    _ensured = True


# ---- 日 K ----
def random_stock():
    """從選股母體隨機抽一檔。"""
    return db.query("SELECT stock_id FROM mv_stock_snapshot WHERE in_universe "
                    "ORDER BY random() LIMIT 1")


def random_cutoff(stock_id, before, after):
    """隨機抽一個截斷日：含當天往前至少 before 根，之後至少 after 根。"""
    return db.query(
        "SELECT trade_date FROM ("
        "  SELECT trade_date, row_number() OVER (ORDER BY trade_date) rn,"
        "         count(*) OVER () total FROM price_daily"
        "  WHERE stock_id=%(id)s AND adj_close IS NOT NULL) z "
        "WHERE rn >= %(b)s AND rn <= total - %(h)s ORDER BY random() LIMIT 1",
        {"id": stock_id, "b": before, "h": after})


def bars_until(stock_id, day, bars):
    """到 day 為止的最後 bars 根，由舊到新。"""
    return db.query(
        "SELECT trade_date, adj_open AS open, adj_high AS high, adj_low AS low,"
        "       adj_close AS close, volume FROM ("
        "  SELECT *, row_number() OVER (ORDER BY trade_date DESC) rn FROM price_daily"
        "  WHERE stock_id=%(id)s AND adj_close IS NOT NULL AND trade_date <= %(t)s) z "
        "WHERE rn <= %(n)s ORDER BY trade_date", {"id": stock_id, "t": day, "n": bars})


def bars_after(stock_id, day, bars):
    """day 之後的 bars 根，由舊到新。"""
    return db.query(
        "SELECT trade_date, adj_open AS open, adj_high AS high, adj_low AS low,"
        "       adj_close AS close, volume FROM ("
        "  SELECT *, row_number() OVER (ORDER BY trade_date) rn FROM price_daily"
        "  WHERE stock_id=%(id)s AND adj_close IS NOT NULL AND trade_date > %(t)s) z "
        "WHERE rn <= %(n)s ORDER BY trade_date",
        {"id": stock_id, "t": day, "n": bars})


def close_on(stock_id, day):
    return db.query("SELECT adj_close c FROM price_daily WHERE stock_id=%(id)s AND trade_date=%(t)s",
                    {"id": stock_id, "t": day})


# ---- 題目和作答 ----
def add(stock_id, as_of, bars_before, horizon):
    return db.execute("INSERT INTO drill_attempt (stock_id, as_of, bars_before, horizon) "
                      "VALUES (%(s)s, %(t)s, %(b)s, %(h)s) RETURNING id",
                      {"s": stock_id, "t": as_of, "b": bars_before, "h": horizon}, returning=True)[0]["id"]


def answer_state(attempt_id):
    return db.query("SELECT answered_at, revealed_at FROM drill_attempt WHERE id=%(i)s", {"i": attempt_id})


def find(attempt_id):
    return db.query("SELECT * FROM drill_attempt WHERE id=%(i)s", {"i": attempt_id})


def save_answer(attempt_id, direction, support, resistance, entry, stop, confidence, note):
    db.execute(
        "UPDATE drill_attempt SET answered_at=now(), ans_dir=%(d)s, ans_support=%(sp)s,"
        " ans_resistance=%(rs)s, ans_entry=%(e)s, ans_stop=%(st)s, ans_confidence=%(c)s,"
        " ans_note=%(n)s WHERE id=%(i)s",
        {"i": attempt_id, "d": direction, "sp": support, "rs": resistance, "e": entry,
         "st": stop, "c": confidence, "n": note})


def save_result(attempt_id, base_close, fwd_ret, fwd_high_pct, fwd_low_pct, correct):
    db.execute(
        "UPDATE drill_attempt SET revealed_at=now(), base_close=%(b)s, fwd_ret=%(r)s,"
        " fwd_high_pct=%(h)s, fwd_low_pct=%(l)s, correct=%(c)s WHERE id=%(i)s",
        {"i": attempt_id, "b": base_close, "r": fwd_ret, "h": fwd_high_pct, "l": fwd_low_pct, "c": correct})


# ---- 統計（只算已揭曉的）----
_REVEALED = "FROM drill_attempt WHERE revealed_at IS NOT NULL"


def totals():
    return db.query(f"SELECT count(*) n, count(*) FILTER (WHERE correct) ok,"
                    f" avg(fwd_ret) avg_ret {_REVEALED}")[0]


def totals_by_direction():
    return db.query(f"SELECT ans_dir, count(*) n, count(*) FILTER (WHERE correct) ok,"
                    f" avg(fwd_ret) avg_ret {_REVEALED} GROUP BY ans_dir ORDER BY ans_dir")


def totals_by_confidence():
    return db.query(f"SELECT ans_confidence c, count(*) n, count(*) FILTER (WHERE correct) ok "
                    f"{_REVEALED} GROUP BY ans_confidence ORDER BY ans_confidence")


def history(limit):
    return db.query(
        "SELECT d.id, d.stock_id, s.name, d.as_of, d.ans_dir, d.ans_confidence, d.ans_entry,"
        "       d.ans_note, d.correct, d.fwd_ret, d.fwd_high_pct, d.fwd_low_pct, d.revealed_at "
        "FROM drill_attempt d LEFT JOIN stock s ON s.stock_id = d.stock_id "
        "WHERE d.revealed_at IS NOT NULL ORDER BY d.revealed_at DESC LIMIT %(n)s",
        {"n": limit})
