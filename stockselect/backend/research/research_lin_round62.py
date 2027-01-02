"""Round 62. Do the seven rules still help when the numbers we chose are changed as well? 500 sets of numbers, each with its own order in which the rules are switched on one by one.
Questions, labels and gates were fixed first in research/lin_round62/design.md. Rules and labels are those of rounds 52 and 57; no database writes, and nothing official changes."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_round61 as r61

r60, r57, r52 = r61.r60, r61.r57, r61.r52
FULL, LABEL, SPANS, ALL, NOW, RULES = r61.FULL, r61.LABEL, r61.SPANS, r61.ALL, r61.NOW, r52.RULES
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round62"
CACHE = r57.CACHE.parent / "lin_round62"
WHO = dict(electronics="電子股", others="非電子股")
MARKET = dict(electronics="Q", others="others")                            # their names in round 61
N, SEED, HOLDS, FAKES = 200, 62, (30, 40, 50), 1000                         # orderings per account, seed, days a stock is held when its price is not looked at, worlds in which no rule does anything
GOOD, SOME = r57.GOOD, (0, 1, 7, 15, 63, 95, 112, ALL)                      # labels that count as passed; combinations of the check


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- numbers and orders ----------

def settings():
    """The 500 small changes of round 60. Weekdays and holding times are dealt evenly and at random, and every set gets its own order of the seven rules."""
    z, rng = r61.settings().reset_index(drop=True), np.random.default_rng([SEED, 1])
    days, holds = rng.permutation(np.arange(len(z)) % 5), np.array(HOLDS)[rng.permutation(np.arange(len(z)) % len(HOLDS))]
    return z.assign(day=days, hold=holds, order=["".join(map(str, rng.permutation(len(RULES)))) for _ in range(len(z))])


def steps(order):
    """The accounts of a set of numbers: no rule, then one more each time."""
    return [0, *np.cumsum([1 << int(k) for k in order]).tolist()]


# ---------- accounts ----------

def lots(m, k, j, n):
    """Numbers drawn by n accounts for the stocks j after evening k. One draw for the whole market: a stock has the same number in all accounts that are compared."""
    return np.random.default_rng([SEED, 2, m.days[m.t[k]].toordinal()]).random((n, m.pool.shape[1]))[:, j]


def played(m, x, on, n=N, numbers=lots):
    """n accounts in the market m under the rules of `on` with the numbers x."""
    return r52.accounts(m, on, n, slots=x["slots"], hold=x["hold"], loss=x["stop"] / 100, fall=x["trail"] / 100, numbers=numbers)


def trial(case):
    """Some sets of numbers for one group of companies on one span: every account on the way from no rule to all seven, or only the combinations asked for; and the regression stock by stock."""
    who, key, rows, only = case
    out, grown, looks = [], {}, []
    for x in rows:
        m = r61.market(MARKET[who], key, x, r61.DAYS[x["day"]])
        for on in only or steps(x["order"]):
            equity, bought = played(m, x, on)
            out.append(r52.measure(m, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index().assign(who=who, n=x["n"], on=on))
            grown[x["n"], on] = r52.quarters(m, equity)
        if not only:
            looks.append(r52.evenings(m, hold=x["hold"]).assign(who=who, n=x["n"]))
    return pd.concat(out, ignore_index=True), who, key, pd.DataFrame(grown), pd.concat(looks, ignore_index=True) if looks else None


# ---------- what every rule adds ----------

def gains(table, z):
    """Log growth that each rule adds when it is switched on, quarter by quarter. table: quarters in rows, (set, combination) in columns."""
    out = {}
    for n, order in zip(z.n, z.order):
        for a, b, k in zip(steps(order), steps(order)[1:], order):
            out[RULES[int(k)], n] = table[n, b] - table[n, a]
    return pd.DataFrame(out)


def calmer(d, z):
    """Change of the deepest fall when a rule is switched on, averaged over the sets, for both spans. d: median deepest fall by set, combination and span."""
    v = d.set_index(["segment", "n", "on"]).mdd
    return {s: {r: np.mean([v[s, n, steps(o)[o.index(str(k)) + 1]] - v[s, n, steps(o)[o.index(str(k))]] for n, o in zip(z.n, z.order)]) for k, r in enumerate(RULES)} for s in ("2012-16", FULL)}


def verdict(table, d, single, z):
    """One line per rule with the labels of round 52; the 500 sets take the place of the 64 settings of the other rules."""
    g, where, fall = gains(table, z), r52.span_of(table.index), calmer(d, z)
    ends = {p: tuple(4 * table.xs(on, axis=1, level=1)[where == p].mean(axis=None) for on in (ALL, 0)) for p in SPANS}
    whole = tuple(4 * table.xs(on, axis=1, level=1).mean(axis=None) for on in (ALL, 0))
    day, rows = pd.PeriodIndex(table.index, freq="Q").to_timestamp(), []
    for r in RULES:
        q = g[r].mean(axis=1).to_numpy()
        a, year = r52.r41.interval(q, day, r52.LEVEL), [4 * q[where == p].mean() for p in SPANS]
        better, low = 100 * float((g[r].sum() > 0).mean()), single.low[r] if r in r52.PICK else np.nan
        rows.append(dict(key=r, label=r52.LABELS[r], verdict=r52.label(year, better, a["low"], low), calmer=all(fall[s][r] >= r52.SHALLOW for s in fall),
                         gain=r52.points(4 * a["gap"], *whole), low=r52.points(4 * a["low"], *whole), high=r52.points(4 * a["high"], *whole), better=better,
                         **{f"gain_{p}": r52.points(v, *ends[p]) for v, p in zip(year, SPANS)}, **{f"fall_{s}": fall[s][r] for s in fall},
                         **({} if r not in r52.PICK else dict(stock=single.value[r], stock_low=single.low[r], stock_high=single.high[r]))))
    return pd.DataFrame(rows)


def usual(who):
    """Mean coefficient of the regression of every choice, with its range; all evenings of all sets together, a quarter counts as one draw."""
    return r52.lines(pd.read_pickle(CACHE / f"evenings_{who}.pkl").drop(columns=["who", "n"]).sort_values("day"), who=who)


def together(inside, outside):
    """What the labels in both groups say about a rule."""
    a, b = inside in GOOD, outside in GOOD
    return "怎麼換都有用" if a and b else "只在電子股有用" if a else "只在非電子股有用" if b else "幫倒忙" if inside == outside == "幫倒忙" else "看不出來"


def kept(v):
    """Rules of the short version: they pass in both groups, or make the falls shallower in both."""
    x = v.assign(ok=v.verdict.isin(GOOD)).groupby("key")[["ok", "calmer"]].all()
    return [r for r in RULES if x.ok[r] or x.calmer[r]]


# ---------- worlds in which no rule does anything ----------

def low_end(total, count):
    """Mean and low end of the 99% range of r41.interval for many worlds at once. total: worlds by quarters, count: observations per quarter."""
    n, many = total.shape[1], count.sum()
    mean = total.sum(axis=1) / many
    se = np.sqrt(((total - mean[:, None] * count) ** 2).sum(axis=1) * n / (n - 1)) / many
    return mean, mean - r52.r41.p.quantile(n - 1, r52.LEVEL) * se


def fake_labels(table, looks, z, sign):
    """Labels of the rules if everything a quarter brings, to all sets together, kept or changed its sign at random. sign: worlds by quarters. looks: coefficients by evening."""
    g, where, out = gains(table, z), r52.span_of(table.index), {}
    quarter = pd.DatetimeIndex(looks.day).to_period("Q").astype(str)
    for r in RULES:
        v = g[r].to_numpy()
        q = sign * v.mean(axis=1)
        better, (_, low), single = 100 * (sign @ v > 0).mean(axis=1), low_end(q, np.ones(q.shape[1])), np.full(len(sign), np.nan)
        if r in r52.PICK:
            x = looks[r].groupby(quarter).agg(["sum", "count"]).reindex(table.index).fillna(0)
            x = x[x["count"] > 0]
            at = table.index.get_indexer(x.index)
            single = low_end(sign[:, at] * x["sum"].to_numpy(), x["count"].to_numpy(float))[1]
        year = np.stack([q[:, where == p].mean(axis=1) for p in SPANS], axis=1)
        out[r] = [r52.label(a, b, c, d) for a, b, c, d in zip(year, better, low, single)]
    return pd.DataFrame(out)


# ---------- does it give back what is known? ----------

def again(case):
    """Today's numbers, Thursdays and the draws of round 43: the stored growth of rounds 52 and 57."""
    who, key, on = case
    m = r61.market(MARKET[who], key, NOW, "thu")
    got = r52.quarters(m, r52.accounts(m, on, r52.N)[0])
    return dict(who=who, account=key, on=on, gap=float((got - r57.quarters_of(who)[on].loc[got.index]).abs().max()))


# ---------- everything ----------

def parts(step, only=None):
    rows = settings().to_dict("records")
    return [(who, k, rows[a:a + step], only) for k in list(LABEL)[::-1] for who in WHO for a in range(0, len(rows), step)]


def everything(workers, step=5):
    save(settings(), "settings")
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(trial, parts(step), chunksize=1))
    save(pd.concat([r[0] for r in done], ignore_index=True), "results")
    for who in WHO:
        some = {k: [r for r in done if r[1:3] == (who, k)] for k in LABEL}
        pd.concat([pd.concat([r[3] for r in v], axis=1).sort_index(axis=1) for v in some.values()]).to_pickle(CACHE / f"quarters_{who}.pkl")
        pd.concat([r[4] for v in some.values() for r in v], ignore_index=True).to_pickle(CACHE / f"evenings_{who}.pkl")


def short(workers):
    """The short version of the rules and all seven, with every set of numbers in both groups."""
    on = r52.bits(*kept(read("verdict")))
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(trial, parts(20, [on]), chunksize=1))
    save(pd.concat([r[0] for r in done], ignore_index=True), "short_results")


# ---------- summary ----------

def whole(d, etf):
    """All seven rules against none and against 0050 over the sets of numbers."""
    x = d[d.on.isin([0, ALL])].pivot(index=["who", "n", "segment"], columns="on", values=["cagr", "mdd"])
    rows = []
    for (who, p), g in x.groupby(["who", "segment"], sort=False):
        rows.append(dict(who=who, segment=p, none=g.cagr[0].median(), all=g.cagr[ALL].median(), none_mdd=g.mdd[0].median(), all_mdd=g.mdd[ALL].median(), better=100 * float((g.cagr[ALL] > g.cagr[0]).mean()),
                         ahead=100 * float((g.cagr[ALL] > etf.cagr[p]).mean()), none_ahead=100 * float((g.cagr[0] > etf.cagr[p]).mean())))
    return pd.DataFrame(rows)


def by_day(table, z):
    """What each rule adds in log points a year, by the weekday on which the accounts look."""
    g = 400 * gains(table, z).mean()
    return pd.DataFrame({r: g[r].groupby(z.set_index("n").day).mean() for r in RULES}).T.rename_axis("key").reset_index()


def by_place(table, d, z):
    """What each rule adds in points a year, and how much shallower it makes the deepest fall of 2017-26, by the number of rules that were on before it. Added after the results were seen."""
    whole = [4 * table.xs(on, axis=1, level=1).mean(axis=None) for on in (ALL, 0)]
    g, v, rows = 4 * gains(table, z).mean(), d[d.segment == FULL].set_index(["n", "on"]).mdd, []
    for n, order in zip(z.n, z.order):
        way = steps(order)
        rows += [dict(key=RULES[int(k)], before=i, gain=r52.points(g[RULES[int(k)], n], *whole), fall=v[n, way[i + 1]] - v[n, way[i]]) for i, k in enumerate(order)]
    g = pd.DataFrame(rows).groupby(["key", "before"])
    return g[["gain", "fall"]].mean().assign(sets=g.size()).loc[list(RULES)].reset_index()


def compared(d, s):
    """The short version less all seven rules, set by set."""
    x = s.merge(d[d.on == ALL], on=["who", "n", "segment"], suffixes=("", "_all"))
    x = x.assign(change=x.cagr - x.cagr_all, deeper=x.mdd - x.mdd_all, more=x.entries - x.entries_all)
    g = x.groupby(["who", "segment"], sort=False)
    return g[["cagr", "cagr_all", "mdd", "mdd_all", "change", "deeper", "more"]].median().assign(better=100 * g.change.apply(lambda v: (v > r61.EPS).mean())).reset_index()


def enough(t):
    """May the short version take the place of all seven in this group? The two conditions of round 52."""
    return r52.simpler(t)


def summarize():
    z, d, old = settings(), read("results"), {"electronics": r52.read("verdict_filled"), "others": r57.read("verdict").query("who == 'others'")}
    lines = pd.concat([usual(who) for who in WHO], ignore_index=True)
    save(lines, "stocks")
    v, days, places, tables = [], [], [], {}
    for who in WHO:
        tables[who], single = pd.read_pickle(CACHE / f"quarters_{who}.pkl"), lines[(lines.who == who) & (lines.period == "全部")].set_index("key")
        v.append(verdict(tables[who], d[d.who == who], single, z).assign(who=who))
        days.append(by_day(tables[who], z).assign(who=who))
        places.append(by_place(tables[who], d[d.who == who], z).assign(who=who))
    v = pd.concat(v, ignore_index=True)
    save(v, "verdict")
    save(pd.concat(days, ignore_index=True), "by_day")
    save(pd.concat(places, ignore_index=True), "by_place")
    now = v.set_index(["who", "key"])
    save(pd.DataFrame([dict(key=r, answer=together(now.verdict["electronics", r], now.verdict["others", r]), **{f"{c}_{who}": old[who].set_index("key")[c][r] for who in WHO for c in ("verdict", "gain", "contexts")}) for r in RULES]), "answers")
    sign = np.random.default_rng([SEED, 3]).choice([-1, 1], (FAKES, len(tables["others"])))
    worlds = {who: fake_labels(tables[who], pd.read_pickle(CACHE / f"evenings_{who}.pkl"), z, sign) for who in WHO}
    save(pd.concat([w[:40].rename_axis("world").reset_index().assign(who=who) for who, w in worlds.items()], ignore_index=True), "fake_worlds")
    a, b = (w.isin(GOOD) for w in worlds.values())
    save(pd.DataFrame(dict(key=RULES, electronics=[100 * a[r].mean() for r in RULES], others=[100 * b[r].mean() for r in RULES], both=[100 * (a[r] & b[r]).mean() for r in RULES])), "fake")
    save(whole(d, r60.benchmark()), "whole")
    return read("verdict"), read("answers"), read("whole"), read("fake"), read("by_day"), read("by_place")


def summarize_short():
    t = compared(read("results"), read("short_results"))
    save(t.assign(enough=[enough(t[t.who == w]) for w in t.who], rules="、".join(kept(read("verdict")))), "short")
    return (read("short"),)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["check", "all", "summary", "short"])
    p.add_argument("--workers", type=int, default=6)
    a = p.parse_args()
    for folder in (OUT, CACHE):
        folder.mkdir(parents=True, exist_ok=True)
    if a.stage == "check":
        with ProcessPoolExecutor(a.workers) as pool:
            save(pd.DataFrame(pool.map(again, [(who, k, on) for k in list(LABEL)[::-1] for who in WHO for on in SOME])), "same_as_before")
        print(read("same_as_before").groupby("who").gap.agg(["size", "max"]))
    elif a.stage == "all":
        everything(a.workers)
    else:
        if a.stage == "short":
            short(a.workers)
        for x in summarize() if a.stage == "summary" else summarize_short():
            print(x.round(2).to_string(index=False), "\n")
