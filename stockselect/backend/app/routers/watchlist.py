"""自選股 API：使用者自建分類 + 各分類成員。

分類（watchlist_category）彼此獨立；成員（watchlist_item）記錄加入當下的型態快照
（snapshot：breakout/pattern），檢視時再抓即時的 mv_stock_snapshot（股價/RS/近3月/產業）
合併，讓每個分類的表格與「型態突破」搜尋結果同構。
另有裸 K 決策、突破決策兩個檢視（/{cid}/price-action、/{cid}/breakout），規則同兩個決策頁的「指定個股分析」。
"""
from fastapi import APIRouter
from pydantic import BaseModel

from ..services import watchlist as service

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])


class CategoryIn(BaseModel):
    name: str


class ItemIn(BaseModel):
    category_id: int
    stock_id: str
    snapshot: dict | None = None      # {breakout, pattern, pattern_name}；手動/選股加入可為 None
    note: str | None = None


class BulkRow(BaseModel):
    stock_id: str
    snapshot: dict | None = None


class ItemBulkIn(BaseModel):
    category_id: int
    items: list[BulkRow]


# ---- 分類 ----
@router.get("/categories")
def list_categories():
    return service.categories()


@router.post("/categories")
def add_category(c: CategoryIn):
    return service.add_category(c.name)


@router.put("/categories/{cid}")
def rename_category(cid: int, c: CategoryIn):
    return service.rename_category(cid, c.name)


@router.delete("/categories/{cid}")
def del_category(cid: int):
    return service.delete_category(cid)


# ---- 成員 ----
@router.get("/{cid}/items")
def category_items(cid: int):
    """分類內成員：即時 mv 快照 + 加入當下的型態，合併成與型態突破同構的列。"""
    return service.category_items(cid)


@router.get("/{cid}/price-action")
def category_price_action(cid: int, lookback: int = 5, expiry: int = 5):
    """分類成員的裸 K 決策；近 lookback 根沒有訊號的也列。"""
    return service.category_price_action(cid, lookback, expiry)


@router.get("/{cid}/breakout")
def category_breakout(cid: int, recent: int = 20):
    """分類成員的突破決策；近 recent 日沒有已確認多方突破的也列。預設近 1 月（決策頁是近 3 日）。"""
    return service.category_breakout(cid, recent)


@router.post("/items")
def add_item(it: ItemIn):
    return service.add_item(it.category_id, it.stock_id, it.snapshot, it.note)


@router.post("/items/bulk")
def add_items_bulk(payload: ItemBulkIn):
    """批次加入（各搜尋頁「全選加入自選股」）。已存在者更新型態快照，回傳加入/略過數。"""
    return service.add_items_bulk(payload.category_id, payload.items)


@router.delete("/items/{item_id}")
def del_item(item_id: int):
    return service.delete_item(item_id)
