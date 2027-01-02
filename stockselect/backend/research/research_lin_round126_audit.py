"""Independent check of round 126: contracts are read from the raw answers, every day is judged by itself in plain loops, chances are counted with a second random generator,
and marks, sampled accounts, yearly growth, gates and every table are worked out again without importing the programs of rounds 52, 57, 60 to 72, 121 and 126.
Run:  python -X utf8 -W ignore research_lin_round126_audit.py [workers]"""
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
OUT, LOCAL = HERE / "research" / "lin_round126", HERE / ".local"
WHO, RULES, SPANS, LENGTHS = ("Q", "E2", "others"), ("alarm", "pause"), (*PERIODS, FULL), (10, 20, 40)
WAYS = ("alarm", "alarm_random", "pause", "pause_random")
BACK = dict(record=5, warning=4, covered=1)
SEED, EVERY = 126, 50
NAN = float("nan")


# ---------- the index and the contracts ----------

@lru_cache(maxsize=1)
def raw():
    """Day, open, high, low, close and contracts long minus short, since 2010 for the prices and since 2011 for the contracts."""
    net = {}
    for f in (LOCAL / "lin_round126").glob("tx_*.json"):
        for r in json.loads(f.read_text(encoding="utf-8")):
            if r["institutional_investors"] == "外資":
                assert r["date"] not in net
                net[r["date"]] = int(r["long_open_interest_balance_volume"]) - int(r["short_open_interest_balance_volume"])
    return [(pd.Timestamp(r["date"]), r["open"], r["max"], r["min"], r["close"], net.get(r["date"])) for r in json.loads((LOCAL / "lin_round71" / "taiex.json").read_text()) if r["date"] >= "2010-01-01"], net


def start():
    return next(i for i, v in enumerate(raw()[0]) if v[0].year == 2011)


@lru_cache(maxsize=1)
def found():
    """Places of the days of each kind, in order."""
    x, a = raw()[0], start()
    out = dict(record=[], warning=[], covered=[])
    for i in range(a, len(x)):
        _, o, _, _, c, held = x[i]
        if i - a >= 240 and held < 0 and held < min(x[k][5] for k in range(i - 240, i)):
            out["record"].append(i)
        if c < o and i - a >= 4 and c >= .97 * max(v[2] for v in x[i - 59:i + 1]) and all(x[k][5] < x[k - 1][5] for k in range(i - 3, i + 1)):
            out["warning"].append(i)
        if c < o and i - a >= 241 and 100 * (c / x[i - 1][4] - 1) <= -1:
            before = sorted(x[k][5] - x[k - 1][5] for k in range(i - 240, i))
            at = .9 * 239
            line = before[math.floor(at)] + (at - math.floor(at)) * (before[math.floor(at) + 1] - before[math.floor(at)])
            if held - x[i - 1][5] > line + 1e-9:
                out["covered"].append(i)
    return out


def first_only(at, apart=20):
    out = []
    for i in at:
        if not out or i - out[-1] > apart:
            out.append(i)
    return out


def chance(actual, pools, draws=200000, seed=11):
    """How often one random day for every event does at least as well on average, and how often no better; and the middle 95% of the difference."""
    rng = np.random.Generator(np.random.MT19937(seed))
    total = np.zeros(draws)
    for p in pools:
        total += rng.choice(np.array(p, float), draws)
    mean, luck = float(np.mean(actual)), total / len(pools)
    return float((luck >= mean - 1e-9).mean()), float((luck <= mean + 1e-9).mean()), *np.quantile(mean - luck, (.025, .975))


def gain(i, n):
    x = raw()[0]
    return 100 * (x[i + n][4] / x[i + 1][1] - 1) if i + n < len(x) else NAN


def move(i, n):
    x = raw()[0]
    return 100 * (x[i][4] / x[i - n][4] - 1) if i - n >= start() else NAN


def asked(name, ahead=20, some=lambda i: True, among=lambda i: True):
    """Outcomes of the events of a claim and of the days each one is compared with."""
    x, back = raw()[0], BACK[name]
    events, pools = [i for i in first_only(found()[name]) if gain(i, ahead) == gain(i, ahead) and some(i)], []
    for i in events:
        year = [j for j in range(start(), len(x)) if x[j][0].year == x[i][0].year and gain(j, ahead) == gain(j, ahead) and move(j, back) == move(j, back) and among(j)]
        near = [j for j in year if abs(move(j, back) - move(i, back)) <= 1]
        year = near if len(near) >= 10 else sorted(year, key=lambda j: abs(move(j, back) - move(i, back)))[:10]
        pools.append([gain(j, ahead) for j in year])
    return [gain(i, ahead) for i in events], pools


def verdict(name, up, down):
    if name == "record":
        return "說反了" if down < .03 else "沒有被推翻"
    if name == "warning":
        up, down = down, up
    return "說對了" if up < .03 else "說反了" if down < .03 else "看不出來"


# ---------- accounts ----------

def sets():
    order = np.random.default_rng([SEED, 4]).permutation(500)
    return {n: x | dict(length=LENGTHS[k % 3]) for (n, x), k in zip(dealt().items(), order)}


def marked(at, length):
    x = raw()[0]
    return {x[j][0] for i in at for j in range(i, min(i + length, len(x)))}


def pushed(at, n):
    """All of `at` in one year moved on by the same random number of days, around the end of the year."""
    x, out = raw()[0], []
    for y in sorted({v[0].year for v in x[start():]}):
        year = [i for i, v in enumerate(x) if v[0].year == y]
        step = int(np.random.default_rng([SEED, 5, n, y]).integers(1, len(year)))
        out += [year[(i - year[0] + step) % len(year)] for i in at if x[i][0].year == y]
    return sorted(out)


def account(case):
    who, key, n, x = case
    out, at = {}, found()["record"]
    for way in WAYS:
        m = seen(company(who, key), x, who == "E2", x["day"])
        old, on = (m.above.copy(), m.weak.copy()), marked(pushed(at, n) if way.endswith("random") else at, x["length"])
        may, sell = [], []
        for i, d in enumerate(m.days):
            may.append(bool(m.above[i]) and d not in on)
            sell.append(bool(m.weak[i]) or (d in on and way.startswith("alarm")))
        m.above, m.weak = np.array(may), np.array(sell)
        curves, counts, *_ = books_64(m, x | dict(gain=float("inf"), extra=0), "now")
        quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
        ends = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])]
        some = [i for k, i in enumerate(m.t) if m.ok[k].any() and old[0][i]]
        true = marked(at, x["length"])
        moved = (len(some), sum(m.days[i] in true for i in some), int(old[1][m.t0:].sum()), sum(d in true and not w for d, w in zip(m.days[m.t0:], old[1][m.t0:])))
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

    # the index and the contracts
    (x, net), at, a = raw(), found(), start()
    days, c = index()
    late = {d: v for d, v in zip(days, c) if d >= x[a][0]}
    check("交易日和收盤都和前幾輪用的相同", 0, sum(late.get(v[0]) is None or abs(late[v[0]] - v[4]) > .02 for v in x[a:]) + abs(len(late) - len(x[a:])))
    check("交易日沒有外資部位", 0, sum(v[5] is None for v in x[a:]))
    check("資料多出來的日子（主程式只用到 2026/12/24）", 0, len([d for d in net if d <= "2026-12-24"]) - len(x[a:]))
    k = r("checks").set_index("check")
    for d, v in (("2025-07-14", -59873), ("2026-05-08", -54530)):
        check(f"{d} 口數", float(k.value[f"{d} 外資淨部位"]), float(net[d]))
        check(f"{d} 他報的口數", float(v), float(net[d]))

    # first part
    k, f = r("claims").set_index("claim"), r("fake").set_index("claim")
    check("說法的數目", len(k), 3)
    for name in BACK:
        actual, pools = asked(name)
        up, down, low, high = chance(actual, pools)
        for what, theirs, value, close in (("次數", k.times[name], len(actual), 0), ("上漲", k.up_times[name], sum(v > 0 for v in actual), 0), ("平均", k["mean"][name], np.mean(actual), 1e-6), ("中間值", k["median"][name], np.median(actual), 1e-6), ("平常", k.usual[name], np.mean([np.mean(p) for p in pools]), 1e-6),
                                           ("可以比的天數", k.pool[name], np.mean([len(p) for p in pools]), 1e-6), ("達到的機會", k.up[name], up, .02), ("不到的機會", k.down[name], down, .02), ("範圍下緣", k.low[name], low, .15), ("範圍上緣", k.high[name], high, .15)):
            check(f"{name} {what}", float(theirs), float(value), close)
        check(f"{name} 結論", str(k.answer[name]), verdict(name, up, down))
    check("假世界列數", len(f), 3)
    e = r("each_time", parse_dates=["day"])
    check("每一次的列數", len(e), sum(len(first_only(v)) for v in at.values()))
    for name in BACK:
        for i, row in zip(first_only(at[name]), e[e.claim == name].itertuples()):
            value = [x[i][5], x[i][5] - x[i - 1][5], x[i][4], move(i, BACK[name]), gain(i, 5), gain(i, 20), gain(i, 60)]
            theirs = [row.net, row.change, row.close, row.before, row.after_5, row.after_20, row.after_60]
            check(f"{name} {x[i][0].date()} 日期", str(row.day.date()), str(x[i][0].date()))
            check(f"{name} {x[i][0].date()} 各欄最大差異", 0., float(np.nanmax(np.abs(np.array(theirs, float) - np.array(value, float)))) + sum((p != p) != (q != q) for p, q in zip(theirs, value)))
    t = r("extra").set_index(["claim", "name"])
    near = lambda i: x[i][4] < x[i][1] and x[i][4] >= .97 * max(v[2] for v in x[i - 59:i + 1])
    cases = {"看 5 天": dict(ahead=5), "看 60 天": dict(ahead=60), "2011–2018 年": dict(some=lambda i: x[i][0].year < 2019), "2019–2026 年": dict(some=lambda i: x[i][0].year >= 2019)}
    check("補充說明的列數", len(t), 13)
    for name in BACK:
        for what_, case in (cases | ({"只和其他高檔黑 K 比": dict(among=near)} if name == "warning" else {})).items():
            actual, pools = asked(name, **case)
            row, (up, down, *_) = t.loc[(name, what_)], chance(actual, pools)
            for what, theirs, value, close in (("次數", row.times, len(actual), 0), ("平均", row["mean"], np.mean(actual), 1e-6), ("平常", row.usual, np.mean([np.mean(p) for p in pools]), 1e-6), ("達到的機會", row.up, up, .02), ("不到的機會", row.down, down, .02)):
                check(f"{name} {what_} {what}", float(theirs), float(value), close)

    details = r("record_details", parse_dates=["day"])
    values, pools = asked("record")
    records = [i for i in first_only(at["record"]) if np.isfinite(gain(i, 20))]
    check("創高逐筆比較的列數", len(details), len(records))
    for row, i, value, pool in zip(details.itertuples(), records, values, pools):
        day = str(x[i][0].date())
        check(f"{day} 逐筆比較日期", str(row.day.date()), day)
        check(f"{day} 對照日數", row.observations, len(pool))
        check(f"{day} 事件漲跌", row.observed, value)
        check(f"{day} 對照平均", row.usual, np.mean(pool))
        check(f"{day} 與對照差距", row.gap, value - np.mean(pool))

    # sampled accounts
    res = r("results")
    check("帳戶結果表列數", len(res), 500 * 3 * 5 * 4)
    check("設定不同的組數", 0, sum(int(v.length) != own[int(v.n)]["length"] for v in res.drop_duplicates("n").itertuples()))
    ax = res.set_index(["who", "way", "n", "segment"]).sort_index()
    grown = {who: pd.read_pickle(LOCAL / "lin_round126" / f"quarters_{who}.pkl") for who in WHO}
    for (who, key, n), ways in done:
        for way, (spans, q, moved) in ways.items():
            tag = f"{who} {way} 第 {n} 組"
            for p, v in spans.items():
                check(f"{tag} {p} 年化、回檔、筆數最大差異", 0., float(np.abs(ax.loc[(who, way, n, p), ["cagr", "mdd", "entries"]].to_numpy(float) - v).max()))
            row = ax.loc[(who, way, n, key)]
            check(f"{tag} {key} 停買的晚上和天數差異", 0, sum(abs(int(row[c_]) - v) for c_, v in zip(("evenings", "fewer", "sell_days", "more_sell_days"), moved)))
            check(f"{tag} {key} 每季成長最大差異", 0., float(np.abs(grown[who][way, n].loc[q.index] - q).max()), 1e-7)

    # tables
    acc = {(v.who, v.way, int(v.n), v.segment): (v.cagr, v.mdd, v.entries, 0) for v in res.itertuples()}
    old = pd.concat([pd.read_csv(HERE / "research" / "lin_round62" / "results.csv", encoding="utf-8-sig").query("on == 127").assign(who=lambda v: v.who.replace("electronics", "Q")),
                     pd.read_csv(HERE / "research" / "lin_round63" / "results.csv", encoding="utf-8-sig").query("who == 'E2' and way == 'now'")])
    check("現行規則和前輪存檔的最大差異", 0., max(max(abs(p - q) for p, q in zip(acc[v.who, "now", int(v.n), v.segment], (v.cagr, v.mdd, v.entries))) for v in old.itertuples()))
    check("和前輪存檔核對的筆數", int(r("same_as_before").runs.sum()), len(old))
    minus = lambda who, way, base, p, k_, some=own: [acc[who, way, n, p][k_] - acc[who, base, n, p][k_] for n in some]
    y, by_year = r("years").set_index(["who", "year"]), {}
    for who in WHO:
        for way in ("now", *WAYS):
            got = {}
            for q in grown[who][way].index:
                got[int(q[:4])] = got.get(int(q[:4]), 0.) + 100 * float(np.mean(grown[who][way].loc[q].to_numpy()))
            by_year[who, way] = got
            check(f"{who} {way} 每年成長最大差異", 0., max(abs(float(y.loc[(who, k_), way]) - v) for k_, v in got.items()))
    g, m, bl, tc, lv = (r(name).set_index(keys) for name, keys in (("gates", ["rule", "who", "gate"]), ("against", ["way", "base", "who", "segment"]), ("by_length", ["way", "base", "who", "segment", "length"]), ("touched", ["who", "account", "length"]), ("levels", ["who", "way", "segment"])))
    for what, table, many in (("六項標準", g, 24), ("差距", m, 72), ("天數", bl, 216), ("改動", tc, 18), ("中間值", lv, 60)):
        check(f"{what}表列數", len(table), many)
    for way, base in [v for u in RULES for v in ((u, "now"), (f"{u}_random", "now"), (u, f"{u}_random"))]:
        for who in WHO:
            for p in SPANS:
                for n in (None, *LENGTHS):
                    some, row = [i for i, v in own.items() if n in (None, v["length"])], m.loc[(way, base, who, p)] if n is None else bl.loc[(way, base, who, p, n)]
                    for k_, col in enumerate(("cagr", "mdd", "entries")):
                        check(f"差距 {way}-{base} {who} {p} {n or '全部'} {col}", float(row[col]), middle(minus(who, way, base, p, k_, some)))
                    check(f"差距 {way}-{base} {who} {p} {n or '全部'} 變好的組", float(row.better), share(minus(who, way, base, p, 0, some), lambda v: v > 1e-10))
    for (who, way, p), row in lv.iterrows():
        for k_, col in enumerate(("cagr", "mdd", "entries")):
            check(f"中間值 {who} {way} {p} {col}", float(row[col]), middle([acc[who, way, n, p][k_] for n in own]))
    for (who, key, n), row in tc.iterrows():
        v = ax.loc[(who, "now")].xs(key, level="segment")
        v = v[[own[int(i)]["length"] == n for i in v.index]]
        for col in ("evenings", "fewer", "sell_days", "more_sell_days"):
            check(f"改動多少 {who} {key} {n} {col}", float(row[col]), float(v[col].mean()))
    b = r("by_year").set_index(["who", "year"])
    for who in WHO:
        for rule in RULES:
            change = {k_: by_year[who, rule][k_] - by_year[who, "now"][k_] for k_ in by_year[who, "now"]}
            for label, v in (("平均", list(change.values())), ("不含 2026", [w for k_, w in change.items() if k_ != 2026])):
                check(f"每年差距 {who} {rule} {label}", float(b.loc[(who, label), rule]), float(np.mean(v)))
    signs = np.array(list(itertools.product((1, -1), repeat=15)), np.int8)
    for rule in RULES:
        for who in ("Q", "E2"):
            change = np.array([by_year[who, rule][k_] - by_year[who, "now"][k_] for k_ in sorted(by_year[who, "now"])])
            low = lambda w, base, spans, k_=0: min(middle(minus(w, rule, base, p, k_)) for p in spans)
            for gate, v, passed in (("大多數數字都賺更多", share(minus(who, rule, "now", FULL, 0), lambda q: q > 1e-10), lambda q: q >= 75), ("三個時期都沒有少賺", low(who, "now", PERIODS), lambda q: q >= -1e-10), ("回檔沒有變深", low(who, "now", PERIODS, 1), lambda q: q >= -1 - 1e-10),
                                    ("不是碰巧", 100 * float(np.mean(signs @ change >= change.sum() - 1e-10)), lambda q: q < 5), ("換一群股票也有用", low("others", "now", ("2012-16", FULL)), lambda q: q > 1e-10),
                                    ("贏過換個時間", low(who, f"{rule}_random", ("2012-16", FULL)), lambda q: q > 1e-10)):
                check(f"{rule} {who} {gate} 數值", float(g.loc[(rule, who, gate), "value"]), float(v))
                check(f"{rule} {who} {gate} 判定", str(bool(g.loc[(rule, who, gate), "passed"])), str(bool(passed(v))))
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    return out


if __name__ == "__main__":
    a = run(int(sys.argv[1]) if len(sys.argv) > 1 else 2)
    print(a[~a.same].to_string(), f"\n{int(a.same.sum())} of {len(a)} the same")
