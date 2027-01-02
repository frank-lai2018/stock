"""Round 58. Are rising margins the real growth, and are they worth more than rising revenue?
Definitions, questions and gates were fixed first in research/lin_round58/design.md. Rules, accounts and labels are those of round 52 on the corrected data of round 53; no database writes, and nothing official changes."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from math import factorial
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round52 as r52
import research_lin_round56 as r56
import research_lin_round57 as r57

b43, FULL, LABEL, EPS, SPANS = r52.b43, r52.FULL, r57.LABEL, r52.EPS, r52.SPANS
SEVEN, ALL, HOLD, bits = r52.RULES, r52.ALL, r52.HOLD, r52.bits
RULES, MARGIN = (*SEVEN, "margin"), 128                                  # the eighth switch: only stocks whose margins rise
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round58"
CACHE = r57.CACHE.parent / "lin_round58"
GROUPS = ("electronics", "others", "survivors")                          # the first two decide; electronics that are still listed today only show what the unknown figures of the others may do
PARTS = ("revenue", "gross", "operating")
GROUP, ALONE = "t51sb13", "t51sb08"                                      # official tables before 2013: consolidated, and of the company alone
CHANGE = pd.Period("2013Q1")                                             # from here on there is one report, consolidated for whoever has subsidiaries
STRATEGIES, WAYS = dict(Q="研究基準", E2="正式策略"), dict(now="照舊", add="加上毛利率", swap="毛利率換掉營收")
N, MANY, FEW, SETS, LISTS, STEP, SEED = 300, 1000, 100, 200, 500, 25, 58
SHARE, BEATEN, LISTED, DEEPER = 75, 95, 80, 1                            # percent of orderings, of random deletions, of lists; points of drawdown
LEVEL, RANGE = r52.LEVEL, .05                                            # range of the labels of round 52; of the comparison with revenue
GOOD, NEW = ("站得住", "可能有用"), 28                                    # labels that count as useful; days after a deadline in which a report is new
SOME = (0, 5, 15, 44, 83, 112, 122, 127)                                 # combinations without the eighth rule that are run again


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- margins of every quarter ----------

def singles(x):
    """Every quarter by itself, from official tables that hold the year so far; unknown if the quarter before it is missing."""
    w = x.drop_duplicates(["stock", "year", "season"], keep="last").pivot(index=["stock", "year"], columns="season", values=list(PARTS)).reindex(columns=pd.MultiIndex.from_product([PARTS, range(1, 5)]))
    out = pd.concat({s: w.xs(s, axis=1, level=1) - (w.xs(s - 1, axis=1, level=1) if s > 1 else 0) for s in range(1, 5)}, names=["season"]).reset_index()
    return out.assign(quarter=pd.PeriodIndex.from_fields(year=out.year, quarter=out.season, freq="Q"))


def ratios(x):
    """Gross and operating margin in percent, quarters in rows and stocks in columns. Without revenue there is no margin."""
    x = x[x.revenue > 0]
    return tuple((100 * x[c] / x.revenue).groupby([x.quarter, x.stock]).last().unstack() for c in PARTS[1:])


def sources():
    """The same two tables from every source, all on the same quarters and stocks: official consolidated and alone (to 2012), the database (from 2013), and companies that left the exchange, before and since 2013.
    The consolidated ones come with a third table: who filed such a report at all."""
    o = pd.read_pickle(CACHE / "official.pkl")
    d = pd.read_pickle(CACHE / "database.pkl")
    g = pd.read_pickle(CACHE / "delisted.pkl").rename(columns=dict(Revenue="revenue", GrossProfit="gross", OperatingIncome="operating"))
    d, g = (x.assign(quarter=pd.PeriodIndex(pd.to_datetime(x.quarter), freq="Q")) for x in (d, g))
    filed = o[o.table == GROUP]
    filed = pd.crosstab(pd.PeriodIndex.from_fields(year=filed.year, quarter=filed.season, freq="Q"), filed.stock)
    out = dict(group=(*ratios(singles(o[o.table == GROUP])), filed), alone=ratios(singles(o[o.table == ALONE])), since=ratios(d[d.quarter >= CHANGE]), gone_before=ratios(g[g.quarter < CHANGE]), gone=ratios(g[g.quarter >= CHANGE]))
    quarters = pd.period_range("2010Q1", max(v[0].index[-1] for v in out.values()), freq="Q")
    stocks = pd.Index(sorted(set().union(*(v[0].columns for v in out.values()))), name="stock")
    return {k: tuple(x.reindex(index=quarters, columns=stocks) for x in v) for k, v in out.items()}


def change(s, back=4):
    """Points by which both margins of a quarter differ from those `back` quarters earlier, always on one basis: two consolidated reports, or two of the company alone.
    The first reports of 2013 are compared with the consolidated ones of 2012, or with the company alone if it published no consolidated report in all of 2012."""
    quarters = s["since"][0].index
    ago = {n: [x.shift(back) for x in v[:2]] for n, v in s.items()}
    pairs = [(s[n], ago[n]) for n in ("group", "alone", "gone_before", "since", "gone")] + [(s["since"], ago["group"])]
    never = np.broadcast_to(~(s["group"][2].loc["2012Q1":"2012Q4"] > 0).any().to_numpy(), s["group"][0].shape)
    pairs.append((s["since"], [x.where(never) for x in ago["alone"]]))
    gross, operating = (pd.DataFrame(np.nan, index=quarters, columns=s["since"][0].columns) for _ in range(2))
    for now, then in pairs:                                                # the first basis on which both margins of both quarters are known
        a, b = (now[k] - then[k] for k in (0, 1))
        new = a.notna() & b.notna() & gross.isna()
        gross, operating = gross.where(~new, a), operating.where(~new, b)
    return gross, operating


def deadline(q):
    """The last day on which the report of a quarter may appear. Until 2012 consolidated half-year reports had until 13 September."""
    y = q.year
    return pd.Timestamp({1: f"{y}-05-15", 2: f"{y}-08-14" if y >= 2013 else f"{y}-09-13", 3: f"{y}-11-14", 4: f"{y + 1}-03-31"}[q.quarter])


def newest(days, quarters):
    """Row of the newest quarter whose deadline lies before each of these evenings, and the days since then."""
    ends = pd.DatetimeIndex([deadline(q) for q in quarters])
    at = np.searchsorted(ends.values, pd.DatetimeIndex(days).values, side="left") - 1
    assert (at >= 0).all()
    return at, (pd.DatetimeIndex(days) - ends[at]).days.to_numpy()


def looks():
    """Every way to say that margins rise, quarters by stocks: 1, 0 or unknown. main decides, the others are only described."""
    s = sources()
    gross, operating = change(s)
    q, r = change(s, 1)
    known = gross.notna()
    main = ((gross > 0) & (operating > 0)).astype(float).where(known)
    level = s["group"][0].fillna(s["alone"][0]).fillna(s["gone_before"][0]).fillna(s["since"][0]).fillna(s["gone"][0])
    return dict(main=main, quarter=((q > 0) & (r > 0)).astype(float).where(q.notna()), twice=(main * main.shift()), gross=(gross > 0).astype(float).where(known), operating=(operating > 0).astype(float).where(known),
                point=((gross >= 1) & (operating >= 1)).astype(float).where(known), level=level)


def prepare():
    """The marks of every evening for all groups of companies."""
    tables = looks()
    pd.to_pickle(tables, CACHE / "tables.pkl")
    for who in ("electronics", "others"):
        for key in LABEL:
            m = r57.load(who, key)
            at, age = newest(m.days[m.t], tables["main"].index)
            x = {name: t.reindex(columns=m.ids).to_numpy(float)[at] for name, t in tables.items()}
            cut = np.array([np.quantile(v[p & np.isfinite(v)], 2 / 3) for v, p in zip(x["level"], m.pool)])
            x["level"] = np.where(np.isfinite(x["level"]), x["level"] > cut[:, None], np.nan)              # gross margin among the highest third of the pool
            np.savez_compressed(CACHE / f"marks_{who}_{key}.npz", age=age, **x)


@lru_cache(maxsize=4)
def marks(who, key):
    with np.load(CACHE / f"marks_{'others' if who == 'others' else 'electronics'}_{key}.npz") as f:
        return {k: f[k] for k in f.files}


def rising(who, key):
    return marks(who, key)["main"] == 1


# ---------- accounts ----------

def job(case):
    """One combination of the seven rules, always together with the eighth."""
    who, key, on, n = case
    m = r57.narrowed(r57.load(who, key), rising(who, key))
    equity, bought = r52.accounts(m, on, n)
    return dict(case=case, rows=r52.measure(m, equity, bought), quarters=r52.quarters(m, equity))


def market(rule, key):
    m = r57.load("electronics", key)
    return r52.official(m) if rule == "E2" else m


def changed(m, up, way):
    """What a rule set buys: as it is, only with rising margins as well, or with these in place of the revenue."""
    return (m, ALL) if way == "now" else (r57.narrowed(m, up), ALL if way == "add" else ALL ^ bits("revenue"))


def trial(case):
    """One rule set in one form, 1,000 orderings."""
    rule, key, way = case
    m, on = changed(market(rule, key), rising("electronics", key), way)
    return r52.measure(m, *r52.accounts(m, on, MANY)).assign(rule=rule, way=way)


def dealt(m, up, on, rng):
    """The same number of candidates on every evening as with rising margins, but random ones."""
    keep = np.zeros(m.pool.shape, bool)
    for k in range(len(m.t)):
        j = np.flatnonzero(r52.chosen(m, k, on))
        keep[k, j] = rng.permutation(up[k, j])
    return keep


def deleted(case):
    """Random deletions in place of the margins; set -1 is the real rule."""
    rule, key, way, first, count = case
    m, up, out = market(rule, key), rising("electronics", key), []
    on = ALL if way == "add" else ALL ^ bits("revenue")
    for n in range(first, first + count):
        keep = up if n < 0 else dealt(m, up, on, np.random.default_rng([SEED, 2, list(STRATEGIES).index(rule), list(LABEL).index(key), list(WAYS).index(way), n]))
        x = r57.narrowed(m, keep)
        out.append(r52.measure(x, *r52.accounts(x, on, FEW)).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index().assign(rule=rule, way=way, set=n))
    return pd.concat(out)


def listed(m, rule, n):
    """Companies of another list. Q: a random half of all. E2: random ones, until they bring as many breakouts with growing revenue as the AI list."""
    turn = np.random.default_rng([SEED, 3, list(STRATEGIES).index(rule), list(LABEL).index(m.key), n]).permutation(len(m.ids))
    if rule == "E2":
        signals = (m.breakout & m.revenue & m.above[m.t][:, None]).sum(axis=0)
        turn = turn[:np.searchsorted(np.cumsum(signals[turn]), signals[m.core].sum()) + 1]
    else:
        turn = turn[:len(turn) // 2]
    on = np.zeros(len(m.ids), bool)
    on[turn] = True
    return on


def on_list(m, rule, on):
    """The market of a rule set whose list of companies is another one."""
    return SimpleNamespace(**vars(m) | dict(pattern=m.pool & on, tier=np.broadcast_to(m.seeded.astype(int), m.pool.shape))) if rule == "E2" else r57.narrowed(m, np.broadcast_to(on, m.pool.shape))


def lists(case):
    """Other lists: both forms against the rule set as it is, ordering by ordering."""
    rule, key, first, count = case
    m, up, out = r57.load("electronics", key), rising("electronics", key), []
    for n in range(first, first + count):
        on = listed(m, rule, n)
        x, d = on_list(m, rule, on), {}
        for way in WAYS:
            y, rules = changed(x, up, way)
            d[way] = r52.measure(y, *r52.accounts(y, rules, FEW)).set_index(["segment", "seed"])
        for way in ("add", "swap"):
            z = pd.DataFrame(dict(now=d["now"].cagr, then=d[way].cagr, more=d[way].cagr - d["now"].cagr, deeper=d[way].mdd - d["now"].mdd))
            out.append(z.groupby("segment").median().reset_index().assign(rule=rule, way=way, n=n, companies=int(on.sum())))
    return pd.concat(out)


# ---------- stock by stock ----------

PICKS = (*r52.PICK, "margin")
MORE = ("gap", "both", "only_revenue", "only_margin", "neither")          # margins up against not up; the four kinds of growth against the whole pool


def evenings(m, x, hold=HOLD, above=True, seed=None):
    """One row per Thursday, TAIEX above its season line (or below), for the stocks of the pool whose margins are known: coefficients of the rules of choice and of the margins, and plain averages."""
    r, rows = r52.afterwards(m, hold), []
    rng = None if seed is None else np.random.default_rng([SEED, 4, seed])
    for k in np.flatnonzero((m.above[m.t] == above) & (m.t + 1 + hold < len(m.days))):
        j = np.flatnonzero(m.pool[k] & np.isfinite(x[k]))
        up = x[k, j] > 0
        if rng is not None:
            up = rng.permutation(up)
        y, sold = r[k, j], m.revenue[k, j]
        c = r52.coefficients(np.column_stack([m.breakout[k, j], sold, m.pattern[k, j], m.tier[k, j], up]).astype(float), y)
        mean = lambda on: y[on].mean() if on.any() else np.nan
        whole = mean(np.ones(len(j), bool))
        rows.append((m.days[m.t[k] + 1], len(j), *c, mean(up) - mean(~up), mean(up & sold) - whole, mean(~up & sold) - whole, mean(up & ~sold) - whole, mean(~up & ~sold) - whole, whole))
    return pd.DataFrame(rows, columns=["day", "stocks", *PICKS, *MORE, "market"])


VIEWS = dict(main={}, quarter=dict(look="quarter"), twice=dict(look="twice"), gross=dict(look="gross"), operating=dict(look="operating"), point=dict(look="point"), level=dict(look="level"),
             hold20=dict(hold=20), hold60=dict(hold=60), below=dict(above=False), new=dict(new=True), old=dict(new=False))


def looked(case):
    who, key, tag = case
    q = dict(VIEWS[tag])
    look, new = q.pop("look", "main"), q.pop("new", None)
    m, x = r57.load(who, key), marks(who, key)
    d = evenings(m, x[look], **q).assign(who=who, what=tag)
    if new is None:
        return d
    age = pd.Series(x["age"], index=m.days[m.t + 1]).loc[d.day].to_numpy()
    return d[(age <= NEW) == new]                                        # evenings in the four weeks after a deadline, or later ones


def fakes(case):
    """Random marks in place of the margins: the coefficient has to be about zero."""
    who, first, count = case
    out = []
    for n in range(first, first + count):
        d = pd.concat([evenings(r57.load(who, k), marks(who, k)["main"], seed=n)[["day", "stocks", "margin", "market"]] for k in LABEL])
        out.append(r52.lines(d, set=n, who=who).query("period == '全部'"))
    return pd.concat(out)


# ---------- eight rules ----------

def shares(v):
    """Average gain from switching a rule on, over all orders in which the rules can be added; the rows of v are the combinations."""
    v = np.asarray(v, float)
    n, every = int(np.log2(len(v))), np.arange(len(v))
    size = np.array([bin(s).count("1") for s in every])
    out = np.zeros((n, *v.shape[1:]))
    for k in range(n):
        s = every[(every >> k & 1) == 0]
        w = np.array([factorial(q) * factorial(n - 1 - q) / factorial(n) for q in size[s]])
        out[k] = np.tensordot(w, v[s | 1 << k] - v[s], axes=1)
    return out


def contexts(v):
    """Gain from switching each rule on in every setting of the others."""
    v = np.asarray(v, float)
    n, every = int(np.log2(len(v))), np.arange(len(v))
    return np.array([v[every[(every >> k & 1) == 0] | 1 << k] - v[every[(every >> k & 1) == 0]] for k in range(n)])


def verdict(table, single):
    """One line per rule, with the labels of round 52. table: quarters by the 256 combinations; single: ranges stock by stock."""
    full, q, where = len(table.columns) - 1, shares(table.to_numpy().T), r52.span_of(table.index)
    when = pd.PeriodIndex(table.index, freq="Q").to_timestamp()
    year = 4 * np.array([[x[where == p].mean() for p in SPANS] for x in q])
    ends = {p: (4 * table[full][where == p].mean(), 4 * table[0][where == p].mean()) for p in SPANS}
    whole = 4 * table[full].mean(), 4 * table[0].mean()
    better = 100 * (contexts(table.sum().to_numpy()) > 0).mean(axis=1)
    rows = []
    for k, r in enumerate(RULES):
        a = r52.r41.interval(q[k], when, LEVEL)
        low = single.low[r] if r in PICKS else np.nan
        rows.append(dict(key=r, verdict=r52.label(year[k], better[k], a["low"], low), gain=r52.points(4 * a["gap"], *whole), low=r52.points(4 * a["low"], *whole), high=r52.points(4 * a["high"], *whole), contexts=better[k],
                         **{f"gain_{p}": r52.points(year[k][n], *ends[p]) for n, p in enumerate(SPANS)}, **({} if r not in PICKS else dict(stock=single.value[r], stock_low=single.low[r], stock_high=single.high[r]))))
    return pd.DataFrame(rows)


def against(table):
    """What the margins bring a year minus what the revenue brings, in points, with the 95% range over the quarters."""
    full, q = len(table.columns) - 1, shares(table.to_numpy().T)
    d = q[RULES.index("margin")] - q[RULES.index("revenue")]
    a = r52.r41.interval(d, pd.PeriodIndex(table.index, freq="Q").to_timestamp(), RANGE)
    whole = 4 * table[full].mean(), 4 * table[0].mean()
    return dict(gap=r52.points(4 * a["gap"], *whole), low=r52.points(4 * a["low"], *whole), high=r52.points(4 * a["high"], *whole))


# ---------- answers ----------

def first_answer(electronics, others):
    """Is the rule useful? The labels of both groups of companies."""
    good = [x in GOOD for x in (electronics, others)]
    return "有用" if all(good) else "幫倒忙" if (electronics, others) == ("幫倒忙",) * 2 else "只在一群有用" if any(good) else "看不出來"


def second_answer(a, b):
    """Margins or revenue? a, b: rows of `against` for both groups."""
    for sign, word in ((1, "毛利率比較有用"), (-1, "月營收比較有用")):
        if all(sign * x["gap"] > 0 for x in (a, b)) and any(sign * x["low"] > 0 and sign * x["high"] > 0 for x in (a, b)):
            return word
    return "分不出高下"


def paired(rows):
    """Both forms against the rule set as it is, ordering by ordering."""
    out = []
    for rule, x in rows.groupby("rule", sort=False):
        now = x[x.way == "now"].set_index(["segment", "seed"])
        for (way, seg), d in x.groupby(["way", "segment"], sort=False):
            d = d.set_index(["segment", "seed"])
            a, b = d.cagr - now.cagr.loc[d.index], now.mdd.loc[d.index]
            out.append(dict(rule=rule, way=way, segment=seg, cagr=d.cagr.median(), mdd=d.mdd.median(), entries=d.entries.median(), more=a.median(), better=100 * (a > EPS).mean(), mdd_gap=d.mdd.median() - b.median()))
    return pd.DataFrame(out)


def gates(p, w, x, ways=("add", "swap")):
    """The five conditions for every rule set and form. p: accounts, w: random deletions, x: lists."""
    rows, eras = [], list(SPANS)
    for rule in STRATEGIES:
        for way in ways:
            main = p[(p.rule == rule) & (p.way == way)].set_index("segment")
            d = w[(w.rule == rule) & (w.way == way) & (w.segment == FULL)]
            beaten = 100 * float((d[d.set >= 0].cagr < d[d.set < 0].cagr.item() - EPS).mean())
            y = x[(x.rule == rule) & (x.way == way)]
            share, worst = 100 * float((y[y.segment == FULL].more > EPS).mean()), float(y.groupby("segment").more.median()[eras].min())
            for gate, value, second, ok in (("多數順序賺更多", main.better[FULL], main.more[FULL], main.better[FULL] >= SHARE),
                                            ("三個時期都沒有少賺", main.more[eras].min(), np.nan, main.more[eras].min() >= -EPS),
                                            ("回檔沒有變深", main.mdd_gap[eras].min(), np.nan, main.mdd_gap[eras].min() >= -DEEPER - EPS),
                                            ("不是碰巧", beaten, np.nan, beaten >= BEATEN),
                                            ("換名單也有用", share, worst, share >= LISTED and worst >= -EPS)):
                rows.append(dict(rule=rule, way=way, gate=gate, value=value, second=second, passed=bool(ok)))
    return pd.DataFrame(rows)


def decision(first, v):
    """Per rule set and form: into the forward record, or left alone."""
    return {(rule, way): "建議放進前瞻紀錄" if first == "有用" and d.passed.all() else "不改" for (rule, way), d in v.groupby(["rule", "way"], sort=False)}


def eight(who):
    """Quarters by all 256 combinations: without the margins from rounds 52 and 57, with them from this round."""
    a, b = r57.quarters_of(who), read(f"quarters_{who}", index_col="quarter")
    b.columns = b.columns.astype(int) + MARGIN
    assert a.index.equals(b.index)
    return pd.concat([a, b], axis=1)


def summarize():
    s = read("stocks")
    single = s[(s.what == "main") & (s.period == "全部")].set_index(["who", "key"])
    tables = {who: eight(who) for who in GROUPS}
    v = pd.concat([verdict(t, single.loc[who]).assign(who=who) for who, t in tables.items()], ignore_index=True)
    save(v, "verdict")
    c = pd.DataFrame([dict(who=who) | against(t) for who, t in tables.items()])
    save(c, "against")
    p = paired(read("accounts_all"))
    save(p, "accounts")
    labels, rows = v[v.key == "margin"].set_index("who").verdict, c.set_index("who")
    one, two = first_answer(labels.electronics, labels.others), second_answer(rows.loc["electronics"], rows.loc["others"])
    g = gates(p, read("deleted"), read("lists"))
    d = decision(one, g)
    save(g.assign(decision=[d[k] for k in zip(g.rule, g.way)]), "gates")
    a = pd.DataFrame([dict(first=one, second=two, electronics=labels.electronics, others=labels.others, survivors=labels.survivors)])
    save(a, "answers")
    return v, c, p, g, a


# ---------- added after the results were known; description only ----------

WHO = dict(all="營收成長的突破", Q="研究基準能買的", E2="正式策略能買的")


def breakouts():
    """Every breakout of round 56 (above the season line, with growing revenue) and whether the margins were rising that evening."""
    b, out = r56.read("breakouts", parse_dates=["day"], dtype=dict(stock=str)), []
    for who in ("electronics", "others"):
        for key in LABEL:
            m, x = r57.load(who, key), marks(who, key)["main"]
            k, j = np.nonzero(m.breakout & m.revenue & m.above[m.t][:, None])
            out.append(pd.DataFrame(dict(market=who, account=key, day=m.days[m.t[k]], stock=np.asarray(m.ids)[j].astype(str), up=x[k, j])))
    t = b.merge(pd.concat(out), on=["market", "account", "day", "stock"], how="outer", validate="one_to_one", indicator=True)
    assert (t._merge == "both").all()
    return t[["market", "account", "day", "stock", "name", "q", "core", "ret", "ran", "up"]]


def by_margin(t):
    """What the breakouts earned under the selling rules, with rising margins and without, and the difference on the same evening with its 95% range."""
    rows = []
    for (who, x) in t.groupby("market", sort=False):
        for name, y in (("all", x), ("Q", x[x.q >= 2]), ("E2", x[x.core.astype(bool)])):
            if name == "E2" and who == "others":
                continue
            d = y[y.up.notna()]
            g = d.groupby(["day", "up"]).ret.mean().unstack().reindex(columns=[0., 1.]).dropna()
            a = r52.r41.interval(g[1.] - g[0.], g.index, RANGE)
            for up, z in d.groupby("up"):
                rows.append(dict(market=who, group=name, up=int(up), breakouts=len(z), ret=z.ret.mean(), middle=z.ret.median(), doubled=int((z.ret >= 100).sum()), evenings=a["days"], gap=a["gap"], low=a["low"], high=a["high"]))
    return pd.DataFrame(rows)


def sold(m, z, k, j):
    """The trade that begins after each of these evenings (rows of z) with each of these stocks, under the official selling rules. m: the full market behind z."""
    x = pd.DataFrame(dict(i=z.t[k], j=j, stock=z.ids[j]))
    t, paths = b43.r11.build_paths(b43.r12.as_base(x, m.days, dict(zip(m.ids, m.names))), m.arrays, m.close, bear_exit=m.bear, horizon=None, gain=None, loss=r52.LOSS, trail=r52.TRAIL)
    return b43.close_out(m, t.assign(origin=m.origin[x.j]), paths)


def ledger(z, key, on):
    """Every trade a rule set of electronics can make, how many of 1,000 orderings make it, and the part of the money that is in stocks. The accounts have to be those of the main run."""
    m = b43.market(key, b43.STEPS[-1])
    k, j = np.nonzero(np.array([r52.chosen(z, n, on) for n in range(len(z.t))]) & z.above[z.t][:, None])
    t, paths = sold(m, z, k, j)
    lots = 2 * z.tier[k, j] + np.concatenate([r52.luck(z, n, j[k == n], MANY) for n in np.unique(k)], axis=1)
    equity, filled, held = b43.book(t, paths, lots, z.t0, len(z.days), r52.SLOTS, np.ones(len(t), bool))[:3]
    assert np.abs(equity - r52.accounts(z, on, MANY)[0]).max() < 1e-9
    part = pd.DataFrame([dict(segment=s, invested=100 * (held / equity)[:, slice(*m.days.searchsorted(pd.to_datetime([a, b])))].mean()) for s, a, b in b43.spans_of(key)])
    return pd.DataFrame(dict(k=k, j=j, account=key, day=m.days[t.i], stock=t.stock, name=t.name, ret=100 * t.ret, taken=filled.mean(axis=0))), part


def traded(case):
    """The trades of one form, with their margins and revenue."""
    rule, key, way = case
    z, on = changed(market(rule, key), rising("electronics", key), way)
    t, part = ledger(z, key, on)
    t = t.assign(rule=rule, way=way, up=marks("electronics", key)["main"][t.k, t.j], revenue=z.revenue[t.k, t.j])
    return t[["rule", "account", "way", "day", "stock", "name", "ret", "up", "revenue", "taken"]], part.assign(rule=rule, way=way)[["rule", "way", "segment", "invested"]]


def moves(t):
    """What every trade adds or takes away when a form replaces the present rules, in percent of one account, ten slots, nothing compounded."""
    keys = ["rule", "account", "day", "stock"]
    x = t.pivot_table(index=keys, columns="way", values="taken", fill_value=0.)[list(WAYS)]
    x = x.join(t.groupby(keys)[["name", "ret", "up", "revenue"]].first()).reset_index()
    for way in ("add", "swap"):
        x[f"{way}_effect"] = (x[way] - x["now"]) * x.ret / r52.SLOTS
    return x


def after(workers):
    b = breakouts()
    save(b, "breakouts")
    save(by_margin(b), "by_margin")
    with ProcessPoolExecutor(min(workers, 4)) as pool:
        t, part = zip(*pool.map(traded, [(rule, k, way) for k in list(LABEL)[::-1] for rule in STRATEGIES for way in WAYS]))
    x = moves(pd.concat(t, ignore_index=True))
    save(x, "trades")
    save(pd.concat(part), "invested")
    y = x.assign(year=x.day.dt.year).groupby(["rule", "year"])[["add_effect", "swap_effect"]].sum().reset_index()
    save(y, "effects")
    return by_margin(b), pd.concat(part), y


# ---------- does it give back what is known? ----------

def counted(case):
    """How many stocks have rising margins, year by year: in the pool, among those with growing revenue, and among the breakouts both rule sets start from."""
    who, key = case
    m, x = r57.load(who, key), marks(who, key)["main"]
    known, up, year, rows = np.isfinite(x), x == 1, m.days[m.t].year, []
    three = m.breakout & m.revenue & m.pattern & m.above[m.t][:, None]
    for y in np.unique(year):
        on = (year == y)[:, None] & m.pool
        rows.append(dict(who=who, year=y, evenings=int((year == y).sum()), pool=on.sum() / (year == y).sum(), known=100 * (known & on).sum() / on.sum(), up=100 * (up & on).sum() / (known & on).sum(),
                         up_with_revenue=100 * (up & on & m.revenue).sum() / (known & on & m.revenue).sum(), breakouts=int((on & three).sum()), breakouts_known=int((on & three & known).sum()), breakouts_up=int((on & three & up).sum())))
    return pd.DataFrame(rows)


def agreement():
    """The database against the official table of the same quarters: margins of the year so far, and how often both say the same about a rise."""
    o, d = pd.read_pickle(CACHE / "official.pkl"), pd.read_pickle(CACHE / "database.pkl")
    o = o[o.table == "t163sb06"].drop_duplicates(["stock", "year", "season"], keep="last")
    q = d.quarter.dt
    d = d.assign(year=q.year, season=q.quarter).sort_values(["stock", "quarter"])
    g = d.groupby(["stock", "year"])
    d = d.assign(first=g.cumcount() + 1, **{c: g[c].cumsum() for c in PARTS})
    d = d[(d["first"] == d.season) & (d.revenue > 0)]
    x = o.merge(d, on=["stock", "year", "season"], suffixes=("_site", ""))
    x = x.assign(gm=100 * x.gross / x.revenue, om=100 * x.operating / x.revenue)
    x = x[x[["gross_site", "operating_site", "gm", "om"]].notna().all(axis=1)]
    y = x.set_index(["stock", "year", "season"])
    ago = y.rename(index=lambda v: v + 1, level="year")
    z = y.join(ago, rsuffix="_ago", how="inner")
    site, own = ((z[a] > z[f"{a}_ago"]) & (z[b] > z[f"{b}_ago"]) for a, b in (("gross_site", "operating_site"), ("gm", "om")))
    off = np.maximum((x.gm - x.gross_site).abs(), (x.om - x.operating_site).abs())
    return pd.DataFrame([dict(quarters=len(x), companies=x.stock.nunique(), equal=100 * (off <= .02).mean(), close=100 * (off <= .5).mean(), compared=len(z), same_rise=100 * (site == own).mean())])


def before_2013():
    """Company-alone figures of the database against the official table, single quarters to 2012."""
    o, d = pd.read_pickle(CACHE / "official.pkl"), pd.read_pickle(CACHE / "database.pkl")
    a = singles(o[o.table == ALONE]).set_index(["stock", "quarter"])
    d = d.assign(quarter=pd.PeriodIndex(d.quarter, freq="Q")).set_index(["stock", "quarter"])
    x = a.join(d, rsuffix="_own", how="inner").dropna(subset=["revenue", "revenue_own", "gross", "gross_own", "operating", "operating_own"])
    x = x[(x.revenue > 0) & (x.revenue_own > 0)]
    off = np.maximum(*((100 * x[c] / x.revenue - 100 * x[f"{c}_own"] / x.revenue_own).abs() for c in PARTS[1:]))
    return pd.DataFrame([dict(quarters=len(x), companies=x.index.get_level_values(0).nunique(), equal=100 * (off <= .02).mean(), close=100 * (off <= .5).mean())])


def again(case):
    """A combination without the eighth rule must be the stored one; an eighth rule that lets everything through must change nothing."""
    who, key, on = case
    m = r57.load(who, key)
    same = r57.narrowed(m, np.ones(m.pool.shape, bool))
    q = r52.quarters(m, r52.accounts(same, on, N)[0])
    return dict(who=who, account=key, on=on, gap=float((q - r57.quarters_of(who)[on].loc[q.index]).abs().max()))


def foresight(key):
    """An eighth rule that knows the future has to bring a lot, stock by stock and in the accounts."""
    m = r57.load("electronics", key)
    r = r52.afterwards(m, HOLD)
    middle = np.array([np.nanmedian(np.where(p, v, np.nan)) if np.isfinite(v[p]).any() else np.nan for v, p in zip(r, m.pool)])
    best = (r > middle[:, None]).astype(float)
    a, b = (r52.measure(x, *r52.accounts(x, ALL, FEW)).groupby("segment").cagr.median() for x in (m, r57.narrowed(m, best == 1)))
    return dict(account=key, stock=float(evenings(m, best).margin.mean()), cagr=float((b - a).min()))


def check(workers):
    with ProcessPoolExecutor(workers) as pool:
        x = pd.DataFrame(pool.map(again, [(who, k, s) for who in ("electronics", "others") for k in LABEL for s in SOME]))
        y = pd.DataFrame(pool.map(foresight, LABEL))
        z = pd.concat(pool.map(fakes, [(who, a, 10) for who in ("electronics", "others") for a in range(0, SETS, 10)]))
    save(x, "same_as_before")
    save(y, "foresight")
    save(z[["who", "set", "value", "low", "high"]].assign(out=(z.low > 0) | (z.high < 0)), "fake")
    return x, y, read("fake").groupby("who").agg(sets=("out", "size"), mean=("value", "mean"), out=("out", "sum")).reset_index()


# ---------- everything ----------

def everything(workers):
    keys = list(LABEL)[::-1]
    with ProcessPoolExecutor(workers) as pool:
        one = [pool.submit(trial, (rule, k, way)) for k in keys for rule in STRATEGIES for way in WAYS]
        two = [pool.submit(deleted, (rule, k, way, a, min(STEP, SETS - a))) for k in keys for rule in STRATEGIES for way in ("add", "swap") for a in range(-1, SETS, STEP)]
        three = [pool.submit(lists, (rule, k, a, STEP)) for k in keys for rule in STRATEGIES for a in range(0, LISTS, STEP)]
        four = [pool.submit(looked, (who, k, tag)) for who in GROUPS for tag in (VIEWS if who != "survivors" else ("main",)) for k in LABEL]
        done = list(pool.map(job, [(who, k, s, N) for who in GROUPS for k in keys for s in range(MARGIN)], chunksize=1))
        rows, w, x, s = (pd.concat([f.result() for f in z], ignore_index=True) for z in (one, two, three, four))
    assert (w.groupby(["rule", "way", "segment"]).set.nunique() == SETS + 1).all() and (x.groupby(["rule", "way", "segment"]).n.nunique() == LISTS).all()
    save(rows, "accounts_all")
    save(w, "deleted")
    save(x, "lists")
    save(pd.concat([r52.lines(d.drop(columns=["who", "what"]).sort_values("day"), who=who, what=what) for (who, what), d in s.groupby(["who", "what"], sort=False)], ignore_index=True), "stocks")
    for who in GROUPS:
        part = [x for x in done if x["case"][0] == who]
        table = pd.concat([pd.DataFrame({x["case"][2]: x["quarters"] for x in part if x["case"][1] == k}) for k in LABEL])
        save(table[sorted(table.columns)].rename_axis("quarter").reset_index(), f"quarters_{who}")
        save(pd.concat([x["rows"].groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index().assign(on=x["case"][2]) for x in part], ignore_index=True), f"middle_{who}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["prepare", "check", "all", "summary", "after"])
    p.add_argument("--workers", type=int, default=6)
    a = p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if a.stage == "prepare":
        prepare()
        with ProcessPoolExecutor(4) as pool:
            c = pd.concat(pool.map(counted, [(who, k) for who in ("electronics", "others") for k in LABEL]))
        save(c, "counts")
        save(agreement(), "agreement")
        save(before_2013(), "before_2013")
        for name in ("counts", "agreement", "before_2013"):
            print(read(name).round(2).to_string(index=False), "\n")
    elif a.stage == "check":
        for x in check(a.workers):
            print(x.round(6).to_string(index=False), "\n")
    elif a.stage == "all":
        everything(a.workers)
    elif a.stage == "after":
        for x in after(a.workers):
            print(x.round(2).to_string(index=False), "\n")
    else:
        for x in summarize():
            print(x.round(2).to_string(index=False), "\n")
