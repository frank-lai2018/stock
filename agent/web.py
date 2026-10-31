"""Agent API：GET 只讀狀態，只有明確 POST 才會執行。"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, StrictBool

from .research import ResearchError
from .service import AgentRunner

router = APIRouter(prefix="/api/agent", tags=["agent"])
runner = AgentRunner()


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    use_ai: StrictBool = False


@router.get("/status")
def agent_status():
    return runner.status()


@router.post("/run", status_code=202)
def run_agent(request: RunRequest):
    try:
        return runner.start(use_ai=request.use_ai)
    except ResearchError as exc:
        raise HTTPException(409, str(exc)) from None
