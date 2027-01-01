import json
from datetime import date
from pathlib import Path
from xml.etree.ElementTree import ParseError

from fastapi import APIRouter, HTTPException

from .. import rules_version
from ..services.decision import research_results
from ..services.lin import deep_pullback, lin_stream_replay, lin_streams

router = APIRouter(prefix="/api/lin-streams", tags=["強哥直播研究"])


@router.get("")
def overview(since: date | None = None):
    return lin_stream_replay.report(since)


@router.get("/deep-pullback")
def deep_pullback_watch():
    response = deep_pullback.scan_latest()
    path = Path(__file__).resolve().parents[2] / "research" / "deep_pullback_v1.json"
    if path.is_file():
        report = json.loads(path.read_text(encoding="utf-8"))
        if (report.get("version") == deep_pullback.VERSION
                and rules_version.resolve(report.get("fingerprint")) == research_results.fingerprint()):
            response["backtest"] = report
    return response


@router.post("/sync")
def sync():
    try:
        return lin_streams.sync()
    except (OSError, ValueError, ParseError) as error:
        raise HTTPException(502, "無法同步 YouTube 公開清單，已保留歷史場次。") from error
