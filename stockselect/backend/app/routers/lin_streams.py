from datetime import date
from xml.etree.ElementTree import ParseError

from fastapi import APIRouter, HTTPException

from ..services.lin import deep_pullback, lin_stream_replay, lin_streams

router = APIRouter(prefix="/api/lin-streams", tags=["強哥直播研究"])


@router.get("")
def overview(since: date | None = None):
    return lin_stream_replay.report(since)


@router.get("/deep-pullback")
def deep_pullback_watch():
    return deep_pullback.watchlist()


@router.post("/sync")
def sync():
    try:
        return lin_streams.sync()
    except (OSError, ValueError, ParseError) as error:
        raise HTTPException(502, "無法同步 YouTube 公開清單，已保留歷史場次。") from error
