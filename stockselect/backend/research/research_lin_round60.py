"""Round 60. Do the two rule sets still work when every number we chose ourselves is changed at the same time?
Numbers, questions and labels were fixed first in research/lin_round60/design.md. Rules and accounts are those of round 52 on the corrected data of round 53; no database writes, and nothing official changes."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round59 as r59

r52, r57, r58, b43 = r59.r52, r59.r57, r59.r58, r59.b43
FULL, LABEL, SPANS, ALL, STRATEGIES = r59.FULL, r59.LABEL, r59.SPANS, r59.ALL, r59.STRATEGIES
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round60"
CACHE = r57.CACHE.parent / "lin_round60"
NUMBERS = dict(day=(0, 1, 2, 3, 4), weeks=(8, 10, 12, 15, 18), line=(30, 40, 50, 60, 70), amount=(10, 15, 20, 30, 40), growth=(10, 15, 20, 25, 30), traits=(1, 2, 3), foreign=(1, 2, 3, 4, 5),
               high=(12, 18, 24, 30, 36), market=(40, 50, 60, 70, 80), stop=(10, 15, 20, 25, 30), trail=(10, 12, 15, 18, 22), slots=(6, 8, 10, 12, 15))
NOW = dict(day=3, weeks=12, line=50, amount=20, growth=20, traits=2, foreign=3, high=24, market=60, stop=20, trail=15, slots=10)       # amount in millions, growth, stop and trail in percent
ONLY_Q = ("traits", "foreign", "high")                                    # numbers the official strategy does not use
SMALL, LARGE, N, MANY, SEED = 500, 1000, 200, 1000, 60                    # settings with small and with large changes; orderings each; orderings when one number changes alone
LUCKY, SOME_LUCK, FIRM, HALF, BEST, WORTH = 90, 75, 90, 50, 100, 1.        # lines of the three answers, fixed in the design
TESTS = (("2012-16", FULL), ("2017-23", "2024-26"))                       # choose on the first span, look at the second
SHUFFLES, SPLITS, LEAST = 1000, 500, 24                                   # shuffled links, random halves of the years, months of revenue a record needs
TIE = 1 + 1e-12                                                           # equal prices can differ in the last digit once they are adjusted for dividends


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- the settings, drawn before anything is computed ----------

def settings():
    """Setting 0 is today's; then the small changes, every number at most one choice away; then the large ones, every number any of its choices."""
    rng, rows = np.random.default_rng([SEED, 1]), [dict(kind="now") | NOW]
    for _ in range(SMALL):
        rows.append(dict(kind="small") | {k: v[v.index(NOW[k]) + (0 if k == "traits" else int(rng.integers(-1, 2)))] for k, v in NUMBERS.items()})
    for _ in range(LARGE):
        rows.append(dict(kind="large") | {k: v[int(rng.integers(len(v)))] for k, v in NUMBERS.items()})
    return pd.DataFrame(rows).rename_axis("n").reset_index()


def singles():
    """Today's numbers with one of them changed."""
    return [(k, v) for k, options in NUMBERS.items() for v in options if v != NOW[k]]


# ---------- what every choice lets through, day by day ----------

def record(now, ago, months):
    """Is the revenue of a month above that of all `months` before? As in round 43, revenue before 2013 is first put on the consolidated basis with what was published by then.
    Of more than 24 months those that are known count, as long as the last 24 are."""
    first, v, w, out = now.index.get_loc(b43.CHANGE), now.to_numpy(float), ago.to_numpy(float), np.zeros(now.shape, bool)
    need = min(months, LEAST)
    for k in range(need, len(v)):
        a = max(0, k - months)
        past, old = v[a:k].copy(), np.arange(a, k) < first
        if k >= first and old.any():
            to = min(k, first + 11)                                       # months of 2013 that are out, against the same months of 2012
            new, was = w[first:to + 1], v[first - 12:to - 11]
            both = np.isfinite(new) & np.isfinite(was)
            with np.errstate(invalid="ignore", divide="ignore"):
                past[old] *= np.where(both, new, 0).sum(axis=0) / np.where(both, was, 0).sum(axis=0)
            if k >= first + 12:                                           # a whole year is out: the real figures take the place of the estimate
                at = np.arange(max(a, first - 12), first)
                past[at - a] = w[at + 12]
        known = np.isfinite(past)
        top = np.where(known, past, -np.inf).max(axis=0)
        with np.errstate(invalid="ignore"):
            out[k] = known[-need:].all(axis=0) & (v[k] > top)
    return pd.DataFrame(out, now.index, now.columns)


def regime(b, tw, member, days):
    """Entry and exit condition of the market as in round 43, with averages over another number of days."""
    above = tw > tw.rolling(days, min_periods=round(days * 2 / 3)).mean()
    liquid = b.amt.rolling(20).mean() >= 20e6
    ret = b.c.pct_change(fill_method=None).where(liquid.shift(1, fill_value=False) & member)
    index = (1 + ret.mean(axis=1).fillna(0)).cumprod()
    return above.to_numpy(), (~above & ~(index > index.rolling(days).mean())).to_numpy()


def seen(m, sales):
    """Marks of every choice on every day on which an account could buy the next morning."""
    b, c, t = m.b, m.b.c.to_numpy(), np.arange(m.t0, len(m.days) - 1)
    days = m.days[t]
    opening = np.array([b.o.loc[d - pd.Timedelta(days=d.weekday()):d].bfill().iloc[0].to_numpy() for d in days])
    sunday = days + pd.to_timedelta(6 - days.weekday, unit="D")
    amount, run, going = b.amt.rolling(20).mean().to_numpy()[t], np.zeros(c[t].shape, np.int8), True
    for back in range(1, max(NUMBERS["foreign"]) + 1):
        going = going & (m.flow[t - back] > 0)
        run += going
    out = dict(t=t, base=m.member[t] & np.isfinite(c[t]) & m.arrays[3][t + 1], rises=c[t] > opening, score=r52.quality(m, t, opening).astype(np.int8), run=run)
    out |= {f"amount_{x}": amount >= x * 1e6 for x in NUMBERS["amount"]}
    out |= {f"growth_{x}": (m.y[t] > 0) & (m.y3[t] >= x) for x in NUMBERS["growth"]}
    for x in NUMBERS["line"]:
        line = b.c.rolling(x).mean().to_numpy()[t]
        out |= {f"line_known_{x}": np.isfinite(line), f"line_{x}": c[t] > line}
    for x in NUMBERS["weeks"]:
        top = r52.ceiling(b, x).reindex(sunday).to_numpy()
        out |= {f"weeks_known_{x}": np.isfinite(top), f"weeks_{x}": c[t] > top * TIE}
    month = [b43.g.sales_month(d) for d in days]
    out |= {f"high_{x}": record(sales.now, sales.ago, x).reindex(index=month, columns=m.ids).fillna(False).to_numpy(bool) for x in NUMBERS["high"]}
    for x in NUMBERS["market"]:
        out[f"above_{x}"], out[f"bear_{x}"] = regime(b, m.tw, m.member, x)
    return out


def prepare(key):
    np.savez_compressed(CACHE / f"marks_{key}.npz", **seen(b43.market(key, b43.STEPS[-1]), b43.load(key).sales))
    return key


@lru_cache(maxsize=2)
def marks(key):
    with np.load(CACHE / f"marks_{key}.npz") as f:
        return {k: f[k] for k in f.files}


def view(m, a, x, on):
    """The market m as the accounts want it: its marks a seen with the numbers x, on the evenings `on`."""
    of = lambda name, value=None: a[name if value is None else f"{name}_{value}"][on]
    pool = of("base") & of("amount", x["amount"]) & of("line_known", x["line"]) & of("weeks_known", x["weeks"])
    foreign, high = of("run") >= x["foreign"], of("high", x["high"])
    return SimpleNamespace(**vars(m) | dict(t=a["t"][on], pool=pool, breakout=pool & of("line", x["line"]) & of("weeks", x["weeks"]) & of("rises"), revenue=pool & of("growth", x["growth"]), pattern=pool & (of("score") >= x["traits"]),
                                            foreign=foreign, high=high, tier=foreign.astype(int) + (foreign & high), above=a[f"above_{x['market']}"], bear=a[f"bear_{x['market']}"]))


def market(rule, key, x):
    """The market of a rule set in electronics, looked at once a week."""
    m, a = r57.load("electronics", key), marks(key)
    z = view(m, a, x, m.days[a["t"]].weekday == x["day"])
    return r52.official(z) if rule == "E2" else z


# ---------- accounts ----------

def played(m, x, n, log=None):
    """n accounts in the market m with the exits and the number of slots of x."""
    return r52.accounts(m, ALL, n, slots=x["slots"], loss=x["stop"] / 100, fall=x["trail"] / 100, log=log)


def run(rule, key, x, n, log=None):
    m = market(rule, key, x)
    return m, *played(m, x, n, log)


def earned(log, stocks, slots, n):
    """What every stock added to the average account, in percent of the account when each slot is an equal part of it; nothing compounded."""
    j, ret = (np.concatenate([x[k] for x in log]) for k in (2, 4))
    return 100 * np.bincount(j, ret, stocks) / slots / n


def trial(case):
    """Some settings of one rule set on one span: the middle account of every stretch, the growth quarter by quarter, and what every stock added."""
    rule, key, rows = case
    out, grown, gained = [], {}, {}
    for x in rows:
        log = []
        m, equity, bought = run(rule, key, x, N, log)
        out.append(r52.measure(m, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index().assign(rule=rule, n=x["n"]))
        grown[x["n"]] = r52.quarters(m, equity)
        gained[x["n"]] = earned(log, len(m.ids), x["slots"], N)
    return pd.concat(out), rule, key, pd.DataFrame(grown), pd.DataFrame(gained, index=m.ids)


def alone(case):
    """One number changed, the others as they are; 1,000 orderings."""
    rule, key, name, value = case
    m, equity, bought = run(rule, key, NOW | {name: value}, MANY)
    return r52.measure(m, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index().assign(rule=rule, number=name, value=value)


# ---------- answers ----------

def beaten(x, value):
    """Percent of the settings that a value beats."""
    return 100 * float((np.asarray(x) < value - 1e-8).mean())


def first_answer(percent):
    return "剛好挑到好數字" if percent >= LUCKY else "有一點運氣" if percent >= SOME_LUCK else "看不出運氣"


def second_answer(percent):
    return "不靠特定數字" if percent >= FIRM else "看數字" if percent >= HALF else "靠數字"


def picked(past, later, best=BEST):
    """What the settings that were best in the past did later, against all of them; and how much better they had been."""
    past, later = np.asarray(past, float), np.asarray(later, float)
    top = np.argsort(-past, kind="stable")[:best]
    return dict(before=past[top].mean() - past.mean(), after=later[top].mean() - later.mean(), place=100 * float(np.mean([(later < v).mean() for v in later[top]])), first=beaten(later, later[top[0]]))


def third_answer(gains):
    if min(gains) > 0 and np.mean(gains) >= WORTH:
        return "挑數字有用"
    return "反而更差" if max(gains) < 0 else "沒有用"


def wide(d, kind, value="cagr"):
    """Settings of one kind in rows, rule sets and stretches in columns."""
    return d[d.kind == kind].pivot(index="n", columns=["rule", "segment"], values=value)


def chosen(d):
    """The four tests of the third question."""
    x = wide(d, "large")
    return pd.DataFrame([dict(rule=rule, past=a, later=b) | picked(x[rule, a], x[rule, b]) for rule in STRATEGIES for a, b in TESTS])


def spread(d, etf):
    """Where today's setting stands and what the others did, per rule set, kind and stretch."""
    rows, now = [], d[d.kind == "now"].set_index(["rule", "segment"])
    for rule in STRATEGIES:
        for kind in ("small", "large"):
            x, deep, many = (wide(d, kind, v)[rule] for v in ("cagr", "mdd", "entries"))
            for s in x:
                a = now.loc[(rule, s)]
                rows.append(dict(rule=rule, kind=kind, segment=s, now=a.cagr, place=beaten(x[s], a.cagr), middle=x[s].median(), low=x[s].quantile(.05), high=x[s].quantile(.95), worst=x[s].min(), best=x[s].max(),
                                 etf=etf.cagr[s], ahead=100 * (x[s] > etf.cagr[s]).mean(), now_mdd=a.mdd, middle_mdd=deep[s].median(), deepest=deep[s].min(), etf_mdd=etf.mdd[s], calmer=100 * (deep[s] > etf.mdd[s]).mean(),
                                 now_entries=a.entries, middle_entries=many[s].median()))
    return pd.DataFrame(rows)


def always(d, etf):
    """Percent of the settings that beat 0050 in each of the three periods."""
    return {(rule, kind): 100 * float((wide(d, kind)[rule][list(SPANS)] > etf.cagr[list(SPANS)]).all(axis=1).mean()) for rule in STRATEGIES for kind in ("small", "large")}


# ---------- description only ----------

def by_choice(d, z):
    """Average return of the large changes with each choice of each number."""
    x, rows = wide(d, "large"), []
    s = z.set_index("n").loc[x.index]
    for rule in STRATEGIES:
        for k in NUMBERS:
            if rule == "Q" or k not in ONLY_Q:
                g = x[rule].groupby(s[k].to_numpy())
                rows += [dict(rule=rule, number=k, value=v, settings=int((s[k] == v).sum()), **{p: g.mean().loc[v, p] for p in x[rule]}) for v in NUMBERS[k]]
    return pd.DataFrame(rows)


def weight(d, z):
    """How much of the differences between the large changes each number explains by itself, and the distance between its best and worst choice."""
    x, rows = wide(d, "large"), []
    s = z.set_index("n").loc[x.index]
    for rule in STRATEGIES:
        for k in NUMBERS:
            if rule == "Q" or k not in ONLY_Q:
                for p in x[rule]:
                    y = x[rule, p]
                    g = y.groupby(s[k].to_numpy())
                    rows.append(dict(rule=rule, number=k, segment=p, explains=100 * float((g.transform("mean") - y.mean()).pow(2).sum() / (y - y.mean()).pow(2).sum()), apart=g.mean().max() - g.mean().min(), trend=float(np.polyfit(range(len(NUMBERS[k])), g.mean(), 1)[0])))
    return pd.DataFrame(rows)


def grown(rule):
    """Log growth of the average account, quarters in rows and settings in columns."""
    return pd.concat([pd.read_pickle(CACHE / f"quarters_{rule}_{k}.pkl") for k in LABEL])


def halves(q, rng, splits=SPLITS, best=BEST):
    """Choose on a random half of the years, look at the other half. q: log growth, quarters by settings. In points of log growth a year."""
    year = q.groupby(q.index.str[:4]).sum()
    rows = []
    for n in range(splits):
        a = rng.permutation(len(year)) < len(year) // 2 + int(rng.integers(2)) * (len(year) % 2)
        rows.append(dict(split=n, years=int(a.sum())) | {k: 100 * v if k in ("before", "after") else v for k, v in picked(year[a].mean(), year[~a].mean(), best).items()})
    return pd.DataFrame(rows)


def years(q, small):
    """Growth of today's setting and of the average small change, year by year, in percent."""
    y = q.groupby(q.index.str[:4]).sum()
    f = lambda x: 100 * (np.exp(x) - 1)
    return pd.DataFrame(dict(year=y.index, now=f(y[0]).to_numpy(), small=f(y[small].mean(axis=1)).to_numpy(), extra=100 * (y[0] - y[small].mean(axis=1)).to_numpy(), place=[beaten(v[small], v[0]) for _, v in y.iterrows()]))


def stocks(rule, small):
    """What every stock added to the account with today's setting and with the small changes."""
    out = []
    for k in LABEL:
        g, m = pd.read_pickle(CACHE / f"stocks_{rule}_{k}.pkl"), r57.load("electronics", k)
        out.append(pd.DataFrame(dict(rule=rule, account=k, stock=g.index, name=m.names, now=g[0].to_numpy(), small=g[small].mean(axis=1).to_numpy())).assign(extra=lambda x: x.now - x.small))
    return pd.concat(out).query("now != 0 or small != 0")


def benchmark():
    """0050 with dividends: yearly return and deepest fall of every stretch."""
    return r52.read("etf").set_index("segment").set_axis(["cagr", "mdd"], axis=1)


def summarize():
    z, etf = read("settings"), benchmark()
    d = read("results").merge(z[["n", "kind"]], on="n")
    s, c, both = spread(d, etf), chosen(d), always(d, etf)
    s["always"] = [both[r, k] for r, k in zip(s.rule, s.kind)]
    save(s, "spread")
    save(c, "chosen")
    row = s[s.segment == FULL].set_index(["rule", "kind"])
    a = pd.DataFrame([dict(rule=rule, place=row.place[rule, "small"], first=first_answer(row.place[rule, "small"]), expect=row.middle[rule, "small"], ahead=row.ahead[rule, "large"], second=second_answer(row.ahead[rule, "large"]),
                           gain=c.after.mean(), third=third_answer(list(c.after))) for rule in STRATEGIES])
    save(a, "answers")
    save(by_choice(d, z), "by_choice")
    save(weight(d, z), "weight")
    small, large = (z.n[z.kind == k].to_numpy() for k in ("small", "large"))
    save(pd.concat([halves(grown(rule)[large], np.random.default_rng([SEED, 3, k])).assign(rule=rule) for k, rule in enumerate(STRATEGIES)]), "halves")
    save(pd.concat([years(grown(rule), small).assign(rule=rule) for rule in STRATEGIES]), "years")
    save(pd.concat([stocks(rule, small) for rule in STRATEGIES]), "stocks")
    return s, c, a


# ---------- added after the results were known; description only ----------

FIXED = dict(free=(), day=("day",), both=("day", "trail"))                # numbers that are held fixed while the best settings are chosen


def inside(past, later, group, best=BEST / LARGE):
    """The best tenth of every group by its past, against the average of its own group."""
    top = past.groupby(group).rank(ascending=False, pct=True) <= best
    of = lambda v: float((v - v.groupby(group).transform("mean"))[top].mean())
    return dict(settings=int(top.sum()), before=of(past), after=of(later))


def held(d, z):
    """The third question once more with the two most important numbers held fixed: does choosing the others help?"""
    x = wide(d, "large")
    s, rows = z.set_index("n").loc[x.index], []
    for name, keys in FIXED.items():
        group = pd.Series(list(zip(*(s[k] for k in keys))) if keys else 0, x.index)
        rows += [dict(fixed=name, rule=rule, past=a, later=b) | inside(x[rule, a], x[rule, b], group) for rule in STRATEGIES for a, b in TESTS]
    return pd.DataFrame(rows)


def by_day(d, z, etf):
    """The small changes by the day of the week on which they look, and where today's setting stands among them."""
    x, now = wide(d, "small"), d[d.kind == "now"].set_index(["rule", "segment"]).cagr
    day = z.set_index("n").loc[x.index].day
    return pd.DataFrame([dict(rule=rule, day=k, segment=p, settings=len(v), middle=v.median(), ahead=100 * (v > etf.cagr[p]).mean(), place=beaten(v, now[rule, p]))
                         for rule in STRATEGIES for k in sorted(day.unique()) for p in x[rule] for v in [x[rule, p][day == k]]])


def after():
    z = read("settings")
    d = read("results").merge(z[["n", "kind"]], on="n")
    save(held(d, z), "held")
    save(by_day(d, z, benchmark()), "by_day")
    return read("held"), read("by_day")


# ---------- does it give back what is known? ----------

def again(case):
    """Today's numbers must give the stored marks and accounts, and another growth of revenue those of round 59."""
    rule, key, growth = case
    x, m = NOW | dict(growth=growth), r58.market(rule, key)
    if growth != NOW["growth"]:
        m = r59.loosened(m, "electronics", growth)
    z, equity, _ = run(rule, key, x, MANY)
    marked = sum(int((np.asarray(getattr(z, k)) != np.asarray(getattr(m, k))).sum()) for k in ("t", "pool", "breakout", "revenue", "pattern", "tier", "above", "bear"))
    way = {v: k for k, v in r59.FORMS.items()}[growth]
    on_file = r59.read("accounts_all").query("rule == @rule and way == @way").set_index(["segment", "seed"])
    mine = r52.measure(z, equity).set_index(["segment", "seed"])
    return dict(rule=rule, account=key, growth=growth, marks=marked, gap=float(max((mine[k] - on_file[k].loc[mine.index]).abs().max() for k in ("cagr", "mdd"))))


def shuffled(d, rounds=SHUFFLES):
    """If later returns had nothing to do with earlier ones, how often would the third answer be that choosing helps?"""
    x, rng = wide(d, "large"), np.random.default_rng([SEED, 2])
    rows = []
    for n in range(rounds):
        gains = [picked(x[rule, a], rng.permutation(x[rule, b].to_numpy()))["after"] for rule in STRATEGIES for a, b in TESTS]
        rows.append(dict(set=n, lowest=min(gains), average=np.mean(gains), answer=third_answer(gains)))
    return pd.DataFrame(rows)


def hindsight(d):
    """The best that choosing could bring: the later stretch itself decides."""
    x = wide(d, "large")
    return pd.DataFrame([dict(rule=rule, later=b, gain=picked(x[rule, b], x[rule, b])["after"]) for rule in STRATEGIES for _, b in TESTS])


# ---------- everything ----------

def counted(case):
    """Stocks to choose from per setting; looks at no return."""
    rule, key, rows = case
    out = []
    for x in rows:
        m = market(rule, key, x)
        n = (m.breakout & m.revenue & m.pattern & m.above[m.t][:, None]).sum(axis=1)
        out.append(dict(rule=rule, account=key, n=x["n"], signals=int(n.sum()), evenings=int((n > 0).sum()), above=100 * m.above[m.t].mean()))
    return pd.DataFrame(out)


def parts(step):
    rows = read("settings").to_dict("records")
    return [(rule, k, rows[a:a + step]) for k in list(LABEL)[::-1] for rule in STRATEGIES for a in range(0, len(rows), step)]


def everything(workers, step=25):
    with ProcessPoolExecutor(workers) as pool:
        ones = [pool.submit(alone, (rule, k, a, v)) for k in list(LABEL)[::-1] for rule in STRATEGIES for a, v in [("now", 0), *singles()] if rule == "Q" or a not in ONLY_Q]
        done = list(pool.map(trial, parts(step), chunksize=1))
        ones = pd.concat([f.result() for f in ones], ignore_index=True)
    rows = pd.concat([x[0] for x in done], ignore_index=True)
    assert (rows.groupby(["rule", "segment"]).n.nunique() == 1 + SMALL + LARGE).all()
    save(rows[["rule", "n", "segment", "cagr", "mdd", "entries"]], "results")
    save(ones, "alone")
    for rule in STRATEGIES:
        for k in LABEL:
            for name, at in (("quarters", 3), ("stocks", 4)):
                pd.concat([x[at] for x in done if x[1:3] == (rule, k)], axis=1).sort_index(axis=1).to_pickle(CACHE / f"{name}_{rule}_{k}.pkl")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["prepare", "check", "all", "summary", "after"])
    p.add_argument("--workers", type=int, default=6)
    a = p.parse_args()
    for folder in (OUT, CACHE):
        folder.mkdir(parents=True, exist_ok=True)
    if a.stage == "prepare":
        save(settings(), "settings")
        with ProcessPoolExecutor(2) as pool:
            print(list(pool.map(prepare, LABEL)))
        with ProcessPoolExecutor(a.workers) as pool:
            save(pd.concat(pool.map(counted, parts(100))), "counts")
        print(read("counts").merge(read("settings")[["n", "kind"]], on="n").groupby(["rule", "account", "kind"])[["signals", "evenings", "above"]].describe(percentiles=[.5]).round(1).T.to_string())
    elif a.stage == "check":
        with ProcessPoolExecutor(a.workers) as pool:
            save(pd.DataFrame(pool.map(again, [(rule, k, g) for k in list(LABEL)[::-1] for rule in STRATEGIES for g in (20, 10, 30)])), "same_as_before")
        print(read("same_as_before").to_string(index=False))
    elif a.stage == "all":
        everything(a.workers)
        d = read("results").merge(read("settings")[["n", "kind"]], on="n")
        save(shuffled(d), "shuffled")
        save(hindsight(d), "hindsight")
        print(read("shuffled").answer.value_counts().to_string(), "\n", read("hindsight").round(2).to_string(index=False))
    else:
        for x in (summarize if a.stage == "summary" else after)():
            print(x.round(2).to_string(index=False), "\n")
