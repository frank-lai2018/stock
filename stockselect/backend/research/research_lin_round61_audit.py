"""Independent check of round 61: every mark outside electronics is worked out again from the raw files for every evening, and accounts, gaps, chances, gates and every table
are worked out again with plain loops or exact counts, without importing the programs of rounds 52, 57, 60 and 61.
Run:  python -X utf8 -W ignore research_lin_round61_audit.py [workers]"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
import csv
import datetime
import itertools
import math
import sys

import numpy as np
import pandas as pd

from research_lin_round51_audit import critical
from research_lin_round52_audit import summary
from research_lin_round57_audit import raw
from research_lin_round60_audit import FULL, KEYS, PERIODS, TODAY, books, cells, drawn, every, middle, ready, seen, share

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round61", HERE / ".local"
WHO, WAYS, DAYS = ("Q", "E2", "others"), ("mon", "tue", "wed", "thu", "fri", "daily"), ("mon", "tue", "wed", "thu", "fri")
EVERY, HOLDS, SPANS = 50, (1, 5, 20, 40, 60), (*PERIODS, FULL)                # every 50th of the 500 settings is run again


def prepare(key):
    """Marks of the companies outside electronics on every evening; the two market rules as in electronics."""
    e, inside = raw(key), ready(key)
    a = every(e, lambda s, m: e.printed.get((s, m), (None, None)))
    a |= {k: v for k, v in inside.items() if k.startswith(("above_", "bear_"))}
    pd.to_pickle(dict(key=key, **a, core=np.zeros(len(a["ids"]), bool), seeded=np.zeros(len(a["ids"]), bool)), LOCAL / "lin_round61" / f"audit_{key}.pkl")
    return key


@lru_cache(maxsize=2)
def company(who, key):
    return pd.read_pickle(LOCAL / "lin_round61" / f"audit_{key}.pkl") if who == "others" else ready(key)


def differ(key):
    a = company("others", key)
    with np.load(LOCAL / "lin_round61" / f"marks_{key}.npz") as b:
        return [(f"非電子股 {what}", x, y) for what, x, y in cells(key, a, b)]


# ---------- accounts ----------

def account(case):
    who, key, way, n, x = case
    m = seen(company(who, key), x, who == "E2", None if way == "daily" else WAYS.index(way))
    used = []
    curves, counts, _ = books(m, x, 200, used)
    quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
    ends = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])]
    level = np.log(curves[:, [m.t0 - 1, *ends]]).mean(axis=0)
    many = [int(m.ok[k].sum()) for k, i in enumerate(m.t) if m.above[i]]
    extra = (sum(many), sum(v > 0 for v in many), 100 * sum(used) / (x["slots"] * 200 * (len(m.days) - m.t0)))
    return case[:4], {p: np.median(v, axis=1) for p, v in summary(m, curves, counts).items()}, pd.Series(np.diff(level), index=quarter[ends]), extra


# ---------- stock by stock ----------

def sale(m, i, j, hold):
    """The first open at least `hold` days after the purchase at which the stock can be sold; the last close if there is none."""
    d = i + 1 + hold
    while d < len(m.days) and not m.sell[d, j]:
        d += 1
    return m.o[d, j] if d < len(m.days) else m.last[-1, j]


def compared(case):
    """Every evening above the season line: the wanted stocks against all that may be bought, for five holding times; and the stocks of Monday to Wednesday followed until Thursday."""
    who, key = case
    a = company(who, key)
    m = seen(a, TODAY, who == "E2", None)
    may = a["base"] & a["amount_20"] & a["line_known_50"] & a["weeks_known_12"]
    rows, gain, average = [], {}, {}
    for k, i in enumerate(m.t):
        if not m.above[i]:
            continue
        on, pool = np.flatnonzero(m.ok[k]), np.flatnonzero(may[k])
        for hold in HOLDS:
            if i + 1 + hold < len(m.days) and len(pool):
                every_ = [100 * (sale(m, i, j, hold) / m.o[i + 1, j] - 1) for j in pool]
                mean = sum(every_) / len(every_)
                if hold == 40:
                    average[k] = mean
                    gain |= {(k, j): v for j, v in zip(pool, every_)}
                if len(on):
                    mine = dict(zip(pool, every_))
                    rows.append((who, key, m.days[i], m.days[i].weekday(), hold, len(on), sum(mine[j] for j in on) / len(on) - mean, mean))
    weeks = defaultdict(list)
    for k, i in enumerate(m.t):
        weeks[m.days[i].isocalendar()[:2]].append(k)
    moves = []
    for ks in weeks.values():
        thursday = [k for k in ks if m.days[m.t[k]].weekday() == 3]
        before = [k for k in ks if m.days[m.t[k]].weekday() < 3 and m.above[m.t[k]]]
        if not thursday or m.t[thursday[0]] + 41 >= len(m.days):
            continue
        z = thursday[0]
        for j in sorted({j for k in before for j in np.flatnonzero(m.ok[k])}):
            f = next(k for k in before if m.ok[k, j])
            still = bool(m.ok[z, j] and m.above[m.t[z]])
            other = [q for q in np.flatnonzero(may[f] & may[z])]
            drift = sum(m.o[m.t[z] + 1, q] / m.o[m.t[f] + 1, q] for q in other) / len(other)
            moves.append((who, key, m.days[m.t[f]], m.ids[j], still, gain[f, j] - average[f], gain[z, j] - average[z] if still else math.nan, 100 * (m.o[m.t[z] + 1, j] / m.o[m.t[f] + 1, j] - drift)))
    return rows, moves


# ---------- chances ----------

def ahead(v, c):
    return sum(row[c] - (sum(row) - row[c]) / 4 for row in v) / len(v)


def exact(v, value):
    """Exact chance that the average of one weekday per year, each as likely as the others, is at least this far ahead: every combination of the first and of the last years."""
    one = [[row[c] - (sum(row) - row[c]) / 4 for c in range(5)] for row in v]
    half = len(one) // 2
    left, right = (np.sort(np.array([sum(x) for x in itertools.product(*part)])) for part in (one[:half], one[half:]))
    return float((len(right) - np.searchsorted(right, value * len(one) - 1e-9 - left, side="left")).sum() / (len(left) * len(right)))


def lead_of(s, n, choice):
    """Average of the evenings of the chosen weekday of every year against all others."""
    a, b = sum(s[y][c] for y, c in enumerate(choice)), sum(n[y][c] for y, c in enumerate(choice))
    return a / b - (sum(map(sum, s)) - a) / (sum(map(sum, n)) - b)


def run(workers=6):
    rows = []

    def check(what, theirs, mine, close=1e-6):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close or (np.isnan(theirs) and np.isnan(mine))
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name, folder=OUT, **q: pd.read_csv(folder / f"{name}.csv", encoding="utf-8-sig", **q)
    own = {n: x for n, (kind, x) in enumerate(drawn()) if kind == "small"}
    with ProcessPoolExecutor(workers) as pool:
        list(pool.map(prepare, KEYS))
        for part in pool.map(differ, KEYS):
            for what, theirs, mine in part:
                check(what, theirs, mine)
        stocks = [pool.submit(compared, (who, key)) for key in KEYS[::-1] for who in WHO]
        some = [(who, key, way, n, own[n]) for key in KEYS[::-1] for way in WAYS[::-1] for who in WHO[::-1] for n in list(own)[::EVERY]]
        done = list(pool.map(account, some, chunksize=1))
        stocks = [f.result() for f in stocks]
    d = r("results")
    check("結果表的列數", len(d), 500 * 6 * 3 * 4)
    check("設定的組數", d.n.nunique(), len(own))
    at, growth = d.set_index(["who", "way", "n", "segment"]).sort_index(), {(who, k): pd.read_pickle(LOCAL / "lin_round61" / f"quarters_{who}_{k}.pkl") for who in WHO for k in KEYS}
    for (who, key, way, n), spans, quarter, extra in done:
        name = f"{who} {way} 第 {n} 組"
        for p, v in spans.items():
            x = at.loc[(who, way, n, p)]
            check(f"{name} {p} 年化、回檔、筆數，最大差異", 0., float(np.abs(x[["cagr", "mdd", "entries"]].to_numpy(float) - v).max()))
            check(f"{name} {p} 合格檔數、有合格的晚上、名額用掉多少，最大差異", 0., float(np.abs(x[["signals", "evenings", "filled"]].to_numpy(float) - extra).max()))
        check(f"{name} {key} 每季成長，最大差異", 0., float(np.abs(growth[who, key][way, n] - quarter).max()), 1e-7)
    # stock by stock
    x, w = r("looks", parse_dates=["day"]), r("waited", dtype=dict(stock=str), parse_dates=["day"])
    mine, moves = pd.DataFrame([v for a, _ in stocks for v in a], columns=x.columns), pd.DataFrame([v for _, b in stocks for v in b], columns=w.columns)
    for name, a, b, keys, values in (("每晚的差距", x, mine, ["who", "account", "day", "hold"], ["weekday", "stocks", "gap", "pool"]), ("等到週四的股票", w, moves, ["who", "account", "day", "stock"], ["still", "early", "late", "moved"])):
        check(f"{name}，列數", len(a), len(b))
        both = a.merge(b, on=keys, suffixes=("", "_mine"))
        check(f"{name}，對得上的列數", len(both), len(a))
        for v in values:
            p, q = both[v].astype(float), both[f"{v}_mine"].astype(float)
            check(f"{name}，{v} 最大差異", 0., float((p - q).abs().max()))
            check(f"{name}，{v} 缺值不同的列數", 0, int((p.isna() != q.isna()).sum()))
    # yearly growth, tables by way
    y, by_year = r("years"), {}
    for who in WHO:
        total = defaultdict(lambda: np.zeros(6))
        for k in KEYS:
            g = growth[who, k]
            for line, v in zip(g.index, np.column_stack([sum(g[way, n].to_numpy() for n in own) / 500 for way in WAYS])):
                total[int(line[:4])] += 100 * v
        by_year[who] = [list(map(float, total[k])) for k in sorted(total)]
        t = y[y.who == who].set_index("year")
        check(f"{who} 每年成長，最大差異", 0., max(abs(t[way][k] - total[k][c]) for k in total for c, way in enumerate(WAYS)))
        check(f"{who} 年數", len(t), 15)
    etf = r("etf", HERE / "research" / "lin_round52").set_index("segment")
    value = {k: {n: v for n, v in zip(g.n, zip(g.cagr, g.mdd, g.entries))} for k, g in d.groupby(["who", "way", "segment"])}
    b = r("by_way").set_index(["who", "way", "segment"])
    check("六種看法表的列數", len(b), 3 * 7 * 4)
    for who, way, p in b.index:
        v = [value[who, z, p][n] for z in (DAYS if way == "week" else (way,)) for n in own]
        s = sorted(c for c, _, _ in v)
        edge = lambda q: s[int(q * (len(s) - 1))] + (q * (len(s) - 1) % 1) * (s[min(len(s) - 1, int(q * (len(s) - 1)) + 1)] - s[int(q * (len(s) - 1))])
        want = dict(cagr=middle(s), mdd=middle(m for _, m, _ in v), entries=middle(e for _, _, e in v), low=edge(.05), high=edge(.95), ahead=share(s, lambda c: c > etf.etf[p]), calmer=share([m for _, m, _ in v], lambda m: m > etf.etf_mdd[p]))
        for k, z in want.items():
            check(f"{who} {way} {p} {k}", float(b.loc[(who, way, p), k]), float(z))
    c = r("chances").set_index(["who", "way", "account"])
    for (who, way, key), g in d[d.segment.isin(("2012-16", FULL))].groupby(["who", "way", "account"]):
        for k in ("signals", "evenings", "filled"):
            check(f"{who} {way} {key} 平均{k}", float(c.loc[(who, way, key), k]), sum(g[k]) / 500)
    # first question
    f, chosen, each_day = r("first").set_index("who"), {}, r("every_weekday").set_index(["who", "what"])
    check("每個星期幾的表，列數", len(each_day), 3 * 3)
    for turn, who in enumerate(WHO):
        v = [row[:5] for row in by_year[who]]
        sums = {h: ([[0.] * 5 for _ in range(15)], [[0] * 5 for _ in range(15)]) for h in (1, 40)}
        for day, hold, gap in zip(mine.day[mine.who == who], mine.hold[mine.who == who], mine.gap[mine.who == who]):
            if hold in sums and day.weekday() < 5:
                sums[hold][0][day.year - 2012][day.weekday()] += gap
                sums[hold][1][day.year - 2012][day.weekday()] += 1
        s, n = sums[40]
        a, z = ahead(v, 3), lead_of(s, n, [3] * 15)
        check(f"{who} 帳戶，週四多多少", float(f.accounts[who]), a)
        check(f"{who} 一檔一檔比，週四多多少", float(f.stocks[who]), z)
        check(f"{who} 帳戶，靠運氣的機會（算出所有組合，容許抽樣誤差）", float(f.p_accounts[who]), exact(v, a), .006)
        check(f"{who} 帳戶最好的一天", f.best[who], DAYS[int(np.argmax([ahead(v, k) for k in range(5)]))])
        check(f"{who} 一檔一檔比最好的一天", f.best_stock[who], DAYS[int(np.argmax([lead_of(s, n, [k] * 15) for k in range(5)]))])
        rng = np.random.default_rng([2026, turn])                              # other draws than the program's
        choice = rng.integers(5, size=(40_000, 15))
        ss, nn = np.array(s), np.array(n)
        up, down = sum(ss[k][choice[:, k]] for k in range(15)), sum(nn[k][choice[:, k]] for k in range(15))
        fake = up / down - (ss.sum() - up) / (nn.sum() - down)
        check(f"{who} 一檔一檔比，靠運氣的機會（另外抽，容許抽樣誤差）", float(f.p_stocks[who]), float((fake >= z - 1e-9).mean()), .011)
        one = np.array([[row[k] - (sum(row) - row[k]) / 4 for k in range(5)] for row in v])
        deal = np.argsort(rng.random((40_000, 15, 5)), axis=2)
        top = np.max([sum(one[k][deal[:, k, day]] for k in range(15)) / 15 for day in range(5)], axis=0)
        check(f"{who} 五天裡最好的那天，靠運氣的機會（另外抽，容許抽樣誤差）", float(f.p_best[who]), float((top >= max(ahead(v, k) for k in range(5)) - 1e-9).mean()), .011)
        chosen[who] = a, z, one, fake
        for what, leads, table in [("accounts", [ahead(v, k) for k in range(5)], None), *((f"after {h}", [lead_of(*sums[h], [k] * 15) for k in range(5)], sums[h]) for h in (1, 40))]:
            for k, day in enumerate(DAYS):
                check(f"{who} {what} {day} 多多少", float(each_day.loc[(who, what), day]), leads[k])
            if table is None:
                five = np.stack([sum(one[k][deal[:, k, day]] for k in range(15)) / 15 for day in range(5)])
            else:
                up, down = np.array(table[0]), np.array(table[1])
                a_, b_ = (np.stack([sum(x[k][deal[:, k, day]] for k in range(15)) for day in range(5)]) for x in (up, down))
                five = a_ / b_ - (up.sum() - a_) / (down.sum() - b_)
            check(f"{who} {what} 最好的一天，靠運氣的機會（另外抽，容許抽樣誤差）", float(each_day.p_best[who, what]), float((five.max(axis=0) >= max(leads) - 1e-9).mean()), .011)
            check(f"{who} {what} 最差的一天，靠運氣的機會（另外抽，容許抽樣誤差）", float(each_day.p_worst[who, what]), float((five.min(axis=0) <= min(leads) + 1e-9).mean()), .011)
        each = sum(one[k][choice[:, k]] for k in range(15)) / 15
        for name, x_ in (("accounts", each), ("stocks", fake)):
            for side, at_ in (("low", .05), ("high", .95)):
                check(f"{who} {name}，靠運氣常見範圍的{'下' if side == 'low' else '上'}緣（另外抽，容許抽樣誤差）", float(f[f"{side}_{name}"][who]), float(np.sort(x_)[int(at_ * len(x_))]), .05 * float(np.std(x_)))
    a, z, one, fake = chosen["others"]
    luck = sum(one[k][np.random.default_rng([2027, k]).integers(5, size=40_000)] for k in range(15)) / 15
    for name, x_, gain in (("able_accounts", luck, chosen["Q"][0]), ("able_stocks", fake, chosen["Q"][1])):
        check(f"看得出來的機會 {name}（另外抽，容許抽樣誤差）", float(f[name]["others"]), float((x_ + gain > np.sort(x_)[int(.95 * len(x_))]).mean()), .025)
    p, q = f.p_accounts["others"], f.p_stocks["others"]
    answer = "真的比較好" if a > 0 and z > 0 and p < .05 and q < .05 else "反而比較差" if a < 0 and z < 0 else "看不出來"
    check("第一問", f.answer["others"], answer)
    k = r("fake")
    check("打亂標籤的次數", len(k), 1000)
    for v in k.itertuples():
        want = "真的比較好" if v.accounts > 0 and v.stocks > 0 and v.p_accounts < .05 and v.p_stocks < .05 else "反而比較差" if v.accounts < 0 and v.stocks < 0 else "看不出來"
        if v.answer != want:
            check(f"打亂標籤第 {v.set} 次的判定", v.answer, want)
    for column, x_ in (("accounts", luck), ("stocks", fake)):
        check(f"打亂標籤，{column} 的平均（容許抽樣誤差）", float(k[column].mean()), float(np.mean(x_)), 5 * float(np.std(x_)) / math.sqrt(1000))
    # second question
    t, g, u = r("against").set_index(["who", "segment"]), r("gates").set_index(["who", "gate"]), r("against_thursday").set_index(["who", "segment"])
    less = {(who, p, c): [value[who, "daily", p][n][c] - sum(value[who, z, p][n][c] for z in DAYS) / 5 for n in own] for who in WHO for p in SPANS for c in range(3)}
    for who in WHO:
        for p in SPANS:
            for c, name in enumerate(("cagr", "mdd", "entries")):
                check(f"{who} {p} 每天看多多少 {name}", float(t.loc[(who, p), name]), middle(less[who, p, c]))
            check(f"{who} {p} 每天看比較好的組數", float(t.loc[(who, p), "better"]), share(less[who, p, 0], lambda v: v > 1e-10))
            direct = [[value[who, "daily", p][n][c] - value[who, "thu", p][n][c] for n in own] for c in range(3)]
            for name, x_ in zip(("cagr", "mdd", "entries"), direct):
                check(f"{who} {p} 每天看比週四多多少 {name}", float(u.loc[(who, p), name]), middle(x_))
            check(f"{who} {p} 每天看比週四好的組數", float(u.loc[(who, p), "better"]), share(direct[0], lambda v: v > 1e-10))
    for who in ("Q", "E2"):
        extra = [row[5] - sum(row[:5]) / 5 for row in by_year[who]]
        signs = sum(sum(s * v for s, v in zip(sign, extra)) >= sum(extra) - 1e-9 for sign in itertools.product((1, -1), repeat=15)) / 2 ** 15
        want = {"大多數數字都賺更多": (share(less[who, FULL, 0], lambda v: v > 1e-10), lambda v: v >= 75), "三個時期都沒有少賺": (min(middle(less[who, p, 0]) for p in PERIODS), lambda v: v >= 0), "回檔沒有變深": (min(middle(less[who, p, 1]) for p in PERIODS), lambda v: v >= -1),
                "不是碰巧": (100 * signs, lambda v: v < 5), "換一群股票也有用": (min(middle(less["others", p, 0]) for p in ("2012-16", FULL)), lambda v: v > 0)}
        passed = [on(v) for v, on in want.values()]
        for (gate, (v, on)), ok in zip(want.items(), passed):
            check(f"{who} {gate}", float(g.value[who, gate]), float(v))
            check(f"{who} {gate}，過了沒", str(bool(g.passed[who, gate])), str(bool(ok)))
            check(f"{who} 決定（{gate}）", g.decision[who, gate], "維持週四" if answer == "真的比較好" else "改成每天看" if all(passed) else "不改，看哪天都可以")
    # tables that only describe
    t = r("by_weekday").set_index(["who", "hold", "weekday"])
    check("按星期幾比的列數", len(t), 3 * 5 * 5)
    for (who, hold, day), v in mine[mine.weekday < 5].groupby(["who", "hold", "weekday"]):
        for name, z in dict(evenings=len(v), stocks=sum(v.stocks), gap=sum(v.gap) / len(v), pool=sum(v.pool) / len(v)).items():
            check(f"{who} 抱 {hold} 天，星期 {day + 1}，{name}", float(t.loc[(who, hold, day), name]), float(z))
    t = r("worth").set_index(["who", "group", "what"])
    check("等到週四的表，列數", len(t), 3 * 6)
    for who, group, what in t.index:
        v = [(day, z) for a, day, s, z in zip(moves.who, moves.day, moves.still, moves[what]) if a == who and (group == "all" or s == (group == "still")) and z == z]
        mean, quarter = sum(z for _, z in v) / len(v), defaultdict(float)
        for day, z in v:
            quarter[day.year, (day.month - 1) // 3] += z - mean
        n = len(quarter)
        half = critical(n - 1, .01) * math.sqrt(sum(z * z for z in quarter.values()) * n / (n - 1)) / len(v)
        for name, z in dict(trades=len(v), value=mean, low=mean - half, high=mean + half).items():
            check(f"{who} {group} {what} {name}", float(t.loc[(who, group, what), name]), float(z))
    t = r("largest", dtype=dict(stock=str))
    for who in ("Q", "E2"):
        total = defaultdict(lambda: np.zeros(6))
        for key in KEYS:
            g = pd.read_pickle(LOCAL / "lin_round61" / f"stocks_{who}_{key}.pkl")
            for s, v in zip(g.index, g[list(WAYS)].to_numpy()):
                total[str(s)] += v
        x_ = t[t.who == who].set_index("stock")
        others = {s: (v[0] + v[1] + v[2] + v[4]) / 4 for s, v in total.items()}
        check(f"{who} 每檔貢獻的列數", len(x_), sum(1 for s, v in total.items() if v[3] != 0 or others[s] != 0))
        check(f"{who} 每檔貢獻，最大差異", 0., max(max(abs(x_.thu[s] - total[s][3]), abs(x_.rest[s] - others[s]), abs(x_.extra[s] - total[s][3] + others[s])) for s in x_.index))
        check(f"{who} 照多賺的多少排", 0, int((x_.extra.diff().dropna() > 1e-9).sum()))
    with open(HERE / "research" / "lin_round49" / "slips.csv", encoding="utf-8-sig", newline="") as file:
        bought = {(v["day"], v["stock"]) for v in csv.DictReader(file) if v["act"] in ("buy", "add")}
    t = r("his_days").set_index("weekday")
    for day in range(5):
        on = [k for k, _ in bought if datetime.date.fromisoformat(k).weekday() == day]
        check(f"他在星期 {day + 1} 買的筆數", int(t.slips[day]), len(on))
        check(f"他在星期 {day + 1} 買的日數", int(t.days[day]), len(set(on)))
    for name in ("same_as_57", "same_as_60"):
        t = r(name)
        check(f"{name}，和存檔的最大差異", 0., float(t.gap.max()))
    a = pd.DataFrame(rows)
    a.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    return a


if __name__ == "__main__":
    a = run(int(sys.argv[1]) if len(sys.argv) > 1 else 6)
    print(a[~a.same].to_string(), f"\n{int(a.same.sum())} of {len(a)} the same")
