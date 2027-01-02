"""Independent check of round 124: ranks of the ratios, the breakouts of every evening and what came after them are worked out again with plain loops, sampled accounts of all three ways are kept one by one,
and gates and tables are worked out again without importing the main program or the programs of rounds 52 to 70.
Run:  python -X utf8 -W ignore research_lin_round124_audit.py [workers]"""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import itertools
import os
import sys

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

from research_lin_round51_audit import critical
from research_lin_round52_audit import SPANS as DATES
from research_lin_round60_audit import FULL, KEYS, PERIODS, TODAY, middle, seen, share
from research_lin_round61_audit import company
from research_lin_round62_audit import dealt
from research_lin_round63_audit import prices_of
from research_lin_round121_audit import deepest, purse

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round124", HERE / ".local" / "lin_round124"
GROUPS, WHO, SPANS, WAYS = ("electronics", "others"), ("Q", "E2", "others"), (*PERIODS, FULL), ("now", "fair", "fair_random")
AFTER, EVERY = (5, 20, 40, 60), 50


def ranked(who, key):
    """For every day and stock the part of the profitable pool with a lower ratio, one number at a time."""
    p, per = prices_of(who, key), pd.read_pickle(LOCAL / "per.pkl")
    per = {d: row for d, row in zip(per.index, per.to_dict("records"))}
    out = np.full(p.c.shape, np.nan)
    for i, day in enumerate(p.days):
        row = per.get(day)
        if row is None or i < 19:
            continue
        mine = [float(row.get(s, np.nan)) for s in p.ids]
        amount = p.amt[i - 19:i + 1].sum(axis=0) / 20
        base = [v for v, a, c, t in zip(mine, amount, p.c[i], p.then[i]) if v > 0 and a >= 20e6 and c == c and t]
        if len(base) < 30:
            continue
        base = np.array(base)
        for j, v in enumerate(mine):
            if v > 0:
                out[i, j] = ((base < v).sum() + .5 * (base == v).sum()) / len(base)
    return p, out


def marks(case):
    """The ranks, and every breakout with enough revenue growth in a rising market with what came after it."""
    who, key = case
    p, rank = ranked(who, key)
    a = company("others" if who == "others" else "Q", key)
    m = seen(a, TODAY | dict(traits=0), False, None)
    at, T, rows = {str(s): j for j, s in enumerate(p.ids)}, len(m.days), []
    for k, i in enumerate(m.t):
        if not m.above[i]:
            continue
        for j in np.flatnonzero(m.ok[k]):
            r = rank[i, at[str(m.ids[j])]]
            after = []
            for h in AFTER:
                if i + 1 + h >= T:
                    after.append(np.nan)
                    continue
                s = next((d for d in range(i + 1 + h, T) if m.sell[d, j]), None)
                after.append(100 * ((m.last[-1, j] if s is None else m.o[s, j]) / m.o[i + 1, j] - 1))
            rows.append((f"{m.days[i].year}Q{(m.days[i].month + 2) // 3}", int(i), r, *after))
    return who, key, rank, rows


def gap(rows, h, mark):
    """Slope of the outcome on the mark (0 or 1) after both lose the average of their evening."""
    days, top, low = {}, 0., 0.
    for _, i, r, *after in rows:
        if r == r and after[h] == after[h]:
            days.setdefault(i, []).append((float(mark(r)), after[h]))
    flat = [v for d in days.values() for v in d]
    yes = sum(1 for v in flat if v[0] == 1)
    if yes < 3 or len(flat) - yes < 3:
        return None
    for d in days.values():
        mx, my = sum(v[0] for v in d) / len(d), sum(v[1] for v in d) / len(d)
        top += sum((x - mx) * (y - my) for x, y in d)
        low += sum((x - mx) ** 2 for x, _ in d)
    return (top / low, yes, len(flat) - yes) if low > 1e-12 else None


def account(case):
    who, key, n, x, cut, rank = case
    m = seen(company(who, key), x, who == "E2", x["day"])
    want = m.ok & np.array([bool(m.above[i]) for i in m.t])[:, None]
    dear, some = np.zeros(want.shape, bool), np.zeros(want.shape, bool)
    for k, i in enumerate(m.t):
        for j in np.flatnonzero(want[k]):
            dear[k, j] = rank[i, j] >= cut
        many = int(dear[k].sum())
        if many:
            u = np.random.default_rng([124, 3, n, m.days[i].toordinal()]).random(want.shape[1])
            some[k, [j for j in np.argsort(u, kind="stable") if want[k, j]][:many]] = True
    out, growth, quarter = {}, {}, np.array([f"{d.year}Q{d.quarter}" for d in m.days])
    ends = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])]
    for way, ok in dict(now=want, fair=want & ~dear, fair_random=want & ~some).items():
        money, counts, *_ = purse(SimpleNamespace(**vars(m) | dict(ok=ok)), x, "now")
        for name, s, z in DATES[key]:
            on = np.flatnonzero((m.days >= s) & (m.days < z))
            lo, hi = on[0] - 1, on[-1] + 1
            years = (m.days[hi - 1] - m.days[lo]).days / 365.25
            out[way, name] = (middle([100 * ((v[hi - 1] / v[lo]) ** (1 / years) - 1) for v in money]), 100 * middle([deepest(v[lo:hi] / v[lo]) for v in money]), middle(counts[:, on].sum(axis=1).tolist()))
        growth[way] = pd.Series(np.diff(np.log(money[:, [m.t0 - 1, *ends]]).mean(axis=0)), index=quarter[ends])
    return (who, key, n), out, growth, dict(wanted=int(want.sum()), out=int(dear.sum()))


def run(workers=4):
    rows = []

    def check(what, theirs, mine, close=1e-5):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name: pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig")
    own, rng = dealt(), np.random.default_rng([124, 2])
    cuts = {n: (1 / 2, 2 / 3, 3 / 4)[k % 3] for n, k in zip(own, rng.permutation(500))}
    with ProcessPoolExecutor(workers) as pool:
        first = list(pool.map(marks, [(w, k) for w in GROUPS for k in KEYS], chunksize=1))
        rank = {}
        for who, key, table, _ in first:
            ids = [str(s) for s in prices_of(who, key).ids]
            with np.load(LOCAL / f"rank_{who}_{key}.npz") as f:
                assert list(f["ids"]) == ids
                both = np.isfinite(table) & np.isfinite(f["rank"])
                check(f"{who} {key} 排名有無不同的格數", 0, int((np.isfinite(table) != np.isfinite(f["rank"])).sum()))
                check(f"{who} {key} 排名最大差異", 0., float(np.abs(table[both] - f["rank"][both]).max()), 1e-6)
            rank[who, key] = table
        jobs = [(w, k, n, own[n], cuts[n], rank["others" if w == "others" else "electronics", k]) for k in KEYS[::-1] for w in WHO for n in list(own)[::EVERY]]
        books = list(pool.map(account, jobs, chunksize=1))
    # first part
    q, mine = {(v.who, v.kind, int(v.hold), v.quarter): v for v in r("quarters").itertuples(index=False)}, {}
    for who in GROUPS:
        groups = {}
        for w, _, _, x in first:
            if w == who:
                for v in x:
                    groups.setdefault(v[0], []).append(v)
        for quarter, x in groups.items():
            for kind, mark in (("fair", lambda v: v < 2 / 3), ("cheap", lambda v: v < 1 / 3)):
                for h, days in enumerate(AFTER):
                    got = gap(x, h, mark)
                    if got:
                        mine[who, kind, days, quarter] = got
    check("第一部分季數", len(q), len(mine))
    for k, (value, yes, no) in mine.items():
        check(f"{k} 差距", q[k].value if k in q else 9e9, value, 1e-4)
        check(f"{k} 筆數", float(q[k].yes * 1e4 + q[k].no) if k in q else 9e9, float(yes * 1e4 + no))
    span, ranges = (lambda y: "2012-16" if int(y[:4]) < 2017 else "2017-23" if int(y[:4]) < 2024 else "2024-26"), {}
    for v in r("comparisons").itertuples(index=False):
        x = [g[0] for k, g in mine.items() if k[:3] == (v.who, v.kind, v.hold) and v.period in ("全部", span(k[3]))]
        mean, half = sum(x) / len(x), critical(len(x) - 1, .01) * float(np.std(x, ddof=1)) / len(x) ** .5
        for what, a, b in (("平均", v.value, mean), ("下限", v.low, mean - half), ("上限", v.high, mean + half)):
            check(f"{v.who} {v.kind} {v.hold} {v.period} {what}", a, b, .005)
        ranges[v.who, v.kind, v.hold, v.period] = mean - half, mean + half
    side = [1 if ranges[w, "fair", 40, "全部"][0] > 0 else -1 if ranges[w, "fair", 40, "全部"][1] < 0 else 0 for w in GROUPS]
    check("第一部分判定", str(r("judged").answer[0]), {(1, 1): "說對了", (-1, -1): "說反了", (1, 0): "只在電子股對", (0, 1): "只在非電子股對"}.get(tuple(side), "看不出來"))
    # second part
    d = r("results")
    acc = {(v.who, v.way, int(v.n), v.segment): (v.cagr, v.mdd, v.entries) for v in d.itertuples()}
    many, grown = d.drop_duplicates(["who", "n", "account"]).set_index(["who", "account", "n"]), {w: pd.read_pickle(LOCAL / f"quarters_{w}.pkl") for w in WHO}
    check("帳戶結果表列數", len(d), 500 * 3 * 3 * 4)
    for (who, key, n), out, growth, count in books:
        for (way, p), v in out.items():
            check(f"{who} 第 {n} 組 {way} {p} 三個數字最大差異", 0., max(abs(a - b) for a, b in zip(acc[who, way, n, p], v)))
        for way, v in growth.items():
            check(f"{who} 第 {n} 組 {way} {key} 每季成長最大差異", 0., float(np.abs(grown[who][way, n].loc[v.index] - v).max()), 1e-6)
        for k, v in count.items():
            check(f"{who} 第 {n} 組 {key} {k}", int(many.loc[(who, key, n), k]), v)
    minus = lambda who, way, base, p, k: [acc[who, way, n, p][k] - acc[who, base, n, p][k] for n in own]
    for v in r("against").itertuples():
        for k, what in enumerate(("cagr", "mdd", "entries")):
            check(f"差距 {v.way}-{v.base} {v.who} {v.segment} {what}", getattr(v, what), middle(minus(v.who, v.way, v.base, v.segment, k)))
        check(f"差距 {v.way}-{v.base} {v.who} {v.segment} 變好的組", v.better, share(minus(v.who, v.way, v.base, v.segment, 0), lambda q: q > 1e-10))
    y, by_year = r("years").set_index(["who", "year"]), {}
    for who in WHO:
        for way in WAYS:
            got = {}
            for k in grown[who].index:
                got[int(k[:4])] = got.get(int(k[:4]), 0.) + 100 * float(np.mean(grown[who][way].loc[k].to_numpy()))
            by_year[who, way] = got
            check(f"{who} {way} 每年成長最大差異", 0., max(abs(float(y.loc[(who, k), way]) - v) for k, v in got.items()))
    signs, g = np.array(list(itertools.product((1, -1), repeat=15)), np.int8), r("gates").set_index(["who", "gate"])
    check("標準列數", len(g), 12)
    for who in ("Q", "E2"):
        change = np.array([by_year[who, "fair"][k] - by_year[who, "now"][k] for k in sorted(by_year[who, "now"])])
        low = lambda w, base, spans, k=0: min(middle(minus(w, "fair", base, p, k)) for p in spans)
        for gate, v, passed in (("大多數數字都賺更多", share(minus(who, "fair", "now", FULL, 0), lambda q: q > 1e-10), lambda q: q >= 75), ("三個時期都沒有少賺", low(who, "now", PERIODS), lambda q: q >= -1e-10),
                                ("回檔沒有變深", low(who, "now", PERIODS, 1), lambda q: q >= -1 - 1e-10), ("不是碰巧", 100 * float(np.mean(signs @ change >= change.sum() - 1e-10)), lambda q: q < 5),
                                ("換一群股票也有用", low("others", "now", ("2012-16", FULL)), lambda q: q > 1e-10), ("贏過隨便挑", low(who, "fair_random", ("2012-16", FULL)), lambda q: q > 1e-10)):
            check(f"{who} {gate} 數值", float(g.loc[(who, gate), "value"]), float(v))
            check(f"{who} {gate} 判定", str(bool(g.loc[(who, gate), "passed"])), str(bool(passed(v))))
    s = r("same_as_before")
    check("和前輪存檔核對的筆數", float(s.runs.sum()), 6000.)
    check("和前輪存檔的最大差異", 0., float(s[["cagr", "mdd", "entries"]].max().max()))
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    return out


if __name__ == "__main__":
    a = run(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
    print(a[~a.same].head(60).to_string(), f"\n{int(a.same.sum())} of {len(a)} the same")
