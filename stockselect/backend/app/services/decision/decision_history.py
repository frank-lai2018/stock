"""決策歷史頁：保存過的訊號、當時有沒有入選，以及結算結果。只供網頁顯示，不列入規則版本。"""
import json

from ...repositories import decision_records as repository, stock as stocks
from ...strategies import decision_center as dc
from ...strategies.decision_center import _f, _iso


def history(stock_id=None, strategy=None, outcome_status=None,
            date_from=None, date_to=None, selected_only=False, limit=500, mode=dc.DEFAULT_MODE,
            gate=dc.DEFAULT_GATE, legacy=False):
    """讀取決策歷史，並用最新收盤估算尚未結算訊號的目前 R。

    動能模式的 gate 只決定「當時是否入選」與理由、部位從哪裡讀；訊號與結算各條件共用。
    """
    mode = dc.normalize_mode(mode)
    gate = dc.normalize_gate(gate)
    version = dc.LEGACY_MODES.get(mode, "no-legacy") if legacy else dc.MODES[mode]
    primary = mode == "classic" or gate == dc.PRIMARY_GATE
    latest = stocks.latest_price_date()

    own = dc.GATE_STRATEGY.get(gate) if mode != "classic" and not legacy else None
    filters = {
        "version": version, "gate": None if primary else gate,
        "only": own, "hidden": None if own or legacy else sorted(dc.EXPERIMENT_KEYS),
        "stock_id": str(stock_id).strip() if stock_id else None,
        "strategy": strategy if strategy in ("breakout", "price_action", *dc.EXPERIMENT_KEYS) else None,
        "outcome": outcome_status if outcome_status in ("pending", "win", "loss", "timeout", "trend", "skipped") else None,
        "date_from": _iso(date_from) if date_from else None, "date_to": _iso(date_to) if date_to else None,
        "selected_only": selected_only,
    }
    summary = repository.signal_summary(**filters)
    rows = repository.signals(max(1, min(int(limit), 1000)), **filters)

    ids = sorted({row["stock_id"] for row in rows})
    latest_by_stock = {}
    stock_meta = {}
    bars_by_stock = {}
    if ids:
        latest_by_stock = repository.latest_closes(ids)
        stock_meta = repository.profiles(ids)
        for bar in repository.closes_after(ids, min(row["observed_date"] for row in rows)):
            bars_by_stock.setdefault(bar["stock_id"], []).append(bar)

    items = []
    for raw in rows:
        row = dict(raw)
        gate_detail = row.pop("gate_selection", None) or {}
        if isinstance(gate_detail, str):
            gate_detail = json.loads(gate_detail)
        if not primary:
            for key in ("decision_score", "candidate_state", "consensus_count", "lead_strategy"):
                row[key] = gate_detail.get(gate, {}).get(key)
        replay = row.pop("execution_result", None) or {}
        if isinstance(replay, str):
            replay = json.loads(replay)
        snap = row.pop("snapshot", None) or {}
        if isinstance(snap, str):
            try:
                snap = json.loads(snap)
            except json.JSONDecodeError:
                snap = {}
        meta = stock_meta.get(row["stock_id"], {})
        strategy_snap = next(
            (x for x in snap.get("strategies", []) if x.get("key") == row["strategy"]), {})
        latest_row = latest_by_stock.get(row["stock_id"], {})
        latest_close = _f(latest_row.get("close"))
        entry, stop = _f(row.get("entry")), _f(row.get("stop"))
        unit = entry - stop if entry is not None and stop is not None else None
        current_r = None
        if not legacy and replay.get("current_r") is not None:
            current_r = round(float(replay["current_r"]), 2)
        progress_days = sum(
            1 for bar in bars_by_stock.get(row["stock_id"], [])
            if bar["trade_date"] > row["observed_date"])
        # 快照是 trend_template 的畫面；其他篩選條件不能拿它補入選與部位。
        fallback = snap if primary else {}
        items.append({
            **{key: _iso(value) for key, value in row.items()},
            "name": snap.get("name") or meta.get("name") or row["stock_id"],
            "industry": snap.get("industry") or meta.get("industry") or "其他",
            "pattern_name": strategy_snap.get("pattern_name") or row.get("pattern"),
            "candidate_state": row.get("candidate_state") or fallback.get("state"),
            "decision_score": _f(row.get("decision_score"), _f(fallback.get("decision_score"))),
            "consensus_count": row.get("consensus_count") if row.get("consensus_count") is not None else fallback.get("consensus_count"),
            "is_selected": row.get("is_selected") if row.get("is_selected") is not None else fallback.get("selected"),
            "selection_reason": row.get("selection_reason") or fallback.get("selection_reason"),
            "suggested_shares": _f(row.get("suggested_shares"), _f((fallback.get("position_plan") or {}).get("suggested_shares"))),
            "position_value": _f(row.get("position_value"), _f((fallback.get("position_plan") or {}).get("position_value"))),
            "latest_date": _iso(latest_row.get("trade_date")),
            "latest_close": latest_close,
            "current_r": current_r,
            "progress_days": replay.get("days", min(progress_days, int(row.get("horizon") or dc.HORIZON))),
            "actual_entry": replay.get("actual_entry_raw"), "entry_date": replay.get("entry_date"),
            "actual_exit": replay.get("exit_price_raw"), "net_return": replay.get("net_return"),
            "execution_state": replay.get("execution_state"), "execution_reason": replay.get("reason"),
        })

    dates = repository.signal_days(version)
    return {
        "as_of": _iso(latest),
        "count": int(summary.get("total") or 0),
        "summary": {
            "total": int(summary.get("total") or 0),
            "pending": int(summary.get("pending") or 0),
            "win": int(summary.get("win") or 0),
            "loss": int(summary.get("loss") or 0),
            "timeout": int(summary.get("timeout") or 0),
            "trend": int(summary.get("trend") or 0), "skipped": int(summary.get("skipped") or 0),
            "selected": int(summary.get("selected") or 0),
            "avg_r": round(_f(summary.get("avg_r"), 0), 2) if summary.get("avg_r") is not None else None,
        },
        "dates": [{**dict(row), "observed_date": _iso(row["observed_date"])} for row in dates],
        "items": items,
        "model_version": version,
        "mode": mode,
        "gate": gate if mode != "classic" else None,
        "legacy": legacy,
    }
