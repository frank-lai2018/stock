import hashlib
import io
import json
import subprocess
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import compare_rules
from app import rules_version

APP = "stockselect/backend/app"
BACKTEST = "stockselect/backend/backtest_decision_center.py"
# 迷你版的策略程式：介面和正式程式相同，不需要資料庫。和較舊的 commit 一樣沒有 stock_paths.py。
FILES = {
    "stockselect/sql/mv_stock_snapshot.sql": "SELECT 1\n",
    f"{APP}/__init__.py": "",
    f"{APP}/db.py": """import os
assert os.environ["PGOPTIONS"] == "-c default_transaction_read_only=on"


def query(sql, params=None):
    return []
""",
    f"{APP}/strategy_policy.py": "def empty_holdings():\n    return {}\n\n\ndef model_settings():\n    return {'lot_size': 1}\n",
    f"{APP}/entry_conditions.py": "def attach(response):\n    pass\n",
    f"{APP}/lin_bojin.py": "def attach(response, scan):\n    pass\n",
    f"{APP}/decision_center.py": """from app import db, research_results
STOP = 8
MODES = {"classic": "v1", "momentum": "v2"}
GATES = {"trend_template": "", "breakout": ""}
DEFAULT_MODE, DEFAULT_GATE = "momentum", "trend_template"


def scan_market(min_amt, include_lin_bojin):
    db.query("SELECT close FROM price_daily")
    return {"as_of": "2026-12-31", "items": [{"stock_id": "2330", "stop": 100 - STOP}, {"stock_id": "2454", "stop": 50}]}


def market_regime(as_of):
    return {"above": True}


def current_holdings():
    return {}


def calibration_rows(mode, as_of):
    return [{"fingerprint": research_results.fingerprint()}]


def build_decision_response(scan, calibration, holdings, **settings):
    return {"gate": settings["gate"], "items": scan["items"]}
""",
    f"{APP}/research_results.py": """import hashlib
import time
from pathlib import Path


def fingerprint():
    return hashlib.sha256(b"".join(path.read_bytes() for path in Path(__file__).parent.rglob("decision_center.py"))).hexdigest()


def build_report(data, by_date, combos, picks, capital, lot_size):
    return {"fingerprint": fingerprint(), "computed_at": time.time_ns(), "combos": combos, "lot_size": lot_size}
""",
    f"{APP}/walk_forward.py": """import hashlib
import time
from pathlib import Path
from . import research_results


def fingerprint():
    return hashlib.sha256(Path(__file__).read_bytes() + research_results.fingerprint().encode()).hexdigest()


def build(days, by_date, bars, market, combos, *, train_days, test_days, max_folds):
    return {"fingerprint": fingerprint(), "computed_at": time.time_ns(), "order": [item["stock_id"] for day in by_date for item in by_date[day]]}
""",
    BACKTEST: """import random


class Picks:
    def to_dict(self, orient):
        return [{"variant": "momentum", "date": "2026-12-01", "stock_id": "2330", "ret": .1}]


def load_all(start):
    return {"dates": ["2026-12-01"], "px": None, "market": {}}


def scan_candidates(data, workers):
    return {"2026-12-01": [{"stock_id": str(number)} for number in random.sample(range(1000, 1020), 20)]}


def variants():
    return [("momentum", "trend_template")]


def price_bars(px):
    return {}


def evaluate(data, by_date, combos):
    return Picks()
""",
}


class CompareRulesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo, self.temp, self.table = (Path(folder.name) / name for name in ("repo", "temp", "rules_versions.json"))
        self.repo.mkdir()
        self.temp.mkdir()
        self.table.write_text("{}", encoding="utf-8")
        self.git("init")
        self.base = self.commit(FILES)
        for target, name, value in ((compare_rules, "REPO", self.repo), (rules_version, "PATH", self.table),
                                    (tempfile, "tempdir", str(self.temp))):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(compare_rules, "write_counts", return_value={"price_daily": 1, "trade_log": 1})
        self.write_counts = patcher.start()
        self.addCleanup(patcher.stop)

    def git(self, *arguments):
        return subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *arguments],
                              cwd=self.repo, check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()

    def commit(self, files):
        for name, text in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
        self.git("add", "-A")
        self.git("commit", "-m", "change")
        return self.git("rev-parse", "HEAD")

    def move_strategy(self):
        """只搬檔案和加註解，不改規則。"""
        (self.repo / APP / "rules").mkdir()
        self.git("mv", f"{APP}/decision_center.py", f"{APP}/rules/decision_center.py")
        return self.commit({f"{APP}/rules/decision_center.py": "# 搬到 rules 資料夾\n" + FILES[f"{APP}/decision_center.py"],
                            f"{APP}/walk_forward.py": "# 滾動驗證\n" + FILES[f"{APP}/walk_forward.py"],
                            "stock_paths.py": ""})

    def split_strategy(self, daily=None):
        """把每日流程拆到另一個檔案，不改規則。"""
        rules = FILES[f"{APP}/decision_center.py"]
        start, end = rules.index("def scan_market("), rules.index("def build_decision_response(")
        return self.commit({
            f"{APP}/decision_center.py": rules[:start] + rules[end:],
            f"{APP}/services/daily_decision.py": "from app import db, research_results\nfrom app.decision_center import STOP\n\n\n"
                                                 + (daily or rules[start:end])})

    def change_stop(self):
        return self.commit({f"{APP}/decision_center.py": FILES[f"{APP}/decision_center.py"].replace("STOP = 8", "STOP = 7")})

    def compare(self, *arguments):
        output = io.StringIO()
        with redirect_stdout(output):
            code = compare_rules.main(["--base", self.base, *arguments])
        self.assertEqual(list(self.temp.iterdir()), [], "暫存資料夾沒有清除")
        return code, output.getvalue()

    def registered(self):
        return json.loads(self.table.read_text(encoding="utf-8"))

    def test_each_side_runs_its_own_code_and_the_project_stays_untouched(self):
        self.change_stop()
        before = self.git("status", "--porcelain", "--ignored")
        code, output = self.compare("--quick")
        self.assertEqual(code, 1, output)
        self.assertIn("當日選股 2330", output)
        self.assertIn("stop：92 → 93", output)
        self.assertEqual(self.git("status", "--porcelain", "--ignored"), before)

    def test_moved_code_with_identical_results_can_be_registered(self):
        self.move_strategy()
        code, output = self.compare("--register", "--note", "搬移檔案")
        self.assertEqual(code, 0, output)
        for kind in ("當日選股", "每日決策", "歷史掃描", "滾動驗證", "歷史成交", "歷史回測", "整張回測"):
            self.assertRegex(output, f"{kind}：比較 [0-9,]+ 項，完全相同")
        # 登記的必須是新程式上線後會算出的指紋；滾動驗證的指紋以沿用的規則版本計算。
        digest = lambda *parts: hashlib.sha256("".join(parts).encode()).hexdigest()
        rules, walk = FILES[f"{APP}/decision_center.py"], FILES[f"{APP}/walk_forward.py"]
        version = digest(rules)
        entries = self.registered()
        self.assertEqual({key: entry["version"] for key, entry in entries.items()}, {
            digest("# 搬到 rules 資料夾\n", rules): version,
            digest("# 滾動驗證\n", walk, version): digest(walk, version)})
        for entry in entries.values():
            self.assertEqual((entry["note"], entry["verified"]["base"]), ("搬移檔案", self.base))
        code, output = self.compare("--register", "--note", "再登記一次")
        self.assertIn("不需要登記", output)
        self.assertEqual((code, self.registered()), (0, entries))

    def test_functions_moved_to_another_file_are_still_compared(self):
        self.split_strategy()
        code, output = self.compare("--register", "--note", "拆開檔案")
        self.assertEqual(code, 0, output)
        self.assertEqual(set(entry["note"] for entry in self.registered().values()), {"拆開檔案"})
        rules = FILES[f"{APP}/decision_center.py"]
        daily = rules[rules.index("def scan_market("):rules.index("def build_decision_response(")]
        for old, new, kind in (("100 - STOP", "101 - STOP", "當日選股"), ('{"above": True}', '{"above": False}', "大盤狀態"),
                               ('"fingerprint": ', '"n": 1, "fingerprint": ', "分數校準")):
            with self.subTest(kind):
                self.assertEqual(daily.count(old), 1, old)
                self.split_strategy(daily.replace(old, new))
                code, output = self.compare("--quick")
                self.assertEqual(code, 1, output)
                self.assertRegex(output, f"{kind}：比較 [0-9,]+ 項，[0-9,]+ 項不同")

    def test_a_function_defined_twice_stops(self):
        self.commit({f"{APP}/services/other.py": "def market_regime(as_of):\n    return {}\n"})
        code, output = self.compare("--quick")
        self.assertEqual(code, 2, output)
        self.assertIn("找不到唯一的 函式 market_regime", output)

    def test_every_stage_is_compared(self):
        # 每個階段各改一處，只影響自己的結果。
        edits = {
            f"{APP}/decision_center.py": (('{"above": True}', '{"above": False}'), ('[{"fingerprint"', '[{"n": 1, "fingerprint"')),
            f"{APP}/entry_conditions.py": (("    pass", "    response['entry'] = 1"),),
            f"{APP}/walk_forward.py": (('return {"fingerprint"', 'return {"extra": 1, "fingerprint"'),),
            f"{APP}/research_results.py": (('"lot_size": lot_size}', '"lot_size": lot_size, "extra": 1}'),),
            BACKTEST: (('{"stock_id": str(number)}', '{"stock_id": str(number), "extra": 1}'), ('"ret": .1', '"ret": .2')),
        }
        changed = {}
        for name, pairs in edits.items():
            changed[name] = FILES[name]
            for old, new in pairs:
                self.assertEqual(changed[name].count(old), 1, old)
                changed[name] = changed[name].replace(old, new)
        self.commit(changed)
        code, output = self.compare()
        self.assertEqual(code, 1, output)
        self.assertRegex(output, "當日選股：比較 [0-9,]+ 項，完全相同")
        for kind in ("大盤狀態", "分數校準", "每日決策", "歷史掃描", "滾動驗證", "歷史成交", "歷史回測", "整張回測"):
            self.assertRegex(output, f"{kind}：比較 [0-9,]+ 項，[0-9,]+ 項不同")

    def test_passing_without_register_does_not_write_the_table(self):
        self.move_strategy()
        self.assertEqual(self.compare()[0], 0)
        self.assertEqual(self.registered(), {})

    def test_different_results_are_never_registered(self):
        self.change_stop()
        code, output = self.compare("--register", "--note", "x")
        self.assertEqual(code, 1, output)
        self.assertEqual(self.registered(), {})

    def test_data_updated_during_the_run_invalidates_the_comparison(self):
        self.move_strategy()
        self.write_counts.side_effect = [{"price_daily": 1, "trade_log": 1}, {"price_daily": 2, "trade_log": 9}]
        code, output = self.compare("--register", "--note", "x")
        self.assertEqual(code, 2, output)
        self.assertIn("price_daily", output)
        self.assertNotIn("trade_log", output, "沒有讀取的資料表不影響結果")
        self.assertEqual(self.registered(), {})

    def test_quick_or_shortened_runs_cannot_register(self):
        for option in (["--quick"], ["--start", "2026-01-01"], ["--train-days", "20"], ["--test-days", "5"],
                       ["--max-folds", "1"]):
            with self.subTest(option=option), redirect_stderr(io.StringIO()) as error, self.assertRaises(SystemExit) as stop:
                self.compare("--register", "--note", "x", *option)
            self.assertEqual(stop.exception.code, 2)
            self.assertIn("不能登記", error.getvalue())
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.compare("--register")

    def test_snapshot_sql_change_cannot_be_verified(self):
        self.commit({"stockselect/sql/mv_stock_snapshot.sql": "SELECT 2\n"})
        code, output = self.compare("--register", "--note", "x")
        self.assertEqual(code, 2, output)
        self.assertIn("mv_stock_snapshot.sql 有變動", output)
        self.assertEqual(self.registered(), {})

    def test_uncommitted_or_failing_code_stops(self):
        path = self.repo / APP / "decision_center.py"
        path.write_text("raise RuntimeError('壞掉的程式')\n", encoding="utf-8")
        code, output = self.compare("--quick")
        self.assertEqual(code, 2, output)
        self.assertIn("還沒 commit", output)
        self.commit({})
        code, output = self.compare("--quick")
        self.assertEqual(code, 2, output)
        self.assertIn("壞掉的程式", output)

    def test_one_failure_stops_the_other_side_and_its_workers(self):
        # 舊版正在多程序掃描（以 60 秒的子程序代替），新版一開始就失敗。
        center = f"{APP}/decision_center.py"
        self.base = self.commit({center: FILES[center].replace(
            '    db.query("SELECT close FROM price_daily")\n',
            "    import subprocess, sys\n    subprocess.run([sys.executable, '-c', 'import time; time.sleep(60)'])\n")})
        self.commit({center: FILES[center].replace("    db.query(", "    raise RuntimeError('新版失敗')\n    db.query(")})
        started = time.monotonic()
        code, output = self.compare("--quick")                       # compare() 會確認暫存資料夾已清除
        self.assertEqual(code, 2, output)
        self.assertIn("新版失敗", output)
        self.assertLess(time.monotonic() - started, 30)

    def test_existing_registration_is_not_overwritten(self):
        self.move_strategy()
        self.assertEqual(self.compare("--register", "--note", "搬移檔案")[0], 0)
        entries = {key: {**entry, "version": key} for key, entry in self.registered().items()}
        self.table.write_text(json.dumps(entries), encoding="utf-8")
        code, output = self.compare("--register", "--note", "x")
        self.assertEqual(code, 2, output)
        self.assertIn("已登記為其他版本", output)
        self.assertEqual(self.registered(), entries)


class DifferencesTest(unittest.TestCase):
    def test_items_on_only_one_side_are_differences(self):
        with tempfile.TemporaryDirectory() as folder:
            both, one = Path(folder, "both"), Path(folder, "one")
            both.write_text("歷史掃描 2330\t1\n歷史掃描 2454\t1\n", encoding="utf-8", newline="\n")
            one.write_text("歷史掃描 2330\t1\n", encoding="utf-8", newline="\n")
            for old, new, same in ((both, one, False), (one, both, False), (both, both, True)):
                with self.subTest(old=old.name, new=new.name), redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(compare_rules.compare(old, new), same)
                    self.assertEqual("\n歷史掃描 2454（" in output.getvalue(), not same)

    def find(self, old, new):
        return list(compare_rules.differences(old, new))

    def test_reports_the_exact_field(self):
        self.assertEqual(self.find({"a": {"b": [1, 2]}}, {"a": {"b": [1, 3]}}), [("a.b[1]", 2, 3)])
        self.assertEqual(self.find({"a": 1}, {"a": 1, "b": 2}), [("b", compare_rules.MISSING, 2)])
        self.assertEqual(self.find({"a": None}, {"a": 0}), [("a", None, 0)])

    def test_long_values_are_shown_from_the_difference(self):
        self.assertEqual(compare_rules.excerpt(8.0, 7.0), "8.0 → 7.0")
        text = compare_rules.excerpt("說明" * 200 + "停損 8%", "說明" * 200 + "停損 7%")
        self.assertIn("停損 8% → ", text)
        self.assertLess(len(text), 100)

    def test_nan_equals_nan(self):
        self.assertEqual(self.find([float("nan")], [float("nan")]), [])

    def test_stock_lists_are_aligned_by_stock(self):
        old = [{"stock_id": sid, "score": 1} for sid in ("1101", "2330", "2454")]
        new = [{"stock_id": "1101", "score": 1}, {"stock_id": "2454", "score": 2}]
        self.assertEqual(self.find({"items": old}, {"items": new}), [
            ("items 第 2 檔起的股票或順序", ["2330", "2454"], ["2454"]), ("items[2454].score", 1, 2)])


if __name__ == "__main__":
    unittest.main()
