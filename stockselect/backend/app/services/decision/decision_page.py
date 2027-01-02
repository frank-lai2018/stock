"""今日決策頁的流程：取得全市場掃描、套用篩選和加強條件、配置部位，再補上顯示用的資料。

API 的參數和回傳內容見 routers/decision.py。掃描、大盤和持股在 daily_decision.py，選股和部位規則在 strategies/；
這裡只負責串接，不列入規則版本。
"""
from datetime import datetime, timezone

from ...repositories import screen as screen_repository
from ...strategies import decision_center, lin_bojin, strategy_policy
from .. import broker_flow, free_chip_filters, growth_quality, holder_data, main_cost, pipeline_health, wave_cost
from ..errors import ServiceError
from ..scan_cache import ScanCache
from . import (daily_decision as daily, decision_combinations, decision_snapshots, decision_themes, entry_conditions,
               research_results, strategy_lab)

_scan_cache = ScanCache(ttl=300, max_entries=20)


def _cached_scan(force=False, **kwargs):
    generation = screen_repository.data_dates()

    def compute(generation, **params):
        saved = None if force else decision_snapshots.reuse_scan(params, generation)
        if saved is not None:
            return saved
        scan = daily.scan_market(**params)
        if generation[0] != generation[1]:
            scan["data_health"] = {**scan.get("data_health", {}), "healthy": False,
                                   "reason": "選股快照尚未刷新到最新行情，暫停新倉"}
        return scan

    return _scan_cache.get(compute, force=force, generation=(generation["snapshot"], generation["price"]), **kwargs)


def daily_decision(*, user, account_kind, mode, gate, theme_codes, combine, combine_logic, ranking, force, limit,
                   min_amt, recent, lookback, expiry, eps_min, revenue_yoy_min, gross_margin_chg_min,
                   capital, available_capital, lot_size, risk_per_trade_pct, max_position_pct, max_total_risk_pct,
                   max_new_positions, max_industry_positions, max_total_positions):
    """user 是登入的使用者，沒有登入時是 None。"""
    mode = decision_center.normalize_mode(mode)
    gate = decision_center.normalize_gate(gate)
    try:
        if account_kind not in ("personal", "model"):
            raise ValueError("帳戶類別僅支援 personal／model")
        codes = decision_themes.parse_codes(theme_codes)
        conditions = decision_combinations.parse_conditions(combine, combine_logic, mode, gate)
        if ranking not in ("rs", "growth_quality") or (mode == "classic" and ranking != "rs"):
            raise ValueError("排序僅支援 rs／growth_quality；原始規則不支援營收品質排序")
    except ValueError as exc:
        raise ServiceError(422, str(exc)) from exc
    lookback, expiry = max(1, min(int(lookback), 10)), max(1, min(int(expiry), 10))
    scan_params = dict(
        min_amt=max(0, int(min_amt)), recent=max(1, min(int(recent), 25)),
        lookback=lookback, expiry=expiry,
        eps_min=eps_min, revenue_yoy_min=revenue_yoy_min,
        gross_margin_chg_min=gross_margin_chg_min,
        include_lin_bojin=gate == lin_bojin.KEY or lin_bojin.KEY in conditions)
    scan = pipeline_health.decision_health(_cached_scan(force=force, **scan_params))
    try:
        scan = decision_themes.filter_scan(scan, codes)
        if "growth_quality" in conditions or ranking == "growth_quality":
            scan = growth_quality.attach_scan(scan)
        if "holder_concentration" in conditions:
            scan = holder_data.attach_scan(scan, datetime.now(timezone.utc))
        scan = free_chip_filters.attach_scan(scan, conditions)
        scan = broker_flow.attach_scan(scan)
        scan = main_cost.attach_scan(scan)
        scan = wave_cost.attach_scan(scan, conditions)
        scan = decision_combinations.filter_scan(scan, conditions, combine_logic, gate)
    except ValueError as exc:
        raise ServiceError(422, str(exc)) from exc
    calibrations = daily.calibration_rows(mode, as_of=scan.get("as_of"))
    holdings_auth_required = False
    if account_kind == "model":
        holdings = strategy_policy.empty_holdings()
    elif user is None:
        holdings = strategy_policy.empty_holdings()
        holdings_auth_required = True
    else:
        holdings = daily.current_holdings(
            user_id=user["id"],
            include_legacy_journals=(user.get("role") == "admin"),
        )
    if account_kind == "model":
        fixed = strategy_policy.model_settings()
        capital, available_capital, lot_size = fixed["capital"], fixed["available_capital"], fixed["lot_size"]
        risk_per_trade_pct, max_new_positions = fixed["risk_per_trade_pct"], fixed["max_new_positions"]
        max_industry_positions, max_position_pct = fixed["max_industry_positions"], fixed["max_position_pct"]
        max_total_positions, max_total_risk_pct = fixed["max_total_positions"], fixed["max_total_risk_pct"]
    market = daily.market_regime(scan.get("as_of"))
    response = decision_center.build_decision_response(
        scan, calibrations, holdings, mode=mode, market=market, gate=gate,
        capital=max(1, float(capital)),
        risk_per_trade_pct=max(0.01, min(float(risk_per_trade_pct), 10)),
        max_new_positions=max(1, min(int(max_new_positions), 20)),
        max_industry_positions=max(1, min(int(max_industry_positions), 20)),
        max_position_pct=max(1, min(float(max_position_pct), 100)),
        lot_size=1 if int(lot_size) == 1 else 1000,
        available_capital=max(0, float(available_capital)) if available_capital is not None else None,
        max_total_positions=max(1, min(int(max_total_positions), 50)),
        max_total_risk_pct=max(0, min(float(max_total_risk_pct), 100)),
        limit=max(1, min(int(limit), 500)), ranking=ranking, enforce_policy=True)
    # 等待確認的訊號附上進場條件（只做說明，不影響入選）；放在記錄前，追蹤快照也看得到
    entry_conditions.attach(response, lookback=lookback, expiry=expiry)
    decision_combinations.attach(response, scan)
    growth_quality.attach(response, scan, ranking)
    lin_bojin.attach(response, scan)
    if not (conditions or ranking == "growth_quality"):
        response["validation"] = research_results.validation_for(response["settings"], scan_params,
                                                                 custom_universe=bool(codes))
    response["theme_filter"] = scan.get("theme_filter")
    saved = decision_snapshots.latest(account_kind, mode, gate, scan.get("as_of"), metadata_only=True)
    response["tracking"] = {"source": "nightly", "read_only": True,
                            "last_capture_date": saved["observed_date"] if saved else None,
                            "last_capture_at": saved["created_at"] if saved else None,
                            "capture_compatible": saved["compatible"] if saved else None}
    decision_snapshots.attach_account(response, account_kind)
    strategy_lab.restrictions(response.get("items", []), response.get("as_of"))
    # 顯示分類在記錄之後補上，避免影響策略掃描快取與歷史研究。
    decision_themes.attach_display_themes(response)
    response["holdings_auth_required"] = holdings_auth_required
    response["calculation"] = {"forced": force, "completed_at": datetime.now(timezone.utc).isoformat()}
    return response


def snapshot(account_kind, mode, gate, user):
    """最近一次夜間保存的決策；個人帳戶的只給管理員看。"""
    if account_kind not in ("model", "personal") or mode not in decision_center.MODES or gate not in decision_center.GATES:
        raise ServiceError(422, "帳戶類別、模式或策略無效")
    if account_kind == "personal":
        if user is None:
            return {"status": "auth_required", "snapshot": None}
        if user.get("role") != "admin":
            return {"status": "unavailable", "snapshot": None}
    saved = decision_snapshots.latest(account_kind, mode, gate)
    return {"status": ("ready" if saved["compatible"] else "outdated") if saved else "unavailable", "snapshot": saved}
