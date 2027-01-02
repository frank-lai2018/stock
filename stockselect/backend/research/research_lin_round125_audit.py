"""Independent check of round 125: industries are read again from the monthly files, sampled accounts are kept one by one with plain counts of the stocks of every industry they hold, equal depth is found by halving,
and gates and tables are worked out again without importing the main program or the programs of rounds 52 to 70.
Run:  python -X utf8 -W ignore research_lin_round125_audit.py [workers]"""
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
from research_lin_round57_audit import TECH, offices
from research_lin_round60_audit import FULL, KEYS, PERIODS, middle, seen, share, trade
from research_lin_round61_audit import company
from research_lin_round62_audit import dealt
from research_lin_round121_audit import deepest, scaled

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL, WHO, WAYS, EVERY = HERE / "research" / "lin_round125", HERE / ".local" / "lin_round125", ("Q", "E2", "others"), ("now", "cap", "cap_random"), 60
SAME = {"生技醫療業": "生技醫療", "金融業": "金融保險", "觀光餐旅": "觀光事業", "油電燃氣業": "油電燃氣"}


def named(who, days, ids):
    """Industry of every stock on every day, by the monthly file whose revenue is known by then. Electronics: None in months in which the stock was filed elsewhere;
    the others: the latest industry outside electronics under which the stock was ever filed."""
    book, seen_, months = {}, {}, set()
    for (s, month), v in offices().items():
        if v[0]:
            book[s, month] = v[0]
            months.add(month)
    for month in sorted(months):
        for s in map(str, ids):
            v = book.get((s, month))
            if who == "others":
                v = v if v is not None and v not in TECH else seen_.get((s, month - 1))
            else:
                v = v if v in TECH else None
            seen_[s, month] = v
    out = []
    for d in days:
        month = d.year * 12 + d.month - 1 - (1 if d.day > 15 else 2)
        out.append([SAME.get(v, v) for v in (seen_.get((str(s), month)) for s in ids)])
    return out


def purse(m, x, groups, cap, n=200):
    """n accounts, one after the other, with at most `cap` stocks of a group; groups: one list of names a day, or None."""
    T, slots, todo, paths = len(m.days), x["slots"], {}, {}
    for k, i in enumerate(m.t):
        j = np.flatnonzero(m.ok[k]) if m.above[i] else ()
        if len(j):
            u = np.random.default_rng([62, 2, m.days[i].toordinal()]).random((n, len(m.ids)))[:, j].T + 2 * m.layer[k, j][:, None]
            todo[int(i) + 1] = j, np.argsort(-u, axis=0)
    money, counts, passed = np.ones((n, T)), np.zeros((n, T), int), np.zeros((n, T), int)
    for a in range(n):
        cash, held, coming, worth = 1., {}, 0., 1.
        for d in range(m.t0, T):
            cash, coming = cash + coming, 0.
            if d in todo:
                j, order = todo[d]
                for v in j[order[:, a]]:
                    v = int(v)
                    if v in held:
                        continue
                    if len(held) >= slots or cash < worth / slots * .5:
                        break
                    if groups is not None:
                        mine = groups[d - 1][v]
                        if mine is not None and sum(groups[d - 1][w] == mine for w in held) >= cap:
                            passed[a, d] += 1
                            continue
                    if (d, v) not in paths:
                        paths[d, v] = trade(m, d - 1, v, x["stop"], x["trail"])
                    put = min(worth / slots, cash)
                    cash -= put
                    held[v] = [put, d, *paths[d, v][:2]]
                    counts[a, d] += 1
            inside = 0.
            for v, (put, start, value, sold) in list(held.items()):
                if d - start == len(value) - 1 and sold:
                    coming += put * value[-1]
                    del held[v]
                else:
                    inside += put * value[d - start]
            worth = money[a, d] = cash + coming + inside
    return money, counts, passed


def account(case):
    who, key, n, x, cap = case
    m = seen(company(who, key), x, who == "E2", x["day"])
    real = named(who, m.days, m.ids)
    last = [None] * len(m.ids)
    for row in real:
        last = [v if v is not None else w for v, w in zip(row, last)]
    known = np.array([j for j, v in enumerate(last) if v is not None])
    drawn = np.random.default_rng([125, 2, n]).permutation(known)
    other = list(last)
    for j, k in zip(known, drawn):
        other[j] = last[k]
    got = dict(now=purse(m, x, None, 0), cap=purse(m, x, real, cap), cap_random=purse(m, x, [other] * len(m.days), cap))
    results, pairs, growth = {}, {}, {}
    for name, s, z in DATES[key]:
        on = np.flatnonzero((m.days >= s) & (m.days < z))
        a, b = on[0] - 1, on[-1] + 1
        years = (m.days[b - 1] - m.days[a]).days / 365.25
        rate = lambda v: 100 * (v[-1] ** (1 / years) - 1)
        cut = {w: [v[a:b] / v[a] for v in got[w][0]] for w in got}
        for w in got:
            results[who, n, name, w] = (middle([rate(v) for v in cut[w]]), 100 * middle([deepest(v) for v in cut[w]]), middle(got[w][1][:, on].sum(axis=1).tolist()), middle(got[w][2][:, on].sum(axis=1).tolist()))
        for w, base in (("cap", "now"), ("cap_random", "now"), ("cap", "cap_random")):
            both, falls, logs = [], [], []
            for p, q in zip(cut[w], cut[base]):
                i, k = deepest(p), deepest(q)
                falls.append((i, k))
                p, q = scaled(p, k)[1] if i < k else p, scaled(q, i)[1] if k < i else q
                both.append((rate(p), rate(q)))
                logs.append(np.log(p) - np.log(q))
            pairs[who, n, name, w, base] = (100 * (middle([v[0] for v in falls]) - middle([v[1] for v in falls])), middle([v[0] for v in both]), middle([v[1] for v in both]))
            if (w, base) == ("cap", "now") and name in ("2012-16", FULL):
                line, y, before = np.mean(logs, axis=0), np.array([d.year for d in m.days[a:b]]), 0.
                for v in sorted(set(y[1:])):
                    at = line[np.flatnonzero(y == v)[-1]]
                    growth[who, n, int(v)], before = 100 * (at - before), at
    return results, pairs, growth


def run(workers=4):
    rows = []

    def check(what, theirs, mine, close=1e-4):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name: pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig")
    own = dealt()
    caps = {n: (2, 3)[k % 2] for n, k in zip(own, np.random.default_rng([125, 1]).permutation(500))}
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(account, [(w, k, n, own[n], caps[n]) for k in KEYS[::-1] for w in WHO for n in list(own)[::EVERY]], chunksize=1))
    d, p, y = r("results"), r("pairs"), r("years")
    acc = {(v.who, int(v.n), v.segment, v.way): (v.cagr, v.mdd, v.entries, v.passed) for v in d.itertuples()}
    two = {(v.who, int(v.n), v.segment, v.way, v.base): (v.shallower, v.even, v.other) for v in p.itertuples()}
    single = pd.read_pickle(LOCAL / "years.pkl").set_index(["who", "n", "year"]).change.to_dict()
    check("帳戶結果表列數", len(d), 500 * 3 * 3 * 4)
    for results, pairs, growth in done:
        for k, v in results.items():
            for what, a, b in zip(("年化", "最大回檔", "買進次數", "跳過次數"), acc[k], v):
                check(f"{k} {what}", a, b)
        for k, v in pairs.items():
            for what, a, b in zip(("淺多少", "一樣深", "對照一樣深"), two[k], v):
                check(f"{k} {what}", a, b)
        for k, v in growth.items():
            check(f"{k} 每年成長差距", single[k], v)
    yearly = {}
    for (who, n, year), v in single.items():
        yearly.setdefault((who, year), []).append(v)
    for v in y.itertuples():
        check(f"{v.who} {v.year} 平均", v.change, float(np.mean(yearly[v.who, v.year])))
    gain = lambda who, way, base, s: [two[who, n, s, way, base][1] - two[who, n, s, way, base][2] for n in own]
    for v in r("against").itertuples():
        g = gain(v.who, v.way, v.base, v.segment)
        check(f"差距 {v.who} {v.way}-{v.base} {v.segment}", v.gain, middle(g))
        check(f"差距 {v.who} {v.way}-{v.base} {v.segment} 變好的組", v.better, share(g, lambda q: q > 1e-10))
        check(f"差距 {v.who} {v.way}-{v.base} {v.segment} 淺多少", v.shallower, middle([two[v.who, n, v.segment, v.way, v.base][0] for n in own]))
    for v in r("levels").itertuples():
        for k, what in enumerate(("cagr", "mdd", "entries", "passed")):
            check(f"中間值 {v.who} {v.way} {v.segment} {what}", getattr(v, what), middle([acc[v.who, n, v.segment, v.way][k] for n in own]))
    for v in r("by_cap").itertuples():
        check(f"上限 {v.cap} {v.who} {v.segment}", v.gain, middle([two[v.who, n, v.segment, "cap", "now"][1] - two[v.who, n, v.segment, "cap", "now"][2] for n in own if caps[n] == v.cap]))
    signs, table = np.array(list(itertools.product((1, -1), repeat=15)), np.int8), r("gates").set_index(["who", "gate"])
    check("標準列數", len(table), 12)
    for who in ("Q", "E2"):
        mid, change = (lambda s, w=who, b="now": middle(gain(w, "cap", b, s))), np.array([np.mean(yearly[who, k]) for k in range(2012, 2027)])
        for gate, v, passed in (("跌得比較淺", min(middle([two[who, n, s, "cap", "now"][0] for n in own]) for s in PERIODS), lambda q: q >= -1e-10), ("比現行好", min(mid(s) for s in PERIODS), lambda q: q >= -1e-10 and mid(FULL) > 1e-10),
                                ("大多數數字都有用", share(gain(who, "cap", "now", FULL), lambda q: q > 1e-10), lambda q: q >= 75), ("不是碰巧", 100 * float(np.mean(signs @ change >= change.sum() - 1e-10)), lambda q: q < 5),
                                ("換一群股票也有用", min(mid(s, "others") for s in ("2012-16", FULL)), lambda q: q > 1e-10), ("贏過隨便分組", min(mid(s, b="cap_random") for s in ("2012-16", FULL)), lambda q: q > 1e-10)):
            check(f"{who} {gate} 數值", float(table.loc[(who, gate), "value"]), float(v))
            check(f"{who} {gate} 判定", str(bool(table.loc[(who, gate), "passed"])), str(bool(passed(v))))
    s = r("same_as_before")
    check("和前輪存檔核對的筆數", float(s.runs.sum()), 6000.)
    check("和前輪存檔的最大差異", 0., float(s[["cagr", "mdd", "entries"]].max().max()))
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    return out


if __name__ == "__main__":
    a = run(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
    print(a[~a.same].head(60).to_string(), f"\n{int(a.same.sum())} of {len(a)} the same")
