"""K 線手繪圖形 API：使用者自己在個股 K 線上畫的趨勢線／水平線／通道／費波。

一筆 = 圖上一個 klinecharts overlay：
  tool   overlay 名稱（rayLine=趨勢線、segment=線段、horizontalStraightLine=水平線、
         priceChannelLine=平行通道、fibonacciLine=費波南希…）
  points [{timestamp, value}, ...]，時間用毫秒（前端 klinecharts 原生格式）

同一檔股票在「日/週/月」與「還原/未還原」下價位與時間軸都不同，
故以 (stock_id, period, adj) 分組存取，切換週期只會看到該組畫過的線。
"""
from fastapi import APIRouter
from pydantic import BaseModel

from ..services import drawings as service

router = APIRouter(prefix="/api/drawings", tags=["drawings"])


class DrawingIn(BaseModel):
    stock_id: str
    period: str = "D"
    adj: bool = True
    tool: str
    points: list[dict]
    styles: dict | None = None
    note: str | None = None


class DrawingPatch(BaseModel):
    points: list[dict] | None = None
    styles: dict | None = None
    note: str | None = None


@router.get("/alerts")
def alerts(band: float = 0.02):
    """手繪線警報：把每條線延伸到最新一根 K 棒，比對收盤價。

    穿越判定用「前一根 vs 這一根」：由上而下穿過＝跌破、由下而上穿過＝站上；
    沒穿越但距線在 band 內（預設 2%）回報「接近」。
    上升線（斜率為正）是支撐、下降線是壓力，所以同樣是跌破，意義不同。
    費波南希多層次、雜訊高，不納入警報。
    """
    return service.alerts(band)


@router.get("")
def list_drawings(stock_id: str, period: str = "D", adj: bool = True):
    """取某檔股票在該週期／還原設定下畫過的所有線。"""
    return service.drawings(stock_id, period, adj)


@router.post("")
def add_drawing(d: DrawingIn):
    return service.add_drawing(d.stock_id, d.period, d.adj, d.tool, d.points, d.styles, d.note)


@router.put("/{did}")
def update_drawing(did: int, d: DrawingPatch):
    """拖動端點後回存新座標（也可只改樣式/備註）。"""
    return service.update_drawing(did, d.points, d.styles, d.note)


@router.delete("/{did}")
def del_drawing(did: int):
    return service.delete_drawing(did)


@router.delete("")
def clear_drawings(stock_id: str, period: str = "D", adj: bool = True):
    """清空該股在此週期／還原設定下的所有手繪。"""
    return service.clear_drawings(stock_id, period, adj)
