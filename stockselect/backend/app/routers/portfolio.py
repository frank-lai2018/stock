"""持股診斷 / 交易帳 API。

交易帳 trade_log（單次買/賣，記日期、手續費、證交稅）為真實來源；
持股（未平倉部位）與已實現損益皆由 ledger FIFO 引擎推導。
"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import auth
from ..services import portfolio as service

router = APIRouter(prefix="/api", tags=["portfolio"])


class Trade(BaseModel):
    stock_id: str
    action: str                       # buy / sell
    trade_date: str                   # YYYY-MM-DD
    shares: float
    price: float
    fee: float | None = None
    tax: float | None = None
    trade_type: str | None = None     # 現股 / 現股當沖 / 融資 / 融券…
    note: str | None = None


@router.get("/portfolio")
def portfolio(year: int | None = None, peak_min: float = 0.10,
              giveback: float = 0.5, stop_pct: float = -0.10,
              user: dict = Depends(auth.require_auth)):
    """未平倉持股 + 每檔診斷 + 未實現損益 + 停利監控，及組合總覽。

    停利監控（回應交易復盤的發現：賠錢單中途平均曾浮盈 +3.94%，17 筆曾賺逾 10% 最後收黑）：
    以「最後一次加碼日」為起點（均價要到部位建完才成立；用最早買進日會把加碼前的高點
    當成浮盈），取期間最高價算最大浮盈，再看目前回吐了多少獲利。
      peak_min  觸發監控的最低曾浮盈（0.10＝曾賺 10% 才管）
      giveback  回吐比例達此值 → alert=trim（該考慮停利）；達 0.6 倍 → watch
      stop_pct  未實現跌破此值 → alert=stop（停損提醒）
    最高價用未還原價，與實際成交價同基準。

    未平倉部位／未實現／診斷分佈＝目前持股（當下快照）；已實現損益與總損益
    只計算 `year`（預設當年度）內賣出配對的部分。回傳 years 供前端下拉。
    """
    return service.portfolio(user["id"], year, peak_min, giveback, stop_pct)


@router.get("/trades/review")
def trades_review(user: dict = Depends(auth.require_auth)):
    """交易復盤：全部已實現交易（FIFO 配對）的橫切分析。

    回傳 summary（勝率/賺賠比/獲利因子/期望值/賺賠各抱多久）、cuts（分產業・持有天數・
    進場動能・進場本益比・站季線與否・交易類別）、periods（年月損益與累計）、items（明細）。
    進場情境用買進日當下的資料重算（point-in-time），不吃今天的快照。
    """
    return service.trades_review(user["id"])


@router.get("/trades")
def list_trades(year: int | None = None, stock_id: str | None = None,
                user: dict = Depends(auth.require_auth)):
    """原始交易明細（新到舊）。給 year 只回該年度、給 stock_id 只回該檔；不給則全部。"""
    return service.list_trades(user["id"], year, stock_id)


@router.post("/trades")
def add_trade(t: Trade, user: dict = Depends(auth.require_auth)):
    return service.add_trade(user["id"], t)


@router.delete("/trades/{trade_id}")
def delete_trade(trade_id: int, user: dict = Depends(auth.require_auth)):
    return service.delete_trade(user["id"], trade_id)
