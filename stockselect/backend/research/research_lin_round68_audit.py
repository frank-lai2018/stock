"""Independent check of round 68: what foreign investors and trusts held is worked out again company by company from the raw rows, the regressions are solved with one column per evening,
and his slips, sampled accounts, yearly growth, gates and every table are worked out again without importing the programs of rounds 52, 57 and 60 to 68.
Run:  python -X utf8 -W ignore research_lin_round68_audit.py [workers]"""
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

from research_lin_round51_audit import critical
from research_lin_round52_audit import summary
from research_lin_round60_audit import FULL, KEYS, PERIODS, middle, seen, share
from research_lin_round61_audit import company
from research_lin_round62_audit import dealt
from research_lin_round64_audit import books_64
from research_lin_round66_audit import raw_price_and_amt20

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round68", HERE / ".local"
GROUPS, WHO, SPANS = ("electronics", "others"), ("Q", "E2", "others"), (*PERIODS, FULL)
FLOORS, CLAIMS, AFTER = (3, 5, 10), ("foreign", "trust"), (5, 20, 40, 60)
SEED, FAKES, OLDEST, EVERY = 68, 1000, 10, 50


def span_of(day):
    return "2012-16" if day.year < 2017 else "2017-23" if day.year < 2024 else "2024-26"


# ---------- holdings from the raw rows ----------

@lru_cache(maxsize=1)
def rows_by_company():
    """stock: (dates, ratios, issued) and stock: (dates, net buying of trusts); dates as day numbers."""
    base = LOCAL / "lin_round68"
    number = lambda s: pd.to_datetime(s).to_numpy().astype("datetime64[D]").astype(int)
    held, trust = {}, {}
    d = pd.read_pickle(base / "held.pkl")
    for s, g in d.sort_values("trade_date").groupby("stock_id"):
        held[s] = number(g.trade_date), g.ratio.to_numpy(float), g.issued.to_numpy(float)
    t = pd.read_pickle(base / "trust.pkl")
    for s, g in t.sort_values("trade_date").groupby("stock_id"):
        trust[s] = number(g.trade_date), g.net.fillna(0).to_numpy(float)                     # three rows are empty: no trades that day
    for f in (base / "holdings").glob("*.json"):
        x = json.loads(f.read_text(encoding="utf-8"))
        if f.stem in held or not x:
            continue
        x = sorted({r[0]: r for r in reversed(x)}.values())
        held[f.stem] = number([r[0] for r in x]), np.array([r[2] for r in x], float), np.array([r[3] for r in x], float)
        some = sorted((LOCAL / "lin_round43" / "finmind").glob(f"TaiwanStockInstitutionalInvestorsBuySell_{f.stem}_*.json"))
        got = {}
        for r in json.loads(some[0].read_text(encoding="utf-8")) if some else []:
            if r["name"] == "Investment_Trust":
                got.setdefault(r["date"], r["buy"] - r["sell"])
        if got:
            trust[f.stem] = number(sorted(got)), np.array([got[k] for k in sorted(got)], float)
    return held, trust


def latest(calendar, at, dates, values):
    """For every position: the newest value on the days before it, not more than OLDEST rows older than the day before."""
    place = np.searchsorted(calendar, dates)
    ok = np.isfinite(values)
    place, values = place[ok], values[ok]
    k = np.searchsorted(place, at - 1, side="right") - 1
    good = k >= 0
    out = np.full(len(at), np.nan)
    good[good] = (at[good] - 1 - place[k[good]]) <= OLDEST
    out[good] = values[k[good]]
    return out


@lru_cache(maxsize=4)
def held_of(grp, key):
    held, trust = rows_by_company()
    a = company("Q" if grp == "electronics" else "others", key)
    days = np.array([d.to_datetime64() for d in a["days"]]).astype("datetime64[D]").astype(int)
    all_held, all_trust = np.unique(np.concatenate([v[0] for v in held.values()])), np.unique(np.concatenate([v[0] for v in trust.values()]))
    one, two = np.union1d(all_held, days), np.union1d(all_trust, days)
    shares_on = np.union1d(all_held, all_trust)
    at1, at2, ids = np.searchsorted(one, days), np.searchsorted(two, days), [str(s) for s in a["ids"]]
    out = {k: np.full((len(days), len(ids)), np.nan) for k in ("foreign", "trust", "issued")}
    for j, s in enumerate(ids):
        if s in held:
            d, ratio, issued = held[s]
            issued = np.where(issued > 0, issued, np.nan)
            out["foreign"][:, j], out["issued"][:, j] = latest(one, at1, d, ratio), latest(one, at1, d, issued)
            if s in trust:
                when, net = trust[s]
                line = np.zeros(len(all_trust))
                line[np.searchsorted(all_trust, when)] = net
                first = np.searchsorted(all_trust, when[0])
                total = np.r_[0., np.cumsum(line)]
                end = np.arange(first + 239, len(all_trust))
                year = total[end + 1] - total[end - 239]
                now = latest(shares_on, np.searchsorted(shares_on, all_trust[end]) + 1, d, issued)      # the shares of the same day
                out["trust"][:, j] = latest(two, at2, all_trust[end], 100 * year / now)
    t = np.where(np.isnan(out["trust"]) | (out["trust"] < 0), 0, out["trust"])
    return out | dict(held=out["foreign"] + t, ids=ids)


# ---------- stock by stock ----------

def cells(case):
    grp, key = case
    a, h = company("Q" if grp == "electronics" else "others", key), held_of(grp, key)
    _, ids, price, amount = raw_price_and_amt20(grp, key)
    assert ids == h["ids"]
    f, T, J = lambda n: a[n], len(a["days"]), len(ids)
    want = f("base") & f("amount_20") & f("line_known_50") & f("weeks_known_12") & f("line_50") & f("weeks_12") & f("rises") & f("growth_20") & a["above_60"][a["t"]][:, None] & (amount[a["t"]] > 0)
    nxt = np.full((T + 1, J), T)
    for t in range(T - 1, -1, -1):
        nxt[t] = np.where(a["sell"][t], t, nxt[t + 1])
    out = []
    for k, j in np.argwhere(want):
        i, row = int(a["t"][k]), {}
        for hold in AFTER:
            row[f"after_{hold}"] = math.nan
            if i + 1 + hold < T:
                s = nxt[i + 1 + hold, j]
                row[f"after_{hold}"] = 100 * ((a["last"][-1, j] if s == T else a["o"][s, j]) / a["o"][i + 1, j] - 1)
        p = [v for v in price[max(0, i - 1 - OLDEST):i, j][::-1] if v == v]
        out.append(dict(k=int(k) + (0 if key == KEYS[0] else 10 ** 6), day=a["days"][i], size=math.log(amount[i, j]), foreign=h["foreign"][i, j], trust=h["trust"][i, j], held=h["held"][i, j],
                        cap=math.log(h["issued"][i, j] * p[0]) if p and h["issued"][i, j] == h["issued"][i, j] else math.nan, **row))
    return grp, key, pd.DataFrame(out)


def solved(g, name, hold, kind, rng=None):
    """The slope from one big least-squares problem: a column for every evening, the ones that are taken out, and the holding."""
    x = g.foreign / 10 if name == "foreign" else g.trust.clip(-10, 10)
    ok = x.notna() & g[f"after_{hold}"].notna() & (g.cap.notna() if kind == "cap" else True)
    g, x = g[ok], x[ok].to_numpy(float)
    if len(g) < 6:
        return None
    evening = g.k.to_numpy()
    D = (evening[:, None] == np.unique(evening)[None, :]).astype(float)
    s = g["size"].to_numpy(float) - g["size"].mean()
    Z = np.column_stack([D, *(() if kind == "plain" else (s, s * s)), *((g.cap.to_numpy(float) - g.cap.mean(),) if kind == "cap" else ())])
    y = g[f"after_{hold}"].to_numpy(float)
    many = x[np.argsort(rng.random((FAKES, len(x))), axis=1)].T if rng else np.zeros((len(x), 0))
    left = np.column_stack([x, y, many])
    left = left - Z @ np.linalg.lstsq(Z, left, rcond=None)[0]
    a, b, m = left[:, 0], left[:, 1], left[:, 2:]
    if a @ a <= 1e-9:
        return None
    square = (m * m).sum(axis=0)
    return len(g), D.shape[1], float(a @ b / (a @ a)), np.where(square > 1e-9, m.T @ b / np.where(square > 1e-9, square, 1), 0)


def compare(case):
    d, grp, name, hold, kind = case
    main, out = (hold, kind) == (40, "amount"), []
    for q, g in d.groupby([f"{v.year}Q{v.quarter}" for v in d.day]):
        rng = np.random.default_rng([SEED, 1, GROUPS.index(grp), CLAIMS.index(name), int(q[:4]), int(q[-1])]) if main else None
        r = solved(g, name, hold, kind, rng)
        if r:
            out.append((grp, name, hold, kind, q, *r))
    return out


def reach(v):
    v = np.asarray(v, float)
    half = critical(len(v) - 1, .01) * v.std(axis=0, ddof=1) / math.sqrt(len(v))
    return v.mean(axis=0), v.mean(axis=0) - half, v.mean(axis=0) + half


def side(low, high):
    return "對" if low > 0 else "反" if high < 0 else "看不出來"


def answer(a, b):
    return {("對", "對"): "說對了", ("反", "反"): "說反了", ("對", "看不出來"): "只在電子股對", ("看不出來", "對"): "只在非電子股對"}.get((a, b), "看不出來")


# ---------- accounts ----------

def sets():
    order = np.random.default_rng([SEED, 2]).permutation(500)
    return {n: x | dict(floor=FLOORS[k % 3]) for (n, x), k in zip(dealt().items(), order)}


def account(case):
    who, key, n, x = case
    h, m = held_of("others" if who == "others" else "electronics", key), seen(company(who, key), x, who == "E2", x["day"])
    want, loose, some = m.ok & m.above[m.t][:, None], np.zeros(m.ok.shape, bool), np.zeros(m.ok.shape, bool)
    for k, i in enumerate(m.t):
        js = np.flatnonzero(want[k])
        bad = [j for j in js if h["held"][i, j] < x["floor"]]
        loose[k, bad] = True
        if bad:
            u = np.random.default_rng([SEED, 3, n, m.days[i].toordinal()]).random(len(m.ids))
            some[k, sorted(js, key=lambda j: u[j])[:len(bad)]] = True
    quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
    ends, out = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])], {}
    for way, drop in (("no_loose", loose), ("no_loose_random", some)):
        v = seen(company(who, key), x, who == "E2", x["day"])
        v.ok = m.ok & ~drop
        curves, counts, *_ = books_64(v, x | dict(gain=float("inf"), extra=0), "now")
        out[way] = {p: np.median(b, axis=1) for p, b in summary(v, curves, counts).items()}, pd.Series(np.diff(np.log(curves[:, [m.t0 - 1, *ends]]).mean(axis=0)), index=quarter[ends]), (int(want.sum()), int(loose.sum()))
    return (who, key, n), out


def run(workers=2):
    rows = []

    def check(what, theirs, mine, close=1e-6):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close or (np.isnan(theirs) and np.isnan(mine))
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name, folder=OUT, **q: pd.read_csv(folder / f"{name}.csv", encoding="utf-8-sig", **q)
    own = sets()
    views = [(c, 40, "amount") for c in CLAIMS] + [(c, h, "amount") for c in CLAIMS for h in (5, 20, 60)] + [(c, 40, k) for c in CLAIMS for k in ("plain", "cap")]
    with ProcessPoolExecutor(workers) as pool:
        waiting = [pool.submit(account, (who, k, n, own[n])) for k in KEYS[::-1] for who in WHO for n in list(own)[::EVERY]]
        mine = {(g, k): d for g, k, d in pool.map(cells, [(g, k) for g in GROUPS for k in KEYS])}
        both = {g: pd.concat([mine[g, k] for k in KEYS], ignore_index=True) for g in GROUPS}
        quarters = [x for v in pool.map(compare, [(both[g], g, *v) for v in views for g in GROUPS]) for x in v]
        done = [f.result() for f in waiting]

    # holdings
    cover = r("coverage").set_index(["who", "account"])
    for g in GROUPS:
        for k in KEYS:
            h, d = held_of(g, k), mine[g, k]
            with np.load(LOCAL / "lin_round68" / f"held_{g}_{k}.npz") as f:
                for c in ("foreign", "trust", "held"):
                    check(f"{g} {k} {c} 有沒有數字不同的格數", 0, int((np.isnan(f[c]) != np.isnan(h[c])).sum()))
                    check(f"{g} {k} {c} 最大差異", 0., float(np.nanmax(np.abs(f[c] - h[c]))), 1e-7)
            row = cover.loc[(g, k)]
            check(f"{g} {k} 候選次數", int(row["cells"]), len(d))
            for c, v in dict(no_foreign=100 * d.foreign.isna().mean(), no_trust=100 * d.trust.isna().mean(), foreign_50=d.foreign.median(), trust_50=d.trust.median(), **{f"under_{x}": 100 * (d.held < x).sum() / d.held.notna().sum() for x in FLOORS}).items():
                check(f"{g} {k} {c}", float(row[c]), float(v))
    raw = pd.read_pickle(LOCAL / "lin_round68" / "held.pkl")
    check("外資持股比例的範圍在 0 到 100 之間", 1, int(raw.ratio.between(0, 100).all()))

    # stock by stock
    q = r("quarters").set_index(["who", "claim", "hold", "control", "quarter"])
    check("逐季比較列數", len(q), len(quarters))
    worst = np.zeros(3)
    for g, name, hold, kind, quarter, n, evenings, value, _ in quarters:
        v = q.loc[(g, name, hold, kind, quarter)]
        worst = np.maximum(worst, [abs(v.stocks - n), abs(v.evenings - evenings), abs(v.value - value)])
    for what, v in zip(("股票數", "晚上數", "差距"), worst):
        check(f"逐季比較 {what} 最大差異", 0., float(v), 1e-5)
    s, sides, luck = r("comparisons").set_index(["who", "claim", "hold", "control", "span"]), {}, {}
    for name, hold, kind in views:
        for g in GROUPS:
            x = [v for v in quarters if v[:4] == (g, name, hold, kind)]
            for span in ("全部", *PERIODS):
                some = [v for v in x if span == "全部" or span_of(pd.Period(v[4]).start_time) == span]
                row = s.loc[(g, name, hold, kind, span)]
                check(f"比較 {g} {name} {hold} 天 {kind} {span} 季數", int(row.quarters), len(some))
                for c, v in zip(("value", "low", "high"), reach([v[7] for v in some])):
                    check(f"比較 {g} {name} {hold} 天 {kind} {span} {c}", float(row[c]), float(v))
            if (hold, kind) == (40, "amount"):
                _, low, high = reach([v[7] for v in x])
                sides[name, g], luck[name, g] = side(low, high), reach(np.stack([v[8] for v in x]))[1] > 0
    j, a, f = r("claims").set_index(["claim", "who"]), r("answers").set_index("claim"), r("fake").set_index("claim")
    for name in CLAIMS:
        for g in GROUPS:
            check(f"{name} {g} 方向", str(j.side[name, g]), sides[name, g])
            check(f"假世界 {name} {g}", float(f.loc[name, g]), 100 * float(luck[name, g].mean()), .11)
        both_right = 100 * float((luck[name, "electronics"] & luck[name, "others"]).mean())
        check(f"假世界 {name} 兩群都對", float(f.loc[name, "both"]), both_right, .11)
        check(f"假世界 {name} 不超過 1%", 1, int(both_right <= 1))
        check(f"{name} 結論", str(a.answer[name]), answer(sides[name, "electronics"], sides[name, "others"]))

    # his slips
    with open(HERE / "research" / "lin_round49" / "slips.csv", encoding="utf-8-sig", newline="") as file:
        buys = sorted({(x["day"], x["stock"]) for x in csv.DictReader(file) if x["act"] in ("buy", "add")})
    got = []
    for g in GROUPS:
        h, days = held_of(g, FULL), company("Q" if g == "electronics" else "others", FULL)["days"]
        for day, stock in buys:
            if stock in h["ids"]:
                i = min(int(days.searchsorted(pd.Timestamp(day))), len(days) - 1)
                got.append((day, stock, *(float(h[c][i, h["ids"].index(stock)]) for c in ("foreign", "trust", "held"))))
    got = pd.DataFrame(got, columns=["day", "stock", "foreign", "trust", "held"]).drop_duplicates(["day", "stock"])
    c = mine["electronics", FULL]
    his = r("his").set_index("group")
    for name, v in (("his", got), ("candidates", c[c.day >= pd.Timestamp(got.day.min())])):
        for col, value in dict(count=len(v), foreign=v.foreign.median(), trust=v.trust.median(), held=v.held.median(), **{f"under_{x}": 100 * (v.held < x).mean() for x in FLOORS}, trust_over_1=100 * (v.trust >= 1).mean()).items():
            check(f"扣訊單對照 {name} {col}", float(his.loc[name, col]), float(value))

    # settings and sampled accounts
    z, res = r("settings").set_index("n"), r("results")
    check("設定不同的組數", 0, sum((z.day[n], z.floor[n]) != (v["day"], v["floor"]) for n, v in own.items()))
    check("帳戶結果表列數", len(res), 500 * 2 * 3 * 4)
    at = res.set_index(["who", "way", "n", "segment"]).sort_index()
    grown = {who: pd.read_pickle(LOCAL / "lin_round68" / f"quarters_{who}.pkl") for who in WHO}
    for (who, key, n), ways in done:
        for way, (spans, g, (wanted, left)) in ways.items():
            tag = f"{who} {way} 第 {n} 組"
            for p, v in spans.items():
                check(f"{tag} {p} 年化、回檔、筆數最大差異", 0., float(np.abs(at.loc[(who, way, n, p), ["cagr", "mdd", "entries"]].to_numpy(float) - v).max()))
            row = at.loc[(who, way, n, key)]
            check(f"{tag} {key} 想買和剔除的次數差異", 0, abs(int(row.wanted) - wanted) + abs(int(row["out"]) - left))
            check(f"{tag} {key} 每季成長最大差異", 0., float(np.abs(grown[who][way, n].loc[g.index] - g).max()), 1e-7)

    # tables
    a = pd.read_csv(HERE / "research" / "lin_round62" / "results.csv", encoding="utf-8-sig").query("on == 127")
    b = pd.read_csv(HERE / "research" / "lin_round63" / "results.csv", encoding="utf-8-sig").query("who == 'E2' and way == 'now'")
    cols = ["who", "way", "n", "segment", "cagr", "mdd", "entries"]
    acc = {(v.who, v.way, int(v.n), v.segment): (v.cagr, v.mdd, v.entries) for v in pd.concat([res[cols], a.assign(who=a.who.replace("electronics", "Q"), way="now")[cols], b[cols]]).itertuples()}
    minus = lambda who, way, base, p, k, some=own: [acc[who, way, n, p][k] - acc[who, base, n, p][k] for n in some]
    y, by_year = r("years").set_index(["who", "year"]), {}
    for who in WHO:
        old = pd.read_pickle(LOCAL / "lin_round63" / "quarters_E2.pkl")["now"] if who == "E2" else pd.read_pickle(LOCAL / "lin_round62" / f"quarters_{'others' if who == 'others' else 'electronics'}.pkl").xs(127, axis=1, level=1)
        for way in ("now", "no_loose", "no_loose_random"):
            t, total = old if way == "now" else grown[who][way], {}
            for k in t.index:
                total[int(k[:4])] = total.get(int(k[:4]), 0.) + 100 * float(np.mean(t.loc[k].to_numpy()))
            by_year[who, way] = total
            check(f"{who} {way} 每年成長最大差異", 0., max(abs(float(y.loc[(who, k), way]) - v) for k, v in total.items()))
    g, m, fl, tc = (r(n).set_index(k) for n, k in (("gates", ["who", "gate"]), ("against", ["way", "base", "who", "segment"]), ("by_floor", ["way", "base", "who", "segment", "floor"]), ("touched", ["who", "account", "floor"])))
    check("六項標準表列數", len(g), 12)
    check("差距表列數", len(m), 36)
    check("門檻表列數", len(fl), 108)
    check("剔除表列數", len(tc), 24)
    for way, base in (("no_loose", "now"), ("no_loose_random", "now"), ("no_loose", "no_loose_random")):
        for who in WHO:
            for p in SPANS:
                for floor in (None, *FLOORS):
                    some = [n for n, v in own.items() if floor in (None, v["floor"])]
                    row = m.loc[(way, base, who, p)] if floor is None else fl.loc[(way, base, who, p, floor)]
                    for k, col in enumerate(("cagr", "mdd", "entries")):
                        check(f"差距 {way}-{base} {who} {p} {floor or '全部'} {col}", float(row[col]), middle(minus(who, way, base, p, k, some)))
                    check(f"差距 {way}-{base} {who} {p} {floor or '全部'} 變好的組", float(row.better), share(minus(who, way, base, p, 0, some), lambda v: v > 1e-10))
    one = res[res.way == "no_loose"].drop_duplicates(["who", "n", "account"])
    for (who, key, floor), row in tc.iterrows():
        v = one[(one.who == who) & (one.account == key) & one.n.map(lambda n: floor in (0, own[int(n)]["floor"]))]
        check(f"剔除比例 {who} {key} {floor}", float(row.left), float((100 * v["out"] / v.wanted).mean()))
    signs = np.array(list(itertools.product((1, -1), repeat=15)), np.int8)
    for who in ("Q", "E2"):
        change = np.array([by_year[who, "no_loose"][k] - by_year[who, "now"][k] for k in sorted(by_year[who, "now"])])
        low = lambda w, base, spans, k=0: min(middle(minus(w, "no_loose", base, p, k)) for p in spans)
        for gate, v, ok in (("大多數數字都賺更多", share(minus(who, "no_loose", "now", FULL, 0), lambda q: q > 1e-10), lambda q: q >= 75), ("三個時期都沒有少賺", low(who, "now", PERIODS), lambda q: q >= -1e-10), ("回檔沒有變深", low(who, "now", PERIODS, 1), lambda q: q >= -1 - 1e-10),
                            ("不是碰巧", 100 * float(np.mean(signs @ change >= change.sum() - 1e-10)), lambda q: q < 5), ("換一群股票也有用", low("others", "now", ("2012-16", FULL)), lambda q: q > 1e-10), ("贏過隨便挑", low(who, "no_loose_random", ("2012-16", FULL)), lambda q: q > 1e-10)):
            check(f"{who} {gate} 數值", float(g.loc[(who, gate), "value"]), float(v))
            check(f"{who} {gate} 判定", str(bool(g.loc[(who, gate), "passed"])), str(bool(ok(v))))
    s = r("same_as_before")
    check("和前輪存檔核對的列數", len(s), 6)
    check("和前輪存檔的最大差異", 0., float(s.gap.max()))
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    return out


if __name__ == "__main__":
    a = run(int(sys.argv[1]) if len(sys.argv) > 1 else 2)
    print(a[~a.same].to_string(), f"\n{int(a.same.sum())} of {len(a)} the same")
