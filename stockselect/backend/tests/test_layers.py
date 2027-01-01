"""後端分層：import 只能往下層走、每個 app 的 import 都找得到、夜間排程啟動時用不到資料庫。

分層規則見 stockselect/README.md 的「後端分層」。
"""
import ast
import os
import re
import subprocess
import sys
import unittest
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
APP = "stockselect/backend/app/"
DATABASE = {"db", "sqlite3", "psycopg2"}
# 各層可以使用的程式。main.py 負責組裝，不受限制；沒有列出的共用檔案不能使用其他 app 程式。
ALLOWED = {
    "routers": {"services", "repositories", "strategies", "auth", "schemas", "config"},
    "services": {"services", "repositories", "strategies", "config", "paths", "rules_version"},
    "repositories": {"repositories", "config", "paths"} | DATABASE,
    "strategies": {"strategies"},
    "auth": {"repositories", "config"},
    "db": {"config", "psycopg2"},
}
# 還沒拆完的地方，{被使用的程式: 仍在使用它的程式}。只能減少：拆好一個就刪掉一個，全部完成時是空的。
EXCEPTIONS = {
    "db": """auth
        routers/active_etf routers/broker_flow routers/decision routers/drawings routers/drill routers/market
        routers/memory routers/patterns routers/portfolio routers/screen routers/stock routers/themes
        routers/watchlist routers/weekly
        services/broker_flow services/free_chip_filters services/growth services/growth_quality services/holder_data
        services/main_cost services/memory_fetch services/memory_quotes services/pipeline_health services/wave_cost
        services/decision/decision_calibration services/decision/decision_digest services/decision/decision_snapshots
        services/decision/decision_themes services/decision/entry_conditions services/decision/holding_risk
        services/decision/paper_account services/decision/research_results services/decision/strategy_lab
        services/lin/deep_pullback services/lin/lin_exits services/lin/lin_prediction_daily
        services/lin/lin_stream_replay
        strategies/decision_center""",
    "sqlite3": """services/broker_flow services/line_notify services/decision/strategy_lab
        services/lin/lin_predictions services/lin/lin_streams""",
    "psycopg2": "routers/memory services/memory_quotes services/decision/decision_snapshots",
    "routers/screen": "routers/patterns routers/watchlist routers/weekly",
    "routers/patterns": "routers/watchlist",
    "routers/stock": "routers/portfolio",
    "rules_version": "routers/lin_streams",
    "services/decision/decision_calibration": "strategies/decision_center",
    "services/decision/holding_risk": "strategies/decision_center",
}


def read(root):
    """{相對路徑: 原始碼}：整個專案的 Python 程式，不含套件和本機資料。"""
    found = {}
    for folder, names, files in os.walk(root):
        names[:] = [name for name in names if not name.startswith(".") and name not in ("node_modules", "__pycache__")]
        for name in files:
            if name.endswith(".py"):
                path = Path(folder, name)
                found[path.relative_to(root).as_posix()] = path.read_text(encoding="utf-8-sig")
    return found


def outer(tree):
    """載入檔案就會執行的部分；函式和類別只算名稱，不看內容。"""
    stack = [tree]
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            stack += ast.iter_child_nodes(node)


def imports(path, nodes):
    """每個 import 的完整名稱，例如 (行號, ["app", "services", "growth", "passes"])。"""
    package = path.split("/")[:-1]
    for node in nodes:
        if isinstance(node, ast.Import):
            names = [alias.name.split(".") for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = package[:len(package) - node.level + 1] if node.level else []
            names = [base + (node.module.split(".") if node.module else []) + [alias.name] for alias in node.names]
        else:
            continue
        for name in names:      # nightly.py 從專案根目錄載入，名稱前面多了資料夾
            yield node.lineno, name[2:] if name[:2] == ["stockselect", "backend"] else name


def named(tree):
    """用字串指定的模組：patch("app.…") 的第一個參數，以及指令裡接在 -m 後面的名稱。"""
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and ast.unparse(node.func).split(".")[-1] == "patch":
            values = node.args[:1]
        elif isinstance(node, ast.List):
            values = [value for option, value in pairwise(node.elts) if ast.unparse(option) == "'-m'"]
        else:
            continue
        for value in values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                yield value.lineno, value.value.split(".")


class Code:
    """一份專案的原始碼。模組以 app 底下的路徑表示，例如 services/growth；空字串是 app 本身。"""

    def __init__(self, sources):
        self.modules = {re.sub(r"(^|/)__init__$", "", path[len(APP):-3]): path for path in sources if path.startswith(APP)}
        self.trees = {path: ast.parse(source, path) for path, source in sources.items()
                      if path.startswith(APP) or re.search(r"\bapp\b", source)}

    def along(self, name):
        """名稱經過的模組，由外到內：["services", "growth", "passes"] → "", services, services/growth。"""
        return [""] + [module for i in range(len(name)) if (module := "/".join(name[:i + 1])) in self.modules]

    def defines(self, module, name):
        for node in outer(self.trees[self.modules[module]]):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                found = {node.name}
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                found = {alias.asname or alias.name.split(".")[0] for alias in node.names}
            else:
                found = {node.id} if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) else set()
            if name in found:
                return True
        return False

    def missing(self):
        """找不到的 import 和用字串指定的模組；檔案搬過就列出新位置。"""
        errors = []
        for path, tree in self.trees.items():
            for line, (top, *name) in [*imports(path, ast.walk(tree)), *named(tree)]:
                if top != "app":
                    continue
                module = self.along(name)[-1]
                rest = name[module.count("/") + 1 if module else 0:]
                if rest and not self.defines(module, rest[0]):
                    wanted = ".".join(["app", *name[:len(name) - len(rest) + 1]])
                    moved = ["app." + other.replace("/", ".") for other in self.modules if other.split("/")[-1] == rest[0]]
                    errors.append(f"{path} 第 {line} 行：找不到 {wanted}"
                                  + (f"，現在的位置是 {'、'.join(moved)}" if moved else ""))
        return errors

    def violations(self, exceptions):
        """違反分層的 import，以及例外清單裡已經不需要的項目。"""
        errors, needed = [], set()
        listed = {(user, used) for used, users in exceptions.items() for user in users.split()}
        for path, tree in self.trees.items():
            if not path.startswith(APP) or path == APP + "main.py":
                continue
            user = path[len(APP):-3]
            layer = user.split("/")[0]
            for line, (top, *name) in imports(path, ast.walk(tree)):
                used = self.along(name)[-1] if top == "app" else top if top in DATABASE else ""
                if not used or used.split("/")[0] in ALLOWED.get(layer, ()):
                    continue
                if (user, used) in listed:
                    needed.add((user, used))
                else:
                    errors.append(f"app/{user}.py 第 {line} 行：{layer} 不能使用 {used}，"
                                  f"可以使用的有：{'、'.join(sorted(ALLOWED.get(layer, ()))) or '無'}")
        return errors + [f"例外清單的 {used}: {user} 已經不需要，請刪除" for user, used in sorted(listed - needed)]


class LayersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.code = Code(read(ROOT))

    def test_imports_only_go_down(self):
        self.assertEqual(self.code.violations(EXCEPTIONS), [])

    def test_every_app_import_exists(self):
        self.assertEqual(self.code.missing(), [])

    def test_nightly_starts_without_settings_or_database(self):
        """PostgreSQL 故障時也要能記下失敗原因，所以 nightly.py 一啟動就載入的程式不能用到設定和資料庫。

        它從專案根目錄載入 app，這些程式裡的 import 也必須是相對路徑，所以實際啟動一次。
        """
        env = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}
        run = subprocess.run([sys.executable, "-c", "import sys, nightly; print(*sys.modules)"],
                             cwd=ROOT, env=env, capture_output=True, encoding="utf-8", errors="replace")
        self.assertEqual(run.returncode, 0, run.stderr)
        loaded, app = set(run.stdout.split()), "stockselect.backend.app."
        self.assertIn(app + "repositories.pipeline_monitor", loaded)
        self.assertFalse(loaded & {app + "config", app + "db", "psycopg2"})


class MistakesTest(unittest.TestCase):
    """檢查本身要抓得到錯誤，並說明原因。"""
    FILES = {"__init__": "", "config": "", "db": "from . import config\nimport psycopg2\ndef query(): pass\n",
             "services/__init__": "", "services/growth": "from ..strategies.swings import MAX\n",
             "strategies/__init__": "", "strategies/swings": "MAX = 1\n"}

    def code(self, files=None, **scripts):
        app = {f"{APP}{name}.py": source for name, source in {**self.FILES, **(files or {})}.items()}
        return Code({**app, **{f"{name}.py": source for name, source in scripts.items()}})

    def test_correct_code_has_no_errors(self):
        code = self.code(nightly="from app.services.growth import MAX\nimport app.db as db\n")
        self.assertEqual(code.violations({}) + code.missing(), [])

    def test_upward_import(self):
        for source in ("from ..services import growth\n", "def f():\n    from ..services.growth import MAX\n"):
            with self.subTest(source):
                errors = self.code({"strategies/swings": source}).violations({})
                self.assertEqual(len(errors), 1)
                self.assertRegex(errors[0], r"app/strategies/swings\.py 第 \d 行：strategies 不能使用 services/growth")

    def test_database_outside_repositories(self):
        errors = self.code({"services/growth": "import sqlite3\nfrom .. import db\n"}).violations({})
        self.assertEqual([error.split("不能使用 ")[1].split("，")[0] for error in errors], ["sqlite3", "db"])

    def test_old_location_shows_the_new_one(self):
        for source in ("from app import growth\n", "from app.growth import MAX\n",
                       "def f():\n    from stockselect.backend.app.growth import MAX\n",
                       "patch('app.growth.MAX')\n", "run(['python', '-m', 'app.growth', '--dsn', dsn])\n"):
            with self.subTest(source):
                errors = self.code(script=source).missing()
                self.assertEqual(len(errors), 1)
                self.assertRegex(errors[0], r"script\.py 第 \d 行：找不到 app\.growth，現在的位置是 app\.services\.growth")

    def test_unknown_name(self):
        errors = self.code({"services/growth": "from ..strategies.swings import MIN\n"}).missing()
        self.assertEqual(errors, [f"{APP}services/growth.py 第 1 行：找不到 app.strategies.swings.MIN"])

    def test_exception_list_can_only_shrink(self):
        files = {"services/growth": "from .. import db\n"}
        self.assertEqual(self.code(files).violations({"db": "services/growth"}), [])
        self.assertEqual(self.code().violations({"db": "services/growth"}), ["例外清單的 db: services/growth 已經不需要，請刪除"])


if __name__ == "__main__":
    unittest.main()
