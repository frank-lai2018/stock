"""Independent check of round 55: every trade is followed day by day with plain loops, then accounts, lists, thresholds, groups and gates are worked out again
from the raw arrays (the plain market written for the audit of round 52), without importing round 55 or its programs."""
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from research_lin_round52_audit import SPANS, ready, summary
from research_lin_round54_audit import books, candidates, random_list

HERE = Path(__file__).resolve().parents[1]
OUT = HERE / "research" / "lin_round55"
KEYS, ERAS, WHOLE = ("2012-16", "2017-26"), ("2012-16", "2017-23", "2024-26"), "2017-26"
MARKS, LISTS, FEW, MANY = (10, 15, 20, 25, 30), (0, 123, 321, 499), 100, 300


def follow(m, t, j, mark):
    """One unit of money from the open after evening t. A weak market sells it at the next open only if it would bring less than the mark at the close; None sells everything."""
    paid, peak, out, leave = m.o[t + 1, j] * 1.001, m.o[t + 1, j], [], False
    for d in range(t + 1, len(m.days)):
        if 0 <= m.stop[j] < d:                                               # the company is gone; the last close was the end
            return np.array(out), True
        opening, close, can = m.o[d, j], m.last[d, j], m.sell[d, j]
        if leave:
            if can:
                return np.array([*out, opening * .999 / paid - .006]), True
            out.append(close * .999 / paid - .006)
            continue
        if m.l[d, j] <= .8 * paid:
            if can:
                return np.array([*out, min(opening, .8 * paid) * .999 / paid - .006]), True
            leave = True
        value = close * .999 / paid - .006
        out.append(value)
        peak = max(peak, close)
        leave = leave or close <= .85 * peak or bool(m.weak[d]) and (mark is None or value < 1 + mark / 100)
    return np.array(out), False


def listed(m, kind, n):
    """Which stock may be bought, by the year of the signal."""
    if kind == "ai":
        return lambda k, j: m.core[j]
    if kind == "random":
        mine = random_list(m, n)
        return lambda k, j: mine[j]
    x = pd.read_csv(HERE / "research" / "lin_round47" / "members.csv", encoding="utf-8-sig", dtype=dict(stock=str))
    mine = set(zip(x[(x.kind == kind) & (x.account == m.key)].year, x[(x.kind == kind) & (x.account == m.key)].stock))
    return lambda k, j: (m.days[m.t[k]].year, m.ids[j]) in mine


def official(case):
    """The official strategy, its core stocks first."""
    key, mark = case
    m = ready(key)
    order = {(k, j): int(m.seeded[j]) for k, j in candidates(m, m.core)}
    return case, summary(m, *books(m, order, MANY, one=partial(follow, mark=mark)))


def one_list(case):
    key, kind, n = case
    m = ready(key)
    ok = listed(m, kind, n)
    order = {(k, j): 0 for k, j in candidates(m, np.ones(len(m.ids), bool)) if ok(k, j)}
    got = {mark: summary(m, *books(m, order, FEW, one=partial(follow, mark=mark))) for mark in (None, *MARKS)}
    m.weak = np.zeros(len(m.days), bool)
    own = pd.DataFrame([(m.days[m.t[k]], 100 * (follow(m, int(m.t[k]), j, None)[0][-1] - 1)) for k, j in order], columns=["day", "ret"])
    out = {}
    for seg, a, z in SPANS[key]:
        now = got[None][seg]
        mean = own.ret[(own.day >= a) & (own.day < z)].mean()
        for mark in MARKS:
            x = got[mark][seg]
            out[seg, mark] = dict(now=np.median(now[0]), kept=np.median(x[0]), more=np.median(x[0] - now[0]), now_mdd=np.median(now[1]), kept_mdd=np.median(x[1]), deeper=np.median(x[1] - now[1]), own=mean)
    return case, out


def singles(key):
    m = ready(key)
    return pd.DataFrame([(m.days[m.t[k]], m.ids[j], *(100 * (follow(m, int(m.t[k]), j, mark)[0][-1] - 1) for mark in (None, 20))) for k, j in candidates(m, m.core)], columns=["day", "stock", "now", "kept"])


def gates(rows, x):
    """The five conditions, from the saved accounts."""
    at = lambda kind, mark, seg: x[(x.kind == kind) & (x.mark == mark) & (x.segment == seg)]
    base = rows[(rows.way == "now") & (rows.segment == WHOLE)].sort_values("seed").cagr.to_numpy()
    own = [np.median(rows[(rows.way == str(mark)) & (rows.segment == WHOLE)].sort_values("seed").cagr.to_numpy() - base) for mark in (10, 15, 25, 30)]
    ok = [100 * np.mean(at("random", 20, WHOLE).more > 1e-8) >= 80, all(np.median(at("random", 20, e).more) > 1e-8 for e in ERAS), all(at(k, 20, WHOLE).more.item() > 1e-8 for k in ("amount", "rise")),
          all(np.median(at("random", 20, e).deeper) >= -1 - 1e-8 for e in ERAS), min(own) > 1e-8]
    return [bool(v) for v in ok]


def run(workers=6):
    rows = []

    def check(what, theirs, mine, close=1e-6):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name, **q: pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)
    accounts, x = r("official", dtype=dict(way=str)), r("lists")
    lists = x.set_index(["kind", "n", "segment", "mark"]).sort_index()
    with ProcessPoolExecutor(workers) as pool:
        first = [pool.submit(official, (k, mark)) for k in KEYS[::-1] for mark in (None, *MARKS)]
        second = [pool.submit(one_list, (k, kind, n)) for k in KEYS[::-1] for kind, n in (("ai", 0), ("amount", 0), ("rise", 0), *(("random", n) for n in LISTS))]
        third = pd.concat(pool.map(singles, KEYS))
        for f in first:
            (key, mark), got = f.result()
            for seg, v in got.items():
                d = accounts[(accounts.way == ("now" if mark is None else str(mark))) & (accounts.segment == seg) & (accounts.seed < MANY)].sort_values("seed")
                for c, y in zip(("cagr", "mdd"), v):
                    check(f"正式策略 {seg} {'全賣' if mark is None else f'留賺 {mark}%'} {c}：{MANY} 個帳戶最大差異", 0., float(np.abs(d[c].to_numpy() - y).max()))
        for f in second:
            (key, kind, n), got = f.result()
            for (seg, mark), v in got.items():
                for c, y in v.items():
                    check(f"{kind} {n} {seg} 留賺 {mark}% {c}", lists[c][(kind, n, seg, mark)], y)
    c = r("credit", dtype=dict(stock=str), parse_dates=["day"]).merge(third, on=["day", "stock"])
    moved = third[(third.now - third.kept).abs() > 1e-9]
    check("AI 名單裡賣法不同的筆數", len(c), len(moved))
    check("每筆報酬最大差異，全賣", 0., float((c.ret_now - c.now).abs().max()))
    check("每筆報酬最大差異，留賺兩成", 0., float((c.ret_20 - c.kept).abs().max()))
    v = r("verdict")
    ok = gates(accounts, x)
    for gate, a, b in zip(v.gate, v.passed, ok):
        check(f"標準：{gate}", float(a), float(b))
    check("決定", v.decision[0], "建議放進前瞻紀錄" if all(ok) else "放掉，照舊全部賣")
    d = x[(x.kind == "random") & (x.mark == 20) & (x.segment == WHOLE)].sort_values(["own", "n"])
    for g, y in r("groups").set_index("group").iterrows():
        part = d.iloc[100 * (int(g) - 1):100 * int(g)]
        check(f"第 {g} 組多賺", y.more, float(np.median(part.more)))
        check(f"第 {g} 組變好的比例", y.better, 100 * float((part.more > 1e-8).mean()))
    for seg, y in r("rank").set_index("segment").iterrows():
        d = x[(x.mark == 20) & (x.segment == seg)]
        check(f"AI 名單贏過幾成隨機名單 {seg}", y.beaten, 100 * float((d[d.kind == "random"].more < d[d.kind == "ai"].more.item() - 1e-8).mean()))
    t = pd.DataFrame(rows)
    t.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig", float_format="%.8f")
    print(t[~t.same].to_string(index=False) if not t.same.all() else "", "same", int(t.same.sum()), "of", len(t))


if __name__ == "__main__":
    run(*map(int, sys.argv[1:]))
