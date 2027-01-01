"""強勢股深度回檔轉強 v1。純研究訊號，不註冊到決策中心。"""
from collections import defaultdict
from itertools import groupby
import json
from math import isfinite

from ... import db, rules_version
from ...paths import BACKEND_DIR
from ...strategies import decision_center
from ..decision import research_results
from .lin_stream_replay import descending_break

VERSION = "deep-pullback-v1"
REPORT = BACKEND_DIR / "research" / "deep_pullback_v1.json"     # validate_deep_pullback.py 產生
LOOKBACK = 150
MIN_BARS = 61


def _levels(history, touch_day):
    """Only use pivots confirmed before either of the two possible touch days."""
    for i in range(2, len(history) - 2):
        bar = history[i]
        window = history[i-2:i+3]
        if bar["low"] == min(b["low"] for b in window):
            yield bar["low"], "日線前低"
        if (bar["high"] == max(b["high"] for b in window)
                and any(b["close"] > bar["high"] for b in history[i+3:])):
            yield bar["high"], "突破前高"
    def week(bar):
        return bar["trade_date"].isocalendar()[:2]

    weeks = [min(b["low"] for b in group) for key, group in groupby(history, key=week)
             if key < touch_day.isocalendar()[:2]]
    # Discard the possible partial first week.
    weeks = weeks[1:][-26:]
    for a, b, c in zip(weeks, weeks[1:], weeks[2:]):
        if a > b < c:
            yield b, "週線前低"


def detect(bars, rs, eps):
    """Ascending adjusted OHLC through signal close. Display support in current raw prices."""
    if (len(bars) < MIN_BARS or rs is None or not 90 <= rs <= 100
            or not eps or not isfinite(eps) or eps <= 0):
        return None
    bars = bars[-LOOKBACK:]
    prev, today = bars[-2:]
    peak = max((b["high"] or 0 for b in bars[-21:-1]))
    if not peak or not prev["close"] or not today["close"]:
        return None
    if not peak * .65 <= prev["close"] <= peak * .85 or today["close"] <= prev["close"]:
        return None
    amount = sum(b["amount"] or 0 for b in bars[-20:]) / 20
    if amount < 20_000_000 or not today.get("raw_close") or today["raw_close"] <= 0:
        return None
    if any(not b[k] or b[k] <= 0 or not isfinite(b[k])
           for b in bars for k in ("open", "high", "low", "close")):
        return None
    if not all(b["volume"] and b["volume"] > 0 for b in bars[-6:]):
        return None
    close = today["close"]
    reasons = []
    if close > today["open"]:
        reasons.append("紅K")
    spread = today["high"] - today["low"]
    if spread > 0 and min(close, today["open"]) - today["low"] >= spread * .4:
        reasons.append("長下影")
    if today["volume"] <= .8 * sum(b["volume"] for b in bars[-6:-1]) / 5:
        reasons.append("量縮")
    if descending_break(bars):
        reasons.append("突破下降線")
    if not reasons:
        return None
    low = min(prev["low"], today["low"])
    levels = [(abs(low / p - 1), p, label) for p, label in _levels(bars[:-2], prev["trade_date"])
              if p * .97 <= low <= p * 1.03 and close >= p]
    if not levels:
        return None
    _, level, kind = min(levels)
    return dict(support=round(level * today["raw_close"] / close, 2), kind=kind,
                pullback_pct=round((1 - prev["close"] / peak) * 100, 2),
                reasons=reasons, amt20=amount, rs=rs, eps=eps,
                above_ma50=close > sum(b["close"] for b in bars[-50:]) / 50)


def scan_latest():
    """Read-only watchlist. Never send experimental signals to the allocation pipeline."""
    latest = db.query("SELECT max(trade_date) AS d FROM price_daily")[0]["d"]
    result = dict(version=VERSION, as_of=latest, market=None, items=[], scanned=0)
    if not latest:
        return dict(result, warning="無可用行情")
    result["market"] = decision_center.market_regime(latest)
    if db.query("SELECT max(as_of_date) AS d FROM mv_stock_snapshot")[0]["d"] != latest:
        return dict(result, warning="RS 快照與最新行情日期不一致，暫停掃描")
    rows = db.query("""
        SELECT s.stock_id,s.name,s.rs_rating,f.eps
        FROM mv_stock_snapshot s
        CROSS JOIN LATERAL (
            SELECT eps::float8 FROM fundamentals_quarterly
            WHERE stock_id=s.stock_id AND available_date<=%(day)s
            ORDER BY period_date DESC LIMIT 1
        ) f
        WHERE s.as_of_date=%(day)s AND s.security_type='stock' AND s.rs_rating>=90 AND f.eps>0
        ORDER BY s.stock_id
    """, {"day": latest})
    if not rows:
        return result
    history = defaultdict(list)
    for b in db.query("""
        SELECT * FROM unnest(%(ids)s::text[]) AS s(stock_id)
        CROSS JOIN LATERAL (
            SELECT trade_date,adj_open::float8 AS open,adj_high::float8 AS high,
                   adj_low::float8 AS low,adj_close::float8 AS close,close::float8 AS raw_close,
                   volume,amount::float8 AS amount
            FROM price_daily WHERE stock_id=s.stock_id AND trade_date<=%(day)s
            ORDER BY trade_date DESC LIMIT %(n)s
        ) p ORDER BY s.stock_id,trade_date
    """, {"ids": [r["stock_id"] for r in rows], "day": latest, "n": LOOKBACK}):
        history[b["stock_id"]].append(b)
    for r in rows:
        bars = history[r["stock_id"]]
        if not bars or bars[-1]["trade_date"] != latest:
            continue
        result["scanned"] += 1
        signal = detect(bars, float(r["rs_rating"]), r["eps"])
        if signal:
            result["items"].append(dict(stock_id=r["stock_id"], name=r["name"],
                                        close=bars[-1]["raw_close"], **signal))
    result["items"].sort(key=lambda x: (-x["rs"], -x["amt20"]))
    return result


def watchlist():
    """最新掃描；回測報告和現在的規則是同一個版本時一併附上。"""
    response = scan_latest()
    if REPORT.is_file():
        report = json.loads(REPORT.read_text(encoding="utf-8"))
        if (report.get("version") == VERSION
                and rules_version.resolve(report.get("fingerprint")) == research_results.fingerprint()):
            response["backtest"] = report
    return response
