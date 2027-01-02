"""Round 63. Margin buying surges: is the stock killed the next day, and does it pay to leave such stocks out or to sell them?
Questions, labels and gates were fixed first in research/lin_round63/design.md, one check was corrected in addendum.md before any return was looked at. Rules, settings and accounts are those of round 62; the database is only read, and nothing official changes."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round62 as r62

r61, r60, r57, r52 = r62.r61, r62.r60, r62.r57, r62.r52
b43 = r61.b43
FULL, LABEL, SPANS, ALL, NOW = r62.FULL, r62.LABEL, r62.SPANS, r62.ALL, r62.NOW
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round63"
CACHE = r57.CACHE.parent / "lin_round63"
GROUPS = dict(electronics="電子股", others="非電子股")
WHO = r61.WHO                                                              # Q and E2 in electronics, and the rules of Q outside
LEAST, SEED, FAKES, FEW = 500, 63, 1000, 10                                 # lots of margin before a change counts, seed, relabelled worlds, events a quarter needs
AFTER = (1, 5, 20, 40)                                                      # trading days after the next open
BINS = dict(today=(-7, -4, -2, 0, 2, 4, 7, 9.5), times=(.5, 1, 1.5, 2, 3, 5, 8), week=(-10, -5, 0, 5, 10, 20), month=(-10, 0, 10, 20, 40), times5=(.5, 1, 1.5, 2, 3), gap=(.5, 1, 2, 3, 5, 7))
# what happens, by how many percent, what is measured, and on which side of zero he puts it
CLAIMS = dict(killed=("surged", 10, "day", -1), fly=("washed", 10, "after_20", 1), switch=("sour", 15, "after_20", -1), shaky=("surged", 10, "shake", 1))
SAMPLE = dict(killed="opened high", switch="not up")                        # with whom the stocks are compared; all others with every stock of the evening
OTHER = dict(surged=(7, 15, 20), washed=(7, 15, 20), sour=(10, 20, 30))      # other sizes, only described
SKIPS, SELLS, RECENT = (7, 10, 15), (10, 15, 20), 120                       # sizes dealt to the 500 settings; days a stock counts as recently wanted
WAYS = dict(now="現行規則", skip="融資暴增不買", skip_random="隨便少買一樣多檔", sell="融資增加又不漲就賣", sell_random="隨便賣一樣多檔")
RULES = dict(skip="不買", sell="賣掉")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- the data ----------

def balances():
    """Margin balance in lots, days by stocks: our own table, and FinMind for companies that have left the exchange."""
    return pd.concat([pd.read_pickle(CACHE / f"{name}.pkl") for name in ("database", "delisted")]).pivot(index="day", columns="stock", values="balance")


def ago(x, k):
    """The table as it was k days earlier."""
    return np.vstack([np.full((k, x.shape[1]), np.nan), x[:-k]])


def margin(m, w):
    """Balance now, a day and five days ago, and whether the price has not risen in five days; all days by stocks."""
    now, close = w.reindex(index=m.days, columns=m.ids).to_numpy(float), m.b.c.ffill().to_numpy()
    with np.errstate(invalid="ignore"):
        return dict(now=now, before=ago(now, 1), week_before=ago(now, 5), flat=close <= ago(close, 5))


def cells(m, w):
    """One row for every stock that may be looked at on an evening: what is known by then, and what came after."""
    b, a = m.b, margin(m, w)
    last, amount = b.c.ffill(), b.amt.fillna(0)
    today, usual = 100 * (last / last.shift() - 1), amount.rolling(20).mean()
    known = dict(today=today, week=100 * (last / last.shift(5) - 1), month=100 * (last / last.shift(20) - 1), times=amount / usual.shift(), times5=amount.rolling(5).mean() / usual.shift(5),
                 size=np.log(usual.shift().where(lambda v: v > 0)), swing=today.abs().rolling(20, min_periods=10).mean().shift())
    after = dict(gap=100 * (b.o.shift(-1) / last - 1), day=100 * (b.c / b.o - 1).shift(-1), shake=today.abs().rolling(5).mean().shift(-5))
    t = np.arange(m.t0, len(m.days) - 1)
    pool = (m.member & (b.amt.rolling(20).mean() >= 20e6) & b.c.notna() & b.o.shift(-1).notna()).to_numpy()[t]
    for f in known.values():
        pool &= np.isfinite(f.to_numpy()[t])
    z = SimpleNamespace(days=m.days, t=t, pool=pool, o=m.arrays[0], sell=m.arrays[4], close=m.close)
    k, j = np.nonzero(pool)
    at = lambda f: np.asarray(f)[t[k], j]
    out = dict(k=k, j=j) | {n: at(v) for n, v in a.items() if n != "flat"} | {n: at(f) for n, f in (known | after).items()} | {f"after_{h}": r52.afterwards(z, h)[k, j] for h in AFTER}
    x = pd.DataFrame(out)
    x["below"] = np.where(x.day.isna(), np.nan, 100. * (x.day < 0))
    return x.assign(quarter=m.days[t[k]].to_period("Q").astype(str))


def raw(who, key):
    return r57.outside(key) if who == "others" else b43.market(key, b43.STEPS[-1])


def prepare(case):
    who, key = case
    m, w = raw(who, key), balances()
    cells(m, w).to_pickle(CACHE / f"cells_{who}_{key}.pkl")
    np.savez_compressed(CACHE / f"margin_{who}_{key}.npz", ids=np.array(m.ids, str), **margin(m, w))
    return case


# ---------- what happens ----------

def happened(a, kind, p):
    """Where the balance can be judged, and where it has changed by p percent. sour: more margin in five days and a price that did not rise."""
    now, base = a["now"], a["week_before"] if kind == "sour" else a["before"]
    with np.errstate(invalid="ignore"):
        ok = np.isfinite(now) & (base >= LEAST)
        return ok, ok & (100 * now <= (100 - p) * base if kind == "washed" else 100 * now >= (100 + p) * base)


def compared(x, kind, sample, what):
    """The rows of one comparison: the balance can be judged, the outcome is known, and the stock belongs to the sample."""
    ok = happened(x, kind, 0)[0] & x[what].notna()
    return x[ok & (x.gap > 0 if sample == "opened high" else x.week <= 0 if sample == "not up" else True)]


def controls(x, gap=False):
    """What else sets the stocks of an evening apart: today's change crossed with today's volume, the other groups, size and usual swing."""
    group = {k: np.digitize(x[k], BINS[k]) for k in ("today", "times", "week", "month", "times5", *(("gap",) if gap else ()))}
    group["today"] = group["today"] * (len(BINS["times"]) + 1) + group.pop("times")
    size, swing = (x[k].to_numpy() - x[k].mean() for k in ("size", "swing"))
    return np.column_stack([*(g[:, None] == np.unique(g) for g in group.values()), size, size ** 2, swing, swing ** 2]).astype(float)


def within(v, evening):
    """Every value less the average of its evening."""
    count = np.bincount(evening)
    total = np.stack([np.bincount(evening, c) for c in v.T], axis=1) if v.ndim == 2 else np.bincount(evening, v)
    return v - (total / (count[:, None] if v.ndim == 2 else count))[evening]


def basis(x, evening, gap):
    """Orthonormal columns that span the controls after the average of every evening is taken out."""
    c = within(controls(x, gap), evening)
    c = c / np.sqrt((c ** 2).sum(axis=0)).clip(1e-12)
    value, vector = np.linalg.eigh(c.T @ c)
    keep = value > 1e-9 * value[-1]
    return c @ vector[:, keep] / np.sqrt(value[keep])


def effect(rows, left, evening, u):
    """How much higher the outcome is where the event happened, all controls equal: the coefficient of the event in a regression with them and with every evening.
    rows: positions of the events, one world a line; left: the outcome once evenings and controls are taken out."""
    many, days = len(rows), evening.max() + 1
    each = np.bincount((np.arange(many)[:, None] * days + evening[rows]).ravel(), minlength=many * days).reshape(many, days)
    return left[rows].sum(axis=1) / (rows.shape[1] - (each ** 2 / np.bincount(evening)).sum(axis=1) - (u[rows].sum(axis=1) ** 2).sum(axis=1))


def dealt(flag, cell, many, rng):
    """Positions of the events when they are dealt again among the stocks of the quarter with the same change and volume; one world a line."""
    out = []
    for c in np.unique(cell[flag]):
        at, events = np.flatnonzero(cell == c), int((flag & (cell == c)).sum())
        out.append(at[np.argpartition(rng.random((many, len(at))), events - 1, axis=1)[:, :events]])
    return np.hstack(out)


def comparisons():
    """Every comparison of the first part: name, event, percent, sample, outcome, and whether it belongs to a claim."""
    out = [(c, kind, p, SAMPLE.get(c, "all"), what, True) for c, (kind, p, what, _) in CLAIMS.items()]
    out += [(c, kind, q, SAMPLE.get(c, "all"), what, False) for c, (kind, p, what, _) in CLAIMS.items() for q in OTHER[kind]]
    out += [("chance", "surged", p, "opened high", "below", False) for p in (10, *OTHER["surged"])]
    out += [("opening", "surged", 10, "all", "gap", False)]
    return out + [("path", kind, p, "not up" if kind == "sour" else "all", f"after_{h}", False) for kind, p in (("surged", 10), ("washed", 10), ("sour", 15)) for h in AFTER]


def study(case):
    """Quarter by quarter, one group of companies on one span: every comparison, and the claims with the event dealt at random."""
    who, key = case
    x, rows, luck = pd.read_pickle(CACHE / f"cells_{who}_{key}.pkl"), [], []
    todo = pd.DataFrame(comparisons(), columns=["name", "kind", "size", "sample", "what", "claim"])
    todo["base"] = np.where(todo.kind == "sour", "week", "day")
    for (sample, what, _), jobs in todo.groupby(["sample", "what", "base"], sort=False):
        d = compared(x, jobs.kind.iloc[0], sample, what)
        for quarter, g in d.groupby("quarter"):
            evening, y = pd.factorize(g.k)[0], g[what].to_numpy()
            u, left = basis(g, evening, sample == "opened high"), within(y, evening)
            left = left - u @ (u.T @ left)
            for j in jobs.itertuples():
                flag = happened(g, j.kind, j.size)[1].to_numpy()
                if flag.sum() < FEW:
                    continue
                rows.append(dict(who=who, name=j.name, kind=j.kind, size=j.size, what=what, quarter=quarter, events=int(flag.sum()), stocks=len(g), value=float(effect(np.flatnonzero(flag)[None], left, evening, u)[0]), mean=y[flag].mean()))
                if j.claim:
                    cell = np.digitize(g.today, BINS["today"]) * 10 + np.digitize(g.times, BINS["times"])
                    rng = np.random.default_rng([SEED, 1, list(GROUPS).index(who), list(CLAIMS).index(j.name), int(quarter[:4]), int(quarter[-1])])
                    luck.append(dict(who=who, name=j.name, quarter=quarter, value=np.concatenate([effect(dealt(flag, cell, 100, rng), left, evening, u) for _ in range(FAKES // 100)])))
    return pd.DataFrame(rows), luck


# ---------- was he right? ----------

def spread(v):
    """Mean of the quarters and its 99% range; along the first axis."""
    v = np.asarray(v, float)
    n, mean = len(v), v.mean(axis=0)
    k = r52.r41.p.quantile(n - 1, r52.LEVEL) * v.std(axis=0, ddof=1) / np.sqrt(n)
    return mean, mean - k, mean + k


def side(low, high, sign):
    """Does the whole range lie where he says?"""
    a, b = (low, high) if sign > 0 else (-high, -low)
    return "對" if a > 0 else "反" if b < 0 else "看不出來"


def answer(inside, outside):
    """Both groups together."""
    if inside == outside:
        return dict(對="說對了", 反="說反了").get(inside, "看不出來")
    return "只在電子股對" if (inside, outside) == ("對", "看不出來") else "只在非電子股對" if (inside, outside) == ("看不出來", "對") else "看不出來"


def summed(q):
    """One line for every comparison and group, over all quarters and by period."""
    rows = []
    for (who, name, kind, size, what), g in q.groupby(["who", "name", "kind", "size", "what"], sort=False):
        for p, v in [("全部", g), *g.groupby(r52.span_of(g.quarter))]:
            mean, low, high = spread(v.value)
            rows.append(dict(who=who, name=name, kind=kind, size=size, what=what, period=p, quarters=len(v), events=int(v.events.sum()), mean=v["mean"].mean(), like=(v["mean"] - v.value).mean(), value=mean, low=low, high=high))
    return pd.DataFrame(rows)


def judged(s):
    """The four claims in both groups."""
    x = s[s.name.isin(CLAIMS) & (s.period == "全部")]
    x = x[[p == CLAIMS[c][1] for c, p in zip(x.name, x["size"])]]
    return x.assign(side=[side(a, b, CLAIMS[c][3]) for c, a, b in zip(x.name, x.low, x.high)]).drop(columns="period")


def answers(j):
    x = j.set_index(["name", "who"]).side
    return pd.DataFrame([dict(claim=c, **{who: x[c, who] for who in GROUPS}, answer=answer(*(x[c, who] for who in GROUPS))) for c in CLAIMS])


def by_luck(luck):
    """How often every claim would have been right, or right in both groups, if the event had been dealt at random."""
    rows = []
    for c, (*_, sign) in CLAIMS.items():
        good = {}
        for who in GROUPS:
            _, low, high = spread(np.stack([r["value"] for r in luck if (r["who"], r["name"]) == (who, c)]))
            good[who] = low > 0 if sign > 0 else high < 0
        rows.append(dict(claim=c, **{who: 100 * v.mean() for who, v in good.items()}, both=100 * np.logical_and(*good.values()).mean()))
    return pd.DataFrame(rows)


# ---------- the six surges he named ----------

NAMED = (("1802", "2026-12-11"), ("1802", "2026-12-14"), ("2454", "2026-11-23"), ("1815", "2026-11-02"), ("2303", "2026-11-24"), ("3105", "2026-11-02"))


def named():
    """What the margin balance did on the days he called a surge, and the price on the next day."""
    w, rows = balances(), []
    for who in GROUPS:
        m = raw(who, FULL)
        for s, day in NAMED:
            if s in m.ids:
                i, j = m.days.get_loc(day), list(m.ids).index(s)
                now, before, c, o = w.at[m.days[i], s], w.at[m.days[i - 1], s], m.b.c.to_numpy()[:, j], m.b.o.to_numpy()[:, j]
                rows.append(dict(day=m.days[i], stock=s, name=m.names[j], before=before, now=now, change=100 * (now / before - 1), price=100 * (c[i] / c[i - 1] - 1), gap=100 * (o[i + 1] / c[i] - 1), after=100 * (c[i + 1] / o[i + 1] - 1)))
    return pd.DataFrame(rows).sort_values(["day", "stock"])


# ---------- accounts ----------

def settings():
    """The 500 settings of round 62; the sizes of a surge are dealt to them evenly and at random."""
    z, rng = r62.settings(), np.random.default_rng([SEED, 2])
    deal = lambda v: np.array(v)[rng.permutation(np.arange(len(z)) % len(v))]
    return z.assign(skip=deal(SKIPS), sell=deal(SELLS))


def flags(who, key):
    with np.load(CACHE / f"margin_{'others' if who == 'others' else 'electronics'}_{key}.npz") as f:
        return {k: f[k] for k in f.files}


def drawn(on, many, days, *seed):
    """As many cells a day as `many` says, at random from those of `on`."""
    out = np.zeros(on.shape, bool)
    for d in np.flatnonzero(many):
        u = np.random.default_rng([SEED, *seed, days[d].toordinal()]).random(on.shape[1])
        out[d, np.argsort(np.where(on[d], u, 2), kind="stable")[:many[d]]] = True
    return out


def left_out(z, a, p, n):
    """Wanted stocks whose margin balance surged that day, and as many wanted stocks at random; n: number of the setting, every one draws for itself."""
    on = r61.wanted(z)
    surged = on & happened(a, "surged", p)[1][z.t]
    return surged, drawn(on, surged.sum(axis=1), z.days[z.t], 3, n)


def alarms(z, a, p, n):
    """Days on which a stock has to go because its margin grew while its price did not, and as many recently wanted stocks whose price did not rise either, at random."""
    on = np.zeros(a["flat"].shape, int)
    on[z.t] = r61.wanted(z)
    total = np.cumsum(on, axis=0)
    recent = total - np.vstack([np.zeros((RECENT, on.shape[1]), int), total[:-RECENT]]) > 0
    alarm = happened(a, "sour", p)[1] & a["flat"]
    return alarm, drawn(recent & a["flat"], (alarm & recent).sum(axis=1), z.days, 4, n)


def by_alarm(log, alarm):
    """Percent of all sales that happened on the morning after an alarm."""
    sold, stock = (np.concatenate([x[k] for x in log]) for k in (0, 2))
    done = sold < len(alarm)
    return 100 * float(alarm[sold[done] - 1, stock[done]].mean())


def played(z, x, alarm=None, log=None):
    return r52.accounts(z, ALL, r62.N, slots=x["slots"], hold=x["hold"], loss=x["stop"] / 100, fall=x["trail"] / 100, numbers=r62.lots, log=log, alarm=alarm)


def trial(case):
    """Some settings of one group on one span: the two new rules, each with its random twin; and today's rules where round 62 has not played them."""
    who, key, rows, now = case
    a, out, grown = flags(who, key), [], {}
    for x in rows:
        z = r61.market(who, key, x, r61.DAYS[x["day"]])
        assert (z.ids == a["ids"]).all()
        surged, some = left_out(z, a, x["skip"], x["n"])
        alarm, any_day = alarms(z, a, x["sell"], x["n"])
        for way, m, bell in (*((("now", z, None),) if now else ()), ("skip", r57.narrowed(z, ~surged), None), ("skip_random", r57.narrowed(z, ~some), None), ("sell", z, alarm), ("sell_random", z, any_day)):
            log = []
            equity, bought = played(m, x, bell, log)
            out.append(r52.measure(m, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index()
                       .assign(who=who, way=way, n=x["n"], account=key, wanted=int(r61.wanted(z).sum()), out=int((surged if way == "skip" else some).sum()) if way.startswith("skip") else 0, alarm=0. if bell is None else by_alarm(log, bell)))
            grown[way, x["n"]] = r52.quarters(m, equity)
    return pd.concat(out, ignore_index=True), who, key, pd.DataFrame(grown)


def parts(step):
    """Today's rules were played in round 62 for Q and outside electronics; ten settings of them are played again as a check."""
    rows = settings().to_dict("records")
    whole = [(who, k, rows[a:a + step], who == "E2") for k in list(LABEL)[::-1] for who in WHO for a in range(0, len(rows), step)]
    return whole + [(who, k, rows[:10], None) for k in LABEL for who in ("Q", "others")]


def check(case):
    """Today's rules once more against the stored results of round 62."""
    who, key, rows, _ = case
    out = [r52.measure(z, *played(z, x)).groupby("segment")[["cagr", "mdd", "entries"]].median().assign(n=x["n"]) for x in rows for z in [r61.market(who, key, x, r61.DAYS[x["day"]])]]
    x = pd.concat(out).reset_index().merge(old_accounts().query("who == @who"), on=["n", "segment"], suffixes=("", "_old"))
    return dict(who=who, account=key, runs=len(x), gap=float(np.max([(x[k] - x[f"{k}_old"]).abs().max() for k in ("cagr", "mdd", "entries")])))


def work(case):
    return check(case) if case[3] is None else trial(case)


def everything(workers, step=5):
    save(settings()[["n", "day", "skip", "sell"]], "settings")
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(work, parts(step), chunksize=1))
    save(pd.DataFrame([r for r in done if isinstance(r, dict)]), "same_as_62")
    done = [r for r in done if not isinstance(r, dict)]
    save(pd.concat([r[0] for r in done], ignore_index=True), "results")
    for who in WHO:
        pd.concat([pd.concat([r[3] for r in done if r[1:3] == (who, k)], axis=1).sort_index(axis=1) for k in LABEL]).to_pickle(CACHE / f"quarters_{who}.pkl")


# ---------- are the rules any good? ----------

def old_accounts():
    """All seven rules in round 62, under the names of this round."""
    d = r62.read("results").query("on == @ALL")
    return d.assign(who=d.who.map({v: k for k, v in dict(Q="electronics", others="others").items()}), way="now")[["who", "way", "n", "segment", "cagr", "mdd", "entries"]]


def accounts():
    return pd.concat([read("results"), old_accounts()], ignore_index=True)


def against(d, way, base="now"):
    """One way less another, setting by setting."""
    x = d[d.way.isin([way, base])].pivot(index=["who", "n", "segment"], columns="way", values=["cagr", "mdd", "entries"])
    return pd.DataFrame({k: x[k][way] - x[k][base] for k in ("cagr", "mdd", "entries")}).reset_index()


def growth(who):
    """Growth quarter by quarter of every way and setting; today's rules of Q and outside electronics come from round 62."""
    q = pd.read_pickle(CACHE / f"quarters_{who}.pkl")
    if who == "E2":
        return q
    old = pd.read_pickle(r62.CACHE / f"quarters_{'others' if who == 'others' else 'electronics'}.pkl").xs(ALL, axis=1, level=1)
    return pd.concat([q, pd.concat({"now": old}, axis=1)], axis=1)


def yearly():
    """Mean log growth of all settings, year by year, in percent."""
    out = []
    for who in WHO:
        g = growth(who).T.groupby(level=0).mean().T
        g = 100 * g.groupby(g.index.str[:4]).sum()
        out.append(g[list(WAYS)].rename_axis("year").reset_index().assign(who=who))
    return pd.concat(out, ignore_index=True)


def gates(d, y):
    """The six conditions for both rules in both rule sets."""
    rows = []
    for rule in RULES:
        a, twin = against(d, rule), against(d, rule, f"{rule}_random")
        middle, over = a.groupby(["who", "segment"])[["cagr", "mdd"]].median(), twin.groupby(["who", "segment"]).cagr.median()
        for who in ("Q", "E2"):
            x, g = a[(a.who == who) & (a.segment == FULL)].cagr, y[y.who == who]
            p = r61.flipped(g[rule] - g.now)
            values = (("大多數數字都賺更多", 100 * float((x > r61.EPS).mean()), lambda v: v >= r61.SHARE), ("三個時期都沒有少賺", min(middle.cagr[who, s] for s in SPANS), lambda v: v >= -r61.EPS),
                      ("回檔沒有變深", min(middle.mdd[who, s] for s in SPANS), lambda v: v >= -r61.DEEPER - r61.EPS), ("不是碰巧", 100 * p, lambda v: v < 100 * r61.SURE),
                      ("換一群股票也有用", min(middle.cagr["others", s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS), ("贏過隨便挑", min(over[who, s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS))
            rows += [dict(rule=rule, who=who, gate=gate, value=v, passed=bool(ok(v))) for gate, v, ok in values]
    return pd.DataFrame(rows)


def middles(d):
    """The middle difference of every rule from today's rules and from its random twin, and the percent of settings that are better."""
    out = []
    for rule in RULES:
        for way, base in ((rule, "now"), (f"{rule}_random", "now"), (rule, f"{rule}_random")):
            a = against(d, way, base)
            g = a.groupby(["who", "segment"], sort=False)
            out.append(g[["cagr", "mdd", "entries"]].median().assign(better=100 * g.cagr.apply(lambda v: (v > r61.EPS).mean())).reset_index().assign(way=way, base=base))
    return pd.concat(out, ignore_index=True)


def by_size(d, z):
    """The same difference by the size of the surge that was dealt to the setting."""
    return pd.concat([against(d, rule).merge(z[["n", rule]], on="n").groupby(["who", "segment", rule]).cagr.median().reset_index().rename(columns={rule: "size"}).assign(rule=rule) for rule in RULES], ignore_index=True)


def touched(d):
    """How much the rules change: percent of the wanted stocks that are not bought, percent of the sales on an alarm."""
    x = d[d.way != "now"].drop_duplicates(["who", "way", "n", "account"])
    return x.assign(left=100 * x["out"] / x.wanted).groupby(["who", "way", "account"], sort=False)[["wanted", "left", "alarm"]].mean().reset_index()


# ---------- summary ----------

def first(workers):
    with ProcessPoolExecutor(min(workers, 4)) as pool:
        done = list(pool.map(study, [(who, k) for who in GROUPS for k in LABEL]))
    q = pd.concat([r[0] for r in done], ignore_index=True)
    save(q, "quarters")
    s = summed(q)
    j = judged(s)
    save(s, "comparisons")
    save(j, "claims")
    save(answers(j), "answers")
    save(by_luck([r for _, some in done for r in some]), "fake")
    save(named(), "named")
    return read("claims"), read("answers"), read("fake"), read("named")


def second():
    d, y = accounts(), yearly()
    save(y, "years")
    save(gates(d, y), "gates")
    save(middles(d), "against")
    save(by_size(d, settings()), "by_size")
    save(touched(read("results")), "touched")
    return read("gates"), read("against"), read("touched"), read("same_as_62")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["prepare", "claims", "accounts", "summary"])
    p.add_argument("--workers", type=int, default=2)
    a = p.parse_args()
    for folder in (OUT, CACHE):
        folder.mkdir(parents=True, exist_ok=True)
    if a.stage == "prepare":
        with ProcessPoolExecutor(min(a.workers, 4)) as pool:
            print(list(pool.map(prepare, [(who, k) for who in GROUPS for k in LABEL])))
    elif a.stage == "accounts":
        everything(a.workers)
    else:
        for x in first(a.workers) if a.stage == "claims" else second():
            print(x.round(3).to_string(index=False), "\n")
