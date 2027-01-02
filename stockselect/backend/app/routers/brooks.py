from fastapi import APIRouter, HTTPException

from ..services import brooks

router = APIRouter(prefix="/api/brooks", tags=["Brooks 月選"])


@router.get("")
def overview():
    try:
        return brooks.report()
    except FileNotFoundError as error:
        raise HTTPException(503, "Brooks 月選的資料尚未備妥，請在專案根目錄執行 python nightly.py --only brooks") from error
