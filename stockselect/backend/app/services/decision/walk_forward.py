"""滾動訓練/測試：每折從空帳戶重播，不讓訓練交易跨入測試。"""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json

from ... import rules_version
from ...strategies import execution, portfolio_sim, strategy_policy
from . import research_results

RESULT_PATH = research_results.ROOT / "research" / "walk_forward_v1.json"


def source_fingerprint():
    h = hashlib.sha256(research_results.fingerprint().encode())
    h.update(Path(__file__).read_bytes().replace(b"\r\n", b"\n"))
    h.update(strategy_policy.VERSION.encode())
    return h.hexdigest()


def fingerprint():
    return rules_version.resolve(source_fingerprint())


def folds(calendar, train_days=252, test_days=63, embargo_days=60):
    if train_days < 20 or test_days < 5 or embargo_days < 60:
        raise ValueError("訓練至少20日、測試至少5日、隔離至少60個交易日")
    days = sorted({execution.day(d) for d in calendar})
    result = []
    cursor = train_days + embargo_days
    while cursor + test_days <= len(days):
        result.append({"train_start": days[cursor-embargo_days-train_days],
                       "train_end": days[cursor-embargo_days-1],
                       "embargo_start": days[cursor-embargo_days], "embargo_end": days[cursor-1],
                       "test_start": days[cursor], "test_end": days[cursor+test_days-1]})
        cursor += test_days
    return result


def regimes(markets, calendar):
    # 僅用當日及以前的指數與均線；不以未來漲跌替當天貼標籤。
    result, previous = {}, None
    for d in sorted(calendar):
        m = markets.get(d) or {}
        ma, above = m.get("ma"), m.get("above")
        if ma is None or above is None:
            result[d] = "unknown"
        elif above and previous is not None and ma > previous:
            result[d] = "bull"
        elif above is False and previous is not None and ma < previous:
            result[d] = "bear"
        else:
            result[d] = "range"
        if ma is not None:
            previous = ma
    return result


def summarize(portfolio, capital):
    curve = portfolio["curve"]
    return {**research_results.metrics(curve, capital), "trades": len(portfolio["trades"]),
            "open_positions": portfolio["open_positions"], "skipped": len(portfolio["skipped"]),
            "mean_exposure": sum(p["exposure"] for p in curve)/len(curve) if curve else 0}


def build(calendar, by_date, bars, markets, combos, *, train_days=252, test_days=63,
          embargo_days=60, capital=1_000_000, lot_size=1, min_train_trades=10, max_folds=None):
    calendar = sorted({execution.day(d) for d in calendar})
    all_folds = folds(calendar, train_days, test_days, embargo_days)
    combos = [(m,g) for m,g in combos if strategy_policy.policy(m,g)["can_allocate"]]
    labels = regimes(markets, calendar)
    results, combined, equity = [], [], capital
    for fold in all_folds[:max_folds]:
        train_dates = [d for d in calendar if fold["train_start"] <= d <= fold["train_end"]]
        train_signals = {d: by_date[d] for d in train_dates if d in by_date}
        train_signals.setdefault(train_dates[0], [])
        # 關鍵：訓練交易只能看到train_end以前的K棒；測試不能參與排名。
        train_bars = {sid: [b for b in rows if execution.day(b["trade_date"]) <= fold["train_end"]] for sid,rows in bars.items()}
        scores = []
        for mode,gate in combos:
            p = portfolio_sim.run(train_dates, train_signals, train_bars, markets, mode, gate, capital, lot_size)
            score = summarize(p, capital)
            eligible = score["trades"] >= min_train_trades and score["sharpe"] is not None and score["sharpe"] > 0
            scores.append({"mode":mode,"gate":gate,"eligible":eligible,**score})
        eligible = [s for s in scores if s["eligible"]]
        chosen = max(eligible, key=lambda s:(s["sharpe"],s["total_return"],s["mode"],s["gate"])) if eligible else None
        test_dates = [d for d in calendar if fold["test_start"] <= d <= fold["test_end"]]
        if chosen:
            test_signals = {d:by_date[d] for d in test_dates if d in by_date}
            test_signals.setdefault(test_dates[0], [])
            test_bars = {sid:[b for b in rows if execution.day(b["trade_date"]) <= fold["test_end"]] for sid,rows in bars.items()}
            p = portfolio_sim.run(test_dates,test_signals,test_bars,markets,chosen["mode"],chosen["gate"],equity,lot_size)
            curve = p["curve"]
            if not curve:
                curve = [{"date":d,"equity":equity,"exposure":0} for d in test_dates]
                p["curve"] = curve
            # 每折獨立選擇策略；期末未平倉以收盤估值並扣出場費與滑價，下一折重新配置。
            exit_cost = curve[-1]["equity"] * curve[-1].get("exposure",0) * (0.003+execution.SLIPPAGE)
            curve[-1] = {**curve[-1],"equity":curve[-1]["equity"]-exit_cost}
            stats = summarize(p,equity)
        else:
            curve = [{"date":d,"equity":equity,"exposure":0} for d in test_dates]
            stats = {**research_results.metrics(curve,equity),"trades":0,"open_positions":0,"mean_exposure":0}
        segments = {}
        last = equity
        for point in curve:
            label = labels.get(point["date"],"unknown")
            segments.setdefault(label,[]).append(point["equity"]/last-1)
            last = point["equity"]
        regime_stats = {}
        for label,returns in segments.items():
            total = 1.0
            for value in returns:
                total *= 1+value
            regime_stats[label] = {"days":len(returns),"compounded_return":total-1}
        results.append({**fold,"training":scores,"selected":chosen,"test":stats,"regimes":regime_stats})
        combined.extend(curve)
        equity = curve[-1]["equity"]
    return {"status":"historical_walk_forward" if results else "insufficient_data", "fingerprint":fingerprint(),
            "computed_at":datetime.now(timezone.utc).isoformat(), "capital":capital,
            "message":"歷史滾動驗證；已研究歷史仍非真正未見資料，模型基準自版本凍結後另累積前向紀錄",
            "settings":{"train_days":train_days,"test_days":test_days,"embargo_days":embargo_days,
                        "lot_size":lot_size,"min_train_trades":min_train_trades,"max_folds":max_folds},
            "folds":results,"curve":combined,"portfolio":research_results.metrics(combined,capital),
            "limitations":["目前主檔的存活者偏差與推估公告日仍存在", "每折從空帳戶開始；未平倉期末估值扣出場成本，不延續跨折持股",
                            "行情分段只用當日指數與均線；不使用未來市場報酬", "無合格訓練策略時該折持有現金",
                            "固定門檻，不使用測試績效修改參數；歷史資料曾參與策略設計"]}


def load_report():
    if not RESULT_PATH.exists():
        return {"status":"unvalidated","message":"尚無滾動驗證結果；重工作排週日執行","folds":[]}
    try:
        data=json.loads(RESULT_PATH.read_text(encoding="utf-8"))
        if rules_version.resolve(data.get("fingerprint")) != fingerprint():
            return {"status":"outdated","message":"規則已變更，需重跑滾動驗證","folds":[]}
        return data
    except (OSError,ValueError):
        return {"status":"unavailable","message":"滾動驗證結果無法讀取","folds":[]}
