"""Round 59. How much does the monthly revenue have to grow before a breakout is worth buying?
Questions, labels and gates were fixed first in research/lin_round59/design.md. Rules and accounts are those of round 52 on the corrected data of round 53; no database writes, and nothing official changes."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round58 as r58

r52, r57, b43 = r58.r52, r58.r57, r58.b43
FULL, LABEL, SPANS, ALL, HOLD, GROUPS, STRATEGIES = r58.FULL, r58.LABEL, r58.SPANS, r58.ALL, r58.HOLD, r58.GROUPS, r58.STRATEGIES
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round59"
CACHE = r57.CACHE.parent / "lin_round59"
REVENUE = r52.bits("revenue")
FORMS = dict(none=None, low=0, ten=10, now=20, thirty=30, fifty=50)       # percent the last three months must have grown; low decides, the others are only described
N, MANY, FEW, SETS, LISTS, STEP, SEED = 300, 1000, 100, 200, 500, 25, 59
LEVEL, RANGE = r52.LEVEL, .05                                            # range stock by stock; of the comparison of both contributions
GOOD = ("站得住", "可能有用")
PICKS = ("breakout", "some", "much", "pattern", "order")
NINE = ("shrinks", "month", "quarter", "g0", "g10", "g20", "g30", "g50", "g100")          # neither grows; only the last month; only the last three months; both grow, the three months by less than 10%, 20%, ...
EDGES = (10, 20, 30, 50, 100)
SOME = r58.SOME                                                          # combinations that are run again with today's 20%


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- growth of revenue on every evening ----------

def raw(who, key):
    """The full market behind the evenings of a group."""
    return r57.outside(key) if who == "others" else b43.market(key, b43.STEPS[-1])


def prepare():
    """Growth of the last month and of the last three months against the year before, in percent, on every Thursday. 20% has to give the marks on file."""
    rows = []
    for who in ("electronics", "others"):
        for key in LABEL:
            z, m = r57.load(who, key), raw(who, key)
            assert np.array_equal(np.asarray(m.ids, str), z.ids) and m.days.equals(z.days)
            np.savez_compressed(CACHE / f"growth_{who}_{key}.npz", last=m.y[z.t], three=m.y3[z.t])
            assert np.array_equal(z.revenue, loosened(z, who, FORMS["now"]).revenue)
            rows.append(counted(who, key))
    return pd.DataFrame(rows)


@lru_cache(maxsize=4)
def growth(who, key):
    with np.load(CACHE / f"growth_{'others' if who == 'others' else 'electronics'}_{key}.npz") as f:
        return f["last"], f["three"]


def grown(who, key, least):
    """Did revenue grow last month, and over three months by so much? Unknown figures have not grown. None: no condition at all."""
    last, three = growth(who, key)
    if least is None:
        return np.ones(last.shape, bool)
    return (last > 0) & (three > 0 if not least else three >= least)


def kinds(who, key):
    """0: no growth, 1: some, 2: at least 20%, as the rules want it now; unknown if a month is missing."""
    last, three = growth(who, key)
    return np.where(np.isfinite(last) & np.isfinite(three), 1. * grown(who, key, FORMS["low"]) + grown(who, key, FORMS["now"]), np.nan)


def nine(last, three):
    """Which of the nine steps, from shrinking to more than doubling; -1 if unknown."""
    at = np.where(last > 0, np.where(three > 0, 3 + np.searchsorted(EDGES, three, side="right"), 1), np.where(three > 0, 2, 0))
    return np.where(np.isfinite(last) & np.isfinite(three), at, -1)


def loosened(m, who, least):
    """The same market with another threshold for the revenue."""
    return SimpleNamespace(**vars(m) | dict(revenue=m.pool & grown(who, m.key, least)))


def counted(who, key):
    """How many stocks have which growth: in the pool, and among the breakouts of both rule sets above the season line."""
    m, x = r57.load(who, key), kinds(who, key)
    up, cells = m.above[m.t][:, None], dict(pool=m.pool, Q=m.breakout & m.pattern, E2=m.breakout & (m.core if who == "electronics" else False))
    row = dict(who=who, account=key, evenings=len(m.t), pool=m.pool.sum() / len(m.t), unknown=100 * (m.pool & np.isnan(x)).sum() / m.pool.sum(), some=100 * (m.pool & (x == 1)).sum() / m.pool.sum(), much=100 * (m.pool & (x == 2)).sum() / m.pool.sum())
    return row | {f"{rule}_{name}": int((cells[rule] & up & on).sum()) for rule in STRATEGIES for name, on in (("all", True), ("some", x == 1), ("much", x == 2))}


# ---------- accounts ----------

def job(case):
    """One combination of rules with the looser revenue."""
    who, key, on, n = case
    m = loosened(r57.load(who, key), who, FORMS["low"])
    equity, bought = r52.accounts(m, on, n)
    return dict(case=case, rows=r52.measure(m, equity, bought), quarters=r52.quarters(m, equity))


def trial(case):
    """One rule set with one threshold, 1,000 orderings."""
    rule, key, way = case
    m = loosened(r58.market(rule, key), "electronics", FORMS[way])
    return r52.measure(m, *r52.accounts(m, ALL, MANY)).assign(rule=rule, way=way)


def dealt(m, x, rng):
    """As many stocks let in on every evening as the looser rule lets in, but random ones: they meet all other conditions, their revenue is known, and it has not grown by 20%."""
    keep = np.zeros(m.pool.shape, bool)
    for k in range(len(m.t)):
        j = np.flatnonzero(r52.chosen(m, k, ALL ^ REVENUE) & (x[k] < 2))
        keep[k, j] = rng.permutation(x[k, j] == 1)
    return keep


def added(case):
    """Random stocks in place of those with some growth; set -1 is the real rule."""
    rule, key, first, count = case
    m, x, out = r58.market(rule, key), kinds("electronics", key), []
    for n in range(first, first + count):
        keep = m.pool & (x == 1) if n < 0 else dealt(m, x, np.random.default_rng([SEED, 2, list(STRATEGIES).index(rule), list(LABEL).index(key), n]))
        z = SimpleNamespace(**vars(m) | dict(revenue=m.revenue | keep))
        out.append(r52.measure(z, *r52.accounts(z, ALL, FEW)).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index().assign(rule=rule, way="low", set=n))
    return pd.concat(out)


def lists(case):
    """The other lists of round 58: the looser rule against today's, ordering by ordering."""
    rule, key, first, count = case
    m, out = r57.load("electronics", key), []
    for n in range(first, first + count):
        on = r58.listed(m, rule, n)
        x = r58.on_list(m, rule, on)
        a, b = (r52.measure(z, *r52.accounts(z, ALL, FEW)).set_index(["segment", "seed"]) for z in (x, loosened(x, "electronics", FORMS["low"])))
        z = pd.DataFrame(dict(now=a.cagr, then=b.cagr, more=b.cagr - a.cagr, deeper=b.mdd - a.mdd))
        out.append(z.groupby("segment").median().reset_index().assign(rule=rule, way="low", n=n, companies=int(on.sum())))
    return pd.concat(out)


def traded(case):
    """Every trade a rule set makes with one threshold, and how much of its money is in stocks."""
    rule, key, way = case
    t, part = r58.ledger(loosened(r58.market(rule, key), "electronics", FORMS[way]), key, ALL)
    last, three = (x[t.k, t.j] for x in growth("electronics", key))
    return t.assign(rule=rule, way=way, last=last, three=three)[["rule", "account", "way", "day", "stock", "name", "ret", "last", "three", "taken"]], part.assign(rule=rule, way=way)[["rule", "way", "segment", "invested"]]


# ---------- stock by stock ----------

def evenings(who, key, hold=HOLD, above=True, seed=None):
    """One row per Thursday, TAIEX above its season line (or below), for the stocks of the pool whose revenue is known: coefficients of some and of much growth next to the other rules of choice,
    much minus some, and the plain average of each of the nine steps against all of them."""
    m, x, step = r57.load(who, key), kinds(who, key), nine(*growth(who, key))
    r, rows = r52.afterwards(m, hold), []
    rng = None if seed is None else np.random.default_rng([SEED, 4, seed])
    for k in np.flatnonzero((m.above[m.t] == above) & (m.t + 1 + hold < len(m.days))):
        j = np.flatnonzero(m.pool[k] & np.isfinite(x[k]))
        v, y = x[k, j] if rng is None else rng.permutation(x[k, j]), r[k, j]
        c = r52.coefficients(np.column_stack([m.breakout[k, j], v == 1, v == 2, m.pattern[k, j], m.tier[k, j]]).astype(float), y)
        rows.append((m.days[m.t[k] + 1], len(j), *c, c[2] - c[1], *(y[step[k, j] == n].mean() - y.mean() if (step[k, j] == n).any() else np.nan for n in range(len(NINE))), y.mean()))
    return pd.DataFrame(rows, columns=["day", "stocks", *PICKS, "more", *NINE, "market"])


VIEWS = dict(main={}, hold20=dict(hold=20), hold60=dict(hold=60), below=dict(above=False))


def looked(case):
    who, key, tag = case
    return evenings(who, key, **VIEWS[tag]).assign(who=who, what=tag)


def fakes(case):
    """The three kinds of growth dealt at random: some growth must not seem to help."""
    who, first, count = case
    out = []
    for n in range(first, first + count):
        d = pd.concat([evenings(who, k, seed=n)[["day", "stocks", "some", "market"]] for k in LABEL])
        out.append(r52.lines(d, set=n, who=who).query("period == '全部'"))
    return pd.concat(out)


def breakouts(case):
    """Every breakout above the season line, whatever its revenue did, and what it earned under the selling rules."""
    who, key = case
    z, m = r57.load(who, key), raw(who, key)
    k, j = np.nonzero(z.breakout & z.above[z.t][:, None])
    last, three = (x[k, j] for x in growth(who, key))
    t, _ = r58.sold(m, z, k, j)
    return pd.DataFrame(dict(market=who, account=key, day=m.days[t.i], stock=t.stock, name=t.name, strong=z.pattern[k, j], core=z.core[j] & (who == "electronics"), last=last, three=three, ret=100 * t.ret))


def by_step(t):
    """What the breakouts earned, by how much their revenue had grown."""
    t = t.assign(step=nine(t["last"].to_numpy(), t.three.to_numpy()))
    rows = [dict(market=who, group=name, step=NINE[n], breakouts=len(d), ret=d.ret.mean(), middle=d.ret.median(), doubled=int((d.ret >= 100).sum()))
            for who, x in t.groupby("market", sort=False) for name, y in (("all", x), ("Q", x[x.strong]), ("E2", x[x.core])) if len(y) for n, d in y[y.step >= 0].groupby("step")]
    return pd.DataFrame(rows)


# ---------- answers ----------

def label(periods, low, high):
    """periods: the averages of the three periods; low, high: 99% range over all years."""
    if min(periods) > 0:
        return "站得住" if low > 0 else "可能有用"
    return "反而差" if max(periods) < 0 and high < 0 else "看不出來"


WORDS = dict(some=("小幅成長也有用", "只在一群有用", "看不出來"), more=("成長越多越好", "只在一群越多越好", "反而越多越差"))


def first_answer(key, electronics, others):
    """The conclusion about some growth against none, or about much against some, from the labels of both groups."""
    both, one, bad = WORDS[key]
    good = [x in GOOD for x in (electronics, others)]
    if all(good) and "站得住" in (electronics, others):
        return both
    return one if sum(good) == 1 else bad if (electronics, others) == ("反而差",) * 2 else "看不出來"


def labels(s):
    """One line per group and question from the table of ranges."""
    s = s[s.what == "main"].set_index(["who", "key", "period"])
    rows = []
    for who in GROUPS:
        for key in WORDS:
            d = s.loc[(who, key)]
            rows.append(dict(who=who, key=key, value=d.value["全部"], low=d.low["全部"], high=d.high["全部"], **{f"value_{p}": d.value[p] for p in SPANS}, label=label([d.value[p] for p in SPANS], d.low["全部"], d.high["全部"])))
    return pd.DataFrame(rows)


def against(now, low):
    """What the revenue rule brings a year with some growth and with 20%, in points, and the difference with its 95% range over the quarters.
    now: quarters by all 128 combinations; low: the 64 with a revenue rule, run with some growth."""
    assert now.index.equals(low.index) and set(low.columns) == {c for c in now.columns if c & REVENUE}
    then = now.copy()
    then[low.columns] = low
    n = r52.RULES.index("revenue")
    a, b = (r52.shares(x.to_numpy().T)[n] for x in (then, now))
    whole, where = (4 * now[ALL].mean(), 4 * now[0].mean()), r52.span_of(now.index)
    d = r52.r41.interval(a - b, pd.PeriodIndex(now.index, freq="Q").to_timestamp(), RANGE)
    turn = lambda v: r52.points(4 * v, *whole)
    return dict(low_brings=turn(a.mean()), now_brings=turn(b.mean()), gap=turn(d["gap"]), low=turn(d["low"]), high=turn(d["high"]), better=100 * float((low.sum() > now[low.columns].sum()).mean()), **{f"gap_{p}": turn((a - b)[where == p].mean()) for p in SPANS})


def second_answer(a, b):
    """Looser or as now? a, b: rows of `against` for both groups."""
    for sign, word in ((1, "放寬比較好"), (-1, "放寬比較差")):
        if all(sign * x["gap"] > 0 for x in (a, b)) and any(sign * x["low"] > 0 and sign * x["high"] > 0 for x in (a, b)):
            return word
    return "分不出高下"


def decision(first, g):
    """Per rule set: into the forward record, or left alone."""
    return {rule: "建議放進前瞻紀錄" if first == WORDS["some"][0] and d.passed.all() else "不改" for rule, d in g.groupby("rule", sort=False)}


def summarize():
    v = labels(read("stocks"))
    save(v, "labels")
    mark = v.set_index(["key", "who"]).label
    numbers = lambda x: x.rename(columns=int)
    c = pd.DataFrame([dict(who=who) | against(r57.quarters_of(who), numbers(read(f"quarters_{who}", index_col="quarter"))) for who in GROUPS])
    save(c, "against")
    p = r58.paired(read("accounts_all"))
    save(p, "accounts")
    g = r58.gates(p, read("added"), read("lists"), ways=("low",))
    g["gate"] = g.gate.replace({"不是碰巧": "不是只因為買得多"})
    one = {k: first_answer(k, mark[k, "electronics"], mark[k, "others"]) for k in WORDS}
    d = decision(one["some"], g)
    save(g.assign(decision=g.rule.map(d)), "gates")
    row = c.set_index("who")
    a = pd.DataFrame([dict(some=one["some"], more=one["more"], second=second_answer(row.loc["electronics"], row.loc["others"]), **{rule: d[rule] for rule in STRATEGIES})])
    save(a, "answers")
    return v, c, p, g, a


# ---------- added after the results were known; description only ----------

FIVES = tuple(range(0, 55, 5))                                           # every threshold from any growth to 50%


def finer(case):
    """One rule set with one threshold in steps of five."""
    rule, key, least = case
    m = loosened(r58.market(rule, key), "electronics", least)
    return r52.measure(m, *r52.accounts(m, ALL, MANY)).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index().assign(rule=rule, least=least)


def moves(t):
    """What every trade adds or takes away when any growth is enough, in percent of one account, ten slots, nothing compounded."""
    keys = ["rule", "account", "day", "stock"]
    x = t.pivot_table(index=keys, columns="way", values="taken", fill_value=0.)[["now", "low"]].join(t.groupby(keys)[["name", "ret", "three"]].first()).reset_index()
    return x.assign(effect=(x.low - x.now) * x.ret / r52.SLOTS)


def after(workers):
    with ProcessPoolExecutor(workers) as pool:
        save(pd.concat(pool.map(finer, [(rule, k, least) for k in list(LABEL)[::-1] for rule in STRATEGIES for least in FIVES]), ignore_index=True), "every_five")
    save(moves(read("trades", dtype=dict(stock=str), parse_dates=["day"])), "moves")


# ---------- does it give back what is known? ----------

def again(case):
    """With 20% every combination must be the stored one."""
    who, key, on = case
    m = r57.load(who, key)
    q = r52.quarters(m, r52.accounts(loosened(m, who, FORMS["now"]), on, N)[0])
    return dict(who=who, account=key, on=on, gap=float((q - r57.quarters_of(who)[on].loc[q.index]).abs().max()))


def foresight(key):
    """If some growth meant that a stock does better than the middle one afterwards, both the coefficient and the accounts would have to show it."""
    m, x = r57.load("electronics", key), kinds("electronics", key)
    r = r52.afterwards(m, HOLD)
    middle = np.array([np.nanmedian(np.where(p, v, np.nan)) if np.isfinite(v[p]).any() else np.nan for v, p in zip(r, m.pool)])
    best = np.where(np.isnan(x) | (x == 2), x, r > middle[:, None])
    y = r52.lines(pd.DataFrame([(m.days[m.t[k] + 1], 0, r52.coefficients(np.column_stack([best[k, j] == 1, best[k, j] == 2]).astype(float), r[k, j])[0], 0.) for k in np.flatnonzero(m.above[m.t] & (m.t + 1 + HOLD < len(m.days))) for j in [np.flatnonzero(m.pool[k] & np.isfinite(x[k]))]],
                                columns=["day", "stocks", "some", "market"])).query("period == '全部'")
    z = SimpleNamespace(**vars(m) | dict(revenue=m.revenue | (m.pool & (best == 1))))
    a, b = (r52.measure(w, *r52.accounts(w, ALL, FEW)).groupby("segment").cagr.median() for w in (m, z))
    return dict(account=key, stock=float(y.value.item()), cagr=float((b - a).min()))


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
    keys, ways = list(LABEL)[::-1], list(FORMS)
    with ProcessPoolExecutor(workers) as pool:
        one = [pool.submit(trial, (rule, k, way)) for k in keys for rule in STRATEGIES for way in ways]
        two = [pool.submit(added, (rule, k, a, min(STEP, SETS - a))) for k in keys for rule in STRATEGIES for a in range(-1, SETS, STEP)]
        three = [pool.submit(lists, (rule, k, a, STEP)) for k in keys for rule in STRATEGIES for a in range(0, LISTS, STEP)]
        four = [pool.submit(looked, (who, k, tag)) for who in GROUPS for tag in (VIEWS if who != "survivors" else ("main",)) for k in LABEL]
        five = [pool.submit(breakouts, (who, k)) for who in ("electronics", "others") for k in LABEL]
        six = [pool.submit(traded, (rule, k, way)) for k in keys for rule in STRATEGIES for way in ways]
        done = list(pool.map(job, [(who, k, s, N) for who in GROUPS for k in keys for s in range(2 ** len(r52.RULES)) if s & REVENUE], chunksize=1))
        rows, w, x, s, b = (pd.concat([f.result() for f in z], ignore_index=True) for z in (one, two, three, four, five))
        trades, invested = (pd.concat(z, ignore_index=True) for z in zip(*[f.result() for f in six]))
    assert (w.groupby(["rule", "segment"]).set.nunique() == SETS + 1).all() and (x.groupby(["rule", "segment"]).n.nunique() == LISTS).all()
    save(rows, "accounts_all")
    save(w, "added")
    save(x, "lists")
    save(pd.concat([r52.lines(d.drop(columns=["who", "what"]).sort_values("day"), who=who, what=what) for (who, what), d in s.groupby(["who", "what"], sort=False)], ignore_index=True), "stocks")
    save(b, "breakouts")
    save(by_step(b), "by_step")
    save(invested, "invested")
    save(trades[trades.way.isin(["now", "low"])], "trades")
    save(trades.assign(gain=trades.taken * trades.ret).groupby(["rule", "account", "way"], sort=False)[["taken", "gain"]].sum().assign(each=lambda d: d.gain / d.taken).reset_index(), "each")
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
    for folder in (OUT, CACHE):
        folder.mkdir(parents=True, exist_ok=True)
    if a.stage == "prepare":
        save(prepare(), "counts")
        print(read("counts").round(1).to_string(index=False))
    elif a.stage == "check":
        for x in check(a.workers):
            print(x.round(6).to_string(index=False), "\n")
    elif a.stage == "all":
        everything(a.workers)
    elif a.stage == "after":
        after(a.workers)
    else:
        for x in summarize():
            print(x.round(2).to_string(index=False), "\n")
