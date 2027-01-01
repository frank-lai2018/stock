"""帶程式版本的離線研究結果；規則變更後前端不沿用舊績效文字。"""
import ast
import hashlib
import json
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from ... import db, rules_version
from ...paths import BACKEND_DIR
from ...strategies import decision_center, portfolio_sim

ROOT = BACKEND_DIR
RESULT_PATH = ROOT / "research" / "decision_backtest_v3.json"
# 版本涵蓋進入點及其遞迴 import 的本地模組（含函式內 import），新增相依檔案時自動納入。
ENTRY_POINTS = ("backtest_decision_center.py", "app/strategies/decision_center.py",
                "app/services/decision/research_results.py")
# 連線、設定、資料夾位置、背景工作與版本查表不影響規則或績效；滾動驗證另有自己的版本。
EXCLUDED = frozenset({"app/config.py", "app/db.py", "app/paths.py", "app/rules_version.py",
                      "app/services/decision/holding_risk.py", "app/services/decision/research_jobs.py",
                      "app/services/decision/walk_forward.py"})


@lru_cache(maxsize=256)
def _imports(rel, source):
    """單一檔案 import 的本地模組候選路徑；以內容當快取鍵，檔案改了才重新解析。"""
    package = rel.split("/")[:-1]
    names = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = ((package[:len(package) - node.level + 1] if node.level else [])
                    + (node.module.split(".") if node.module else []))
            names += [".".join(base)] + [".".join(base + [alias.name]) for alias in node.names]
    return tuple(name.replace(".", "/") + ".py" for name in names if name)


def sources():
    """{相對路徑: 內容}：進入點加上遞迴 import 到、且不在排除清單的本地 .py。"""
    found, stack = {}, list(ENTRY_POINTS)
    while stack:
        rel = stack.pop()
        if rel in found or rel in EXCLUDED:
            continue
        found[rel] = (ROOT / rel).read_bytes()
        stack += [path for path in _imports(rel, found[rel]) if (ROOT / path).is_file()]
    return dict(sorted(found.items()))


def source_fingerprint():
    """目前程式內容的指紋；搬檔案或改註解也會改變。"""
    digest = hashlib.sha256()
    snapshot_sql = ROOT.parent / "sql" / "mv_stock_snapshot.sql"
    for name, source in [*sources().items(), (snapshot_sql.name, snapshot_sql.read_bytes())]:
        digest.update(name.encode())
        digest.update(source.replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def fingerprint():
    """規則版本代號，寫入資料庫與報告；程式登記為同一版時維持不變。"""
    return rules_version.resolve(source_fingerprint())


def report_path(lot_size=1):
    return RESULT_PATH.with_name("decision_backtest_board_lot.json") if lot_size == 1000 else RESULT_PATH


def load_report(lot_size=1):
    path = report_path(lot_size)
    if not path.exists():
        return {"status": "unvalidated", "message": "此交易單位尚無同版本研究", "variants": []}
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"status": "unavailable", "message": "研究結果檔無法讀取", "variants": []}
    if rules_version.resolve(result.get("fingerprint")) != fingerprint():
        return {"status": "outdated", "message": "規則已改變，需重跑同版本回測", "variants": []}
    return result


def validation_for(settings, scan_params, *, custom_universe=False):
    """只為同策略、同篩選與同交易單位的歷史組合顯示對應期間。"""
    default_scan = {"min_amt": 20_000_000, "recent": 3, "lookback": 5, "expiry": 5,
                    "eps_min": None, "revenue_yoy_min": None, "gross_margin_chg_min": None}
    default_risk = {"risk_per_trade_pct": 0.75, "max_new_positions": 3, "max_industry_positions": 2,
                    "max_position_pct": 25, "max_total_positions": 10, "max_total_risk_pct": 4,
                    "ranking": "rs"}
    if (custom_universe or any(scan_params.get(key) != value for key, value in default_scan.items())
            or any(settings.get(key) != value for key, value in default_risk.items())):
        return {"status": "different_settings", "message": "目前篩選或風險設定尚無同參數研究。"}

    report = load_report(settings["lot_size"])
    if report.get("status") == "in_sample" and report.get("capital") == settings["capital"] == settings["available_capital"]:
        for variant in report.get("variants", []):
            if (variant.get("model_version") == settings["model_version"] and variant.get("gate") == settings["gate"]
                    and variant.get("portfolio", {}).get("lot_size") == settings["lot_size"]):
                start, end = report["signal_start"], report["signal_end"]
                return {"status": "in_sample", "signal_start": start, "signal_end": end,
                        "message": f"同參數歷史研究涵蓋 {start} 至 {end}，回測帳戶從空倉起算。"}
    return {"status": "unvalidated", "message": "目前版本與交易單位尚無同參數歷史研究。"}


def metrics(curve, initial):
    import numpy as np
    equity = np.asarray([r["equity"] for r in curve], dtype=float)
    if not len(equity):
        return {"total_return": None, "max_drawdown": None, "cagr": None, "sharpe": None}
    returns = np.diff(np.r_[initial, equity]) / np.r_[initial, equity][:-1]
    sd = returns.std(ddof=1) if len(returns) > 1 else 0
    peak = np.maximum.accumulate(np.r_[initial, equity])[1:]
    return {"total_return": float(equity[-1] / initial - 1),
            "max_drawdown": float((equity / peak - 1).min()),
            "cagr": float((equity[-1] / initial) ** (252 / len(equity)) - 1),
            "sharpe": float(returns.mean() / sd * np.sqrt(252)) if sd else None}


def build_report(D, by_date, combos, picks, capital, lot_size):
    import backtest_decision_center as backtest
    bars = backtest.price_bars(D["px"])
    variants = []
    split = sorted(by_date)[len(by_date) // 2]
    from .research_jobs import report_progress
    for number, (mode, gate) in enumerate(combos, 1):
        name = backtest.variant_name(mode, gate)
        report_progress("portfolio", f"連續資金組合 {number}/{len(combos)}：{name}", number - 1, len(combos))
        portfolio = portfolio_sim.run(D["dates"], by_date, bars, D["market"], mode,
                                      gate or decision_center.DEFAULT_GATE, capital=capital, lot_size=lot_size)
        curve, trades = portfolio["curve"], portfolio["trades"]
        group = picks[picks["variant"] == name] if len(picks) else picks
        executed = group[group["ret"].notna()] if len(group) else group
        completed = len(executed)
        event = {"selected": len(group), "executed": completed,
                 "skipped": int((group["outcome"] == "skipped").sum()) if len(group) else 0,
                 "mean_net_return": float(executed["ret"].mean()) if completed else None,
                 "win_rate": float((executed["ret"] > 0).mean()) if completed else None,
                 "top10_60d_rate": float(executed["top10_60d"].mean()) if completed else None,
                 "up30_60d_rate": float(executed["up30_60d"].mean()) if completed else None}
        outcome = metrics(curve, capital)
        outcome.update(trades=len(trades), skipped=len(portfolio["skipped"]), open_positions=portfolio["open_positions"],
                       mean_exposure=sum(r["exposure"] for r in curve) / len(curve) if curve else 0,
                       turnover=sum(t["notional"] for t in trades) * 2 / capital,
                       lot_size=lot_size, accounting=portfolio["accounting"])
        first = [r for r in curve if r["date"] <= split]
        second = [r for r in curve if r["date"] > split]
        periods = [{"name": "前段", "end": split, **metrics(first, capital)},
                   {"name": "後段", "start_after": split,
                    **metrics(second, first[-1]["equity"] if first else capital)}]
        variants.append({"mode": mode, "gate": gate, "name": name, "model_version": decision_center.MODES[mode],
                         "event": event, "portfolio": outcome, "curve": curve, "periods": periods})
        print(f"組合 {name}：交易 {len(trades)}、總報酬 {outcome['total_return']:.2%}、"
              f"最大回撤 {outcome['max_drawdown']:.2%}、平均曝險 {outcome['mean_exposure']:.1%}", flush=True)
        report_progress("portfolio", f"已完成 {number}/{len(combos)} 個策略組合", number, len(combos))
    benchmark_rows = db.query(
        "SELECT trade_date,adj_open AS open,adj_close AS close FROM price_daily "
        "WHERE stock_id='0050' AND trade_date>=%(start)s ORDER BY trade_date", {"start": min(by_date)})
    benchmark = []
    if benchmark_rows:
        # 0050 與策略同在第一個訊號日之後進場；買賣費用及 ETF 稅與股票不同。
        entry_day = next(d for d in D["dates"] if d > min(by_date))
        rows = [r for r in benchmark_rows if r["trade_date"] >= entry_day]
        if rows and rows[0]["trade_date"] == entry_day:
            entry = float(rows[0]["open"]) * 1.001
            benchmark = [{"date": r["trade_date"], "equity": capital *
                          (float(r["close"]) * 0.999 / entry - 0.00385)} for r in rows]
    signal_end = max(by_date)
    population = D["forward60"].where(D["feats"]["scan"]).loc[sorted(by_date)]
    valid = int(population.notna().sum().sum())
    return {"status": "in_sample", "message": "同版本歷史研究；尚未證明樣本外有效",
            "fingerprint": fingerprint(), "computed_at": datetime.now(timezone.utc).isoformat(),
            "signal_start": min(by_date), "signal_end": signal_end, "data_end": max(D["dates"]),
            "capital": capital, "opportunity": {"top10_60d_rate": 0.1,
                "up30_60d_rate": float((population >= .3).sum().sum() / valid) if valid else None},
            "benchmark": {"name": "0050（還原價、扣 ETF 成本與滑價）",
                                               **metrics(benchmark, capital), "curve": benchmark},
            "variants": variants, "validation": {"status": "in_sample", "forward_split_date": split,
            "limitations": ["目前主檔存在存活者偏差", "財報公告日為近似值、未保存歷史修訂版本",
                            "產業分類使用目前主檔", "日 K 無法精確重建漲跌停委託佇列",
                            "股利採還原價再投資口徑，非券商現金股利帳",
                            "這段歷史已參與規則設計，分段報告不能當作真正樣本外證據"]}}


def save_report(result, path):
    target = Path(path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(target.suffix + ".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, default=str, allow_nan=False, indent=2), encoding="utf-8")
    temp.replace(target)
    print(f"研究結果 → {target}", flush=True)
