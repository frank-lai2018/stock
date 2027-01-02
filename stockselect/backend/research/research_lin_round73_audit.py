"""Independent check of round 73: every candle is read from the raw answer and judged by itself in plain loops, comparable days are found one by one, and chances are counted with a second random generator and more draws.
Nothing is imported from the programs of rounds 71 to 73.
Run:  python -X utf8 -W ignore research_lin_round73_audit.py"""
from functools import lru_cache
from pathlib import Path
import json
import os

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

from research_lin_round67_audit import index

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round73", HERE / ".local"
UP, DOWN = ("eats", "jumps", "flat", "cross", "tee", "island"), ("sandwich", "star")
NAN = float("nan")


@lru_cache(maxsize=1)
def raw():
    """Day, open, high, low, close."""
    return [(pd.Timestamp(r["date"]), r["open"], r["max"], r["min"], r["close"]) for r in json.loads((LOCAL / "lin_round71" / "taiex.json").read_text())]


def kinds(x, i):
    """Names of the patterns that day i completes."""
    out = set()
    if i < 1:
        return out
    _, o, h, l, c = x[i]
    p, reach, body = x[i - 1][4], h - l, abs(c - o)
    upper, lower = h - max(o, c), min(o, c) - l
    black, red = lambda k: x[k][4] < x[k][1], lambda k: x[k][4] > x[k][1]
    gap = lambda k: x[k][3] > x[k - 1][2]
    if i >= 3 and all(black(k) for k in (i - 1, i - 2, i - 3)) and x[i - 1][4] < x[i - 2][4] < x[i - 3][4] and red(i) and c >= (max(x[k][1] for k in (i - 1, i - 2, i - 3)) + x[i - 1][4]) / 2:
        out.add("eats")
    if i >= 3 and gap(i) and gap(i - 1) and gap(i - 2):
        out.add("jumps")
    if reach > 0 and red(i) and 100 * body / p >= 2 and lower / reach < .05 and upper / reach < .2:
        out.add("flat")
    if i >= 2 and black(i) and red(i - 1) and black(i - 2) and c < x[i - 2][4] and c < x[i - 1][1]:
        out.add("sandwich")
    if i >= 59 and reach > 0:
        high, low = max(v[2] for v in x[i - 59:i + 1]), min(v[3] for v in x[i - 59:i + 1])
        if body < .1 * reach and upper / reach >= .2 and lower / reach >= .2 and c - low <= .25 * (high - low):
            out.add("cross")
        if lower / reach >= .6 and upper / reach < .15 and c >= .98 * high:
            out.add("tee")
        if upper / reach >= .5 and lower / reach < .2 and h >= high:
            out.add("star")
    if i >= 60:
        bottom = min(v[3] for v in x[i - 60:i])
        for k in range(1, 11):
            island = x[i - k:i]
            if l > max(v[2] for v in island) and max(v[2] for v in island) < x[i - k - 1][3] and min(v[3] for v in island) <= bottom:
                out.add("island")
                break
    return out


@lru_cache(maxsize=1)
def found():
    x, out = raw(), {k: [] for k in (*UP, *DOWN)}
    for i in range(len(x)):
        for k in kinds(x, i):
            out[k].append(i)
    return out


def first_only(at, apart=20):
    out = []
    for i in at:
        if not (out and i - out[-1] <= apart):
            out.append(i)
    return out


def gain(i, n):
    x = raw()
    return 100 * (x[i + n][4] / x[i + 1][1] - 1) if i + n < len(x) else NAN


def before(i):
    x = raw()
    return 100 * (x[i][4] / x[i - 3][4] - 1) if i >= 3 else NAN


def asked(name, ahead=20, some=lambda i: True):
    """Outcomes of the events and of the days each one is compared with."""
    x = raw()
    events = [i for i in first_only(found()[name]) if gain(i, ahead) == gain(i, ahead) and before(i) == before(i) and some(i)]
    pools = []
    for i in events:
        year = [j for j in range(3, len(x)) if x[j][0].year == x[i][0].year and gain(j, ahead) == gain(j, ahead)]
        near = [j for j in year if abs(before(j) - before(i)) <= 1]
        pools.append([gain(j, ahead) for j in (near if len(near) >= 10 else sorted(year, key=lambda j: abs(before(j) - before(i)))[:10])])
    return [gain(i, ahead) for i in events], pools


def chances(pools, draws=200000, seed=7):
    """Means of random days, one of every pool."""
    rng = np.random.Generator(np.random.MT19937(seed))
    total = np.zeros(draws)
    for p in pools:
        total += rng.choice(np.array(p, float), draws)
    return total / len(pools)


def run():
    rows = []

    def check(what, theirs, mine, close=1e-6):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close or (np.isnan(theirs) and np.isnan(mine))
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name, **q: pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)
    x, (days, closes) = raw(), index()
    check("交易日和收盤都和前幾輪用的相同", 0, sum(a[0] != d or abs(a[4] - v) > .02 for a, d, v in zip(x, days, closes)) + abs(len(x) - len(days)))
    c, f, e = r("claims").set_index("pattern"), r("fake").set_index("pattern"), r("each_time", parse_dates=["day"])
    check("型態的數目", len(c), 8)
    gaps, lucks = [], []
    for k, name in enumerate((*UP, *DOWN)):
        sign = 1 if name in UP else -1
        actual, pools = asked(name)
        mean, usual, some = np.mean(actual), np.mean([np.mean(p) for p in pools]), chances(pools, seed=k)
        right, wrong = float((sign * some >= sign * mean - 1e-9).mean()), float((sign * some <= sign * mean + 1e-9).mean())
        gaps.append(sign * (mean - usual))
        lucks.append(sign * (some - usual))
        for what, theirs, value, close in (("方向", c.says[name], sign, 0), ("次數", c.times[name], len(actual), 0), ("照他說的", c.as_said[name], sum(sign * v > 0 for v in actual), 0), ("平均", c["mean"][name], mean, 1e-6), ("中間值", c["median"][name], np.median(actual), 1e-6), ("平常", c.usual[name], usual, 1e-6),
                                           ("平常照他說的", c.usual_as_said[name], 100 * np.mean([np.mean([sign * v > 0 for v in p]) for p in pools]), 1e-6), ("可以比的天數", c.pool[name], np.mean([len(p) for p in pools]), 1e-6), ("說對的機會", c.right[name], right, .02), ("說反的機會", c.wrong[name], wrong, .02)):
            check(f"{name} {what}", float(theirs), float(value), close)
        check(f"{name} 結論", str(c.answer[name]), "說對了" if right < .01 else "說反了" if wrong < .01 else "看不出來")
        check(f"{name} 假世界不超過 1.5%", 1, int(f.right[name] <= 1.5))
        mine, theirs = first_only(found()[name]), e[e.pattern == name]
        check(f"{name} 每一次的日期", " ".join(str(d.date()) for d in theirs.day), " ".join(str(x[i][0].date()) for i in mine))
        for n in (1, 5, 20, 60):
            value, saved = np.array([gain(i, n) for i in mine]), theirs[f"after_{n}"].to_numpy()
            check(f"{name} 每一次之後 {n} 天最大差異", 0., float(np.nanmax(np.abs(value - saved))) + int((np.isnan(value) != np.isnan(saved)).sum()))
    t = r("together").iloc[0]
    gap, luck = float(np.mean(gaps)), np.mean(lucks, axis=0)
    right, wrong = float((luck >= gap).mean()), float((luck <= gap).mean())
    for what, theirs, value, close in (("差距", t.gap, gap, 1e-6), ("說對的機會", t.right, right, .02), ("說反的機會", t.wrong, wrong, .02)):
        check(f"八種合起來 {what}", float(theirs), float(value), close)
    check("八種合起來 結論", str(t.answer), "說對了" if right < .05 else "說反了" if wrong < .05 else "看不出來")
    check("八種合起來 假世界不超過 6%", 1, int(f.right["all"] <= 6))
    place = {v[0]: i for i, v in enumerate(x)}
    for row in r("named", parse_dates=["day"]).itertuples():
        i = place[row.day]
        check(f"他點名的 {row.day.date()} 有抓到", 1, int(row.found and row.pattern in kinds(x, i)))
        for n, theirs in ((5, row.after_5), (20, row.after_20), (60, row.after_60)):
            check(f"他點名的 {row.day.date()} 之後 {n} 天", float(theirs), gain(i, n))
    t, cases = r("extra").set_index(["pattern", "name"]), {"抱 1 天": dict(ahead=1), "抱 5 天": dict(ahead=5), "抱 60 天": dict(ahead=60), "1999–2011 年": dict(some=lambda i: x[i][0].year < 2012), "2012–2026 年": dict(some=lambda i: x[i][0].year >= 2012)}
    check("補充說明的列數", len(t), 40)
    for name in (*UP, *DOWN):
        sign = 1 if name in UP else -1
        for what_, case in cases.items():
            actual, pools = asked(name, **case)
            row = t.loc[(name, what_)]
            for what, theirs, value, close in (("次數", row.times, len(actual), 0), ("平均", row["mean"], np.mean(actual), 1e-6), ("平常", row.usual, np.mean([np.mean(p) for p in pools]), 1e-6), ("說對的機會", row.right, float((sign * chances(pools) >= sign * np.mean(actual) - 1e-9).mean()), .02)):
                check(f"{name} {what_} {what}", float(theirs), float(value), close)
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    return out


if __name__ == "__main__":
    a = run()
    print(a[~a.same].to_string(), f"\n{int(a.same.sum())} of {len(a)} the same")
