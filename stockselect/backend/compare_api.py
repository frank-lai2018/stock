"""比對新舊兩版後端：用同一份資料各執行一次，逐欄比較 API 回應、每晚排程的輸出和寫入結果。

新程式要先 commit。在 backend 目錄執行：
  python compare_api.py --base <舊版 commit>

兩份程式都在暫存資料夾執行，使用臨時的 PostgreSQL 和本機資料的複本。執行期間不能連到外部網路，
也只能寫入暫存資料夾，不會動到正式環境。結束後關閉臨時伺服器並刪除暫存資料夾。
要送出哪些請求寫在 compare_api_requests.txt，新增 API 時要一起補上。
結束代碼：0＝完全相同、1＝有差異、2＝無法比對。
"""
import argparse
import filecmp
import hashlib
import http.client
import inspect
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
from itertools import zip_longest
from pathlib import Path
from urllib.parse import quote

import psycopg2
from dotenv import dotenv_values
from psycopg2 import sql
from psycopg2.extensions import parse_dsn

import compare_rules
from compare_rules import BACKEND, HERE, REPO, Stop, git

sys.path.append(str(REPO))
import stock_paths

YEARS = 3
# 每天每檔股票一筆的大表只複製近三年，其他資料表整份複製。
RECENT = ("price_daily", "margin_trading", "valuation_daily", "shareholding", "inst_trades")
# 不複製內容：帳號和登入紀錄改用測試帳號；財報原始檔有 2.4 GB，後端不讀；日期結尾的是手動備份。
SKIP = re.compile(r"app_user|app_session|app_setting|financial_statement|.+_bak_\d+")
SERVER = {
    "listen_addresses": "127.0.0.1", "timezone": "Asia/Taipei", "shared_buffers": "1GB", "work_mem": "64MB",
    "maintenance_work_mem": "256MB", "max_wal_size": "8GB", "wal_level": "minimal", "max_wal_senders": "0",
    # 用完就刪，不需要防斷電
    "fsync": "off", "synchronous_commit": "off", "full_page_writes": "off",
    # 沒有指定排序的查詢，兩邊要照同樣的順序回傳，才不會出現假的差異
    "autovacuum": "off", "max_parallel_workers_per_gather": "0", "synchronize_seqscans": "off", "jit": "off",
}

# 程式執行時會讀寫的本機資料。後兩個資料夾有進版控，但每晚會更新，所以也用正式環境目前的內容
LOCAL = (f"{BACKEND}/.local", "agent/.local", "ai_brook/brooks_research/cache", "nightly_state.json",
         f"{BACKEND}/research/lin_forward", "ai_brook/brooks_research/goal80/forward")
ADMIN, USER, PASSWORD = "compare-admin", "compare-user", "compare-password"

TAIPEI = timezone(timedelta(hours=8))
# 每次執行必然不同，不比對的欄位和原因。時間不列在這裡：落在執行期間的時間會換成固定文字，其他時間照樣比較。
UNSTABLE = {"password_hash": "每次加鹽不同", "token_hash": "登入權杖是亂數", "duration_seconds": "執行時間長短"}
MOMENT = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d(?::?\d\d)?)?"
                    r"|(?<!\d)\d{8}_\d{6}(?:_\d{6})?(?!\d)|(?<![\d:])\d\d:\d\d:\d\d(?![\d:])")


# ───────────────────────── 臨時資料庫 ─────────────────────────
def tool(name, *arguments, env=None, log=None):
    """執行 PostgreSQL 的指令。輸出寫進檔案，不用管線，否則 pg_ctl 啟動的伺服器會一直占住管線。"""
    command = shutil.which(name, path=stock_paths.PG_BIN_DIR or None)
    if not command:
        raise Stop(f"找不到 {name}，請把 PostgreSQL 的 bin 資料夾加入 PATH，或在 .env 設定 STOCK_PG_BIN")
    with tempfile.TemporaryFile() as output:
        done = subprocess.run([command, *map(str, arguments)], env={**os.environ, "LC_ALL": "C", **(env or {})}, stdin=subprocess.DEVNULL,
                              stdout=output, stderr=subprocess.STDOUT,
                              creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
        if done.returncode:
            output.seek(0)
            detail = output.read().decode("utf-8", "replace") + (log.read_text("utf-8", "replace") if log and log.exists() else "")
            raise Stop(f"{name} 失敗：{detail.strip()[-2000:]}")


def free_port():
    with closing(socket.socket()) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@contextmanager
def postgres(folder):
    """開一個只有本機能連的臨時 PostgreSQL，回傳連線字串的開頭；離開時一定關閉。"""
    data, log, port = folder / "postgres", folder / "postgres.log", free_port()
    tool("initdb", "-D", data, "-U", "tester", "-A", "trust", "-E", "UTF8", "--locale=C", "--no-sync")
    options = " ".join([f"-p {port}", *(f"-c {name}={value}" for name, value in SERVER.items())])
    try:
        tool("pg_ctl", "-D", data, "-l", log, "-o", options, "-w", "start", log=log)
        yield f"postgresql://tester@127.0.0.1:{port}/"
    finally:
        if (data / "postmaster.pid").exists():
            tool("pg_ctl", "-D", data, "-m", "immediate", "-w", "stop", log=log)


def connect(dsn, **options):
    connection = psycopg2.connect(dsn, **options)
    connection.autocommit = True
    return closing(connection)


def copy_database(source, target, workers=3):
    """唯讀複製正式資料庫：先建資料表、再放資料，最後才建索引，比較快。"""
    parts = parse_dsn(source)
    names = {"host": "PGHOST", "port": "PGPORT", "user": "PGUSER", "password": "PGPASSWORD", "dbname": "PGDATABASE"}
    env = {names[key]: value for key, value in parts.items() if key in names}        # 密碼不放在指令裡
    env["PGOPTIONS"] = readonly = "-c default_transaction_read_only=on"
    with tempfile.TemporaryDirectory(dir=tempfile.gettempdir()) as folder, \
            closing(psycopg2.connect(source, options=readonly)) as main, main.cursor() as cursor:
        # 所有資料表都用同一個時間點的內容，複製期間正式資料有更新也不影響。
        main.set_session(isolation_level="REPEATABLE READ", readonly=True)
        cursor.execute("SELECT pg_export_snapshot()")
        snapshot = cursor.fetchone()[0]
        for section in ("pre-data", "post-data"):
            tool("pg_dump", f"--section={section}", "--schema-only", "--no-owner", "--no-privileges",
                 f"--snapshot={snapshot}", "-f", Path(folder, section), env=env)
        tool("psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-f", Path(folder, "pre-data"), target)
        cursor.execute("SELECT max(trade_date) FROM price_daily")
        since = cursor.fetchone()[0]
        since = since.replace(year=since.year - YEARS, day=1)
        cursor.execute("SELECT relname FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind='r' "
                       "ORDER BY pg_relation_size(oid) DESC")
        tables = [name for name, in cursor.fetchall() if not SKIP.fullmatch(name)]
        reading = threading.Lock()      # 正式資料庫放在傳統硬碟，同時讀好幾張表會慢好幾倍；一次讀一張，寫入仍然同時進行

        def copy_table(name):
            table = sql.Identifier(name)
            query = sql.SQL("SELECT * FROM {}" + (" WHERE trade_date >= {}" if name in RECENT else "")).format(table, sql.Literal(since))
            with tempfile.TemporaryFile(dir=folder) as rows, closing(psycopg2.connect(source, options=readonly)) as old, \
                    closing(psycopg2.connect(target)) as new, old.cursor() as read, new.cursor() as write:
                old.set_session(isolation_level="REPEATABLE READ", readonly=True)
                read.execute("SET TRANSACTION SNAPSHOT %s", (snapshot,))
                with reading:
                    read.copy_expert(sql.SQL("COPY ({}) TO STDOUT (FORMAT binary)").format(query), rows, 1 << 20)
                rows.seek(0)
                write.copy_expert(sql.SQL("COPY {} FROM STDIN (FORMAT binary)").format(table), rows, 1 << 20)
                new.commit()

        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(copy_table, tables))
        cursor.execute("SELECT sequencename, last_value FROM pg_sequences WHERE schemaname='public' AND last_value IS NOT NULL")
        sequences = cursor.fetchall()
        with connect(target) as new, new.cursor() as write:
            for name, value in sequences:
                write.execute("SELECT setval(%s::regclass, %s)", (f'public."{name}"', value))
            write.execute("UPDATE trade_log SET user_id = NULL")       # 帳號沒有複製，由第一個測試帳號接手
        tool("psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-f", Path(folder, "post-data"), target)
    return tables, since


# ───────────────────────── 隔離 ─────────────────────────
def isolate(root):
    """兩版的每個 Python 程式啟動時先執行（原文寫進 sitecustomize.py）：只能連到本機，也只能改動 root 裡的檔案。

    被擋下的對象寫進 blocked-*.txt，可以比對兩版原本要連到哪裡、要寫到哪裡。
    """
    import os
    import sys
    from threading import Lock
    top = os.path.normcase(os.path.abspath(root))
    writing = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
    changes = {"os.mkdir": 1, "os.rmdir": 1, "os.remove": 1, "os.truncate": 1, "os.rename": 2, "os.link": 2, "os.symlink": 2}

    def inside(path):
        if isinstance(path, int):           # 已經開啟的檔案
            return True
        path = os.fsdecode(path)
        if path.startswith("file:"):        # sqlite3 的網址寫法
            from urllib.parse import unquote
            path = unquote(path[5:].split("?")[0]).lstrip("/" if os.name == "nt" else "")
        path = os.path.normcase(os.path.abspath(path))
        return path.startswith((top + os.sep, "\\\\.\\")) or path in (top, os.devnull)      # \\.\ 開頭是 nul 之類的裝置

    turn = Lock()

    def block(error, target):
        # 每個程序寫自己的檔案，同一個程序的執行緒輪流寫，否則同時寫入會蓋掉對方的紀錄
        with turn, open(os.path.join(root, f"blocked-{os.getpid()}.txt"), "a", encoding="utf-8") as log:
            log.write(f"{target}\n")
        raise error(f"compare_api 已封鎖：{target}")

    def check(event, details):
        if event in ("socket.connect", "socket.sendto", "socket.sendmsg", "socket.getaddrinfo", "socket.gethostbyname"):
            host = details[0] if event.startswith("socket.get") else details[1]
            host = host[0] if isinstance(host, tuple) else host
            if host not in ("127.0.0.1", "::1", "localhost", "", None):
                block(ConnectionRefusedError, host)
        elif event == "open":
            path, mode, flags = details
            if (set(mode or "") & set("wax+") or (flags or 0) & writing) and not inside(path):
                block(PermissionError, path)
        elif event == "sqlite3.connect":
            path = os.fsdecode(details[0])
            if path not in ("", ":memory:") and "mode=ro" not in path and not inside(path):
                block(PermissionError, path)
        elif event in changes:
            for path in details[:changes[event]]:
                if not inside(path) and not (event == "os.mkdir" and os.path.isdir(path)):       # 已存在的資料夾不會被改動
                    block(PermissionError, path)
    sys.addaudithook(check)


# ───────────────────────── 兩版各自的執行環境 ─────────────────────────
class Side:
    """其中一版：取出的程式、本機資料的複本、自己的資料庫和收件夾，以及隔離過的執行環境。"""

    def __init__(self, name, folder, commit, live, server):
        self.name, self.folder, self.code, self.backend = name, folder, folder / "code", folder / "code" / BACKEND
        self.dsn, self.python, self.processes = f"{server}compare_{folder.name}", live["python"], []
        self.started, self.stopped = datetime.now(TAIPEI).replace(second=0, microsecond=0), False
        self.labels, self.results = Counter(), {}
        for part in ("tmp", "guard", "output", "inbox/broker", "inbox/memory"):
            (folder / part).mkdir(parents=True)
        archive = folder / "tmp/code.zip"
        git("-c", "core.autocrlf=false", "archive", "--format=zip", "-0", f"--output={archive}", commit)
        with zipfile.ZipFile(archive) as code:
            code.extractall(self.code)
        archive.unlink()
        for tool_file in (__file__, compare_rules.__file__):       # 兩邊都用目前這份工具
            shutil.copy(tool_file, self.backend)
        for source, target in live["copies"]:
            if source.is_dir():
                shutil.copytree(source, folder / target, dirs_exist_ok=True)
            elif source.exists():
                shutil.copy2(source, folder / target)
        (self.backend / ".env").write_text(f"DATABASE_URL={self.dsn}\n", "utf-8")
        guard = f"{inspect.getsource(isolate)}\n\nisolate({str(folder)!r})\n"
        (folder / "guard/sitecustomize.py").write_text(guard, "utf-8")
        temp = dict.fromkeys(("TMP", "TEMP", "TMPDIR"), str(folder / "tmp"))
        self.env = {**os.environ, **temp, "LOCALAPPDATA": str(folder / "output"), "DATABASE_URL": self.dsn, "STOCK_DATA_DIR": live["data"],
                    "BROKER_INBOX_DIR": str(folder / "inbox/broker"), "MEMORY_INBOX_DIR": str(folder / "inbox/memory"),
                    "PYTHONPATH": str(folder / "guard"), "PYTHONUTF8": "1", "PYTHONHASHSEED": "0"}

    def start(self, *command, cwd=None, output=subprocess.PIPE, python=sys.executable):
        process = subprocess.Popen([str(python), *map(str, command)], cwd=cwd or self.backend, env=self.env,
                                   stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                                   creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
        self.processes.append(process)
        if self.stopped:
            self.stop()
            raise Cancelled
        return process

    def run(self, *command, timeout=900, **options):
        """執行到結束，回傳（結束代碼、輸出）。"""
        process = self.start(*command, **options)
        try:
            output = process.communicate(timeout=timeout)[0].decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            raise Stop(f"{self.name}執行超過 {timeout // 60} 分鐘：{' '.join(map(str, command))[:200]}") from None
        if self.stopped:
            raise Cancelled
        return process.returncode, output

    def serve(self):
        """用正式環境後端的 Python 啟動後端，等到可以連線為止。"""
        port = free_port()
        with open(self.folder / "server.log", "wb") as log:
            process = self.start("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", port,
                                 "--log-level", "warning", output=log, python=self.python)
        while process.poll() is None:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                return Browser(self, port)
            except OSError:
                time.sleep(.1)
        raise Stop(f"{self.name}的後端無法啟動：\n{self.log()}")

    def log(self, lines=30):
        return "\n".join((self.folder / "server.log").read_text("utf-8", "replace").strip().splitlines()[-lines:])

    def clean(self, value):
        """把每次執行必然不同的內容換成固定文字，其他內容原樣保留。"""
        if isinstance(value, dict):
            return {key: f"（不比對：{UNSTABLE[key]}）" if key in UNSTABLE else self.clean(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [self.clean(item) for item in value]
        if not isinstance(value, str):
            return value
        if value[:1] in ("{", "["):
            try:
                return self.clean(json.loads(value))
            except ValueError:
                pass
        for form in (str(self.folder), str(self.folder).replace("\\", "\\\\"), self.folder.as_posix()):
            value = value.replace(form, "（暫存資料夾）")
        value = value.replace(f"compare_{self.folder.name}", "（測試資料庫）")
        return MOMENT.sub(lambda found: moment(found[0], self.started), value)

    def record(self, label, value):
        """記下一個比對項目。同一個項目重複出現時加上次數。"""
        self.labels[label] += 1
        label = re.sub(r"\s+", " ", label) + (f"（第 {self.labels[label]} 次）" if self.labels[label] > 1 else "")
        self.results[label] = json.dumps(self.clean(value), ensure_ascii=False, sort_keys=True, default=str)

    def save(self):
        """寫成 compare_rules.compare 讀取的格式：每行是「項目、JSON」。"""
        path = self.folder / "results.tsv"
        path.write_text("".join(f"{label}\t{value}\n" for label, value in self.results.items()), "utf-8", newline="\n")
        return path

    def stop(self):
        """結束這一版的所有程序，之後不能再執行。"""
        self.stopped = True
        for process in self.processes:
            if process.poll() is None:
                compare_rules.kill(process)
                process.wait()


class Cancelled(Stop):
    """另一個步驟先失敗，這個步驟跟著中止；回報原因時以先失敗的為準。"""


def moment(text, started):
    """執行期間內的時間換成固定文字；之後的時間（例如登入期限）換成「執行時間＋N 天」，仍能比出天數不同。"""
    now = datetime.now(TAIPEI)
    try:
        if "_" in text:
            value = datetime.strptime(text, "%Y%m%d_%H%M%S_%f" if text.count("_") == 2 else "%Y%m%d_%H%M%S")
        else:
            value = datetime.fromisoformat(text if "-" in text else f"{now.date()}T{text}")
    except ValueError:
        return text
    for zone, note in ((TAIPEI, ""), (timezone.utc, "，世界時間")) if value.tzinfo is None else ((value.tzinfo, ""),):
        elapsed = value.replace(tzinfo=zone) - started
        days = elapsed.days if value.replace(tzinfo=zone) > now else 0
        if timedelta(0) <= elapsed - timedelta(days=days) <= now - started:
            return f"（執行時間{f'＋{days} 天' if days else ''}{note}）"
    return text


def together(function, items, sides=None):
    """同時執行每個項目，依序回傳結果；任何一個失敗就停止兩版，並回報先失敗的原因。"""
    def step(item):
        try:
            return function(item)
        except BaseException:
            for side in sides or items:
                side.stop()
            raise
    with ThreadPoolExecutor(len(items)) as pool:
        jobs = [pool.submit(step, item) for item in items]
    errors = [job.exception() for job in jobs if job.exception()]
    if errors:
        raise next((error for error in errors if not isinstance(error, Cancelled)), errors[0])
    return [job.result() for job in jobs]


def production(folder):
    """正式環境的資料庫連線、後端用的 Python 和本機資料；只讀取這些位置，不寫入。"""
    dsn = os.environ.get("DATABASE_URL") or dotenv_values(folder / BACKEND / ".env").get("DATABASE_URL")
    if not dsn:
        raise Stop(f"找不到 DATABASE_URL：請設定環境變數，或用 --live 指定正式環境的資料夾（目前是 {folder}）")
    data = os.environ.get("STOCK_DATA_DIR") or stock_paths.read_env(folder / ".env").get("STOCK_DATA_DIR") or stock_paths.DATA_DIR
    python = next(filter(Path.exists, (folder / BACKEND / ".venv" / name for name in ("Scripts/python.exe", "bin/python"))), sys.executable)
    return {"dsn": dsn, "data": str(Path(folder, data)), "python": python,
            "copies": [(folder / name, f"code/{name}") for name in LOCAL]}


def prepare(server, day):
    """讓測試資料回到最新交易日剛更新完行情、還沒保存決策的狀態，再分成兩個資料庫。"""
    with connect(server + "compare_old") as connection, connection.cursor() as cursor:
        # 看圖練習隨機出題；固定亂數，兩邊才會抽到同一題
        cursor.execute("CREATE FUNCTION public.random() RETURNS float8 LANGUAGE sql AS 'SELECT 0.5::float8'")
        for table in ("decision_capture", "decision_scan_snapshot", "decision_signal_log"):
            cursor.execute(f"DELETE FROM {table} WHERE observed_date = %s", (day,))
        cursor.execute("UPDATE decision_signal_log SET outcome_status = 'pending', settled_as_of = NULL WHERE settled_as_of = %s", (day,))
        cursor.execute("ALTER TABLE decision_capture ALTER created_at SET DEFAULT %s", (f"{day} 21:30+08",))
        cursor.execute("REFRESH MATERIALIZED VIEW mv_stock_snapshot")
        cursor.execute("ANALYZE")
    with connect(server + "postgres") as connection, connection.cursor() as cursor:
        cursor.execute("CREATE DATABASE compare_new TEMPLATE compare_old STRATEGY FILE_COPY")
        for name in ("old", "new"):
            cursor.execute(f"ALTER DATABASE compare_{name} SET search_path = public, pg_catalog")      # 先找到固定的亂數


def rewind(side, day):
    """本機紀錄也回到當天還沒執行排程的狀態，否則程式看到當天已有紀錄就略過，會比不到。"""
    local = side.backend / ".local"
    for name, *statements in (
            ("lin_predictions.sqlite3", "DELETE FROM snapshot_context WHERE day = :day", "DELETE FROM snapshots WHERE day = :day"),
            ("strategy_lab/audit.sqlite3", "DELETE FROM paper WHERE date(created_at) = (SELECT max(date(created_at)) FROM paper)")):
        if (local / name).exists():
            with closing(sqlite3.connect(local / name)) as file, file:
                for statement in statements:
                    file.execute(statement, {"day": str(day)})
    for file in (side.backend / "research/lin_forward").glob("*.csv"):
        lines = file.read_bytes().splitlines(keepends=True)
        file.write_bytes(b"".join(line for line in lines if not line.startswith(f"{day},".encode())))


def broker_csv(server, stock, day):
    """依當天的成交量和最低價產生一份分點日報，匯入時才通過檢查。"""
    with connect(server + "compare_old") as connection, connection.cursor() as cursor:
        cursor.execute("SELECT volume, low FROM price_daily WHERE stock_id = %s AND trade_date = %s", (stock, day))
        volume, low = cursor.fetchone()
    return ("序號,證券商,成交單價,買進股數,賣出股數\n"
            f"1,9268凱基台北,{low},{volume // 2},0\n2,1020合庫,{low},{volume - volume // 2},0\n3,9800元大,{low},0,{volume}\n")


def memory_csv(series, day):
    return f"series,kind,quoted_on,published_at,usd,source,url,note\n{series},spot,{day},{day} 18:00,3.21,測試來源,https://example.com/a,\n"


def deliver(server, sides, day, stock, series):
    """在兩版的收件夾各放一份分點日報和記憶體報價，等程式來匯入。"""
    for side in sides:
        (side.folder / f"inbox/broker/{stock}_{day:%Y%m%d}.csv").write_text(broker_csv(server, stock, day), "utf-8-sig")
        (side.folder / f"inbox/memory/{series}.csv").write_text(memory_csv(series, day), "utf-8")


def choose(server, sides, day):
    """請求和排程指令要用的值，都從測試資料挑選。"""
    with connect(server + "compare_old") as connection, connection.cursor() as cursor:
        def column(query, *parameters):
            cursor.execute(query, parameters)
            return [value for value, in cursor.fetchall()]
        dates = column("SELECT DISTINCT trade_date FROM price_daily WHERE trade_date <= %s ORDER BY 1 DESC LIMIT 10", day)
        values = {
            "day": str(day), "earlier": str(dates[5]), "thursday": str(next(date for date in dates if date.weekday() == 3)),
            "category": column("SELECT id FROM watchlist_category ORDER BY id"),
            "theme": column("SELECT DISTINCT ON (layer) code FROM theme JOIN theme_daily USING (theme_id) WHERE is_active "
                            "ORDER BY layer, n_members DESC, code"),
            "sell": column("SELECT id FROM trade_log WHERE action = 'sell' ORDER BY id LIMIT 1")[0]}
    with closing(sqlite3.connect(sides[0].backend / ".local/lin_predictions.sqlite3")) as file:
        values["slip"] = file.execute("SELECT coalesce(max(id), 0) + 1 FROM slips").fetchone()[0]
    return {**values, "broker_csv": broker_csv(server, "2317", day), "memory_csv": memory_csv("ddr4_8", day)}


# ───────────────────────── 在其中一版的資料夾裡執行 ─────────────────────────
def describe(output, *versions):
    """寫出 API 文件和規則版本。新版還沒登記時，先在這份複本登記成舊版的代號，否則查不到舊紀錄，會出現假的差異。"""
    from app.main import app
    table, found = compare_rules.module("rules_version"), []
    for name, version in zip_longest(("research_results", "walk_forward"), versions):
        part = compare_rules.module(name)
        if version and part.fingerprint() != version:
            entry = {part.source_fingerprint(): {"version": version, "note": "比對用"}}
            table.PATH.write_text(json.dumps({**table.load(), **entry}), "utf-8")
        found.append(part.fingerprint())
    Path(output).write_text(json.dumps({"api": app.openapi(), "versions": found}), "utf-8")


def capture(day, *arguments):
    """模擬在當天盤後執行 capture_daily_decisions.py，才會走「當日盤後保存」的流程。"""
    import runpy
    snapshots = compare_rules.module("decision_snapshots")

    class Evening(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat(f"{day}T21:30:00+08:00").astimezone(tz)
    snapshots.datetime = Evening
    sys.argv = ["capture_daily_decisions.py", *arguments]
    runpy.run_path(sys.argv[0], run_name="__main__")


# ───────────────────────── 每晚排程 ─────────────────────────
# 會用到後端程式的排程指令，依序執行，最前面先建立測試帳號。每行開頭是離線時應有的結束代碼，
# 接著是執行位置：「根」是專案根目錄、「後」是 backend 目錄、「站」也是 backend 目錄，但用網站後端的 Python。
SCRIPTS = f"""
0 站 -m app.auth create-user {ADMIN} {PASSWORD} --name 測試管理者 --admin
0 站 -m app.auth create-user {USER} {PASSWORD}
0 站 -m app.auth reset-password {USER} {PASSWORD}
0 站 -m app.auth list-users
0 根 stockselect/backend/memory_admin.py init
0 後 compare_api.py capture {{day}} --line-snapshot {{output}}/breakout.json --lin-line-snapshot {{output}}/lin_bojin.json --date {{day}}
0 根 nightly.py --only renko --date {{day}}
0 根 nightly.py --only wave_cost --date {{day}} --skip-refresh
0 根 nightly.py --only broker_inbox --date {{day}} --skip-refresh
0 根 nightly.py --only memory --date {{day}} --skip-refresh
0 根 nightly.py --only broker_rankings --date {{day}} --skip-refresh
0 根 nightly.py --only main_cost --date {{day}} --skip-refresh
1 根 update_market_activity.py --start {{day}} --end {{day}}
1 根 fetch_broker_rankings.py 2330 3260 --save-db --force
0 根 stockselect/backend/update_main_cost.py --offline --date {{day}} --stocks 3260 8099
0 後 notify_daily_decision.py --dry-run --date {{day}} --snapshot {{output}}/breakout.json
0 後 notify_daily_decision.py --dry-run --date {{day}} --snapshot {{output}}/lin_bojin.json --strategy lin_bojin
0 後 notify_holdings.py --dry-run --date {{day}}
0 根 -m agent --dry-run --snapshot {{output}}/lin_bojin.json --date {{day}}
0 根 nightly.py --plan --date {{day}}
0 根 nightly.py --only lin_forward --date {{day}} --skip-refresh
0 根 nightly.py --only brooks --date {{day}} --skip-refresh
0 後 notify_lin_weekly.py --dry-run --date {{thursday}}
0 後 notify_lin_exits.py --dry-run --date {{day}}
"""
# 會清空並重算型態回測的資料表，所以等請求都比完才執行；只算幾檔
BACKTEST = "0 後 backtest_patterns.py --limit 4 --max-bars 600 --workers 1"
UNORDERED = "update_market_activity.py"         # 同時下載好幾項，輸出的順序每次不同
# 輸出裡每次必然不同的內容：執行秒數，以及 Agent 來源檔的雜湊（來源檔含建立時間，內容會另外比較）
VARYING = re.compile(r"(?<![\d.])\d+(?:\.\d+)? ?(?:秒|s\b)|(?<=來源 SHA256：)[0-9a-f]{64}")


def run_scripts(sides, commands, values):
    """依序執行每個指令，兩版都跑完才執行下一個；記錄結束代碼和輸出，回傳各花多少時間。"""
    spent = {}
    for line in commands.strip().splitlines():
        expected, place, *words = line.split()

        def step(side):
            started = time.perf_counter()
            result = side.run(*(word.format(output=side.folder / "output", **values) for word in words),
                              cwd=side.code if place == "根" else None, python=side.python if place == "站" else sys.executable)
            return *result, time.perf_counter() - started
        results, label = together(step, sides), " ".join(words)
        if results[0][0] != int(expected):
            raise Stop(f"舊版執行 {label} 的結束代碼是 {results[0][0]}，應該是 {expected}：\n{results[0][1][-3000:]}")
        for side, (code, output, _) in zip(sides, results):
            lines = VARYING.sub("（每次不同）", output).splitlines()
            side.record(f"排程 {label}", {"結束代碼": code, "輸出": sorted(lines) if words[0] == UNORDERED else lines})
        spent[label] = [seconds for *_, seconds in results]
    return spent


# ───────────────────────── 請求 ─────────────────────────
REQUESTS = HERE / "compare_api_requests.txt"
REQUEST = re.compile(r"(GET|POST|PUT|PATCH|DELETE) (\S+)(?: (\d{3}))?(?: (\{.*\}))?(?: -> (\w+))?")
METHODS = ("get", "post", "put", "patch", "delete")
# 沒有帶內容也會在背景跑完整回測，只送格式錯誤的請求
BACKGROUND = "POST /api/screen/daily-decision/research/run"


def load_requests(path):
    """讀取請求清單；格式說明寫在清單開頭。"""
    requests = []
    for number, line in enumerate(path.read_text("utf-8").splitlines(), 1):
        if line.strip() and not line.startswith("#"):
            found = REQUEST.fullmatch(line.strip())
            if not found:
                raise Stop(f"{path.name} 第 {number} 行的格式不對：{line}")
            method, url, status, body, name = found.groups()
            requests.append((method, url, int(status or 200), json.loads(body) if body else None, name))
    return requests


def operation(api, method, url):
    """找出網址對應的 API 操作；同時符合固定網址和帶參數的網址時，以固定的優先。"""
    path, found = url.split("?")[0], []
    for template, methods in api["paths"].items():
        if method.lower() in methods and re.fullmatch(re.sub(r"\{\w+\}", "[^/]+", template), path):
            found.append(template)
    return f"{method} {min(found, key=lambda template: template.count('{'))}" if found else None


def check_coverage(api, requests):
    """每個 API 操作都要有請求，漏掉就停止，避免沒比到卻以為相同。"""
    sent = {(method, url): operation(api, method, url) for method, url, *_ in requests}
    unknown = [f"{method} {url}" for (method, url), found in sent.items() if not found]
    missing = sorted({f"{method.upper()} {path}" for path, methods in api["paths"].items() for method in METHODS
                      if method in methods} - set(sent.values()))
    if missing or unknown:
        raise Stop("\n".join([f"請更新 {REQUESTS.name}", *(f"  沒有請求：{name}" for name in missing),
                              *(f"  API 文件裡找不到：{name}" for name in unknown)]))


def expand(url, values):
    """{2330,2317} 展開成多個請求，{名稱} 換成執行時才知道的值。"""
    found = re.search(r"\{([^{}]+)\}", url)
    if not found:
        return [url]
    options = found[1].split(",") if "," in found[1] else values[found[1]]
    return [full for option in (options if isinstance(options, list) else [options])
            for full in expand(f"{url[:found.start()]}{option}{url[found.end():]}", values)]


def fill(body, values):
    """把內容裡的 "{名稱}" 換成實際的值，保留數字等型別。"""
    if isinstance(body, dict):
        return {key: fill(value, values) for key, value in body.items()}
    if isinstance(body, list):
        return [fill(value, values) for value in body]
    found = re.fullmatch(r"\{(\w+)\}", body) if isinstance(body, str) else None
    return values[found[1]] if found else body


class Browser:
    """向其中一版送出請求，並像瀏覽器一樣記住登入的 cookie。"""

    def __init__(self, side, port):
        self.side, self.port, self.cookies = side, port, {}

    def send(self, method, url, body=None):
        headers = {"User-Agent": "compare-api", "Cookie": "; ".join(f"{name}={value}" for name, value in self.cookies.items())}
        data = None if body is None else json.dumps(body).encode()
        if data is not None:
            headers["Content-Type"] = "application/json"
        started = time.perf_counter()
        with closing(http.client.HTTPConnection("127.0.0.1", self.port, timeout=300)) as connection:
            try:
                connection.request(method, quote(url, safe="/?&=:,%"), data, headers)
                response = connection.getresponse()
                content = response.read().decode("utf-8", "replace")
            except OSError as error:
                raise Stop(f"{self.side.name}的後端沒有回應 {method} {url}（{error}）：\n{self.side.log()}") from None
        cookies = response.headers.get_all("set-cookie") or []
        for cookie in cookies:
            self.cookies.update({name: value.value for name, value in SimpleCookie(cookie).items()})
        cookies = [re.sub(r"=[^;]{20,}", "=（登入權杖）", cookie, count=1) for cookie in cookies]        # 權杖是亂數，其他設定照樣比較
        return {"status": response.status, "type": response.headers.get("content-type"), "cookie": cookies, "body": content}, \
            time.perf_counter() - started


def malformed(api, path, details):
    """產生格式錯誤的請求：不是純文字的參數都改成 x，內容的每一欄都改成 [[]]；沒有可以弄錯的地方就回傳 None。"""
    def plain(schema):
        return all(part["type"] in ("string", "null") and not part.keys() & {"format", "pattern"} for part in schema.get("anyOf", [schema]))
    typed = {(part["in"], part["name"]) for part in details.get("parameters", []) if not plain(part["schema"])}
    url = re.sub(r"\{(\w+)\}", lambda found: "x" if ("path", found[1]) in typed else "0", path)
    query, body = "&".join(f"{name}=x" for place, name in sorted(typed) if place == "query"), None
    if "requestBody" in details:
        schema = details["requestBody"]["content"]["application/json"]["schema"]
        name = next(part["$ref"] for part in schema.get("anyOf", [schema]) if "$ref" in part).rsplit("/", 1)[1]
        body = dict.fromkeys(api["components"]["schemas"][name]["properties"], [[]])
    return (f"{url}?{query}".rstrip("?"), body) if typed or body else None


def exercise(sides, api, requests, values):
    """向兩版同時送出同樣的請求並記錄回應；回傳每個操作在兩版各花多少時間，以及舊版本來就會出錯（500）的請求。"""
    browsers, spent, broken, outdated = together(Side.serve, sides), {}, [], []

    def send(kind, method, url, body=None):
        (old, _), _ = answers = together(lambda browser: browser.send(method, url, body), browsers, sides)
        total = spent.setdefault(operation(api, method, url), [0, 0])
        for number, (answer, seconds) in enumerate(answers):
            sides[number].record(f"{kind} {method} {url} {json.dumps(body, ensure_ascii=False)[:200] if body else ''}".strip(), answer)
            total[number] += seconds
        if old["status"] == 500:
            broken.append(f"{method} {url}")
        return old

    def login(name):
        answer = send("請求", "POST", "/api/auth/login", {"username": name, "password": PASSWORD})
        if answer["status"] != 200:
            raise Stop(f"測試帳號 {name} 無法登入：{answer['body']}")

    every = [(method.upper(), path, details) for path, methods in api["paths"].items()
             for method, details in methods.items() if method in METHODS]
    bare = [(method, re.sub(r"\{\w+\}", "0", path)) for method, path, _ in every if f"{method} {path}" != BACKGROUND]
    private = [(method, url) for method, url in bare if send("未登入", method, url)["status"] == 401]
    login(ADMIN)
    for method, url, status, body, name in requests:
        for full in expand(url, values):
            answer = send("請求", method, full, fill(body, values))
            if answer["status"] != status:
                outdated.append(f"{method} {full} 應該回 {status}，舊版卻回 {answer['status']}：{answer['body'][:300]}")
        if name:
            reply = json.loads(answer["body"])
            values[name] = next((part["id"] for part in (reply, *reply.values()) if isinstance(part, dict) and "id" in part), 0)
    if outdated:
        raise Stop(f"{REQUESTS.name} 和舊版的實際結果不符：\n  " + "\n  ".join(outdated))
    login(ADMIN)
    for method, path, details in every:
        if wrong := malformed(api, path, details):
            send("格式錯誤", method, *wrong)
    login(USER)
    for method, url in private:
        send("一般帳號", method, url)
    for side in sides:
        side.record("後端錯誤 server.log", sorted(set(re.findall(r"^\w[\w.]*(?:Error|Exception)\b.*", side.log(0), re.M))))
    return spent, broken


# ───────────────────────── 寫入結果 ─────────────────────────
def table_states(side):
    """各資料表至今寫入的筆數和檔案編號；和執行前不同，就代表執行期間有寫入。"""
    with connect(side.dsn) as connection, connection.cursor() as cursor:
        for _ in range(100):            # 其他連線都關閉後，統計才完整
            cursor.execute("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid()")
            if not cursor.fetchone()[0]:
                break
            time.sleep(.1)
        cursor.execute("SELECT relname, n_tup_ins + n_tup_upd + n_tup_del, pg_relation_filenode(relid) "
                       "FROM pg_stat_user_tables WHERE schemaname = 'public'")
        return {name: state for name, *state in cursor.fetchall()}


def record_databases(sides, before):
    """記錄資料表結構，以及執行期間寫入過的資料表；資料列只列出兩版不同的，其他列已確認相同。"""
    after = together(table_states, sides)
    written = sorted({name for old, new in zip(before, after) for name in old.keys() | new.keys() if old.get(name) != new.get(name)})

    def structure(side):
        with connect(side.dsn) as connection, connection.cursor() as cursor:
            for kind, query in (
                    ("欄位", "SELECT table_name, json_agg(concat_ws(' ', column_name, data_type, is_nullable, column_default) ORDER BY ordinal_position) "
                             "FROM information_schema.columns WHERE table_schema = 'public' GROUP BY 1"),
                    ("索引", "SELECT tablename, json_agg(indexdef ORDER BY indexdef) FROM pg_indexes WHERE schemaname = 'public' GROUP BY 1")):
                cursor.execute(query)
                for name, parts in cursor.fetchall():
                    side.record(f"資料庫 {name} 的{kind}", parts)

    def hashes(side, table):
        with connect(side.dsn) as connection, connection.cursor() as cursor:
            cursor.execute("SELECT to_regclass(%s)", (f'public."{table}"',))
            if not cursor.fetchone()[0]:
                return Counter()
            cursor.execute(sql.SQL("SELECT hashtextextended(t::text, 0) FROM {} t").format(sql.Identifier(table)))
            return Counter(value for value, in cursor)

    def rows(side, table, wanted):
        with connect(side.dsn) as connection, connection.cursor() as cursor:
            cursor.execute("SELECT array_agg(attname::text ORDER BY attnum) FROM pg_index JOIN pg_attribute ON attrelid = indrelid AND attnum = ANY(indkey) "
                           "WHERE indrelid = %s::regclass AND indisunique GROUP BY indexrelid, indisprimary ORDER BY indisprimary DESC, indexrelid LIMIT 1",
                           (f'public."{table}"',))
            key = [name for name in (cursor.fetchone() or [[]])[0] if name not in UNSTABLE]
            cursor.execute(sql.SQL("SELECT to_jsonb(t) FROM {} t WHERE hashtextextended(t::text, 0) = ANY(%s)").format(sql.Identifier(table)), (wanted,))
            # 沒有固定鍵值的資料列（例如登入紀錄）按內容排序，兩版才對得起來
            return sorted(((side.clean("/".join(str(row[name]) for name in key)), side.clean(row)) for row, in cursor.fetchall()),
                          key=lambda row: json.dumps(row, ensure_ascii=False, sort_keys=True))

    together(structure, sides)
    for table in written:
        old, new = together(lambda side: hashes(side, table), sides)
        for side, own, other in zip(sides, (old, new), (new, old)):
            side.record(f"資料庫 {table}", {"筆數": sum(own.values())})
            if wanted := list(own - other):
                for key, row in rows(side, table, wanted):
                    side.record(f"資料庫 {table} {key or '資料列'}", row)


def file_states(side):
    """程式、收件夾和輸出資料夾裡，每個檔案的大小和修改時間。"""
    states = {}
    for part in ("code", "inbox", "output"):
        for path in (side.folder / part).rglob("*"):
            name = path.relative_to(side.folder).as_posix()
            if path.is_file() and "__pycache__" not in name and not name.endswith(("-shm", "-journal")):
                # SQLite 剛寫入的內容可能還在 -wal 檔，併入主檔一起看
                states.setdefault(name.removesuffix("-wal"), []).append((path.stat().st_size, path.stat().st_mtime_ns))
    return states


def content(path):
    """檔案內容：SQLite 逐表列出，文字和 JSON 直接比較，其他檔案比較雜湊值。"""
    if not path.exists():
        return "（已刪除）"
    data = path.read_bytes()
    if data.startswith(b"SQLite format 3\0"):
        with closing(sqlite3.connect(path)) as file:
            file.row_factory = sqlite3.Row
            names = [name for name, in file.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY 1").fetchall()]
            return {name: [dict(row) for row in file.execute(f'SELECT * FROM "{name}"')] for name in names}
    if zipfile.is_zipfile(path):            # 備份檔；裡面的帳本已經另外比較，這裡只看有哪些檔案
        with zipfile.ZipFile(path) as archive:
            return sorted(archive.namelist())
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return hashlib.sha256(data).hexdigest()
    return json.loads(text) if path.suffix == ".json" else text.splitlines()


def record_files(sides, before):
    """記錄執行期間新增、修改或刪除的本機檔案，以及被封鎖的連線和寫入。"""
    for side, other, old, new in zip(sides, sides[::-1], before, together(file_states, sides)):
        for name in sorted(name for name in old.keys() | new.keys() if old.get(name) != new.get(name)):
            pair = side.folder / name, other.folder / name
            # 大檔案通常一字不差，不必逐行處理；SQLite 可能還有 -wal 檔，一律讀內容
            same = pair[0].suffix != ".sqlite3" and all(path.exists() for path in pair) and filecmp.cmp(*pair, shallow=False)
            side.record(f"檔案 {side.clean(name)}", "（兩版一字不差）" if same else content(pair[0]))
        blocked = {line for path in side.folder.glob("blocked-*.txt") for line in path.read_text("utf-8").splitlines()}
        side.record("封鎖 連到外部或寫到資料夾外", sorted(blocked))


# ───────────────────────── 整個流程 ─────────────────────────
def check_isolation(side):
    """實際試著連到外部、寫到資料夾外面，兩種都被擋下才繼續。"""
    probe = ("import socket, sys\n"
             "def blocked(action):\n"
             "    try:\n"
             "        action()\n"
             "    except OSError as error:\n"
             "        return 'compare_api' in str(error)\n"
             "print(blocked(lambda: socket.create_connection(('192.0.2.1', 80), 1)), blocked(lambda: open(sys.argv[1], 'w')))")
    for python in {sys.executable, str(side.python)}:
        output = side.run("-c", probe, side.folder.parent / "outside.txt", python=python)[1]
        if output.split() != ["True", "True"]:
            raise Stop(f"{side.name}的隔離沒有生效，停止比對：{output}")
    for path in side.folder.glob("blocked-*.txt"):
        path.unlink()


def about(side, *versions):
    """讀取這一版的 API 文件和規則版本。"""
    path = side.folder / "about.json"
    code, output = side.run("compare_api.py", "describe", path, *versions, python=side.python)
    if code:
        raise Stop(f"{side.name}無法載入後端：\n{output[-3000:]}")
    return json.loads(path.read_text("utf-8"))


def record_api(side, api):
    for path, methods in api["paths"].items():
        for method, details in methods.items():
            side.record(f"文件 {method.upper()} {path}", details)
    for name, schema in api["components"]["schemas"].items():
        side.record(f"文件 模型 {name}", schema)
    side.record("文件 其他", {key: value for key, value in api.items() if key not in ("paths", "components")})


def slower(spent):
    """明顯變慢的請求和排程：比舊版多 0.5 秒以上，而且超過 1.5 倍。"""
    return [f"{name}：{old:.1f} → {new:.1f} 秒" for name, (old, new) in spent.items() if new - old > .5 and new > old * 1.5]


def check(args):
    base, head = (git("rev-parse", "--verify", f"{name}^{{commit}}") for name in (args.base, args.head))
    pending = git("status", "--porcelain", "--", "*.py", "*.sql", ":(exclude)*/compare_api.py", ":(exclude)*/tests/*")
    if head == git("rev-parse", "HEAD") and pending:
        raise Stop(f"以下程式還沒 commit，不會列入比對，請先 commit：\n{pending}")
    live = production(Path(args.live or Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")).parent).resolve())
    requests, started, spent, sides = load_requests(REQUESTS), time.perf_counter(), {}, []

    def progress(text):
        print(f"[{time.perf_counter() - started:4.0f} 秒] {text}", flush=True)

    with tempfile.TemporaryDirectory(prefix="compare_api_") as temp, postgres(Path(temp)) as server:
        try:
            progress(f"取出舊版 {base[:8]} 和新版 {head[:8]}")
            with ThreadPoolExecutor(2) as pool:
                sides += pool.map(lambda part: Side(part[0], Path(temp, part[1]), part[2], live, server),
                                  (("舊版", "old", base), ("新版", "new", head)))
            together(check_isolation, sides)
            old = about(sides[0])
            new = about(sides[1], *old["versions"])
            if new["versions"] != old["versions"]:
                raise Stop(f"新版無法沿用舊版的規則版本：{old['versions']} → {new['versions']}")
            check_coverage(old["api"], requests)
            for side, found in zip(sides, (old, new)):
                record_api(side, found["api"])

            progress("唯讀複製正式資料庫")
            with connect(server + "postgres") as connection, connection.cursor() as cursor:
                cursor.execute("CREATE DATABASE compare_old")
            copy_database(live["dsn"], sides[0].dsn)
            with connect(sides[0].dsn) as connection, connection.cursor() as cursor:
                cursor.execute("SELECT max(trade_date) FROM price_daily")
                day = cursor.fetchone()[0]
            prepare(server, day)
            for side in sides:
                rewind(side, day)
            values = choose(server, sides, day)
            before = together(table_states, sides), together(file_states, sides)

            progress(f"執行每晚排程的程式（{day}）")
            deliver(server, sides, day, "2454", "ddr4_16")
            spent.update(run_scripts(sides, SCRIPTS, values))
            progress("送出請求")
            deliver(server, sides, day, "2303", "ddr5_16")
            timing, broken = exercise(sides, old["api"], requests, values)
            spent.update(timing)
            spent.update(run_scripts(sides, BACKTEST, values))

            progress("比較結果")
            for side in sides:
                side.stop()
            record_databases(sides, before[0])
            record_files(sides, before[1])
            same = compare_rules.compare(*(side.save() for side in sides))
        finally:
            for side in sides:
                side.stop()
    if broken:
        print("\n舊版原本就會出錯（500）的請求：", *broken, sep="\n  ")
    if found := slower(spent):
        print("\n新版明顯變慢（不影響比對結果，請確認原因）：", *found, sep="\n  ")
    progress("比對通過：結果完全相同。" if same else "比對未通過：差異列在上面。")
    return 0 if same else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description="比對新舊兩版後端的 API 回應、每晚排程和寫入結果")
    parser.add_argument("--base", required=True, help="舊版 commit，通常是正式環境目前的 commit")
    parser.add_argument("--head", default="HEAD", help="新版 commit（預設 HEAD）")
    parser.add_argument("--live", help="正式環境的專案資料夾，只讀取（預設是這個 git 儲存庫的主要資料夾）")
    args = parser.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except (AttributeError, ValueError):
        pass
    try:
        return check(args)
    except Stop as error:
        print(f"\n停止：{error}")
        return 2


if __name__ == "__main__":
    inside = {"describe": describe, "capture": capture}.get(sys.argv[1] if len(sys.argv) > 1 else "")
    raise SystemExit(inside(*sys.argv[2:]) if inside else main())
