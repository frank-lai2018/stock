"""多使用者認證與 PostgreSQL Session 管理。

- 密碼雜湊採用 Python 標準庫 hashlib.scrypt（免裝外部套件）＋ hmac.compare_digest。
- Session 採 HttpOnly + SameSite=Lax Cookie；資料庫只存 token 的 SHA-256 雜湊，不存明碼權杖。
- 第一位註冊的使用者自動成為 admin，並將既有的 trade_log（user_id IS NULL）自動歸戶到該帳號。
- 內建登入失敗限速（單一 IP＋帳號 15 分鐘內錯 5 次鎖定 15 分鐘）。

CLI 輔助：
    python -m app.auth create-user <username> <password> [--admin] [--name 顯示名稱]
    python -m app.auth reset-password <username> <new_password>
    python -m app.auth list-users
"""
from __future__ import annotations

import base64
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import re
import secrets
from threading import Lock
import time

from fastapi import Depends, HTTPException, Request, Response

from . import config, db

_USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_REGISTER_ADVISORY_LOCK = 7391824

_ensured = False
_ensure_lock = Lock()


class AuthError(Exception):
    """帶 HTTP 狀態碼的認證例外。"""

    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class LoginRateLimiter:
    """記憶體內滑動視窗登入失敗限速器。"""

    def __init__(self, max_per_account: int = 5, max_per_ip: int = 20, window_seconds: int = 900):
        self.max_per_account = max_per_account
        self.max_per_ip = max_per_ip
        self.window_seconds = window_seconds
        self._lock = Lock()
        self._by_account: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._by_ip: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, bucket: deque[float], now: float) -> None:
        cutoff = now - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

    def check(self, ip: str, username_lower: str) -> None:
        now = time.monotonic()
        with self._lock:
            acct_q = self._by_account[(ip, username_lower)]
            ip_q = self._by_ip[ip]
            self._prune(acct_q, now)
            self._prune(ip_q, now)
            if len(acct_q) >= self.max_per_account or len(ip_q) >= self.max_per_ip:
                oldest = acct_q[0] if len(acct_q) >= self.max_per_account else ip_q[0]
                wait_min = max(1, int((self.window_seconds - (now - oldest) + 59) // 60))
                raise AuthError(429, f"登入失敗次數過多，請於 {wait_min} 分鐘後再試")

    def record_failure(self, ip: str, username_lower: str) -> None:
        now = time.monotonic()
        with self._lock:
            self._by_account[(ip, username_lower)].append(now)
            self._by_ip[ip].append(now)

    def record_success(self, ip: str, username_lower: str) -> None:
        with self._lock:
            self._by_account.pop((ip, username_lower), None)

    def clear_user(self, username_lower: str) -> None:
        with self._lock:
            for k in [k for k in self._by_account if k[1] == username_lower]:
                self._by_account.pop(k, None)

    def reset(self) -> None:
        with self._lock:
            self._by_account.clear()
            self._by_ip.clear()


rate_limiter = LoginRateLimiter()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    salt_b64 = base64.b64encode(salt).decode("ascii")
    dk_b64 = base64.b64encode(dk).decode("ascii")
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt_b64}${dk_b64}"


def verify_password(password: str, stored_hash: str) -> bool:
    if not password or not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        salt = base64.b64decode(parts[4].encode("ascii"))
        expected = base64.b64decode(parts[5].encode("ascii"))
    except Exception:
        return False
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=len(expected),
    )
    return hmac.compare_digest(derived, expected)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def normalize_username(username: str) -> str:
    cleaned = (username or "").strip()
    if not _USERNAME_RE.match(cleaned):
        raise AuthError(422, "帳號需為 3～32 碼英數字或 _ . -")
    return cleaned


def validate_password(password: str) -> str:
    if not isinstance(password, str) or len(password) < 8:
        raise AuthError(422, "密碼長度至少需要 8 碼")
    if len(password) > 128:
        raise AuthError(422, "密碼長度不可超過 128 碼")
    return password


def ensure_tables() -> None:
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


def ensure_trade_log_user_column() -> None:
    """若 trade_log 已存在，補齊 user_id 外鍵與索引（冪等操作）。"""
    exists = db.query("SELECT to_regclass('public.trade_log') AS t")[0]["t"]
    if not exists:
        return
    db.execute("ALTER TABLE trade_log ADD COLUMN IF NOT EXISTS user_id INTEGER REFERENCES app_user(id)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_trade_log_user_stock ON trade_log(user_id, stock_id)")


def has_any_users() -> bool:
    """純唯讀檢查是否已建立任何帳號（GET /api/auth/me 不寫 DB）。"""
    exists = db.query("SELECT to_regclass('public.app_user') AS t")[0]["t"]
    if not exists:
        return False
    row = db.query("SELECT EXISTS (SELECT 1 FROM app_user) AS has_users")[0]
    return bool(row["has_users"])


def is_registration_allowed() -> bool:
    """純唯讀讀取公開註冊開關（資料庫設定優先於 .env 預設值）。"""
    exists = db.query("SELECT to_regclass('public.app_setting') AS t")[0]["t"]
    if exists:
        rows = db.query("SELECT value FROM app_setting WHERE key = 'allow_register'")
        if rows:
            return str(rows[0]["value"]).strip().lower() in ("1", "true", "yes")
    return bool(config.AUTH_ALLOW_REGISTER)


def _allow_register_on_cursor(cur) -> bool:
    cur.execute("SELECT to_regclass('public.app_setting') AS t")
    row = cur.fetchone()
    if row and row.get("t"):
        cur.execute("SELECT value FROM app_setting WHERE key = 'allow_register'")
        srow = cur.fetchone()
        if srow is not None:
            return str(srow["value"]).strip().lower() in ("1", "true", "yes")
    return bool(config.AUTH_ALLOW_REGISTER)


def set_registration_allowed(enabled: bool) -> bool:
    ensure_tables()
    val = "true" if enabled else "false"
    db.execute(
        "INSERT INTO app_setting (key, value, updated_at) VALUES ('allow_register', %(v)s, now()) "
        "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()",
        {"v": val},
    )
    return bool(enabled)


def _serialize_user(row: dict, expires_at: datetime | None = None) -> dict:
    out = {
        "id": int(row["id"]),
        "username": row["username"],
        "display_name": row.get("display_name") or row["username"],
        "role": row.get("role") or "user",
    }
    if expires_at is not None:
        out["expires_at"] = expires_at.isoformat() if isinstance(expires_at, datetime) else str(expires_at)
    return out


def register_user(
    username: str,
    password: str,
    display_name: str | None = None,
    *,
    force_admin: bool = False,
    bypass_allow_check: bool = False,
) -> tuple[dict, int]:
    """建立新帳號。

    回傳 (user_dict, claimed_trades)。
    當資料庫內尚無任何使用者時，第一位使用者自動設為 admin，並自動將既有
    trade_log 中 user_id IS NULL 的歷史紀錄歸戶到該帳號。
    """
    ensure_tables()
    clean_user = normalize_username(username)
    validate_password(password)
    clean_name = (display_name or "").strip()[:80] or clean_user
    pw_hash = hash_password(password)

    with db._wcursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(%s)", (_REGISTER_ADVISORY_LOCK,))
        cur.execute("SELECT count(*) AS n FROM app_user")
        existing_count = int(cur.fetchone()["n"])
        is_first = existing_count == 0

        if not is_first and not bypass_allow_check and not _allow_register_on_cursor(cur):
            raise AuthError(403, "目前未開放新帳號註冊，請聯絡管理員")

        cur.execute("SELECT 1 FROM app_user WHERE lower(username) = lower(%(u)s)", {"u": clean_user})
        if cur.fetchone():
            raise AuthError(409, "此帳號已被使用，請更換其他帳號名稱")

        role = "admin" if (is_first or force_admin) else "user"
        cur.execute(
            "INSERT INTO app_user (username, display_name, password_hash, role) "
            "VALUES (%(u)s, %(dn)s, %(ph)s, %(role)s) "
            "RETURNING id, username, display_name, role",
            {"u": clean_user, "dn": clean_name, "ph": pw_hash, "role": role},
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

    return _serialize_user(user_row), claimed_trades


def authenticate_user(username: str, password: str, client_ip: str = "unknown") -> dict:
    ensure_tables()
    clean_user = (username or "").strip()
    user_key = clean_user.lower()
    rate_limiter.check(client_ip, user_key)

    if not clean_user or not password:
        rate_limiter.record_failure(client_ip, user_key)
        raise AuthError(401, "帳號或密碼錯誤")

    rows = db.query(
        "SELECT id, username, display_name, password_hash, role, is_active "
        "FROM app_user WHERE lower(username) = lower(%(u)s)",
        {"u": clean_user},
    )
    if not rows:
        # 避免透過回應時間反推帳號是否存在
        verify_password(password, hash_password("dummy-timing-guard"))
        rate_limiter.record_failure(client_ip, user_key)
        raise AuthError(401, "帳號或密碼錯誤")

    row = rows[0]
    if not row["is_active"]:
        raise AuthError(403, "此帳號已停用")
    if not verify_password(password, row["password_hash"]):
        rate_limiter.record_failure(client_ip, user_key)
        raise AuthError(401, "帳號或密碼錯誤")

    rate_limiter.record_success(client_ip, user_key)
    db.execute("UPDATE app_user SET last_login_at = now() WHERE id = %(id)s", {"id": row["id"]})
    return _serialize_user(row)


def create_session(
    user_id: int,
    *,
    remember: bool = False,
    user_agent: str | None = None,
    ip_addr: str | None = None,
) -> tuple[str, datetime]:
    ensure_tables()
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_token(raw_token)
    days = config.AUTH_REMEMBER_DAYS if remember else config.AUTH_SESSION_DAYS
    expires_at = datetime.now(timezone.utc) + timedelta(days=days)
    db.execute(
        "INSERT INTO app_session (token_hash, user_id, expires_at, user_agent, ip_addr) "
        "VALUES (%(th)s, %(uid)s, %(exp)s, %(ua)s, %(ip)s)",
        {
            "th": token_hash,
            "uid": int(user_id),
            "exp": expires_at,
            "ua": (user_agent or "")[:200] or None,
            "ip": (ip_addr or "")[:64] or None,
        },
    )
    # 順手清理已過期 session，避免表無限成長
    db.execute("DELETE FROM app_session WHERE expires_at < now()")
    return raw_token, expires_at


def get_session_user(raw_token: str | None) -> dict | None:
    if not raw_token:
        return None
    exists = db.query("SELECT to_regclass('public.app_session') AS t")[0]["t"]
    if not exists:
        return None
    th = hash_token(raw_token)
    rows = db.query(
        "SELECT u.id, u.username, u.display_name, u.role, s.expires_at "
        "FROM app_session s "
        "JOIN app_user u ON u.id = s.user_id "
        "WHERE s.token_hash = %(th)s AND s.expires_at > now() AND u.is_active = TRUE",
        {"th": th},
    )
    if not rows:
        return None
    row = rows[0]
    return _serialize_user(row, expires_at=row["expires_at"])


def revoke_session(raw_token: str | None) -> None:
    if not raw_token:
        return
    ensure_tables()
    db.execute("DELETE FROM app_session WHERE token_hash = %(th)s", {"th": hash_token(raw_token)})


def change_password(user_id: int, current_password: str, new_password: str, current_token: str | None = None) -> None:
    ensure_tables()
    validate_password(new_password)
    rows = db.query("SELECT password_hash FROM app_user WHERE id = %(id)s", {"id": int(user_id)})
    if not rows or not verify_password(current_password, rows[0]["password_hash"]):
        raise AuthError(400, "目前密碼不正確")
    new_hash = hash_password(new_password)
    db.execute("UPDATE app_user SET password_hash = %(ph)s WHERE id = %(id)s", {"ph": new_hash, "id": int(user_id)})
    # 撤銷其他裝置的舊 session，保留目前連線
    if current_token:
        db.execute(
            "DELETE FROM app_session WHERE user_id = %(uid)s AND token_hash <> %(th)s",
            {"uid": int(user_id), "th": hash_token(current_token)},
        )
    else:
        db.execute("DELETE FROM app_session WHERE user_id = %(uid)s", {"uid": int(user_id)})


def set_session_cookie(response: Response, raw_token: str, expires_at: datetime) -> None:
    max_age = max(60, int((expires_at - datetime.now(timezone.utc)).total_seconds()))
    response.set_cookie(
        key=config.AUTH_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=config.AUTH_COOKIE_SECURE,
        samesite="lax",
        max_age=max_age,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=config.AUTH_COOKIE_NAME,
        httponly=True,
        secure=config.AUTH_COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


def client_ip_of(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip() or "unknown"
    return (request.client.host if request.client else None) or "unknown"


def optional_auth(request: Request) -> dict | None:
    token = request.cookies.get(config.AUTH_COOKIE_NAME)
    return get_session_user(token)


def require_auth(user: dict | None = Depends(optional_auth)) -> dict:
    if user is None:
        raise HTTPException(status_code=401, detail="請先登入以檢視個人持股與交易資料")
    return user


def require_admin(user: dict = Depends(require_auth)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="僅管理員可存取此功能")
    return user


def _fmt_ts(val) -> str | None:
    if val is None:
        return None
    return val.isoformat() if isinstance(val, datetime) else str(val)


def list_users() -> list[dict]:
    ensure_tables()
    rows = db.query(
        "SELECT id, username, display_name, role, is_active, created_at, last_login_at "
        "FROM app_user ORDER BY id ASC"
    )
    return [
        {
            "id": int(r["id"]),
            "username": r["username"],
            "display_name": r.get("display_name") or r["username"],
            "role": r.get("role") or "user",
            "is_active": bool(r["is_active"]),
            "created_at": _fmt_ts(r.get("created_at")),
            "last_login_at": _fmt_ts(r.get("last_login_at")),
        }
        for r in rows
    ]


def admin_reset_password(target_user_id: int, new_password: str) -> dict:
    ensure_tables()
    validate_password(new_password)
    rows = db.query("SELECT id, username FROM app_user WHERE id = %(id)s", {"id": int(target_user_id)})
    if not rows:
        raise AuthError(404, "找不到指定帳號")
    row = rows[0]
    db.execute(
        "UPDATE app_user SET password_hash = %(ph)s WHERE id = %(id)s",
        {"ph": hash_password(new_password), "id": int(target_user_id)},
    )
    db.execute("DELETE FROM app_session WHERE user_id = %(uid)s", {"uid": int(target_user_id)})
    rate_limiter.clear_user(row["username"].lower())
    return {"id": int(row["id"]), "username": row["username"]}


def admin_set_active(target_user_id: int, is_active: bool, *, acting_admin_id: int) -> dict:
    ensure_tables()
    if int(target_user_id) == int(acting_admin_id) and not is_active:
        raise AuthError(400, "不可停用目前登入的管理員帳號")
    rows = db.execute(
        "UPDATE app_user SET is_active = %(act)s WHERE id = %(id)s "
        "RETURNING id, username, display_name, role, is_active",
        {"act": bool(is_active), "id": int(target_user_id)},
        returning=True,
    )
    if not rows:
        raise AuthError(404, "找不到指定帳號")
    if not is_active:
        db.execute("DELETE FROM app_session WHERE user_id = %(uid)s", {"uid": int(target_user_id)})
    r = rows[0]
    return {
        "id": int(r["id"]),
        "username": r["username"],
        "display_name": r.get("display_name") or r["username"],
        "role": r.get("role") or "user",
        "is_active": bool(r["is_active"]),
    }


def _cli() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="stockselect 使用者帳號管理工具")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_create = sub.add_parser("create-user", help="建立帳號")
    p_create.add_argument("username")
    p_create.add_argument("password")
    p_create.add_argument("--name", default=None, help="顯示名稱")
    p_create.add_argument("--admin", action="store_true", help="設為管理員")

    p_reset = sub.add_parser("reset-password", help="重設密碼並登出該帳號所有裝置")
    p_reset.add_argument("username")
    p_reset.add_argument("password")

    sub.add_parser("list-users", help="列出所有帳號")

    args = parser.parse_args()
    if args.cmd == "create-user":
        user, claimed = register_user(
            args.username,
            args.password,
            args.name,
            force_admin=args.admin,
            bypass_allow_check=True,
        )
        print(f"已建立帳號：{user['username']} (id={user['id']}, role={user['role']})")
        if claimed:
            print(f"已自動將既有的 {claimed} 筆交易紀錄歸戶到此帳號。")
    elif args.cmd == "reset-password":
        ensure_tables()
        validate_password(args.password)
        rows = db.query("SELECT id, username FROM app_user WHERE lower(username) = lower(%(u)s)", {"u": args.username.strip()})
        if not rows:
            raise SystemExit(f"找不到帳號：{args.username}")
        uid = rows[0]["id"]
        db.execute("UPDATE app_user SET password_hash = %(ph)s WHERE id = %(id)s", {"ph": hash_password(args.password), "id": uid})
        db.execute("DELETE FROM app_session WHERE user_id = %(uid)s", {"uid": uid})
        print(f"已重設 {rows[0]['username']} 的密碼並清除舊登入工作階段。")
    elif args.cmd == "list-users":
        ensure_tables()
        rows = db.query("SELECT id, username, display_name, role, is_active, created_at, last_login_at FROM app_user ORDER BY id")
        for r in rows:
            print(f"#{r['id']} {r['username']} ({r['display_name']}) role={r['role']} active={r['is_active']} last_login={r['last_login_at']}")


if __name__ == "__main__":
    _cli()
