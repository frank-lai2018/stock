"""Round 68. Do breakout stocks that institutions hold rise more, and does leaving out the ones they hardly hold help?
Definitions, questions and gates were fixed first in research/lin_round68/design.md before any return of this round was computed.
Settings and weekdays are those of round 62, the engine is that of round 67; the database is only read by research_lin_round68_fetch.py, and nothing official changes."""
import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

import research_lin_round63 as r63
import research_lin_round66 as r66
import research_lin_round67 as r67

r64, r62, r61, r57, r52, b43 = r67.r64, r67.r62, r67.r61, r67.r57, r67.r52, r67.r61.b43
FULL, LABEL, SPANS, ALL, NOW, WHO = r62.FULL, r62.LABEL, r62.SPANS, r62.ALL, r62.NOW, r61.WHO
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round68"
CACHE = r57.CACHE.parent / "lin_round68"
GROUPS = r66.GROUPS                                                        # electronics, others
SEED, FAKES, FEW, YEAR, STALE = 68, 1000, 3, 240, 10                       # days in the year of buying by trusts; oldest holding that still counts, in trading days
AFTER, FLOORS, CAP = (5, 20, 40, 60), (3, 5, 10), 10
CLAIMS = dict(foreign="外資持股每多 10 個百分點", trust="投信持股每多 1 個百分點")
WAYS = dict(now="現行規則", no_loose="不買法人沒什麼持有的", no_loose_random="隨便少買一樣多檔")
KEEP = ("foreign", "trust", "held", "cap")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- who holds what ----------

def public_trust(stock):
    """Net buying of trusts in a delisted company, from the files of round 43."""
    path = next((r57.CACHE.parent / "lin_round43" / "finmind").glob(f"TaiwanStockInstitutionalInvestorsBuySell_{stock}_*.json"), None)
    d = pd.DataFrame(json.loads(path.read_text(encoding="utf-8")) if path else [])
    if d.empty:
        return pd.DataFrame(columns=["stock_id", "trade_date", "net"])
    d = d[d.name == "Investment_Trust"].drop_duplicates("date")
    return pd.DataFrame(dict(stock_id=stock, trade_date=pd.to_datetime(d.date), net=(d.buy - d.sell).astype(float)))


def sources():
    """Foreign ratio in percent, issued shares and net buying of trusts: days by companies; the database first, public files for the companies it does not have."""
    held, trust, rows = pd.read_pickle(CACHE / "held.pkl"), pd.read_pickle(CACHE / "trust.pkl"), []
    known = set(held.stock_id)
    for f in sorted((CACHE / "holdings").glob("*.json")):
        if f.stem not in known:
            rows += [(f.stem, day, ratio, issued) for day, _, ratio, issued in json.loads(f.read_text(encoding="utf-8"))]
    more = pd.DataFrame(rows, columns=["stock_id", "trade_date", "ratio", "issued"])
    held = pd.concat([held, more.assign(trade_date=pd.to_datetime(more.trade_date))], ignore_index=True)
    trust = pd.concat([trust, *(public_trust(s) for s in sorted(set(more.stock_id)))], ignore_index=True)
    wide = lambda d, c: d.drop_duplicates(["trade_date", "stock_id"]).pivot(index="trade_date", columns="stock_id", values=c).sort_index()
    return wide(held, "ratio"), wide(held, "issued").where(lambda x: x > 0), wide(trust, "net")


def before(f, days):
    """The figure of the trading day before, or the last one that is not too old."""
    return f.reindex(f.index.union(days)).ffill(limit=STALE).shift(1).reindex(days)


def year_of_trusts(net, issued):
    """Net buying of trusts over a year in percent of all shares, once a whole year is known."""
    days = net.index
    known = pd.DataFrame(days.to_numpy()[:, None] >= net.notna().idxmax().to_numpy()[None, :], days, net.columns)
    shares = issued.reindex(issued.index.union(days)).ffill(limit=STALE).reindex(index=days, columns=net.columns)
    return 100 * net.fillna(0).where(known).rolling(YEAR).sum() / shares


def together(foreign, trust):
    """Foreign holdings plus what trusts have bought in a year; what is not known of the trusts, or less than nothing, counts as nothing."""
    return foreign + np.where(np.isfinite(trust), np.maximum(trust, 0), 0)


def candidates(who, key, a):
    """Every stock on every evening that breaks out with growing revenue while TAIEX is above its season line."""
    z, m = r61.market("others" if who == "others" else "Q", key, NOW, "daily"), r66.raw_market(who, key)
    assert list(m.ids) == list(z.ids) and (m.days == z.days).all()
    amount = m.b.amt.rolling(20).mean().to_numpy(float)[z.t]
    on = z.above[z.t][:, None] & z.breakout & z.revenue & (amount > 0)
    k, j = np.nonzero(on)
    d = dict(k=k, j=j, day=z.days[z.t[k]], quarter=z.days[z.t[k]].to_period("Q").astype(str), size=np.log(amount[k, j]))
    d |= {c: a[c][z.t][k, j] for c in KEEP}
    d |= {f"after_{h}": r52.afterwards(z, h)[k, j] for h in AFTER}
    return pd.DataFrame(d)


def prepare():
    ratio, issued, net = sources()
    trust, rows = year_of_trusts(net, issued), []
    for who in GROUPS:
        for key in LABEL:
            m = r66.raw_market(who, key)
            ids = [str(s) for s in m.ids]
            at = lambda f: before(f, m.days).reindex(columns=ids).to_numpy(float)
            a = dict(foreign=at(ratio), trust=at(trust))
            price = pd.DataFrame(r66.unadjusted_price(m)).ffill(limit=STALE).shift(1).to_numpy()
            a |= dict(held=together(a["foreign"], a["trust"]), cap=np.log(at(issued) * price))
            np.savez_compressed(CACHE / f"held_{who}_{key}.npz", ids=np.array(ids), **a)
            d = candidates(who, key, a)
            d.to_pickle(CACHE / f"cells_{who}_{key}.pkl")
            rows.append(dict(who=who, account=key, cells=len(d), no_foreign=100 * d.foreign.isna().mean(), no_trust=100 * d.trust.isna().mean(), **{f"foreign_{p}": np.nanpercentile(d.foreign, p) for p in (25, 50, 75)},
                             **{f"trust_{p}": np.nanpercentile(d.trust, p) for p in (25, 50, 75, 90)}, **{f"under_{v}": 100 * (d.held < v).sum() / d.held.notna().sum() for v in FLOORS}))
    save(pd.DataFrame(rows), "coverage")
    return (read("coverage"),)


# ---------- first part: stock by stock ----------

def feature(g, name):
    """The number behind a claim, in the unit of its sentence."""
    return g.foreign.to_numpy(float) / 10 if name == "foreign" else np.clip(g.trust.to_numpy(float), -CAP, CAP)


def controls(g, kind):
    s = g["size"].to_numpy(float) - g["size"].mean()
    x = dict(plain=[], amount=[s, s * s], cap=[s, s * s, g.cap.to_numpy(float) - g.cap.mean()])[kind]
    return np.column_stack(x) if x else None


def quarter(g, name, hold, kind="amount", fakes=0, rng=None):
    """Slope of what followed on the holding within evenings of one quarter; with rng also for holdings shuffled among the stocks of the quarter."""
    y = g[f"after_{hold}"]
    ok = y.notna() & np.isfinite(feature(g, name)) & (np.isfinite(g.cap) if kind == "cap" else True)
    g = g[ok]
    if len(g) < 2 * FEW:
        return None
    evening, x, y = pd.factorize(g.k)[0], feature(g, name), g[f"after_{hold}"].to_numpy(float)
    c = controls(g, kind)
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
    return [(c, 40, "amount") for c in CLAIMS] + [(c, h, "amount") for c in CLAIMS for h in AFTER if h != 40] + [(c, 40, k) for c in CLAIMS for k in ("plain", "cap")]


def studied(case):
    who, (name, hold, kind) = case
    d = pd.concat([pd.read_pickle(CACHE / f"cells_{who}_{k}.pkl") for k in LABEL], ignore_index=True)
    main, rows, luck = (hold, kind) == (40, "amount"), [], []
    for q, g in d.groupby("quarter"):
        rng = np.random.default_rng([SEED, 1, list(GROUPS).index(who), list(CLAIMS).index(name), int(q[:4]), int(q[-1])])
        r = quarter(g, name, hold, kind, FAKES if main else 0, rng)
        if r:
            luck.append(r.pop("luck"))
            rows.append(dict(who=who, claim=name, hold=hold, control=kind, quarter=q) | r)
    return pd.DataFrame(rows), np.stack(luck) if main else None


def summed(q):
    rows = []
    for (who, claim, hold, control), g in q.groupby(["who", "claim", "hold", "control"], sort=False):
        for span, v in [("全部", g), *g.groupby(r52.span_of(g.quarter))]:
            mean, low, high = r63.spread(v.value)
            rows.append(dict(who=who, claim=claim, hold=hold, control=control, span=span, quarters=len(v), stocks=int(v.stocks.sum()), value=float(mean), low=float(low), high=float(high)))
    return pd.DataFrame(rows)


def stock_study(workers):
    cases = [(who, v) for v in views() for who in GROUPS]
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(studied, cases))
    q = pd.concat([d for d, _ in done], ignore_index=True)
    s = summed(q)
    save(q, "quarters")
    save(s, "comparisons")
    j = s[(s.hold == 40) & (s.control == "amount") & (s.span == "全部")].copy()
    j["side"] = [r63.side(a, b, 1) for a, b in zip(j.low, j.high)]
    save(j, "claims")
    side = j.set_index(["claim", "who"]).side
    save(pd.DataFrame([dict(claim=c, electronics=side[c, "electronics"], others=side[c, "others"], answer=r63.answer(side[c, "electronics"], side[c, "others"])) for c in CLAIMS]), "answers")
    good = {(v[0], who): r63.spread(luck)[1] > 0 for (who, v), (_, luck) in zip(cases, done) if luck is not None}
    save(pd.DataFrame([dict(claim=c, electronics=100 * good[c, "electronics"].mean(), others=100 * good[c, "others"].mean(), both=100 * (good[c, "electronics"] & good[c, "others"]).mean()) for c in CLAIMS]), "fake")
    save(his(), "his")
    return tuple(read(n) for n in ("claims", "answers", "fake", "comparisons", "his"))


def his():
    """What institutions held of the stocks he told his members to buy, against the breakout stocks of the same months."""
    d = pd.read_csv(OUT.parent / "lin_round49" / "slips.csv", dtype=str, encoding="utf-8-sig")
    d, got = d[d.act.isin(["buy", "add"])].drop_duplicates(["day", "stock"]), []
    for who in GROUPS:
        m = r57.load(who, FULL)
        with np.load(CACHE / f"held_{who}_{FULL}.npz") as f:
            a = {k: f[k] for k in ("foreign", "trust", "held")}
        ids = {str(s): j for j, s in enumerate(m.ids)}
        got += [dict(day=r.day, stock=r.stock, **{k: a[k][min(m.days.searchsorted(pd.Timestamp(r.day)), len(m.days) - 1), ids[r.stock]] for k in a}) for r in d.itertuples() if r.stock in ids]
    mine = pd.DataFrame(got).drop_duplicates(["day", "stock"])
    c = pd.read_pickle(CACHE / f"cells_electronics_{FULL}.pkl")
    c = c[c.day >= pd.Timestamp(mine.day.min())]
    f = lambda name, v: dict(group=name, count=len(v), foreign=v.foreign.median(), trust=v.trust.median(), held=v.held.median(), **{f"under_{x}": 100 * (v.held < x).mean() for x in FLOORS}, trust_over_1=100 * (v.trust >= 1).mean())
    return pd.DataFrame([f("his", mine), f("candidates", c)])


# ---------- second part: accounts ----------

def settings():
    z, rng = r62.settings(), np.random.default_rng([SEED, 2])
    return z.assign(floor=np.array(FLOORS)[rng.permutation(np.arange(len(z)) % len(FLOORS))])


def left_out(z, held, x):
    """Wanted stocks of which institutions hold less than the floor, and as many wanted stocks at random. What is not known is bought."""
    on = r61.wanted(z)
    with np.errstate(invalid="ignore"):
        loose = on & (held[z.t] < x["floor"])
    out, many = np.zeros(on.shape, bool), loose.sum(axis=1)
    for d in np.flatnonzero(many):
        u = np.random.default_rng([SEED, 3, int(x["n"]), z.days[z.t[d]].toordinal()]).random(on.shape[1])
        out[d, np.argsort(np.where(on[d], u, 2), kind="stable")[:many[d]]] = True
    return loose, out


def trial(case):
    who, key, rows = case
    with np.load(CACHE / f"held_{'others' if who == 'others' else 'electronics'}_{key}.npz") as f:
        ids, held = f["ids"], f["held"]
    out, grown, zs = [], {}, [r61.market(who, key, x, r61.DAYS[x["day"]]) for x in rows]
    lots = r67.shared_lots(zs)
    for x, z in zip(rows, zs):
        assert [str(s) for s in z.ids] == list(ids)
        masks = left_out(z, held, x)
        ms = [r57.narrowed(z, ~v) for v in masks]
        for way, m, equity, bought in zip(("no_loose", "no_loose_random"), ms, *r67.side_by_side(ms, x, lots)):
            out.append(r52.measure(m, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index().assign(who=who, way=way, n=x["n"], account=key, wanted=int(r61.wanted(z).sum()), out=int(masks[0].sum())))
            grown[way, x["n"]] = r52.quarters(m, equity)
    return pd.concat(out, ignore_index=True), who, key, pd.DataFrame(grown)


def work(case):
    return r67.check(case) if len(case) == 4 else trial(case)


def parts(step=10):
    rows = settings().to_dict("records")
    by_day = sorted(rows, key=lambda x: (x["day"], x["n"]))
    return [(who, k, rows[:10], None) for k in LABEL for who in WHO] + [(who, k, by_day[a:a + step]) for k in list(LABEL)[::-1] for who in WHO for a in range(0, len(rows), step)]


def everything(workers):
    save(settings()[["n", "day", "floor"]], "settings")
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
        pd.concat([pd.concat([r[3] for r in runs if r[1:3] == (who, k)], axis=1).sort_index(axis=1) for k in LABEL]).to_pickle(CACHE / f"quarters_{who}.pkl")


# ---------- are the rules any good? ----------

def all_accounts():
    cols = ["who", "way", "n", "segment", "cagr", "mdd", "entries"]
    return pd.concat([read("results")[cols], r64.stored_now()[cols]], ignore_index=True)


def yearly():
    out = []
    for who in WHO:
        g = pd.concat([pd.read_pickle(CACHE / f"quarters_{who}.pkl"), pd.concat({"now": r67.stored_growth(who)}, axis=1)], axis=1).T.groupby(level=0).mean().T
        g = 100 * g.groupby(g.index.str[:4]).sum()
        out.append(g[list(WAYS)].rename_axis("year").reset_index().assign(who=who))
    return pd.concat(out, ignore_index=True)


def gates(d, y):
    a, twin = r63.against(d, "no_loose"), r63.against(d, "no_loose", "no_loose_random")
    middle, over, rows = a.groupby(["who", "segment"])[["cagr", "mdd"]].median(), twin.groupby(["who", "segment"]).cagr.median(), []
    for who in ("Q", "E2"):
        x, g = a[(a.who == who) & (a.segment == FULL)].cagr, y[y.who == who]
        values = (("大多數數字都賺更多", 100 * float((x > r61.EPS).mean()), lambda v: v >= r61.SHARE), ("三個時期都沒有少賺", min(middle.cagr[who, s] for s in SPANS), lambda v: v >= -r61.EPS),
                  ("回檔沒有變深", min(middle.mdd[who, s] for s in SPANS), lambda v: v >= -r61.DEEPER - r61.EPS), ("不是碰巧", 100 * r61.flipped(g.no_loose - g.now), lambda v: v < 100 * r61.SURE),
                  ("換一群股票也有用", min(middle.cagr["others", s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS), ("贏過隨便挑", min(over[who, s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS))
        rows += [dict(who=who, gate=gate, value=v, passed=bool(ok(v))) for gate, v, ok in values]
    return pd.DataFrame(rows)


def middles(d, z=None):
    """Middle difference of the settings; with z once for every floor."""
    out = []
    for way, base in (("no_loose", "now"), ("no_loose_random", "now"), ("no_loose", "no_loose_random")):
        a, by = r63.against(d, way, base), ["who", "segment"]
        if z is not None:
            a, by = a.merge(z[["n", "floor"]], on="n"), [*by, "floor"]
        g = a.groupby(by, sort=False)
        out.append(g[["cagr", "mdd", "entries"]].median().assign(better=100 * g.cagr.apply(lambda v: (v > r61.EPS).mean())).reset_index().assign(way=way, base=base))
    return pd.concat(out, ignore_index=True)


def touched(z):
    x = read("results").query("way == 'no_loose'").drop_duplicates(["who", "n", "account"]).merge(z[["n", "floor"]], on="n")
    x = x.assign(left=100 * x["out"] / x.wanted)
    return pd.concat([x.groupby(["who", "account"], as_index=False)[["wanted", "left"]].mean().assign(floor=0), x.groupby(["who", "account", "floor"], as_index=False)[["wanted", "left"]].mean()], ignore_index=True)


def second():
    d, y, z = all_accounts(), yearly(), settings()
    for name, t in (("years", y), ("gates", gates(d, y)), ("against", middles(d)), ("by_floor", middles(d, z)), ("touched", touched(z))):
        save(t, name)
    return tuple(read(n) for n in ("gates", "against", "by_floor", "touched", "same_as_before"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["prepare", "stocks", "accounts", "summary"])
    p.add_argument("--workers", type=int, default=2)
    a = p.parse_args()
    for folder in (OUT, CACHE):
        folder.mkdir(parents=True, exist_ok=True)
    if a.stage == "accounts":
        everything(a.workers)
    else:
        for x in prepare() if a.stage == "prepare" else stock_study(a.workers) if a.stage == "stocks" else second():
            print(x.round(3).to_string(index=False), "\n")
