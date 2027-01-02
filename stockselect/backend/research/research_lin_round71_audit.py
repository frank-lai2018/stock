"""Independent check of round 71: candles are read from the raw answers of both sources and judged one by one in plain loops, chances are counted with a second random generator,
and floors, sampled accounts, yearly growth, gates and every table are worked out again without importing the programs of rounds 52, 57 and 60 to 71.
Run:  python -X utf8 -W ignore research_lin_round71_audit.py [workers]"""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
import itertools
import json
import os
import sys

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

from research_lin_round52_audit import summary
from research_lin_round60_audit import FULL, KEYS, PERIODS, middle, seen, share
from research_lin_round61_audit import company
from research_lin_round62_audit import dealt
from research_lin_round64_audit import books_64
from research_lin_round67_audit import index

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round71", HERE / ".local"
WHO, RULES, SPANS, LENGTHS = ("Q", "E2", "others"), ("both", "buy"), (*PERIODS, FULL), (20, 40, 60)
SEED, EVERY = 71, 50
NAN = float("nan")


# ---------- the candles ----------

@lru_cache(maxsize=1)
def raw():
    """Day, open, high, low, close."""
    return [(pd.Timestamp(r["date"]), r["open"], r["max"], r["min"], r["close"]) for r in json.loads((LOCAL / "lin_round71" / "taiex.json").read_text())]


def grouped(name):
    """Weeks from Monday to Sunday or calendar months as one candle each, without the last one."""
    out = {}
    for d, o, h, l, c in raw():
        k = (d.year, d.month) if name == "month" else (d - pd.Timedelta(days=d.weekday())).normalize()
        if k in out:
            v = out[k]
            out[k] = (d, v[1], max(v[2], h), min(v[3], l), c)
        else:
            out[k] = (d, o, h, l, c)
    return list(out.values())[:-1]


def shapes(x, back=10, least=1.):
    """Places of the periods that fell to a new low, and those of them with a long lower shadow."""
    new, pile = [], []
    for i in range(back, len(x)):
        _, o, h, l, c = x[i]
        p = x[i - 1][4]
        if l < min(v[3] for v in x[i - back:i]) and (h - l) / p * 100 >= least:
            new.append(i)
            under, over = min(o, c) - l, h - max(o, c)
            if under / p * 100 >= least and under >= .45 * (h - l) and under > over:
                pile.append(i)
    return new, pile


def first_only(at, apart=20):
    out = []
    for i in at:
        if out and i - out[-1] <= apart:
            continue
        out.append(i)
    return out


def chance(actual, pools, draws=200000, seed=7):
    """How often one random day for every event does at least as well on average, and how often no better; more draws and another generator than the program."""
    rng = np.random.Generator(np.random.MT19937(seed))
    total = np.zeros(draws)
    for p in pools:
        total += rng.choice(np.array(p, float), draws)
    mean = float(np.mean(actual))
    return float((total / len(pools) >= mean - 1e-9).mean()), float((total / len(pools) <= mean + 1e-9).mean())


def gain(x, i, n):
    return 100 * (x[i + n][4] / x[i + 1][1] - 1) if i + n < len(x) else NAN


def drop(x, i):
    """Lowest close of the next 20 days, in percent of this close."""
    return 100 * (min(v[4] for v in x[i + 1:i + 21]) / x[i][4] - 1) if i + 20 < len(x) else NAN


def asked(x, events, days, value, floor=False, same_year=True):
    """Outcomes of the events and of the days each one is compared with."""
    v = {i: value(i) for i in {*days, *events}}
    events = [i for i in events if v[i] == v[i]]
    pools = [[j for j in days if v[j] == v[j] and (not same_year or x[j][0].year == x[i][0].year)] for i in events]
    if floor:
        room = {i: 100 * (x[i][3] / x[i][4] - 1) for i in events}
        return [100. * (v[i] >= room[i] - 1e-9) for i in events], [[100. * (v[j] >= room[i] - 1e-9) for j in p] for i, p in zip(events, pools)]
    return [v[i] for i in events], [[v[j] for j in p] for p in pools]


def standing(x, at, length):
    """Days on which a floor stands."""
    out = set()
    for i in at:
        for j in range(i, min(i + length, len(x))):
            if x[j][4] < x[i][3]:
                break
            out.add(x[j][0])
    return out


def in_place(x, n):
    """Another day of the same year for every pile line."""
    new, pile = shapes(x)
    rng, out = np.random.default_rng([SEED, 3, n]), []
    for y in sorted({x[i][0].year for i in pile}):
        others, many = [i for i in new if i not in set(pile) and x[i][0].year == y], sum(x[i][0].year == y for i in pile)
        out += [int(i) for i in rng.choice(np.array(others, dtype=np.int64), min(many, len(others)), replace=False)]
    return sorted(out)


# ---------- accounts ----------

def sets():
    order = np.random.default_rng([SEED, 4]).permutation(500)
    return {n: x | dict(length=LENGTHS[k % 3]) for (n, x), k in zip(dealt().items(), order)}


def account(case):
    who, key, n, x = case
    out, true, other = {}, standing(raw(), shapes(raw())[1], x["length"]), standing(raw(), in_place(raw(), n), x["length"])
    for way in (*RULES, *(() if who == "others" else (f"{r}_random" for r in RULES))):
        m = seen(company(who, key), x, who == "E2", x["day"])
        old, on = (m.above.copy(), m.weak.copy()), other if way.endswith("random") else true
        may, sell = [], []
        for i, d in enumerate(m.days):
            a, b, w = bool(m.above[i]), bool(m.weak[i]), d in on
            may.append(a or (w and (way.startswith("both") or not b)))
            sell.append(b and not (w and way.startswith("both")))
        m.above, m.weak = np.array(may), np.array(sell)
        curves, counts, *_ = books_64(m, x | dict(gain=float("inf"), extra=0), "now")
        quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
        ends = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])]
        some = [i for k, i in enumerate(m.t) if m.ok[k].any()]
        moved = (len(some), sum(bool(m.above[i]) and not old[0][i] for i in some), int(old[1][m.t0:].sum()), int((old[1] & ~m.weak)[m.t0:].sum()))
        out[way] = {p: np.median(v, axis=1) for p, v in summary(m, curves, counts).items()}, pd.Series(np.diff(np.log(curves[:, [m.t0 - 1, *ends]]).mean(axis=0)), index=quarter[ends]), moved
    return (who, key, n), out


def run(workers=2):
    rows = []

    def check(what, theirs, mine, close=1e-6):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close or (np.isnan(theirs) and np.isnan(mine))
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name, folder=OUT, **q: pd.read_csv(folder / f"{name}.csv", encoding="utf-8-sig", **q)
    own = sets()
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(account, [(who, k, n, own[n]) for k in KEYS[::-1] for who in WHO for n in list(own)[::EVERY]], chunksize=1))

    # candles
    x = raw()
    days, c = index()
    new, pile = shapes(x)
    once = first_only(pile)
    twice = [i for i in once if any(5 <= i - j <= 60 for j in pile)]
    check("交易日和收盤都和前幾輪用的相同", 0, sum(a[0] != d or abs(a[4] - v) > .02 for a, d, v in zip(x, days, c)) + abs(len(x) - len(days)))
    table = {}
    for row in json.loads((LOCAL / "lin_round71" / "official.json").read_text()):
        y, m, d = row[0].strip().split("/")
        table[pd.Timestamp(int(y) + 1911, int(m), int(d))] = [float(v.replace(",", "")) for v in row[1:]]
    mine = {v[0]: v[1:] for v in x}
    ss = r("same_source").set_index("source")
    check("證交所核對的天數", int(ss.days["證交所開高低收"]), len(table))
    check("和證交所不同的天數", int(ss.differ["證交所開高低收"]), sum(max(abs(a - b) for a, b in zip(v, mine[k])) > .02 for k, v in table.items()))
    check("證交所抽查的月份缺少的天數", 0, sum((k.year, k.month) in {(d.year, d.month) for d in table} and k not in table for k in mine))

    # first part
    months, weeks = grouped("month"), grouped("week")
    m_new, m_pile = shapes(months, 3, 3.)
    after = lambda n: (lambda i: gain(x, i, n))
    cases = dict(rise=asked(x, once, new, after(20)), gap=asked(x, once, new, lambda i: 100 * (x[i + 1][1] / x[i][4] - 1) if i + 1 < len(x) else NAN), holds=asked(x, once, new, lambda i: drop(x, i), True),
                 twice=asked(x, twice, new, after(20)), month=asked(months, m_pile, m_new, lambda i: 100 * (months[i + 1][4] / months[i][4] - 1) if i + 1 < len(months) else NAN, same_year=False))
    k, f = r("claims").set_index("claim"), r("fake").set_index("claim")
    check("說法的數目", len(k), 5)
    for name, (actual, pools) in cases.items():
        up, down = chance(actual, pools)
        for what, theirs, value, close in (("次數", k.times[name], len(actual), 0), ("漲或守住", k.good[name], sum(v > 0 for v in actual), 0), ("平均", k["mean"][name], np.mean(actual), 1e-6), ("中間值", k["median"][name], np.median(actual), 1e-6), ("平常", k.usual[name], np.mean([np.mean(p) for p in pools]), 1e-6), ("達到的機會", k.above[name], up, .02), ("不到的機會", k.below[name], down, .02)):
            check(f"{name} {what}", float(theirs), float(value), close)
        check(f"{name} 結論", str(k.answer[name]), "說對了" if up < .02 else "說反了" if down < .02 else "看不出來")
        check(f"{name} 假世界不超過 3%", 1, int(f.right[name] <= 3))
    season = [sum(v[4] for v in x[i - 59:i + 1]) / 60 if i >= 59 else NAN for i in range(len(x))]
    e = r("each_time", parse_dates=["day"])
    check("地樁線的次數", len(e), len(pile))
    for i, row in zip(pile, e.itertuples()):
        broken = next((j - i for j in range(i + 1, min(i + 21, len(x))) if x[j][4] < x[i][3]), 0)
        value = [x[i][3], x[i][4], 100 * (min(x[i][1], x[i][4]) - x[i][3]) / x[i - 1][4], 100 * (min(x[i][1], x[i][4]) - x[i][3]) / (x[i][2] - x[i][3]), x[i][4] < season[i], i in once, any(5 <= i - j <= 60 for j in pile), 100 * (x[i + 1][1] / x[i][4] - 1), gain(x, i, 5), gain(x, i, 20), broken]
        theirs = [row.low, row.close, row.shadow, row.part, row.under_season, row.counted, row.twice, row.gap, row.after_5, row.after_20, row.broken]
        check(f"{str(x[i][0].date())} 地樁線", str(row.day.date()), str(x[i][0].date()))
        check(f"{str(x[i][0].date())} 各欄最大差異", 0., float(np.nanmax(np.abs(np.array(theirs, float) - np.array(value, float)))) + sum((a != a) != (b != b) for a, b in zip(theirs, value)))
    check("他點名的四天都有抓到", 4, int(e.named.sum()))
    shadow = {i: 100 * (min(x[i][1], x[i][4]) - x[i][3]) / x[i - 1][4] for i in once}
    half = np.median(list(shadow.values()))
    below = [i for i in new if x[i][4] < season[i]]
    groups = {"加權在季線下": ([i for i in once if x[i][4] < season[i]], below), "1999–2011 年": ([i for i in once if x[i][0].year < 2012], new), "2012–2026 年": ([i for i in once if x[i][0].year >= 2012], new), "下影線長的一半": ([i for i in once if shadow[i] >= half], new), "下影線短的一半": ([i for i in once if shadow[i] < half], new)}
    more = {"抱 5 天": asked(x, once, new, after(5)), "抱 60 天": asked(x, once, new, after(60))}
    for name, (events, others) in groups.items():
        more[name], more[f"{name}，地板"] = asked(x, events, others, after(20)), asked(x, events, others, lambda i: drop(x, i), True)
    w_new, w_pile = shapes(weeks, 4, 2.)
    four = lambda i: 100 * (weeks[i + 4][4] / weeks[i][4] - 1) if i + 4 < len(weeks) else NAN
    more["週 K 地樁線，之後 4 週"] = asked(weeks, first_only(w_pile, 4), w_new, four)
    t = r("extra").set_index("name")
    check("補充說明的列數", len(t), len(more))
    for name, (actual, pools) in more.items():
        for what, theirs, value, close in (("次數", t.times[name], len(actual), 0), ("漲或守住", t.good[name], sum(v > 0 for v in actual), 0), ("平均", t["mean"][name], np.mean(actual), 1e-6), ("平常", t.usual[name], np.mean([np.mean(p) for p in pools]), 1e-6), ("達到的機會", t.above[name], chance(actual, pools)[0], .02)):
            check(f"{name} {what}", float(theirs), float(value), close)
    t, i = r("today").iloc[0], pile[-1]
    for what, theirs, value in (("收盤", t.close, x[-1][4]), ("季線", t.season, season[-1]), ("地板", t.floor, x[i][3]), ("過了幾天", t.days_since, len(x) - 1 - i), ("還在", float(t.holds), float(all(v[4] >= x[i][3] for v in x[i + 1:])))):
        check(f"現在 {what}", float(theirs), float(value))

    # settings and sampled accounts
    z, res = r("settings").set_index("n"), r("results")
    check("設定不同的組數", 0, sum((z.day[n], z.length[n]) != (v["day"], v["length"]) for n, v in own.items()))
    check("帳戶結果表列數", len(res), 500 * (4 + 4 + 2) * 4)
    at = res.set_index(["who", "way", "n", "segment"]).sort_index()
    grown = {who: pd.read_pickle(LOCAL / "lin_round71" / f"quarters_{who}.pkl") for who in WHO}
    for (who, key, n), ways in done:
        for way, (spans, q, moved) in ways.items():
            tag = f"{who} {way} 第 {n} 組"
            for p, v in spans.items():
                check(f"{tag} {p} 年化、回檔、筆數最大差異", 0., float(np.abs(at.loc[(who, way, n, p), ["cagr", "mdd", "entries"]].to_numpy(float) - v).max()))
            row = at.loc[(who, way, n, key)]
            check(f"{tag} {key} 放寬的晚上和天數差異", 0, sum(abs(int(row[k]) - v) for k, v in zip(("evenings", "more_evenings", "sell_days", "fewer_sell_days"), moved)))
            check(f"{tag} {key} 每季成長最大差異", 0., float(np.abs(grown[who][way, n].loc[q.index] - q).max()), 1e-7)

    # tables
    a = pd.read_csv(HERE / "research" / "lin_round62" / "results.csv", encoding="utf-8-sig").query("on == 127")
    b = pd.read_csv(HERE / "research" / "lin_round63" / "results.csv", encoding="utf-8-sig").query("who == 'E2' and way == 'now'")
    cols = ["who", "way", "n", "segment", "cagr", "mdd", "entries"]
    acc = {(v.who, v.way, int(v.n), v.segment): (v.cagr, v.mdd, v.entries) for v in pd.concat([res[cols], a.assign(who=a.who.replace("electronics", "Q"), way="now")[cols], b[cols]]).itertuples()}
    minus = lambda who, way, base, p, k, some=own: [acc[who, way, n, p][k] - acc[who, base, n, p][k] for n in some]
    y, by_year = r("years").set_index(["who", "year"]), {}
    for who in WHO:
        old = pd.read_pickle(LOCAL / "lin_round63" / "quarters_E2.pkl")["now"] if who == "E2" else pd.read_pickle(LOCAL / "lin_round62" / f"quarters_{'others' if who == 'others' else 'electronics'}.pkl").xs(127, axis=1, level=1)
        for way in ("now", *RULES, *(() if who == "others" else (f"{v}_random" for v in RULES))):
            table, got = old if way == "now" else grown[who][way], {}
            for q in table.index:
                got[int(q[:4])] = got.get(int(q[:4]), 0.) + 100 * float(np.mean(table.loc[q].to_numpy()))
            by_year[who, way] = got
            check(f"{who} {way} 每年成長最大差異", 0., max(abs(float(y.loc[(who, k), way]) - v) for k, v in got.items()))
    g, m, bl, tc = (r(name).set_index(keys) for name, keys in (("gates", ["rule", "who", "gate"]), ("against", ["way", "base", "who", "segment"]), ("by_length", ["way", "base", "who", "segment", "length"]), ("touched", ["who", "way", "account", "length"])))
    for what, table, many in (("六項標準", g, 24), ("差距", m, 56), ("天數", bl, 168), ("改動", tc, 80)):
        check(f"{what}表列數", len(table), many)
    for way, base in [v for u in RULES for v in ((u, "now"), (f"{u}_random", "now"), (u, f"{u}_random"))]:
        for who in WHO if "random" not in way + base else WHO[:2]:
            for p in SPANS:
                for n in (None, *LENGTHS):
                    some, row = [i for i, v in own.items() if n in (None, v["length"])], m.loc[(way, base, who, p)] if n is None else bl.loc[(way, base, who, p, n)]
                    for k, col in enumerate(("cagr", "mdd", "entries")):
                        check(f"差距 {way}-{base} {who} {p} {n or '全部'} {col}", float(row[col]), middle(minus(who, way, base, p, k, some)))
                    check(f"差距 {way}-{base} {who} {p} {n or '全部'} 變好的組", float(row.better), share(minus(who, way, base, p, 0, some), lambda v: v > 1e-10))
    for (who, way, key, n), row in tc.iterrows():
        v = at.loc[(who, way)].xs(key, level="segment")
        v = v[[n in (0, own[int(i)]["length"]) for i in v.index]]
        for col in ("evenings", "more_evenings", "sell_days", "fewer_sell_days"):
            check(f"改動多少 {who} {way} {key} {n} {col}", float(row[col]), float(v[col].mean()))
    signs = np.array(list(itertools.product((1, -1), repeat=15)), np.int8)
    for rule in RULES:
        for who in ("Q", "E2"):
            change = np.array([by_year[who, rule][k] - by_year[who, "now"][k] for k in sorted(by_year[who, "now"])])
            low = lambda w, base, spans, k=0: min(middle(minus(w, rule, base, p, k)) for p in spans)
            for gate, v, passed in (("大多數數字都賺更多", share(minus(who, rule, "now", FULL, 0), lambda q: q > 1e-10), lambda q: q >= 75), ("三個時期都沒有少賺", low(who, "now", PERIODS), lambda q: q >= -1e-10), ("回檔沒有變深", low(who, "now", PERIODS, 1), lambda q: q >= -1 - 1e-10),
                                    ("不是碰巧", 100 * float(np.mean(signs @ change >= change.sum() - 1e-10)), lambda q: q < 5), ("換一群股票也有用", low("others", "now", ("2012-16", FULL)), lambda q: q > 1e-10),
                                    ("贏過隨便挑創新低的日子", low(who, f"{rule}_random", ("2012-16", FULL)), lambda q: q > 1e-10)):
                check(f"{rule} {who} {gate} 數值", float(g.loc[(rule, who, gate), "value"]), float(v))
                check(f"{rule} {who} {gate} 判定", str(bool(g.loc[(rule, who, gate), "passed"])), str(bool(passed(v))))
    s = r("same_as_before")
    check("和前輪存檔核對的列數", len(s), 6)
    check("和前輪存檔的最大差異", 0., float(s.gap.max()))
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    return out


if __name__ == "__main__":
    a = run(int(sys.argv[1]) if len(sys.argv) > 1 else 2)
    print(a[~a.same].to_string(), f"\n{int(a.same.sum())} of {len(a)} the same")
