"""看圖練習器 API：抽題、作答、揭曉、統計和回顧。防作弊設計和判定方式見 services/drill.py。"""
from fastapi import APIRouter
from pydantic import BaseModel

from ..services import drill as service

router = APIRouter(prefix="/api/drill", tags=["drill"])

BEFORE_DEFAULT = 120        # 題目給幾根歷史（約半年）
HORIZON_DEFAULT = 20        # 揭曉幾根未來（約一個月）


@router.post("/new")
def new_drill(bars: int = BEFORE_DEFAULT, horizon: int = HORIZON_DEFAULT):
    """隨機抽一題：回傳截斷到 T 的 K 線（無身分、無真實日期）。"""
    return service.new_drill(bars, horizon)


class Answer(BaseModel):
    dir: str                                   # bull / bear / neutral
    support: float | None = None
    resistance: float | None = None
    entry: bool = False
    stop: float | None = None
    confidence: int = 3                        # 1~5
    note: str | None = None


@router.post("/{rid}/answer")
def answer(rid: int, a: Answer):
    """記錄判斷。已作答或已揭曉的題目不可再改（不然統計就沒意義了）。"""
    return service.answer(rid, a.dir, a.support, a.resistance, a.entry, a.stop, a.confidence, a.note)


@router.post("/{rid}/reveal")
def reveal(rid: int):
    """揭曉未來走勢 + 真實身分，並算對錯。必須先作答。"""
    return service.reveal(rid)


@router.get("/stats")
def stats():
    """累積戰績：整體正確率、依方向、依信心分層。信心分層最有價值——
    如果高信心的正確率沒有比低信心高，代表你的『自信』沒有資訊量。"""
    return service.stats()


@router.get("/history")
def history(limit: int = 50):
    """近期作答紀錄（已揭曉），供回顧自己哪種盤看錯。"""
    return service.history(limit)
