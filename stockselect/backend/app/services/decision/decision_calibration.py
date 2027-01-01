"""同版且已成熟的前向訊號校準。"""
from collections import defaultdict
from random import Random
from statistics import quantiles

from ... import db
from . import research_results


def positive_interval(days, block_size):
    """按連續訊號日抽樣，同一天內的股票一起保留。"""
    n_days = len(days)
    if n_days < 4 * block_size:
        return None, None
    rng = Random(0)
    rates = []
    for _ in range(1000):
        count = wins = 0
        for offset in range(0, n_days, block_size):
            start = rng.randrange(n_days - block_size + 1)
            for day in days[start:start + min(block_size, n_days - offset)]:
                count += day["n"]
                wins += day["positive_n"]
        rates.append(100 * wins / count)
    cuts = quantiles(rates, n=40, method="inclusive")
    return round(cuts[0], 1), round(cuts[-1], 1)


def rows(version, horizon, as_of):
    fingerprint = research_results.fingerprint()
    daily = db.query(
        "SELECT strategy,score_bucket,observed_date,count(*) AS n,array_agg(stock_id) AS stocks,"
        " count(target) AS with_target,count(*) FILTER (WHERE target IS NOT NULL AND outcome_status='win') AS hits,"
        " count(*) FILTER (WHERE outcome_r>0) AS positive_n,sum(outcome_r) AS sum_r "
        "FROM decision_signal_log WHERE model_version=%(version)s "
        "AND execution_spec->>'calibration_fingerprint'=%(fingerprint)s "
        "AND outcome_status IN ('win','loss','timeout','trend') AND outcome_r IS NOT NULL "
        "AND outcome_date<=COALESCE(%(as_of)s::date,CURRENT_DATE) "
        "AND observed_date<=(SELECT trade_date FROM market_index WHERE index_id='TWSE' "
        "AND trade_date<=COALESCE(%(as_of)s::date,CURRENT_DATE) ORDER BY trade_date DESC OFFSET %(horizon)s LIMIT 1) "
        "GROUP BY strategy,score_bucket,observed_date ORDER BY strategy,score_bucket,observed_date",
        {"version": version, "fingerprint": fingerprint, "as_of": as_of, "horizon": horizon})
    groups = defaultdict(list)
    for day in daily:
        groups[day["strategy"], day["score_bucket"]].append(day)

    result = []
    for (strategy, bucket), days in groups.items():
        n = sum(day["n"] for day in days)
        with_target = sum(day["with_target"] for day in days)
        lo, hi = positive_interval(days, horizon)
        result.append({
            "strategy": strategy, "score_bucket": bucket, "n": n,
            "signal_days": len(days), "stock_count": len({stock for day in days for stock in day["stocks"]}),
            "target_hit_rate": round(100 * sum(day["hits"] for day in days) / with_target, 1) if with_target else None,
            "positive_rate": round(100 * sum(day["positive_n"] for day in days) / n, 1),
            "positive_ci_low": lo, "positive_ci_high": hi, "block_size": horizon,
            "avg_r": round(float(sum(day["sum_r"] for day in days)) / n, 2),
            "first_date": days[0]["observed_date"].isoformat(), "last_date": days[-1]["observed_date"].isoformat(),
            "model_version": version, "fingerprint": fingerprint,
        })
    return result
