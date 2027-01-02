"""帳號、登入紀錄和系統設定（app_user、app_session、app_setting）。"""
from threading import Lock

from .. import config, db

_REGISTER_ADVISORY_LOCK = 7391824

_ensured = False
_ensure_lock = Lock()


class RegistrationClosed(Exception):
    """目前不開放註冊。"""


class UsernameTaken(Exception):
    """帳號名稱已被使用。"""


def ensure_tables():
    global _ensured
    if _ensured:
        return
    with _ensure_lock:
        if _ensured:
            return
        db.execute(
            "CREATE TABLE IF NOT EXISTS app_user ("
            " id            SERIAL PRIMARY KEY,"
            " username      VARCHAR(64)  NOT NULL,"
            " display_name  VARCHAR(80),"
            " password_hash TEXT         NOT NULL,"
            " role          VARCHAR(16)  NOT NULL DEFAULT 'user',"
            " is_active     BOOLEAN      NOT NULL DEFAULT TRUE,"
            " created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),"
            " last_login_at TIMESTAMPTZ)"
        )
        db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_app_user_username_lower "
            "ON app_user (lower(username))"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS app_session ("
            " token_hash VARCHAR(64) PRIMARY KEY,"
            " user_id    INTEGER     NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,"
            " expires_at TIMESTAMPTZ NOT NULL,"
            " created_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
            " user_agent VARCHAR(200),"
            " ip_addr    VARCHAR(64))"
        )
        db.execute("CREATE INDEX IF NOT EXISTS idx_app_session_user ON app_session(user_id)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_app_session_expires ON app_session(expires_at)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS app_setting ("
            " key        VARCHAR(64) PRIMARY KEY,"
            " value      TEXT        NOT NULL,"
            " updated_at TIMESTAMPTZ NOT NULL DEFAULT now())"
        )
        ensure_trade_log_user_column()
        _ensured = True


def ensure_trade_log_user_column():
    """若 trade_log 已存在，補齊 user_id 外鍵與索引（冪等操作）。"""
    exists = db.query("SELECT to_regclass('public.trade_log') AS t")[0]["t"]
    if not exists:
        return
    db.execute("ALTER TABLE trade_log ADD COLUMN IF NOT EXISTS user_id INTEGER REFERENCES app_user(id)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_trade_log_user_stock ON trade_log(user_id, stock_id)")


def has_any_users():
    """純唯讀檢查是否已建立任何帳號（GET /api/auth/me 不寫 DB）。"""
    exists = db.query("SELECT to_regclass('public.app_user') AS t")[0]["t"]
    if not exists:
        return False
    row = db.query("SELECT EXISTS (SELECT 1 FROM app_user) AS has_users")[0]
    return bool(row["has_users"])


def _is_on(value):
    return str(value).strip().lower() in ("1", "true", "yes")


def is_registration_allowed():
    """純唯讀讀取公開註冊開關（資料庫設定優先於 .env 預設值）。"""
    exists = db.query("SELECT to_regclass('public.app_setting') AS t")[0]["t"]
    if exists:
        rows = db.query("SELECT value FROM app_setting WHERE key = 'allow_register'")
        if rows:
            return _is_on(rows[0]["value"])
    return bool(config.AUTH_ALLOW_REGISTER)


def _allow_register_on_cursor(cur):
    cur.execute("SELECT to_regclass('public.app_setting') AS t")
    row = cur.fetchone()
    if row and row.get("t"):
        cur.execute("SELECT value FROM app_setting WHERE key = 'allow_register'")
        srow = cur.fetchone()
        if srow is not None:
            return _is_on(srow["value"])
    return bool(config.AUTH_ALLOW_REGISTER)


def save_registration_allowed(value):
    db.execute(
        "INSERT INTO app_setting (key, value, updated_at) VALUES ('allow_register', %(v)s, now()) "
        "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()",
        {"v": value},
    )


def register(username, display_name, password_hash, *, force_admin, check_allowed):
    """建立帳號，回傳 (帳號, 歸戶的交易筆數)。

    整段是同一個交易：第一個帳號成為管理員，並接手所有還沒有帳號的交易紀錄。
    """
    with db._wcursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(%s)", (_REGISTER_ADVISORY_LOCK,))
        cur.execute("SELECT count(*) AS n FROM app_user")
        existing_count = int(cur.fetchone()["n"])
        is_first = existing_count == 0

        if not is_first and check_allowed and not _allow_register_on_cursor(cur):
            raise RegistrationClosed

        cur.execute("SELECT 1 FROM app_user WHERE lower(username) = lower(%(u)s)", {"u": username})
        if cur.fetchone():
            raise UsernameTaken

        role = "admin" if (is_first or force_admin) else "user"
        cur.execute(
            "INSERT INTO app_user (username, display_name, password_hash, role) "
            "VALUES (%(u)s, %(dn)s, %(ph)s, %(role)s) "
            "RETURNING id, username, display_name, role",
            {"u": username, "dn": display_name, "ph": password_hash, "role": role},
        )
        user_row = dict(cur.fetchone())

        claimed_trades = 0
        if is_first:
            cur.execute("SELECT to_regclass('public.trade_log') AS t")
            if cur.fetchone()["t"]:
                cur.execute("ALTER TABLE trade_log ADD COLUMN IF NOT EXISTS user_id INTEGER REFERENCES app_user(id)")
                cur.execute("CREATE INDEX IF NOT EXISTS idx_trade_log_user_stock ON trade_log(user_id, stock_id)")
                cur.execute("UPDATE trade_log SET user_id = %(uid)s WHERE user_id IS NULL", {"uid": user_row["id"]})
                claimed_trades = cur.rowcount

    return user_row, claimed_trades


def find_by_username(username):
    return db.query(
        "SELECT id, username, display_name, password_hash, role, is_active "
        "FROM app_user WHERE lower(username) = lower(%(u)s)",
        {"u": username},
    )


def find(user_id):
    return db.query("SELECT id, username FROM app_user WHERE id = %(id)s", {"id": user_id})


def find_password_hash(user_id):
    return db.query("SELECT password_hash FROM app_user WHERE id = %(id)s", {"id": user_id})


def all_users():
    return db.query(
        "SELECT id, username, display_name, role, is_active, created_at, last_login_at "
        "FROM app_user ORDER BY id ASC"
    )


def record_login(user_id):
    db.execute("UPDATE app_user SET last_login_at = now() WHERE id = %(id)s", {"id": user_id})


def set_password(user_id, new_hash):
    db.execute("UPDATE app_user SET password_hash = %(ph)s WHERE id = %(id)s", {"ph": new_hash, "id": user_id})


def set_active(user_id, is_active):
    """回傳更新後的帳號；找不到時是空的。"""
    return db.execute(
        "UPDATE app_user SET is_active = %(act)s WHERE id = %(id)s "
        "RETURNING id, username, display_name, role, is_active",
        {"act": is_active, "id": user_id},
        returning=True,
    )


def add_session(token_hash, user_id, expires_at, user_agent, ip_addr):
    db.execute(
        "INSERT INTO app_session (token_hash, user_id, expires_at, user_agent, ip_addr) "
        "VALUES (%(th)s, %(uid)s, %(exp)s, %(ua)s, %(ip)s)",
        {"th": token_hash, "uid": user_id, "exp": expires_at, "ua": user_agent, "ip": ip_addr},
    )


def session_user(token_hash):
    """登入紀錄對應的帳號；已過期、已停用或資料表還沒建立時是空的。"""
    exists = db.query("SELECT to_regclass('public.app_session') AS t")[0]["t"]
    if not exists:
        return []
    return db.query(
        "SELECT u.id, u.username, u.display_name, u.role, s.expires_at "
        "FROM app_session s "
        "JOIN app_user u ON u.id = s.user_id "
        "WHERE s.token_hash = %(th)s AND s.expires_at > now() AND u.is_active = TRUE",
        {"th": token_hash},
    )


def delete_expired_sessions():
    db.execute("DELETE FROM app_session WHERE expires_at < now()")


def delete_session(token_hash):
    db.execute("DELETE FROM app_session WHERE token_hash = %(th)s", {"th": token_hash})


def delete_sessions(user_id):
    db.execute("DELETE FROM app_session WHERE user_id = %(uid)s", {"uid": user_id})


def delete_other_sessions(user_id, token_hash):
    db.execute(
        "DELETE FROM app_session WHERE user_id = %(uid)s AND token_hash <> %(th)s",
        {"uid": user_id, "th": token_hash},
    )
