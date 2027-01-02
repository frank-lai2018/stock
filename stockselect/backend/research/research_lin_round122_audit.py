"""Independent check of round 122: sampled groups of accounts are kept one by one (the purses of the check of round 121), the money is split and set back day by day in plain numbers,
equal depth is found by halving, and gates and tables are worked out again without importing the main program.
Run:  python -X utf8 -W ignore research_lin_round122_audit.py [workers]"""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import itertools
import os
import sys

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

from research_lin_round52_audit import SPANS as DATES
from research_lin_round60_audit import FULL, KEYS, PERIODS, middle, seen, share
from research_lin_round61_audit import company
from research_lin_round62_audit import dealt
from research_lin_round121_audit import deepest, purse, scaled

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL, WHO, SAMPLE = HERE / "research" / "lin_round122", HERE / ".local" / "lin_round122", ("Q", "E2", "others"), (0, 57)
IN, OUTWARD = dict(rule=.007, fund=.001425 + .001), dict(rule=.007, fund=.001425 + .001 + .001)


def divided(paths, kinds, weights, days, start, reset=True):
    """One split account in plain numbers: a purse for every part, set back at the close of the first trading day of a new year."""
    purses = [w / (1 + IN["fund"]) if k == "fund" else w for w, k in zip(weights, kinds)]
    out, burnt, begun = [1.] * start, 0., days[start].year
    for d in range(start, len(days)):
        purses = [p * v[d] / v[d - 1] for p, v in zip(purses, paths)]
        if reset and days[d].year != days[d - 1].year and days[d].year != begun:
            whole = sum(purses)
            cost = 0.
            for p, w, k in zip(purses, weights, kinds):
                cost += (w * whole - p) * IN[k] if p < w * whole else (p - w * whole) * OUTWARD[k]
            burnt += cost / whole
            purses = [w * (whole - cost) for w in weights]
        out.append(sum(purses))
    return np.array(out), burnt


def group(case):
    key, rows = case
    ns, equity, counts = [n for n, _ in rows], {}, {}
    for who in WHO:
        for n, x in rows:
            m = seen(company(who, key), x, who == "E2", x["day"])
            money, many, _, _, close = purse(m, x, "now")
            equity[who, n], counts[who, n] = money, many
    days, t0, N = m.days, m.t0, 200
    first = next(c for c in close if c is not None)
    fund = np.array([first if c is None else c for c in close], float)
    paths, burnt = {}, {}

    def keep(name, parts, kinds, weights, reset=True):
        got = [divided([p[j] if p.ndim == 2 else p for p in parts], kinds, weights, days, t0, reset) for j in range(N)]
        paths[name], burnt[name] = np.array([g[0] for g in got]), np.median([g[1] for g in got])

    for who in WHO:
        keep((who, None, "five"), [equity[who, n] for n in ns], ["rule"] * 5, [.2] * 5)
        for n in ns:
            paths[who, n, "now"], burnt[who, n, "now"] = equity[who, n], 0.
            paths[who, n, "five"], burnt[who, n, "five"] = paths[who, None, "five"], burnt[who, None, "five"]
            for name, part, reset in (("half", .5, True), ("half30", .3, True), ("half70", .7, True), ("never", .5, False)):
                keep((who, n, name), [equity[who, n], fund], ["rule", "fund"], [1 - part, part], reset)
        del paths[who, None, "five"]
    for n in ns:
        keep(("both", n, "both"), [equity["Q", n], equity["E2", n]], ["rule"] * 2, [.5, .5])
    results, pairs, growth, span = {}, {}, {}, (days[-1] - days[t0 - 1]).days / 365.25
    for name, s, z in DATES[key]:
        on = np.flatnonzero((days >= s) & (days < z))
        a, b = on[0] - 1, on[-1] + 1
        years = (days[b - 1] - days[a]).days / 365.25
        rate = lambda v: 100 * ((v[-1] / v[0]) ** (1 / years) - 1)
        for (who, n, way), p in paths.items():
            bought = {"five": [counts[who, i] for i in ns] if way == "five" else None, "both": [counts["Q", n], counts["E2", n]]}.get(way) or [counts[who, n]]
            results[who, n, name, way] = (middle([rate(v[a:b]) for v in p]), 100 * middle([deepest(v[a:b] / v[a]) for v in p]), middle([sum(c[j, on].sum() for c in bought) for j in range(N)]) / years, 100 * burnt[who, n, way] / span)
        for who, n, way, base in [(w, n, *v) for w in WHO for n in ns for v in (("half", "now"), ("half", "etf"), ("five", "now"))] + [("both", n, "both", w) for n in ns for w in ("Q", "E2")]:
            other = np.repeat(fund[None], N, axis=0) if base == "etf" else paths[(base if way == "both" else who), n, "now"]
            both, falls, logs = [], [], np.zeros((N, b - a))
            for j in range(N):
                p, q = paths[who, n, way][j, a:b] / paths[who, n, way][j, a], other[j, a:b] / other[j, a]
                x, y = deepest(p), deepest(q)
                falls.append((x, y))
                p, q = scaled(p, y)[1] if x < y else p, scaled(q, x)[1] if y < x else q
                both.append((rate(p), rate(q), deepest(p)))
                logs[j] = np.log(p) - np.log(q)
            even, base_even, depth = (middle([v[k] for v in both]) for k in range(3))
            pairs[who, n, name, way, base] = (100 * (middle([v[0] for v in falls]) - middle([v[1] for v in falls])), 100 * depth, even, base_even)
            if name in ("2012-16", FULL):
                line, y = logs.mean(axis=0), np.array([d.year for d in days[a:b]])
                last = 0.
                for v in sorted(set(y[1:])):
                    at = line[np.flatnonzero(y == v)[-1]]
                    growth[who, n, way, base, int(v)], last = 100 * (at - last), at
    return results, pairs, growth


def run(workers=4):
    rows = []

    def check(what, theirs, mine, close=1e-5):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name: pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig")
    own = dealt()
    hundred = np.random.default_rng(122).permutation(np.array(list(own))).reshape(100, 5)
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(group, [(k, [(int(n), own[int(n)]) for n in hundred[g]]) for k in KEYS[::-1] for g in SAMPLE], chunksize=1))
    d, p, y = r("results"), r("pairs"), r("years")
    acc = {(v.who, int(v.n), v.segment, v.way): (v.cagr, v.mdd, v.entries, v.cost) for v in d.itertuples()}
    two = {(v.who, int(v.n), v.segment, v.way, v.base): (v.shallower, v.depth, v.even, v.other) for v in p.itertuples()}
    single = pd.read_pickle(LOCAL / "years.pkl").set_index(["who", "n", "way", "base", "year"]).change.to_dict()
    for results, pairs, growth in done:
        for k, v in results.items():
            for what, theirs, mine in zip(("年化", "最大回檔", "買進次數", "調整成本"), acc[k], v):
                check(f"{k} {what}", theirs, mine, .005)                          # the stored prices of 0050 are rounded, these are not
        for k, v in pairs.items():
            for what, theirs, mine in zip(("淺多少", "共同深度", "一樣深", "對照一樣深"), two[k], v):
                check(f"{k} {what}", theirs, mine, .005)
        for k, v in growth.items():
            check(f"{k} 每年成長差距", single[k], v, .01)
    # tables, from the saved numbers of all 500
    bench = pd.read_csv(HERE / "research" / "lin_round52" / "etf.csv", encoding="utf-8-sig").set_index("segment")
    spans, yearly = (*PERIODS, FULL), {}
    for (who, n, way, base, year), v in single.items():
        yearly.setdefault((who, way, base, year), []).append(v)
    for v in y.itertuples():
        check(f"{v.who} {v.way}-{v.base} {v.year} 平均", v.change, float(np.mean(yearly[v.who, v.way, v.base, v.year])))
    gain = lambda who, way, base, s: [two[who, n, s, way, base][2] - two[who, n, s, way, base][3] for n in own]
    for v in r("against").itertuples():
        g = gain(v.who, v.way, v.base, v.segment)
        check(f"差距 {v.who} {v.way}-{v.base} {v.segment}", v.gain, middle(g))
        check(f"差距 {v.who} {v.way}-{v.base} {v.segment} 變好的組", v.better, share(g, lambda q: q > 1e-10))
        check(f"差距 {v.who} {v.way}-{v.base} {v.segment} 淺多少", v.shallower, middle([two[v.who, n, v.segment, v.way, v.base][0] for n in own]))
    for v in r("levels").itertuples():
        x = [acc[v.who, n, v.segment, v.way] for n in own]
        for k, what in enumerate(("cagr", "mdd", "entries", "cost")):
            check(f"中間值 {v.who} {v.way} {v.segment} {what}", getattr(v, what), middle([q[k] for q in x]))
        check(f"最差一成 {v.who} {v.way} {v.segment}", v.low, float(np.percentile([q[0] for q in x], 10)))
        check(f"贏過 0050 {v.who} {v.way} {v.segment}", v.ahead, share([q[0] for q in x], lambda q: q > bench.etf[v.segment]))
        check(f"比 0050 淺 {v.who} {v.way} {v.segment}", v.shallower, share([q[1] for q in x], lambda q: q > bench.etf_mdd[v.segment]))
    signs, table = np.array(list(itertools.product((1, -1), repeat=15)), np.int8), r("gates").set_index(["way", "who", "gate"])
    count = 0
    for way, who in [(w, k) for w in ("half", "five", "both") for k in ("Q", "E2")]:
        me, base = ("both", who) if way == "both" else (who, "now")
        mid = lambda s, w=me, b=base: middle(gain(w, way, b, s))
        change = np.array([np.mean(yearly[me, way, base, k]) for k in range(2012, 2027)])
        worst = lambda k, s: float(np.percentile([acc[who, n, s, k][0] for n in own], 10))
        want = {"跌得比較淺": (min(middle([two[me, n, s, way, base][0] for n in own]) for s in PERIODS), lambda v: v >= -1e-10),
                "比只照規則好": (min(mid(s) for s in PERIODS), lambda v: v >= -1e-10 and mid(FULL) > 1e-10),
                "大多數數字都有用": (share(gain(me, way, base, FULL), lambda q: q > 1e-10), lambda v: v >= 75),
                "不是碰巧": (100 * float(np.mean(signs @ change >= change.sum() - 1e-10)), lambda v: v < 5)}
        if way == "half":
            want["比只抱 0050 好"] = min(mid(s, b="etf") for s in PERIODS), lambda v: v >= -1e-10
        if way == "five":
            want["壞的那一成變好"] = min(worst("five", s) - worst("now", s) for s in ("2012-16", FULL)), lambda v: v >= 1 - 1e-10
        if way != "both":
            want["換一群股票也有用"] = min(mid(s, w="others") for s in ("2012-16", FULL)), lambda v: v > 1e-10
        for gate, (v, passed) in want.items():
            count += 1
            check(f"{way} {who} {gate} 數值", float(table.loc[(way, who, gate), "value"]), float(v))
            check(f"{way} {who} {gate} 判定", str(bool(table.loc[(way, who, gate), "passed"])), str(bool(passed(v))))
    check("標準列數", len(table), count)
    s = r("same_as_before")
    check("和前輪存檔核對的筆數", float(s.runs.sum()), 6000.)
    check("和前輪存檔的最大差異", 0., float(s[["cagr", "mdd", "entries"]].max().max()))
    check("不該改變任何事的分法，最大差異", 0., float(r("sane")[["halves", "nothing", "everything"]].max().max()), 1e-6)
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    return out


if __name__ == "__main__":
    a = run(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
    print(a[~a.same].head(60).to_string(), f"\n{int(a.same.sum())} of {len(a)} the same")
