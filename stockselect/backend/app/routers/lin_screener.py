from datetime import date

from fastapi import APIRouter, HTTPException

from .. import lin_screener

router = APIRouter(prefix="/api/lin-screener", tags=["強哥雙策略選股"])


@router.get("")
def overview(asof: date | None = None):
    try:
        return lin_screener.report(asof.isoformat() if asof else None)
    except FileNotFoundError as error:
        raise HTTPException(503, "選股資料尚未備妥，請先在 backend 執行 python -X utf8 lin_screen.py --refresh") from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
