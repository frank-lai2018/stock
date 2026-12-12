"""Agent API：GET 只讀狀態，只有明確 POST 才會執行。"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, StrictBool, model_validator

from .research import ResearchError
from .service import AgentRunner

router = APIRouter(prefix="/api/agent", tags=["agent"])
runner = AgentRunner()


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    use_ai: StrictBool = False
    search_news: StrictBool = True
    refresh_news: StrictBool = False

    @model_validator(mode="after")
    def valid_refresh(self):
        if self.refresh_news and not (self.use_ai and self.search_news):
            raise ValueError("重新搜尋新聞須同時啟用 AI 與新聞搜尋")
        return self


@router.get("/status")
def agent_status():
    return runner.status()


@router.post("/run", status_code=202)
def run_agent(request: RunRequest):
    try:
        return runner.start(use_ai=request.use_ai, search_news=request.search_news, refresh_news=request.refresh_news)
    except ResearchError as exc:
        raise HTTPException(409, str(exc)) from None
