from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import auth, config, db
from app.main import app
from app.repositories import portfolio, users
from app.services.decision import daily_decision, decision_page, strategy_lab as lab


class FakeCursor:
    """模擬 psycopg2 cursor，驗證註冊交易內 SQL 行為與首次使用者歸戶邏輯。"""

    def __init__(self, *, existing_count=0, username_exists=False, has_trade_log=True, claimed=0):
        self.existing_count = existing_count
        self.username_exists = username_exists
        self.has_trade_log = has_trade_log
        self.claimed = claimed
        self.calls = []
        self._last = None
        self.rowcount = 0

    def execute(self, sql, params=None):
        self.calls.append((sql, params))
        if "SELECT count(*) AS n FROM app_user" in sql:
            self._last = {"n": self.existing_count}
        elif "SELECT 1 FROM app_user WHERE lower(username)" in sql:
            self._last = {"?column?": 1} if self.username_exists else None
        elif "INSERT INTO app_user" in sql:
            uid = self.existing_count + 1
            self._last = {
                "id": uid,
                "username": params["u"],
                "display_name": params["dn"],
                "role": params["role"],
            }
        elif "SELECT to_regclass('public.trade_log')" in sql:
            self._last = {"t": "trade_log" if self.has_trade_log else None}
        elif "UPDATE trade_log SET user_id" in sql:
            self.rowcount = self.claimed
            self._last = None
        else:
            self._last = None

    def fetchone(self):
        return self._last


class AuthAndIsolationTest(unittest.TestCase):
    def setUp(self):
        auth.rate_limiter.reset()
        self.addCleanup(app.dependency_overrides.clear)

    def request(self, user, method, path, **params):
        """以某個使用者的身分送出 API 請求；user 是 None 表示沒有登入。"""
        app.dependency_overrides[auth.optional_auth] = lambda: user
        return TestClient(app).request(method, path, params=params)

    def test_scrypt_password_hashing_and_verification(self):
        h1 = auth.hash_password("MyStrongPass123!")
        h2 = auth.hash_password("MyStrongPass123!")
        self.assertNotEqual(h1, h2)  # 隨機 salt
        self.assertTrue(h1.startswith("scrypt$"))
        self.assertTrue(auth.verify_password("MyStrongPass123!", h1))
        self.assertFalse(auth.verify_password("WrongPass123!", h1))
        self.assertFalse(auth.verify_password("", h1))
        self.assertFalse(auth.verify_password("MyStrongPass123!", "plain-text"))

    def test_username_and_password_validation(self):
        self.assertEqual(auth.normalize_username("  Frank_01  "), "Frank_01")
        for bad_u in ("", "ab", "bad user", "user@name", "a" * 33):
            with self.assertRaises(auth.AuthError) as ctx:
                auth.normalize_username(bad_u)
            self.assertEqual(ctx.exception.status_code, 422)
        with self.assertRaises(auth.AuthError) as ctx:
            auth.validate_password("short7!")
        self.assertEqual(ctx.exception.status_code, 422)
        self.assertEqual(auth.validate_password("ValidPass8"), "ValidPass8")

    def test_rate_limiter_blocks_after_repeated_failures_and_resets_on_success(self):
        limiter = auth.LoginRateLimiter(max_per_account=3, max_per_ip=10, window_seconds=900)
        for _ in range(3):
            limiter.check("1.2.3.4", "alice")
            limiter.record_failure("1.2.3.4", "alice")
        with self.assertRaises(auth.AuthError) as ctx:
            limiter.check("1.2.3.4", "alice")
        self.assertEqual(ctx.exception.status_code, 429)

        # 不同帳號不應被同一個帳號的失敗鎖住（未達 IP 總上限前）
        limiter.check("1.2.3.4", "bob")
        limiter.record_success("1.2.3.4", "alice")
        limiter.check("1.2.3.4", "alice")

    def test_first_registered_user_becomes_admin_and_claims_legacy_trades(self):
        cur = FakeCursor(existing_count=0, has_trade_log=True, claimed=42)

        @contextmanager
        def fake_wcursor():
            yield cur

        with patch.object(users, "ensure_tables"), patch.object(db, "_wcursor", fake_wcursor):
            user, claimed = auth.register_user("frank", "Password123!", "Frank")

        self.assertEqual(user["role"], "admin")
        self.assertEqual(user["id"], 1)
        self.assertEqual(claimed, 42)
        self.assertTrue(any("UPDATE trade_log SET user_id" in sql for sql, _ in cur.calls))

    def test_second_user_is_regular_user_and_never_claims_legacy_trades(self):
        cur = FakeCursor(existing_count=1, has_trade_log=True, claimed=99)

        @contextmanager
        def fake_wcursor():
            yield cur

        with patch.object(users, "ensure_tables"), patch.object(db, "_wcursor", fake_wcursor), \
             patch.object(config, "AUTH_ALLOW_REGISTER", True):
            user, claimed = auth.register_user("alice", "Password123!")

        self.assertEqual(user["role"], "user")
        self.assertEqual(claimed, 0)
        self.assertFalse(any("UPDATE trade_log SET user_id" in sql for sql, _ in cur.calls))

    def test_closed_registration_blocks_non_first_user(self):
        cur = FakeCursor(existing_count=1)

        @contextmanager
        def fake_wcursor():
            yield cur

        with patch.object(users, "ensure_tables"), patch.object(db, "_wcursor", fake_wcursor), \
             patch.object(config, "AUTH_ALLOW_REGISTER", False):
            with self.assertRaises(auth.AuthError) as ctx:
                auth.register_user("bob", "Password123!")
            self.assertEqual(ctx.exception.status_code, 403)

    def test_require_auth_rejects_unauthenticated_and_allows_user(self):
        with self.assertRaises(HTTPException) as ctx:
            auth.require_auth(None)
        self.assertEqual(ctx.exception.status_code, 401)

        u = {"id": 7, "username": "frank", "role": "admin"}
        self.assertEqual(auth.require_auth(u), u)

    def test_portfolio_and_trade_endpoints_isolate_by_user_id(self):
        user_a = {"id": 1, "username": "alice", "role": "admin"}
        user_b = {"id": 2, "username": "bob", "role": "user"}

        with patch.object(portfolio, "ensure_tables"), patch.object(db, "query", return_value=[]) as q:
            res = self.request(user_b, "GET", "/api/portfolio").json()
            self.assertEqual(res["items"], [])
            sql, params = q.call_args.args
            self.assertIn("WHERE user_id = %(uid)s", sql)
            self.assertEqual(params, {"uid": 2})

        with patch.object(portfolio, "ensure_tables"), patch.object(db, "query", return_value=[]) as q:
            res = self.request(user_a, "GET", "/api/trades/review").json()
            self.assertEqual(res["count"], 0)
            sql, params = q.call_args.args
            self.assertIn("WHERE user_id = %(uid)s", sql)
            self.assertEqual(params, {"uid": 1})

        with patch.object(portfolio, "ensure_tables"), patch.object(db, "query", return_value=[]) as q:
            self.request(user_b, "GET", "/api/trades", year=2026, stock_id="2330")
            sql, params = q.call_args.args
            self.assertIn("t.user_id = %(uid)s", sql)
            self.assertEqual(params["uid"], 2)
            self.assertEqual(params["sid"], "2330")

        # IDOR 防護：User B 刪除不屬於自己的交易必須回 404
        with patch.object(portfolio, "ensure_tables"), patch.object(db, "execute", return_value=0) as ex:
            self.assertEqual(self.request(user_b, "DELETE", "/api/trades/999").status_code, 404)
            sql, params = ex.call_args.args
            self.assertIn("AND user_id=%(uid)s", sql)
            self.assertEqual(params, {"id": 999, "uid": 2})

        # 沒有登入時，所有交易帳 API 都不能使用
        with patch.object(db, "query") as q, patch.object(db, "execute") as ex:
            for method, path in (("GET", "/api/portfolio"), ("GET", "/api/trades/review"), ("GET", "/api/trades"),
                                 ("DELETE", "/api/trades/999")):
                self.assertEqual(self.request(None, method, path).status_code, 401, path)
            q.assert_not_called()
            ex.assert_not_called()

    def test_daily_decision_hides_holdings_for_guest_and_isolates_logged_in_user(self):
        source = {"as_of": "2026-10-22", "items": [], "scanned": 0, "data_health": {"healthy": True}}
        coverage = [
            {"market": m, "trade_date": date(2026, 10, d), "n": 100}
            for m in ("上市", "上櫃")
            for d in (19, 20, 21, 22)
        ]

        with patch.object(decision_page, "_cached_scan", return_value=source), \
             patch.object(decision_page.pipeline_health, "expected_day", return_value=date(2026, 10, 22)), \
             patch.object(db, "query", return_value=coverage), \
             patch.object(daily_decision, "calibration_rows", return_value=[]), \
             patch.object(daily_decision, "current_holdings", return_value={"items": [], "stock_ids": set(), "industry_counts": {}}) as h, \
             patch.object(daily_decision, "market_regime", return_value={"above": True}), \
             patch.object(decision_page.decision_snapshots, "latest", return_value=None), \
             patch.object(decision_page.decision_themes, "attach_display_themes"), \
             patch.object(decision_page.entry_conditions, "attach"):
            # 未登入 HTTP 請求（user=None）：不可讀個人交易帳
            guest_res = self.request(None, "GET", "/api/screen/daily-decision", account_kind="personal").json()
            self.assertEqual(h.call_count, 0)
            self.assertTrue(guest_res["holdings_auth_required"])

            # 已登入使用者：只讀該使用者自己的持股
            authed_res = self.request({"id": 42, "username": "bob", "role": "user"},
                                      "GET", "/api/screen/daily-decision", account_kind="personal").json()
            self.assertEqual(h.call_count, 1)
            self.assertEqual(h.call_args.kwargs, {"user_id": 42, "include_legacy_journals": False})
            self.assertFalse(authed_res["holdings_auth_required"])

    def test_decision_snapshot_blocks_personal_snapshot_for_guest_and_non_admin(self):
        with patch.object(decision_page.decision_snapshots, "latest") as latest:
            for user, status in ((None, "auth_required"), ({"id": 2, "role": "user"}, "unavailable")):
                response = self.request(user, "GET", "/api/screen/daily-decision/snapshot", account_kind="personal")
                self.assertEqual(response.json(), {"status": status, "snapshot": None})
            latest.assert_not_called()

    def test_strategy_lab_hides_private_journals_for_guest_and_isolates_users(self):
        with tempfile.TemporaryDirectory() as folder, patch("app.repositories.strategy_lab.LOCAL", folder):
            # 模擬 User 1 與 User 2 各自建立履歷
            with patch("app.db.query", return_value=[{"id": 10, "stock_id": "2330", "action": "buy", "trade_date": date(2026, 11, 1), "shares": 1000, "price": 900}]):
                lab.save_journal(10, {"strategy": "A", "version": "v1", "signal_date": "2026-11-01"}, user_id=1)
            with patch("app.db.query", return_value=[{"id": 20, "stock_id": "2383", "action": "buy", "trade_date": date(2026, 11, 2), "shares": 1000, "price": 500}]):
                lab.save_journal(20, {"strategy": "B", "version": "v2", "signal_date": "2026-11-02"}, user_id=2)

            j1 = lab.journals(user_id=1)
            j2 = lab.journals(user_id=2)
            self.assertEqual([r["trade_id"] for r in j1], [10])
            self.assertEqual([r["trade_id"] for r in j2], [20])

            # 未登入查看策略研究室：回傳空 journals/attribution 並標記 private_locked
            with patch("app.services.decision.research_results.fingerprint", return_value="fp"), \
                 patch("app.services.decision.research_jobs.status", return_value={"status": "idle"}), \
                 patch("app.services.decision.walk_forward.load_report", return_value={"status": "unavailable"}):
                guest_ov = self.request(None, "GET", "/api/strategy-lab").json()
                self.assertTrue(guest_ov["private_locked"])
                self.assertEqual(guest_ov["journals"], [])
                self.assertEqual(guest_ov["attribution"], [])

    def test_require_admin_and_admin_user_operations(self):
        with self.assertRaises(HTTPException) as ctx:
            auth.require_admin({"id": 2, "username": "bob", "role": "user"})
        self.assertEqual(ctx.exception.status_code, 403)

        admin = {"id": 1, "username": "frank", "role": "admin"}
        self.assertEqual(auth.require_admin(admin), admin)

        # 不可停用自己
        with patch.object(users, "ensure_tables"):
            with self.assertRaises(auth.AuthError) as ctx:
                auth.admin_set_active(1, False, acting_admin_id=1)
            self.assertEqual(ctx.exception.status_code, 400)

        # 停用他人時必須清掉其所有 session
        with patch.object(users, "ensure_tables"), \
             patch.object(db, "execute", side_effect=[
                 [{"id": 2, "username": "bob", "display_name": "Bob", "role": "user", "is_active": False}],
                 1,
             ]) as ex:
            out = auth.admin_set_active(2, False, acting_admin_id=1)
            self.assertFalse(out["is_active"])
            self.assertEqual(ex.call_count, 2)
            self.assertIn("DELETE FROM app_session", ex.call_args_list[1].args[0])

        # 重設密碼會更新雜湊、撤銷舊 session 並解除鎖定
        for _ in range(5):
            auth.rate_limiter.record_failure("9.9.9.9", "bob")
        with self.assertRaises(auth.AuthError):
            auth.rate_limiter.check("9.9.9.9", "bob")

        with patch.object(users, "ensure_tables"), \
             patch.object(db, "query", return_value=[{"id": 2, "username": "bob"}]), \
             patch.object(db, "execute") as ex:
            res = auth.admin_reset_password(2, "NewTempPass123!")
            self.assertEqual(res, {"id": 2, "username": "bob"})
            self.assertEqual(ex.call_count, 2)
            self.assertIn("UPDATE app_user SET password_hash", ex.call_args_list[0].args[0])
            self.assertIn("DELETE FROM app_session", ex.call_args_list[1].args[0])
        auth.rate_limiter.check("9.9.9.9", "bob")  # 鎖定已解除

        # 資料庫 app_setting 優先於 .env 預設值
        with patch.object(config, "AUTH_ALLOW_REGISTER", True), \
             patch.object(db, "query", side_effect=[[{"t": "app_setting"}], [{"value": "false"}]]):
            self.assertFalse(users.is_registration_allowed())


if __name__ == "__main__":
    unittest.main()
