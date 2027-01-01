"""K 線手繪圖形：存取、座標檢查，以及手繪線警報。"""
from datetime import datetime, timezone

from ..repositories import drawings as repository
from ..repositories import stock as stocks
from .errors import ServiceError

# 允許的畫線工具（klinecharts 內建 overlay 名稱），擋掉亂塞的字串
TOOLS = {
    "rayLine", "segment", "straightLine", "horizontalStraightLine", "horizontalRayLine",
    "horizontalSegment", "verticalStraightLine", "priceChannelLine", "parallelStraightLine",
    "fibonacciLine", "priceLine", "rect", "circle", "simpleAnnotation",
}
PERIODS = {"D", "W", "M"}

TOOL_NAME = {"rayLine": "趨勢線", "segment": "線段", "straightLine": "直線",
             "horizontalStraightLine": "水平線", "horizontalRayLine": "水平射線",
             "horizontalSegment": "水平線段", "priceChannelLine": "平行通道",
             "parallelStraightLine": "平行線", "fibonacciLine": "費波南希", "priceLine": "價格線"}
FLAT_TOOLS = {"horizontalStraightLine", "horizontalRayLine", "horizontalSegment", "priceLine"}


def _clean_points(points):
    """只留 timestamp/value 兩個數值欄（dataIndex 依資料而變，不存）。"""
    out = []
    for p in points or []:
        ts, v = p.get("timestamp"), p.get("value")
        if ts is None or v is None:
            continue
        out.append({"timestamp": int(ts), "value": float(v)})
    if not out:
        raise ServiceError(400, "points 至少要有一個含 timestamp/value 的點")
    return out


def _period(period):
    return period if period in PERIODS else "D"


def _ms(d):
    """交易日 → 毫秒 timestamp（與前端 klinecharts 存的 points 同基準：UTC 當日零時）。"""
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)


def _bars(stock_id, period, adj, n=2):
    """該股在此週期／還原設定下最近 n 根 K 棒的 (日期, 收盤)，由舊到新。"""
    unit = None if period == "D" else {"W": "week", "M": "month"}.get(period, "week")
    return [(r["trade_date"], float(r["close"])) for r in stocks.closes(stock_id, unit, n, adj)
            if r["close"] is not None]


def _line_at(pts, tool, ts):
    """線在時間 ts 的價位；工具的有效範圍外回 None（線段畫完就結束、射線不往回延伸）。"""
    ps = [(p.get("timestamp"), p.get("value")) for p in (pts or [])
          if p.get("timestamp") is not None and p.get("value") is not None]
    if not ps:
        return None
    if tool in FLAT_TOOLS:
        return float(ps[0][1])
    if len(ps) < 2:
        return None
    (t0, v0), (t1, v1) = ps[0], ps[1]
    if t1 == t0:
        return None
    if tool == "segment" and not (min(t0, t1) <= ts <= max(t0, t1)):
        return None                                   # 線段只在兩點之間有效
    if tool == "rayLine" and ts < min(t0, t1):
        return None                                   # 射線不往起點左邊延伸
    return float(v0) + (float(v1) - float(v0)) / (t1 - t0) * (ts - t0)


def _values_at(d, ts):
    """回傳 [(子線名, 價位)]；平行通道有主軌+平行軌，其餘一條。"""
    tool, pts = d["tool"], d.get("points") or []
    base = _line_at(pts, tool, ts)
    if base is None:
        return []
    if tool in ("priceChannelLine", "parallelStraightLine") and len(pts) >= 3:
        anchor = _line_at(pts, tool, pts[2].get("timestamp"))
        if anchor is not None and pts[2].get("value") is not None:
            return [("主軌", base), ("平行軌", base + float(pts[2]["value"]) - anchor)]
    return [("", base)]


def alerts(band):
    repository.ensure_tables()
    rows = repository.for_alerts()
    if not rows:
        return {"count": 0, "as_of": None, "items": []}
    names = stocks.names(sorted({r["stock_id"] for r in rows}))
    cache, out, as_of = {}, [], None
    for d in rows:
        key = (d["stock_id"], d["period"], d["adj"])
        if key not in cache:
            cache[key] = _bars(*key)
        bars = cache[key]
        if len(bars) < 2:
            continue
        (pd_, pc), (cd, cc) = bars[-2], bars[-1]
        if d["period"] == "D" and (as_of is None or cd.isoformat() > as_of):
            as_of = cd.isoformat()
        cur = _values_at(d, _ms(cd))
        prev = dict(_values_at(d, _ms(pd_)))
        for label, line in cur:
            pline = prev.get(label)
            sig = None
            if pline is not None:
                if pc >= pline and cc < line:
                    sig = "break_down"
                elif pc <= pline and cc > line:
                    sig = "break_up"
            gap = cc / line - 1 if line else None
            if sig is None and gap is not None and abs(gap) <= band:
                sig = "near"
            if not sig:
                continue
            slope = (line - pline) if pline is not None else 0
            kind = ("水平線" if d["tool"] in FLAT_TOOLS else
                    "上升趨勢線" if slope > 0 else "下降趨勢線" if slope < 0 else "水平趨勢線")
            out.append({
                "id": d["id"], "stock_id": d["stock_id"], "name": names.get(d["stock_id"], d["stock_id"]),
                "period": d["period"], "adj": d["adj"], "tool": d["tool"],
                "tool_name": TOOL_NAME.get(d["tool"], d["tool"]) + (f"·{label}" if label else ""),
                "kind": kind, "note": d.get("note"),
                "date": cd.isoformat(), "close": round(cc, 2), "line": round(line, 2),
                "gap": round(gap, 4) if gap is not None else None,
                "signal": sig,
                "text": _alert_text(sig, kind, gap),
            })
    order = {"break_down": 0, "break_up": 1, "near": 2}
    out.sort(key=lambda x: (order[x["signal"]], abs(x["gap"] or 0)))
    return {"count": len(out), "as_of": as_of, "items": out}


def _alert_text(sig, kind, gap):
    if sig == "break_down":
        return f"跌破{kind}" + ("（支撐失守）" if kind == "上升趨勢線" else "")
    if sig == "break_up":
        return f"站上{kind}" + ("（壓力突破）" if kind == "下降趨勢線" else "")
    side = "上方" if (gap or 0) >= 0 else "下方"
    return f"逼近{kind}（在線{side} {abs(gap or 0) * 100:.1f}%）"


def drawings(stock_id, period, adj):
    repository.ensure_tables()
    rows = repository.drawings(stock_id, _period(period), adj)
    return {"count": len(rows), "items": rows}


def add_drawing(stock_id, period, adj, tool, points, styles, note):
    repository.ensure_tables()
    sid = (stock_id or "").strip()
    if not sid:
        raise ServiceError(400, "缺少 stock_id")
    if tool not in TOOLS:
        raise ServiceError(400, f"不支援的畫線工具：{tool}")
    return {"ok": True, "id": repository.add(sid, _period(period), adj, tool, _clean_points(points), styles, note)}


def update_drawing(drawing_id, points, styles, note):
    repository.ensure_tables()
    if points is not None:
        points = _clean_points(points)
    if points is None and styles is None and note is None:
        return {"ok": True, "updated": 0}
    n = repository.update(drawing_id, points, styles, note)
    if not n:
        raise ServiceError(404, "查無此手繪")
    return {"ok": True, "updated": n}


def delete_drawing(drawing_id):
    repository.ensure_tables()
    return {"ok": True, "deleted": repository.delete(drawing_id)}


def clear_drawings(stock_id, period, adj):
    repository.ensure_tables()
    return {"ok": True, "deleted": repository.clear(stock_id, _period(period), adj)}
