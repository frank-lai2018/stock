"""唯讀重跑強勢股深度回檔轉強及原版。於 backend 執行，輸出獨立研究 JSON。"""
import argparse
from bisect import bisect_left
from collections import defaultdict
from datetime import date, timedelta
from itertools import groupby
import json
from multiprocessing import Pool
from pathlib import Path
from statistics import mean

from app import db
from app.services.decision import decision_digest, research_results
from app.services.lin import deep_pullback as dp
from app.strategies import decision_center as dc, lin_bojin as lin, portfolio_sim
from validate_pullback_shadow import historical_rs

CAPITAL = 1_000_000
FIELDS = "trade_date open high low close raw_open raw_high raw_low raw_close volume amount".split()


def calendar(start, end):
    params = dict(a=start - timedelta(days=180), b=end)
    days = [r["trade_date"] for r in db.query("""
        SELECT DISTINCT trade_date FROM price_daily JOIN stock USING(stock_id)
        WHERE security_type='stock' AND trade_date BETWEEN %(a)s AND %(b)s ORDER BY trade_date
    """, params)]
    index = {r["trade_date"]: float(r["close"]) for r in db.query("""
        SELECT trade_date,close FROM market_index
        WHERE index_id='TWSE' AND trade_date BETWEEN %(a)s AND %(b)s
    """, params)}
    # https://www.twse.com.tw/indicesReport/MI_5MINS_HIST?date=20260801&response=html
    index.setdefault(date(2026, 8, 18), 45308.68)
    market, closes = {}, []
    for day in days:
        close = index.get(day)
        if close is not None:
            closes.append(close)
        if day >= start:
            ma = sum(closes[-60:]) / 60 if close and len(closes) >= 60 else None
            market[day] = dict(close=close, ma=ma, above=bool(ma and close > ma))
    return days, market


def histories(start, end):
    with db._connection() as conn:
        try:
            with conn.cursor() as setup:
                setup.execute("SET TRANSACTION READ ONLY")
            with conn.cursor(name="deep_pullback") as cur:
                cur.itersize = 14000
                cur.execute("""
                    SELECT stock_id,trade_date,adj_open::float8,adj_high::float8,adj_low::float8,
                           adj_close::float8,p.open::float8,p.high::float8,p.low::float8,p.close::float8,
                           volume,amount FROM price_daily p JOIN stock USING(stock_id)
                    WHERE security_type='stock' AND trade_date BETWEEN %s AND %s
                    ORDER BY stock_id,trade_date
                """, (start - timedelta(days=900), end))
                for sid, group in groupby(cur, lambda row: row[0]):
                    yield sid, [dict(zip(FIELDS, r[1:])) for r in group]
        finally:
            conn.rollback()


def experiment(snapshot, close):
    # The existing portfolio simulator accepts a single gate. This adapter is offline only.
    setup = dict(key=lin.KEY, score=50, status="priority", stage="deep_pullback",
                 label="強勢股深度回檔轉強", pattern="deep_pullback", signal_state="triggered",
                 signal_date=str(snapshot["price_date"]), entry=close, stop=close * .92,
                 target=None, max_entry=close * 1.05, blockers=[], notes=[], parts={}, lin_bojin={})
    return dc._candidate(snapshot, [setup], close)


def original_setup(bars, rs, cache, days):
    """Skip only bars that cannot pass the mandatory priority checks in lin._evaluate."""
    if len(bars) < lin.BARS_NEEDED:
        return None
    today = bars[-1]
    c, o, h, low = (today[k] for k in ("close", "open", "high", "low"))
    if not all((c, o, h, low)) or c <= o or h <= low or (c - low) / (h - low) < .70:
        return None
    if any(b["volume"] is None or not b["close"] for b in bars[-25:]):
        return None
    if not c > sum(b["close"] for b in bars[-20:]) / 20 > sum(b["close"] for b in bars[-25:-5]) / 20:
        return None
    ratio = lin._volume_ratio(bars)
    if ((c-o)/(h-low) < .5 or ratio < lin.VOLUME_MULT) and c <= bars[-2]["high"]:
        return None
    if ratio < min(lin.VOLUME_MULT, lin.RETEST_VOLUME_MULT):
        return None
    return lin.analyze(bars, rs, near_cache=cache, market_calendar=days)


def scan_one(task):
    bars, start, days, allowed, rs, facts, meta = task
    loc = {d: i for i, d in enumerate(days)}
    original, deep, prices = [], [], []
    dates = [b["trade_date"] for b in bars]
    cache = {}
    for i, b in enumerate(bars):
        d = b["trade_date"]
        if i < dp.MIN_BARS - 1 or d < start:
            continue
        rank = rs.get(d, 0)
        if rank < min(90, lin.MIN_RS) or not b["raw_close"] or not b["close"]:
            continue
        amounts = [r["amount"] for r in bars[i-19:i+1] if r["amount"] is not None]
        if not amounts or sum(amounts) / len(amounts) < 20_000_000:
            continue
        eps = next((v for a, v in facts if a <= d), None)
        if not decision_digest.positive_eps({"eps": eps}):
            continue
        snap = dict(**meta, price_date=d, eps=eps, rs_rating=rank, raw_close=b["raw_close"],
                    price_factor=b["close"]/b["raw_close"], amt20=sum(amounts)/len(amounts))
        j = loc[d]
        first = max(i-lin.HISTORY_BARS+1, bisect_left(dates, d-timedelta(days=900)))
        setup = original_setup(bars[first:i+1], rank, cache, days[max(0, j-7):j+1])
        hit = dp.detect(bars[max(0, i-dp.LOOKBACK+1):i+1], rank, eps)
        ready = setup and setup["status"] == "priority"
        if ready:
            original.append((d, dc._candidate(snap, [setup], b["close"])))
        if hit:
            deep.append((d, experiment({**snap, "amt20": hit["amt20"]}, b["close"])))
        if (hit or ready) and d in allowed and not prices:
            prices = bars[max(0, i-65):]
    return meta["stock_id"], original, deep, prices


def collect(start, end, days, market, ranks):
    facts = defaultdict(list)
    for row in db.query("""
        SELECT stock_id,available_date,eps::float8 FROM fundamentals_quarterly
        WHERE available_date<=%(end)s ORDER BY period_date DESC
    """, {"end": end}):
        facts[row["stock_id"]].append((row["available_date"], row["eps"]))
    meta = {r["stock_id"]: r for r in db.query("SELECT stock_id,name,industry FROM stock WHERE security_type='stock'")}
    allowed = {d for d in market if market[d]["above"]}
    by_stock = defaultdict(dict)
    for d, group in ranks.items():
        for sid, rs in group.items():
            if rs >= min(90, lin.MIN_RS):
                by_stock[sid][d] = rs
        group.clear()

    def tasks():
        for sid, bars in histories(start, end):
            if sid in by_stock:
                yield bars, start, days, allowed, by_stock[sid], facts[sid], meta[sid]

    original, deep = ({d: [] for d in market} for _ in range(2))
    prices = {}
    # Preserve database ordering for identical RS, score and turnover.
    with Pool(5) as pool:
        for n, (sid, base, extra, history) in enumerate(pool.imap(scan_one, tasks()), 1):
            for d, item in base:
                original[d].append(item)
            for d, item in extra:
                deep[d].append(item)
            if history:
                prices[sid] = history
            if n % 100 == 0:
                print(n, "stocks", flush=True)
    return original, deep, prices


def combine(original, deep):
    out = {}
    for d, items in original.items():
        ids = {it["stock_id"] for it in items}
        out[d] = items + [it for it in deep[d] if it["stock_id"] not in ids]
    return out


def measure(candidates, prices, market):
    portfolio = portfolio_sim.run(list(market), candidates, prices, market, "trend_hold", lin.KEY,
                                  capital=CAPITAL, lot_size=1)
    curve, trades = portfolio["curve"], portfolio["trades"]
    peak, drawdown = CAPITAL, 0
    for point in curve:
        peak = max(peak, point["equity"])
        drawdown = min(drawdown, point["equity"] / peak - 1)
        assert point["positions"] <= 10 and point["cash"] >= -.01
    assert all(market[t["observed_date"]]["above"] for t in trades)
    ratio = curve[-1]["equity"] / CAPITAL
    yrs = (curve[-1]["date"] - curve[0]["date"]).days / 365.2425
    returns = [t["net_return"] for t in trades]
    wins = sum(x > 0 for x in returns)
    return dict(n=len(returns), wins=wins, open=portfolio["open_positions"],
                win_pct=round(100*wins/len(returns), 5) if returns else None,
                avg=round(100*mean(returns), 5) if returns else None,
                total=round(100*(ratio-1), 5), annualized=round(100*(ratio**(1/yrs)-1), 5),
                max_dd=round(100*drawdown, 5))


def run(start, end):
    days, market = calendar(start, end)
    if len(market) < 2:
        raise ValueError("回測至少需要兩個有行情的交易日")
    fingerprint = research_results.fingerprint()
    ranks = historical_rs(list(market))
    original, deep, prices = collect(start, end, days, market, ranks)
    report = dict(version=dp.VERSION, baseline=lin.VERSION, fingerprint=fingerprint,
                  start=min(market), end=max(market), days=len(market), rows={})
    for key, source in [("original", original), ("deep", deep), ("combined", combine(original, deep))]:
        report["rows"][key] = measure(source, prices, market)
        print(key, report["rows"][key], flush=True)
    assert fingerprint == research_results.fingerprint()
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2017, 1, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 12, 11))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.write_text(json.dumps(run(args.start, args.end), default=str, indent=2), encoding="utf-8")

