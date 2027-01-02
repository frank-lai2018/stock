"""Independent check of round 54: candidates, revenue highs, buying orders, dealt labels, accounts, lists, single trades and every gate are worked out again
from the raw arrays (the plain market and the plain trade written for the audit of round 52), without importing round 54 or its programs."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from research_lin_round52_audit import SPANS, ready, summary, trade

HERE = Path(__file__).resolve().parents[1]
OUT = HERE / "research" / "lin_round54"
KEYS, ERAS, WHOLE = ("2012-16", "2017-26"), ("2012-16", "2017-23", "2024-26"), "2017-26"
ORDERS = ("now", "high", "reverse", "core", "only", "none", "three")
LISTS, SETS, FEW, MANY = (0, 123, 321, 499), (-1, 0, 57, 199), 100, 300


# ---------- candidates, their order and their labels ----------

def candidates(m, listed):
    """(evening, stock) of every breakout with revenue growth above the season line that is on the list."""
    return [(k, int(j)) for k, i in enumerate(m.t) if m.above[i] for j in np.flatnonzero(m.breakout[k] & m.revenue[k] & listed)]


def place(how, core, high, foreign):
    """Place in the queue, the larger first."""
    if how == "now":
        return 1 if core else 0
    if how == "high":
        return (3 if core else 2) if high else (1 if core else 0)
    if how == "reverse":
        return (1 if core else 0) if high else (3 if core else 2)
    if how == "core":
        return (3 if high else 2) if core else (1 if high else 0)
    if how == "only":
        return 1 if high else 0
    if how == "three":
        return (2 if high else 1) if foreign else 0
    return 0


def queue(m, listed, how, labels=None):
    out = {}
    for n, (k, j) in enumerate(candidates(m, listed)):
        high = m.high[k, j] if labels is None else labels[n]
        out[k, j] = place(how, m.seeded[j], high, m.foreign[k, j])
    return out


def deal(m, seed):
    """The labels of an evening go to its candidates in the order of freshly drawn numbers."""
    x = candidates(m, m.core)
    u = np.random.default_rng([54, KEYS.index(m.key), seed]).random(len(x))
    out = [None] * len(x)
    for k in sorted({k for k, _ in x}):
        at = [n for n, (e, _) in enumerate(x) if e == k]
        for old, new in zip(at, sorted(at, key=lambda n: u[n])):
            out[new] = bool(m.high[x[old]])
    return out


def random_list(m, n):
    """Stocks drawn one after another until they bring as many signals as the official list."""
    every = candidates(m, np.ones(len(m.ids), bool))
    count = {}
    for _, j in every:
        count[m.ids[j]] = count.get(m.ids[j], 0) + 1
    target, seen, got = sum(m.core[j] for _, j in every), 0, []
    for s in np.random.default_rng([47, 0, KEYS.index(m.key), n]).permutation(np.array(sorted(count))):
        got.append(s)
        seen += count[s]
        if seen >= target:
            break
    return np.isin(m.ids, got)


# ---------- accounts ----------

def books(m, order, n, slots=10, one=lambda m, t, j: trade(m, t, j, True, True), log=None):
    """n accounts, one after the other. order: place in the queue of every candidate that may be bought. one: value of a single purchase, day by day. log: counts in how many accounts each was bought."""
    T, evening, paths = len(m.days), {}, {}
    for (k, j), layer in order.items():
        evening.setdefault(k, []).append((j, layer))
    numbers = {(k, j): np.random.default_rng([43, int(m.ids[j]), m.days[m.t[k]].toordinal()]).random(n) for k, j in order}
    curves, counts = np.ones((n, T)), np.zeros((n, T), int)
    for a in range(n):
        gain, after, cash, held, done, upto = np.zeros(T), np.zeros(T + 1), 1., {}, 0., 0
        for k in sorted(evening):
            d = int(m.t[k]) + 1
            for x in [x for x, (end, _) in held.items() if end < d]:
                cash += held.pop(x)[1]
            done += after[upto:d].sum()
            upto = d
            worth = 1 + gain[d - 1] + done
            for j, _ in sorted(evening[k], key=lambda x: (-x[1], -numbers[k, x[0]][a])):
                if j in held:
                    continue
                if len(held) >= slots or cash < worth / slots * .5:
                    break
                if (k, j) not in paths:
                    paths[k, j] = one(m, int(m.t[k]), j)
                v, ended = paths[k, j]
                money = min(worth / slots, cash)
                cash -= money
                end = d + len(v) - 1
                gain[d:end + 1] += money * (v - 1)
                if ended:
                    after[end + 1] += money * (v[-1] - 1)
                held[j] = (end if ended else T, money * v[-1])
                counts[a, d] += 1
                if log is not None:
                    log[k, j] = log.get((k, j), 0) + 1
        curves[a] = 1 + gain + np.cumsum(after[:T])
    return curves, counts


def one_order(case):
    key, how = case
    m = ready(key)
    return case, summary(m, *books(m, queue(m, m.core, how), MANY))


def one_deal(case):
    key, n = case
    m = ready(key)
    return case, {seg: np.median(x, axis=1) for seg, x in summary(m, *books(m, queue(m, m.core, "high", None if n < 0 else deal(m, n)), FEW)).items()}


def one_list(case):
    key, n = case
    m = ready(key)
    listed = m.core if n < 0 else random_list(m, n)
    a, b = (summary(m, *books(m, queue(m, listed, how), FEW)) for how in ("none", "only"))
    return case, {seg: dict(none=np.median(a[seg][0]), only=np.median(b[seg][0]), more=np.median(b[seg][0] - a[seg][0]), deeper=np.median(b[seg][1] - a[seg][1])) for seg in a}


def single(key):
    """What every candidate of the AI list earned, evening by evening."""
    m, out = ready(key), []
    for k, j in candidates(m, m.core):
        v, _ = trade(m, int(m.t[k]), j, True, True)
        out.append((m.days[m.t[k]], m.ids[j], bool(m.high[k, j]), v[-1] - 1))
    return pd.DataFrame(out, columns=["day", "stock", "high", "ret"])


def gaps(t, a, z):
    """Difference between the two kinds, evening by evening, with the quarter it belongs to."""
    out = []
    for day, d in t[(t.day >= a) & (t.day < z)].groupby("day"):
        if d.high.any() and not d.high.all():
            out.append((f"{day.year}Q{(day.month + 2) // 3}", 100 * (d.ret[d.high].mean() - d.ret[~d.high].mean())))
    return pd.DataFrame(out, columns=["quarter", "gap"])


def spread(d):
    blocks = [x.gap.to_numpy() for _, x in d.groupby("quarter")]
    pick = np.random.default_rng([54, 1]).integers(0, len(blocks), (5000, len(blocks)))
    means = [np.concatenate([blocks[b] for b in row]).mean() for row in pick]
    return d.gap.mean(), np.quantile(means, .025), np.quantile(means, .975)


# ---------- the gates, from the saved accounts ----------

def gates(rows, w, x):
    at = lambda how, seg, c: rows[(rows.order == how) & (rows.segment == seg)].sort_values("seed")[c].to_numpy()
    more = lambda how, seg: at(how, seg, "cagr") - at("now", seg, "cagr")
    d = w[w.segment == WHOLE]
    beaten = 100 * np.mean(d[d.set >= 0].cagr.to_numpy() < d[d.set == -1].cagr.item() - 1e-8)
    r = x[x.kind == "random"]
    share = 100 * np.mean(r[r.segment == WHOLE].more > 1e-8)
    ok = [beaten >= 95, share >= 80 and all(np.median(r[r.segment == e].more) >= -1e-8 for e in ERAS), 100 * np.mean(more("high", WHOLE) > 1e-8) >= 75 and np.median(more("reverse", WHOLE)) < -1e-8,
          all(np.median(more("high", e)) >= -1e-8 for e in ERAS), all(np.median(at("high", e, "mdd")) - np.median(at("now", e, "mdd")) >= -1 - 1e-8 for e in ERAS)]
    word = "建議放進前瞻紀錄" if all(ok) else "不改，記為線索" if ok[0] and ok[1] else "不改，買進順序不再測"
    return [bool(v) for v in ok], word


# ---------- everything ----------

def run(workers=6):
    rows = []

    def check(what, theirs, mine, close=1e-6):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name, **q: pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)
    accounts, taken = r("orders_all"), r("taken", dtype=dict(stock=str), parse_dates=["day"])
    labels, lists = r("labels").set_index(["set", "segment"]).sort_index(), r("lists").set_index(["kind", "n", "segment"]).sort_index()
    with ProcessPoolExecutor(workers) as pool:
        first = [pool.submit(one_order, (k, how)) for k in KEYS[::-1] for how in ORDERS]
        second, third = [pool.submit(one_deal, (k, n)) for k in KEYS[::-1] for n in SETS], [pool.submit(one_list, (k, n)) for k in KEYS[::-1] for n in (-1, *LISTS)]
        fourth = list(pool.map(single, KEYS))
        for f in first:
            (key, how), got = f.result()
            for seg, x in got.items():
                d = accounts[(accounts.order == how) & (accounts.segment == seg) & (accounts.seed < MANY)].sort_values("seed")
                for c, v in zip(("cagr", "mdd", "entries"), x):
                    check(f"{seg} {how} {c}：{MANY} 個帳戶最大差異", 0., float(np.abs(d[c].to_numpy() - v).max()))
        for f in second:
            (key, n), got = f.result()
            for seg, x in got.items():
                check(f"重發標籤 {n} {seg} 年化", labels.cagr[(n, seg)], x[0])
                check(f"重發標籤 {n} {seg} 回檔", labels.mdd[(n, seg)], x[1])
        for f in third:
            (key, n), got = f.result()
            for seg, x in got.items():
                for c, v in x.items():
                    check(f"{'AI 名單' if n < 0 else f'隨機名單 {n}'} {seg} {c}", lists[c][("ai", 0, seg) if n < 0 else ("random", n, seg)], v)
    t = pd.concat(fourth)
    theirs = taken[taken.order == "now"].set_index(["day", "stock"]).sort_index()
    mine = t.set_index(["day", "stock"]).sort_index()
    check("AI 名單的候選筆數", len(theirs), len(mine))
    check("候選和創高標籤不同的筆數", 0, int((theirs.index != mine.index).sum()) if len(theirs) == len(mine) else -1)
    check("創高標籤不同的筆數", 0, int((theirs.high.to_numpy() != mine.high.to_numpy()).sum()))
    check("每筆報酬最大差異", 0., float(np.abs(theirs.ret.to_numpy() - mine.ret.to_numpy()).max()))
    stocks = r("stocks").set_index("period")
    for name, a, z in (("全部", "2012", "2027"), *(x for k in KEYS for x in SPANS[k])):
        d = gaps(t, a, z)
        for c, v in zip(("evenings", "gap", "low", "high"), (len(d), *spread(d))):
            check(f"同一天創高和沒創高 {name} {c}", stocks[c][name], v)
    v = r("verdict")
    ok, word = gates(accounts, labels.reset_index(), lists.reset_index())
    for gate, a, b in zip(v.gate, v.passed, ok):
        check(f"標準：{gate}", float(a), float(b))
    check("決定", v.decision[0], word)
    t = pd.DataFrame(rows)
    t.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig", float_format="%.8f")
    print(t[~t.same].to_string(index=False) if not t.same.all() else "", "same", int(t.same.sum()), "of", len(t))


if __name__ == "__main__":
    run(*map(int, sys.argv[1:]))
