"""Independent check of round 70: the lunar new year is found from the longest winter break instead of a table, chances are counted with every year drawn on its own from a second random generator,
and random stretches, breakout stocks, sampled accounts, yearly growth, gates and every table are worked out again without importing the programs of rounds 52, 57 and 60 to 70.
Run:  python -X utf8 -W ignore research_lin_round70_audit.py [workers]"""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
import itertools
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
OUT, LOCAL = HERE / "research" / "lin_round70", HERE / ".local"
WHO, RULES, SPANS, LENGTHS = ("Q", "E2", "others"), ("both", "buy"), (*PERIODS, FULL), (20, 40, 60)
SEED, EVERY, YEARS = 70, 50, range(2000, 2027)


# ---------- the calendar ----------

@lru_cache(maxsize=1)
def calendar():
    """Trading days with those that are still to come, and per year the place of the last one before the longest break between 5 January and 10 March."""
    days = list(index()[0])
    d = days[-1]
    while d < pd.Timestamp("2027-02-01"):
        d += pd.Timedelta(days=1)
        if d.weekday() < 5 and d not in (pd.Timestamp("2026-12-25"), pd.Timestamp("2027-01-01")):
            days.append(d)
    last = {}
    for y in range(1999, 2027):
        some = [i for i, d in enumerate(days) if pd.Timestamp(y, 1, 5) <= d <= pd.Timestamp(y, 3, 10)]
        last[y] = max(some[:-1], key=lambda i: (days[i + 1] - days[i]).days)
    last[2027] = len(days) - 1
    return days, last


def marks(ends, length):
    days, _ = calendar()
    return {days[i] for e in ends for i in range(max(0, e - length + 1), e + 1)}


def stretches(n, length):
    _, last = calendar()
    return [int(np.random.default_rng([SEED, 3, n, y]).integers(last[y - 1] + length, last[y] - length + 1)) for y in range(2000, 2028)]


# ---------- first part ----------

def year_pools(length):
    """Per year the gains over `length` days that end between two holidays; the last one is the year itself. With the place of every day."""
    _, last = calendar()
    c = index()[1]
    return {y: [(i, 100 * (c[i] / c[i - length] - 1)) for i in range(last[y - 1] + 1, last[y] + 1) if i >= length] for y in YEARS}


def chance(actual, pools, draws=200000, seed=7):
    """How often one random day of every year does at least as well on average; more draws and another generator than the program."""
    rng = np.random.Generator(np.random.MT19937(seed))
    total = np.zeros(draws)
    for p in pools:
        total += rng.choice(np.array(p), draws)
    return float((total / len(pools) >= np.mean(actual) - 1e-12).mean())


# ---------- breakout stocks ----------

def bought_near(case):
    who, key = case
    a = company(who, key)
    f = lambda name: a[name]
    above_line = f("line_50") & ~f("line_tie_50") if "line_tie_50" in a else f("line_50")
    want = f("base") & f("amount_20") & f("line_known_50") & f("weeks_known_12") & above_line & f("weeks_12") & f("rises") & f("growth_20")
    near, T, J = marks(calendar()[1].values(), 40), len(a["days"]), len(a["ids"])
    nxt = np.full((T + 1, J), T)
    for t in range(T - 1, -1, -1):
        nxt[t] = np.where(a["sell"][t], t, nxt[t + 1])
    out = []
    for k, i in enumerate(a["t"]):
        if i + 41 >= T:
            continue
        for j in np.flatnonzero(want[k]):
            s = nxt[i + 41, j]
            r = 100 * ((a["last"][-1, j] if s == T else a["o"][s, j]) / a["o"][i + 1, j] - 1)
            if r == r:
                out.append((who, not a["above_60"][i], a["days"][i] in near, a["days"][i], r))
    return out


# ---------- accounts ----------

def sets():
    order = np.random.default_rng([SEED, 4]).permutation(500)
    return {n: x | dict(length=LENGTHS[k % 3]) for (n, x), k in zip(dealt().items(), order)}


def account(case):
    who, key, n, x = case
    out, true, other = {}, marks(calendar()[1].values(), x["length"]), marks(stretches(n, x["length"]), x["length"])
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
        near = [pool.submit(bought_near, (who, key)) for who in ("Q", "others") for key in KEYS]
        done = list(pool.map(account, [(who, k, n, own[n]) for k in KEYS[::-1] for who in WHO for n in list(own)[::EVERY]], chunksize=1))
        near = [x for f in near for x in f.result()]

    # calendar
    days, last = calendar()
    c = index()[1]
    h = r("holidays", parse_dates=["new_year", "last", "next"]).set_index("year")
    check("農曆年的次數", len(h), len(YEARS))
    for y in YEARS:
        check(f"{y} 封關日", str(h["last"][y].date()), str(days[last[y]].date()))
        check(f"{y} 初一在封關和開紅盤之間", 1, int(days[last[y]] < h.new_year[y] < days[last[y] + 1]))
        check(f"{y} 休市天數", int(h.days_closed[y]), (days[last[y] + 1] - days[last[y]]).days)

    # index
    k, f = r("claims").set_index("length"), r("fake").set_index("length")
    for n in LENGTHS:
        pools = year_pools(n)
        actual, luck = [pools[y][-1][1] for y in YEARS], [[v for _, v in pools[y]] for y in YEARS]
        p = chance(actual, luck)
        for what, theirs, mine, close in (("平均", k["mean"][n], np.mean(actual), 1e-6), ("中間值", k["median"][n], np.median(actual), 1e-6), ("上漲次數", k.up[n], sum(v > 0 for v in actual), 0), ("平常平均", k.usual[n], np.mean([np.mean(v) for v in luck]), 1e-6),
                                          ("平常上漲比例", k.usual_up[n], 100 * np.mean([np.mean(np.array(v) > 0) for v in luck]), 1e-6), ("碰巧的機會", k.above[n], p, .012)):
            check(f"年前 {n} 天 {what}", float(theirs), float(mine), close)
        if n in f.index:
            check(f"年前 {n} 天 結論", str(k.answer[n]), "說對了" if p < .05 else "說反了" if p > .95 else "看不出來")
            check(f"年前 {n} 天 假世界不超過 6%", 1, int(f.right[n] <= 6))
    e = r("each_year").set_index("year")
    season = [math.fsum(c[i - 59:i + 1]) / 60 if i >= 59 else math.nan for i in range(len(c))]
    for y in YEARS:
        i = last[y]
        for what, theirs, mine in (("年前 20 天", e.before_20[y], 100 * (c[i] / c[i - 20] - 1)), ("年前 40 天", e.before_40[y], 100 * (c[i] / c[i - 40] - 1)), ("年前 60 天", e.before_60[y], 100 * (c[i] / c[i - 60] - 1)), ("年後 20 天", e.after[y], 100 * (c[i + 20] / c[i] - 1)), ("一開始在季線下", float(e.under_season[y]), float(c[i - 20] < season[i - 20]))):
            check(f"{y} {what}", float(theirs), float(mine))
    x = r("extra").set_index(["length", "years_of"])
    for n in (20, 60):
        pools = year_pools(n)
        actual = {y: pools[y][-1][1] for y in YEARS}
        best = sorted(actual, key=actual.get)[-3:]
        cases = {"2000-2011": (range(2000, 2012), None), "2012-2026": (range(2012, 2027), None), "拿掉年前漲最多的三年": ([y for y in YEARS if y not in best], None), "一開始在季線下": ([y for y in YEARS if c[last[y] - n] < season[last[y] - n]], True), "一開始在季線上": ([y for y in YEARS if not c[last[y] - n] < season[last[y] - n]], False)}
        for name, (some, state) in cases.items():
            luck = [[v for i, v in pools[y] if state is None or (c[i - n] < season[i - n]) == state] for y in some]
            mine = [actual[y] for y in some]
            row = x.loc[(n, name)]
            for what, theirs, value, close in (("年數", row.years, len(mine), 0), ("上漲", row.up, sum(v > 0 for v in mine), 0), ("平均", row["mean"], np.mean(mine), 1e-6), ("中間值", row["median"], np.median(mine), 1e-6), ("平常", row.usual, np.mean([np.mean(v) for v in luck]), 1e-6), ("碰巧的機會", row.above, chance(mine, luck), .015)):
                check(f"事後補看 {n} 天 {name} {what}", float(theirs), float(value), close)
    for row in r("profile").itertuples():
        g = [100 * (c[last[y] + row.end] / c[last[y] + row.start] - 1) for y in YEARS if last[y] + row.start >= 0 and last[y] + row.end < len(c)]
        for what, theirs, value in (("年數", row.years, len(g)), ("平均", row.mean, np.mean(g)), ("中間值", row.median, np.median(g)), ("上漲", row.up, sum(v > 0 for v in g))):
            check(f"封關前後 {row.start} 到 {row.end} 天 {what}", float(theirs), float(value))
    t = r("today").iloc[0]
    for what, theirs, value in (("收盤", t.close, c[-1]), ("季線", t.season, season[-1]), ("離封關幾天", t.days_left, last[2027] - (len(c) - 1))):
        check(f"現在 {what}", float(theirs), float(value))
    check("現在 封關日", str(t["last"])[:10], str(days[-1].date()))
    check("現在 年前 20 天開始", str(t.starts_20)[:10], str(days[-20].date()))
    s = r("stocks").set_index(["who", "under_season", "near"])
    d = pd.DataFrame(near, columns=["who", "under", "near", "day", "gain"])
    for (who, under, close_by), v in d.groupby(["who", "under", "near"]):
        row = s.loc[(who, bool(under), bool(close_by))]
        for what, theirs, value in (("檔數", row.stocks, len(v)), ("晚上", row.evenings, v.day.nunique()), ("平均", row.gain, v.gain.mean()), ("上漲", row.win, 100 * (v.gain > 0).mean()), ("幾個冬天", row.winters, len({q.year + (q.month >= 11) for q in v.day if True} if close_by else {(q + pd.Timedelta(days=60)).year for q in v.day}))):
            check(f"突破股 {who} {'季線下' if under else '季線上'} {'年前' if close_by else '其他'} {what}", float(theirs), float(value))

    # settings and sampled accounts
    z, res = r("settings").set_index("n"), r("results")
    check("設定不同的組數", 0, sum((z.day[n], z.length[n]) != (v["day"], v["length"]) for n, v in own.items()))
    check("帳戶結果表列數", len(res), 500 * (4 + 4 + 2) * 4)
    at = res.set_index(["who", "way", "n", "segment"]).sort_index()
    grown = {who: pd.read_pickle(LOCAL / "lin_round70" / f"quarters_{who}.pkl") for who in WHO}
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
                                    ("贏過隨便挑一段", low(who, f"{rule}_random", ("2012-16", FULL)), lambda q: q > 1e-10)):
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
