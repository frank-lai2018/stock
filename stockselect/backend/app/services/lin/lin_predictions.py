"""強哥公開買進對帳。名單逐日封存，扣訊單可撤銷，評分依交易日重算。"""
import csv
import json
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ...paths import BACKEND_DIR
from ...repositories import lin as repository
from .lin_streams import TZ

ROOT = BACKEND_DIR
HISTORY = ROOT / "research/lin_round49/slips.csv"
START = "2026-12-25"
TARGET = 20
METHODS = {"pocket": "熟股口袋", "leader": "獨立新股", "no_chips": "研究原排名"}
# 標過與否以買進前一交易日晚上為準，和第 74 至 98 輪相同。熟股、新股名單各只收其中一種。
GROUPS = {"titled": "標題標過", "fresh": "從沒標過"}
ONLY = {"pocket": "titled", "leader": "fresh"}
PAST = {"titled": (43, 69), "fresh": (5, 33)}   # 第 97 輪：研究原排名在歷史 102 筆的命中與筆數


class Slip(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    stock: str = Field(pattern=r"^[1-9][0-9]{3}$")
    day: date
    shown: date
    act: Literal["buy", "add"]
    video: str = Field(pattern=r"^[a-zA-Z0-9_-]{11}$")
    second: int = Field(ge=0, le=86400)


def freeze(days, groups, recorded, genuine, warning="", *, context=None):
    if set(groups) != set(METHODS):
        raise ValueError("三份榜單未齊")
    for group in groups.values():
        if not 0 < len(group) <= 20 or len({r["stock"] for r in group}) != len(group):
            raise ValueError("榜單缺資料或代號重複")
    with repository.predictions() as con:
        repository.add_sessions(con, days)
        inserted = repository.add_snapshot(con, days[-1], recorded.isoformat(timespec="seconds"), int(genuine),
                                           json.dumps(groups, ensure_ascii=False, allow_nan=False), warning)
        if inserted and context is not None:
            for key, rows in groups.items():
                if not {item["stock"] for item in rows}.issubset(context["pools"][key]):
                    raise ValueError("封存名單與候選範圍不一致")
            if "quota" in context:
                quota = context["quota"]
                pool = set(context["pools"]["no_chips"])
                codes = {item["stock"] for item in quota}
                if len(quota) != min(20, len(pool)) or len(codes) != len(quota) or not codes <= pool:
                    raise ValueError("12＋4＋4 檔數或候選範圍不一致")
            repository.add_context(con, days[-1], json.dumps(context))
        return inserted


def add(slip, author):
    now = datetime.now(TZ)
    if not START <= slip.shown.isoformat() <= now.date().isoformat() or slip.day > slip.shown:
        raise ValueError("首次公開日須自 2026-12-25 起、不得晚於今天或早於買進日")
    with repository.predictions("BEGIN IMMEDIATE") as con:
        if not repository.has_session(con, slip.day.isoformat()):
            raise ValueError("買進日不在已更新的交易日中，請確認日期或等盤後更新")
        if not repository.add_slip(con, slip.day.isoformat(), slip.stock, slip.act, slip.shown.isoformat(),
                                   slip.video, slip.second, now.isoformat(), str(author)):
            raise ValueError("同股同日已登錄，重播不需再登錄")


def void(slip_id, author):
    if not repository.void_slip(slip_id, datetime.now(TZ).isoformat(), str(author)):
        raise ValueError("找不到此筆有效登錄")


def history():
    with HISTORY.open(encoding="utf-8-sig") as f:
        return [(r["day"], r["stock"]) for r in csv.DictReader(f) if r["act"] in ("buy", "add")]


def titled(day):
    """到這個交易日晚上為止，直播標題標過的股票。"""
    import pandas as pd
    from .lin_new_watchlist import seen_stocks
    return seen_stocks(pd.Timestamp(day))[0]


def rate(hits, total):
    return round(100 * hits / total, 1) if total else None


def report(asof=None):
    with repository.predictions("BEGIN") as con:
        days = repository.sessions(con)
        archived = repository.snapshots(con)
        selected = asof or (archived[0]["day"] if archived else None)
        slips = repository.slips(con)
        idx = {day: i for i, day in enumerate(days)}
        previous = {days[idx[r["day"]]-1] for r in slips if idx.get(r["day"], 0)}
        previous.add(selected)
        ranks, contexts = {}, {}
        for day in previous:
            row = repository.snapshot(con, day)
            if row:
                ranks[day] = json.loads(row[0])
                if row[1]:
                    contexts[day] = json.loads(row[1])

    flags = {a["day"]: bool(a["genuine"]) for a in archived}
    counts = {g: dict.fromkeys(METHODS, 0) for g in GROUPS}
    totals = dict.fromkeys(GROUPS, 0)
    paired = dict(total=0, hits=0, base=0, added=0, lost=0)
    named = {}
    last = {}
    # Include pre-cutoff buys so a repeat across the boundary cannot count as new.
    events = [(day, stock, None) for day, stock in history()]
    events.extend((r["day"], r["stock"], r) for r in slips)
    for day, stock, r in sorted(events, key=lambda e: (e[0], e[1])):
        if day not in idx:
            continue
        i = idx[day]
        repeat = i - last.get(stock, -100) <= 5
        if not repeat:
            last[stock] = i
        if not r:
            continue
        before = days[i - 1] if i else None
        status = ("repeat" if repeat else "missing" if before not in ranks else
                  "genuine" if flags[before] else "late")
        positions = {k: next((j for j, item in enumerate(group, 1) if item["stock"] == stock), None)
                     for k, group in ranks.get(before, {}).items()}
        context = contexts.get(before)
        if before in ranks and before not in named:
            named[before] = set(context["titled"]) if context else titled(before)
        group = ("titled" if stock in named[before] else "fresh") if before in named else None
        eligible = {k: stock in pool for k, pool in context["pools"].items()} if context else {}
        r.update(before=before, status=status, positions=positions, group=group,
                 reconstructed=before in ranks and context is None, eligible=eligible)
        if status == "genuine":
            totals[group] += 1
            for k, pos in positions.items():
                counts[group][k] += int(pos is not None)
        if context and context.get("quota"):
            positions["quota"] = next((i for i, item in enumerate(context["quota"], 1)
                                       if item["stock"] == stock), None)
            eligible["quota"] = eligible["no_chips"]
            if status == "genuine":
                hit = positions["quota"] is not None
                base = positions["no_chips"] is not None
                paired["total"] += 1
                paired["hits"] += hit
                paired["base"] += base
                paired["added"] += hit and not base
                paired["lost"] += base and not hit
    paired["rate"] = rate(paired["hits"], paired["total"])
    paired["rows"] = contexts.get(selected, {}).get("quota", [])
    total = sum(totals.values())
    hits = {k: sum(c[k] for c in counts.values()) for k in METHODS}
    return dict(days=days[::-1], archived=archived, selected=selected, ranks=ranks.get(selected, {}),
                slips=slips[::-1], total=total, target=TARGET, quota=paired,
                methods=[dict(id=k, name=v, hits=hits[k], rate=rate(hits[k], total)) for k, v in METHODS.items()],
                groups=[dict(id=g, name=name, total=totals[g],
                             past=dict(hits=PAST[g][0], total=PAST[g][1], rate=rate(*PAST[g])),
                             methods={k: dict(hits=counts[g][k], rate=rate(counts[g][k], totals[g]),
                                              covered=ONLY.get(k, g) == g) for k in METHODS})
                        for g, name in GROUPS.items()])
