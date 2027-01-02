"""今日決策中心 API。"""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from .. import auth
from ..services.decision import decision_history, decision_page, research_results
from ..strategies import decision_center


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
    return decision_page.daily_decision(
        user=user, account_kind=account_kind, mode=mode, gate=gate, theme_codes=theme_codes,
        combine=combine, combine_logic=combine_logic, ranking=ranking, force=force, limit=limit,
        min_amt=min_amt, recent=recent, lookback=lookback, expiry=expiry,
        eps_min=eps_min, revenue_yoy_min=revenue_yoy_min, gross_margin_chg_min=gross_margin_chg_min,
        capital=capital, available_capital=available_capital, lot_size=lot_size,
        risk_per_trade_pct=risk_per_trade_pct, max_position_pct=max_position_pct, max_total_risk_pct=max_total_risk_pct,
        max_new_positions=max_new_positions, max_industry_positions=max_industry_positions,
        max_total_positions=max_total_positions)


@router.get("/screen/daily-decision/snapshot")
def decision_snapshot(account_kind: str = "model", mode: str = "momentum", gate: str = "trend_template",
                      user: dict | None = Depends(auth.optional_auth)):
    return decision_page.snapshot(account_kind, mode, gate, user)


@router.get("/screen/daily-decision/history")
def daily_decision_history(stock_id: str | None = None, strategy: str | None = None,
                           outcome_status: str | None = None,
                           date_from: date | None = None, date_to: date | None = None,
                           selected_only: bool = False, limit: int = 500,
                           mode: str = decision_center.DEFAULT_MODE,
                           gate: str = decision_center.DEFAULT_GATE, legacy: bool = False):
    """依觀察日回看原始決策，並追蹤達標、停損、到期或目前 R；mode 決定讀哪一套規則的紀錄，
    gate 決定「當時入選」依哪個篩選條件（只對動能模式有效）。"""
    return decision_history.history(
        stock_id=stock_id, strategy=strategy, outcome_status=outcome_status,
        date_from=date_from, date_to=date_to, selected_only=selected_only,
        limit=max(1, min(int(limit), 1000)), mode=mode, gate=gate, legacy=legacy)
