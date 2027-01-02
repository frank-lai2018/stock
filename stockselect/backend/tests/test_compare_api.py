import inspect
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from contextlib import closing, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import compare_api
import compare_rules
from app import rules_version
from app.main import app
from compare_api import Side, Stop, connect, expand, fill

BACKEND = compare_rules.BACKEND
APP = f"{BACKEND}/app"
VALUES = {"day": "2026-12-31", "category": [2, 3], "trade": 7}


class RequestTest(unittest.TestCase):
    def read(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "requests.txt")
            path.write_text(text, "utf-8")
            return compare_api.load_requests(path)

    def test_every_operation_needs_a_request(self):
        api, requests = app.openapi(), compare_api.load_requests(compare_api.REQUESTS)
        compare_api.check_coverage(api, requests)
        one_each = {compare_api.operation(api, *request[:2]): request for request in requests}
        for name in one_each:
            with self.assertRaises(Stop) as stopped:
                compare_api.check_coverage(api, [request for other, request in one_each.items() if other != name])
            self.assertEqual(str(stopped.exception).splitlines()[1:], [f"  沒有請求：{name}"])

    def test_unknown_url_stops(self):
        with self.assertRaisesRegex(Stop, "API 文件裡找不到：GET /api/none"):
            compare_api.check_coverage(app.openapi(), [*compare_api.load_requests(compare_api.REQUESTS), ("GET", "/api/none", 200, None, None)])

    def test_reads_status_body_and_name(self):
        self.assertEqual(self.read('# 說明\n\nGET /api/a?x={1,2}\nPOST /api/b 404 {"id": "{trade}"} -> made\n'),
                         [("GET", "/api/a?x={1,2}", 200, None, None), ("POST", "/api/b", 404, {"id": "{trade}"}, "made")])
        with self.assertRaisesRegex(Stop, "第 2 行"):
            self.read("GET /api/a\nget /api/b\n")

    def test_expands_lists_and_values(self):
        self.assertEqual(expand("/a/{2330,2317}?tf={D,W}", {}), ["/a/2330?tf=D", "/a/2330?tf=W", "/a/2317?tf=D", "/a/2317?tf=W"])
        self.assertEqual(expand("/a/{category}?d={day}", VALUES), ["/a/2?d=2026-12-31", "/a/3?d=2026-12-31"])
        self.assertEqual(fill({"id": "{trade}", "on": "{day}", "rows": [{"id": "{trade}"}], "text": "a {day}"}, VALUES),
                         {"id": 7, "on": "2026-12-31", "rows": [{"id": 7}], "text": "a {day}"})

    def test_malformed_requests_cover_typed_parameters_and_bodies(self):
        api, found = app.openapi(), {}
        for path, methods in api["paths"].items():
            for method, details in methods.items():
                found[f"{method} {path}"] = compare_api.malformed(api, path, details)
        self.assertEqual(found["get /api/health"], None)
        self.assertEqual(found["get /api/watchlist/{cid}/items"], ("/api/watchlist/x/items", None))
        self.assertEqual(found["post /api/auth/login"][1]["username"], [[]])
        self.assertIn("bars=x", found["get /api/stock/{stock_id}/prices"][0])


class CleanTest(unittest.TestCase):
    def setUp(self):
        self.side = Side.__new__(Side)
        self.side.folder = Path(tempfile.gettempdir(), "old")
        self.side.started = datetime.now(compare_api.TAIPEI) - timedelta(minutes=2)
        self.side.labels, self.side.results = Counter(), {}

    def test_only_times_during_the_run_are_replaced(self):
        now = datetime.now(compare_api.TAIPEI) - timedelta(seconds=5)
        clean = self.side.clean
        for text in (now.isoformat(), f"{now:%Y-%m-%d %H:%M:%S}", f"{now:%H:%M:%S}", now.astimezone(timezone.utc).isoformat()):
            self.assertEqual(clean(f"更新 {text}"), "更新 （執行時間）", text)
        self.assertEqual(clean(f"lin_{now:%Y%m%d_%H%M%S_%f}.zip"), "lin_（執行時間）.zip")
        self.assertEqual(clean(f"{now.astimezone(timezone.utc):%Y-%m-%dT%H:%M:%S}"), "（執行時間，世界時間）")
        for text in ("2026-12-31", "2026-12-31T21:30:00+08:00", "2026-12-31 18:00", (now - timedelta(hours=1)).isoformat(), "20261231_213000"):
            self.assertEqual(clean(text), text)

    def test_expiry_keeps_the_number_of_days(self):
        now = datetime.now(compare_api.TAIPEI) - timedelta(seconds=5)
        self.assertEqual([self.side.clean((now + timedelta(days=days)).isoformat()) for days in (7, 30)],
                         ["（執行時間＋7 天）", "（執行時間＋30 天）"])

    def test_folder_database_and_listed_fields_are_replaced(self):
        value = {"path": str(self.side.folder / "a.json"), "payload": json.dumps({"path": str(self.side.folder)}), "price": 12.5,
                 "database": "compare_old", "token_hash": "abc", "rows": [("2330", None)]}
        self.assertEqual(self.side.clean(value), {
            "path": f"（暫存資料夾）{os.sep}a.json", "payload": {"path": "（暫存資料夾）"}, "price": 12.5,
            "database": "（測試資料庫）", "token_hash": "（不比對：登入權杖是亂數）", "rows": [["2330", None]]})

    def test_repeated_items_are_numbered(self):
        for value in (1, 2):
            self.side.record("請求 GET /api/a", value)
        self.assertEqual(self.side.results, {"請求 GET /api/a": "1", "請求 GET /api/a（第 2 次）": "2"})

    def test_lists_clearly_slower_operations(self):
        spent = {"GET /api/a": [1, 2], "GET /api/b": [10, 11], "GET /api/c": [.1, .4], "GET /api/d": [2, 1]}
        self.assertEqual(compare_api.slower(spent), ["GET /api/a：1.0 → 2.0 秒"])


class IsolationTest(unittest.TestCase):
    def isolated(self, program, inside, *arguments):
        """在隔離環境執行一段程式，回傳執行結果，以及每個程序被擋下的對象。"""
        (inside / "sitecustomize.py").write_text(f"{inspect.getsource(compare_api.isolate)}\n\nisolate({str(inside)!r})\n", "utf-8")
        (inside / "program.py").write_text(program, "utf-8")
        done = subprocess.run([sys.executable, inside / "program.py", *arguments], capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PYTHONPATH": str(inside), "PYTHONUTF8": "1"})
        return done, [path.read_text("utf-8").splitlines() for path in inside.glob("blocked-*.txt")]

    def test_attempts_at_the_same_moment_are_all_recorded(self):
        """update_market_activity.py 同時下載好幾項，漏記一項就會出現假的差異。"""
        program = """
import socket, threading
start = threading.Barrier(4)


def connect(thread):
    for i in range(50):
        start.wait()
        try:
            socket.getaddrinfo(f"{thread}-{i}.example", 80)
        except ConnectionRefusedError:
            pass


threads = [threading.Thread(target=connect, args=(thread,)) for thread in range(4)]
for thread in threads:
    thread.start()
"""
        with tempfile.TemporaryDirectory() as folder:
            done, [blocked] = self.isolated(program, Path(folder))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(sorted(blocked), sorted(f"{thread}-{i}.example" for thread in range(4) for i in range(50)))

    def test_only_localhost_and_own_folder(self):
        program = """
import os, shutil, socket, sqlite3, subprocess, sys, urllib.request
inside, outside = sys.argv[1:]
server = socket.create_server(("127.0.0.1", 0))


def attempt(action):
    try:
        action()
        return "可以"
    except Exception as error:
        return "封鎖" if "compare_api 已封鎖" in str(error) else repr(error)


print([attempt(action) for action in (
    lambda: socket.create_connection(server.getsockname()),
    lambda: open(os.path.join(inside, "a.txt"), "w"),
    lambda: open(os.path.join(outside, "keep.txt")).read(),
    lambda: sqlite3.connect("file:" + os.path.join(outside, "keep.sqlite3").replace(os.sep, "/") + "?mode=ro", uri=True).execute("SELECT * FROM kept"),
    lambda: subprocess.run([sys.executable, "-c", "pass"], check=True))])
print([attempt(action) for action in (
    lambda: socket.create_connection(("192.0.2.1", 80), 1),
    lambda: socket.getaddrinfo("example.com", 80),
    lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"x", ("192.0.2.1", 53)),
    lambda: urllib.request.urlopen("http://192.0.2.1/", timeout=1),
    lambda: open(os.path.join(outside, "keep.txt"), "a"),
    lambda: os.open(os.path.join(outside, "new.txt"), os.O_CREAT | os.O_WRONLY),
    lambda: os.mkdir(os.path.join(outside, "new")),
    lambda: os.remove(os.path.join(outside, "keep.txt")),
    lambda: os.replace(os.path.join(inside, "a.txt"), os.path.join(outside, "keep.txt")),
    lambda: shutil.copy(__file__, outside),
    lambda: sqlite3.connect(os.path.join(outside, "new.sqlite3")),
    lambda: sqlite3.connect("file:///" + os.path.join(outside, "new.sqlite3").replace(os.sep, "/").lstrip("/"), uri=True))])
child = subprocess.run([sys.executable, "-c", "import sys; open(sys.argv[1], 'w')", os.path.join(outside, "child.txt")], capture_output=True)
print("compare_api 已封鎖".encode() in child.stderr)
"""
        with tempfile.TemporaryDirectory() as folder:
            inside, outside = Path(folder, "inside"), Path(folder, "outside")
            inside.mkdir(), outside.mkdir()
            (outside / "keep.txt").write_text("keep", "utf-8")
            with closing(sqlite3.connect(outside / "keep.sqlite3")) as kept, kept:
                kept.execute("CREATE TABLE kept (id)")
            before = {path.name: path.read_bytes() for path in outside.iterdir()}
            done, blocked = self.isolated(program, inside, inside, outside)
            self.assertEqual(done.stdout.splitlines(), [str(["可以"] * 5), str(["封鎖"] * 12), "True"], done.stderr)
            self.assertEqual({path.name: path.read_bytes() for path in outside.iterdir()}, before)
            self.assertEqual(sorted(len(targets) for targets in blocked), [1, 12])        # 子程序 1 項，主程式 12 項
            self.assertIn(["192.0.2.1", "example.com"], [targets[:2] for targets in blocked])


# 迷你版的專案：只有幾個 API 和一支排程程式，用來測試整個流程。
FILES = {
    "stock_paths.py": Path(compare_api.stock_paths.__file__).read_text("utf-8"),
    f"{APP}/__init__.py": "",
    f"{APP}/rules_version.py": Path(rules_version.__file__).read_text("utf-8"),
    f"{APP}/rules_versions.json": "{}",
    f"{APP}/research_results.py": """import hashlib
from pathlib import Path
from . import rules_version


def source_fingerprint():
    return hashlib.sha256(Path(__file__).with_name("main.py").read_bytes()).hexdigest()


def fingerprint():
    return rules_version.resolve(source_fingerprint())
""",
    f"{APP}/walk_forward.py": """import hashlib
from . import research_results, rules_version


def source_fingerprint():
    return hashlib.sha256(research_results.fingerprint().encode()).hexdigest()


def fingerprint():
    return rules_version.resolve(source_fingerprint())
""",
    f"{APP}/main.py": """import os
import secrets
from datetime import datetime
import psycopg2
from fastapi import Cookie, FastAPI, HTTPException, Response
from pydantic import BaseModel
from . import research_results

app = FastAPI()


class Login(BaseModel):
    username: str
    password: str


class Item(BaseModel):
    name: str


def query(sql, *values):
    with psycopg2.connect(os.environ["DATABASE_URL"]) as connection, connection.cursor() as cursor:
        cursor.execute(sql, values)
        return cursor.fetchall()


@app.post("/api/auth/login")
def login(body: Login, response: Response):
    response.set_cookie("session", secrets.token_urlsafe(32), max_age=604800)
    return {"username": body.username, "at": datetime.now().isoformat()}


@app.get("/api/items")
def items(price_min: float = 0):
    return {"version": research_results.fingerprint(), "items": query("SELECT id, name, price::float FROM item WHERE price >= %s ORDER BY id", price_min)}


@app.get("/api/mine")
def mine(session: str = Cookie("")):
    if not session:
        raise HTTPException(401)
    return {"mine": True}


@app.post("/api/items")
def add(body: Item):
    return {"id": query("INSERT INTO item (name, price) VALUES (%s, 10) RETURNING id", body.name)[0][0]}


@app.get("/api/items/{item_id}")
def item(item_id: int):
    found = query("SELECT name, created_at FROM item WHERE id = %s", item_id)
    return {"name": found[0][0], "created_at": found[0][1]}
""",
    f"{BACKEND}/job.py": """import json
import os
import sys
import time
from pathlib import Path
import psycopg2
with psycopg2.connect(os.environ["DATABASE_URL"]) as connection, connection.cursor() as cursor:
    cursor.execute("UPDATE item SET price = price + 1 WHERE name = 'A'")
Path(".local/job.json").write_text(json.dumps({"day": sys.argv[1], "updated": time.strftime("%Y-%m-%dT%H:%M:%S")}))
print(f"完成 {sys.argv[1]}，{time.perf_counter() % 10:.1f} 秒")
""",
}
REQUESTS = """POST /api/auth/login {"username": "a", "password": "b"}
GET /api/mine
GET /api/items?price_min={0,20}
POST /api/items {"name": "C"} -> made
GET /api/items/{made}
GET /api/items/999 500
"""
DATABASE = """
CREATE TABLE price_daily (stock_id text, trade_date date, volume bigint, low numeric, PRIMARY KEY (stock_id, trade_date));
INSERT INTO price_daily SELECT stock, day, 1000, 50 FROM unnest(ARRAY['2317', '2454', '2303']) stock,
    generate_series(date '2026-12-21', date '2026-12-31', interval '1 day') day;
CREATE TABLE watchlist_category (id int PRIMARY KEY);
CREATE TABLE theme (theme_id int PRIMARY KEY, code text, layer int, is_active boolean);
CREATE TABLE theme_daily (theme_id int, n_members int);
CREATE TABLE app_user (id int PRIMARY KEY);
INSERT INTO app_user VALUES (1);
CREATE TABLE trade_log (id int PRIMARY KEY, action text, user_id int REFERENCES app_user);
INSERT INTO trade_log VALUES (1, 'sell', 1);
CREATE TABLE decision_capture (observed_date date, created_at timestamptz DEFAULT now());
CREATE TABLE decision_scan_snapshot (observed_date date);
CREATE TABLE decision_signal_log (observed_date date, outcome_status text, settled_as_of date);
CREATE TABLE item (id serial PRIMARY KEY, name text, price numeric, created_at timestamptz DEFAULT now());
INSERT INTO item (name, price, created_at) VALUES ('A', 10, '2026-12-01'), ('B', 20, '2026-12-02');
CREATE MATERIALIZED VIEW mv_stock_snapshot AS SELECT DISTINCT stock_id FROM price_daily;
"""


@unittest.skipUnless(shutil.which("initdb", path=compare_api.stock_paths.PG_BIN_DIR or None), "需要 PostgreSQL 的 initdb")
class WholeRunTest(unittest.TestCase):
    """用迷你專案和臨時的「正式資料庫」跑完整個流程。"""

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory(prefix="test_compare_api_")
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        cls.repo, cls.temp = cls.root / "repo", cls.root / "temp"
        cls.temp.mkdir()
        (cls.root / "requests.txt").write_text(REQUESTS, "utf-8")
        for name, text in FILES.items():
            (cls.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (cls.repo / name).write_text(text, "utf-8")
        cls.git("init", "-q")
        cls.base = cls.commit("第一版")
        local = cls.repo / BACKEND / ".local"          # 沒有進版控的本機資料
        local.mkdir()
        with closing(sqlite3.connect(local / "lin_predictions.sqlite3")) as file, file:
            for table in ("snapshots (day)", "snapshot_context (day)", "slips (id)"):
                file.execute(f"CREATE TABLE {table}")
        server = compare_api.postgres(cls.root)
        cls.live = server.__enter__() + "postgres"
        cls.addClassCleanup(server.__exit__, None, None, None)
        with connect(cls.live) as connection, connection.cursor() as cursor:
            cursor.execute(DATABASE)

    @classmethod
    def git(cls, *arguments):
        return subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.com", "-c", "core.autocrlf=false", *arguments],
                              cwd=cls.repo, check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()

    @classmethod
    def commit(cls, message):
        cls.git("add", "--", "*.py", "*.json")
        cls.git("commit", "-q", "--allow-empty", "-m", message)
        return cls.git("rev-parse", "HEAD")

    def change(self, **replaced):
        """從第一版改掉幾段程式，回傳新的 commit。"""
        self.git("checkout", "-q", self.base)
        for name, pairs in replaced.items():
            path = self.repo / BACKEND / name.replace("__", "/")
            path = path.with_suffix(".py")
            text = path.read_text("utf-8")
            for old, new in pairs:
                self.assertIn(old, text)
                text = text.replace(old, new)
            path.write_text(text, "utf-8")
        return self.commit("新版")

    def compare(self, head, **changed):
        state = self.live_state()
        settings = {"REQUESTS": self.root / "requests.txt", "SCRIPTS": "0 後 job.py {day}", "BACKTEST": "0 後 -c pass",
                    **changed}
        with patch.multiple(compare_api, **settings), patch.object(compare_rules, "REPO", self.repo), \
                patch.object(tempfile, "tempdir", str(self.temp)), patch.dict(os.environ, {"DATABASE_URL": self.live}), \
                redirect_stdout(io.StringIO()) as output:
            code = compare_api.main(["--base", self.base, "--head", head])
        self.assertEqual(list(self.temp.iterdir()), [])            # 程序都已結束，暫存資料夾才刪得掉
        self.assertEqual(self.live_state(), state)
        return code, output.getvalue()

    def live_state(self):
        with connect(self.live) as connection, connection.cursor() as cursor:
            cursor.execute("SELECT json_agg(i ORDER BY id) FROM item i")
            files = {path: path.read_bytes() for path in (self.repo / BACKEND / ".local").iterdir()}
            return cursor.fetchone()[0], files

    def test_identical_versions_match(self):
        # 內容有變但結果相同：規則指紋不同，要自動沿用舊版代號
        code, output = self.compare(self.change(app__main=[("app = FastAPI()", "app = FastAPI()  # 整理過")]))
        self.assertEqual(code, 0, output)
        self.assertIn("比對通過", output)
        self.assertNotIn("不同", output)
        for kind in ("文件", "未登入", "請求", "格式錯誤", "一般帳號", "排程", "資料庫", "檔案", "封鎖"):
            self.assertRegex(output, f"{kind}：比較 [1-9]")
        self.assertIn("舊版原本就會出錯（500）的請求：\n  GET /api/items/0\n  GET /api/items/999", output)

    def test_reports_where_query_write_and_script_differ(self):
        code, output = self.compare(self.change(
            app__main=[("price >= %s", "price > %s"), ("VALUES (%s, 10)", "VALUES (%s, 11)")], job=[("price + 1", "price + 2"), ("完成", "結束")]))
        self.assertEqual(code, 1, output)
        self.assertIn("請求 GET /api/items?price_min=20（1 處不同）\n  body.items[0]：[2, 'B', 20.0] → （沒有）", output)
        self.assertIn("資料庫 item 1（1 處不同）\n  price：11 → 12", output)
        self.assertIn("資料庫 item 3（1 處不同）\n  price：10 → 11", output)
        self.assertIn("排程 job.py {day}（1 處不同）\n  輸出[0]：完成 2026-12-31，（每次不同） → 結束 2026-12-31，（每次不同）", output)
        self.assertIn("檔案：比較 5 項，完全相同", output)

    def test_stops_and_cleans_up(self):
        outdated = self.root / "outdated.txt"
        outdated.write_text(REQUESTS + "GET /api/items/x\n", "utf-8")
        for reason, head, changed in (
                ("新版無法載入後端", self.change(app__main=[("app = FastAPI()", "app = None()")]), {}),
                ("應該回 200，舊版卻回 422", self.base, {"REQUESTS": outdated}),
                ("新版的後端無法啟動", self.change(app__main=[("FastAPI()", "FastAPI(on_startup=[lambda: 1 / 0])")]), {}),
                ("結束代碼是 3，應該是 0", self.base, {"SCRIPTS": "0 後 -c raise(SystemExit(3))"})):
            with self.subTest(reason):
                code, output = self.compare(head, **changed)
                self.assertEqual(code, 2, output)
                self.assertIn(reason, output)


if __name__ == "__main__":
    unittest.main()
