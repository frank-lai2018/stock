"""比對新舊兩份策略程式：用同一份資料各跑一次，結果完全相同才能登記為同一版規則。

新程式要先 commit。在 backend 目錄執行：
  python compare_rules.py --base <舊版 commit> --quick                       # 最新交易日的選股與決策
  python compare_rules.py --base <舊版 commit> --register --note "搬移檔案"  # 加上歷史回測與滾動驗證，相同就登記

兩份程式都在暫存資料夾執行，資料庫連線唯讀，不會動到正式報告、模擬帳戶與資料庫紀錄。
結束代碼：0＝完全相同、1＝有差異、2＝無法比對。
"""
import argparse
import ast
import hashlib
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from itertools import chain, zip_longest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
BACKEND = "stockselect/backend"
SNAPSHOT = "stockselect/sql/mv_stock_snapshot.sql"
# 執行策略需要的檔案；較舊的 commit 沒有 stock_paths.py。
SOURCES = ("stock_paths.py", SNAPSHOT, f"{BACKEND}/app", f"{BACKEND}/backtest_decision_center.py")
# 登記時一律使用這組期間，和每週滾動驗證、手動研究的預設值相同。
PERIOD = {"start": "2024-07-01", "train_days": 252, "test_days": 63, "max_folds": 0}
MISSING = "（沒有）"


# ───────────────────────── 在暫存資料夾裡執行其中一份程式 ─────────────────────────
def only(wanted, accept):
    """載入 app/ 底下唯一符合的檔案。"""
    found = [path for path in sorted((HERE / "app").rglob("*.py")) if "routers" not in path.parts and accept(path)]
    if len(found) != 1:
        raise SystemExit(f"找不到唯一的 {wanted}：{[str(path) for path in found]}")
    loaded = importlib.import_module(".".join(found[0].relative_to(HERE).with_suffix("").parts))
    if not Path(loaded.__file__).resolve().is_relative_to(HERE):
        raise SystemExit(f"載入了其他資料夾的程式：{loaded.__file__}")
    return loaded


def module(name):
    """依檔名找模組，策略檔案搬進 app/ 的子資料夾後，同一份工具仍能執行新舊兩邊。"""
    return only(f"{name}.py", lambda path: path.stem == name)


def function(name):
    """依名稱找函式，拆檔後函式換到別的檔案也找得到。"""
    def defines(path):
        source = path.read_text(encoding="utf-8")
        return f"def {name}(" in source and any(
            isinstance(node, ast.FunctionDef) and node.name == name for node in ast.parse(source).body)
    return getattr(only(f"函式 {name}", defines), name)


def daily_results():
    """和 capture_daily_decisions.py 每晚的計算相同，只是不保存，也不檢查行情是否過期（過期就不配置部位，會比不到）。"""
    center, policy = module("decision_center"), module("strategy_policy")
    entry_conditions, lin_bojin = module("entry_conditions"), module("lin_bojin")
    scan = function("scan_market")(min_amt=20_000_000, include_lin_bojin=True)
    yield "當日選股", {**scan, "items": [item["stock_id"] for item in scan["items"]]}
    for item in scan["items"]:
        yield f"當日選股 {item['stock_id']}", item
    market = function("market_regime")(scan["as_of"])
    yield "大盤狀態", market
    accounts = {"模型": (policy.empty_holdings(), policy.model_settings()), "個人": (function("current_holdings")(), {})}
    calibration_rows = function("calibration_rows")
    for mode in center.MODES:
        calibration = calibration_rows(mode, as_of=scan["as_of"])
        yield f"分數校準 {mode}", calibration
        for gate in center.GATES if mode != "classic" else [center.DEFAULT_GATE]:
            for account, (holdings, settings) in accounts.items():
                response = center.build_decision_response(scan, calibration, holdings, limit=500, mode=mode,
                                                          market=market, gate=gate, enforce_policy=True, **settings)
                entry_conditions.attach(response)
                lin_bojin.attach(response, scan)
                yield f"每日決策 {mode}/{gate}/{account}", response


def history_results(task):
    """和 backtest_decision_center.py --walk-forward 的計算相同，只是不寫報告。"""
    backtest = importlib.import_module("backtest_decision_center")
    research, walk_forward = module("research_results"), module("walk_forward")
    data = backtest.load_all(date.fromisoformat(task["start"]))
    scanned = backtest.scan_candidates(data, task["workers"])
    # 多程序合併的順序每次不同，會影響同分時的取捨；先按股票代號排序，兩邊才能比較。
    by_date = {day: sorted(scanned[day], key=lambda item: item["stock_id"]) for day in sorted(scanned)}
    for day, items in by_date.items():
        for item in items:
            yield f"歷史掃描 {day} {item['stock_id']}", item
    combos = backtest.variants()
    days = [day for day in data["dates"] if min(by_date) <= day <= max(by_date)]
    yield "滾動驗證", walk_forward.build(
        days, by_date, backtest.price_bars(data["px"]), data["market"], combos,
        train_days=task["train_days"], test_days=task["test_days"], max_folds=task["max_folds"] or None)
    picks = backtest.evaluate(data, by_date, combos)
    for row in picks.to_dict("records"):
        yield f"歷史成交 {row['variant']} {row['date']} {row['stock_id']}", row
    yield "歷史回測", research.build_report(data, by_date, combos, picks, 1_000_000, 1)
    # 模擬帳戶用預設策略、整張交易。
    center = module("decision_center")
    yield "整張回測", research.build_report(data, by_date, [(center.DEFAULT_MODE, center.DEFAULT_GATE)], picks, 1_000_000, 1000)


def probe(task):
    """把每個結果寫成一行「項目、JSON」，並記下程式指紋和讀過的資料表。"""
    research, db, tables = module("research_results"), module("db"), set()
    info = {"rules": getattr(research, "source_fingerprint", research.fingerprint)()}
    if task["version"]:
        # 兩邊都用舊版代號讀取分數校準，否則還沒登記的新程式查不到紀錄，會出現假的差異。
        research.fingerprint = lambda: task["version"]
        walk_forward, query = module("walk_forward"), db.query
        info["walk_forward"] = getattr(walk_forward, "source_fingerprint", walk_forward.fingerprint)()

        def recorded(sql, *params, **options):
            tables.update(re.findall(r"\w+", sql))
            return query(sql, *params, **options)
        db.query = recorded
        stages = [daily_results()] + ([] if task["quick"] else [history_results(task)])
        with open(task["output"], "w", encoding="utf-8", newline="\n") as output:
            for label, value in chain(*stages):
                if label in ("滾動驗證", "歷史回測", "整張回測"):  # 報告裡每次執行必然不同的欄位
                    value = {key: value[key] for key in value if key not in ("computed_at", "fingerprint")}
                output.write(f"{label}\t{json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)}\n")
    Path(task["output"] + ".info").write_text(json.dumps({**info, "tables": sorted(tables)}), encoding="utf-8")


# ───────────────────────── 取出兩份程式、執行並比較 ─────────────────────────
class Stop(Exception):
    """無法完成比對或登記；和「結果有差異」是不同的狀況。"""


def git(*arguments):
    done = subprocess.run(["git", "-c", "core.quotepath=false", *arguments], cwd=REPO, capture_output=True,
                          text=True, encoding="utf-8")
    if done.returncode:
        raise Stop(f"git {arguments[0]} 失敗：{done.stderr.strip()}")
    return done.stdout.rstrip()


def extract(commit, folder):
    """取出該 commit 的策略程式，並放入目前這份工具。"""
    folder.mkdir()
    sources = git("ls-tree", "--name-only", commit, "--", *SOURCES).splitlines()
    archive = folder / "code.zip"
    git("-c", "core.autocrlf=false", "archive", "--format=zip", f"--output={archive}", commit, "--", *sources)
    with zipfile.ZipFile(archive) as code:
        code.extractall(folder)
    shutil.copy(__file__, folder / BACKEND / "compare_rules.py")


def kill(process):
    """連同它的多程序掃描一起結束，否則暫存資料夾被佔用，無法清除。"""
    if process.poll() is None and os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    process.kill()


def run(sides, args, version=""):
    """同時執行各份程式並顯示進度，依序回傳指紋與讀過的資料表；有一份失敗就全部停止。"""
    from app import config
    env = {**os.environ, "DATABASE_URL": config.DATABASE_URL, "PYTHONHASHSEED": "0",
           "PGOPTIONS": "-c default_transaction_read_only=on"}
    env.pop("PYTHONPATH", None)
    options = {"version": version, **{key: getattr(args, key) for key in ("quick", "workers", *PERIOD)}}
    processes = {}
    for side, folder in sides.items():
        task = json.dumps({"output": str(folder / "results.tsv"), **options})
        processes[side] = subprocess.Popen(
            [sys.executable, "-X", "utf8", "-u", "compare_rules.py", "--probe", task], cwd=folder / BACKEND, env=env,
            text=True, encoding="utf-8", errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))      # 長時間執行，不搶前景程式的 CPU

    def follow(side):
        with processes[side] as process:
            for line in process.stdout:
                print(f"[{side}] {line}", end="", flush=True)
        if process.returncode:
            for other in processes.values():
                kill(other)
        return process.returncode

    with ThreadPoolExecutor(len(sides)) as pool:
        if any(list(pool.map(follow, sides))):
            raise Stop("程式執行失敗，原因見上方訊息")
    return [json.loads((folder / "results.tsv.info").read_text(encoding="utf-8")) for folder in sides.values()]


def write_counts():
    """各資料表至今的寫入次數；執行前後不同，代表期間有資料更新。"""
    from app import db
    return {row["relname"]: row["writes"] for row in db.query(
        "SELECT relname, n_tup_ins + n_tup_upd + n_tup_del AS writes FROM pg_stat_user_tables WHERE schemaname='public'")}


def differences(old, new, path=""):
    """逐欄列出（位置、舊值、新值）。"""
    if isinstance(old, dict) and isinstance(new, dict):
        for key in sorted(old.keys() | new.keys()):
            yield from differences(old.get(key, MISSING), new.get(key, MISSING), f"{path}.{key}".strip("."))
    elif isinstance(old, list) and isinstance(new, list):
        stocks = [[row.get("stock_id") if isinstance(row, dict) else None for row in rows] for rows in (old, new)]
        if all(None not in ids and len(set(ids)) == len(ids) for ids in stocks):
            # 股票清單按代號對齊，少一檔時才不會從那一檔開始全部錯開。
            at = next((n for n, pair in enumerate(zip_longest(*stocks)) if pair[0] != pair[1]), None)
            if at is not None:
                yield f"{path} 第 {at + 1} 檔起的股票或順序", *(ids[at:at + 5] for ids in stocks)
            old, new = (dict(zip(ids, rows)) for ids, rows in zip(stocks, (old, new)))
            keys = [key for key in old if key in new]
        else:
            keys = range(max(len(old), len(new)))
            old, new = ({index: row for index, row in enumerate(rows)} for rows in (old, new))
        for key in keys:
            yield from differences(old.get(key, MISSING), new.get(key, MISSING), f"{path}[{key}]")
    elif old != new and not (old != old and new != new):           # NaN 不等於自己
        yield path, old, new


def excerpt(old, new, width=150):
    """新舊值並列；內容過長時，從開始不同的地方附近顯示。"""
    old, new = str(old), str(new)
    start = max(0, len(os.path.commonprefix([old, new])) - 20) if max(len(old), len(new)) > width else 0
    return " → ".join("…" * bool(start) + text[start:start + width] for text in (old, new))


def index(path):
    """{項目: (位置, 摘要)}。結果檔可達數百 MB，只有不同的項目才重新讀取內容。"""
    rows, position = {}, 0
    with open(path, "rb") as file:
        for line in file:
            label, value = line.split(b"\t", 1)
            if (label := label.decode("utf-8")) in rows:
                raise Stop(f"結果有重複的項目，無法逐項比較：{label}")
            rows[label] = position, hashlib.sha256(value).digest()
            position += len(line)
    return rows


def compare(old_path, new_path, shown=10):
    """印出比較結果，回傳是否完全相同。"""
    old, new = index(old_path), index(new_path)
    different = [label for label in {**old, **new} if old.get(label, (0, 0))[1] != new.get(label, (0, 0))[1]]
    totals, changed = (Counter(label.split(" ")[0] for label in labels) for labels in ({**old, **new}, different))
    print("\n" + "\n".join(f"{kind}：比較 {count:,} 項，{f'{changed[kind]:,} 項不同' if changed[kind] else '完全相同'}"
                           for kind, count in totals.items()))
    with open(old_path, "rb") as old_file, open(new_path, "rb") as new_file:
        for label in different[:shown]:
            values = []
            for file, rows in ((old_file, old), (new_file, new)):
                if label in rows:
                    file.seek(rows[label][0])
                values.append(json.loads(file.readline().split(b"\t", 1)[1]) if label in rows else MISSING)
            fields = list(differences(*values))
            print(f"\n{label}（{len(fields)} 處不同）")
            for path, before, after in fields[:5]:
                print(f"  {path or '整項'}：{excerpt(before, after)}")
    if len(different) > shown:
        print(f"\n另有 {len(different) - shown:,} 項不同，未列出")
    return not different


def register(entries, note, base):
    """把新程式登記為舊程式的版本；已登記為其他版本時停止，不覆寫。"""
    from app import rules_version
    table = rules_version.load()
    entries = {fingerprint: version for fingerprint, version in entries.items() if rules_version.resolve(fingerprint) != version}
    if not entries:
        print("新程式已經屬於這個版本，不需要登記。")
        return
    for fingerprint, version in entries.items():
        if fingerprint in table:
            raise Stop(f"{fingerprint} 已登記為其他版本：{table[fingerprint]['version']}")
        table[fingerprint] = {"version": version, "note": note,
                              "verified": {"base": base, "date": date.today().isoformat()}}
        print(f"已登記：{fingerprint} → {version}")
    temp = rules_version.PATH.with_suffix(".tmp")
    temp.write_text(json.dumps(rules_version.validate(table), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(rules_version.PATH)


def check(args):
    from app import rules_version
    base, head = (git("rev-parse", "--verify", f"{name}^{{commit}}") for name in (args.base, args.head))
    pending = git("status", "--porcelain", "--", *SOURCES, f":(exclude){BACKEND}/app/rules_versions.json")
    if head == git("rev-parse", "HEAD") and pending:
        raise Stop(f"以下程式還沒 commit，不會列入比對，請先 commit：\n{pending}")
    if git("diff", "--name-only", base, head, "--", SNAPSHOT):
        raise Stop(f"{SNAPSHOT} 有變動。兩邊讀的是資料庫裡同一份快照，比對看不出這項差異，不能用結果相同來登記")
    with tempfile.TemporaryDirectory(prefix="compare_rules_") as temp:
        old, new = Path(temp, "old"), Path(temp, "new")
        extract(base, old)
        extract(head, new)
        version = rules_version.resolve(run({"舊版": old}, args)[0]["rules"])
        print(f"舊版 {base[:8]}（規則版本 {version[:8]}），新版 {head[:8]}", flush=True)
        before = write_counts()
        results = run({"舊版": old, "新版": new}, args, version)
        after = write_counts()
        used = before.keys() & {table for result in results for table in result["tables"]}
        updated = sorted(table for table in used if before[table] != after.get(table))
        if updated:
            raise Stop(f"執行期間有資料更新（{'、'.join(updated)}），這次比對無效，請重跑")
        if not compare(old / "results.tsv", new / "results.tsv"):
            print("\n結果不同，不能登記為同一版。")
            return 1
    print(f"\n{'快速' if args.quick else '完整'}比對通過：結果完全相同。")
    if args.register:
        register({results[1]["rules"]: version,
                  results[1]["walk_forward"]: rules_version.resolve(results[0]["walk_forward"])}, args.note, base)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="比對新舊兩份策略程式，結果完全相同才能登記為同一版規則")
    parser.add_argument("--base", required=True, help="舊版 commit，通常是正式環境目前的 commit")
    parser.add_argument("--head", default="HEAD", help="新版 commit（預設 HEAD）")
    parser.add_argument("--quick", action="store_true", help="只比較最新交易日，不能用來登記")
    parser.add_argument("--register", action="store_true", help="完全相同時寫入 app/rules_versions.json")
    parser.add_argument("--note", default="", help="登記說明：這次整理了什麼")
    parser.add_argument("--workers", type=int, default=2,
                        help="每份程式的掃描程序數（預設 2）；兩份同時執行，調高前先確認整機 CPU 不會超過 80%%")
    for name, value in PERIOD.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=type(value), default=value, help="縮短期間只供檢查工具，不能登記")
    args = parser.parse_args(argv)
    if args.register and (args.quick or any(getattr(args, name) != value for name, value in PERIOD.items())):
        parser.error("快速比對或縮短期間不能登記，請用預設期間做完整比對")
    if args.register and not args.note.strip():
        parser.error("--register 需要用 --note 說明這次整理了什麼")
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
    raise SystemExit(probe(json.loads(sys.argv[2])) if sys.argv[1:2] == ["--probe"] else main())
