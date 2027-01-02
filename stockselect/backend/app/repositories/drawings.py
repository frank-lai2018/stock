"""K 線手繪圖形（chart_drawing）。points 是 [{timestamp, value}, ...]，時間用毫秒。"""
import json

from .. import db

_ensured = False


def ensure_tables():
    global _ensured
    if _ensured:
        return
    db.execute(
        "CREATE TABLE IF NOT EXISTS chart_drawing ("
        " id SERIAL PRIMARY KEY,"
        " stock_id VARCHAR(16) NOT NULL,"
        " period VARCHAR(2) NOT NULL DEFAULT 'D',"    # D/W/M：不同週期各自一組
        " adj BOOLEAN NOT NULL DEFAULT true,"         # 還原價與否，價位不同故分開存
        " tool VARCHAR(40) NOT NULL,"                 # overlay 名稱
        " points JSONB NOT NULL,"                     # [{timestamp, value}, ...]
        " styles JSONB,"                              # 顏色/線寬（null=用預設）
        " note VARCHAR(200),"
        " created_at TIMESTAMP DEFAULT now(),"
        " updated_at TIMESTAMP DEFAULT now())")
    db.execute("CREATE INDEX IF NOT EXISTS idx_chart_drawing_key "
               "ON chart_drawing(stock_id, period, adj)")
    _ensured = True


def for_alerts():
    """要檢查警報的線；費波南希多層次、雜訊高，不納入。"""
    return db.query("SELECT id, stock_id, period, adj, tool, points, note FROM chart_drawing "
                    "WHERE tool <> 'fibonacciLine' ORDER BY stock_id")


def drawings(stock_id, period, adj):
    return db.query(
        "SELECT id, tool, points, styles, note FROM chart_drawing "
        "WHERE stock_id = %(s)s AND period = %(p)s AND adj = %(a)s ORDER BY id",
        {"s": stock_id, "p": period, "a": adj})


def add(stock_id, period, adj, tool, points, styles, note):
    return db.execute(
        "INSERT INTO chart_drawing (stock_id, period, adj, tool, points, styles, note) "
        "VALUES (%(s)s, %(p)s, %(a)s, %(t)s, %(pt)s::jsonb, %(st)s::jsonb, %(n)s) RETURNING id",
        {"s": stock_id, "p": period, "a": adj, "t": tool, "pt": json.dumps(points),
         "st": json.dumps(styles) if styles else None, "n": note}, returning=True)[0]["id"]


def update(drawing_id, points, styles, note):
    """只改有給的欄位（None 表示不改），回傳更新筆數。"""
    sets, params = [], {"id": drawing_id}
    if points is not None:
        sets.append("points = %(pt)s::jsonb")
        params["pt"] = json.dumps(points)
    if styles is not None:
        sets.append("styles = %(st)s::jsonb")
        params["st"] = json.dumps(styles)
    if note is not None:
        sets.append("note = %(n)s")
        params["n"] = note
    sets.append("updated_at = now()")
    return db.execute(f"UPDATE chart_drawing SET {', '.join(sets)} WHERE id = %(id)s", params)


def delete(drawing_id):
    return db.execute("DELETE FROM chart_drawing WHERE id = %(id)s", {"id": drawing_id})


def clear(stock_id, period, adj):
    return db.execute(
        "DELETE FROM chart_drawing WHERE stock_id = %(s)s AND period = %(p)s AND adj = %(a)s",
        {"s": stock_id, "p": period, "a": adj})
