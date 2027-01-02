"""Round 69. Do breakout stocks with many or rising orders, seen as contract liabilities, rise more, and does buying only those with rising ones help?
Definitions, questions and gates were fixed first in research/lin_round69/design.md before any return of this round was computed.
Settings and weekdays are those of round 62, the engine is that of round 67; reports come from research_lin_round69_fetch.py; no database writes, and nothing official changes."""
import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

import research_lin_round58 as r58
import research_lin_round63 as r63
import research_lin_round66 as r66
import research_lin_round67 as r67
import research_lin_round68 as r68

r64, r62, r61, r57, r52, b43 = r67.r64, r67.r62, r67.r61, r67.r57, r67.r52, r67.r61.b43
FULL, ALL, NOW, WHO, GROUPS = r62.FULL, r62.ALL, r62.NOW, r61.WHO, r66.GROUPS
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round69"
CACHE = r57.CACHE.parent / "lin_round69"
SEED, FAKES, FEW, FRESH = 69, 1000, 3, 140                                 # days a report counts after its deadline
FIRST, SPANS, SINCE = pd.Period("2018Q1"), ("2017-23", "2024-26"), 2019    # first quarter with this item; periods and first year of the gates
LOWEST, HIGHEST, MORE, FLOORS, AFTER, CAP = .1, 50, 20, (0, 20, 50), (5, 20, 40, 60), 10
CLAIMS = dict(much="合約負債佔營收的比例每高一倍", more="合約負債比去年同季多兩成以上")
OTHERS = dict(more_0="合約負債沒有比去年同季少", more_50="合約負債比去年同季多五成以上", added="一年增加的合約負債每佔營收 1%")
WAYS = dict(now="現行規則", no_orders="只買合約負債有增加的", no_orders_random="隨便少買一樣多檔")
KEEP = ("level", "ratio", "added")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- contract liabilities ----------

def reports():
    """Current contract liabilities in NTD, quarters by companies, from 2018 on; empty where a report does not list them."""
    rows = []
    for f in sorted((CACHE / "balance").glob("*.json")):
        rows += [(f.stem, day, value) for day, item, value, _ in json.loads(f.read_text(encoding="utf-8"))["rows"] if item == "CurrentContractLiabilities"]
    d = pd.DataFrame(rows, columns=["stock", "day", "value"])
    d["quarter"] = pd.PeriodIndex(pd.to_datetime(d.day), freq="Q")
    d = d[(d.quarter >= FIRST) & (d.value >= 0)].drop_duplicates(["quarter", "stock"])
    return d.pivot(index="quarter", columns="stock", values="value").reindex(pd.period_range(FIRST, d.quarter.max(), freq="Q")).astype(float)


def year_of_revenue():
    """Revenue in NTD of every official month, companies in columns. Months on the innovation board count as well: they were public,
    and without them a company that moved to the main board had no twelve months for a year (found by the audit)."""
    f = pd.read_pickle(b43.fetch.CACHE / "archive.pkl").drop_duplicates(["month", "stock"], keep="last")
    r = 1000 * f.pivot(index="month", columns="stock", values="revenue")
    return r.reindex(pd.date_range(r.index[0], r.index[-1], freq="MS"))


def same_source(x):
    """The quarters the database has as well."""
    d = pd.read_pickle(CACHE / "database.pkl")
    d = d.assign(quarter=pd.PeriodIndex(pd.to_datetime(d.period_date), freq="Q"))
    d = d[(d.quarter >= FIRST) & d.stock_id.isin(x.columns)]
    mine = x.stack().reindex(pd.MultiIndex.from_arrays([d.quarter, d.stock_id])).to_numpy()
    both = np.isfinite(mine)
    return pd.DataFrame([dict(quarters=d.quarter.nunique(), companies=d.stock_id.nunique(), rows=len(d), absent=int((~both).sum()), different=int((np.abs(mine[both] - d.value.to_numpy(float)[both]) > .5).sum()))])


def compared(now, ago):
    """This quarter over the same quarter a year ago: nothing then and something now is more without limit, nothing at all is no more."""
    with np.errstate(invalid="ignore", divide="ignore"):
        r = now / ago
    r = np.where((ago == 0) & (now > 0), np.inf, np.where((ago == 0) & (now == 0), 0., r))
    return np.where(np.isfinite(now) & np.isfinite(ago), r, np.nan)


def evenings(x, revenue, days, ids):
    """What the newest report said on each of these days, and the revenue of twelve months known by then."""
    ends = pd.DatetimeIndex([r58.deadline(q) for q in x.index])
    at = np.searchsorted(ends.values, days.values, side="left") - 1
    fresh = (at >= 0) & ((days - ends[np.maximum(at, 0)]).days <= FRESH)
    of = lambda back: np.where((fresh & (at >= back))[:, None], x.reindex(columns=ids).to_numpy()[np.maximum(at - back, 0)], np.nan)
    now, ago = of(0), of(4)
    year = revenue.reindex(columns=ids).rolling(12).sum().reindex([b43.g.sales_month(d) for d in days]).to_numpy(float)
    year = np.where(year > 0, year, np.nan)
    return dict(level=100 * now / year, ratio=compared(now, ago), added=100 * (now - ago) / year)


def candidates(who, a):
    """Every stock on every evening that breaks out with growing revenue while TAIEX is above its season line, once there are reports."""
    z, m = r61.market("others" if who == "others" else "Q", FULL, NOW, "daily"), r66.raw_market(who, FULL)
    assert list(m.ids) == list(z.ids) and (m.days == z.days).all()
    amount, held = m.b.amt.rolling(20).mean().to_numpy(float)[z.t], np.load(r68.CACHE / f"held_{who}_{FULL}.npz")
    on = z.above[z.t][:, None] & z.breakout & z.revenue & (amount > 0) & (z.days[z.t] > r58.deadline(FIRST))[:, None]
    k, j = np.nonzero(on)
    d = dict(k=k, j=j, day=z.days[z.t[k]], quarter=z.days[z.t[k]].to_period("Q").astype(str), size=np.log(amount[k, j]), cap=held["cap"][z.t][k, j])
    d |= {c: a[c][z.t][k, j] for c in KEEP}
    d |= {f"after_{h}": r52.afterwards(z, h)[k, j] for h in AFTER}
    return pd.DataFrame(d)


def prepare():
    x, revenue, rows = reports(), year_of_revenue(), []
    save(same_source(x), "same_source")
    for who in GROUPS:
        m = r57.load(who, FULL)
        ids = [str(s) for s in m.ids]
        a = evenings(x, revenue, m.days, ids)
        np.savez_compressed(CACHE / f"orders_{who}.npz", ids=np.array(ids), **a)
        d = candidates(who, a)
        d.to_pickle(CACHE / f"cells_{who}.pkl")
        g = d[d.ratio.notna()]
        rows.append(dict(who=who, cells=len(d), no_level=100 * d.level.isna().mean(), later=int((d.day > r58.deadline(FIRST + 4)).sum()), no_ratio=100 * d.ratio[d.day > r58.deadline(FIRST + 4)].isna().mean(),
                         **{f"level_{p}": np.nanpercentile(d.level, p) for p in (25, 50, 75, 90)}, **{f"not_{v}": 100 * (g.ratio < 1 + v / 100).mean() for v in FLOORS}))
    save(pd.DataFrame(rows), "coverage")
    return read("same_source"), read("coverage")


# ---------- first part: stock by stock ----------

def feature(g, name):
    """The number behind a claim, in the unit of its sentence; unknown stays unknown."""
    if name == "much":
        return np.log2(np.clip(g.level.to_numpy(float), LOWEST, HIGHEST))
    if name == "added":
        return np.clip(g.added.to_numpy(float), -CAP, CAP)
    r, least = g.ratio.to_numpy(float), dict(more=MORE, more_0=0, more_50=50)[name]
    return np.where(np.isnan(r), np.nan, r >= 1 + least / 100)


def quarter(g, name, hold, kind="amount", fakes=0, rng=None):
    """Slope of what followed on the feature within evenings of one quarter; with rng also for features shuffled among the stocks of the quarter."""
    x = feature(g, name)
    ok = g[f"after_{hold}"].notna().to_numpy() & np.isfinite(x) & (np.isfinite(g.cap.to_numpy(float)) if kind == "cap" else True)
    g, x = g[ok], x[ok]
    if len(g) < 2 * FEW:
        return None
    evening, y, c = pd.factorize(g.k)[0], g[f"after_{hold}"].to_numpy(float), r68.controls(g, kind)
    c = None if c is None else r66.within_evening(c, evening)
    rest = (lambda v: v) if c is None else (lambda v, p=np.linalg.pinv(c): v - c @ (p @ v))
    a, b = rest(r66.within_evening(x, evening)), rest(r66.within_evening(y, evening))
    if a @ a <= 1e-9:
        return None
    luck = None
    if fakes:
        m = rest(r66.within_evening(x[np.argsort(rng.random((fakes, len(x))), axis=1)].T, evening))
        square = (m * m).sum(axis=0)
        luck = np.where(square > 1e-9, m.T @ b / np.where(square > 1e-9, square, 1), 0)
    return dict(stocks=len(g), evenings=int(evening.max()) + 1, value=float(a @ b / (a @ a)), luck=luck)


def views():
    """(claim, days held, what is taken out); the first two are the claims themselves."""
    return [(c, 40, "amount") for c in CLAIMS] + [(c, h, "amount") for c in CLAIMS for h in AFTER if h != 40] + [(c, 40, k) for c in CLAIMS for k in ("plain", "cap")] + [(c, 40, "amount") for c in OTHERS]


def studied(case):
    who, (name, hold, kind) = case
    d, main, rows, luck = pd.read_pickle(CACHE / f"cells_{who}.pkl"), name in CLAIMS and (hold, kind) == (40, "amount"), [], []
    for q, g in d.groupby("quarter"):
        rng = np.random.default_rng([SEED, 1, list(GROUPS).index(who), list(CLAIMS).index(name), int(q[:4]), int(q[-1])]) if main else None
        r = quarter(g, name, hold, kind, FAKES if main else 0, rng)
        if r:
            luck.append(r.pop("luck"))
            rows.append(dict(who=who, claim=name, hold=hold, control=kind, quarter=q) | r)
    return pd.DataFrame(rows), np.stack(luck) if main else None


def stock_study(workers):
    cases = [(who, v) for v in views() for who in GROUPS]
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(studied, cases))
    q = pd.concat([d for d, _ in done], ignore_index=True)
    s = r68.summed(q)
    j = s[s.claim.isin(CLAIMS) & (s.hold == 40) & (s.control == "amount") & (s.span == "全部")].copy()
    j["side"] = [r63.side(a, b, 1) for a, b in zip(j.low, j.high)]
    side = j.set_index(["claim", "who"]).side
    good = {(v[0], who): r63.spread(luck)[1] > 0 for (who, v), (_, luck) in zip(cases, done) if luck is not None}
    for name, t in (("quarters", q), ("comparisons", s), ("claims", j), ("his", his()),
                    ("answers", pd.DataFrame([dict(claim=c, electronics=side[c, "electronics"], others=side[c, "others"], answer=r63.answer(side[c, "electronics"], side[c, "others"])) for c in CLAIMS])),
                    ("fake", pd.DataFrame([dict(claim=c, electronics=100 * good[c, "electronics"].mean(), others=100 * good[c, "others"].mean(), both=100 * (good[c, "electronics"] & good[c, "others"]).mean()) for c in CLAIMS]))):
        save(t, name)
    return tuple(read(n) for n in ("claims", "answers", "fake", "comparisons", "his"))


def his():
    """Contract liabilities of the stocks he told his members to buy, against the breakout stocks of the same months."""
    d = pd.read_csv(OUT.parent / "lin_round49" / "slips.csv", dtype=str, encoding="utf-8-sig")
    d, got = d[d.act.isin(["buy", "add"])].drop_duplicates(["day", "stock"]), []
    for who in GROUPS:
        days = r57.load(who, FULL).days
        with np.load(CACHE / f"orders_{who}.npz") as f:
            a, ids = {k: f[k] for k in KEEP}, {str(s): j for j, s in enumerate(f["ids"])}
        got += [dict(day=r.day, stock=r.stock, **{k: a[k][min(days.searchsorted(pd.Timestamp(r.day)), len(days) - 1), ids[r.stock]] for k in KEEP}) for r in d.itertuples() if r.stock in ids]
    mine = pd.DataFrame(got).drop_duplicates(["day", "stock"])
    c = pd.read_pickle(CACHE / "cells_electronics.pkl")
    c = c[c.day >= pd.Timestamp(mine.day.min())]

    def f(name, v):
        known = v.ratio[v.ratio.notna()]
        return dict(group=name, count=len(v), listed=100 * v.level.notna().mean(), level=v.level.median(), known=len(known), **{f"more_{x}": 100 * (known >= 1 + x / 100).mean() for x in FLOORS})
    return pd.DataFrame([f("his", mine), f("candidates", c)])


def other_source():
    """The two claims again with the numbers of the database wherever it has them; a description only, added after the two sources turned out not to be the same."""
    x, revenue, rows = reports(), year_of_revenue(), []
    mine, d = x.copy(), pd.read_pickle(CACHE / "database.pkl")
    d = d.assign(quarter=pd.PeriodIndex(pd.to_datetime(d.period_date), freq="Q"))
    for r in d[(d.quarter >= FIRST) & d.stock_id.isin(x.columns)].itertuples():
        x.loc[r.quarter, r.stock_id] = r.value
    now, was = (compared(t.to_numpy()[4:], t.to_numpy()[:-4]) for t in (x, mine))
    for who in GROUPS:
        m, c = r57.load(who, FULL), pd.read_pickle(CACHE / f"cells_{who}.pkl")
        a, at = evenings(x, revenue, m.days, [str(s) for s in m.ids]), m.days.get_indexer(c.day)
        c = c.assign(**{k: a[k][at, c.j.to_numpy()] for k in KEEP})
        rows += [dict(who=who, claim=name, hold=40, control="amount", quarter=q) | {k: v for k, v in r.items() if k != "luck"} for name in CLAIMS for q, g in c.groupby("quarter") if (r := quarter(g, name, 40))]
    s = r68.summed(pd.DataFrame(rows))
    save(s[s.span == "全部"].assign(known=int(np.isfinite(was).sum()), changed=int(((now >= 1 + MORE / 100) != (was >= 1 + MORE / 100)).sum())), "other_source")
    return (read("other_source"),)


# ---------- second part: accounts ----------

def settings():
    z, rng = r62.settings(), np.random.default_rng([SEED, 2])
    return z.assign(least=np.array(FLOORS)[rng.permutation(np.arange(len(z)) % len(FLOORS))])


def left_out(z, ratio, x):
    """Wanted stocks whose listed contract liabilities have not grown enough, and as many wanted stocks at random. What is not known is bought."""
    on = r61.wanted(z)
    with np.errstate(invalid="ignore"):
        loose = on & (ratio[z.t] < 1 + x["least"] / 100)
    out, many = np.zeros(on.shape, bool), loose.sum(axis=1)
    for d in np.flatnonzero(many):
        u = np.random.default_rng([SEED, 3, int(x["n"]), z.days[z.t[d]].toordinal()]).random(on.shape[1])
        out[d, np.argsort(np.where(on[d], u, 2), kind="stable")[:many[d]]] = True
    return loose, out


def trial(case):
    who, rows = case
    with np.load(CACHE / f"orders_{'others' if who == 'others' else 'electronics'}.npz") as f:
        ids, ratio = f["ids"], f["ratio"]
    out, grown, zs = [], {}, [r61.market(who, FULL, x, r61.DAYS[x["day"]]) for x in rows]
    lots = r67.shared_lots(zs)
    for x, z in zip(rows, zs):
        assert [str(s) for s in z.ids] == list(ids)
        masks = left_out(z, ratio, x)
        ms = [r57.narrowed(z, ~v) for v in masks]
        for way, m, equity, bought in zip(("no_orders", "no_orders_random"), ms, *r67.side_by_side(ms, x, lots)):
            out.append(r52.measure(m, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index().assign(who=who, way=way, n=x["n"], wanted=int(r61.wanted(z).sum()), out=int(masks[0].sum())))
            grown[way, x["n"]] = r52.quarters(m, equity)
    return pd.concat(out, ignore_index=True), who, pd.DataFrame(grown)


def work(case):
    return r67.check(case) if len(case) == 4 else trial(case)


def parts(step=10):
    rows = settings().to_dict("records")
    by_day = sorted(rows, key=lambda x: (x["day"], x["n"]))
    return [(who, FULL, rows[:10], None) for who in WHO] + [(who, by_day[a:a + step]) for who in WHO for a in range(0, len(rows), step)]


def everything(workers):
    save(settings()[["n", "day", "least"]], "settings")
    done = []
    with ProcessPoolExecutor(workers) as pool:
        for r in pool.map(work, parts(), chunksize=1):
            done.append(r)
            if len(done) % 25 == 0:
                print(len(done), "of", len(parts()), flush=True)
    save(pd.DataFrame([r for r in done if isinstance(r, dict)]), "same_as_before")
    runs = [r for r in done if not isinstance(r, dict)]
    save(pd.concat([r[0] for r in runs], ignore_index=True), "results")
    for who in WHO:
        pd.concat([r[2] for r in runs if r[1] == who], axis=1).sort_index(axis=1).to_pickle(CACHE / f"quarters_{who}.pkl")


# ---------- are the rules any good? ----------

def all_accounts():
    cols = ["who", "way", "n", "segment", "cagr", "mdd", "entries"]
    old = r64.stored_now()[cols]
    return pd.concat([read("results")[cols], old[old.segment.isin((*SPANS, FULL))]], ignore_index=True)


def yearly():
    out = []
    for who in WHO:
        g = pd.concat([pd.read_pickle(CACHE / f"quarters_{who}.pkl"), pd.concat({"now": r67.stored_growth(who)}, axis=1)], axis=1, join="inner").T.groupby(level=0).mean().T
        g = 100 * g.groupby(g.index.str[:4]).sum()
        out.append(g[list(WAYS)].rename_axis("year").reset_index().assign(who=who))
    return pd.concat(out, ignore_index=True)


def gates(d, y):
    a, twin = r63.against(d, "no_orders"), r63.against(d, "no_orders", "no_orders_random")
    middle, over, rows = a.groupby(["who", "segment"])[["cagr", "mdd"]].median(), twin.groupby(["who", "segment"]).cagr.median(), []
    for who in ("Q", "E2"):
        x, g = a[(a.who == who) & (a.segment == FULL)].cagr, y[(y.who == who) & (y.year.astype(int) >= SINCE)]
        values = (("大多數數字都賺更多", 100 * float((x > r61.EPS).mean()), lambda v: v >= r61.SHARE), ("兩個時期都沒有少賺", min(middle.cagr[who, s] for s in SPANS), lambda v: v >= -r61.EPS),
                  ("回檔沒有變深", min(middle.mdd[who, s] for s in SPANS), lambda v: v >= -r61.DEEPER - r61.EPS), ("不是碰巧", 100 * r61.flipped(g.no_orders - g.now), lambda v: v < 100 * r61.SURE),
                  ("換一群股票也有用", min(middle.cagr["others", s] for s in SPANS), lambda v: v > r61.EPS), ("贏過隨便挑", min(over[who, s] for s in SPANS), lambda v: v > r61.EPS))
        rows += [dict(who=who, gate=gate, value=v, passed=bool(ok(v))) for gate, v, ok in values]
    return pd.DataFrame(rows)


def middles(d, z=None):
    """Middle difference of the settings; with z once for every threshold."""
    out = []
    for way, base in (("no_orders", "now"), ("no_orders_random", "now"), ("no_orders", "no_orders_random")):
        a, by = r63.against(d, way, base), ["who", "segment"]
        if z is not None:
            a, by = a.merge(z[["n", "least"]], on="n"), [*by, "least"]
        g = a.groupby(by, sort=False)
        out.append(g[["cagr", "mdd", "entries"]].median().assign(better=100 * g.cagr.apply(lambda v: (v > r61.EPS).mean())).reset_index().assign(way=way, base=base))
    return pd.concat(out, ignore_index=True)


def touched(z):
    x = read("results").query("way == 'no_orders'").drop_duplicates(["who", "n"]).merge(z[["n", "least"]], on="n")
    x = x.assign(left=100 * x["out"] / x.wanted)
    return pd.concat([x.groupby("who", as_index=False)[["wanted", "left"]].mean().assign(least=-1), x.groupby(["who", "least"], as_index=False)[["wanted", "left"]].mean()], ignore_index=True)


def second():
    d, y, z = all_accounts(), yearly(), settings()
    for name, t in (("years", y), ("gates", gates(d, y)), ("against", middles(d)), ("by_least", middles(d, z)), ("touched", touched(z))):
        save(t, name)
    return tuple(read(n) for n in ("gates", "against", "by_least", "touched", "same_as_before"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["prepare", "stocks", "source", "accounts", "summary"])
    p.add_argument("--workers", type=int, default=2)
    a = p.parse_args()
    for folder in (OUT, CACHE):
        folder.mkdir(parents=True, exist_ok=True)
    if a.stage == "accounts":
        everything(a.workers)
    else:
        for x in prepare() if a.stage == "prepare" else stock_study(a.workers) if a.stage == "stocks" else other_source() if a.stage == "source" else second():
            print(x.round(3).to_string(index=False), "\n")
