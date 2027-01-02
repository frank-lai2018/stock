from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from .. import auth
from ..services.lin import lin_exits, lin_forward_board, lin_predictions, lin_reports, lin_screener

router = APIRouter(prefix="/api/lin-screener", tags=["強哥雙策略選股"])
# 報告裡的程式碼和網站隔開，讀不到登入狀態。
ISOLATED = {"Content-Security-Policy": "sandbox allow-scripts allow-popups allow-downloads"}


@router.get("")
def overview(asof: date | None = None):
    try:
        return lin_screener.report(asof.isoformat() if asof else None)
    except FileNotFoundError as error:
        raise HTTPException(503, "選股資料尚未備妥，請先在 backend 執行 python -X utf8 lin_screen.py --refresh") from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.get("/forward")
def forward_tracking():
    """正式策略 E2、右側底部 E1 與研究基準 Q 的每晚前瞻登錄與對帳看板。"""
    return lin_forward_board.report()


@router.get("/reports/overview.html")
def research_overview():
    """強哥研究總整理：每週怎麼做、兩套名單、測過沒用的清單。"""
    try:
        return HTMLResponse(lin_reports.overview(), headers=ISOLATED)
    except FileNotFoundError as error:
        raise HTTPException(404, "找不到研究總整理") from error


@router.get("/reports/{name:path}")
def research_report(name: str):
    """總整理連到的各輪報告與明細。"""
    try:
        path = lin_reports.find(name)
    except FileNotFoundError as error:
        raise HTTPException(404, "找不到這份報告") from error
    return FileResponse(path) if path.suffix == ".csv" else HTMLResponse(lin_reports.page(path), headers=ISOLATED)


@router.get("/quota")
def quota(asof: date):
    from ..services.lin.lin_prediction_daily import watch
    try:
        return watch(asof.isoformat())
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except FileNotFoundError as error:
        raise HTTPException(503, "行情快取尚未備妥") from error


@router.get("/predictions")
def predictions(asof: date | None = None):
    return lin_predictions.report(asof.isoformat() if asof else None)


@router.post("/predictions/slips", status_code=201)
def record_slip(body: lin_predictions.Slip, user: dict = Depends(auth.require_admin)):
    try:
        lin_predictions.add(body, user["id"])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"ok": True}


@router.delete("/predictions/slips/{slip_id}")
def void_slip(slip_id: int, user: dict = Depends(auth.require_admin)):
    try:
        lin_predictions.void(slip_id, user["id"])
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"ok": True}


@router.get("/holdings")
def holdings(user: dict = Depends(auth.require_auth)):
    """自己交易帳上還沒賣的股票，照強哥規則該不該賣；要登入，只看得到自己的。"""
    return lin_exits.report(user["id"])
