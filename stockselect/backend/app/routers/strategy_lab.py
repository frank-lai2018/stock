from datetime import date, datetime
from fastapi import APIRouter, Depends, HTTPException
from fastapi.params import Depends as DependsParam
from pydantic import BaseModel, Field
from .. import auth
from ..services.decision import strategy_lab as lab

router=APIRouter(prefix='/api/strategy-lab',tags=['strategy-lab'])

@router.get('')
def overview(user: dict | None = Depends(auth.optional_auth)):
    if isinstance(user, DependsParam):
        return lab.overview()
    if user is None:
        return lab.overview(include_private=False)
    return lab.overview(
        include_private=True,
        user_id=user["id"],
        include_legacy_journals=(user.get("role") == "admin"),
    )

@router.get('/evidence')
def evidence(stock_id:str|None=None):
    return lab.evidence(stock_id)

@router.post('/sources/sync')
def sync():
    return lab.sync_sources()

class Publication(BaseModel):
    stock_id:str=Field(pattern=r'^[A-Za-z0-9]{4,8}$')
    source:str=Field(pattern=r'^https://')
    published_at:datetime
    title:str=Field(min_length=1,max_length=500)

@router.post('/publications')
def publication(body:Publication):
    from urllib.parse import urlparse
    host=urlparse(body.source).hostname or ''
    from ..services.decision.strategy_lab import TAIPEI
    if not any(host==d or host.endswith('.'+d) for d in ('twse.com.tw','tpex.org.tw')) or body.published_at.tzinfo is None:
        raise HTTPException(422,'需為官方來源及含時區的實際公告時間')
    if body.published_at>datetime.now(TAIPEI):
        raise HTTPException(422,'公告時間不可在未來')
    return {'added':lab.archive(body.source,body.stock_id,body.model_dump(mode='json'),body.published_at.isoformat())}

class Journal(BaseModel):
    trade_id:int=Field(gt=0)
    strategy:str=Field(min_length=1,max_length=80)
    version:str=Field(min_length=1,max_length=150)
    signal_date:date
    planned_stop:float|None=Field(default=None,gt=0)
    stop_date:date|None=None
    exit_reason:str=Field(default='',max_length=300)
    deviation:str=Field(default='',max_length=500)

@router.post('/journal')
def journal(body:Journal, user: dict = Depends(auth.require_auth)):
    try:
        if body.stop_date and (body.planned_stop is None or body.stop_date>datetime.now(lab.TAIPEI).date()):
            raise ValueError("停損基準日需有對應停損價，且不可晚於今天")
        uid = user["id"] if isinstance(user, dict) else None
        return lab.save_journal(body.trade_id,body.model_dump(mode='json'),user_id=uid)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None

@router.get('/diagnose')
def diagnose(stock_id:str,observed:date):
    if not stock_id.isalnum() or not 4<=len(stock_id)<=8:
        raise HTTPException(422,'股票代號格式不符')
    return lab.diagnose(stock_id,observed)

@router.post('/paper/update')
def paper():
    try:
        return lab.paper_update()
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None
