"""每日決策流程：大盤狀態、全市場掃描、記錄訊號、結算，以及目前持股。

選股條件和部位計算在 strategies/decision_center.py，SQL 在 repositories/decision_rules.py，三個檔案都列入規則版本。
今日決策頁的流程在 decision_page.py，決策歷史在 decision_history.py，都不列入。
"""
from __future__ import annotations

import json
from datetime import timedelta

from ...repositories import decision_rules as repository
from ...strategies import consolidation, decision_center as dc, execution, ledger, lin_bojin, weekly_breakout
from ...strategies.decision_center import _f, _iso
from . import decision_calibration, holding_risk


def market_regime(as_of=None):
    """加權指數與 60 日均線的相對位置；動能模式只在指數站上 60 日線時開新倉。

    資料不足或未更新到 as_of 時 above=None，阻擋新倉。
    """
    rows = repository.index_closes(dc.MARKET_INDEX, dc.MARKET_MA_DAYS, as_of)
    base = {"index": dc.MARKET_INDEX, "name": "加權指數", "ma_days": dc.MARKET_MA_DAYS}
    if not rows:
        return {**base, "date": None, "close": None, "ma": None, "above": None, "gap_pct": None}
    close = float(rows[0]["close"])
    if as_of and _iso(rows[0]["trade_date"]) != _iso(as_of):
        return {**base, "date": _iso(rows[0]["trade_date"]), "close": round(close, 2),
                "ma": None, "above": None, "gap_pct": None, "reason": "大盤資料未更新到選股日"}
    if len(rows) < dc.MARKET_MA_DAYS:
        return {**base, "date": _iso(rows[0]["trade_date"]), "close": round(close, 2),
                "ma": None, "above": None, "gap_pct": None}
    ma = sum(float(r["close"]) for r in rows) / len(rows)
    return {**base, "date": _iso(rows[0]["trade_date"]), "close": round(close, 2), "ma": round(ma, 2),
            "above": close > ma, "gap_pct": round((close / ma - 1) * 100, 2)}


def scan_market(min_amt=20_000_000, recent=3, lookback=5, expiry=5,
                eps_min=None, revenue_yoy_min=None, gross_margin_chg_min=None, include_lin_bojin=False):
    """一次取 320 根 K 棒：型態突破、裸 K、整理突破、支撐轉強、W 底測右底用最後 150 根，週線突破用全部。"""
    latest = repository.latest_price_date()
    rows = repository.snapshots(min_amt, eps_min, revenue_yoy_min, gross_margin_chg_min)
    snapshots = {r["stock_id"]: dict(r) for r in rows}
    if not snapshots:
        return {"as_of": _iso(latest), "items": [], "scanned": 0,
                "data_health": {"healthy": bool(latest), "stale_prices": 0}}
    bars_rows = repository.scan_bars(list(snapshots), weekly_breakout.history_start(latest), weekly_breakout.BARS_NEEDED)
    grouped = {}
    for row in bars_rows:
        grouped.setdefault(row["stock_id"], []).append(row)
    market_calendar = sorted({row["trade_date"] for row in bars_rows})
    backtests = repository.pattern_backtests()
    out = []
    stale = 0
    for sid, history in grouped.items():
        bars = history[-150:]
        if len(bars) < 30:
            continue
        if bars[-1]["trade_date"] != latest:
            stale += 1
            continue
        snap = snapshots[sid]
        snap.update(raw_close=bars[-1]["raw_close"], price_date=bars[-1]["trade_date"],
                    price_factor=float(bars[-1]["close"]) / float(bars[-1]["raw_close"]))
        strategies = []
        breakout = dc._breakout_strategy(snap, bars, max(1, min(int(recent), 25)), backtests)
        if breakout:
            strategies.append(breakout)
        pa = dc._price_action_strategy(bars, max(1, min(int(lookback), 10)),
                                       max(1, min(int(expiry), 10)))
        if pa:
            strategies.append(pa)
        setup = consolidation.analyze(bars)
        if setup:
            strategies.append(setup)
        weekly = dc._weekly_strategy(history, latest)
        if weekly:
            strategies.append(weekly)
        strategies += dc._buy_stop_strategies(bars)
        if include_lin_bojin:
            setup = lin_bojin.analyze(history, snap.get("rs_rating"), market_calendar=market_calendar)
            if setup:
                strategies.append(setup)
        if strategies:
            out.append(dc._candidate(snap, strategies, bars[-1].get("close")))
    out.sort(key=lambda x: (x["state"] == "ready", x["consensus_count"],
                            x["decision_score"], x.get("amt20") or 0), reverse=True)
    as_of = next((r.get("as_of_date") for r in rows if r.get("as_of_date")), None)
    healthy = latest is not None and as_of == latest
    return {"as_of": _iso(latest), "items": out, "scanned": len(snapshots),
            "data_health": {"healthy": healthy, "snapshot_date": _iso(as_of), "stale_prices": stale,
                            "reason": None if healthy else "選股快照尚未更新到最新行情"}}


def settle_pending(as_of=None, force=False):
    """新版共用隔日成交模型；舊版紀錄保留原結果，不混入新版校準。"""
    repository.ensure_tables()
    cutoff = execution.day(as_of) if as_of else repository.latest_price_date()
    if cutoff is None:
        return 0
    pending = repository.pending_signals(list(dc.MODES.values()), cutoff, force)
    if not pending:
        return 0
    since = min(r["observed_date"] for r in pending) - timedelta(days=250)
    ids = sorted({r["stock_id"] for r in pending})
    bars = repository.settlement_bars(ids, since, cutoff)
    calendar = repository.price_days(since, cutoff)
    by = {}
    for bar in bars:
        by.setdefault(bar["stock_id"], []).append(bar)
    updates, settled = [], 0
    for row in pending:
        spec = row.get("execution_spec")
        if isinstance(spec, str):
            spec = json.loads(spec)
        if not spec:
            continue
        result = execution.simulate(by.get(row["stock_id"], []), spec, calendar, cutoff)
        settled += result["status"] != "pending"
        updates.append((result["status"], result["exit_date"], result["outcome_r"], result["days"],
                        json.dumps(result, ensure_ascii=False, default=_iso),
                        row["strategy"], row["stock_id"], row["observed_date"], row["model_version"], cutoff))
    if updates:
        updates.sort(key=lambda row: (row[5], row[6], row[7], row[8]))
        repository.save_outcomes(updates)
    return settled


def record_candidates(scan, response=None, mode=dc.DEFAULT_MODE, gate=dc.DEFAULT_GATE, *, calibration_fingerprint=None):
    """保存今天已觸發的觀察與決策快照；同日重整不覆寫第一份快照。

    scan 保留全市場候選，用於策略校準；response 是套用資金、持股與產業限制後
    的畫面結果，用於保存「當時為何入選／未入選」及建議部位。舊呼叫端只傳
    scan 仍可正常累積訊號，只是沒有完整的畫面快照。
    動能類模式以實際隔日成交價下 8% 停損；trend_hold 最長 60 日，其餘 20 日。
    trend_template 寫主要欄位與快照；實驗策略（整理突破、週線突破）另保存追價限制與成交結果。
    其他條件只把入選、理由、部位寫進 gate_selection[gate]，同一筆紀錄先寫先贏。
    """
    repository.ensure_tables()
    observed = scan.get("as_of")
    if not observed:
        return 0
    mode = dc.normalize_mode(mode)
    gate = dc.normalize_gate(gate)
    version = dc.MODES[mode]
    primary = mode == "classic" or gate == dc.PRIMARY_GATE
    rendered = {item["stock_id"]: item for item in (response or {}).get("items", [])}
    values = []
    for item in scan.get("items", []):
        current = _f(item.get("raw_close"), _f(item.get("close")))
        shown = rendered.get(item["stock_id"], item)
        plan = shown.get("position_plan") or {}
        selection = (shown.get("selected"), shown.get("selection_reason"),
                     plan.get("suggested_shares"), plan.get("position_value"))
        snapshot = gate_selection = None
        if primary:
            snapshot = json.dumps(shown, ensure_ascii=False, default=_iso)
        else:
            # 超出畫面 limit 的候選沒有入選結果；不寫，留給之後完整的一次（每晚 limit=500）補上。
            if item["stock_id"] in rendered:
                gate_detail = dict(zip(("selected", "reason", "shares", "value"), selection))
                gate_detail.update(decision_score=shown.get("decision_score"),
                                   candidate_state=shown.get("state"), consensus_count=shown.get("consensus_count"),
                                   lead_strategy=shown.get("lead_strategy"))
                gate_selection = json.dumps(
                    {gate: gate_detail}, ensure_ascii=False)
            selection = (None, None, None, None)
        for strategy in item.get("strategies", []):
            if strategy["key"] == lin_bojin.KEY and (mode == "classic" or gate != lin_bojin.KEY):
                continue  # 圖卡研究版只保存自己的決策快照，不寫入其他主買點的紀錄。
            if strategy.get("signal_state") != "triggered" or strategy.get("status") not in ("priority", "watch"):
                continue
            if mode == "classic" and strategy["key"] in dc.EXPERIMENT_KEYS:
                continue
            spec = dc.execution_spec(item, strategy, mode)
            spec["observed_date"] = observed
            if calibration_fingerprint:
                spec["calibration_fingerprint"] = calibration_fingerprint
            stop, target = spec["stop"], spec["target"]
            basis = spec["entry"] if spec.get("entry_type") == "buy_stop" else current   # 盤中買進記觸發價
            if not basis or not stop or not 0 < stop < basis or (target is not None and target <= basis):
                continue
            # 實驗策略有獨立的追價上限與成交結果，只在它自己的條件下標示入選。
            strategy_selection = selection
            strategy_gate_selection = gate_selection
            if not dc.strategy_used(strategy["key"], gate):
                strategy_selection = (False, "此策略未用於本篩選條件", None, None) if primary else (None, None, None, None)
                if strategy_gate_selection:
                    strategy_gate_selection = json.dumps({gate: {"selected": False, "reason": "此策略未用於本篩選條件"}})
            values.append((strategy["key"], item["stock_id"], observed, version,
                           strategy["status"], strategy["score"], dc.score_bucket(strategy["score"]),
                           strategy.get("pattern"), basis, stop, target, spec["horizon"], dc.ROUND_TRIP_COST,
                           shown.get("state"), shown.get("decision_score"),
                           shown.get("consensus_count"), shown.get("lead_strategy"),
                           *strategy_selection, strategy_gate_selection,
                           json.dumps(shown, ensure_ascii=False, default=_iso)
                           if strategy["key"] == lin_bojin.KEY and dc.strategy_used(strategy["key"], gate) and item["stock_id"] in rendered
                           else snapshot,
                           json.dumps(spec, ensure_ascii=False, default=_iso)))
    if not values:
        return 0
    values.sort(key=lambda row: (row[0], row[1], row[2], row[3]))
    before = repository.signal_count(observed, version)
    repository.add_signals(values)
    after = repository.signal_count(observed, version)
    return max(0, int(after) - int(before))


def calibration_rows(mode=dc.DEFAULT_MODE, *, as_of=None):
    mode = dc.normalize_mode(mode)
    return decision_calibration.rows(dc.MODES[mode], 60 if mode == "trend_hold" else dc.HORIZON, as_of)


def current_holdings(user_id=None, include_legacy_journals=False):
    by = {}
    for txn in repository.trades(None if user_id is None else int(user_id)):
        by.setdefault(txn["stock_id"], []).append(txn)
    open_positions = {sid: ledger.build(txns) for sid, txns in by.items()}
    open_positions = {sid: pos for sid, pos in open_positions.items() if pos["net_shares"] > 1e-9}
    if not open_positions:
        return {"items": [], "stock_ids": set(), "industry_counts": {}}
    snaps = repository.holding_snapshots(list(open_positions))
    items, counts = [], {}
    for sid, pos in open_positions.items():
        snap = snaps.get(sid, {})
        industry = snap.get("industry") or "其他"
        counts[industry] = counts.get(industry, 0) + 1
        close = _f(snap.get("close"))
        items.append({
            "stock_id": sid, "name": snap.get("name") or sid, "industry": industry,
            "shares": pos["net_shares"], "close": close,
            "price_date": _iso(snap.get("last_price_date")),
            "market_value": close * pos["net_shares"] if close is not None else None,
        })
    if user_id is None:
        holding_risk.attach(items, open_positions, dc.MOMENTUM_STOP_PCT)
    else:
        holding_risk.attach(
            items, open_positions, dc.MOMENTUM_STOP_PCT,
            user_id=int(user_id), include_legacy_journals=include_legacy_journals,
        )
    return {"items": items, "stock_ids": set(open_positions), "industry_counts": counts,
            "risk_amount": sum(x["risk_amount"] for x in items),
            "risk_estimated": any(x["risk_estimated"] for x in items)}
