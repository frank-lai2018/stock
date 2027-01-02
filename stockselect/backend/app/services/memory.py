"""記憶體報價頁：報價走勢、相關台股，以及匯入和線上更新。報價的格式和驗證見 memory_quotes.py。"""
from datetime import datetime

import stock_paths

from ..repositories import memory_quotes as repository
from ..repositories import stock as stocks
from . import memory_fetch
from . import memory_quotes as quotes
from .errors import ServiceError

SETUP = "請先在專案根目錄執行 stockselect/backend/memory_admin.py init，並確認資料庫權限"


def _market(today):
    tables = repository.tables()
    items = {code: dict(code=code, role=role, history=[]) for code, role in quotes.ROLES.items()}
    ids = list(items)
    if tables["stock"]:
        for code, name in stocks.names(ids).items():
            items[code]["name"] = name
    if tables["revenue"]:
        for row in repository.monthly_revenue(ids, today):
            items[row.pop("stock_id")].update(row)
    dates = []
    if tables["prices"]:
        dates = repository.last_trading_days(today)
        for row in repository.prices(ids, today):
            s = items[row["stock_id"]]
            s["close"] = row["close"]
            s["history"].append([row["trade_date"], row["adj_close"] or row["close"]])
    if tables["inst"] and len(dates) == 5:
        for row in repository.inst_flows(ids, dates):
            items[row.pop("stock_id")].update(row)
    return {"stocks": items, "dates": dates, "missing": [k for k, v in tables.items() if not v]}


def dashboard():
    today = datetime.now(quotes.TAIPEI).date()
    ready = repository.storage_ready()
    history = []
    if ready:
        try:
            history = repository.history()
        except repository.NOT_READY:
            raise ServiceError(503, SETUP) from None
    return {"today": today, "setup": None if ready else SETUP, "history": history,
            "auto_fetch": stock_paths.MEMORY_AUTO_FETCH,
            "groups": [dict(name=name, specs=specs, codes=codes) for name, specs, codes in quotes.GROUPS],
            "fields": quotes.FIELDS[:-1], **_market(today)}


def upload(content, preview):
    try:
        return quotes.save(quotes.parse_csv(content), preview)
    except ValueError as exc:
        raise ServiceError(422, str(exc)) from None
    except repository.NOT_READY:
        raise ServiceError(503, SETUP) from None


def scan():
    if not repository.storage_ready():
        raise ServiceError(503, SETUP)
    return quotes.scan()


def fetch_online(mode, preview, allow_source_switch):
    if not repository.storage_ready():
        raise ServiceError(503, SETUP)
    try:
        return memory_fetch.sync_online(
            mode,
            preview=preview,
            allow_source_switch=allow_source_switch,
        )
    except ValueError as exc:
        raise ServiceError(422, str(exc)) from None
    except repository.NOT_READY:
        raise ServiceError(503, SETUP) from None
