"""LINE 通知的總開關：關著時任何 LINE 訊息都不發，更新和網頁照常。只有管理者看得到、改得動。"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import auth
from ..services import line_notify

router = APIRouter(prefix="/api/line", tags=["LINE 通知"], dependencies=[Depends(auth.require_admin)])


class Switch(BaseModel):
    on: bool


@router.get("")
def read():
    return {"on": line_notify.is_on()}


@router.put("")
def change(body: Switch):
    return {"on": line_notify.turn(body.on)}
