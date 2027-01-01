"""記憶體報價與相關台股。所有日期按台北時間。"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from psycopg2 import errors

from .. import auth, db
from ..services import memory_fetch, memory_quotes as quotes
import stock_paths

router = APIRouter(prefix="/api/memory", tags=["memory"])
SETUP = "請先在專案根目錄執行 stockselect/backend/memory_admin.py init，並確認資料庫權限"


def storage_ready():
    return bool(db.query("SELECT to_regclass('public.memory_quote') AS t")[0]["t"])


def market(today):
    tables = db.query("""SELECT to_regclass('public.stock') AS stock,
        to_regclass('public.price_daily') AS prices, to_regclass('public.inst_trades') AS inst,
        to_regclass('public.monthly_revenue') AS revenue""")[0]
    stocks = {code: dict(code=code, role=role, history=[]) for code, role in quotes.ROLES.items()}
    params = {"ids": list(stocks), "today": today}
    if tables["stock"]:
        for row in db.query("SELECT stock_id,name FROM stock WHERE stock_id=ANY(%(ids)s)", params):
            stocks[row["stock_id"]]["name"] = row["name"]
    if tables["revenue"]:
        for row in db.query("""SELECT DISTINCT ON (stock_id) stock_id,revenue_month,revenue,yoy_pct
            FROM monthly_revenue WHERE stock_id=ANY(%(ids)s)
            AND coalesce(available_date, (revenue_month + interval '1 month 9 days')::date) <= %(today)s
            ORDER BY stock_id, revenue_month DESC""", params):
            stocks[row.pop("stock_id")].update(row)
    dates = []
    if tables["prices"]:
        dates = [r["d"] for r in db.query("""SELECT DISTINCT trade_date AS d FROM price_daily
            WHERE trade_date <= %(today)s ORDER BY d DESC LIMIT 5""", params)]
        for row in db.query("""SELECT stock_id,trade_date,close,adj_close FROM price_daily
            WHERE stock_id=ANY(%(ids)s) AND close>0
            AND trade_date BETWEEN %(today)s - interval '3 years 1 month' AND %(today)s
            ORDER BY stock_id,trade_date""", params):
            s = stocks[row["stock_id"]]
            s["close"] = row["close"]
            s["history"].append([row["trade_date"], row["adj_close"] or row["close"]])
    if tables["inst"] and len(dates) == 5:
        for row in db.query("""SELECT stock_id, count(*) AS days,
            CASE WHEN count(trust_net)=5 THEN sum(trust_net)/1000.0 END AS trust,
            CASE WHEN count(foreign_net)=5 THEN sum(foreign_net)/1000.0 END AS foreign_net,
            CASE WHEN count(dealer_self_net+dealer_hedge_net)=5
                 THEN sum(dealer_self_net+dealer_hedge_net)/1000.0 END AS dealer
            FROM inst_trades WHERE stock_id=ANY(%(ids)s) AND trade_date=ANY(%(dates)s)
            GROUP BY stock_id""", {**params, "dates": dates}):
            stocks[row.pop("stock_id")].update(row)
    return {"stocks": stocks, "dates": dates, "missing": [k for k, v in tables.items() if not v]}


@router.get("")
def dashboard():
    today = datetime.now(quotes.TAIPEI).date()
    ready = storage_ready()
    history = []
    if ready:
        try:
            # 同一報價日只畫最後一次公布的版本。完整版本留給備份與稽核。
            history = db.query("""SELECT DISTINCT ON (series,kind,quoted_on)
                series, kind, quoted_on AS day, usd, source, url, note,
                to_char(published_at, CASE WHEN date_only THEN 'YYYY-MM-DD'
                    ELSE 'YYYY-MM-DD HH24:MI' END) AS published
                FROM public.memory_quote
                WHERE published_at <= (now() AT TIME ZONE 'Asia/Taipei')
                ORDER BY series,kind,quoted_on,published_at DESC""")
        except errors.InsufficientPrivilege:
            raise HTTPException(503, SETUP) from None
    return {"today": today, "setup": None if ready else SETUP, "history": history,
            "auto_fetch": stock_paths.MEMORY_AUTO_FETCH,
            "groups": [dict(name=name, specs=specs, codes=codes) for name, specs, codes in quotes.GROUPS],
            "fields": quotes.FIELDS[:-1], **market(today)}


class Upload(BaseModel):
    content: str = Field(min_length=1, max_length=8_000_000)
    preview: bool = True


@router.post("/import")
def upload(body: Upload, user: dict = Depends(auth.require_admin)):
    try:
        return quotes.save(quotes.parse_csv(body.content), body.preview)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except (errors.UndefinedTable, errors.InsufficientPrivilege):
        raise HTTPException(503, SETUP) from None


@router.post("/scan")
def scan(user: dict = Depends(auth.require_admin)):
    if not storage_ready():
        raise HTTPException(503, SETUP)
    return quotes.scan()


class FetchOnline(BaseModel):
    mode: str = Field(default="all", pattern="^(all|api|web)$")
    preview: bool = False
    allow_source_switch: bool = False


@router.post("/fetch")
def fetch_online(body: FetchOnline, user: dict = Depends(auth.require_admin)):
    if not storage_ready():
        raise HTTPException(503, SETUP)
    try:
        return memory_fetch.sync_online(
            body.mode,
            preview=body.preview,
            allow_source_switch=body.allow_source_switch,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except (errors.UndefinedTable, errors.InsufficientPrivilege):
        raise HTTPException(503, SETUP) from None
