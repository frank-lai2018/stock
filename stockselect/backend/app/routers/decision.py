"""今日決策中心 API。"""
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.params import Depends as DependsParam
from pydantic import BaseModel, ConfigDict

from .. import auth, db
from ..services import growth_quality, holder_data, pipeline_health
from ..services.decision import decision_combinations, decision_snapshots, decision_themes, entry_conditions, research_results
from ..services.scan_cache import ScanCache
from ..strategies import decision_center, lin_bojin, strategy_policy


router = APIRouter(prefix="/api", tags=["decision"])


@router.get("/screen/daily-decision/research")
def decision_research(lot_size: int = 1):
    if lot_size not in (1, 1000):
        raise HTTPException(422, "交易單位僅支援零股或整張")
    return research_results.load_report(lot_size)


@router.get("/screen/daily-decision/research/status")
def decision_research_status():
    from ..services.decision import research_jobs
    return research_jobs.status()


class ResearchRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start_date: str = "2024-07-01"
    end_date: str | None = None
    lot_size: Literal[1, 1000] = 1


@router.post("/screen/daily-decision/research/run", status_code=202)
def run_decision_research(request: ResearchRunRequest | None = None):
    from ..services.decision import research_jobs
    try:
        request = request or ResearchRunRequest()
        parameters = research_jobs.normalize_dates(request.start_date, request.end_date)
        if request.lot_size == 1000:
            parameters["lot_size"] = request.lot_size
        return research_jobs.start(**parameters)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except research_jobs.ResearchBusy as exc:
        raise HTTPException(409, str(exc)) from None
    except (OSError, RuntimeError) as exc:
        raise HTTPException(503, "研究無法啟動：" + research_jobs.redact(exc)) from None


@router.get("/screen/daily-decision/growth-research")
def growth_research():
    from ..services.decision import growth_research
    return growth_research.load_report()


@router.get("/screen/daily-decision/factor-research")
def factor_research():
    from ..services.decision import factor_research
    return factor_research.load_report()


@router.get("/screen/daily-decision/walk-forward")
def walk_forward_research():
    from ..services.decision import walk_forward
    return walk_forward.load_report()

_scan_cache = ScanCache(ttl=300, max_entries=20)


def _cached_scan(force=False, **kwargs):
    generation = db.query("SELECT (SELECT max(as_of_date) FROM mv_stock_snapshot) AS snapshot,"
                          "(SELECT max(trade_date) FROM price_daily) AS price")[0]
    def compute(generation, **params):
        saved = None if force else decision_snapshots.reuse_scan(params, generation)
        if saved is not None:
            return saved
        scan = decision_center.scan_market(**params)
        if generation[0] != generation[1]:
            scan["data_health"] = {**scan.get("data_health", {}), "healthy": False,
                                   "reason": "選股快照尚未刷新到最新行情，暫停新倉"}
        return scan
    return _scan_cache.get(compute, force=force, generation=(generation["snapshot"], generation["price"]), **kwargs)


@router.get("/screen/daily-decision")
def daily_decision(capital: float = 1_000_000, risk_per_trade_pct: float = 0.75,
                   max_new_positions: int = 3, max_industry_positions: int = 2,
                   max_position_pct: float = 25, lot_size: int = 1000,
                   min_amt: int = 20_000_000, recent: int = 3,
                   lookback: int = 5, expiry: int = 5,
                   eps_min: float | None = None, revenue_yoy_min: float | None = None,
                   gross_margin_chg_min: float | None = None, limit: int = 200,
                   mode: str = decision_center.DEFAULT_MODE, gate: str = decision_center.DEFAULT_GATE,
                   available_capital: float | None = None, max_total_positions: int = 10,
                   max_total_risk_pct: float = 4, theme_codes: str | None = None,
                   combine: str | None = None, combine_logic: str = "all", ranking: str = "rs",
                   account_kind: str = "personal", force: bool = False,
                   user: dict | None = Depends(auth.optional_auth)):
    """整合多方突破與多方裸 K，回傳最多 N 檔新倉及未入選原因。

    capital 是帳戶淨值；available_capital 是可用現金，未傳入時假設全額可用。
    持股計入產業、總檔數與總風險；現有交易帳缺停損欄位，風險以市值 8% 估計。
    momentum 是 20 日基準；trend_hold 是最長 60 日／跌破 50 日線隔日出場。
    gate 可切換 trend_template、breakout、consolidation、weekly、reclaim、w_bottom、lin_bojin（圖卡研究版）；
    reclaim／w_bottom 是隔日盤中漲到觸發價才買。classic 保留原策略停損／目標。
    theme_codes 是逗號分隔的族群代碼，多選採聯集、L2 含子節點；在族群內重排，
    全帳戶持股仍納入風險。族群查詢不覆蓋全市場每日追蹤。
    combine 是加強條件代碼，combine_logic=all 要求全部符合，any 要求其中一個符合。
    主買點仍必須可執行；weekly_structure 只認已收完且有效的突破，weekly 要求日線買點。
    組合在排名與配置資金前套用；臨時組合不覆寫基準歷史、不沿用基準校準與績效。
    """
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
        raise HTTPException(422, str(exc)) from exc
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
        from ..services import free_chip_filters
        scan = free_chip_filters.attach_scan(scan, conditions)
        from ..services import broker_flow
        scan = broker_flow.attach_scan(scan)
        from ..services import main_cost
        scan = main_cost.attach_scan(scan)
        from ..services import wave_cost
        scan = wave_cost.attach_scan(scan, conditions)
        scan = decision_combinations.filter_scan(scan, conditions, combine_logic, gate)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    calibrations = decision_center.calibration_rows(mode, as_of=scan.get("as_of"))
    holdings_auth_required = False
    if account_kind == "model":
        holdings = strategy_policy.empty_holdings()
    elif isinstance(user, DependsParam):
        holdings = decision_center.current_holdings()
    elif user is None:
        holdings = strategy_policy.empty_holdings()
        holdings_auth_required = True
    else:
        holdings = decision_center.current_holdings(
            user_id=user["id"],
            include_legacy_journals=(user.get("role") == "admin"),
        )
    if account_kind == "model":
        fixed = strategy_policy.model_settings()
        capital, available_capital, lot_size = fixed["capital"], fixed["available_capital"], fixed["lot_size"]
        risk_per_trade_pct, max_new_positions = fixed["risk_per_trade_pct"], fixed["max_new_positions"]
        max_industry_positions, max_position_pct = fixed["max_industry_positions"], fixed["max_position_pct"]
        max_total_positions, max_total_risk_pct = fixed["max_total_positions"], fixed["max_total_risk_pct"]
    market = decision_center.market_regime(scan.get("as_of"))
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
    from ..services.decision.strategy_lab import restrictions
    restrictions(response.get('items',[]),response.get('as_of'))
    # 顯示分類在記錄之後補上，避免影響策略掃描快取與歷史研究。
    decision_themes.attach_display_themes(response)
    response["holdings_auth_required"] = holdings_auth_required
    response["calculation"] = {"forced": force, "completed_at": datetime.now(timezone.utc).isoformat()}
    return response


@router.get("/screen/daily-decision/snapshot")
def decision_snapshot(account_kind: str = "model", mode: str = "momentum", gate: str = "trend_template",
                      user: dict | None = Depends(auth.optional_auth)):
    if account_kind not in ("model", "personal") or mode not in decision_center.MODES or gate not in decision_center.GATES:
        raise HTTPException(422, "帳戶類別、模式或策略無效")
    if account_kind == "personal" and not isinstance(user, DependsParam):
        if user is None:
            return {"status": "auth_required", "snapshot": None}
        if user.get("role") != "admin":
            return {"status": "unavailable", "snapshot": None}
    saved = decision_snapshots.latest(account_kind, mode, gate)
    return {"status": ("ready" if saved["compatible"] else "outdated") if saved else "unavailable", "snapshot": saved}


@router.get("/screen/daily-decision/history")
def daily_decision_history(stock_id: str | None = None, strategy: str | None = None,
                           outcome_status: str | None = None,
                           date_from: date | None = None, date_to: date | None = None,
                           selected_only: bool = False, limit: int = 500,
                           mode: str = decision_center.DEFAULT_MODE,
                           gate: str = decision_center.DEFAULT_GATE, legacy: bool = False):
    """依觀察日回看原始決策，並追蹤達標、停損、到期或目前 R；mode 決定讀哪一套規則的紀錄，
    gate 決定「當時入選」依哪個篩選條件（只對動能模式有效）。"""
    return decision_center.decision_history(
        stock_id=stock_id, strategy=strategy, outcome_status=outcome_status,
        date_from=date_from, date_to=date_to, selected_only=selected_only,
        limit=max(1, min(int(limit), 1000)), mode=mode, gate=gate, legacy=legacy)
