"""Does it matter that the reminder comes in the evening? The research sells at the stop during the day, whoever follows the LINE message sells the next morning.
The same 200 accounts of round 52 with today's numbers, looking on Thursdays, once each way; and which rule ended the trades. No database writes, and nothing official changes.

    python -X utf8 -W ignore research_lin_exit_timing.py     # a few seconds"""
import inspect
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_round52 as r52
import research_lin_round61 as r61

OUT = Path(__file__).resolve().parents[1] / "research" / "lin_exit_timing.csv"
N, WHO = 200, ("Q", "E2")
SWAPS = [("first = can & (due | gap)", "first = can & due"), ("sold = first | (can & under)", "sold = first"), ("late = held & ~can & (due | under)", "late = held & ~first & (due | under)")]


def next_morning():
    """The accounts of round 52, only that a stop reached during the day is carried out at the next opening."""
    source, space = inspect.getsource(r52.accounts), dict(vars(r52))
    for old, new in SWAPS:
        assert source.count(old) == 1, old
        source = source.replace(old, new)
    exec(source, space)
    return space["accounts"]


def reason(m, d0, j, stop, fall):
    """Which rule ends a purchase of stock j at the opening of day d0; None if it is still held."""
    paid, peak, wanted = m.o[d0, j] * r52.BUY, m.o[d0, j], None
    for d in range(d0, len(m.days)):
        if d > d0 and m.bear[d - 1]:
            wanted = wanted or "weak"
        if m.low[d, j] <= paid * (1 - stop):
            wanted = wanted or "stop"
        if wanted and m.sell[d, j]:
            return wanted
        if m.final[j] == d:
            return "gone"
        peak = max(peak, m.close[d, j])
        if m.close[d, j] <= peak * (1 - fall):
            wanted = wanted or "trail"


def case(who):
    m, x, rows = r61.market(who, r61.FULL, r61.NOW, "thu"), r61.NOW, {}
    numbers = dict(slots=x["slots"], loss=x["stop"] / 100, fall=x["trail"] / 100)
    for name, accounts in (("during_day", r52.accounts), ("next_morning", next_morning())):
        log = []
        for segment, v in r52.measure(m, *accounts(m, r61.r60.ALL, N, log=log, **numbers)).groupby("segment", sort=False)[["cagr", "mdd"]].median().iterrows():
            rows.setdefault(segment, dict(who=who, segment=segment)).update({f"{name}_cagr": v.cagr, f"{name}_mdd": v.mdd})
        if name == "during_day":
            stock, day = (np.concatenate([part[k] for part in log]) for k in (2, 3))
            why = pd.Series([reason(m, d, j, numbers["loss"], numbers["fall"]) for d, j in sorted(set(zip(day.tolist(), stock.tolist())))])
    rows[r61.FULL].update({k: int((why == k).sum()) for k in ("trail", "weak", "stop", "gone")})
    return list(rows.values())


def run():
    with ProcessPoolExecutor(len(WHO)) as pool:
        return pd.DataFrame([r for rows in pool.map(case, WHO) for r in rows])


if __name__ == "__main__":
    table = run()
    table.to_csv(OUT, index=False, encoding="utf-8-sig", float_format="%.6f")
    print(table.round(2).to_string())
