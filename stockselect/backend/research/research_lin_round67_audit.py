"""Independent check of round 67: the index is compared with the official file of the project, the annual line, outcomes, chances, episodes and fake worlds are worked out again with other methods
(sums over runs of days instead of Fourier transforms), and the states of breakout stocks, sampled accounts, yearly growth, gates and every table are worked out again
without importing the programs of rounds 52, 57 and 60 to 67.
Run:  python -X utf8 -W ignore research_lin_round67_audit.py [workers]"""
from bisect import bisect_right
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
import csv
import itertools
import json
import math
import os
import sys

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from stock_paths import DATA_DIR

from research_lin_round52_audit import summary
from research_lin_round60_audit import FULL, KEYS, PERIODS, middle, seen, share
from research_lin_round61_audit import company
from research_lin_round62_audit import dealt
from research_lin_round64_audit import books_64

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round67", HERE / ".local"
WHO, RULES, SPANS = ("Q", "E2", "others"), ("both", "buy", "hold"), (*PERIODS, FULL)
NINE = [(a, b) for a in (220, 240, 260) for b in (1, 5, 20)]               # copied from the design by hand
SEED, WORLDS, EVERY = 67, 1000, 50


# ---------- index and annual line ----------

@lru_cache(maxsize=1)
def index():
    rows = json.loads((LOCAL / "lin_round67" / "taiex_finmind.json").read_text(encoding="utf-8"))["data"]
    rows = sorted((r["date"], float(r["close"])) for r in rows)
    return [pd.Timestamp(d) for d, _ in rows], [c for _, c in rows]


def averages(c, n):
    """Moving averages from exact sums, None where there are too few days."""
    return [None if i < n - 1 else math.fsum(c[i - n + 1:i + 1]) / n for i in range(len(c))]


@lru_cache(maxsize=None)
def points_up(n, back):
    """date: does the annual line point up?"""
    days, c = index()
    out = {}
    for i, d in enumerate(days):
        if i - back < n - 1:
            out[d] = False
        else:                                                            # the difference of two averages is what came in less what went out
            out[d] = math.fsum(c[i - back + 1:i + 1]) - math.fsum(c[i - n - back + 1:i - n + 1]) > 0
    return out


# ---------- first part ----------

def table_of(c):
    """Day by day: does everything exist, below the season line, annual line up, percent after 60 days, fell by a tenth."""
    n, total = len(c), np.r_[0, np.cumsum(c)]
    season = np.r_[np.full(59, np.nan), (total[60:] - total[:-60]) / 60]
    up = np.zeros(n, bool)
    up[240:] = c[240:] > c[:n - 240]
    ok = np.arange(n) >= 240
    ok &= np.arange(n) + 60 < n
    later, fell = np.full(n, np.nan), np.full(n, np.nan)
    later[:n - 60] = 100 * (c[60:] / c[:n - 60] - 1)
    w = np.lib.stride_tricks.sliding_window_view(c[1:], 60).min(axis=1)
    fell[:n - 60] = w <= c[:n - 60] * .9
    with np.errstate(invalid="ignore"):
        return ok, c < season, up, later, fell


def runs_of(up):
    edge = np.flatnonzero(np.diff(np.r_[0, up.astype(int), 0]))
    return edge[::2], edge[1::2]


def shifted_gaps(v, below, up, least=240):
    """Every turned time axis: sums of the value and of the days below the line over the runs in which the annual line points up."""
    n = len(v)
    s = np.r_[0, np.cumsum(np.tile(np.where(below, v, 0.), 2))]
    k = np.r_[0, np.cumsum(np.tile(below, 2).astype(np.int64))]
    a, z = runs_of(up)
    move = np.arange(least, n - least + 1)
    lo = (a[:, None] + move) % n
    hi = lo + (z - a)[:, None]
    total, count = (s[hi] - s[lo]).sum(axis=0), (k[hi] - k[lo]).sum(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        return total / count - (s[n] - total) / (k[n] - count)


def plain_gap(v, below, up):
    a, b = v[below & up], v[below & ~up]
    return a.sum() / len(a) - b.sum() / len(b) if len(a) and len(b) else math.nan


def verdict(g, luck):
    luck = luck[~np.isnan(luck)]
    p, q = float(np.mean(luck > g - 1e-9)), float(np.mean(luck < g + 1e-9))
    return p, "說對了" if g > 0 and p < .05 else "說反了" if g < 0 and q < .05 else "看不出來"


def worlds():
    """The same draws as the program, judged with the sums over runs."""
    _, c = index()
    c = np.array(c)
    ok, below, up, later, fell = table_of(c)
    real = (later[ok], -100 * fell[ok]), below[ok], up[ok]
    rng, step = np.random.default_rng([SEED, 1]), np.diff(np.log(c))
    hits = np.zeros((2, 2))
    for _ in range(WORLDS):
        turned = np.roll(real[2], int(rng.integers(240, len(real[2]) - 240 + 1)))
        path = c[0] * np.exp(np.r_[0, np.cumsum(rng.permutation(step))])
        o, b, u, r, f = table_of(path)
        for w, (values, bb, uu) in enumerate(((real[0], real[1], turned), ((r[o], -100 * f[o]), b[o], u[o]))):
            for k in range(2):
                hits[w, k] += verdict(plain_gap(values[k], bb, uu), shifted_gaps(values[k], bb, uu))[1] == "說對了"
    return 100 * hits / WORLDS


# ---------- breakout stocks by the state of the market ----------

def by_state(case):
    who, key = case
    a = company(who, key)
    f = lambda name: a[name]
    pool = f("base") & f("amount_20") & f("line_known_50") & f("weeks_known_12")
    if "line_tie_50" in a:
        above_line = f("line_50") & ~f("line_tie_50")
    else:
        above_line = f("line_50")
    want = pool & above_line & f("weeks_12") & f("rises") & f("growth_20")
    up, T, J = points_up(240, 1), len(a["days"]), len(a["ids"])
    nxt = np.full((T + 1, J), T)
    for t in range(T - 1, -1, -1):
        nxt[t] = np.where(a["sell"][t], t, nxt[t + 1])
    out = []
    for k, i in enumerate(a["t"]):
        if i + 41 >= T:
            continue
        s = nxt[i + 41]
        px = np.where(s == T, a["last"][-1], a["o"][np.minimum(s, T - 1), np.arange(J)])
        with np.errstate(invalid="ignore", divide="ignore"):
            r = 100 * (px / a["o"][i + 1] - 1)
        x, y = r[want[k] & np.isfinite(r)], r[pool[k] & np.isfinite(r)]
        if len(x):
            state = "季線上" if a["above_60"][i] else "季線下，年線往上" if up[a["days"][i]] else "季線下，年線往下"
            out.append((who, state, a["days"][i], len(x), x.sum(), y.mean() * len(x), int((x > 0).sum())))
    return out


# ---------- accounts ----------

def sets():
    order = np.random.default_rng([SEED, 2]).permutation(500)
    return {n: x | dict(zip(("line_days", "back"), NINE[k % 9])) for (n, x), k in zip(dealt().items(), order)}


def changed(m, way, up):
    """Days on which may be bought and on which everything goes, day by day."""
    rule, blind = way.split("_")[0], way.endswith("blind")
    may, out = [], []
    for i, d in enumerate(m.days):
        u, a, b = blind or up[d], bool(m.above[i]), bool(m.weak[i])
        may.append(a or (u and (rule == "both" or (rule == "buy" and not b))))
        out.append(b and not (u and rule in ("both", "hold")))
    m.above, m.weak = np.array(may), np.array(out)
    return m


def account(case):
    who, key, n, x = case
    out = {}
    for way in (*RULES, *(() if who == "others" else (f"{r}_blind" for r in RULES))):
        m = seen(company(who, key), x, who == "E2", x["day"])
        old = m.above.copy(), m.weak.copy()
        m = changed(m, way, points_up(x["line_days"], x["back"]))
        curves, counts, *_ = books_64(m, x | dict(gain=float("inf"), extra=0), "now")
        quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
        ends = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])]
        some = [i for k, i in enumerate(m.t) if m.ok[k].any()]
        extra = (len(some), sum(bool(m.above[i]) and not old[0][i] for i in some), int(old[1][m.t0:].sum()), int((old[1] & ~m.weak)[m.t0:].sum()))
        out[way] = {p: np.median(v, axis=1) for p, v in summary(m, curves, counts).items()}, pd.Series(np.diff(np.log(curves[:, [m.t0 - 1, *ends]]).mean(axis=0)), index=quarter[ends]), extra
    return (who, key, n), out


def run(workers=2):
    rows = []

    def check(what, theirs, mine, close=1e-6):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close or (np.isnan(theirs) and np.isnan(mine))
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name, folder=OUT, **q: pd.read_csv(folder / f"{name}.csv", encoding="utf-8-sig", **q)
    own = sets()
    with ProcessPoolExecutor(workers) as pool:
        fakes = pool.submit(worlds)
        stocks = [pool.submit(by_state, (who, key)) for who in ("Q", "others") for key in KEYS]
        done = list(pool.map(account, [(who, k, n, own[n]) for k in KEYS[::-1] for who in WHO for n in list(own)[::EVERY]], chunksize=1))
        fakes, stocks = fakes.result(), [x for f in stocks for x in f.result()]

    # the index against the official file
    days, c = index()
    with open(Path(DATA_DIR) / "Index" / "TWSE.csv", encoding="utf-8-sig", newline="") as f:
        official = {pd.Timestamp(x["date"]): float(x["price"]) for x in csv.DictReader(f)}
    both = [(official[d], v) for d, v in zip(days, c) if d in official]
    check("加權指數和證交所檔案重疊的天數", len(official), len(both))
    check("加權指數和證交所檔案的最大差距", 0., max(abs(a - b) for a, b in both), .011)
    same = r("same_index")
    check("和研究快取的最大差距", 0., float(same.largest_gap_pct.max()), 1e-9)
    check("研究快取裡缺的天數", 0, int(same.absent.sum()))

    # first part
    ok, below, up, later, fell = table_of(np.array(c))
    check("年線往上的日子，兩種算法不同的天數", 0, sum(points_up(240, 1)[d] != bool(u) for d, u in zip(days, up)))
    x, year = r("claims").set_index(["claim", "era"]), np.array([d.year for d in days])
    for name, v, sign in (("rise", later, 1), ("calm", -100 * fell, -1)):
        p, answer = verdict(plain_gap(v[ok], below[ok], up[ok]), shifted_gaps(v[ok], below[ok], up[ok]))
        check(f"{name} 碰巧的機會", float(x.p[name, "全部"]), p, 2e-4)
        check(f"{name} 結論", x.answer[name, "全部"], answer)
        for era, a, z in (("全部", 0, 9999), ("1999-2011", 1999, 2011), ("2012-2026", 2012, 2026)):
            s = ok & below & (year >= a) & (year <= z)
            check(f"{name} {era} 天數，往上", int(x.days_up[name, era]), int((s & up).sum()))
            check(f"{name} {era} 天數，往下", int(x.days_down[name, era]), int((s & ~up).sum()))
            check(f"{name} {era} 往上", float(x.up[name, era]), sign * float(v[s & up].mean()))
            check(f"{name} {era} 往下", float(x.down[name, era]), sign * float(v[s & ~up].mean()))
            check(f"{name} {era} 差距", float(x.gap[name, era]), float(v[s & up].mean() - v[s & ~up].mean()))
    f = r("fake").set_index(["world", "claim"]).right
    for w, world in enumerate(("轉開的年線", "打亂的指數")):
        for k, name in enumerate(("rise", "calm")):
            check(f"假世界 {world} {name}", float(f[world, name]), float(fakes[w, k]), .11)
            check(f"假世界 {world} {name} 不超過 6%", 1, int(fakes[w, k] <= 6))
    season, e = averages(c, 60), r("episodes", parse_dates=["day"])
    state = [i >= 240 and c[i] < season[i] and bool(up[i]) for i in range(len(c))]
    first = [i for i in range(len(c)) if state[i] and not any(state[max(0, i - 20):i])]
    check("剛跌破季線、年線往上的次數", len(e), len(first))
    for row, i in zip(e.itertuples(), first):
        tag = str(days[i].date())
        check(f"{tag} 日期", str(row.day.date()), tag)
        for h in (20, 60, 120):
            check(f"{tag} 之後 {h} 天", float(getattr(row, f"after_{h}")), 100 * (c[i + h] / c[i] - 1) if i + h < len(c) else math.nan)
        check(f"{tag} 之後最低", float(row.lowest), 100 * (min(c[i:i + 121]) / c[i] - 1))
        turn = [q - i for q in range(i, min(i + 121, len(c))) if not up[q]]
        check(f"{tag} 年線轉下", float(row.line_turned_after), float(turn[0]) if turn else math.nan)
    t = r("today").iloc[0]
    annual = averages(c, 240)
    for name, v in dict(close=c[-1], season=season[-1], annual=annual[-1], annual_before=annual[-2], turns_below=c[-240], room=100 * (c[-240] / c[-1] - 1), old_top_ahead=max(c[-240:-220]), old_top_60=max(c[-240:-180])).items():
        check(f"現在 {name}", float(t[name]), v)
    d = pd.DataFrame(stocks, columns=["who", "state", "day", "n", "gain", "pool", "win"])
    d["span"] = ["2012-16" if v.year < 2017 else "2017-23" if v.year < 2024 else "2024-26" for v in d.day]
    s = r("states").set_index(["who", "state", "span"])
    check("大盤狀態表列數", len(s), sum(len(g.span.unique()) + 1 for _, g in d.groupby(["who", "state"])))
    for (who, st), g in d.groupby(["who", "state"]):
        for span, v in [("全部", g), *g.groupby("span")]:
            row, n = s.loc[(who, st, span)], v.n.sum()
            for name, value in dict(evenings=len(v), stocks=n, months=len({(q.year, q.month) for q in v.day}), gain=v.gain.sum() / n, pool=v.pool.sum() / n, extra=(v.gain - v.pool).sum() / n, win=100 * v.win.sum() / n).items():
                check(f"大盤狀態 {who} {st} {span} {name}", float(row[name]), float(value))

    # settings and sampled accounts
    z = r("settings").set_index("n")
    check("設定表組數", len(z), 500)
    check("設定不同的組數", 0, sum(tuple(z.loc[n, ["day", "line_days", "back"]]) != (v["day"], v["line_days"], v["back"]) for n, v in own.items()))
    res = r("results")
    check("帳戶結果表列數", len(res), 500 * (6 + 6 + 3) * 4)
    at = res.set_index(["who", "way", "n", "segment"]).sort_index()
    grown = {who: pd.read_pickle(LOCAL / "lin_round67" / f"quarters_{who}.pkl") for who in WHO}
    for (who, key, n), ways in done:
        for way, (spans, q, extra) in ways.items():
            tag = f"{who} {way} 第 {n} 組"
            for p, v in spans.items():
                check(f"{tag} {p} 年化、回檔、筆數最大差異", 0., float(np.abs(at.loc[(who, way, n, p), ["cagr", "mdd", "entries"]].to_numpy(float) - v).max()))
            row = at.loc[(who, way, n, key)]
            check(f"{tag} {key} 放寬的晚上和天數差異", 0, sum(abs(int(row[k]) - v) for k, v in zip(("evenings", "more_evenings", "sell_days", "fewer_sell_days"), extra)))
            check(f"{tag} {key} 每季成長最大差異", 0., float(np.abs(grown[who][way, n].loc[q.index] - q).max()), 1e-7)

    # tables
    a = pd.read_csv(HERE / "research" / "lin_round62" / "results.csv", encoding="utf-8-sig").query("on == 127")
    a = a.assign(who=a.who.replace("electronics", "Q"), way="now")
    b = pd.read_csv(HERE / "research" / "lin_round63" / "results.csv", encoding="utf-8-sig").query("who == 'E2' and way == 'now'")
    cols = ["who", "way", "n", "segment", "cagr", "mdd", "entries"]
    acc = {(v.who, v.way, int(v.n), v.segment): (v.cagr, v.mdd, v.entries) for v in pd.concat([res[cols], a[cols], b[cols]]).itertuples()}
    minus = lambda who, way, base, p, k: [acc[who, way, n, p][k] - acc[who, base, n, p][k] for n in own]
    y, by_year = r("years").set_index(["who", "year"]), {}
    for who in WHO:
        old = pd.read_pickle(LOCAL / "lin_round63" / "quarters_E2.pkl")["now"] if who == "E2" else pd.read_pickle(LOCAL / "lin_round62" / f"quarters_{'others' if who == 'others' else 'electronics'}.pkl").xs(127, axis=1, level=1)
        for way in ("now", *RULES, *(() if who == "others" else (f"{v}_blind" for v in RULES))):
            table = old if way == "now" else grown[who][way]
            got = {}
            for q in table.index:
                got[int(q[:4])] = got.get(int(q[:4]), 0.) + 100 * float(np.mean(table.loc[q].to_numpy()))
            by_year[who, way] = got
            check(f"{who} {way} 每年成長最大差異", 0., max(abs(float(y.loc[(who, k), way]) - v) for k, v in got.items()))
    g, m, lv, nine, tc = (r(name).set_index(keys) for name, keys in (("gates", ["rule", "who", "gate"]), ("against", ["way", "base", "who", "segment"]), ("levels", ["who", "way", "segment"]),
                                                                     ("by_line", ["rule", "who", "segment", "line_days", "back"]), ("touched", ["who", "way", "account"])))
    check("六項標準表列數", len(g), 36)
    check("差距表列數", len(m), 3 * (3 + 2 + 2) * 4)
    check("九種年線表列數", len(nine), 3 * 3 * 4 * 9)
    for way, base in [v for u in RULES for v in ((u, "now"), (f"{u}_blind", "now"), (u, f"{u}_blind"))]:
        for who in WHO if "blind" not in way + base else WHO[:2]:
            for p in SPANS:
                for k, col in enumerate(("cagr", "mdd", "entries")):
                    check(f"差距 {way}-{base} {who} {p} {col}", float(m.loc[(way, base, who, p), col]), middle(minus(who, way, base, p, k)))
                check(f"差距 {way}-{base} {who} {p} 變好的組", float(m.loc[(way, base, who, p), "better"]), share(minus(who, way, base, p, 0), lambda v: v > 1e-10))
    for (who, way, p), row in lv.iterrows():
        for k, col in enumerate(("cagr", "mdd", "entries")):
            check(f"中間值 {who} {way} {p} {col}", float(row[col]), middle([acc[who, way, n, p][k] for n in own]))
    for (rule, who, p, line, back), row in nine.iterrows():
        some = [n for n, v in own.items() if (v["line_days"], v["back"]) == (line, back)]
        for k, col in enumerate(("cagr", "mdd")):
            check(f"年線 {line} 日比 {back} 天前 {rule} {who} {p} {col}", float(row[col]), middle([acc[who, rule, n, p][k] - acc[who, "now", n, p][k] for n in some]))
    for (who, way, key), row in tc.iterrows():
        v = at.loc[(who, way)].xs(key, level="segment")
        for col, value in dict(evenings=v.evenings.mean(), more=(100 * v.more_evenings / v.evenings).mean(), sell_days=v.sell_days.mean(), fewer=(100 * v.fewer_sell_days / v.sell_days).mean()).items():
            check(f"改動多少 {who} {way} {key} {col}", float(row[col]), float(value))
    signs = np.array(list(itertools.product((1, -1), repeat=15)), np.int8)
    for rule in RULES:
        for who in ("Q", "E2"):
            full, change = minus(who, rule, "now", FULL, 0), np.array([by_year[who, rule][k] - by_year[who, "now"][k] for k in sorted(by_year[who, "now"])])
            low = lambda w, base, spans, k=0: min(middle(minus(w, rule, base, p, k)) for p in spans)
            for gate, v, passed in (("大多數數字都賺更多", share(full, lambda q: q > 1e-10), lambda q: q >= 75), ("三個時期都沒有少賺", low(who, "now", PERIODS), lambda q: q >= -1e-10), ("回檔沒有變深", low(who, "now", PERIODS, 1), lambda q: q >= -1 - 1e-10),
                                    ("不是碰巧", 100 * float(np.mean(signs @ change >= change.sum() - 1e-10)), lambda q: q < 5), ("換一群股票也有用", low("others", "now", ("2012-16", FULL)), lambda q: q > 1e-10),
                                    ("贏過乾脆不看大盤", low(who, f"{rule}_blind", ("2012-16", FULL)), lambda q: q > 1e-10)):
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
