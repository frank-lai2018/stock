"""週線突破（實驗）選股頁：先看週線趨勢與突破，再看日線進場點。規則在 app/strategies/weekly_breakout.py。"""
from fastapi import APIRouter

from ..services import weekly as service

router = APIRouter(prefix="/api", tags=["weekly"])


@router.get("/screen/weekly-breakout")
def weekly_breakout_screen(security_type: str = "stock", min_amt: int = 20_000_000,
                           stock_id: str = "", stock_ids: str = "", limit: int = 500):
    """全市場（in_universe、20 日均額 ≥ min_amt）找週線突破：可進場、等回測、接近壓力。
    stock_id＝指定個股分析、stock_ids＝逗號分隔多檔；兩者不套母體、流動性與證券類別，
    不成立的也列出原因。只有 stock_id 找不到時回 404。"""
    return service.weekly_breakout_screen(security_type, min_amt, stock_id, stock_ids, limit)
