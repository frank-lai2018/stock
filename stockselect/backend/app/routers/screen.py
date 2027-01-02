"""選股 API：預設策略 + 條件篩選。"""
from fastapi import APIRouter

from ..repositories import screen as repository
from ..schemas import ScreenRequest
from ..services import screen as service

router = APIRouter(prefix="/api", tags=["screen"])


@router.get("/search")
def search(q: str = "", limit: int = 30):
    """依代碼前綴或名稱關鍵字搜尋股票（代碼相符優先）。"""
    q = (q or "").strip()
    if not q:
        return []
    return repository.search(q, max(1, min(int(limit), 50)))


@router.get("/strategies")
def strategies():
    return service.STRATEGIES


@router.get("/industries")
def industries():
    """產業別清單（母體內有股票的），供選股器/排行榜的產業下拉。"""
    return [r["industry"] for r in repository.industries()]


@router.post("/screen")
def screen(req: ScreenRequest):
    return service.screen(req.filters, req.sort, req.desc, req.limit)


@router.get("/screen/growth")
def growth(sort: str = "eps_yoy", desc: bool = True, security_type: str = "", industry: str = "",
           min_amt: int = 20000000, accel: str = "", theme_codes: str = "", limit: int = 300):
    """財報成長排行榜：依 EPS 年增/季增、三率變化等排名（資料源 mv_stock_snapshot）。

    accel：qoq＝只看連兩季 EPS 季增；yoy＝只看 EPS 年增率逐季擴大；both＝兩者皆是；空＝不過濾。
    """
    return service.growth(sort, desc, security_type, industry, min_amt, accel, theme_codes, limit)


@router.get("/screen/backtest")
def backtest():
    """型態回測統計（由 backtest_patterns.py 離線算好存 pattern_backtest）。
    每型態各持有期的事件數 / 勝率 / 平均報酬（方向調整後，正＝順預期方向獲利）。"""
    return service.backtest()


@router.get("/screen/backtest/events")
def backtest_events(pattern: str, limit: int = 200):
    """某型態的歷史突破事件清單（由 backtest_patterns.py 存 pattern_event）。
    供回測頁點型態鑽取：哪些股、哪天觸發、後續各持有期報酬（方向調整+扣成本+停損）。"""
    return service.backtest_events(pattern, limit)


@router.get("/screen/breakout-patterns")
def breakout_patterns(group: str = "bottom"):
    """型態突破頁的型態目錄（key + 中文名，含掃描優先序）。
    group=bottom（底部反轉）/ continuation（連續整理）。bull＝可能出現多方突破（裸 K 決策頁的下拉只列這些）。"""
    return service.breakout_patterns(group)


@router.get("/screen/pattern-breakout")
def pattern_breakout(pattern: str = "all", group: str = "bottom", limit: int = 100,
                     security_type: str = "", min_amt: int = 20000000,
                     mode: str = "breakout", near_band: float = 0.05, recent: int = 3,
                     stock_id: str = "", stock_ids: str = ""):
    """全市場掃描型態（Python 波段偵測，非 MV 篩選）。

    group：bottom（底部反轉）/ top（頭部反轉）/ continuation（連續整理）/
           bull（可能多方突破的底部反轉＋整理型態＝swings.BULL_KEYS，供突破決策頁使用）。
    pattern：型態 key，或 all=該組全部（依優先序，每檔取第一個命中）。可逗號多選。
    mode：breakout＝已確認突破（收盤穿頸線帶量）；near＝接近突破（收盤在頸線 near_band 內、尚未穿越）。
    recent：突破觀察窗（幾個交易日內發生的突破才收錄，預設 3；近2週≈10、近1月≈20）。
    候選限 in_universe 且 20 日均額 ≥ min_amt（濾掉不流動小型股，控制掃描量）。
    stock_id＝指定個股分析；stock_ids＝逗號分隔的多檔（自選股用）。兩者都不套母體、流動性與證券類別；
    只有 stock_id 找不到時回 404。
    """
    return service.pattern_breakout(
        pattern=pattern, group=group, limit=limit, security_type=security_type, min_amt=min_amt, mode=mode,
        near_band=near_band, recent=recent, stock_id=stock_id, stock_ids=stock_ids)


@router.get("/screen/breakout-ranking")
def breakout_ranking(security_type: str = "stock", min_amt: int = 20000000,
                     recent: int = 3, limit: int = 200, stock_id: str = "", stock_ids: str = "",
                     pattern: str = "", eps_min: float = None, revenue_month_streak: int = 0,
                     revenue_quarter_streak: int = 0, gross_margin_quarter_streak: int = 0):
    """多方突破決策排行：底部反轉＋整理突破，附可解釋的五面向分數與風險檢查。
    pattern＝只找這一種多方型態（空＝全部，依優先序取第一個命中）。eps_min（單季 EPS 下限）與
    *_streak（月營收、季營收、毛利率連增次數）＝成長過濾，同裸 K 決策頁，不算進分數。
    stock_id＝指定個股分析；stock_ids＝逗號分隔的多檔（自選股用）；兩者都不套母體、流動性、證券類別、
    型態與成長過濾。"""
    return service.breakout_ranking(
        security_type=security_type, min_amt=min_amt, recent=recent, limit=limit, stock_id=stock_id,
        stock_ids=stock_ids, pattern=pattern, eps_min=eps_min, revenue_month_streak=revenue_month_streak,
        revenue_quarter_streak=revenue_quarter_streak, gross_margin_quarter_streak=gross_margin_quarter_streak)
