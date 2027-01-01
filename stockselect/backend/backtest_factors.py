"""整張 RS 與單因子增量研究。執行 python backtest_factors.py --start 2026-06-01。"""
import argparse
from collections import defaultdict
from datetime import date, datetime
import sys

import backtest_decision_center as baseline
from backtest_growth_quality import enrich
from app import db
from app.services import holder_data, wave_cost
from app.services.decision import factor_research as study, research_results
from app.strategies import decision_center as dc


def eligible(by_date, markets):
    return {d: [item for item in items if item.get("trend_template") and any(
        s["status"] == "priority" and dc.strategy_used(s["key"], "trend_template") for s in item["strategies"])]
            for d, items in by_date.items() if markets.get(d, {}).get("above") is True}


def revenue_flags(signals, start):
    enriched, _ = enrich(signals, start)
    return {d: {item["stock_id"]: item["growth_quality"]["passed"]
                for item in items if item["growth_quality"]["available"]} for d, items in enriched.items()}


def holder_flags(signals, end):
    ids = {item["stock_id"] for items in signals.values() for item in items}
    rows = holder_data.series(ids, weeks=520, as_of=end, known_at=study.cutoff(end))
    observed = {sid: [(row, datetime.fromisoformat(row["available_at"])) for row in values if row["available_at"]]
                for sid, values in rows.items()}
    flags = {}
    for d, items in signals.items():
        known = study.cutoff(d)
        flags[d] = {}
        for item in items:
            sid = item["stock_id"]
            visible = [row for row, available in observed.get(sid, ())
                       if available <= known and holder_data.day(row["data_date"]) <= d]
            result = holder_data.concentration(visible, d)
            if "changes" in result:
                flags[d][sid] = result["passed"]
    return flags


def etf_flags(signals, sessions):
    """前一交易日的 ETF 資料必須已取得，並有連續兩個持股日可比較。"""
    previous = dict(zip(sessions[1:], sessions))
    days = [previous[d] for d in signals if d in previous]
    if not days:
        return {}
    params = {"days": sorted(set(days))}
    pairs = db.query(
        "SELECT s.etf_id,s.as_of,s.prev_as_of,e.issuer,greatest(s.fetched_at,p.fetched_at) AS known_at, "
        "ARRAY(SELECT DISTINCT h.code FROM etf_holding h WHERE h.etf_id=s.etf_id "
        "AND h.as_of IN (s.as_of,p.as_of) AND h.kind='stock' AND h.shares>0 AND h.weight>0) AS stocks "
        "FROM etf_snapshot s JOIN etf_snapshot p ON p.etf_id=s.etf_id AND p.as_of=s.prev_as_of "
        "JOIN etf_fund e ON e.etf_id=s.etf_id WHERE s.as_of=ANY(%(days)s)", params)
    by_day = defaultdict(list)
    for pair in pairs:
        by_day[pair["as_of"]].append(pair)
    flows = defaultdict(list)
    for row in db.query(
        "SELECT etf_id,trade_date,prev_date,stock_id,active_amount FROM etf_flow "
        "WHERE trade_date=ANY(%(days)s) AND active_amount IS NOT NULL "
        "AND action IN ('new','add','add_rel','exit','cut','cut_rel')", params):
        flows[row["etf_id"], row["trade_date"], row["prev_date"]].append(row)

    flags = {}
    for d, items in signals.items():
        hold_day = previous.get(d)
        covered, by_stock = set(), defaultdict(lambda: defaultdict(float))
        usable = [p for p in by_day[hold_day] if p["known_at"] <= study.cutoff(d)
                  and p["prev_as_of"] == previous.get(hold_day)]
        if len({p["issuer"] for p in usable}) < 2:
            continue
        for p in usable:
            covered.update(p["stocks"])
            for flow in flows[p["etf_id"], hold_day, p["prev_as_of"]]:
                by_stock[flow["stock_id"]][p["issuer"]] += float(flow["active_amount"])
        flags[d] = {}
        for item in items:
            sid = item["stock_id"]
            if sid in covered:
                net = by_stock[sid].values()
                flags[d][sid] = sum(value > 0 for value in net) >= 2 and sum(net) > 0
    return flags


def wave_cost_flags(signals, start, end):
    """以純因果官方日資料計算投信 FIFO、外資 FIFO、突破日錨定 VWAP 逐日通過旗標。"""
    ids = sorted({item["stock_id"] for items in signals.values() for item in items})
    if not ids:
        return {"trust_cost": {}, "foreign_cost": {}, "avwap": {}}
    pad_start = date.fromordinal(max(1, start.toordinal() - 480))
    grouped = wave_cost.load_batch_bars(ids, start_date=pad_start, end_date=end)
    ratios = wave_cost._load_share_ratios(ids, start_date=pad_start, end_date=end)

    by_stock = {}
    for sid, bars in grouped.items():
        series = wave_cost.compute_series(bars, ratios.get(sid))
        index = {}
        for i, p in enumerate(series):
            prev5 = series[i - 5] if i >= 5 else None
            ac = p["adj_close"]
            t_cost, f_cost, a_cost = p["trust_adj_cost"], p["foreign_adj_cost"], p["avwap_adj"]
            t_rising = (
                prev5 is not None
                and t_cost is not None
                and prev5["trust_adj_cost"] is not None
                and t_cost > prev5["trust_adj_cost"]
            )
            index[p["date"]] = {
                "trust_cost": (ac > t_cost and t_rising) if (ac and t_cost) else None,
                "foreign_cost": (ac > f_cost) if (ac and f_cost) else None,
                "avwap": (ac > a_cost) if (ac and a_cost) else None,
            }
        by_stock[sid] = index

    out = {"trust_cost": {}, "foreign_cost": {}, "avwap": {}}
    for d, items in signals.items():
        iso = d.isoformat()
        for key in out:
            out[key][d] = {}
        for item in items:
            sid = item["stock_id"]
            rec = by_stock.get(sid, {}).get(iso)
            if not rec:
                continue
            for key in out:
                if rec[key] is not None:
                    out[key][d][sid] = rec[key]
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2026, 6, 1))
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.end and args.end < args.start:
        parser.error("訊號迄日不可早於起日")
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    version = study.fingerprint()
    data = baseline.load_all(args.start, complete_horizon=False)
    calendar = data["dates"]
    data["sig_idx"] = [i for i in data["sig_idx"] if i + study.HORIZON < len(calendar)
                       and (not args.end or calendar[i] <= args.end)]
    if not data["sig_idx"]:
        raise SystemExit("研究期間沒有滿 20 個交易日的訊號")
    start, end = (calendar[data["sig_idx"][i]] for i in (0, -1))
    # RS 已由完整市場算好。技術訊號只需掃描會進入本研究的趨勢模板母體。
    data["feats"]["scan"] = data["feats"]["scan"] & data["feats"]["trend_template"]
    print(f"掃描趨勢模板候選：{start}～{end}", flush=True)
    signals = eligible(baseline.scan_candidates(data, max(1, args.workers)), data["market"])
    sessions = [row["trade_date"] for row in db.query(
        "SELECT trade_date FROM market_index WHERE index_id='TWSE' "
        "AND trade_date BETWEEN %(start)s::date-14 AND %(end)s ORDER BY trade_date",
        {"start": start, "end": end})]
    bars = baseline.price_bars(data["px"])
    wc_flags = wave_cost_flags(signals, start, end)
    variants = []
    for code, flags in (
        ("revenue", revenue_flags(signals, start)),
        ("holders", holder_flags(signals, end)),
        ("etf", etf_flags(signals, sessions)),
        ("trust_cost", wc_flags["trust_cost"]),
        ("foreign_cost", wc_flags["foreign_cost"]),
        ("avwap", wc_flags["avwap"]),
    ):
        result = study.compare(calendar, signals, flags, bars, data["market"])
        label, rule = study.FACTORS[code]
        variants.append({"code": code, "label": label, "rule": rule, **result})
        print(f"{label}：{result['status']}，可比較 {result['signal_days']} 日，通過 {result['passed']} 檔次")
    if study.fingerprint() != version:
        raise SystemExit("研究期間規則已改變，請重跑")
    research_results.save_report({
        "status": "historical", "fingerprint": version, "signal_start": start, "signal_end": end,
        "data_end": max(calendar), "computed_at": datetime.now(study.TAIPEI).isoformat(),
        "capital": study.CAPITAL, "lot_size": study.LOT_SIZE,
        "min_signal_days": study.MIN_SIGNAL_DAYS, "min_control_trades": study.MIN_CONTROL_TRADES,
        "variants": variants,
    }, study.PATH)


if __name__ == "__main__":
    from app.services.decision.research_jobs import research_lock
    with research_lock():
        main()
