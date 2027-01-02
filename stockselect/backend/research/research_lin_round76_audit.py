"""Independent check of round 76. Pools, ranks and events of the evening come from the checking program of round 74, which imports none of the study programs.
The opening of every stock is worked out here stock by stock; weights are checked by the slope of the likelihood, places, hits, gates and what the lists brought are counted again.
Run:  python -X utf8 -W ignore research_lin_round76_audit.py [workers]"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
import math
import statistics
import sys

import numpy as np
import pandas as pd

import research_lin_round74_audit as a74

HERE = Path(__file__).resolve().parents[1]
OUT = HERE / "research" / "lin_round76"
EVENING = [*a74.OLD, "named20", "ever", "slip", "peers5", "peers_named"]
OPENING = ["open_gap", "open_above", "open_peers"]
QUARTERS, START, GROUPS = a74.QUARTERS, a74.START, ("近 20 場標過", "更早標過", "從沒標過")


@lru_cache(maxsize=None)
def morning(t):
    """The morning after evening t: who opened, the 19 conditions, and by how much everybody opened higher."""
    w = a74.raw()
    pool, ranks, _ = a74.evening(t)
    now, last, high = w["adj_open"][t + 1], w["last"][t], w["adj_high"][t]
    gap = [now[j] / last[j] - 1 for j in range(len(pool))]
    on = np.array([bool(pool[j]) and math.isfinite(gap[j]) for j in range(len(pool))])
    above = [float(now[j] > high[j]) if math.isfinite(now[j]) and math.isfinite(high[j]) else math.nan for j in range(len(pool))]
    same = defaultdict(list)
    for j in np.flatnonzero(on):
        same[w["industry"][j]].append(gap[j])
    peers = [math.nan] * len(pool)
    for j in np.flatnonzero(on):
        g = same[w["industry"][j]]
        if w["industry"][j] and len(g) > 1:
            peers[j] = (sum(g) - gap[j]) / (len(g) - 1)
    three = [a74.rank(np.array(v), on) for v in (gap, above, peers)]
    return on, np.column_stack([ranks[:, [a74.NEW.index(k) for k in EVENING]], *three]), np.array(gap)


def slope(case):
    month, weights, ridge = case
    w, at = np.array(weights), a74.raw()["at"]
    events = [r for r in a74.happened() if r["known"] < pd.Timestamp(month + "-01") and morning(r["t"])[0][at[r["stock"]]]]
    together = defaultdict(set)
    for r in events:
        together[r["t"]].add(at[r["stock"]])
    g = -ridge * w
    for r in events:
        on, x, _ = morning(r["t"])
        named = a74.evening(r["t"])[2]
        x = x[[at[r["stock"]], *[k for k in np.flatnonzero(on) if k not in together[r["t"]] and (r["kind"] == "slip" or named[k] == 0)]]].copy()
        if r["kind"] == "title":
            x[:, -3:] = 0
        s = x @ w
        q = np.exp(s - s.max())
        g += x[0] - q @ x / q.sum()
    return month, len(events), float(np.abs(g).max())


def one(case):
    """All of one morning: places of the stocks asked about on the three lists, and what the lists bring when bought at the opening."""
    t, stocks, first, second = case
    w = a74.raw()
    pool = a74.evening(t)[0]
    on, x, gap = morning(t)
    a, b = x[:, :-3] @ np.array(first), x @ np.array(second)
    evening = sorted(np.flatnonzero(pool), key=lambda j: -a[j])
    learned = sorted(np.flatnonzero(on), key=lambda j: -b[j])
    fifty = [j for j in evening[:50] if math.isfinite(gap[j])]
    simple = sorted(sorted(fifty), key=lambda j: -gap[j])                   # equal openings: in the order of the codes; a place among equals counts half
    lists, place = dict(evening=evening, learned=learned, simple=simple), {}
    for s in stocks:
        for way, v in lists.items():
            place[s, way] = v.index(w["at"][s]) + 1 if w["at"][s] in v else 9999
        j = w["at"][s]
        if j in simple:
            place[s, "simple"] = 1 + sum(gap[k] > gap[j] for k in simple) + (sum(gap[k] == gap[j] for k in simple) - 1) / 2
    gains = {}
    for way, v in (*lists.items(), ("every", None)):
        flat = lambda j: w["high"][t + 1, j] - w["low"][t + 1, j] <= 1e-4 and w["adj_close"][t + 1, j] / w["last"][t, j] - 1 >= .095
        j = [k for k in (np.flatnonzero(on) if v is None else v[:20]) if math.isfinite(gap[k]) and gap[k] < .095 and not flat(k)]
        if not j:                                                           # everything on the list opens at the limit
            gains[way] = [math.nan] * 4
            continue
        gains[way] = [100 * sum(w["last"][t + 1, k] / w["last"][t, k] - 1 >= .09 for k in j) / len(j)] + [100 * statistics.fmean(w["last"][t + 1 + n, k] / w["adj_open"][t + 1, k] - 1 for k in j) if t + 1 + n < len(w["days"]) else math.nan for n in (0, 5, 20)]
    return t, place, gains


def check(workers):
    rows = []
    def same(what, program, own, close=1e-6):
        ok = program == own if isinstance(program, str) else abs(float(program) - float(own)) <= close or (math.isnan(float(program)) and math.isnan(float(own)))
        rows.append(dict(what=what, program=program, audit=own, same=bool(ok)))
    w = a74.raw()
    days, weights, d = list(w["days"]), a74.table(OUT / "weights.csv"), a74.table(OUT / "tests.csv", parse_dates=["day"])
    get = {(r["way"], r["month"]): r for r in weights.to_dict("records")}
    need = defaultdict(set)
    for r in a74.bought():
        if r["day"] >= START:
            need[r["t"]].add(r["stock"])
    first = next(i for i, x in enumerate(days) if x >= START) - 1
    asked = [(t, sorted(need.get(t, ())), [get["evening", days[t + 1].strftime("%Y-%m")][k] for k in EVENING], [get["learned", days[t + 1].strftime("%Y-%m")][k] for k in [*EVENING, *OPENING]]) for t in range(first, len(days) - 1)]
    with ProcessPoolExecutor(workers) as pool:
        slopes = pool.map(slope, [(k[1], [r[c] for c in [*EVENING, *OPENING]], r["ridge"]) for k, r in sorted(get.items())[::-1] if k[0] == "learned"])
        made = {t: q for t, *q in pool.map(one, asked, chunksize=8)}
        for month, n, g in slopes:
            same(f"權重 {month} 學了幾筆", int(get["learned", month]["events"]), n)
            same(f"權重 {month} 斜率是零", 0, g, .05)
    # places, hits and gates
    hit, titled = defaultdict(list), lambda s, t, n: any(s in x[1] for x in [y for y in w["shows"] if y[0] <= days[t]][-n:])
    for r in a74.bought():
        if r["day"] < START:
            continue
        g = d[(d.day == r["day"]) & (d.stock == r["stock"])].set_index("way")
        group = GROUPS[0] if titled(r["stock"], r["t"], 20) else GROUPS[1] if titled(r["stock"], r["t"], 10 ** 6) else GROUPS[2]
        name = f"{r['day'].date()} {r['stock']}"
        same(f"分群 {name}", g.group["learned"], group)
        for way in ("evening", "learned", "simple"):
            p = made[r["t"]][0][r["stock"], way]
            same(f"名次 {way} {name}", g.position[way], p, 1.01)
            hit[way].append((r["day"], p <= 20, group))
    f, g = a74.table(OUT / "found.csv").set_index(["part", "way"]).top20, a74.table(OUT / "verdict.csv").set_index(["way", "gate"])
    share = lambda x: 100 * sum(q[1] for q in x) / len(x)
    for way, v in hit.items():
        same(f"前 20 名 {way}", f["全部", way], share(v))
        each, new = [share([q for q in v if str(pd.Period(q[0], "Q")) == k]) for k in QUARTERS], share([q for q in v if q[2] == GROUPS[2]])
        for k, x in (*zip(QUARTERS, each), *((k, share([q for q in v if q[2] == k])) for k in GROUPS)):
            same(f"{k} {way}", f[k, way], x)
        if way != "evening":
            gap = defaultdict(int)
            for a, b in zip(v, hit["evening"]):
                gap[a[0].strftime("%Y-%m")] += int(a[1]) - int(b[1])
            more, chance = share(v) - share(hit["evening"]), a74.signs(gap.values())
            same(f"標準一，差幾點 {way}", g.value[way, "比前一晚的名單好"], more)
            same(f"標準一，碰巧的機會 {way}", g.other[way, "比前一晚的名單好"], chance, 1.5)
            for k, x in zip(("比前一晚的名單好", "抓得到一半", "每一季都穩定", "新股票也抓得到"), (more > 0 and chance < 2.5, share(v) >= 50, min(each) >= 100 / 3, new >= 100 / 3)):
                same(f"過不過：{way} {k}", str(g.passed[way, k]), str(bool(x)))
    # how his stocks opened
    o, groups = a74.table(OUT / "opened.csv", parse_dates=["day"]).set_index(["day", "stock"]), defaultdict(list)
    for r in a74.bought():
        on, _, gap = morning(r["t"])
        j, q, name = w["at"][r["stock"]], o.loc[(r["day"], r["stock"])], f"{r['day'].date()} {r['stock']}"
        same(f"開盤漲跌 {name}", q.gap, 100 * gap[j])
        same(f"那天候選股的中位數 {name}", q.usual, 100 * statistics.median(gap[on]))
        same(f"贏過幾成 {name}", q.beaten, 100 * sum(x < gap[j] for x in gap[on]) / on.sum())
        groups[q.group].append(100 * gap[j])
        groups["全部"].append(100 * gap[j])
    m = a74.table(OUT / "opened_summary.csv").set_index("part")
    for k, v in groups.items():
        same(f"{k} 開盤中位數", m.gap[k], statistics.median(v))
        same(f"{k} 開在平盤以下", m.below[k], 100 * sum(x < 0 for x in v) / len(v))
    # what the lists brought
    b = a74.table(OUT / "bought.csv").set_index(["quarter", "way"])
    for quarter in ("全部", *QUARTERS):
        t = [k for k in made if quarter in ("全部", str(pd.Period(days[k + 1], "Q")))]
        for way in ("evening", "learned", "simple", "every"):
            for n, col in enumerate(("hot", "d0", "d5", "d20")):
                v = [made[k][1][way][n] for k in t]
                same(f"開盤買 {quarter} {way} {col}", b.loc[(quarter, way), col], statistics.fmean(x for x in v if not math.isnan(x)))
    x, y, z = (a74.table(OUT / f"{k}.csv") for k in ("swapped", "forgetful", "same_as_before"))
    same("防呆：開盤換成別天之後沒有多的命中", 1, int(x.learned.mean() < f["全部", "evening"] and x.simple.mean() < f["全部", "evening"]))
    same("防呆：拿掉以後的資料", 1, int(y.gap.max() < 1e-9 and y.pool_same.all()))
    same("防呆：重跑前一晚的名單", 1, int(z.events[0] == z.same[0]))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    a = check(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
    a.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    print(a[~a.same].to_string())
    print(int(a.same.sum()), "of", len(a), "the same")
