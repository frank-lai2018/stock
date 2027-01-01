"""記憶體報價與相關台股。所有日期按台北時間。"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .. import auth
from ..services import memory as service

router = APIRouter(prefix="/api/memory", tags=["memory"])


@router.get("")
def dashboard():
    return service.dashboard()


class Upload(BaseModel):
    content: str = Field(min_length=1, max_length=8_000_000)
    preview: bool = True


@router.post("/import")
def upload(body: Upload, user: dict = Depends(auth.require_admin)):
    return service.upload(body.content, body.preview)


@router.post("/scan")
def scan(user: dict = Depends(auth.require_admin)):
    return service.scan()


class FetchOnline(BaseModel):
    mode: str = Field(default="all", pattern="^(all|api|web)$")
    preview: bool = False
    allow_source_switch: bool = False


@router.post("/fetch")
def fetch_online(body: FetchOnline, user: dict = Depends(auth.require_admin)):
    return service.fetch_online(body.mode, body.preview, body.allow_source_switch)
