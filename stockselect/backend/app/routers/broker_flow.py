from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import auth
from ..services import broker_flow

router = APIRouter(prefix='/api/broker-flow', tags=['broker-flow'])


class ImportCSV(BaseModel):
    stock_id: str = Field(pattern=r'^\d{4,6}[A-Z]?$')
    trade_date: date
    market: Literal['twse', 'tpex']
    content: str = Field(min_length=1, max_length=8_000_000)


class AutoImportFile(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=8_000_000)


class AutoImportRequest(BaseModel):
    files: list[AutoImportFile] = Field(min_length=1, max_length=50)
    trade_date: date | None = None


class RefreshRankingsRequest(BaseModel):
    stocks: list[str] | None = None
    limit: int = Field(default=30, ge=1, le=80)
    force: bool = False


@router.post('/import')
def import_csv(body: ImportCSV, user: dict = Depends(auth.require_admin)):
    return broker_flow.import_csv(body.content, body.stock_id, body.trade_date, body.market)


@router.post('/scan-inbox')
def scan_inbox(user: dict = Depends(auth.require_admin)):
    """一鍵掃描收件資料夾（BROKER_INBOX_DIR），自動辨識檔名/標頭/成交量並寫入 PostgreSQL 與歸檔。"""
    try:
        return broker_flow.scan_inbox()
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post('/import-auto')
def import_auto(body: AutoImportRequest, user: dict = Depends(auth.require_admin)):
    """網頁多檔自動辨識匯入（免手填股號／市場／日期）。"""
    return broker_flow.import_files(body.files, body.trade_date)


@router.post('/refresh-rankings')
def refresh_rankings(body: RefreshRankingsRequest | None = None, user: dict = Depends(auth.require_admin)):
    """抓取當日決策候選股＋自選股 Top15 分點並寫入 PostgreSQL（含隔日沖占比與八大官股）。"""
    req = body or RefreshRankingsRequest()
    return broker_flow.refresh_rankings(req.stocks, req.limit, req.force)


@router.get('/status')
def status():
    return broker_flow.status()
