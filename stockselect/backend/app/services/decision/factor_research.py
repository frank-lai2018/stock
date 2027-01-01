"""在相同候選、日期及資金規則下衡量單一因子的增量。"""
from datetime import datetime, time
import hashlib
import json
from zoneinfo import ZoneInfo

from ... import rules_version
from ...strategies import portfolio_sim
from . import research_results


PATH = research_results.ROOT / "research" / "factor_increment_v1.json"
TAIPEI = ZoneInfo("Asia/Taipei")
HORIZON = 20
CAPITAL = 1_000_000
LOT_SIZE = 1000
MIN_SIGNAL_DAYS = 20
MIN_CONTROL_TRADES = 20
FACTORS = {
    "revenue": ("營收品質", "沿用營收品質門檻，營收僅在推估可得日後使用"),
    "holders": ("集保集中", "只用當時已取得的連續五期，千張持股比例增加且四百張以上未下降"),
    "etf": ("主動 ETF 共識", "前一交易日持股已取得，至少兩家投信主動淨買且合計淨買為正"),
    "trust_cost": ("投信波段成本支撐", "以 PostgreSQL 官方三大法人＋日均價 FIFO 計算，收盤站上投信成本且近 5 日成本上行"),
    "foreign_cost": ("外資波段成本支撐", "以 PostgreSQL 官方三大法人＋日均價 FIFO 計算，收盤站上外資波段成本"),
    "avwap": ("突破日錨定 VWAP", "以因果帶量創 60 日高首日為錨點，收盤站上突破日錨定 VWAP"),
}


def cutoff(day):
    return datetime.combine(day, time(20), tzinfo=TAIPEI)


def fingerprint():
    digest = hashlib.sha256(research_results.fingerprint().encode())
    for path in ("app/services/decision/factor_research.py", "app/services/growth_quality.py",
                 "app/services/holder_data.py", "app/services/wave_cost.py", "app/repositories/growth.py",
                 "app/repositories/chips.py", "app/repositories/wave_cost.py",
                 "backtest_growth_quality.py", "backtest_factors.py"):
        digest.update(path.encode())
        digest.update((research_results.ROOT / path).read_bytes().replace(b"\r\n", b"\n"))
    return rules_version.resolve(digest.hexdigest())


def load_report():
    try:
        report = json.loads(PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"status": "unvalidated", "message": "尚無因子增量研究"}
    except (OSError, ValueError):
        return {"status": "unavailable", "message": "因子增量研究報告無法讀取"}
    if rules_version.resolve(report.get("fingerprint")) != fingerprint():
        return {"status": "outdated", "message": "規則版本已更新，請重跑因子增量研究"}
    return report


def compare(calendar, signals, flags, bars, markets):
    """flags 逐日逐檔記錄有資料時的通過與否。缺鍵代表資料未知。"""
    known = {d: [item for item in items if item["stock_id"] in flags.get(d, {})]
             for d, items in signals.items()}
    known = {d: items for d, items in known.items() if items}
    passed = {d: [item for item in items if flags[d][item["stock_id"]]] for d, items in known.items()}
    result = {"status": "insufficient_days", "signal_days": len(known),
              "available": sum(map(len, known.values())), "passed": sum(map(len, passed.values())),
              "candidates": sum(map(len, signals.values()))}
    if known:
        result.update(signal_start=min(known), signal_end=max(known))
    if len(known) < MIN_SIGNAL_DAYS:
        return result

    # 所有組別使用相同的訊號日，並在最後一個訊號日後留足相同結算時間。
    start = calendar.index(min(known))
    end = calendar.index(max(known)) + HORIZON + 1
    dates = calendar[start:end]
    if len(dates) < end - start:
        return {**result, "status": "insufficient_followup"}

    def simulate(items):
        sim = portfolio_sim.run(dates, items, bars, markets, "momentum", "trend_template",
                                capital=CAPITAL, lot_size=LOT_SIZE)
        curve, trades = sim["curve"], sim["trades"]
        return {**research_results.metrics(curve, CAPITAL), "trades": len(trades),
                "skipped": len(sim["skipped"]), "open_positions": sim["open_positions"],
                "mean_exposure": sum(row["exposure"] for row in curve) / len(curve),
                "turnover": 2 * sum(row["notional"] for row in trades) / CAPITAL}

    control = simulate(known)
    if control["trades"] < MIN_CONTROL_TRADES:
        return {**result, "status": "insufficient_trades", "control_trades": control["trades"]}
    treatment = simulate(passed)
    return {**result, "status": "historical", "data_end": dates[-1],
            "full_rs": simulate({d: signals[d] for d in known}), "matched_rs": control,
            "factor_rs": treatment, "return_delta": treatment["total_return"] - control["total_return"]}
