from datetime import date
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from .. import auth, broker_flow, db

router=APIRouter(prefix='/api/broker-flow',tags=['broker-flow'])


class ImportCSV(BaseModel):
    stock_id: str = Field(pattern=r'^\d{4,6}[A-Z]?$')
    trade_date: date
    market: Literal['twse','tpex']
    content: str = Field(min_length=1,max_length=8_000_000)


@router.post('/import')
def import_csv(body: ImportCSV, user: dict=Depends(auth.require_admin)):
    rows=db.query('SELECT p.volume,s.market FROM price_daily p JOIN stock s USING(stock_id) WHERE p.stock_id=%(s)s AND trade_date=%(d)s',
                  {'s':body.stock_id,'d':body.trade_date})
    if not rows:
        raise HTTPException(422,'找不到該股票／日期行情，無法核對檔案')
    expected='tpex' if '上櫃' in str(rows[0]['market']) else 'twse' if '上市' in str(rows[0]['market']) else None
    if expected != body.market:
        raise HTTPException(422,'指定市場與股票主檔不符')
    try:
        return broker_flow.save(body.content,body.stock_id,str(body.trade_date),body.market,rows[0]['volume'])
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc


@router.get('/status')
def status():
    day=db.query('SELECT max(trade_date) AS d FROM price_daily')[0]['d']
    ids=[r['stock_id'] for r in db.query('SELECT stock_id FROM stock')]
    rows=list(broker_flow.latest(ids,day).values())
    return {'as_of':day,'current_count':sum(r['trade_date']==str(day) for r in rows),
            'items':sorted(rows,key=lambda r:(r['trade_date'],r['observed_at']),reverse=True)[:100]}
