"""Round 43. Does the research baseline survive once missing companies, months and labels are put back?
Steps, rules and gates were fixed first in research/lin_round43/design.md. Research data only, no database writes."""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round21 as r21
import research_lin_round26 as r26
import research_lin_round27 as r27
import research_lin_round40 as b40
import research_lin_round43_fetch as fetch
from research_lin_ai import TECH_INDUSTRIES
from research_lin_round29_sim import book

r, FULL, PERIODS, LABEL = b40.r, b40.FULL, b40.PERIODS, b40.LABEL
g, pf, r11, r12, r19 = r.g, r.pf, r.prev.r11, r.r12, r.prev
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round43"
CACHE = fetch.CACHE
STEPS = ("original", "months", "companies", "labels", "revenue")      # each one adds to the one before
RULES = ("Q", "Wide30", "E2")
FIELDS = ("o", "h", "l", "c", "amt", "vol")
N, FEW, SETS, SEED, SLOTS, EPS = 1000, 200, 200, 43, 10, 1e-8
CHANGE = pd.Timestamp("2013-01-01")                                     # consolidated revenue is published from this month on


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


def read_cache(name):
    return pd.read_csv(CACHE / f"{name}.csv", dtype=str)


# ---------- public prices ----------

def corporate():
    """The project's own adjustment routine with the official corporate actions, delisted companies included."""
    if str(pf.data.STARTER) not in sys.path:
        sys.path.insert(0, str(pf.data.STARTER))
    import build_adjusted_price as adj
    events, windows = adj.load_corp(str(pf.data.CSV_ROOT / adj.CORP_DIR))
    assert events and windows
    return adj, events, windows


def quotes(stock):
    """Raw daily bars from the public source; days without a trade are dropped, as the database does."""
    d = pd.DataFrame(fetch.finmind("TaiwanStockPrice", stock, fetch.FIRST, fetch.LAST))
    if d.empty:
        return d
    d = d.rename(columns=dict(max="high", min="low", Trading_Volume="volume", Trading_money="amount"))
    d = d[["date", "open", "high", "low", "close", "volume", "amount"]]
    return d[(d[["open", "high", "low", "close"]] > 0).all(axis=1)].drop_duplicates("date").sort_values("date").reset_index(drop=True)


@lru_cache(maxsize=1)
def reductions():
    """Capital reductions that are in no official table: stock -> [(day, reference price over last close)]. Evidence in reductions.csv."""
    d = read("reductions", dtype={"stock": str})
    return {s: list(zip(x.day, x.ratio)) for s, x in d[d.ratio > 0].groupby("stock")}


def adjusted(stock, days, tools, since=None, until=None, extra=()):
    """Bars of one stock on the calendar, adjusted the way the database is: columns o h l c amt vol.
    since, until: before its listing and after it left the exchange, the public source goes on with prices from the emerging market.
    extra: (day, ratio) of reductions the official table lacks."""
    adj, events, windows = tools
    q = quotes(stock)
    if len(q):
        q = q[(q.date >= str(since or "")) & (q.date < str(until or "9"))].reset_index(drop=True)
    if q.empty:
        return pd.DataFrame(np.nan, index=days, columns=list(FIELDS))
    q = adj.adjust(q, {}, {}, events.get(stock, []) + [(day, "capred", ratio) for day, ratio in extra], windows)
    q.index = pd.to_datetime(q.date)
    q = q[["adj_open", "adj_high", "adj_low", "adj_close", "amount", "volume"]].astype(float)
    q.columns = list(FIELDS)
    return q.reindex(days)


def rescaled(days, ids):
    """What the prices of each stock have to be multiplied with after a reduction that was never adjusted."""
    level = pd.DataFrame(1., index=days, columns=ids)
    for s, events in reductions().items():
        for day, ratio in events if s in level else ():
            level.loc[day:, s] /= ratio
    return level


def patch(mine, public, months=(), start=None):
    """Cells of whole missing months, and of everything before `start`, put on the price level of the next day the database has."""
    here = mine.index.strftime("%Y-%m").isin(list(months))
    if start is not None:
        here |= mine.index < start
    empty = mine.c.isna() & public.c.notna() & here
    level = (mine.c / public.c).bfill().ffill().fillna(1.)                       # 1: the database has no price at all in this span
    out = public.where(empty)
    out[["o", "h", "l", "c"]] = out[["o", "h", "l", "c"]].mul(level, axis=0)
    return out.dropna(subset=["c"])


def foreign(stock, days):
    """Net shares bought by foreign investors; the public source starts in May 2012."""
    d = pd.DataFrame(fetch.finmind("TaiwanStockInstitutionalInvestorsBuySell", stock, fetch.FIRST, fetch.LAST))
    if d.empty:
        return np.full(len(days), np.nan)
    d = d[d.name == "Foreign_Investor"].drop_duplicates("date")
    net = (d.buy - d.sell).astype(float)
    net.index = pd.to_datetime(d.date)
    return net.reindex(days).to_numpy()


# ---------- revenue and labels ----------

def tables(stocks, absent):
    """Monthly revenue as the rounds have used it, and the official pair (this month, same month last year) on one basis."""
    x = fetch.archive()
    now, ago = [1000 * x.pivot(index="month", columns="stock", values=c) for c in ("revenue", "last_year")]
    hist = r21.sales_history()
    months = pd.date_range(min(now.index[0], hist.index[0]), max(now.index[-1], hist.index[-1]), freq="MS")
    now, ago, hist = [f.reindex(index=months, columns=stocks) for f in (now, ago, hist)]
    gone = hist.columns.isin(absent)
    hist.loc[:, gone] = now.where(now > 0).loc[:, gone]
    both = (now > 0) & (ago > 0)
    return SimpleNamespace(hist=hist, now=now.where(both, hist), ago=ago.where(both, hist.shift(12)))


def growth(now, ago):
    """Year-on-year growth of one month and of three months, in percent."""
    return (now / ago - 1) * 100, (now.rolling(3).sum() / ago.rolling(3).sum() - 1) * 100


def two_year_high(level):
    top = level.shift().rolling(24).max()
    return (level > top) & top.notna()


def two_year_high_same_basis(now, ago):
    """As above, but revenue before 2013 is first put on the consolidated basis, using only what was published by then."""
    out = two_year_high(now)
    first = now.index.get_loc(CHANGE)
    for k in range(first, min(first + 24, len(now))):
        past = now.iloc[k - 24:k].copy()
        old = past.index < CHANGE
        if k < first + 12:
            new, was = ago.iloc[first:k + 1].to_numpy(), now.iloc[first - 12:k - 11].to_numpy()
            ok = np.isfinite(new) & np.isfinite(was)
            with np.errstate(invalid="ignore", divide="ignore"):
                past[old] = past[old] * (np.where(ok, new, 0).sum(axis=0) / np.where(ok, was, 0).sum(axis=0))
        else:
            past[old] = ago.iloc[k - 12:first + 12].to_numpy()
        top = past.max().where(past.notna().all())
        out.iloc[k] = (now.iloc[k] > top) & top.notna()
    return out


def labels(days, stocks):
    """Was the company in an electronics category in the official file that was out on that day?"""
    x = fetch.archive()
    t = x[x.tech].assign(yes=1).pivot(index="month", columns="stock", values="yes")
    return t.reindex(index=[g.sales_month(d) for d in days], columns=stocks).notna().to_numpy()


# ---------- everything on one calendar ----------

def assemble(key):
    """Union of all companies for one account span, with the origin of every column and every filled cell."""
    label = LABEL[key]
    b, z = pf.data.load(label)
    days = b.index
    ref = pd.read_pickle(r12.CACHE / f"{key}.pkl")
    assert ref["dates"].equals(days)
    plan = pd.read_csv(CACHE / "plan.csv", dtype=str)
    absent, late = [list(dict.fromkeys(plan[plan.why == k].stock)) for k in ("absent", "late")]
    folder = g.DATA / "early" if label == "old" else g.DATA
    x = fetch.archive()
    then = set(x[x.tech & (x.month >= fetch.FIRST)].stock)
    today = g.read_csv(g.DATA, "sector").set_index("stock_id").industry
    raw = g.read_csv(folder, "bars", ["trade_date"])
    raw = raw[raw.stock_id.isin(then - set(b.c.columns) - set(absent))]
    raw.columns = ["day", "stock", *FIELDS]
    empty = set(late) - set(b.c.columns) - set(raw.stock)                        # not a single price in this span
    other = raw.pivot(index="day", columns="stock").reindex(days)
    other = other.reindex(columns=pd.MultiIndex.from_product([FIELDS, sorted({*other.c.columns, *empty})])).astype(float)
    other_flow = chips_of(other, label)
    tools = corporate()
    listed = dict(read_cache("listed").itertuples(index=False, name=None))
    left = fetch.managed().dt.strftime("%Y-%m-%d")
    new = {s: adjusted(s, days, tools, listed.get(s), left.get(s), reductions().get(s, ())) for s in absent}
    new = {s: q for s, q in new.items() if q.c.notna().any()}
    ids = sorted({*b.c.columns, *other.c.columns, *new})
    data = {f: b[f].reindex(columns=ids).combine_first(other[f]).reindex(columns=ids) for f in FIELDS}
    flow = pd.DataFrame(z["f_net"], index=days, columns=b.c.columns).reindex(columns=ids)
    for s in other.c.columns:
        flow[s] = other_flow[s]
    for s, q in new.items():
        flow[s] = foreign(s, days)
        for f in FIELDS:
            data[f][s] = q[f]
    filled = pd.DataFrame(False, index=days, columns=ids)
    agree, gap = [], plan[plan.why == "gap"].groupby("stock").month.agg(set)
    for s in sorted({*gap.index, *late} & set(ids)):
        mine, months = pd.DataFrame({f: data[f][s] for f in FIELDS}), gap.get(s, set())
        begin = mine.c.first_valid_index()
        if begin is None and s not in late:
            continue
        begin = begin or days[-1] + pd.Timedelta(days=1)
        public = adjusted(s, days, tools, listed.get(s))
        agree.append(compare_source(key, s, mine[begin:], public[begin:], months))
        cells = patch(mine, public, months, begin if s in late else None)
        cells = cells[cells.index < left.get(s, "9999")]
        filled.loc[cells.index, s] = True
        for f in FIELDS:
            data[f].loc[cells.index, s] = cells[f]
    level = rescaled(days, ids)
    level[list(new)] = 1.                                                    # already in their adjusted prices
    ours = {*b.c.columns, *(s for s in empty if today.get(s) in TECH_INDUSTRIES)}
    origin = np.where(pd.Index(ids).isin(ours), "ours", np.where(pd.Index(ids).isin(list(new)), "absent", "other"))
    names = x.sort_values("month").groupby("stock").name.last()
    tw = pd.read_csv(r.prev.r17.r16.OUT / "twse.csv", parse_dates=["date"]).set_index("date").price.reindex(days).ffill()
    pd.to_pickle(dict(days=days, ids=pd.Index(ids), t0=int(ref["t0"]), tw=tw, origin=origin, data=data, flow=flow.to_numpy(float),
                      filled=filled.to_numpy(), level=level.to_numpy(), then=labels(days, ids), names=names.reindex(ids).fillna("").to_numpy(str)), CACHE / f"{key}.pkl")
    print(key, dict(zip(*np.unique(origin, return_counts=True))), "filled cells", int(filled.to_numpy().sum()), "rescaled", int((level != 1).any().sum()), flush=True)
    return pd.DataFrame(agree)


def chips_of(frame, label):
    """Foreign net buying of companies that are in the database under another label today."""
    folder = CACHE / "other"
    folder.mkdir(exist_ok=True)
    source, target = folder / f"{label}.pkl", folder / f"{label}_chips.npz"
    known = target.exists() and pd.read_pickle(source).columns.equals(frame.columns)
    frame.to_pickle(source)
    if not known:
        pf.data.prepare_chips(cache=folder, labels=(label,))
    with np.load(target) as f:
        net = f["f_net"]
    assert net.shape == frame.c.shape
    return pd.DataFrame(net, index=frame.index, columns=frame.c.columns)


def compare_source(key, stock, mine, public, months):
    """Same days, same prices? Days in the listed months are left out; they are what is being filled."""
    both = mine.c.notna() & public.c.notna()
    off = (mine.c / public.c)[both]
    level = off.median()
    late = ~mine.index.strftime("%Y-%m").isin(months)
    return dict(key=key, stock=stock, days=int(both.sum()), same=int((abs(off / level - 1) < .001).sum()),
                same_volume=int((abs(mine.vol[both] / public.vol[both].where(public.vol > 0) - 1) < .001).sum()),
                only_public=int((mine.c.isna() & public.c.notna() & late).sum()), only_mine=int((mine.c.notna() & public.c.isna()).sum()))


@lru_cache(maxsize=1)
def load(key):
    d = SimpleNamespace(**pd.read_pickle(CACHE / f"{key}.pkl"))
    d.sales = tables(d.ids, d.ids[d.origin == "absent"])
    return d


# ---------- one step: market, signals, trades ----------

def market(key, step):
    """The data one step sees. `member` says who may be bought on which day."""
    d, k = load(key), STEPS.index(step)
    cols = np.flatnonzero((d.origin == "ours") | ((k >= 2) & (d.origin == "absent")) | ((k >= 3) & (d.origin == "other")))
    ids = d.ids[cols]
    level = d.level[:, cols] if k else 1.
    b = pd.concat({f: d.data[f].iloc[:, cols] * (level if f in "ohlc" else 1.) for f in FIELDS}, axis=1)
    if k == 0:
        b = b.mask(np.tile(d.filled[:, cols], len(FIELDS)))
    b.columns.names = [None, "stock"]
    then = d.then[:, cols]
    member = then if k >= 3 else then | (d.origin[cols] == "ours")
    s = d.sales
    if k >= 4:
        y, y3 = growth(s.now, s.ago)
        high = two_year_high_same_basis(s.now, s.ago)
    else:
        y, y3 = growth(s.hist, s.hist.shift(12))
        high = two_year_high(s.hist)
    row = [g.sales_month(day) for day in d.days]
    y, y3, high = [f.reindex(index=row, columns=ids).to_numpy() for f in (y, y3, high)]
    m = SimpleNamespace(key=key, step=step, days=d.days, ids=ids, t0=d.t0, tw=d.tw, b=b, member=member, y=y, y3=y3, high=high.astype(bool),
                        flow=d.flow[:, cols], origin=d.origin[cols], names=d.names[cols])
    m.silent = then & (m.origin == "absent") & ~(np.isfinite(y) & np.isfinite(y3))      # listed, but its revenue cannot be found any more
    m.above, m.bear, m.gap = regime(b, d.tw, member)
    m.close = b.c.ffill().to_numpy()
    m.arrays = g.market_arrays(b)
    has = b.c.notna().to_numpy()
    m.last = np.where(has.any(axis=0), len(has) - 1 - has[::-1].argmax(axis=0), -1)
    return m


def regime(b, tw, member):
    """TAIEX above its season line; both TAIEX and the equal-weight index of the electronics on the list below theirs; and how far that index is from its line, in percent."""
    above = tw > tw.rolling(60, min_periods=40).mean()
    liquid = b.amt.rolling(20).mean() >= 20e6
    ret = b.c.pct_change(fill_method=None).where(liquid.shift(1, fill_value=False) & member)
    eq = (1 + ret.mean(axis=1).fillna(0)).cumprod()
    line = eq.rolling(60).mean()
    return above.to_numpy(), (~above & ~(eq > line)).to_numpy(), (100 * (eq / line - 1)).to_numpy()


def ai_list():
    universe, _, priority = r12.r10.r9.pools()
    return universe[r12.r10.r9.REF], priority[r12.r10.r9.REF]


def candidates(m, assume=False, tw=None):
    """Every buyable breakout with revenue growth, its quality score, its layer, and its trade under the official selling rules.
    assume: missing companies whose revenue cannot be found are taken to pass the revenue condition.
    tw: another index for the condition that the market is above its season line."""
    b = m.b
    x = r.signals(b, m.tw if tw is None else tw, m.t0)
    i, j = x.i.to_numpy(), x.j.to_numpy()
    o, h, low, enter, _ = m.arrays
    grown = ((m.y > 0) & (m.y3 >= 20))[i, j] | (assume & m.silent[i, j])
    x = x[grown & enter[i + 1, j] & m.member[i, j]].reset_index(drop=True)
    i, j = x.i.to_numpy(), x.j.to_numpy()
    ratio = (b.vol / b.vol.shift().rolling(20).mean()).to_numpy()
    x["q"] = r19.pre_quality(o, low, b.c.to_numpy(), b.vol.to_numpy(), ratio, m.tw.to_numpy(), x, r19.attack_bars(b, "all", x))["q_score"]
    with np.errstate(invalid="ignore"):
        bought = (m.flow[i[:, None] - np.arange(1, 4), j[:, None]] > 0).all(axis=1)
    x["tier"] = bought.astype(int) + (bought & m.high[i, j])
    core, seeds = ai_list()
    x["core"], x["seeded"] = x.stock.isin(core), x.stock.isin(seeds).astype(int)
    base = r12.as_base(x[["i", "j", "stock"]], m.days, dict(zip(m.ids, m.names)))
    t, paths = r11.build_paths(base, m.arrays, m.close, bear_exit=m.bear, horizon=None, gain=None, loss=.20, trail=.15)
    np.testing.assert_array_equal(t[["i", "j"]], x[["i", "j"]])
    return t.join(x[["q", "tier", "core", "seeded"]]).assign(origin=m.origin[j]), paths


def wider(m, t, paths):
    """After the first +30% net close the trailing stop widens from 15% to 20%."""
    out = list(paths)
    for k, path in enumerate(paths):
        offset = r26.trigger(path, "30")
        if offset is not None:
            out[k] = r27.trail_path(m.arrays, m.close, m.bear, t.entry.iat[k], t.j.iat[k], t.entry.iat[k] + offset - 1, .20)
    return out


def close_out(m, t, paths, worthless=False):
    """Trades still open when a missing company stopped trading are sold at its last close (or written off)."""
    t, paths = t.copy(), list(paths)
    t["exit"] = t.entry + np.array([len(p) for p in paths], int) - 1
    last = m.last[t.j]
    for k in np.flatnonzero((t.origin == "absent") & (t.exit > last) & (last < len(m.days) - 1)):
        paths[k] = paths[k][:last[k] - t.entry.iat[k] + 1].copy()
        if worthless:
            paths[k][-1] = 0
        t.loc[k, ["exit", "closed", "reason"]] = [last[k], True, "delisted"]
    t["ret"] = np.array([p[-1] - 1 for p in paths])
    t["hold_days"] = t.exit - t.entry + 1
    return t, paths


def trades(m, t, paths, rule, worthless=False):
    """The candidates of one rule, with their priority layer."""
    keep = (t.core if rule == "E2" else t.q >= 2).to_numpy()
    s = t[keep].reset_index(drop=True)
    legs = [paths[k] for k in np.flatnonzero(keep)]
    if rule == "Wide30":
        legs = wider(m, s, legs)
    s["layer"] = s.seeded if rule == "E2" else s.tier
    return close_out(m, s, legs, worthless)


def luck(t, n):
    """Buying order inside a layer: fixed by stock and signal day, so added companies never reshuffle the others."""
    return np.column_stack([np.random.default_rng([SEED, int(s), d.toordinal()]).random(n) for s, d in zip(t.stock, t.day)])


# ---------- accounts ----------

def spans_of(key):
    return [(s, a, z) for s, k, a, z in pf.SEGMENTS if k == key]


def measure(m, t, paths, ranks, slots=SLOTS, keep=None):
    """Yearly return and drawdown of every ordering, and what was bought from missing companies."""
    eq, filled, marked, _, _ = book(t, paths, ranks, m.t0, len(m.days), slots, np.ones(len(t), bool) if keep is None else keep)
    gone = (t.origin == "absent").to_numpy()
    out = []
    for name, a, z in spans_of(m.key):
        lo, hi = m.days.searchsorted(pd.to_datetime([a, z]))
        inside = filled & t.entry.between(lo, hi - 1).to_numpy()
        ret = 100 * t.ret.to_numpy()
        n, k = inside.sum(axis=1), (inside & gone).sum(axis=1)
        out.append(pd.DataFrame([pf.seg_metrics(y, m.days, a, z) for y in eq])[["cagr", "mdd"]].assign(
            segment=name, seed=np.arange(len(eq)), entries=n, average=inside @ ret / np.maximum(n, 1), absent=k,
            absent_average=np.where(k > 0, (inside & gone) @ ret / np.maximum(k, 1), np.nan),
            exposure=100 * (marked[:, lo:hi] / eq[:, lo:hi]).mean(axis=1)))
    return pd.concat(out, ignore_index=True), eq, filled


def work(case):
    """All accounts of one step: the three rules, plus the extra settings for the completed data."""
    key, step = case
    m = market(key, step)
    t, paths = candidates(m)
    rows, kept, curve = [], {}, {}
    for rule in RULES:
        s, legs = trades(m, t, paths, rule)
        ranks = 2 * s.layer.to_numpy() + luck(s, N)
        d, eq, filled = measure(m, s, legs, ranks)
        rows.append(d.assign(rule=rule, setting="main"))
        kept[rule] = s.assign(taken=filled.mean(axis=0))
        curve[rule] = np.median(eq, axis=0)
        if step == STEPS[-1] and rule != "E2":
            for slots in (5, 20):
                rows.append(measure(m, s, legs, ranks[:FEW], slots)[0].assign(rule=rule, setting=f"slots{slots}"))
            drops = pd.read_csv(r21.OUT / "excluded.csv", dtype={"stock": str}).stock
            rows.append(measure(m, s, legs, ranks[:FEW], keep=~s.stock.isin(drops).to_numpy())[0].assign(rule=rule, setting="exclude5"))
            rows.append(measure(m, *trades(m, t, paths, rule, True), ranks[:FEW])[0].assign(rule=rule, setting="worthless"))
    if step == STEPS[-1]:
        s, legs = trades(m, *candidates(m, True), "Q")
        rows.append(measure(m, s, legs, 2 * s.layer.to_numpy() + luck(s, FEW))[0].assign(rule="Q", setting="assumed"))
    pd.to_pickle(dict(rows=pd.concat(rows, ignore_index=True).assign(step=step, account=key), trades=kept, curve=curve, bear=m.bear, above=m.above, gap=m.gap,
                      members=m.member.sum(axis=1), days=m.days, t0=m.t0), CACHE / f"done_{key}_{step}.pkl")
    print(key, step, {rule: len(s) for rule, s in kept.items()}, flush=True)


def mirror(case):
    """Ban, for every missing company, one random company of the same time for as long as the missing one traded."""
    key, first, count = case
    m = market(key, "companies")
    t, paths = candidates(m)
    s, legs = trades(m, t, paths, "Q")
    has = m.b.c.notna().to_numpy()
    on = np.where(has.any(axis=0), has.argmax(axis=0), len(has))
    gone, ours = np.flatnonzero(m.origin == "absent"), np.flatnonzero(m.origin == "ours")
    i, j = s.i.to_numpy(), s.j.to_numpy()
    u = luck(s, FEW)
    out = []
    for n in range(first, first + count):
        keep = np.ones(len(s), bool)
        if n < 0:                                                      # the real thing: without the missing companies
            keep = (s.origin != "absent").to_numpy()
        else:
            rng, used = np.random.default_rng([SEED, n]), set()
            for a in gone:
                pool = [c for c in ours[(on[ours] <= on[a]) & (m.last[ours] >= m.last[a])] if c not in used]
                if not pool:
                    continue
                c = rng.choice(pool)
                used.add(c)
                keep &= ~((j == c) & (i >= on[a]) & (i <= m.last[a]))
        d, *_ = measure(m, s, legs, 2 * s.layer.to_numpy() + u, keep=keep)
        out.append(d.groupby("segment")[["cagr", "mdd"]].median().reset_index().assign(set=n, banned=int((~keep).sum())))
    return pd.concat(out)


def swapped(key):
    """Added after seeing the results: the completed data with the market-exit days of each step. How much hangs on a handful of days?"""
    m, out = market(key, STEPS[-1]), []
    own = m.bear
    for step in STEPS:
        m.bear = pd.read_pickle(CACHE / f"done_{key}_{step}.pkl")["bear"]
        s, legs = trades(m, *candidates(m), "Q")
        d, *_ = measure(m, s, legs, 2 * s.layer.to_numpy() + luck(s, FEW))
        d = d.groupby("segment")[["cagr", "mdd"]].median().reset_index()
        out.append(d.assign(exit_days_of=step, different_days=int((m.bear != own)[m.t0:].sum())))
    return pd.concat(out)


# ---------- does it reproduce the old baseline? ----------

def reproduce(key):
    """The original step has to give back the saved trades of Q, Wide30 and E2, and their first 200 orderings."""
    m = market(key, "original")
    z = pd.read_pickle(r12.r10.CACHE / f"{key}.pkl")["flags"]
    np.testing.assert_array_equal(m.above, z["core"])
    np.testing.assert_array_equal(m.bear, z["X_dual60"])
    t, paths = candidates(m)
    variants = pd.read_pickle(b40.b.s28.CACHE.parent / "lin_round27" / f"{key}_regular.pkl")
    out = []
    for rule in RULES:
        days, t0, old, legs, n = b40.candidates(key, "regular", "E2" if rule == "E2" else "Q")
        if rule == "Wide30":
            legs = r27.adapt(variants[3], variants[5], "Wide30")
        s, mine = trades(m, t, paths, rule)
        a, c = [q.sort_values(["i", "stock"]) for q in (s, old)]
        assert days.equals(m.days) and t0 == m.t0 and len(a) == len(c)
        for col in ("i", "stock", "entry"):
            np.testing.assert_array_equal(a[col], c[col])
        np.testing.assert_array_equal(a.layer, c.tier)
        gap = 0.
        for p, q in zip(a.index, c.index):
            assert len(mine[p]) == len(legs[q])
            gap = max(gap, float(np.abs(mine[p] - legs[q]).max()))
        assert gap < 1e-9
        s["r9_idx"] = pd.Series(c.r9_idx.to_numpy(), index=a.index)
        d, *_ = measure(m, s, mine, 2 * s.layer.to_numpy() + b40.draws(s, n, FEW))
        ref = saved(rule)
        q = d.merge(ref, on=["segment", "seed"], suffixes=("", "_old"))
        assert len(q) == len(d)
        worst = float(np.abs(q[["cagr", "mdd"]].to_numpy() - q[["cagr_old", "mdd_old"]].to_numpy()).max())
        assert worst < 1e-6, (rule, worst)
        out.append(dict(account=key, rule=rule, trades=len(s), path_gap=gap, accounts=len(q), account_gap=worst))
    return out


def saved(rule):
    if rule == "E2":
        d = pd.read_csv(OUT.parent / "lin_round36" / "seeds.csv", encoding="utf-8-sig")
        return d[d.variant == "E2"][["segment", "seed", "cagr", "mdd"]]
    d = pd.read_csv(OUT.parent / "lin_round32" / "seeds.csv", encoding="utf-8-sig")
    d = d[(d["mode"] == "regular") & (d.slots == 10) & (d.variant == dict(Q="Layer", Wide30="Wide30")[rule])]
    return d[["segment", "seed", "cagr", "mdd"]]


# ---------- summary ----------

def benchmark():
    """0050 with dividends over the same spans."""
    rows = []
    for key in LABEL:
        days = load_days(key)
        v = b40.b.r29.etf(days).adj_close.to_numpy()
        rows += [dict(segment=s, etf=q["cagr"], etf_mdd=q["mdd"]) for s, a, z in spans_of(key) for q in [pf.seg_metrics(v, days, a, z)]]
    return pd.DataFrame(rows).set_index("segment")


def load_days(key):
    return pd.read_pickle(CACHE / f"done_{key}_original.pkl")["days"]


def steps_table(d, etf):
    """Median of every rule and step, and the change against the original data with the same orderings."""
    main, rows = d[d.setting == "main"], []
    base = main[main.step == "original"].set_index(["rule", "segment", "seed"]).sort_index()
    for (rule, step, seg), x in main.groupby(["rule", "step", "segment"]):
        ref = base.loc[(rule, seg)]
        x = x.set_index("seed").loc[ref.index]
        diff = x.cagr - ref.cagr
        rows.append(dict(rule=rule, step=step, segment=seg, cagr=x.cagr.median(), low=x.cagr.quantile(.05), high=x.cagr.quantile(.95), mdd=x.mdd.median(),
                         change=x.cagr.median() - ref.cagr.median(), paired=diff.median(), higher=100 * (diff > EPS).mean(), mdd_change=x.mdd.median() - ref.mdd.median(),
                         entries=x.entries.median(), average=x.average.median(), absent=x.absent.median(), absent_average=x.absent_average.median(),
                         exposure=x.exposure.median(), etf=etf.etf[seg], etf_mdd=etf.etf_mdd[seg]))
    out = pd.DataFrame(rows)
    order = {k: n for n, k in enumerate(STEPS)}
    return out.sort_values(["rule", "segment", "step"], key=lambda c: c.map(order) if c.name == "step" else c).reset_index(drop=True)


def settings_table(d, etf):
    x = d[d.setting != "main"].groupby(["rule", "setting", "segment"])[["cagr", "mdd", "entries"]].median().reset_index()
    return x.join(etf, on="segment")


def grade(puff):
    """The wording fixed in the design. puff = original minus completed, points a year."""
    return "understated" if puff < -1 else "none" if puff < 1 else "mild" if puff <= 3 else "severe"


def verdict(s, luck_table):
    """How much was inflated, and whether the four statements that used to hold still do."""
    q = s.set_index(["rule", "step", "segment"])
    first, last = STEPS[0], STEPS[-1]
    def claims(step):
        beats = lambda seg: bool(q.cagr[("Q", step, seg)] > q.etf[("Q", step, seg)])
        return dict(beats_etf_2017_26=beats(FULL), beats_etf_2012_16=beats("2012-16"),
                    shallower=bool(q.mdd[("Q", step, FULL)] > q.etf_mdd[("Q", step, FULL)]),
                    wide30=all(q.cagr[("Wide30", step, seg)] > q.cagr[("Q", step, seg)] for seg in PERIODS))
    puff = q.cagr[("Q", first, FULL)] - q.cagr[("Q", last, FULL)]
    row = dict(original=q.cagr[("Q", first, FULL)], completed=q.cagr[("Q", last, FULL)], puff=puff, grade=grade(puff))
    row |= {f"{k}_before": v for k, v in claims(first).items()} | {f"{k}_after": v for k, v in claims(last).items()}
    x = luck_table.set_index("segment").loc[FULL]
    return pd.DataFrame([row | dict(without_absent=x.real, lucky_sets=x.beaten, bias_shown=bool(x.beaten > 97.5))])


def luck_table(m):
    """Where the account without the missing companies stands among accounts without as many random companies."""
    out = []
    for seg, x in m.groupby("segment"):
        real, sets = x[x.set < 0].cagr.iloc[0], x[x.set >= 0]
        out.append(dict(segment=seg, real=real, sets=len(sets), median=sets.cagr.median(), low=sets.cagr.quantile(.025), high=sets.cagr.quantile(.975),
                        beaten=100 * (sets.cagr < real - EPS).mean(), banned=sets.banned.median(), banned_real=x[x.set < 0].banned.iloc[0]))
    return pd.DataFrame(out)


def coverage():
    """Official electronics companies in the December file (November for 2026) and how many of them the research data had."""
    x = fetch.archive()
    x = x[x.tech]
    rows = []
    for key in LABEL:
        d = load(key)
        has = d.data["c"].notna()
        ours = has.mask(d.filled, False).loc[:, d.origin == "ours"]
        for year in np.unique(d.days[d.t0:].year):
            month = pd.Timestamp(year=int(year), month=11 if year == 2026 else 12, day=1)
            official = pd.Index(x[x.month == month].stock)
            on = (has.index >= month - pd.DateOffset(months=1)) & (has.index < month + pd.DateOffset(months=1))
            count = lambda f: int(f.loc[on, f.columns.intersection(official)].any().sum())
            rows.append(dict(year=year, official=len(official), before=count(ours), after=count(has)))
    return pd.DataFrame(rows).sort_values("year")


def touched():
    """Trades of the original data that saw an unadjusted reduction or a missing month: in the 60 sessions up to the signal, or while held."""
    out = []
    for key in LABEL:
        d = load(key)
        col = pd.Series(range(len(d.ids)), index=d.ids)
        jump = np.diff(d.level, axis=0, prepend=d.level[:1]) != 0
        for rule, t in pd.read_pickle(CACHE / f"done_{key}_{STEPS[0]}.pkl")["trades"].items():
            hit = lambda f, a, z: sum(bool(f[max(x, 0):y + 1, c].any()) for x, y, c in zip(a, z, col[t.stock]))
            out.append(dict(account=key, rule=rule, trades=len(t), signal_reduction=hit(jump, t.i - 59, t.i), held_reduction=hit(jump, t.i + 1, t.exit),
                            signal_gap=hit(d.filled, t.i - 59, t.i), held_gap=hit(d.filled, t.i + 1, t.exit)))
    return pd.DataFrame(out)


def flips():
    """Added after seeing the results: the days on which the market-exit flag changes from one step to the next, and the open trades this moves."""
    out = []
    for key in LABEL:
        z = {s: pd.read_pickle(CACHE / f"done_{key}_{s}.pkl") for s in STEPS}
        for a, b in zip(STEPS, STEPS[1:]):
            for k in np.flatnonzero(z[a]["bear"] != z[b]["bear"]):
                if k < z[b]["t0"]:
                    continue
                row = dict(account=key, step=b, day=z[b]["days"][k].date(), sell=bool(z[b]["bear"][k]), gap_before=z[a]["gap"][k], gap_after=z[b]["gap"][k])
                for rule in ("Q", "E2"):
                    p, q = [z[s]["trades"][rule].set_index(["stock", "i"])[["exit", "ret"]] for s in (a, b)]
                    t = p.join(q, how="inner", rsuffix="_new")
                    t = t[(t.exit != t.exit_new) & (t[["exit", "exit_new"]].min(axis=1) == k + 1)]
                    row |= {f"{rule}_moved": len(t), f"{rule}_before": 100 * t.ret.mean(), f"{rule}_after": 100 * t.ret_new.mean()}
                out.append(row)
    return pd.DataFrame(out)


def movers(rule="Q", top=8):
    """Added after seeing the results: the trades behind the change from one step to the next. Effect = return times the share of orderings that bought it."""
    out = []
    for key in LABEL:
        z = {s: pd.read_pickle(CACHE / f"done_{key}_{s}.pkl")["trades"][rule] for s in STEPS}
        for a, b in zip(STEPS, STEPS[1:]):
            p, q = [z[s].set_index(["stock", "day"])[["name", "ret", "taken"]] for s in (a, b)]
            t = p.join(q, how="outer", lsuffix="_before", rsuffix="_after")
            t["name"] = t.pop("name_after").fillna(t.pop("name_before"))
            t["effect"] = 100 * ((t.taken_after * t.ret_after).fillna(0) - (t.taken_before * t.ret_before).fillna(0))
            out.append(t.loc[t.effect.abs().sort_values(ascending=False, kind="stable").index[:top]].reset_index().assign(account=key, step=b))
    return pd.concat(out)


def repairs():
    """What was put back: companies and company-months. "listed" are the missing companies that are not delisted but new on the latest official list."""
    plan, x = read_cache("plan"), fetch.archive()
    d = plan.groupby("why").agg(companies=("stock", "nunique"), months=("month", "count"))
    new = set(plan[plan.why == "absent"].stock) & set(x[x.month == x.month.max()].stock)
    n = sum(len(v) for v in reductions().values())
    return pd.concat([d, pd.DataFrame(dict(companies=[len(new), len(reductions())], months=[0, n]), index=["listed", "reductions"])]).rename_axis("kind").reset_index()


def missing_trades(rule="Q"):
    """Trades in missing companies under the completed data: how often they were bought and how they ended."""
    out = []
    for key in LABEL:
        t = pd.read_pickle(CACHE / f"done_{key}_{STEPS[-1]}.pkl")["trades"][rule]
        out.append(t.assign(account=key))
    t = pd.concat(out)
    return t[t.origin != "ours"][["account", "origin", "stock", "name", "day", "entry", "exit", "hold_days", "reason", "ret", "layer", "taken"]]


def summarize():
    d = pd.concat([pd.read_pickle(CACHE / f"done_{k}_{s}.pkl")["rows"] for k in LABEL for s in STEPS], ignore_index=True)
    etf = benchmark()
    s = steps_table(d, etf)
    m = pd.concat([pd.read_pickle(p) for p in sorted(CACHE.glob("mirror_*.pkl"))], ignore_index=True)
    lucky = luck_table(m)
    save(s, "steps")
    save(settings_table(d, etf), "settings")
    save(lucky, "luck")
    save(verdict(s, lucky), "verdict")
    save(coverage(), "coverage")
    save(touched(), "touched")
    save(missing_trades(), "missing_trades")
    save(flips(), "flips")
    save(movers(), "movers")
    save(repairs(), "repairs")
    flags = []
    for key in LABEL:
        z = {q: pd.read_pickle(CACHE / f"done_{key}_{q}.pkl") for q in STEPS}
        on = slice(z["original"]["t0"], None)
        flags += [dict(account=key, step=q, sessions=len(v["days"][on]), exits=int(v["bear"][on].sum()), changed=int((v["bear"][on] != z["original"]["bear"][on]).sum()),
                       **{f"{rule}_candidates": len(t) for rule, t in v["trades"].items()}) for q, v in z.items()]
        curve = pd.DataFrame({q: v["curve"]["Q"] for q, v in z.items()}, index=z["original"]["days"]).iloc[z["original"]["t0"] - 1:]
        save(curve.rename_axis("day").reset_index(), f"curve_{key}")
    save(pd.DataFrame(flags), "market")
    return s


def mirror_job(case):
    out = mirror(case)
    out.to_pickle(CACHE / f"mirror_{case[0]}_{case[1]}.pkl")
    print("mirror", *case, flush=True)


def run(stage, workers):
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(workers) as pool:
        if stage in ("all", "assemble"):
            save(pd.concat(pool.map(assemble, LABEL)), "sources")
        if stage in ("all", "reproduce"):
            save(pd.DataFrame(sum(pool.map(reproduce, LABEL), [])), "reproduced")
        if stage in ("all", "accounts"):
            list(pool.map(work, [(k, s) for k in reversed(LABEL) for s in STEPS]))
        if stage in ("all", "mirror"):
            step = SETS // 4
            save(pd.concat(pool.map(swapped, LABEL)), "exit_days")
            list(pool.map(mirror_job, [(k, a, step + (a < 0)) for k in LABEL for a in (-1, *range(step, SETS, step))]))
    if stage in ("all", "summary"):
        s = summarize()
        print(s[(s.rule != "E2")][["rule", "segment", "step", "cagr", "mdd", "change", "etf", "entries", "absent"]].round(2).to_string(index=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", nargs="?", default="all", choices=["all", "assemble", "reproduce", "accounts", "mirror", "summary"])
    p.add_argument("--workers", type=int, default=6)
    a = p.parse_args()
    run(a.stage, a.workers)
