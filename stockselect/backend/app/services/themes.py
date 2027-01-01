"""族群：熱度排行、輪動熱力圖、成分明細，以及美台題材對照。說明見 族群分類設計.md、美台題材對照.md。"""
from datetime import timedelta
from statistics import median

from ..repositories import themes as repository
from .errors import ServiceError

AETF_DAYS = 5                 # 主動 ETF 淨買：最近幾個持股日


def _aetf_by_theme(codes, ds):
    """{族群代碼: 主動 ETF 近 N 個持股日的淨買}：成分股（同 members：含子節點）的實際買賣金額加總（amount＝股數變化
    × 收盤價），另附主動調整金額（扣掉申購贖回的等比例增減）、淨買／淨賣檔數、占成分股同期成交額的比例。"""
    if not codes or not ds:
        return {}
    return {r["code"]: r for r in repository.etf_net_by_theme(codes, ds)}


def ranking(layer, limit):
    ds = repository.dates(6)
    if not ds:
        return {"as_of": None, "prev": None, "rows": [], "aetf_dates": []}
    as_of, prev = ds[0], ds[-1]
    rows = repository.ranking(as_of, prev, layer, limit)
    fds = repository.etf_flow_dates(AETF_DAYS)
    aetf = _aetf_by_theme([r["code"] for r in rows], fds)
    for r in rows:
        a = aetf.get(r["code"]) or {}
        for k in ("aetf_net", "aetf_active", "aetf_n_buy", "aetf_n_sell", "aetf_ratio"):
            r[k] = a.get(k)
    return {"as_of": as_of.isoformat(), "prev": prev.isoformat(), "rows": rows,
            "aetf_dates": [d.isoformat() for d in sorted(fds)]}


_METRICS = {"heat_score", "heat_rank", "ret_5d", "ret_20d", "breadth_ma20"}


def heatmap(layer, days, top, metric):
    if metric not in _METRICS:
        raise ServiceError(400, f"metric 只接受 {sorted(_METRICS)}")
    ds = repository.dates(days)
    if not ds:
        return {"dates": [], "themes": [], "cells": []}
    themes = repository.hottest(ds[0], layer, top)
    ids = [t["theme_id"] for t in themes]
    vals = repository.metric_values(metric, ids, ds[-1]) if ids else []
    dates = sorted(ds)
    xi = {d: i for i, d in enumerate(dates)}
    yi = {t["theme_id"]: i for i, t in enumerate(themes)}
    cells = [[xi[v["trade_date"]], yi[v["theme_id"]], None if v["v"] is None else float(v["v"])]
             for v in vals if v["trade_date"] in xi]
    return {"dates": [d.isoformat() for d in dates],
            "themes": [{"code": t["code"], "name": t["name"]} for t in themes],
            "metric": metric, "cells": cells}


def members(code):
    meta = repository.theme(code)
    if not meta:
        raise ServiceError(404, f"找不到族群 {code}")
    m = meta[0]
    ds = repository.dates(1)
    daily = repository.daily(m["theme_id"], ds[0]) if ds else []
    rows = repository.members(code)
    # 領頭羊＝可比較母體中 20 日報酬前 3；落後補漲＝低於族群中位數但仍站上季線
    live = [r for r in rows if r["in_universe"] and r["ret_20d"] is not None]   # rows 已依 20 日報酬排序
    live_ids = {r["stock_id"] for r in live}
    rets = sorted(float(r["ret_20d"]) for r in live)
    med = rets[len(rets) // 2] if rets else None
    leaders = {r["stock_id"] for r in live[:3]}
    for r in rows:
        r["tag"] = None
        if r["stock_id"] in leaders:
            r["tag"] = "leader"
        elif med is not None and r["stock_id"] in live_ids and float(r["ret_20d"]) < med and r["above_ma60"]:
            r["tag"] = "laggard"
    fds = repository.etf_flow_dates(AETF_DAYS)           # 主動 ETF 近 5 個持股日的淨買（實際買賣／主動調整金額）
    ff = {x["stock_id"]: x for x in repository.etf_net_by_stock([r["stock_id"] for r in rows], fds)} if fds and rows else {}
    for r in rows:
        a = ff.get(r["stock_id"]) or {}
        r["aetf_net"], r["aetf_active"] = a.get("aetf_net"), a.get("aetf_active")
    return {"code": m["code"], "name": m["name"], "layer": m["layer"], "keywords": m["keywords"],
            "note": m["note"], "as_of": ds[0].isoformat() if ds else None,
            "daily": daily[0] if daily else None, "median_ret_20d": med, "rows": rows,
            "aetf": _aetf_by_theme([m["code"]], fds).get(m["code"]), "aetf_dates": [d.isoformat() for d in sorted(fds)]}


def today(top, picks):
    r3 = ranking(layer=3, limit=top)
    r2 = ranking(layer=2, limit=3)
    brief = lambda r: {"stock_id": r["stock_id"], "name": r["name"], "ret_20d": r["ret_20d"]}   # noqa: E731
    spotlight = []
    for row in r3["rows"][:picks]:
        m = members(row["code"])
        spotlight.append({
            "code": row["code"], "name": row["name"],
            "leaders": [brief(x) for x in m["rows"] if x["tag"] == "leader"],
            "laggards": [brief(x) for x in reversed(m["rows"]) if x["tag"] == "laggard"][:3],   # 最落後的在前
        })
    return {"as_of": r3["as_of"], "prev": r3["prev"], "rows": r3["rows"],
            "nodes": r2["rows"], "spotlight": spotlight}


# ── 美台題材對照（說明見 美台題材對照.md）────────────────────────────────────────────
# 資料：fetch_us_prices.py／build_us_theme_daily.py 每晚產生；跟隨度由 analyze_us_tw_themes.py 寫入 us_theme_follow。
US_INDICATORS = [("SPY", "S&P 500"), ("QQQ", "Nasdaq 100"), ("^SOX", "費城半導體"), ("TSM", "台積電 ADR")]


def _f(v):
    return None if v is None else float(v)


def _us_returns(symbols, as_of):
    """{代號: {ret_1d, ret_5d, ret_20d}}：截至 as_of 的還原價報酬；最新一筆不是 as_of（那天沒抓到）就不算。"""
    out = {}
    for r in repository.us_closes(sorted(symbols), as_of):
        c = [float(v) for v in r["c"]] if r["last"] == as_of else []
        ret = lambda k: c[0] / c[k] - 1 if len(c) > k and c[k] else None   # noqa: E731
        out[r["symbol"]] = {"ret_1d": ret(1), "ret_5d": ret(5), "ret_20d": ret(20)}
    return out


def us_compare():
    empty = {"us_date": None, "themes": [], "indicators": []}
    us_date = repository.us_date()
    ds = repository.dates(1) if us_date else []
    if not ds:
        return empty
    tw_date = ds[0]
    # 美股這一場之後的第一個台股交易日＝台股對它的反應；週末、連假或台股還沒收盤時是 None
    react_date = repository.first_date_after(us_date)
    rows = repository.us_compare(tw_date, react_date, us_date)
    members = repository.us_members()
    rets = _us_returns({m["symbol"] for m in members} | {s for s, _ in US_INDICATORS}, us_date)
    spy_1d = (rets.get("SPY") or {}).get("ret_1d")

    tw20 = [_f(r["tw_ret_20d"]) for r in rows if r["tw_ret_20d"] is not None]
    us20 = [_f(r["us_ret_20d"]) for r in rows if r["us_ret_20d"] is not None]
    tw_med, us_med = (median(tw20) if tw20 else None), (median(us20) if us20 else None)
    react_market = None
    if react_date:
        twse = repository.twse_closes(react_date)
        rr = [_f(r["react_ret"]) for r in rows if r["react_ret"] is not None]
        react_market = {
            "twse": (float(twse[0]["close"]) / float(twse[1]["close"]) - 1
                     if len(twse) == 2 and twse[0]["trade_date"] == react_date else None),
            "theme_median": median(rr) if rr else None,
        }

    by_theme = {}
    for m in members:
        by_theme.setdefault(m["theme_id"], []).append({"symbol": m["symbol"], "name": m["name"],
                                                       **rets.get(m["symbol"], {})})
    themes = []
    for r in rows:
        tw = None if r["tw_ret_20d"] is None else {
            "rank": r["tw_rank"], "ret_1d": _f(r["tw_ret_1d"]), "ret_5d": _f(r["tw_ret_5d"]),
            "ret_20d": _f(r["tw_ret_20d"])}
        us = None if r["us_ret_20d"] is None else {
            "rank": r["us_rank"], "n_members": r["us_members"], "ret_1d": _f(r["us_ret_1d"]),
            "ex_1d": (_f(r["us_ret_1d"]) - spy_1d) if r["us_ret_1d"] is not None and spy_1d is not None else None,
            "ret_5d": _f(r["us_ret_5d"]), "ret_20d": _f(r["us_ret_20d"]),
            "ex_5d": _f(r["us_ex_5d"]), "ex_20d": _f(r["us_ex_20d"])}
        if tw and us:
            quadrant = ("美強" if us["ret_20d"] > us_med else "美弱") + ("台強" if tw["ret_20d"] > tw_med else "台弱")
        else:
            quadrant = "美股無對應" if tw else None
        follow = None if r["label"] is None else {
            "label": r["label"], "corr_ex": _f(r["corr_ex"]), "t_partial_sox": _f(r["t_partial_sox"]),
            # 扣掉費半後專屬對照沒有多出資訊：看費半就夠
            "sox_only": r["label"] != "幾乎不跟" and (_f(r["t_partial_sox"]) or 0) < 2,
            "up_next": _f(r["up_next"]), "down_next": _f(r["down_next"]), "up_win": _f(r["up_win"])}
        themes.append({"theme_id": r["theme_id"], "code": r["code"], "name": r["name"], "quadrant": quadrant,
                       "tw": tw, "us": us, "react_ret": _f(r["react_ret"]), "follow": follow,
                       "members": by_theme.get(r["theme_id"], [])})
    meta = repository.follow_period()
    return {
        "us_date": us_date.isoformat(), "us_close_tw": (us_date + timedelta(days=1)).isoformat(),
        "tw_date": tw_date.isoformat(), "react_date": react_date.isoformat() if react_date else None,
        "react_market": react_market,
        "indicators": [{"symbol": s, "name": n, **rets.get(s, {})} for s, n in US_INDICATORS],
        "medians": {"tw_20d": tw_med, "us_20d": us_med},
        "follow_meta": meta if meta["computed_at"] else None,
        "themes": themes,
    }


def themes_of(stock_id):
    ds = repository.dates(1)
    return repository.of_stock(stock_id, ds[0] if ds else None)
