"""K 棒型態 API：型態目錄 + 型態選股。"""
from fastapi import APIRouter

from ..services import patterns as service
from ..strategies.patterns import CATALOG

router = APIRouter(prefix="/api", tags=["patterns"])


@router.get("/patterns")
def catalog():
    return [{"key": k, "name": v[0], "dir": v[1]} for k, v in CATALOG.items()]


@router.get("/screen/pattern")
def screen_pattern(pattern: str, limit: int = 100):
    """回傳「最新交易日」出現指定型態、且在母體(in_universe)內的股票（依流動性排序）。"""
    return service.screen_pattern(pattern, limit)


@router.get("/screen/price-action")
def screen_price_action(security_type: str = "stock", min_amt: int = 20000000,
                        lookback: int = 5, expiry: int = 5, limit: int = 300,
                        chart_pattern: str = "", pattern_recent: int = 10,
                        eps_min: float = None, revenue_month_streak: int = 0,
                        revenue_quarter_streak: int = 0, gross_margin_quarter_streak: int = 0,
                        stock_id: str = "", stock_ids: str = ""):
    """型態＋裸 K 決策；基本面只做過濾，不混入裸 K 分數。
    stock_id＝指定個股分析；stock_ids＝逗號分隔的多檔（自選股用）。兩者都不套母體、流動性、
    證券類別與基本面門檻，波段型態只標示、不過濾；只有 stock_id 找不到時回 404。"""
    return service.screen_price_action(
        security_type=security_type, min_amt=min_amt, lookback=lookback, expiry=expiry, limit=limit,
        chart_pattern=chart_pattern, pattern_recent=pattern_recent, eps_min=eps_min,
        revenue_month_streak=revenue_month_streak, revenue_quarter_streak=revenue_quarter_streak,
        gross_margin_quarter_streak=gross_margin_quarter_streak, stock_id=stock_id, stock_ids=stock_ids)
