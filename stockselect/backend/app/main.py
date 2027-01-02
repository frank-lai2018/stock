from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import CORS_ORIGINS
from .routers import lin_streams, lin_screener
from .routers import broker_flow, brooks, memory
from .routers import active_etf, agent, auth, decision, drawings, drill, line, market, patterns, portfolio, screen, stock, themes, watchlist, weekly, strategy_lab
from .services.errors import ServiceError

app = FastAPI(title="stockselect API", description="台股選股系統後端（讀 twstock）", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(active_etf.router)
# 只掛載手動入口；Agent 不會隨應用啟動或一般查詢執行。
app.include_router(agent.router)
app.include_router(strategy_lab.router)
app.include_router(lin_streams.router)
app.include_router(lin_screener.router)
app.include_router(brooks.router)
app.include_router(decision.router)
app.include_router(broker_flow.router)
app.include_router(drawings.router)
app.include_router(drill.router)
app.include_router(line.router)
app.include_router(market.router)
app.include_router(memory.router)
app.include_router(patterns.router)
app.include_router(portfolio.router)
app.include_router(screen.router)
app.include_router(stock.router)
app.include_router(themes.router)
app.include_router(watchlist.router)
app.include_router(weekly.router)


@app.exception_handler(ServiceError)
def service_error(request, error):
    return JSONResponse({"detail": error.detail}, error.status)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/health/data")
def data_health():
    from .services import pipeline_health
    return pipeline_health.status()
