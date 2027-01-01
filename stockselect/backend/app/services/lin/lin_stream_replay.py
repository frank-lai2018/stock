"""標題追蹤情境與揭牌前型態對照。獨立研究，不讀持倉、不產生交易訊號。"""
from bisect import bisect_left
from collections import defaultdict
from datetime import datetime, time, timedelta
from statistics import mean

from ... import db
from ...strategies import execution, weekly_breakout
from ...strategies.decision_center import ROUND_TRIP_COST
from . import lin_streams as streams


def weekly_retest(bars):
    """兩個週低點相差 10% 以內，中間高點為頸線，完成週越線後以日 K 回測。"""
    today = bars[-1]
    key = today["trade_date"].isocalendar()[:2]
    weeks, _ = weekly_breakout.weekly_bars(bars, today["trade_date"])
    weeks = [w for w in weeks if w["key"] < key][-52:]
    lows = [i for i in range(2, len(weeks)-2)
            if weeks[i]["low"] == min(w["low"] for w in weeks[i-2:i+3])]
    for right in reversed(lows):
        for left in reversed(lows):
            if not 4 <= right - left <= 26:
                continue
            a, b = weeks[left]["low"], weeks[right]["low"]
            if abs(b / a - 1) > .10 or min(w["low"] for w in weeks[left:]) < min(a, b):
                continue
            neck = max(w["high"] for w in weeks[left+1:right])
            if neck < max(a, b) * 1.15:
                continue
            cross = next((j for j in range(right+1, len(weeks)) if weeks[j]["close"] > neck), None)
            if cross is None or cross < len(weeks)-4 or any(w["close"] < neck for w in weeks[cross:]):
                continue
            if today["low"] <= neck <= today["close"]:
                return round(neck / execution.factor(today), 2)
    return None


def descending_break(bars):
    highs = [r["high"] for r in bars[-61:]]
    n = len(highs)-1
    pivots = [i for i in range(2, n-2) if highs[i] == max(highs[i-2:i+3])]
    if len(pivots) < 2:
        return None
    a, b = pivots[-2:]
    if b-a < 5 or highs[b] >= highs[a]:
        return None
    slope = (highs[b]-highs[a])/(b-a)
    level = highs[b] + (n-b)*slope
    if bars[-2]["close"] <= level-slope and bars[-1]["close"] > level:
        return round(level / execution.factor(bars[-1]), 2)
    return None


def before_tag(history, day, calendar):
    # 嚴格排除標記當日。所有轉折點只引用當天以前已出現的右側 K 棒。
    result = []
    end = bisect_left(calendar, day)
    for d in calendar[max(0, end-5):end]:
        bars = [bar for stamp, bar in history.items() if stamp <= d][-320:]
        if len(bars) < 10 or bars[-1]["trade_date"] != d or not execution.factor(bars[-1]):
            continue
        for label, rule in (("週 W 回測", weekly_retest), ("下降線突破", descending_break)):
            price = rule(bars)
            if price is not None:
                result.append(dict(day=d, label=label, price=price))
    return result


def next_open(show, calendar):
    # 以節目日期與 RSS 公開時間兩者較晚者為準，發布日晚於開盤就延到下一交易日。
    return next((i for i, d in enumerate(calendar) if d > show["day"] and
                 datetime.combine(d, time(9), streams.TZ) > show["published"]), None)


def compare(shows, prices, calendar, threshold, patterns):
    rows = []
    opens = [next_open(show, calendar) for show in shows]
    for state in streams.episodes_of_interest(shows, threshold):
        sid, first, removed = state["stock"], state["first"], state["removed"]
        hist = prices.get(sid, {})
        day = shows[first]["day"]
        row = dict(stock=sid, start=day, last=shows[state["last"]]["day"],
                   removed=shows[removed]["day"] if removed is not None else None,
                   misses=state["absences"], entry=None, exit=None, net=None, patterns=[])
        rows.append(row)
        if state["left_censored"]:
            row["status"] = "起點不明"
            continue
        if (sid, day) not in patterns:
            patterns[sid, day] = before_tag(hist, day, calendar)
        row["patterns"] = patterns[sid, day]
        start = opens[first]
        if start is None:
            row["status"] = "待開盤"
            continue
        buy = hist.get(calendar[start])
        if not start or not buy or execution.locked(buy, hist.get(calendar[start-1])):
            row["status"] = "進場略過"
            continue
        row.update(entry=calendar[start], buy=buy["raw_open"])
        if removed is None:
            row["status"] = "待確認" if state["absences"] else "追蹤中"
            continue
        end = opens[removed]
        row["status"] = "待出場"
        if end is None:
            continue
        if end <= start:
            row.update(status="訊號重疊", entry=None, buy=None)
            continue
        for j in range(end, len(calendar)):
            sell = hist.get(calendar[j])
            if not sell or execution.locked(sell, hist.get(calendar[j-1])) in ("down", "missing"):
                continue
            net = sell["open"]*(1-execution.SLIPPAGE)/(buy["open"]*(1+execution.SLIPPAGE))-1-ROUND_TRIP_COST
            row.update(status="已結束", exit=calendar[j], sell=sell["raw_open"], net=net*100)
            break
    returns = [r["net"] for r in rows if r["net"] is not None]
    wins = sum(v > 0 for v in returns)
    return dict(threshold=threshold, rows=rows, closed=len(returns), wins=wins,
                mean=round(mean(returns), 2) if returns else None,
                win_rate=round(wins*100/len(returns), 2) if returns else None)


def report(since=None):
    now = datetime.now(streams.TZ)
    shows = [s for s in streams.archive() if s.published <= now and s.day <= now.date()
             and (since is None or s.day >= since)]
    names = {r["stock_id"]: r["name"] for r in db.query(
        "SELECT stock_id,name FROM stock WHERE security_type='stock'")}
    eligible, warnings = streams.resolve(shows, names)
    ids = sorted({sid for s in eligible for sid in s["stocks"]})
    params = {"ids": ids, "lo": min((s.day for s in shows), default=now.date())-timedelta(days=620),
              "hi": now.date()}
    calendar = [r["trade_date"] for r in db.query("""
        SELECT trade_date FROM market_index WHERE index_id='TWSE'
        AND trade_date BETWEEN %(lo)s AND %(hi)s ORDER BY trade_date""", params)]
    prices = defaultdict(dict)
    for bar in db.query("""
        SELECT stock_id,trade_date,open::float8 raw_open,high::float8 raw_high,low::float8 raw_low,
               close::float8 raw_close,adj_open::float8 AS open,adj_high::float8 AS high,
               adj_low::float8 AS low,adj_close::float8 AS close,volume,amount
        FROM price_daily WHERE stock_id=ANY(%(ids)s) AND trade_date BETWEEN %(lo)s AND %(hi)s
        ORDER BY stock_id,trade_date""", params):
        if all(bar[k] and bar[k] > 0 for k in ("open", "high", "low", "close", "raw_close")):
            prices[bar["stock_id"]][bar["trade_date"]] = bar
    patterns = {}
    return dict(shows=eligible, warnings=warnings, events=streams.events(shows),
                names={sid: names[sid] for sid in ids}, as_of=calendar[-1] if calendar else None,
                cases=[compare(eligible, prices, calendar, n, patterns) for n in (1, 2)])
