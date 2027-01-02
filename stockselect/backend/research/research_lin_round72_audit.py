"""Independent check of round 72: buying and selling are added up from the raw answers of both sources, every day is judged by itself in plain loops, chances are counted with a second random generator,
and marks, sampled accounts, yearly growth, gates and every table are worked out again without importing the programs of rounds 52, 57 and 60 to 72.
Run:  python -X utf8 -W ignore research_lin_round72_audit.py [workers]"""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
import itertools
import json
import math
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
OUT, LOCAL = HERE / "research" / "lin_round72", HERE / ".local"
WHO, RULES, SPANS, LENGTHS = ("Q", "E2", "others"), ("mad", "turn"), (*PERIODS, FULL), (10, 20, 40)
SEED, EVERY = 72, 50
NAN = float("nan")


# ---------- what foreign investors did ----------

@lru_cache(maxsize=1)
def raw():
    """Day, open, close, turnover and net buying of foreign investors, in dollars."""
    net = {}
    for r in json.loads((LOCAL / "lin_round72" / "total.json").read_text()):
        if r["name"].startswith("Foreign"):
            net[r["date"]] = net.get(r["date"], 0) + r["buy"] - r["sell"]
    first = min(net)
    return [(pd.Timestamp(r["date"]), r["open"], r["close"], r["Trading_money"], net[r["date"]]) for r in json.loads((LOCAL / "lin_round71" / "taiex.json").read_text()) if r["date"] >= first]


@lru_cache(maxsize=1)
def found():
    """Places of the days of each kind, in order."""
    x = raw()
    five = [100 * sum(v[4] for v in x[i - 4:i + 1]) / sum(v[3] for v in x[i - 4:i + 1]) if i >= 4 else NAN for i in range(len(x))]
    one = [100 * v[4] / v[3] for v in x]
    mad, record, turn = [], [], []
    for i in range(len(x)):
        if i >= 244:
            before = sorted(five[i - 240:i])
            at = .05 * 239                                                   # the lowest 5%, between two of the 240 days
            low = before[math.floor(at)] + (at - math.floor(at)) * (before[math.floor(at) + 1] - before[math.floor(at)])
            if five[i] <= low + 1e-12:
                mad.append(i)
        if i >= 240 and one[i] < min(one[i - 240:i]):
            record.append(i)
    for i in range(3, len(x)):
        if all(x[k][4] > 0 for k in (i, i - 1, i - 2)) and not x[i - 3][4] > 0 and any(i - 22 <= k <= i - 3 for k in mad):
            turn.append(i)
    return dict(mad=mad, record=record, turn=turn), five, one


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


def gain(i, n):
    x = raw()
    return 100 * (x[i + n][2] / x[i + 1][1] - 1) if i + n < len(x) else NAN


def move(i, n):
    x = raw()
    return 100 * (x[i][2] / x[i - n][2] - 1) if i >= n else NAN


def asked(name, ahead=20, some=lambda i: True, matched=True):
    """Outcomes of the events of a claim and of the days each one is compared with."""
    x, back = raw(), dict(mad=5, record=1, turn=3)[name]
    events, pools = [i for i in first_only(found()[0][name]) if gain(i, ahead) == gain(i, ahead) and some(i)], []
    for i in events:
        year = [j for j in range(len(x)) if x[j][0].year == x[i][0].year and gain(j, ahead) == gain(j, ahead)]
        if matched:
            year = [j for j in year if move(j, back) == move(j, back)]
            near = [j for j in year if abs(move(j, back) - move(i, back)) <= 1]
            year = near if len(near) >= 10 else sorted(year, key=lambda j: abs(move(j, back) - move(i, back)))[:10]
        pools.append([gain(j, ahead) for j in year])
    return [gain(i, ahead) for i in events], pools


def marked(at, length):
    """Days within `length` trading days of any of `at`, those included."""
    x = raw()
    return {x[j][0] for i in at for j in range(i, min(i + length, len(x)))}


def pushed(at, n):
    """All of `at` in one year moved on by the same random number of days, around the end of the year."""
    x, out = raw(), []
    for y in sorted({v[0].year for v in x}):
        year = [i for i, v in enumerate(x) if v[0].year == y]
        step = int(np.random.default_rng([SEED, 3, n, y]).integers(1, len(year)))
        out += [year[(i - year[0] + step) % len(year)] for i in at if x[i][0].year == y]
    return sorted(out)


# ---------- accounts ----------

def sets():
    order = np.random.default_rng([SEED, 4]).permutation(500)
    return {n: x | dict(length=LENGTHS[k % 3]) for (n, x), k in zip(dealt().items(), order)}


def account(case):
    who, key, n, x = case
    out = {}
    for way in (*RULES, *(() if who == "others" else (f"{r}_random" for r in RULES))):
        m = seen(company(who, key), x, who == "E2", x["day"])
        at = found()[0][way.split("_")[0]]
        old, on = (m.above.copy(), m.weak.copy()), marked(pushed(at, n) if way.endswith("random") else at, x["length"])
        may, sell = [], []
        for i, d in enumerate(m.days):
            a, b, w = bool(m.above[i]), bool(m.weak[i]), d in on
            may.append(a or w)
            sell.append(b and not w)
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

    # what foreign investors did
    x = raw()
    days, c = index()
    at, five, one = found()
    late = {d: v for d, v in zip(days, c) if d >= x[0][0]}
    check("交易日和收盤都和前幾輪用的相同", 0, sum(late.get(v[0]) is None or abs(late[v[0]] - v[2]) > .02 for v in x) + abs(len(late) - len(x)))
    table = {pd.Timestamp(d): sum(int(v[3].replace(",", "")) for v in rows_ if v[0].startswith("外資")) for d, rows_ in json.loads((LOCAL / "lin_round72" / "official.json").read_text()).items()}
    mine = {v[0]: v[4] for v in x}
    ss = r("same_source").set_index("source")
    check("證交所核對的天數", int(ss.days["證交所外資買賣差額"]), len(table))
    check("和證交所不同的天數", int(ss.differ["證交所外資買賣差額"]), sum(mine[d] != v for d, v in table.items()))

    # first part
    k, f = r("claims").set_index("claim"), r("fake").set_index("claim")
    check("說法的數目", len(k), 3)
    for name in ("mad", "record", "turn"):
        actual, pools = asked(name)
        up, down = chance(actual, pools)
        for what, theirs, value, close in (("次數", k.times[name], len(actual), 0), ("上漲", k.up[name], sum(v > 0 for v in actual), 0), ("平均", k["mean"][name], np.mean(actual), 1e-6), ("中間值", k["median"][name], np.median(actual), 1e-6), ("平常", k.usual[name], np.mean([np.mean(p) for p in pools]), 1e-6),
                                           ("可以比的天數", k.pool[name], np.mean([len(p) for p in pools]), 1e-6), ("達到的機會", k.above[name], up, .02), ("不到的機會", k.below[name], down, .02)):
            check(f"{name} {what}", float(theirs), float(value), close)
        check(f"{name} 結論", str(k.answer[name]), "說對了" if up < .03 else "說反了" if down < .03 else "看不出來")
        check(f"{name} 假世界不超過 4%", 1, int(f.right[name] <= 4))
    season = [sum(v[2] for v in x[i - 59:i + 1]) / 60 if i >= 59 else NAN for i in range(len(x))]
    e = r("each_time", parse_dates=["day"])
    check("每一次的列數", len(e), sum(len(first_only(v)) for v in at.values()))
    for name in at:
        for i, row in zip(first_only(at[name]), e[e.claim == name].itertuples()):
            value = [x[i][4] / 1e8, one[i] if name == "record" else five[i], x[i][2], x[i][2] < season[i], move(i, dict(mad=5, record=1, turn=3)[name]), gain(i, 5), gain(i, 20), gain(i, 60)]
            theirs = [row.net, row.share, row.close, row.under_season, row.before, row.after_5, row.after_20, row.after_60]
            check(f"{name} {x[i][0].date()} 日期", str(row.day.date()), str(x[i][0].date()))
            check(f"{name} {x[i][0].date()} 各欄最大差異", 0., float(np.nanmax(np.abs(np.array(theirs, float) - np.array(value, float)))) + sum((a != a) != (b != b) for a, b in zip(theirs, value)))
    t = r("extra").set_index(["claim", "name"])
    cases = {"抱 5 天": dict(ahead=5), "抱 60 天": dict(ahead=60), "2004–2011 年": dict(some=lambda i: x[i][0].year < 2012), "2012–2026 年": dict(some=lambda i: x[i][0].year >= 2012), "加權在季線下": dict(some=lambda i: x[i][2] < season[i]), "和同一年隨便哪一天比": dict(matched=False)}
    check("補充說明的列數", len(t), 3 * len(cases))
    for name in at:
        for what_, case in cases.items():
            actual, pools = asked(name, **case)
            row = t.loc[(name, what_)]
            for what, theirs, value, close in (("次數", row.times, len(actual), 0), ("上漲", row.up, sum(v > 0 for v in actual), 0), ("平均", row["mean"], np.mean(actual), 1e-6), ("平常", row.usual, np.mean([np.mean(p) for p in pools]), 1e-6), ("達到的機會", row.above, chance(actual, pools)[0], .02)):
                check(f"{name} {what_} {what}", float(theirs), float(value), close)
    t = r("today").iloc[0]
    for what, theirs, value in (("收盤", t.close, x[-1][2]), ("季線", t.season, season[-1]), ("買賣超", t.net, x[-1][4] / 1e8), ("比例", t.share, five[-1]), *((f"{n} 過了幾天", t[f"since_{n}"], len(x) - 1 - at[n][-1]) for n in at)):
        check(f"現在 {what}", float(theirs), float(value))

    # settings and sampled accounts
    z, res = r("settings").set_index("n"), r("results")
    check("設定不同的組數", 0, sum((z.day[n], z.length[n]) != (v["day"], v["length"]) for n, v in own.items()))
    check("帳戶結果表列數", len(res), 500 * (4 + 4 + 2) * 4)
    at = res.set_index(["who", "way", "n", "segment"]).sort_index()
    grown = {who: pd.read_pickle(LOCAL / "lin_round72" / f"quarters_{who}.pkl") for who in WHO}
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
                                    ("贏過換個時間", low(who, f"{rule}_random", ("2012-16", FULL)), lambda q: q > 1e-10)):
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
