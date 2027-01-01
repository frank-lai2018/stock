"""個股 API：快照 / K 線 / 籌碼 / 基本面。"""
from fastapi import APIRouter, Depends, HTTPException

from .. import auth
from ..repositories import stock as repository
from ..services import holder_data
from ..services import stock as service

router = APIRouter(prefix="/api/stock", tags=["stock"])


@router.get("/{stock_id}")
def detail(stock_id: str):
    rows = repository.snapshot(stock_id)
    if not rows:
        raise HTTPException(404, "查無此股或尚無快照（確認 mv_stock_snapshot 已建/刷新）")
    return rows[0]


@router.get("/{stock_id}/prices")
def prices(stock_id: str, tf: str = "D", bars: int = 250, adj: int = 1, with_cost: bool = False):
    """K 線 OHLCV。tf=D/W/M（日/週/月；W/M 由日線 resample）；adj=1 用還原價。回傳由舊到新。"""
    return service.prices(stock_id, tf, bars, adj, with_cost)


@router.post("/{stock_id}/main-cost")
def refresh_main_cost(stock_id: str, user: dict = Depends(auth.require_admin)):
    return service.refresh_main_cost(stock_id)


@router.get("/{stock_id}/chips")
def chips(stock_id: str, days: int = 60):
    """法人淨買超 + 融資餘額 時序（由舊到新）。"""
    return service.chips(stock_id, days)


@router.get("/{stock_id}/margin")
def margin(stock_id: str, tf: str = "D", bars: int = 60):
    """融資融券明細：餘額 + 增減（餘額差）+ 券資比 + 融資使用率。tf=D/W/M/Q（週月季取期末餘額）。由舊到新。

    券資比＝融券餘額 ÷ 融資餘額；融資使用率＝融資餘額 ÷ 融資限額（限額≈發行股數的 25%，單位張）。
    """
    return service.margin(stock_id, tf, bars)


@router.get("/{stock_id}/inst")
def inst(stock_id: str, tf: str = "D", bars: int = 60):
    """三大法人買賣超（外資／投信／自營＋合計，單位：張）。tf=D/W/M/Q（法人為流量，週月季『加總』）。由舊到新。
    外資＝foreign_net＋foreign_dealer_net；自營＝dealer_self_net＋dealer_hedge_net；投信＝trust_net。"""
    return service.inst(stock_id, tf, bars)


@router.get("/{stock_id}/levels")
def levels(stock_id: str, bars: int = 120, tf: str = "D"):
    """自動偵測近期壓力(現價上方)與頸線/支撐(現價下方)：轉折高低點群集，回傳價位。
    tf=D/W/M：依當時週期先聚合再抓轉折，使壓力/支撐符合所看的日/週/月 K 線。"""
    return service.levels(stock_id, bars, tf)


@router.get("/{stock_id}/patterns")
def stock_patterns(stock_id: str, days: int = 90):
    """近 N 交易日每根 K 棒偵測到的陰陽線型態（由舊到新）。"""
    return service.stock_patterns(stock_id, days)


@router.get("/{stock_id}/vpa")
def stock_vpa(stock_id: str, days: int = 90):
    """近 N 交易日每根 K 棒的 VPA 價量訊號（主力承接/測試/出貨；由舊到新）。"""
    return service.stock_vpa(stock_id, days)


@router.get("/{stock_id}/etf")
def etf_info(stock_id: str):
    """ETF 淨值/規模 + 折溢價（折溢價 = (收盤市價 − 淨值)/淨值）。無資料回 latest=None。"""
    return service.etf_info(stock_id)


@router.get("/{stock_id}/dividends")
def dividends(stock_id: str):
    """配息/配股歷史（近 3 年）+ 近 12 個月現金配息合計與年化配息率（ETF/個股皆適用）。"""
    return service.dividends(stock_id)


@router.get("/{stock_id}/fundamentals")
def fundamentals(stock_id: str):
    """月營收 + 季度基本面（近期）。"""
    return service.fundamentals(stock_id)


@router.get("/{stock_id}/profitability")
def profitability(stock_id: str, quarters: int = 20):
    """獲利能力趨勢：近 N 季 毛利率／營益率／淨利率 + EPS，含季增(QoQ)/年增(YoY)。由舊到新。

    盈餘加速（Minervini）：EPS 一季比一季高（accel_qoq）、年增率逐季擴大（accel_yoy）。
    """
    return service.profitability(stock_id, quarters)


@router.get("/{stock_id}/holders")
def holders(stock_id: str, weeks: int = 104):
    """完整集保週表（舊到新）。收盤價取資料日或之前最近交易日。"""
    return holder_data.series([stock_id], weeks=weeks, with_prices=True).get(stock_id, [])


@router.get("/{stock_id}/holders/report")
def holders_report(stock_id: str, weeks: int = 104):
    rows = holder_data.series([stock_id], weeks=weeks, with_prices=True).get(stock_id, [])
    return {"items": rows, **holder_data.summary(rows)}


@router.get("/{stock_id}/valuation")
def valuation(stock_id: str, years: int = 3):
    """本益比河流圖：股價 + 由「歷史 PER 分位 × 當日隱含 EPS」換算的價格帶，判斷貴不貴。

    隱含 EPS＝收盤 ÷ 當日 PER（即近四季 EPS）；帶 k＝該股近 N 年 PER 的第 k 百分位 × 隱含 EPS。
    收盤穿到高帶＝相對歷史偏貴，掉到低帶＝相對歷史偏便宜。
    """
    return service.valuation(stock_id, years)
