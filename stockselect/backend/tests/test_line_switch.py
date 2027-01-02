"""LINE 通知的總開關：關著時每一支通知程式都不發、不留紀錄，打開後照常；只有管理者能改。"""
import importlib.util
import io
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

import notify_daily_decision as daily
import notify_holdings as holdings
import notify_lin_exits as exits
import notify_lin_weekly as weekly
from app import db
from app.repositories import line_log
from app.services import line_notify as ln
from app.services.decision import decision_digest
from app.services.lin import lin_exits
from test_notify_holdings import lot
from test_notify_lin_exits import checked, held
from test_notify_lin_weekly import page

AUTH = ("fake-token-for-unit-tests", "U" + "a" * 32)
THURSDAY = date(2026, 12, 31)
PROGRAMS = {"型態突破日報": (daily, "--failed-jobs", "daily"), "強哥日報": (daily, "--failed-jobs", "daily", "--strategy", "lin_bojin"),
            "連線測試": (daily, "--test"), "週四名單": (weekly,), "賣出提醒": (exits,), "持股診斷": (holdings,)}


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 31, 21, 50, tzinfo=tz)


class SwitchTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.state = self.folder / "inside" / "state.sqlite3"
        self.asked, self.pushed = [], []
        for change in (patch.object(line_log, "STATE", self.state), patch.object(ln, "credentials", return_value=AUTH), patch.object(ln, "_http", side_effect=self.line),
                       patch.object(weekly, "datetime", Clock), patch.object(exits, "datetime", Clock), patch.object(holdings, "datetime", Clock),
                       patch.object(weekly.screen, "report", return_value=page()),
                       patch.object(exits, "MEMORY", self.folder / "lin_exits.json"),
                       patch.object(lin_exits, "report", return_value=checked(held("1101", THURSDAY), as_of=THURSDAY, market=THURSDAY, days=[THURSDAY])),
                       patch.object(db, "query", return_value=[{"d": THURSDAY}]),
                       patch.object(decision_digest, "load_holding_checks", return_value=[lot("1101", "收盤已低於50日均線")])):
            change.start()
            self.addCleanup(change.stop)

    def line(self, token, path, payload=None, retry_key=None, opener=None):
        """假的 LINE：記下每一次連線與送出的內容。"""
        self.asked.append(path)
        if payload:
            self.pushed.append(payload["messages"][0]["text"])
        return 200, {"type": "limited", "value": 200, "totalUsage": 36}, {}

    def run_main(self, program, *args):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            return program.main(list(args)), out.getvalue()

    def recorded(self):
        with closing(sqlite3.connect(self.state)) as conn:
            return conn.execute("SELECT count(*) FROM notifications").fetchone()[0]

    def test_on_until_somebody_turns_it_off(self):
        self.assertIs(ln.is_on(), True)
        for on in (False, False, True):
            self.assertIs(ln.turn(on), on)
            self.assertIs(ln.is_on(), on)
        ln.turn(False)
        self.assertIs(ln.is_on(self.folder / "another.sqlite3"), True)

    def test_off_stops_every_program_and_nothing_is_lost(self):
        for name, (program, *args) in PROGRAMS.items():
            with self.subTest(name):
                ln.turn(False)
                self.asked.clear()
                self.pushed.clear()
                before = self.recorded()
                code, shown = self.run_main(program, *args)
                self.assertEqual((code, self.asked, self.recorded() - before), (0, [], 0))       # 連額度都不查
                self.assertIn("LINE 通知的開關是關著的，這一則沒有發送", shown)
                self.assertFalse(program is exits and exits.MEMORY.exists())                     # 沒有發出去就不算提醒過
                ln.turn(True)
                self.assertEqual(self.run_main(program, *args)[0], 0)
                self.assertEqual((len(self.pushed), self.recorded() - before), (1, 1))

    def test_previews_do_not_look_at_the_switch(self):
        ln.turn(False)
        self.assertIn("🩺 持股診斷", self.run_main(holdings, "--dry-run")[1])

    def test_the_file_from_before_the_switch(self):
        ln.send_once("daily/2026-12-24", "日報")
        with closing(sqlite3.connect(self.state)) as conn:
            conn.execute("DROP TABLE settings")
        self.assertIs(ln.is_on(), True)
        ln.turn(False)
        self.assertEqual(ln.send_once("daily/2026-12-24", "日報")["status"], "off")
        ln.turn(True)
        self.assertEqual(ln.send_once("daily/2026-12-24", "日報")["status"], "duplicate")        # 防重紀錄還在
        self.assertEqual(len(self.pushed), 1)

    def test_the_settings_check_tells_the_state(self):
        for on, words in ((True, "LINE 通知開關：開啟"), (False, "LINE 通知開關：關閉，所有訊息都不發")):
            ln.turn(on)
            code, shown = self.run_main(daily, "--check-config")
            self.assertEqual(code, 0)
            self.assertIn(words, shown)
        self.assertEqual(self.pushed, [])

    @unittest.skipUnless(importlib.util.find_spec("fastapi"), "網頁套件沒有安裝")
    def test_only_an_admin_may_look_and_change(self):
        from fastapi.testclient import TestClient

        from app import auth
        from app.main import app
        people = dict(owner=dict(id=1, role="admin"), member=dict(id=2, role="user"))
        with patch.object(auth, "get_session_user", side_effect=people.get):
            for who, status in ((None, 401), ("member", 403)):
                client = TestClient(app, cookies={auth.config.AUTH_COOKIE_NAME: who} if who else None)
                self.assertEqual((client.get("/api/line").status_code, client.put("/api/line", json={"on": False}).status_code), (status, status))
            self.assertIs(ln.is_on(), True)
            owner = TestClient(app, cookies={auth.config.AUTH_COOKIE_NAME: "owner"})
            self.assertEqual(owner.get("/api/line").json(), {"on": True})
            for on in (False, True, False):
                self.assertEqual(owner.put("/api/line", json={"on": on}).json(), {"on": on})
                self.assertEqual((owner.get("/api/line").json(), ln.is_on()), ({"on": on}, on))
            self.assertEqual(owner.put("/api/line", json={}).status_code, 422)
            self.assertIs(ln.is_on(), False)


if __name__ == "__main__":
    unittest.main()
