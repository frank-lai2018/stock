"""Independent check of round 75. Pools, ranks and events come from the checking program of round 74, which works from the copied tables and imports none of the study programs;
what was on the screen is counted here from seen.csv with lists and sets; weights are checked by the slope of the likelihood, places, hits and gates are counted again.
Run:  python -X utf8 -W ignore research_lin_round75_audit.py [workers]"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
import math
import sys

import numpy as np
import pandas as pd

import research_lin_round74_audit as a74

HERE = Path(__file__).resolve().parents[1]
OUT = HERE / "research" / "lin_round75"
TASTE = [*a74.OLD, "tech"]
POCKET = ["named20", "seen20", "seen5", "ever", "seen_ever", "slip"]
QUARTERS, START = a74.QUARTERS, a74.START


@lru_cache(maxsize=1)
def screens():
    """(day, stocks on the screen, stocks in the title) of every stream, in order."""
    on = defaultdict(set)
    for r in a74.table(OUT / "seen.csv").itertuples():
        on[pd.Timestamp(r.day)].add(r.stock)
    return [(d, on.get(d, set()), set(s)) for d, s in a74.raw()["shows"]]


@lru_cache(maxsize=None)
def evening(t):
    """Pool, the 18 conditions, and titles plus screens of the last 20 streams."""
    w = a74.raw()
    pool, ranks, named = a74.evening(t)
    past = [x for x in screens() if x[0] <= w["days"][t]]
    slip = set(w["slips"][w["slips"].shown <= w["days"][t]].stock)
    titled, shown = {s for x in past for s in x[2]}, {s for x in past for s in x[1]}
    v = np.zeros((len(pool), 6))
    for s, j in w["at"].items():
        v[j] = [sum(s in x[2] for x in past[-20:]), sum(s in x[1] for x in past[-20:]), sum(s in x[1] for x in past[-5:]), s in titled, s in shown, s in slip]
    size = 2 * np.log(1 + v) / np.log(1 + np.array([20, 20, 5, 1, 1, 1]))
    return pool, np.column_stack([ranks[:, [a74.NEW.index(k) for k in TASTE]], size]), v


def slope(case):
    """Slope of the penalised likelihood at the saved weights."""
    month, weights, ridge = case
    w, at = np.array(weights), a74.raw()["at"]
    events = [r for r in a74.happened() if r["known"] < pd.Timestamp(month + "-01") and evening(r["t"])[0][at[r["stock"]]]]
    together = defaultdict(set)
    for r in events:
        together[r["t"]].add(at[r["stock"]])
    g = -ridge * w
    for r in events:
        pool, x, v = evening(r["t"])
        rest = [k for k in np.flatnonzero(pool) if k not in together[r["t"]] and (r["kind"] == "slip" or v[k, 0] == 0)]
        x = x[[at[r["stock"]], *rest]]
        s = x @ w
        q = np.exp(s - s.max())
        g += x[0] - q @ x / q.sum()
    return month, len(events), float(np.abs(g).max())


def lists(case):
    """Both ways of one evening: the place of every stock asked about, whether it is on the two lists of ten, and the twenty stocks themselves."""
    t, stocks, w = case
    pool, x, v = evening(t)
    ids, score = a74.raw()["ids"], x @ np.array(w)
    on = [j for j in np.flatnonzero(pool)]
    ranked = sorted(on, key=lambda j: -score[j])
    first = sorted(on, key=lambda j: (-(v[j, 0] + v[j, 1]), -x[j, 0]))[:10]
    second = [j for j in ranked if j not in first][:10]
    at = a74.raw()["at"]
    return t, {s: (ranked.index(at[s]) + 1 if at[s] in ranked else 9999, at[s] in first or at[s] in second, tuple(v[at[s]])) for s in stocks}, {ids[j] for j in ranked[:20]}, {ids[j] for j in [*first, *second]}


def check(workers):
    rows = []
    def same(what, program, own, close=1e-6):
        ok = program == own if isinstance(program, str) else abs(float(program) - float(own)) <= close or (math.isnan(float(program)) and math.isnan(float(own)))
        rows.append(dict(what=what, program=program, audit=own, same=bool(ok)))
    w, e = a74.raw(), a74.happened()
    days, weights, d = list(w["days"]), a74.table(OUT / "weights.csv"), a74.table(OUT / "tests.csv", parse_dates=["day"])
    get = {r.month: r for r in weights[weights.way == "screen"].itertuples()}
    keys = [*TASTE, *POCKET]
    month_of = lambda t: (days[t + 1] if t + 1 < len(days) else days[t] + pd.offsets.BDay(1)).strftime("%Y-%m")
    need = defaultdict(set)
    for r in e:
        if r["day"] >= START:
            need[r["t"]].add(r["stock"])
    need[len(days) - 1] |= set()
    with ProcessPoolExecutor(workers) as pool:
        slopes = pool.map(slope, [(k, [getattr(r, c) for c in keys], r.ridge) for k, r in sorted(get.items())[::-1]])
        made = {t: q for t, *q in pool.map(lists, [(t, sorted(s), [getattr(get[month_of(t)], c) for c in keys]) for t, s in sorted(need.items())], chunksize=8)}
        for month, n, g in slopes:
            same(f"權重 {month} 學了幾筆", int(getattr(get[month], "events")), n)
            same(f"權重 {month} 斜率是零", 0, g, .05)
    hit = defaultdict(list)
    then = a74.table(HERE / "research" / "lin_round74" / "tests.csv", parse_dates=["day"])
    then = then[then.way == "no_chips"].set_index(["kind", "day", "stock"]).position
    for r in e:
        if r["day"] < START:
            continue
        g = d[(d.kind == r["kind"]) & (d.day == r["day"]) & (d.stock == r["stock"])].set_index("way")
        place, two, v = made[r["t"]][0][r["stock"]]
        name = f"{r['day'].date()} {r['stock']}"
        same(f"甲的名次 {name}", g.position["screen"], place, 1.01)
        same(f"乙有沒有 {name}", str(g.in20["two"]), str(bool(two)))
        same(f"畫面出現幾場 {name}", int(g.seen20["screen"]), int(v[1]))
        same(f"上一輪的名次 {name}", g.position["before"], then[r["kind"], r["day"], r["stock"]])
        hit["screen"].append((r["kind"], r["day"], place <= 20, bool(v[3])))
        hit["two"].append((r["kind"], r["day"], bool(two), bool(v[3])))
        hit["before"].append((r["kind"], r["day"], then[r["kind"], r["day"], r["stock"]] <= 20, bool(v[3])))
    f, g = a74.table(OUT / "found.csv").set_index(["kind", "part", "way"]).top20, a74.table(OUT / "verdict.csv").set_index(["way", "gate"])
    share = lambda x: 100 * sum(q[2] for q in x) / len(x)
    for way, v in hit.items():
        slip, new = [q for q in v if q[0] == "slip"], [q for q in v if not q[3]]
        same(f"前 20 名 {way}", f["slip", "全部", way], share(slip))
        same(f"從沒標過 {way}", f["both", "從沒標過", way], share(new))
        each = [share([q for q in slip if str(pd.Period(q[1], "Q")) == k]) for k in QUARTERS]
        for k, x in zip(QUARTERS, each):
            same(f"{k} {way}", f["slip", k, way], x)
        if way != "before":
            gap = defaultdict(int)
            for a, b in zip(slip, [q for q in hit["before"] if q[0] == "slip"]):
                gap[a[1].strftime("%Y-%m")] += int(a[2]) - int(b[2])
            more, chance = share(slip) - share([q for q in hit["before"] if q[0] == "slip"]), a74.signs(gap.values())
            same(f"標準一，差幾點 {way}", g.value[way, "比上一輪最好的還好"], more)
            same(f"標準一，碰巧的機會 {way}", g.other[way, "比上一輪最好的還好"], chance, 1.5)
            for k, x in zip(("比上一輪最好的還好", "抓得到一半", "每一季都穩定", "新股票也抓得到"), (more > 0 and chance < 2.5, share(slip) >= 50, min(each) >= 100 / 3, share(new) >= 100 / 3)):
                same(f"過不過：{way} {k}", str(g.passed[way, k]), str(bool(x)))
    # was it on the screen before the purchase?
    s, groups = a74.table(OUT / "screened.csv", parse_dates=["day"]).set_index(["day", "stock"]), defaultdict(list)
    for r in a74.bought():
        past = [x for x in screens() if x[0] <= days[r["t"]]]
        on = [x[0] for x in past if r["stock"] in x[1]]
        q = s.loc[(r["day"], r["stock"])]
        name = f"{r['day'].date()} {r['stock']}"
        same(f"買進前畫面出現幾場 {name}", int(q.times), len(on))
        same(f"買進前 20 場 {name}", int(q.seen20), sum(r["stock"] in x[1] for x in past[-20:]))
        same(f"第一次在幾天前 {name}", q["first"], r["t"] + 1 - a74.day_index(on[0]) if on else math.nan)
        groups["近 20 場標過" if any(r["stock"] in x[2] for x in past[-20:]) else "更早標過" if any(r["stock"] in x[2] for x in past) else "從沒標過"].append((sum(r["stock"] in x[1] for x in past[-20:]) > 0, len(on) > 0))
    m = a74.table(OUT / "screened_summary.csv").set_index("group")
    for k, v in groups.items():
        same(f"{k} 幾筆", int(m.purchases[k]), len(v))
        same(f"{k} 近 20 場畫面有", int(m.seen20[k]), sum(x[0] for x in v))
        same(f"{k} 以前畫面有", int(m.seen[k]), sum(x[1] for x in v))
    # what became of the stocks on the screen
    n, bought_on, said_on = a74.table(OUT / "later.csv").set_index("what"), defaultdict(set), defaultdict(set)
    for r in a74.bought():
        bought_on[r["t"] + 1].add(r["stock"])
    for day, _, titled in screens():
        said_on[a74.day_index(day)] |= titled
    count = [0, 0, 0]
    for k, (day, on, titled) in enumerate(screens()):
        t = a74.day_index(day)
        if day < START or t >= len(days) - 10 or (k + 1 < len(screens()) and a74.day_index(screens()[k + 1][0]) == t):
            continue
        pool, recent = a74.evening(t)[0], set().union(*(x[2] for x in screens()[max(0, k - 19):k + 1]))
        x = [q for q in on if q in w["at"] and pool[w["at"][q]] and q not in recent]
        b, c = set().union(*(bought_on[u] for u in range(t + 1, t + 11))), set().union(*(said_on[u] for u in range(t + 1, t + 11)))
        count = [count[0] + len(x), count[1] + len([q for q in x if q in b]), count[2] + len([q for q in x if q in b or q in c])]
    same("這一場畫面上、近 20 場沒標過的股票", int(n.stocks["這一場畫面上有"]), count[0])
    same("之後 10 天被買進", n.bought["這一場畫面上有"], 100 * count[1] / count[0])
    same("之後 10 天被買進或標出", n.either["這一場畫面上有"], 100 * count[2] / count[0])
    x = a74.table(OUT / "tonight.csv")
    for way, k in (("screen", 1), ("two", 2)):
        same(f"最後一晚的名單 {way}", " ".join(sorted(x[x.way == way].stock)), " ".join(sorted(made[len(days) - 1][k])))
    x, y, z = (a74.table(OUT / f"{k}.csv") for k in ("swapped", "forgetful", "same_as_before"))
    same("防呆：換成別檔之後回到沒有畫面的水準", 1, int(abs(x.hit.mean() - f["slip", "全部", "no_screen"]) < 3))
    same("防呆：拿掉以後的資料", 1, int(y.gap.max() < 1e-9 and y.pool_same.all()))
    same("防呆：重跑上一輪", 1, int(z.events[0] == z.same[0]))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    a = check(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
    a.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    print(a[~a.same].to_string())
    print(int(a.same.sum()), "of", len(a), "the same")
