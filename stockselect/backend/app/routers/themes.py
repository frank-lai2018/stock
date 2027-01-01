"""族群 API：L2 產業鏈節點／L3 市場題材的熱度排行、輪動熱力圖、成分明細、個股所屬族群。

資料來源：theme／stock_theme（fetch_tpex_chain.py、theme_candidates.py）、theme_daily（build_theme_daily.py 每晚產生）。
成分直查 stock_theme，你在 CSV 確認／否決後立即生效，不必等 mv_stock_snapshot 刷新。說明見 族群分類設計.md。
"""
from fastapi import APIRouter, Query

from ..repositories import themes as repository
from ..services import themes as service

router = APIRouter(prefix="/api/themes", tags=["themes"])


@router.get("/ranking")
def ranking(layer: int = Query(3, ge=2, le=3), limit: int = Query(50, ge=1, le=300)):
    """最新一日熱度排行；rank_chg＝與 5 個交易日前相比的名次變化（正＝上升）；
    aetf_*＝主動 ETF 近 5 個持股日在這個族群的淨買（見 _aetf_by_theme；不計入熱度分數）。"""
    return service.ranking(layer, limit)


@router.get("/heatmap")
def heatmap(layer: int = Query(3, ge=2, le=3), days: int = Query(20, ge=5, le=60),
            top: int = Query(20, ge=1, le=60), metric: str = "heat_score"):
    """輪動熱力圖：最新熱度前 top 名的族群 × 近 days 個交易日的指標值。"""
    return service.heatmap(layer, days, top, metric)


@router.get("/members")
def members(code: str):
    """族群明細：最新熱度＋成分股（L2 節點含子節點成分），標出領頭羊與落後補漲候選。"""
    return service.members(code)


@router.get("/today")
def today(top: int = Query(10, ge=1, le=20), picks: int = Query(3, ge=0, le=5)):
    """首頁「今日族群熱度」：市場題材排行前 top 名、產業鏈節點前 3 名，
    以及前 picks 名題材的領頭羊／落後補漲（同 build_theme_daily.py 印在 nightly log 的那段）。"""
    return service.today(top, picks)


@router.get("/us-compare")
def us_compare():
    """美台題材對照：美股最新一個交易日（台灣隔天清晨收盤）各題材籃子的漲跌、台股接著那個交易日的反應、
    20 日強弱四象限（兩邊各以 20 日漲幅高於同日題材中位數＝強）與隔天跟隨度。"""
    return service.us_compare()


@router.get("/of")
def themes_of(stock_id: str):
    """個股所屬族群（L3 在前），附最新熱度名次。"""
    return service.themes_of(stock_id)


@router.get("/options")
def options():
    """選股器下拉用：全部有效族群與成分數（L3 在前；L2 只列成分 ≥3 檔的節點）。"""
    return repository.options()
