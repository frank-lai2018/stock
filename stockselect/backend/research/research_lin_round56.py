"""Round 56. A breakout above the high of how long ago? And do long bases really run further?
Questions, groups and gates were fixed first in research/lin_round56/design.md. Corrected data of round 53; no database writes, and the official strategy stays as it is."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_growth as g
import research_lin_round52 as r52
import research_lin_round53 as r53
from research_lin_round54 import dealt

b43, r47, FULL, PERIODS, LABEL, EPS = r53.b43, r53.r47, r53.FULL, r53.PERIODS, r53.LABEL, r53.EPS
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round56"
CACHE = b43.fetch.CACHE.parent / "lin_round56"
NOW, YEAR, LONG, AHEAD, WAIT = 12, 52, 12, 60, 26                       # weeks the rules look back, one year, a long base; sessions to see how far a stock runs; weeks to wait for a yearly high
AGES = ((1, 3), (4, 11), (12, 25), (26, 52))                            # weeks since the line was set
WAYS = dict(now="前 12 週", half="前 26 週", year="前 52 週", two="前 104 週", other="只買沒創一年新高的")
RULES = dict(Q="研究基準", E2="正式策略")
N, FEW, SETS, LISTS, STEP, DRAWS, SEED = 1000, 100, 200, 500, 25, 5000, 56
SHARE, BEATEN, MANY, DEEPER = 75, 95, 80, 1                             # percent of orderings, of random deletions, of lists; points of drawdown


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- stocks nobody has looked at: everything outside electronics ----------

def settled(b, first=5):
    """Prices without jumps that the daily limits rule out: whatever came before such a jump is moved to the price level after it.
    A new listing has no limits on its first five days. Returns the prices and the number of jumps per stock."""
    c = b.c.ffill()
    ret = (c / c.shift() - 1).where(b.c.notna())
    limit = np.where(b.index < pd.Timestamp("2015-06-01"), .07, .10)[:, None] + .015
    young = b.c.notna().cumsum() <= first
    young &= b.c.iloc[:first].isna().all()                                 # only those that were not there when the data began
    jump = (ret.abs() > limit) & ~young
    factor = (1 + ret.where(jump, 0)).iloc[::-1].cumprod().iloc[::-1].shift(-1, fill_value=1.)
    return pd.concat({f: b[f] * factor if f in "ohlc" else b[f] for f in b43.FIELDS}, axis=1), jump.sum()


@lru_cache(maxsize=2)
def others(key):
    """A market like that of round 43 for the companies that were never in an electronics category in this span: today's listed ones, prices as in the database."""
    m = b43.market(key, b43.STEPS[-1])
    raw = g.read_csv(g.DATA / "early" if LABEL[key] == "old" else g.DATA, "bars", ["trade_date"])
    raw.columns = ["day", "stock", *b43.FIELDS]
    raw = raw[~raw.stock.isin(m.ids)]
    b = raw.pivot(index="day", columns="stock").reindex(m.days).astype(float)
    b, jumps = settled(b)
    b.columns.names = [None, "stock"]
    ids = b.c.columns
    x = b43.fetch.archive()
    now, ago = (x.pivot(index="month", columns="stock", values=c).reindex(columns=ids) for c in ("revenue", "last_year"))
    months = pd.date_range(now.index[0], now.index[-1], freq="MS")
    y, y3 = (f.reindex(index=[g.sales_month(d) for d in m.days]).to_numpy() for f in b43.growth(*(f.reindex(months).where(lambda v: v > 0) for f in (now, ago))))
    shape = (len(m.days), len(ids))
    names = x.sort_values("month").groupby("stock").name.last().reindex(ids).fillna("").to_numpy(str)
    return SimpleNamespace(key=key, days=m.days, ids=ids, t0=m.t0, tw=m.tw, b=b, member=np.ones(shape, bool), y=y, y3=y3, high=np.zeros(shape, bool), silent=np.zeros(shape, bool), flow=np.full(shape, np.nan), names=names,
                           origin=np.full(len(ids), "ours"), last=np.full(len(ids), len(m.days) - 1), above=m.above, bear=m.bear, close=b.c.ffill().to_numpy(), arrays=g.market_arrays(b), jumps=jumps)


def electronics(key):
    return b43.market(key, b43.STEPS[-1])


# ---------- how long ago was it higher? ----------

def joined(old, new):
    """Daily prices with the older ones put in front, on the price level of the newer ones: the two overlap, and the first days they share set the level."""
    common = old.c.index.intersection(new.c.index)
    both = old.c.columns.intersection(new.c.columns)
    level = (new.c.loc[common, both] / old.c.loc[common, both]).apply(lambda x: x.dropna().iloc[:5].median())
    first = new.c.index[0]
    return pd.concat({f: pd.concat([(old[f].loc[old.index < first, both] * level).reindex(columns=new.c.columns), new[f]]) for f in "hlc"}, axis=1)


@lru_cache(maxsize=4)
def weekly(key, market):
    """Highest and lowest price of every week the exchange was open, from 2010 on. market: electronics or others."""
    x = joined(pd.read_pickle(CACHE / "early.pkl"), market("2012-16").b)
    if key != "2012-16":
        x = joined(x, market(key).b)
    open_ = x.index.to_series().resample("W-SUN").count() > 0
    return x.h.resample("W-SUN").max()[open_], x.l.resample("W-SUN").min()[open_]


def lengths(high, low, close, week, j, year=YEAR):
    """For breakouts in these weeks (row numbers) of these stocks (columns). cleared: how many weeks in a row before it never traded as high as this close; never: no week on record did;
    record: weeks on record; base: how many weeks ago the highest price of the cleared weeks was set, a year at most, which is the line it breaks; depth: how far below that line it traded since, in percent."""
    x, y, out = high.to_numpy(), low.to_numpy(), []
    for c, k, s in zip(close, week, j):
        before = x[:k, s]
        known = np.flatnonzero(np.isfinite(before))
        higher = known[before[known] >= c]
        record = k - known[0]
        cleared = k - 1 - higher[-1] if len(higher) else record
        span = before[k - min(cleared, year):]
        base = len(span) - np.flatnonzero(span == np.nanmax(span))[-1]
        out.append((cleared, not len(higher), record, base, 100 * (np.nanmin(y[k - base:k, s]) / np.nanmax(span) - 1)))
    return pd.DataFrame(out, columns=["cleared", "never", "record", "base", "depth"])


def label(m, t, w, lows):
    """What this round asks about every breakout; year: above everything of the last 52 weeks, or of the weeks since it was listed."""
    week = w.index.get_indexer(m.days[t.i] + pd.Timedelta(days=3))
    assert (week >= 0).all()
    x = lengths(w, lows, m.b.c.to_numpy()[t.i, t.j], week, w.columns.get_indexer(t.stock))
    assert (x.cleared >= NOW).all()
    return t.assign(**x, year=(x.cleared >= YEAR) | x.never)


# ---------- stock by stock ----------

MARKETS = dict(electronics=electronics, others=others)


def ran(m, t, ahead=AHEAD):
    """How far a stock ran: the highest close of the first 60 sessions against the opening price paid, in percent. Unknown if the data end before."""
    out = np.full(len(t), np.nan)
    for n, (i, j) in enumerate(zip(t.entry, t.j)):
        if i + ahead <= len(m.days):
            out[n] = 100 * (np.nanmax(m.close[i:i + ahead, j]) / (m.arrays[0][i, j] * r52.BUY) - 1)
    return out


def breakouts(case):
    """Every breakout both rule sets can buy, its trade under their selling rules, and how far it ran."""
    key, kind = case
    m = MARKETS[kind](key)
    t, _ = b43.close_out(m, *b43.candidates(m))
    t = label(m, t, *weekly(key, MARKETS[kind]))
    t = t.assign(ran=ran(m, t), ret=100 * t.ret, long=t.base >= LONG, flat=(t.base >= LONG) & (t.depth >= -30), market=kind, account=key)
    return t[["market", "account", "day", "stock", "name", "origin", "q", "tier", "core", "ret", "ran", "exit", "cleared", "never", "record", "base", "depth", "year", "long", "flat"]]


def evenings(t, mark, value):
    """Average of the marked breakouts minus that of the others, for every evening that has both."""
    x = t[t[value].notna()]
    a, b = (x[x[mark] == k].groupby("day")[value].agg(["mean", "size"]) for k in (True, False))
    d = a.join(b, how="inner", lsuffix="_a", rsuffix="_b").reset_index()
    return pd.DataFrame(dict(day=d.day, gap=d.mean_a - d.mean_b, marked=d.size_a, rest=d.size_b, quarter=d.day.dt.to_period("Q").astype(str)))


def interval(d, draws=DRAWS):
    """Mean over the evenings; 95% range when whole quarters are drawn again."""
    if not len(d):
        return np.nan, np.nan, np.nan
    x = d.groupby("quarter").gap.agg(["sum", "size"]).to_numpy(float)
    pick = np.random.default_rng([SEED, 1]).integers(0, len(x), (draws, len(x)))
    y = x[pick].sum(axis=1)
    return (d.gap.mean(), *np.quantile(y[:, 0] / y[:, 1], [.025, .975]))


QUESTIONS = (("year", "ret"), ("long", "ran"), ("long", "ret"), ("year", "ran"), ("flat", "ran"), ("flat", "ret"))      # the first three decide


def compare(t):
    rows = []
    for kind, x in t.groupby("market", sort=False):
        for mark, value in QUESTIONS:
            for name, a, z in [("全部", "2012", "2027"), *((s, a, z) for s, _, a, z in b43.pf.SEGMENTS)]:
                d = evenings(x[x.day.between(a, z, inclusive="left")], mark, value)
                mean, low, high = interval(d)
                rows.append(dict(market=kind, mark=mark, value=value, period=name, evenings=len(d), quarters=d.quarter.nunique(), marked=d.marked.sum(), rest=d.rest.sum(), gap=mean, low=low, high=high))
    return pd.DataFrame(rows)


def by_age(t):
    """Averages of the four ages of the line, and of the long bases by how deep they went."""
    rows = []
    for kind, x in t.groupby("market", sort=False):
        parts = [(f"{a}–{z} 週", x.base.between(a, z)) for a, z in AGES] + [("久盤，最深 30% 以內", x.flat), ("久盤，跌得更深", x.long & ~x.flat), ("一年新高", x.year), ("沒創一年新高", ~x.year), ("全部", x.base > 0)]
        for name, on in parts:
            d = x[on]
            rows.append(dict(market=kind, group=name, breakouts=len(d), ret=d.ret.mean(), middle=d.ret.median(), win=100 * (d.ret > 0).mean(), ran=d.ran.mean(), ran_middle=d.ran.median(), surge=100 * (d.ran >= 50).sum() / d.ran.notna().sum()))
    return pd.DataFrame(rows)


# ---------- accounts ----------

@lru_cache(maxsize=2)
def load(key):
    """The breakouts as the accounts of round 47 buy them, with the labels of this round. Only inside the corrected world of round 53."""
    m, e = r47.load(key), electronics(key)
    t, m.paths_now = m.sold["now"]
    assert (np.asarray(e.ids)[t.j] == t.stock).all()
    m.now, m.ids = label(e, t, *weekly(key, electronics)), np.asarray(e.ids)
    return m


def allowed(t, rule):
    return (t.core if rule == "E2" else t.q >= 2).to_numpy()


def kept(t, way):
    """The breakouts that also pass a longer look back."""
    if way in ("now", "other"):
        return np.ones(len(t), bool) if way == "now" else ~t.year.to_numpy()
    return (t.never | (t.cleared >= dict(half=26, year=YEAR, two=104)[way])).to_numpy()


def book(m, idx, rule, n):
    """n accounts that buy only these breakouts, in the order of their rule set."""
    t = m.now.iloc[idx].reset_index(drop=True)
    first = (t.seeded if rule == "E2" else t.tier).to_numpy()
    return b43.book(t, [m.paths_now[k] for k in idx], 2 * first + m.turn[:n, idx], m.t0, len(m.days), b43.SLOTS, np.ones(len(idx), bool))[:2]


def main_accounts(case):
    """One rule set with one look back, 1,000 orderings: every account and every year."""
    key, rule, way = case
    m = load(key)
    idx = np.flatnonzero(allowed(m.now, rule) & kept(m.now, way))
    eq, filled = book(m, idx, rule, N)
    entry = m.now.entry.to_numpy()[idx]
    rows = r47.figures(m, eq).reset_index().assign(rule=rule, way=way)
    for seg, a, z in b43.spans_of(key):
        lo, hi = m.days.searchsorted(pd.to_datetime([a, z]))
        rows.loc[rows.segment == seg, "entries"] = filled[:, (entry >= lo) & (entry < hi)].sum(axis=1)
    year, out = m.days.year.to_numpy(), []
    for y in range(year[m.t0], year[-1] + 1):
        on = np.flatnonzero((year == y) & (np.arange(len(year)) >= m.t0))
        out.append(pd.DataFrame(dict(rule=rule, way=way, year=y, seed=np.arange(N), gain=100 * (eq[:, on[-1]] / eq[:, on[0] - 1] - 1))))
    print(*case, flush=True)
    return rows, pd.concat(out)


def deleted(case):
    """As many breakouts dropped on every evening as the yearly high drops, but random ones; set -1 is the real rule."""
    key, rule, first, count = case
    m = load(key)
    idx = np.flatnonzero(allowed(m.now, rule))
    real, evening, out = m.now.year.to_numpy()[idx], m.now.i.to_numpy()[idx], []
    for n in range(first, first + count):
        keep = real if n < 0 else dealt(evening, real, np.random.default_rng([SEED, 2, list(RULES).index(rule), list(LABEL).index(key), n]))
        out.append(r47.figures(m, book(m, idx[keep], rule, FEW)[0]).groupby("segment").median().reset_index().assign(rule=rule, set=n))
    print(*case, flush=True)
    return pd.concat(out)


def listed(m, rule, n):
    """The breakouts one list may buy. E2: the random lists of round 47. Q: a random half of all companies."""
    if rule == "E2":
        return r47.signals_of(m, "random", n)
    turn = np.random.default_rng([SEED, 3, list(LABEL).index(m.key), n]).permutation(len(m.ids))
    return np.flatnonzero(allowed(m.now, rule) & np.isin(m.now.j, turn[:len(turn) // 2]))


def lists(case):
    """Other lists: only yearly highs against all breakouts, ordering by ordering."""
    key, rule, first, count = case
    m, out = load(key), []
    for n in range(first, first + count):
        idx = listed(m, rule, n)
        a, b = (r47.figures(m, book(m, x, rule, FEW)[0]) for x in (idx, idx[m.now.year.to_numpy()[idx]]))
        x = pd.DataFrame(dict(now=a.cagr, year=b.cagr, more=b.cagr - a.cagr, now_mdd=a.mdd, year_mdd=b.mdd, deeper=b.mdd - a.mdd))
        out.append(x.groupby("segment").median().reset_index().assign(rule=rule, n=n, breakouts=len(idx)))
    print(*case, flush=True)
    return pd.concat(out)


# ---------- looked at after the results ----------

def moved(case):
    """Which purchases a rule set loses and gains with the yearly high, over 1,000 orderings. effect: percent of one account, ten slots, nothing compounded."""
    key, rule = case
    m = load(key)
    ok, year, taken = allowed(m.now, rule), m.now.year.to_numpy(), {}
    for way in ("now", "year"):
        idx = np.flatnonzero(ok & kept(m.now, way))
        taken[way] = np.zeros(len(m.now))
        taken[way][idx] = book(m, idx, rule, N)[1].mean(axis=0)
    t = m.now[["day", "stock", "name", "ret", "cleared", "base"]].assign(rule=rule, account=key, year=year, ret=100 * m.now.ret, before=taken["now"], after=taken["year"])
    return t[ok].assign(effect=lambda d: (d.after - d.before) * d.ret / b43.SLOTS)


def sturdy(t):
    """The first question once more: without the biggest winners, with big gains cut off, year by year, and against labels that mean nothing."""
    rows, fake = [], read("noise")
    for kind, x in t.groupby("market", sort=False):
        ways = {f"漲幅最多算 {k}%": x.assign(ret=x.ret.clip(upper=k)) for k in (100, 50, 30)}
        for k in (5, 10, 20):
            ways[f"拿掉大贏家 {k} 檔"] = x[~x.stock.isin(x.groupby("stock").ret.max().sort_values().tail(k).index)]
        ways |= {f"不算 {y} 年": x[x.day.dt.year != y] for y in sorted(set(x.day.dt.year))}
        for name, y in dict(原本=x, **ways).items():
            d = evenings(y, "year", "ret")
            mean, low, high = interval(d)
            rows.append(dict(market=kind, what=name, evenings=len(d), gap=mean, low=low, high=high, better=100 * (d.gap > 0).mean()))
        real, f = rows[-len(ways) - 1]["gap"], fake[(fake.market == kind) & (fake.set >= 0)]
        rows.append(dict(market=kind, what="隨機標籤", evenings=len(f), gap=f.gap.mean(), low=f.gap.quantile(.025), high=f.gap.quantile(.975), better=100 * (f.gap >= real).mean()))
    return pd.DataFrame(rows)


def lively(case):
    """How much every breakout moved a day in the sixty sessions before it, in percent."""
    key, kind = case
    m = MARKETS[kind](key)
    v = 100 * m.b.c.pct_change(fill_method=None).rolling(60, min_periods=40).std().to_numpy()
    return pd.DataFrame(dict(market=kind, account=key, day=np.repeat(m.days, len(m.ids)), stock=np.tile(np.asarray(m.ids), len(m.days)), move=v.ravel()))


def by_nature(t, v):
    """The second question once more, with every run measured against what the stock usually moves in that time."""
    x = t.merge(v, on=["market", "account", "day", "stock"], how="left", validate="one_to_one")
    x["own"] = x.ran / (x.move * np.sqrt(AHEAD))
    rows = []
    for kind, y in x.groupby("market", sort=False):
        for mark in ("long", "flat", "year"):
            d = evenings(y, mark, "own")
            mean, low, high = interval(d)
            rows.append(dict(market=kind, mark=mark, move=y.move[y[mark]].median(), move_rest=y.move[~y[mark]].median(), own=y.own[y[mark]].mean(), own_rest=y.own[~y[mark]].mean(), evenings=len(d), gap=mean, low=low, high=high))
    return pd.DataFrame(rows)


def waited(m, t, wait=WAIT):
    """After a breakout that was no yearly high: when does the same stock break out above a year's high, what does it cost by then, and what does that purchase earn?
    Only breakouts with half a year of data after them."""
    price = m.arrays[0][m.days.get_indexer(t.day) + 1, pd.Index(np.asarray(m.ids)).get_indexer(t.stock)]
    t = t.assign(price=price).sort_values("day")
    first, then = t[~t.year & (t.day <= m.days[-1] - pd.Timedelta(weeks=wait))], t[t.year]
    x = pd.merge_asof(first, then[["day", "stock", "price", "ret"]].assign(next=then.day), on="day", by="stock", direction="forward", allow_exact_matches=False, tolerance=pd.Timedelta(weeks=wait), suffixes=("", "_next"))
    return x.assign(weeks=(x.next - x.day).dt.days / 7, dearer=100 * (x.price_next / x.price - 1))


def waiting(case):
    key, kind, t = case
    return waited(MARKETS[kind](key), t[(t.market == kind) & (t.account == key)])


def by_waiting(x):
    """What waiting for the yearly high saves and costs."""
    rows = []
    for kind, y in x.groupby("market", sort=False):
        for name, on in (("全部", y.q > -9), ("研究基準能買的", y.q >= 2), ("正式策略能買的", y.core.astype(bool))):
            d = y[on]
            made = d.next.notna()
            rows.append(dict(market=kind, group=name, breakouts=len(d), made=100 * made.mean(), weeks=d.weeks.median(), dearer=d.dearer.mean(), dearer_middle=d.dearer.median(), never=d.ret[~made].mean(), now=d.ret[made].mean(), later=d.ret_next.mean(),
                             sum_now=d.ret.sum() / len(d), sum_later=d.ret_next.sum() / len(d)))
    return pd.DataFrame(rows)


def afterwards(workers):
    t = read("breakouts", parse_dates=["day"], dtype=dict(stock=str))
    cases = [(k, kind) for k in LABEL for kind in MARKETS]
    with ProcessPoolExecutor(min(workers, 4), initializer=r53.enter, initargs=(r53.SKIP,)) as pool:
        x = pd.concat(pool.map(moved, [(k, rule) for k in reversed(LABEL) for rule in RULES]))
        v = pd.concat([d.merge(t[["market", "account", "day", "stock"]]) for d in pool.map(lively, cases)])
        w = pd.concat(pool.map(waiting, [(*c, t) for c in cases]))
    save(x[(x.before - x.after).abs() > EPS].sort_values(["rule", "account", "effect"]), "changes")
    save(w[["market", "account", "day", "stock", "name", "q", "core", "ret", "next", "weeks", "dearer", "ret_next"]].sort_values(["market", "day", "stock"]), "waited")
    out = dict(sturdy=sturdy(t), nature=by_nature(t, v), waiting=by_waiting(w))
    for name, d in out.items():
        save(d, name)
    return x, *out.values()


# ---------- does it give back what is known? ----------

def check(case):
    """Both rule sets as they are against the account program of round 52, account by account; a label that knows the future; random labels."""
    key, rule = case
    m = load(key)
    x = r52.load(key + "_filled")
    x = r52.official(x) if rule == "E2" else x
    theirs = r52.measure(x, *r52.accounts(x, r52.ALL, N)).set_index(["segment", "seed"])
    mine = main_accounts((key, rule, "now"))[0].set_index(["segment", "seed"]).loc[theirs.index]
    idx = np.flatnonzero(allowed(m.now, rule))
    t = m.now.iloc[idx]
    best = (t.ret >= t.groupby("i").ret.transform("median")).to_numpy()
    a, b = (r47.figures(m, book(m, k, rule, FEW)[0]).cagr.groupby("segment").median() for k in (idx, idx[best]))
    evening, real = t.i.to_numpy(), t.year.to_numpy()
    fake = dealt(evening, real, np.random.default_rng(1))
    same = (pd.Series(fake).groupby(evening).sum() == pd.Series(real).groupby(evening).sum()).all()
    return dict(account=key, rule=rule, accounts=len(mine), gap=float((mine[["cagr", "mdd", "entries"]] - theirs[["cagr", "mdd", "entries"]]).abs().to_numpy().max()), known=float((b - a).min()), evenly=bool(same), moved=int((fake != real).sum()))


def noise(t, sets=SETS):
    """Labels that mean nothing: how often does the 95% range leave zero out?"""
    rows = []
    for kind, x in t.groupby("market", sort=False):
        x = x.sort_values(["day", "stock"]).reset_index(drop=True)
        day = x.day.factorize()[0]
        for n in range(sets):
            y = x.assign(fake=dealt(day, x.year.to_numpy(), np.random.default_rng([SEED, 4, n])))
            mean, low, high = interval(evenings(y, "fake", "ret"), 1000)
            rows.append(dict(market=kind, set=n, gap=mean, low=low, high=high, out=low > 0 or high < 0))
        y = x.assign(fake=x.ret > x.groupby("day").ret.transform("median"))
        mean, low, high = interval(evenings(y, "fake", "ret"))
        rows.append(dict(market=kind, set=-1, gap=mean, low=low, high=high, out=low > 0))
    return pd.DataFrame(rows)


# ---------- answers ----------

def paired(rows):
    """Every look back against the present one, ordering by ordering."""
    out = []
    for rule, x in rows.groupby("rule", sort=False):
        now = x[x.way == "now"].set_index(["segment", "seed"])
        for (way, seg), d in x.groupby(["way", "segment"], sort=False):
            d = d.set_index(["segment", "seed"])
            a = d.cagr - now.cagr.loc[d.index]
            out.append(dict(rule=rule, way=way, segment=seg, cagr=d.cagr.median(), mdd=d.mdd.median(), entries=d.entries.median(), more=a.median(), better=100 * (a > EPS).mean(), mdd_gap=d.mdd.median() - now.mdd.loc[d.index].median()))
    return pd.DataFrame(out)


def signs(c, mark, value):
    """Where the 95% ranges of the two groups of stocks lie: 1 above zero, -1 below, 0 around it."""
    x = c[(c["mark"] == mark) & (c.value == value) & (c.period == "全部")].set_index("market")
    return [int(x.low[k] > 0) - int(x.high[k] < 0) for k in MARKETS]


def answers(c):
    """The labels of the first two questions."""
    first, run, pay = (signs(c, *q) for q in QUESTIONS[:3])
    one = "一年新高比較好" if min(first) == 1 else "反而比較差" if -1 in first and 1 not in first else "看不穩" if 1 in first else "看不出來"
    two = "說得對" if min(run) == 1 else "相反" if max(run) == -1 else "看不出來"
    three = "多賺" if min(pay) == 1 else "少賺" if max(pay) == -1 else "看不出來"
    return dict(year=one, runs=two, pays=three)


def gates(p, w, x):
    """The five conditions for both rule sets. p: accounts, w: random deletions, x: lists."""
    rows, eras = [], list(PERIODS)
    for rule in RULES:
        main = p[(p.rule == rule) & (p.way == "year")].set_index("segment")
        d = w[(w.rule == rule) & (w.segment == FULL)]
        beaten = 100 * float((d[d.set >= 0].cagr < d[d.set < 0].cagr.item() - EPS).mean())
        y = x[x.rule == rule]
        share, worst = 100 * float((y[y.segment == FULL].more > EPS).mean()), float(y.groupby("segment").more.median()[eras].min())
        for gate, value, second, ok in (("多數順序賺更多", main.better[FULL], main.more[FULL], main.better[FULL] >= SHARE),
                                        ("三個時期都沒有少賺", main.more[eras].min(), np.nan, main.more[eras].min() >= -EPS),
                                        ("回檔沒有變深", main.mdd_gap[eras].min(), np.nan, main.mdd_gap[eras].min() >= -DEEPER - EPS),
                                        ("不是碰巧", beaten, np.nan, beaten >= BEATEN),
                                        ("換名單也有用", share, worst, share >= MANY and worst >= -EPS)):
            rows.append(dict(rule=rule, gate=gate, value=value, second=second, passed=bool(ok)))
    return pd.DataFrame(rows)


def decision(label, v):
    """Per rule set: into the forward record, or never again."""
    return {rule: "建議放進前瞻紀錄" if label == "一年新高比較好" and v[v.rule == rule].passed.all() else "不改" for rule in RULES}


def summarize():
    t = read("breakouts", parse_dates=["day"], dtype=dict(stock=str))
    c = compare(t)
    save(c, "compared")
    save(by_age(t), "ages")
    p = paired(read("accounts_all"))
    save(p, "accounts")
    v = gates(p, read("deleted"), read("lists"))
    a = answers(c)
    d = decision(a["year"], v)
    save(v.assign(decision=v.rule.map(d)), "gates")
    save(pd.DataFrame([a]), "answers")
    return c, by_age(t), p, v, a, d


def everything(workers):
    OUT.mkdir(parents=True, exist_ok=True)
    keys = list(reversed(LABEL))
    with ProcessPoolExecutor(workers, initializer=r53.enter, initargs=(r53.SKIP,)) as pool:
        zero = [pool.submit(breakouts, (k, kind)) for k in LABEL for kind in MARKETS]
        first = [pool.submit(main_accounts, (k, rule, way)) for k in keys for rule in RULES for way in WAYS]
        second = [pool.submit(deleted, (k, rule, a, min(STEP, SETS - a))) for k in keys for rule in RULES for a in range(-1, SETS, STEP)]
        third = [pool.submit(lists, (k, rule, a, STEP)) for k in keys for rule in RULES for a in range(0, LISTS, STEP)]
        t = pd.concat([f.result() for f in zero], ignore_index=True).sort_values(["market", "day", "stock"])
        rows, years = (pd.concat(z, ignore_index=True) for z in zip(*(f.result() for f in first)))
        w, x = (pd.concat([f.result() for f in z], ignore_index=True) for z in (second, third))
    assert (w.groupby(["rule", "segment"]).set.nunique() == SETS + 1).all() and (x.groupby(["rule", "segment"]).n.nunique() == LISTS).all()
    save(t, "breakouts")
    save(rows, "accounts_all")
    save(years.groupby(["rule", "way", "year"]).gain.median().unstack("way").rename(columns=dict(year="one")).reset_index(), "years")      # one: the yearly high
    save(w, "deleted")
    save(x, "lists")
    save(noise(t), "noise")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["check", "all", "summary", "after"])
    p.add_argument("--workers", type=int, default=6)
    a = p.parse_args()
    if a.stage == "check":
        OUT.mkdir(parents=True, exist_ok=True)
        with ProcessPoolExecutor(min(a.workers, 4), initializer=r53.enter, initargs=(r53.SKIP,)) as pool:
            x = pd.DataFrame(pool.map(check, [(k, rule) for k in reversed(LABEL) for rule in RULES]))
        save(x, "same_as_round_52")
        print(x.to_string(index=False))
    elif a.stage == "all":
        everything(a.workers)
    elif a.stage == "after":
        x, *more = afterwards(a.workers)
        print(x.groupby(["rule", "account", "year"])[["before", "after", "effect"]].sum().round(1), *(y.round(3).to_string(index=False) for y in more), sep="\n")
    else:
        for x in summarize():
            print(x if isinstance(x, dict) else x.round(2).to_string(index=False), "\n")
