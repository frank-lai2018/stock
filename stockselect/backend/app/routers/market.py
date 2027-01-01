"""大盤 API：指數、市場概況、漲跌榜。"""
from fastapi import APIRouter

from ..repositories import market as repository
from ..services import market as service

router = APIRouter(prefix="/api/market", tags=["market"])

INDEX_IDS = {"TAIEX", "TWSE", "TPEx"}    # 報酬指數 / 加權股價指數 / 櫃買指數


@router.get("/overview")
def overview():
    return service.overview()


@router.get("/margin")
def margin(days: int = 20, market: str = "ALL"):
    """大盤信用交易逐日：融資餘額(億)、融資增減(億)、融券餘額(張)、融券增減(張)、維持率(自算約值)。
    market：ALL＝上市+上櫃合計 / TWSE＝上市 / TPEx＝上櫃。"""
    return service.margin(days, market)


@router.get("/index")
def index_series(days: int = 120, index_id: str = "TAIEX"):
    return repository.index_series(index_id if index_id in INDEX_IDS else "TAIEX", max(1, min(int(days), 2000)))


@router.get("/sectors")
def sectors(market: str = "上市"):
    """細產業當日漲跌（成員股等權平均）+ 代表股（漲最多者）。market=上市/上櫃。"""
    return repository.sectors(market)


@router.get("/moneyflow")
def moneyflow(market: str = "上市"):
    """各細產業成交值佔比 + 較前一日變化（百分點）。market=上市/上櫃。"""
    return repository.moneyflow(market)


@router.get("/movers")
def movers(type: str = "gainers", limit: int = 15):
    return repository.movers(type, max(1, min(int(limit), 50)))
