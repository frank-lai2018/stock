"""K 棒型態選股，以及型態＋裸 K 決策。"""
from ..repositories import screen as repository
from ..strategies import patterns, price_action, swings
from .decision import decision_themes
from .errors import ServiceError
from .growth import fundamental_trends, passes
from .screen import attach_recent_eps, split_ids


def screen_pattern(pattern, limit):
    if pattern not in patterns.CATALOG:
        raise ServiceError(400, "未知型態")
    groups = {}
    for r in repository.month_bars():
        groups.setdefault(r["stock_id"], []).append(r)
    matches = [sid for sid, bars in groups.items() if pattern in patterns.detect(bars)]
    if not matches:
        return {"pattern": pattern, "name": patterns.CATALOG[pattern][0], "count": 0, "items": []}
    snap = repository.pattern_snapshots(matches, max(1, min(int(limit), 300)))
    attach_recent_eps(snap)                           # 近 4 季 EPS（供前端「每季 EPS >」過濾）
    decision_themes.attach_item_themes(snap)
    return {"pattern": pattern, "name": patterns.CATALOG[pattern][0], "count": len(snap), "items": snap}


def _chart_pattern(bars, requested, recent):
    """找近期已確認突破的多方波段型態；requested=any 時依既有優先序取第一個。"""
    if not requested:
        return None
    bull_keys = swings.BULL_KEYS
    if requested == "any":
        keys = bull_keys
    elif requested in bull_keys:
        keys = [requested]
    else:
        raise ServiceError(400, f"未知多方型態：{requested}")
    for key in keys:
        breakout = swings.ALL[key](bars, recent=recent)
        if breakout and breakout.get("dir") != "bear":
            return {"key": key, "name": swings.PATTERN_NAMES[key], "breakout": breakout}
    return None


def screen_price_action(*, security_type="stock", min_amt=20000000, lookback=5, expiry=5, limit=300,
                        chart_pattern="", pattern_recent=10, eps_min=None, revenue_month_streak=0,
                        revenue_quarter_streak=0, gross_margin_quarter_streak=0, stock_id="", stock_ids=""):
    """型態＋裸 K 決策；參數說明見 routers/patterns.py。"""
    sid = stock_id.strip().upper()
    picked = [sid] if sid else split_ids(stock_ids)
    snap = {r["stock_id"]: r for r in repository.price_action_snapshots(
        picked, security_type, max(0, int(min_amt)), None if eps_min is None else float(eps_min))}
    if not snap:
        if sid:
            raise ServiceError(404, f"找不到股票代號：{sid}")
        return {"count": 0, "as_of": None, "summary": {}, "items": []}
    trends = fundamental_trends(list(snap))
    month_n = 0 if picked else max(0, min(int(revenue_month_streak), 6))
    quarter_n = 0 if picked else max(0, min(int(revenue_quarter_streak), 4))
    margin_n = 0 if picked else max(0, min(int(gross_margin_quarter_streak), 4))
    snap = {code: {**dict(row), "fundamental_trend": trends.get(code, {})}
            for code, row in snap.items() if passes(trends.get(code), month_n, quarter_n, margin_n)}
    if not snap:
        return {"count": 0, "as_of": None, "summary": {}, "items": []}
    grouped = {}
    for row in repository.price_action_bars(list(snap)):
        grouped.setdefault(row["stock_id"], []).append(row)
    out = []
    pat_recent = max(1, min(int(pattern_recent), 25))
    for code, bars in grouped.items():
        chart = _chart_pattern(bars, "any" if picked else chart_pattern, pat_recent)
        if chart_pattern and not picked and not chart:
            continue
        decision = price_action.analyze(bars, max(1, min(int(lookback), 10)), max(1, min(int(expiry), 10)))
        if decision:
            row = {**dict(snap[code]), "decision": decision}
            if chart:
                row.update({"chart_pattern": chart["key"], "chart_pattern_name": chart["name"],
                            "chart_breakout": chart["breakout"]})
            out.append(row)
    cr = {"priority": 3, "waiting": 2, "watch": 1, "skip": 0}
    out.sort(key=lambda r: (cr[r["decision"]["conclusion"]], r["decision"]["score"],
                            r.get("amt20") or 0), reverse=True)
    out = out[:max(1, min(int(limit), 500))]
    decision_themes.attach_item_themes(out)
    summary = {k: sum(1 for r in out if r["decision"]["conclusion"] == k)
               for k in ("priority", "waiting", "watch", "skip")}
    first_snap = next(iter(snap.values()), {})
    as_of_date = out[0].get("as_of_date") if out else first_snap.get("as_of_date")
    as_of = as_of_date.isoformat() if as_of_date else None
    response = {"count": len(out), "as_of": as_of, "summary": summary,
            "method": "型態＋裸K規則評分 v1；裸K分數只使用 OHLC，波段型態與基本面為獨立過濾層",
            "items": out}
    if stock_id.strip():
        response["analysis"] = {
            "stock_id": stock_id.strip().upper(), "matched": bool(out),
            "reason": None if out else f"近 {max(1, min(int(lookback), 10))} 根 K 棒沒有可評估的裸 K 訊號",
        }
    return response
