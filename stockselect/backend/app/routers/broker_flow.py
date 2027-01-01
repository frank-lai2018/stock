from datetime import date
from pathlib import Path
import sys
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import auth, db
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
    rows = db.query(
        'SELECT p.volume,s.market FROM price_daily p JOIN stock s USING(stock_id) WHERE p.stock_id=%(s)s AND trade_date=%(d)s',
        {'s': body.stock_id, 'd': body.trade_date},
    )
    if not rows:
        raise HTTPException(422, '找不到該股票／日期行情，無法核對檔案')
    expected = 'tpex' if '上櫃' in str(rows[0]['market']) else 'twse' if '上市' in str(rows[0]['market']) else None
    if expected != body.market:
        raise HTTPException(422, '指定市場與股票主檔不符')
    try:
        return broker_flow.save(body.content, body.stock_id, str(body.trade_date), body.market, rows[0]['volume'])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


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
    results = []
    imported = reused = waiting = failed = 0
    explicit_day = str(body.trade_date) if body.trade_date else None
    for item in body.files:
        try:
            data = broker_flow.import_auto(
                item.content.encode('utf-8'),
                item.filename,
                explicit_date=explicit_day,
            )
            is_reused = bool(data.get('reused'))
            if is_reused:
                reused += 1
            else:
                imported += 1
            results.append({
                'file': item.filename,
                'status': 'reused' if is_reused else 'imported',
                'stock_id': data['stock_id'],
                'trade_date': data['trade_date'],
                'signal': data['signal'],
                'branch_count': data['branch_count'],
                'top15_net_lots': round(data['top15_net_shares'] / 1000, 2),
                'branch_diff': data['branch_diff'],
                'daytrade_buy_pct': data.get('daytrade_buy_pct', 0.0),
                'gov_bank_net_lots': round((data.get('gov_bank_net_shares') or 0) / 1000, 2),
                'message': '已有相同檔案（已同步）' if is_reused else '已匯入 DB',
            })
        except broker_flow.WaitingForPriceError as exc:
            waiting += 1
            results.append({'file': item.filename, 'status': 'waiting_price', 'message': str(exc)})
        except Exception as exc:
            failed += 1
            results.append({'file': item.filename, 'status': 'failed', 'message': str(exc)})
    return {
        'total': len(body.files),
        'imported': imported,
        'reused': reused,
        'waiting_price': waiting,
        'failed': failed,
        'results': results,
    }


@router.post('/refresh-rankings')
def refresh_rankings(body: RefreshRankingsRequest | None = None, user: dict = Depends(auth.require_admin)):
    """抓取當日決策候選股＋自選股 Top15 分點並寫入 PostgreSQL（含隔日沖占比與八大官股）。"""
    req = body or RefreshRankingsRequest()
    root_dir = Path(__file__).resolve().parents[3]
    if str(root_dir) not in sys.path:
        sys.path.insert(0, str(root_dir))
    import fetch_broker_rankings as rankings

    latest_d = db.query('SELECT max(trade_date) AS d FROM price_daily')[0]['d']
    stocks = req.stocks or rankings.candidate_stocks(db, latest_d, limit=req.limit)
    if not stocks:
        raise HTTPException(422, '找不到當日決策候選股或自選股，請先完成盤後決策掃描')
    return rankings.fetch_and_persist(stocks, save_db=True, skip_existing=not req.force, sleep_sec=1.2)


@router.get('/status')
def status():
    day = db.query('SELECT max(trade_date) AS d FROM price_daily')[0]['d']
    items = broker_flow.recent_summaries(100)
    inbox = broker_flow.list_pending_inbox()
    day_s = str(day)
    official_today = sum(r.get('trade_date') == day_s and r.get('source', 'official_csv') == 'official_csv' for r in items)
    top15_today = sum(r.get('trade_date') == day_s and r.get('source') == 'nstock_top15' for r in items)
    return {
        'as_of': day,
        'current_count': official_today,
        'top15_count': top15_today,
        'inbox': inbox,
        'items': items,
    }
