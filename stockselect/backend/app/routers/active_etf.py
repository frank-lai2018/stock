"""主動式 ETF API：各檔每日進出（已扣全面等比例增減）、跨投信共識、單檔明細、個股被哪些主動 ETF 持有、
近 N 日每單位持股的相對加重／減輕、對照投信買賣超。

資料來源：etf_fund／etf_snapshot／etf_holding（fetch_active_etf.py 每晚抓各投信官網公告）、
etf_flow（build_etf_flow.py 相鄰兩個持股日相減）、etf_issuer_share（投信規模占比 view）、inst_trades（投信買賣超）。
說明見 主動ETF追蹤設計.md。
共識一律以「投信家數」計：同一家投信的兩檔 ETF 同時買，不算兩個獨立判斷；而且只算規模占比 ≥ 1% 的投信
（etf_issuer_share.major）。第一金、兆豐、摩根、台新照常列出，但不計入家數：回測顯示只算大投信，共識買進比較好。
"""
from datetime import date as Date

from fastapi import APIRouter, Query

from ..repositories import active_etf as repository
from ..services import active_etf as service
from ..services.active_etf import REL_WINDOW

router = APIRouter(prefix="/api/active-etf", tags=["active-etf"])


@router.get("/overview")
def overview():
    """各 ETF 最新一日概況、涵蓋率（依 etf_daily 規模）、投信規模占比，以及可選的持股日。"""
    return service.overview()


@router.get("/consensus")
def consensus(date: Date | None = None, days: int = Query(1, ge=1, le=20),
              side: str = Query("buy", pattern="^(buy|sell)$"), limit: int = Query(50, ge=1, le=300)):
    """跨 ETF 共識：截至 date 的最近 days 個持股日，各股被幾家投信主動買進／賣出。
    n_buy／n_sell 只算規模占比 ≥ 1% 的投信，小投信另計在 n_buy_minor／n_sell_minor（沒有大投信的列不回傳）。
    active_amount＝主動調整金額（已扣全面等比例增減）；amount＝實際買賣金額；impact＝實際買賣 ÷ 期間成交額。"""
    return service.consensus(date, days, side, limit)


@router.get("/fund/{etf_id}")
def fund(etf_id: str, date: Date | None = None):
    """單檔 ETF：某持股日的進出與持股（含近 20 個持股日的每單位持股變化）、期貨部位，以及歷史曝險與單位數。"""
    return service.fund(etf_id, date)


@router.get("/stock/{stock_id}")
def stock(stock_id: str, days: int = Query(120, ge=20, le=500)):
    """個股被哪些主動 ETF 持有（最新）、幾家投信（只算規模 ≥1%）、是否為持股籃主策略成分股、合計占股本％、
    各 ETF 持股張數走勢、近 20 個持股日的每單位持股變化、近期主動進出，以及近 20 個持股日對照投信買賣超。"""
    return service.stock(stock_id, days)


@router.get("/relative")
def relative(date: Date | None = None, window: int = Query(REL_WINDOW, ge=5, le=120),
             side: str = Query("up", pattern="^(up|down)$"), limit: int = Query(40, ge=1, le=300)):
    """近 window 個持股日「每單位持股」的相對加重（side=up）／減輕（down）：股數 ÷ 單位數比期初多 ≥10%（或新建倉）
    算加重、少 ≥10%（或出清）算減輕。扣掉了申購贖回，單日「錢先進出現金、之後才買賣」的時間差也被窗口攤掉。
    家數只算規模 ≥1% 的投信；同一家投信的兩檔 ETF 合併看（淨方向要跟標記一致）。
    rel_amount＝比「跟著申購贖回等比例增減」多買（負＝少買）的股數 × 本日收盤價，各 ETF 加總。"""
    return service.relative(date, window, side, limit)


@router.get("/vs-trust")
def vs_trust(date: Date | None = None, top: int = Query(15, ge=5, le=50), days: int = Query(60, ge=10, le=250)):
    """對照投信買賣超（inst_trades.trust_net）：主動 ETF 的實際買賣是投信買賣超的一部分。
    rows＝持股日 date 主動 ETF 實際買賣金額前 top 檔、投信買賣超、占比；series＝近 days 個持股日，每天前 top 檔的
    方向一致檔數與占比中位數；lag＝各 ETF 近 LAG_DAYS 個持股日的方向一致率（當天／前一天／後一天），檢查持股日有沒有錯開。"""
    return service.vs_trust(date, top, days)


@router.get("/backtest")
def backtest():
    """訊號回測彙總（backtest_etf_flow.py 每週產生）：跟著主動 ETF 進出買賣，T+1 開盤進場後 5／10／20 日的超額。
    hit／months_ok 已依預期方向調整（賣出訊號算「輸給持股籃」的比例）；verdict＝判讀。"""
    return service.backtest()


@router.get("/backtest/events")
def backtest_events(signal: str, horizon: int = Query(20, ge=1, le=60), limit: int = Query(100, ge=1, le=500)):
    """某訊號的逐筆事件（新到舊）：T＝訊號持股日，報酬與超額取持有 horizon 日（還沒滿期的為 null）。"""
    return repository.signal_events(signal, horizon, limit)


@router.get("/basket")
def basket():
    """持股籃策略回測（backtest_etf_basket.py，每週跟 etfbacktest 一起跑）：持有被 ≥N 家投信的主動 ETF
    同時持有的股票、定期換股，跟直接買 00981A、0050 比（已扣交易成本）。回傳績效表與淨值曲線（起始＝1）。"""
    return service.basket()


@router.get("/today")
def today(top: int = Query(5, ge=1, le=10)):
    """首頁卡片：最新持股日的共識買進／賣出前幾名（家數只算規模 ≥1% 的投信），以及各 ETF 是否已更新到該日。"""
    return service.today(top)
