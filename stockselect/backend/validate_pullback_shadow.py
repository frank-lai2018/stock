"""唯讀重播固定樣本的長下影觀察；驗證形態／時序與配置隔離，不模擬交易績效。"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
from unittest.mock import patch

from app import db
from app.services.decision import daily_decision
from app.strategies import decision_center as dc, lin_bojin as lin, pullback_shadow as shadow, strategy_policy

# 事先固定的樣本；不依事後報酬或轉強結果挑股票。
SAMPLE = ("1815", "2317", "2330", "2383", "2454", "3017", "3324", "3443", "4979", "6442", "6781", "7717")
ROOT = Path(__file__).resolve().parent


def historical_rs(dates):
    """等同 snapshot 的400日視窗、63/126/252根與 NULLS FIRST 分池百分位；逐日只納入已知價。"""
    if not dates:
        return {}
    targets, state, result = set(dates), defaultdict(lambda: deque(maxlen=400)), {}

    def snapshot(stamp):
        if stamp not in targets:
            return
        raw = {}
        for sid, history in state.items():
            while history and history[0][0] <= stamp - timedelta(days=400):
                history.popleft()
            if not history:
                continue
            values = [history[-k][1] if len(history) >= k else None for k in (1, 63, 126, 252)]
            c0, c3, c6, c12 = values
            raw[sid] = (2 * c0 / c3 + c0 / c6 + c0 / c12
                        if all(v is not None and v > 0 for v in values) else None)
        nulls = sum(v is None for v in raw.values())
        ranked = {s: v for s, v in raw.items() if v is not None}
        previous, first = None, 0
        ratings = {s: 0 for s, v in raw.items() if v is None}
        for offset, (sid, value) in enumerate(sorted(ranked.items(), key=lambda x: x[1])):
            if value != previous:
                first, previous = offset, value
            ratings[sid] = int((Decimal(nulls + first) / max(len(raw) - 1, 1) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        result[stamp] = ratings
        if len(result) % 20 == 0:
            print(f"歷史 RS：{len(result)}/{len(targets)} 日", flush=True)

    # named cursor 分批讀取，避免一次把全市場400日價量搬進記憶體；交易維持唯讀。
    with db._connection() as conn:
        try:
            with conn.cursor() as setup:
                setup.execute("SET TRANSACTION READ ONLY")
            with conn.cursor(name="pullback_shadow_rs") as cur:
                cur.itersize = 10000
                cur.execute("SELECT p.trade_date,p.stock_id,p.adj_close FROM price_daily p JOIN stock s USING(stock_id) "
                            "WHERE s.security_type='stock' AND p.trade_date>%(first)s::date-400 AND p.trade_date<=%(last)s "
                            "ORDER BY p.trade_date,p.stock_id", {"first": min(dates), "last": max(dates)})
                current = None
                for stamp, sid, close in cur:
                    if current is not None and stamp != current:
                        snapshot(current)
                    current = stamp
                    state[sid].append((stamp, close))
                if current is not None:
                    snapshot(current)
        finally:
            conn.rollback()
    return result


def core(strategy):
    if strategy is None:
        return None
    value = deepcopy(strategy)
    value["lin_bojin"].pop("observations", None)
    value["lin_bojin"].pop("observation", None)
    return value


def run(start, end, ids=SAMPLE, export_fixtures=False):
    meta = {r["stock_id"]: dict(r) for r in db.query("SELECT stock_id,name,industry FROM stock WHERE stock_id=ANY(%(ids)s)", {"ids": list(ids)})}
    history = defaultdict(list)
    for row in db.query("SELECT stock_id,trade_date,adj_open AS open,adj_high AS high,adj_low AS low,adj_close AS close,"
                        "close AS raw_close,volume,amount FROM price_daily WHERE stock_id=ANY(%(ids)s) "
                        "AND trade_date BETWEEN %(first)s AND %(last)s ORDER BY stock_id,trade_date",
                        {"ids": list(ids), "first": start - timedelta(days=500), "last": end}):
        history[row["stock_id"]].append({k: v if k in ("stock_id", "trade_date") or v is None else float(v) for k, v in row.items()})
    calendar = [r["trade_date"] for r in db.query("SELECT trade_date FROM market_index WHERE index_id='TWSE' "
                                                 "AND trade_date BETWEEN %(first)s AND %(last)s ORDER BY trade_date",
                                                 {"first": start - timedelta(days=40), "last": end})]
    seeds, scanned = [], 0
    for sid, bars in sorted(history.items()):
        for i, bar in enumerate(bars):
            if start <= bar["trade_date"] <= end and i + 1 >= lin.BARS_NEEDED:
                scanned += 1
                if shadow.seed(bars[:i + 1]):
                    seeds.append((sid, i))
    needed = {b["trade_date"] for sid, i in seeds for b in history[sid][i:i + shadow.FOLLOW_DAYS + 2]}
    # 7717案例窗口也輸出空訊號日，便於核對失效／到期與原強哥等待型態。
    needed.update(b["trade_date"] for b in history.get("7717", []) if date(2026, 12, 4) <= b["trade_date"] <= date(2026, 12, 11))
    print(f"固定樣本{len(meta)}檔，{scanned}檔日；純價量長下影{len(seeds)}次，開始逐日RS核對", flush=True)
    ranks = historical_rs(needed)
    funds = defaultdict(list)
    for row in db.query("SELECT stock_id,period_date,available_date,eps FROM fundamentals_quarterly WHERE stock_id=ANY(%(ids)s) "
                        "AND available_date<=%(last)s ORDER BY stock_id,period_date", {"ids": list(ids), "last": end}):
        funds[row["stock_id"]].append(row)
    cases, original_changed, allocated, fixtures = [], 0, 0, []
    for sid, i in seeds:
        bars = history[sid]
        stamp = bars[i]["trade_date"]
        rs = ranks.get(stamp, {}).get(sid)
        observed = shadow.observation(bars[:i + 1], rs, factor=bars[i]["close"] / bars[i]["raw_close"], market_calendar=calendar)
        if not observed:
            continue
        visible = [r for r in funds[sid] if r["available_date"] is not None and r["available_date"] <= stamp]
        eps = visible[-1]["eps"] if visible else None
        amount = sum(b["amount"] or 0 for b in bars[i - 19:i + 1]) / 20
        eligible = eps is not None and eps > 0 and amount >= 20_000_000
        following = []
        for j in range(i, min(i + shadow.FOLLOW_DAYS + 2, len(bars))):
            d = bars[j]["trade_date"]
            prefix, current_rs = bars[:j + 1], ranks.get(d, {}).get(sid)
            obs = shadow.observation(prefix, current_rs, factor=prefix[-1]["close"] / prefix[-1]["raw_close"], market_calendar=calendar)
            active = obs if obs and obs["signal_date"] == str(stamp) else None
            new = lin.analyze(prefix, current_rs, market_calendar=calendar)
            with patch.object(shadow, "observation", return_value=None):
                old = lin.analyze(prefix, current_rs, market_calendar=calendar)
            original_changed += int(old is not None and core(old) != core(new))
            market = daily_decision.market_regime(d)
            if new:
                day_visible = [r for r in funds[sid] if r["available_date"] is not None and r["available_date"] <= d]
                day_eps = day_visible[-1]["eps"] if day_visible else None
                candidate = dc._candidate({**meta[sid], "raw_close": prefix[-1]["raw_close"], "price_factor": prefix[-1]["close"] / prefix[-1]["raw_close"],
                                           "rs_rating": current_rs, "eps": float(day_eps) if day_eps is not None else None,
                                           "amt20": sum(b["amount"] or 0 for b in prefix[-20:]) / 20}, [new], prefix[-1]["close"])
                scan = {"as_of": str(d), "scanned": 1, "data_health": {"healthy": True}, "items": [candidate]}
                response = dc.build_decision_response(scan, [], strategy_policy.empty_holdings(), mode="trend_hold", gate=lin.KEY, market=market, lot_size=1)
                lin.attach(response, scan)
                allocated += int(new["stage"] == shadow.PATTERN and response["items"][0]["selected"])
            following.append({"date": str(d), "rs": current_rs, "stage": active["stage"] if active else "ended",
                              "market_above_ma60": market["above"], "original_strategy": old["stage"] if old else None,
                              "integrated_strategy": new["stage"] if new else None,
                              "structure_risk_pct": active["structure_risk_pct"] if active else None})
        next_stage = following[1]["stage"] if len(following) > 1 else "not_yet_known"
        item = {"stock_id": sid, "name": meta[sid]["name"], "signal_date": str(stamp), "rs": rs,
                "eps_as_known": float(eps) if eps is not None else None, "amt20": round(amount),
                "notification_eligible": bool(eligible), "seed": observed, "next_day": next_stage, "following": following}
        cases.append(item)
    chosen = [c for c in cases if c["stock_id"] == "7717" and c["signal_date"] == "2026-12-07"]
    for phase in ("turned", "ended"):
        match = next((c for c in cases if c["stock_id"] != "7717" and c["notification_eligible"] and c["next_day"] == phase), None)
        if match:
            chosen.append(match)
    if export_fixtures:
        for c in chosen:
            sid, stamp = c["stock_id"], date.fromisoformat(c["signal_date"])
            bars = history[sid]
            i = next(i for i, b in enumerate(bars) if b["trade_date"] == stamp)
            cut = bars[max(0, i - 89):i + shadow.FOLLOW_DAYS + 2]
            fixtures.append({"stock_id": sid, "name": c["name"], "signal_date": c["signal_date"],
                             "expected_next_day": c["next_day"], "eps": c["eps_as_known"], "bars": cut,
                             "rs": {str(b["trade_date"]): ranks[b["trade_date"]].get(sid) for b in cut if b["trade_date"] in ranks},
                             "market_calendar": [str(d) for d in calendar if cut[0]["trade_date"] <= d <= cut[-1]["trade_date"]]})
        path = ROOT / "tests" / "fixtures" / "pullback_shadow_cases.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(fixtures, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return {"version": shadow.VERSION, "lin_version": lin.VERSION, "created_at": datetime.now(timezone.utc).isoformat(),
            "source": "本機price_daily歷史還原K；RS依當時400日視窗重算；財報僅available_date以前可得資料",
            "limitations": "固定12檔樣本的形態與流程驗證，不是交易回測、報酬勝率或樣本外有效性證明；財報可得日依資料庫記錄。",
            "parameters": {k: v for k, v in vars(shadow).items() if k.isupper() and isinstance(v, (int, float, str))},
            "sample_ids": list(ids), "start": str(start), "end": str(end), "scanned_stock_days": scanned,
            "raw_shape_count": len(seeds), "rs_qualified_count": len(cases),
            "eligible_count": sum(c["notification_eligible"] for c in cases),
            "next_day_counts": dict(Counter(c["next_day"] for c in cases if c["notification_eligible"])),
            "original_strategy_changed": original_changed, "observation_allocations": allocated,
            "representative_cases": [{k: c[k] for k in ("stock_id", "name", "signal_date", "next_day")} for c in chosen], "cases": cases}


def main():
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from", dest="start", type=date.fromisoformat, default=date(2026, 1, 1))
    parser.add_argument("--to", dest="end", type=date.fromisoformat, default=date(2026, 12, 11))
    parser.add_argument("--export-fixtures", action="store_true")
    args = parser.parse_args()
    result = run(args.start, args.end, export_fixtures=args.export_fixtures)
    path = ROOT / "research" / "pullback_shadow_validation_v1.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("cases", "parameters")}, ensure_ascii=False, default=str), flush=True)
    print(path, flush=True)
    if result["original_strategy_changed"] or result["observation_allocations"]:
        raise SystemExit("觀察分支改變原策略或意外配置，驗證失敗")


if __name__ == "__main__":
    main()
