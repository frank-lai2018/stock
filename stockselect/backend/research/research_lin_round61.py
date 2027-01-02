"""Round 61. Is Thursday really the best evening to look for breakouts, and is looking every evening better than once a week?
Questions, labels and gates were fixed first in research/lin_round61/design.md. Rules, numbers and accounts are those of round 60; no database writes, and nothing official changes."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

import research_lin_round60 as r60

r52, r57, r58, b43 = r60.r52, r60.r57, r60.r58, r60.b43
FULL, LABEL, SPANS, ALL, NOW = r60.FULL, r60.LABEL, r60.SPANS, r60.ALL, r60.NOW
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round61"
CACHE = r57.CACHE.parent / "lin_round61"
WHO = dict(Q="研究基準", E2="正式策略", others="非電子股")                     # two rule sets of electronics, and the rules of Q outside electronics
WAYS = dict(mon=0, tue=1, wed=2, thu=3, fri=4, daily=None)                 # the evening of the week on which an account looks; daily: every evening
DAYS = tuple(WAYS)[:5]
N, MANY, SEED, ROUNDS, FAKES = 200, 1000, 61, 100_000, 1000                # orderings per setting, orderings of the check, seed, relabelled weeks, fake worlds
SURE, SHARE, DEEPER, EPS = .05, 75, 1, 1e-10                               # lines of the answers, fixed in the design
HOLD, HOLDS, MOST = r52.HOLD, (1, 5, 20, 40, 60), 10                       # days a stock is held when stocks are compared one by one; stocks called the largest


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- the markets ----------

def sales(m):
    """Monthly revenue of the companies of m outside electronics, as printed then and as printed again a year later."""
    x = b43.fetch.archive()
    x = x[~x.tech & x.stock.isin(m.ids)]
    now, ago = (x.pivot(index="month", columns="stock", values=c).reindex(columns=m.ids) for c in ("revenue", "last_year"))
    months = pd.date_range(now.index[0], now.index[-1], freq="MS")
    return SimpleNamespace(**{k: f.reindex(months).where(lambda v: v > 0) for k, f in (("now", now), ("ago", ago))})


def prepare(key):
    """Marks of every choice on every evening for the companies outside electronics."""
    m = r57.outside(key)
    a = r60.seen(m, sales(m))
    np.savez_compressed(CACHE / f"marks_{key}.npz", **{k: v for k, v in a.items() if not k.startswith(("above_", "bear_"))})
    return key


@lru_cache(maxsize=2)
def marks(who, key):
    """Outside electronics the market rules still look at TAIEX and at the index of electronics, as in round 57."""
    a = r60.marks(key)
    if who != "others":
        return a
    with np.load(CACHE / f"marks_{key}.npz") as f:
        return {k: f[k] for k in f.files} | {k: v for k, v in a.items() if k.startswith(("above_", "bear_"))}


def market(who, key, x, way):
    """The market as the accounts want it, seen with the numbers x on one evening of the week or on every evening."""
    m, a = r57.load("others" if who == "others" else "electronics", key), marks(who, key)
    day = np.asarray(m.days[a["t"]].weekday)
    z = r60.view(m, a, x, day == WAYS[way] if way in DAYS else np.ones(len(day), bool))
    return r52.official(z) if who == "E2" else z


def wanted(z):
    """Stocks an account would buy after each evening if it had room for all of them."""
    return z.breakout & z.revenue & z.pattern & z.above[z.t][:, None]


# ---------- accounts ----------

def settings():
    """The 500 small changes of round 60; their own weekday is not used."""
    z = r60.read("settings")
    return z[z.kind == "small"].drop(columns="kind")


def in_use(log, slots, n, days):
    """Percent of the slots that hold a stock on the average day."""
    sold, day = (np.concatenate([x[k] for x in log]) for k in (0, 3))
    return 100 * float((sold - day).sum()) / (slots * n * days)


def trial(case):
    """Some settings of one group on one span, looked at in six ways: the middle account of every stretch, the growth quarter by quarter, and what every stock added."""
    who, key, rows = case
    out, grown, gained = [], {}, {w: 0. for w in WAYS}
    for x in rows:
        for way in WAYS:
            log, z = [], market(who, key, x, way)
            equity, bought = r60.played(z, x, N, log)
            many = wanted(z).sum(axis=1)
            out.append(r52.measure(z, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index()
                       .assign(who=who, way=way, n=x["n"], account=key, signals=int(many.sum()), evenings=int((many > 0).sum()), filled=in_use(log, x["slots"], N, len(z.days) - z.t0)))
            grown[way, x["n"]] = r52.quarters(z, equity)
            gained[way] = gained[way] + r60.earned(log, len(z.ids), x["slots"], N)
    return pd.concat(out), who, key, pd.DataFrame(grown), pd.DataFrame(gained, index=z.ids), len(rows)


# ---------- first question: is Thursday better? ----------

def lead(v, column=3):
    """How much one weekday is ahead of the average of the other four. v: years by weekdays."""
    v = np.asarray(v, float)
    return float((v[:, column] - np.delete(v, column, axis=1).mean(axis=1)).mean())


def leads(v, rng, rounds=ROUNDS):
    """The same if every year had dealt the names of the weekdays at random."""
    v = np.asarray(v, float)
    one = (5 * v - v.sum(axis=1, keepdims=True)) / 4
    return one[np.arange(len(v)), rng.integers(5, size=(rounds, len(v)))].mean(axis=1)


def best_leads(v, rng, rounds=ROUNDS, step=10_000):
    """The largest lead of the five weekdays with names dealt at random: the measure for a weekday that was noticed because it is the best."""
    v, out = np.asarray(v, float), []
    one = (5 * v - v.sum(axis=1, keepdims=True)) / 4
    for _ in range(0, rounds, step):
        turn = rng.random((step, *v.shape)).argsort(axis=2)
        out.append(np.take_along_axis(np.broadcast_to(one, turn.shape), turn, axis=2).mean(axis=1).max(axis=1))
    return np.concatenate(out)


def gap(total, count, column=3):
    """Average of the evenings of one weekday less that of all others. total, count: years by weekdays."""
    total, count = np.asarray(total, float), np.asarray(count, float)
    a, n = total[:, column].sum(), count[:, column].sum()
    return float(a / n - (total.sum() - a) / (count.sum() - n))


def gaps(total, count, rng, rounds=ROUNDS):
    total, count = np.asarray(total, float), np.asarray(count, float)
    c, y = rng.integers(5, size=(rounds, len(total))), np.arange(len(total))
    a, n = total[y, c].sum(axis=1), count[y, c].sum(axis=1)
    return a / n - (total.sum() - a) / (count.sum() - n)


def best_gaps(total, count, rng, rounds=ROUNDS, step=10_000):
    """The largest of the five gaps with the names of the weekdays dealt at random every year."""
    total, count, out = np.asarray(total, float), np.asarray(count, float), []
    for _ in range(0, rounds, step):
        turn = rng.random((step, *total.shape)).argsort(axis=2)
        a, n = (np.take_along_axis(np.broadcast_to(v, turn.shape), turn, axis=2).sum(axis=1) for v in (total, count))
        out.append((a / n - (total.sum() - a) / (count.sum() - n)).max(axis=1))
    return np.concatenate(out)


def chance(value, luck):
    """How often luck alone gives at least as much."""
    return float((luck >= value - EPS).mean())


def able(luck, gain):
    """How often the test would see a true lead of this size."""
    return float((luck + gain > np.quantile(luck, 1 - SURE)).mean())


def first_answer(accounts, one_by_one, p, q):
    """Leads of Thursday outside electronics in the accounts and stock by stock, and the chance that each is luck."""
    if accounts > 0 and one_by_one > 0 and max(p, q) < SURE:
        return "真的比較好"
    return "反而比較差" if accounts < 0 and one_by_one < 0 else "看不出來"


def fake_answers(v, total, count, luck, lucks, rng, rounds=FAKES):
    """The first answer in worlds without any difference between the weekdays: every year the names are dealt again, the same way in both tests."""
    c, y = rng.integers(5, size=(rounds, len(v))), np.arange(len(v))
    one = (5 * v - v.sum(axis=1, keepdims=True)) / 4
    a = one[y, c].mean(axis=1)
    s, n = total[y, c].sum(axis=1), count[y, c].sum(axis=1)
    b = s / n - (total.sum() - s) / (count.sum() - n)
    return pd.DataFrame([dict(set=k, accounts=a[k], stocks=b[k], p_accounts=chance(a[k], luck), p_stocks=chance(b[k], lucks), answer=first_answer(a[k], b[k], chance(a[k], luck), chance(b[k], lucks))) for k in range(rounds)])


# ---------- stock by stock ----------

def looks(case):
    """After every evening above the season line: how much better the wanted stocks do than all candidates of that evening, for five holding times. Today's numbers."""
    who, key = case
    z, out = market(who, key, NOW, "daily"), []
    on = wanted(z)
    for hold in HOLDS:
        r = r52.afterwards(z, hold)
        for k in np.flatnonzero(on.any(axis=1) & (z.t + 1 + hold < len(z.days))):
            out.append((who, key, z.days[z.t[k]], z.days[z.t[k]].weekday(), hold, int(on[k].sum()), r[k, on[k]].mean() - r[k, z.pool[k]].mean(), r[k, z.pool[k]].mean()))
    return pd.DataFrame(out, columns=["who", "account", "day", "weekday", "hold", "stocks", "gap", "pool"])


def waited(case):
    """Stocks that are wanted for the first time in a week on Monday to Wednesday: do they still qualify on Thursday, and what did waiting bring? In percent against all candidates of the same evening, 40 days."""
    who, key = case
    z = market(who, key, NOW, "daily")
    on, r, day = wanted(z), r52.afterwards(z, HOLD), z.days[z.t]
    pool = np.array([r[k, z.pool[k]].mean() for k in range(len(z.t))])
    week, out = np.asarray(day.to_period("W-SUN").astype(str)), []
    for w in pd.unique(week):
        at = np.flatnonzero(week == w)
        last = [k for k in at if day[k].weekday() == 3]
        early = [k for k in at if day[k].weekday() < 3]
        if not last or not early or z.t[last[0]] + 1 + HOLD >= len(z.days):
            continue
        k = last[0]
        for j in np.flatnonzero(on[early].any(axis=0)):
            f = early[int(on[early, j].argmax())]
            both, a, b = z.pool[f] & z.pool[k], z.o[z.t[f] + 1], z.o[z.t[k] + 1]
            out.append((who, key, day[f], z.ids[j], bool(on[k, j]), r[f, j] - pool[f], r[k, j] - pool[k] if on[k, j] else np.nan, 100 * (b[j] / a[j] - (b[both] / a[both]).mean())))
    return pd.DataFrame(out, columns=["who", "account", "day", "stock", "still", "early", "late", "moved"])


# ---------- second question: every evening against once a week ----------

def against(d, base=DAYS):
    """Every evening less the average of the five weekdays, or less Thursday alone, setting by setting."""
    x = d.pivot(index=["who", "n", "segment"], columns="way", values=["cagr", "mdd", "entries"])
    return pd.DataFrame({k: x[k].daily - x[k][list(base)].mean(axis=1) for k in ("cagr", "mdd", "entries")}).reset_index()


def middles(a):
    """The middle difference of every group and stretch, and the percent of settings that are better."""
    g = a.groupby(["who", "segment"], sort=False)
    return g[["cagr", "mdd", "entries"]].median().assign(better=100 * g.cagr.apply(lambda v: (v > EPS).mean())).reset_index()


def flipped(v):
    """How often the yearly differences with random signs have at least this mean; all combinations."""
    v = np.asarray(v, float)
    total = np.zeros(1)
    for x in v:
        total = np.concatenate([total + x, total - x])
    return float((total >= v.sum() - EPS).mean())


def gates(a, y):
    """The five conditions for the two rule sets of electronics. a: differences by setting, y: yearly growth of every group and way."""
    middle, rows = a.groupby(["who", "segment"])[["cagr", "mdd"]].median(), []
    for who in ("Q", "E2"):
        x = a[(a.who == who) & (a.segment == FULL)].cagr
        g = y[y.who == who]
        share, lowest, deepest = 100 * float((x > EPS).mean()), min(middle.cagr[who, p] for p in SPANS), min(middle.mdd[who, p] for p in SPANS)
        p, other = flipped(g.daily - g[list(DAYS)].mean(axis=1)), min(middle.cagr["others", s] for s in ("2012-16", FULL))
        for gate, value, ok in (("大多數數字都賺更多", share, share >= SHARE), ("三個時期都沒有少賺", lowest, lowest >= -EPS), ("回檔沒有變深", deepest, deepest >= -DEEPER - EPS),
                                ("不是碰巧", 100 * p, p < SURE), ("換一群股票也有用", other, other > EPS)):
            rows.append(dict(who=who, gate=gate, value=value, passed=bool(ok)))
    return pd.DataFrame(rows)


# ---------- summary ----------

def yearly():
    """Mean log growth of all settings, year by year, in percent; one row per group and year."""
    out = []
    for who in WHO:
        q = pd.concat([pd.read_pickle(CACHE / f"quarters_{who}_{k}.pkl") for k in LABEL])
        g = q.T.groupby(level=0).mean().T
        g = 100 * g.groupby(g.index.str[:4]).sum()
        out.append(g[list(WAYS)].rename_axis("year").reset_index().assign(who=who))
    return pd.concat(out, ignore_index=True)


def by_way(d, etf):
    """The middle of the 500 settings for every group, way and stretch; `week`: all settings on all five weekdays together."""
    x = pd.concat([d, d[d.way != "daily"].assign(way="week")])
    x["ahead"], x["calmer"] = 100. * (x.cagr > x.segment.map(etf.cagr)), 100. * (x.mdd > x.segment.map(etf.mdd))
    g = x.groupby(["who", "way", "segment"], sort=False)
    return g[["cagr", "mdd", "entries"]].median().join(g.agg(low=("cagr", lambda v: v.quantile(.05)), high=("cagr", lambda v: v.quantile(.95)), ahead=("ahead", "mean"), calmer=("calmer", "mean"))).reset_index()


def chances(d):
    """How much there is to buy and how much of the slots is in use, by group, way and account."""
    x = d.drop_duplicates(["who", "way", "n", "account"])
    return x.groupby(["who", "way", "account"], sort=False)[["signals", "evenings", "filled"]].mean().reset_index()


def tables_of(x, hold):
    """Sum and number of the evenings by year and weekday; the few Saturdays on which the exchange opened are left out."""
    x = x[(x.hold == hold) & (x.weekday < 5)]
    g = x.groupby([pd.DatetimeIndex(x.day).year, x.weekday]).gap
    return (f.unstack().reindex(columns=range(5)).fillna(0).to_numpy(float) for f in (g.sum(), g.count()))


def first_question(y, x):
    """Lead of Thursday in the accounts and stock by stock, how likely luck is, and what the tests could have seen."""
    rows, kept = [], {}
    for k, who in enumerate(WHO):
        v, (total, count) = y[y.who == who][list(DAYS)].to_numpy(), tables_of(x[x.who == who], HOLD)
        rng = np.random.default_rng([SEED, 1, k])
        kept[who] = v, total, count, leads(v, rng), gaps(total, count, rng)
        a, b = lead(v), gap(total, count)
        (low, high), (down, up) = (np.quantile(z, (SURE, 1 - SURE)) for z in kept[who][3:])                       # nine of ten times luck stays between these
        rows.append(dict(who=who, accounts=a, p_accounts=chance(a, kept[who][3]), low_accounts=low, high_accounts=high, stocks=b, p_stocks=chance(b, kept[who][4]), low_stocks=down, high_stocks=up, best=list(DAYS)[int(np.argmax([lead(v, c) for c in range(5)]))],
                         p_best=chance(max(lead(v, c) for c in range(5)), best_leads(v, rng)), best_stock=list(DAYS)[int(np.argmax([gap(total, count, c) for c in range(5)]))]))
    t = pd.DataFrame(rows).set_index("who")
    o = t.loc["others"]
    t["able_accounts"], t["able_stocks"] = np.nan, np.nan
    t.loc["others", ["able_accounts", "able_stocks"]] = able(kept["others"][3], t.accounts.Q), able(kept["others"][4], t.stocks.Q)
    t["answer"] = ""
    t.loc["others", "answer"] = first_answer(o.accounts, o.stocks, o.p_accounts, o.p_stocks)
    return t.reset_index(), kept["others"]


def every_weekday(y, x):
    """Added after the results were known. Lead of every weekday in the accounts, on the first day after the purchase and after 40 days, and how often luck makes the worst of the five as bad and the best as good."""
    rows = []
    for k, who in enumerate(WHO):
        rng, v = np.random.default_rng([SEED, 3, k]), y[y.who == who][list(DAYS)].to_numpy()
        found = [("accounts", [lead(v, c) for c in range(5)], best_leads(v, rng), best_leads(-v, rng))]
        for hold in (1, HOLD):
            total, count = tables_of(x[x.who == who], hold)
            found.append((f"after {hold}", [gap(total, count, c) for c in range(5)], best_gaps(total, count, rng), best_gaps(-total, count, rng)))
        for what, each, high, low in found:
            rows.append(dict(who=who, what=what) | dict(zip(DAYS, each)) | dict(p_best=chance(max(each), high), p_worst=chance(-min(each), low)))
    return pd.DataFrame(rows)


def by_weekday(x):
    """The gap over all candidates by weekday and holding time."""
    g = x[x.weekday < 5].groupby(["who", "hold", "weekday"], sort=False)
    return g.agg(evenings=("gap", "size"), stocks=("stocks", "sum"), gap=("gap", "mean"), pool=("pool", "mean")).reset_index()


def worth(w):
    """Buying early against waiting for Thursday, with the 99% range when a quarter counts as one draw."""
    rows = []
    for who, d in w.groupby("who", sort=False):
        for name, x in (("still", d[d.still]), ("gone", d[~d.still]), ("all", d)):
            for what in dict(still=("early", "late", "moved"), gone=("early", "moved"), all=("early",))[name]:
                v = x.dropna(subset=[what])
                a = r52.r41.interval(v[what], v.day, r52.LEVEL)
                rows.append(dict(who=who, group=name, what=what, trades=len(v), value=a["gap"], low=a["low"], high=a["high"]))
    return pd.DataFrame(rows)


def largest():
    """What every stock added on Thursdays and on the average of the other four days, in electronics; both accounts together."""
    out = []
    for who in ("Q", "E2"):
        g = pd.concat([pd.read_pickle(CACHE / f"stocks_{who}_{k}.pkl") for k in LABEL]).groupby(level=0).sum()
        names = pd.concat([pd.Series(r57.load("electronics", k).names, r57.load("electronics", k).ids) for k in LABEL])
        names = names[~names.index.duplicated(keep="last")]
        rest = g[[d for d in DAYS if d != "thu"]].mean(axis=1)
        out.append(pd.DataFrame(dict(who=who, stock=g.index, name=names.reindex(g.index).to_numpy(), thu=g.thu.to_numpy(), rest=rest.to_numpy(), extra=(g.thu - rest).to_numpy())).sort_values("extra", ascending=False))
    return pd.concat(out).query("thu != 0 or rest != 0")


def his_days():
    """On which weekdays 強哥 told his members to buy, from the slips read in round 49."""
    s = pd.read_csv(OUT.parent / "lin_round49" / "slips.csv", encoding="utf-8-sig", dtype=dict(stock=str), parse_dates=["day"])
    s = s[s.act.isin(["buy", "add"])].drop_duplicates(["day", "stock"])
    return pd.DataFrame(dict(weekday=range(5), slips=[int((s.day.dt.weekday == k).sum()) for k in range(5)], days=[s.day[s.day.dt.weekday == k].nunique() for k in range(5)]))


def decision(first, passed):
    """What the design says for a rule set."""
    return "維持週四" if first == "真的比較好" else "改成每天看" if passed else "不改，看哪天都可以"


def summarize():
    d, x, w = read("results"), read("looks", parse_dates=["day"]), read("waited", dtype=dict(stock=str), parse_dates=["day"])
    y, a = yearly(), against(d)
    save(y, "years")
    save(by_way(d, r60.benchmark()), "by_way")
    save(chances(d), "chances")
    save(by_weekday(x), "by_weekday")
    save(worth(w), "worth")
    save(largest(), "largest")
    save(his_days(), "his_days")
    first, (v, total, count, luck, lucks) = first_question(y, x)
    save(first, "first")
    save(fake_answers(v, total, count, luck, lucks, np.random.default_rng([SEED, 2])), "fake")
    save(middles(a), "against")
    save(middles(against(d, ["thu"])), "against_thursday")
    save(every_weekday(y, x), "every_weekday")
    g = gates(a, y)
    answer = first.answer[first.who == "others"].item()
    save(g.assign(decision=g.who.map({who: decision(answer, bool(s.all())) for who, s in g.groupby("who").passed})), "gates")
    return first, read("gates"), read("against"), read("by_way"), read("fake").answer.value_counts().rename_axis("answer").reset_index()


# ---------- does it give back what is known? ----------

def again(key):
    """Outside electronics, on Thursdays and with today's numbers: the stored marks and accounts of round 57."""
    z, m = market("others", key, NOW, "thu"), r57.load("others", key)
    equity, bought = r60.played(z, NOW, MANY)
    got = r52.measure(z, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median()
    old = r57.read("accounts").query("who == 'others' and on == @ALL").set_index("segment").loc[got.index, got.columns]
    return dict(account=key, marks=sum(int((np.asarray(getattr(z, k)) != np.asarray(getattr(m, k))).sum()) for k in ("t", "pool", "breakout", "revenue", "pattern", "tier", "above", "bear")), gap=float((got - old).abs().max().max()))


def same_day():
    """Every setting of electronics on its own weekday against round 60."""
    z = settings()
    d = read("results").merge(z[["n", "day"]], on="n")
    d = d[(d.who != "others") & (d.way.map(WAYS) == d.day)]
    old = r60.read("results").rename(columns=dict(rule="who"))
    x = d.merge(old, on=["who", "n", "segment"], suffixes=("", "_old"))
    assert len(x) == len(d) == 2 * r60.SMALL * 4
    return x.assign(gap=np.max([(x[k] - x[f"{k}_old"]).abs() for k in ("cagr", "mdd", "entries")], axis=0)).groupby("who").agg(runs=("gap", "size"), gap=("gap", "max")).reset_index()


# ---------- everything ----------

def parts(step):
    rows = settings().to_dict("records")
    return [(who, k, rows[a:a + step]) for k in list(LABEL)[::-1] for who in ("others", "Q", "E2") for a in range(0, len(rows), step)]


def everything(workers, step=10):
    with ProcessPoolExecutor(workers) as pool:
        x, w = ([pool.submit(f, (who, k)) for who in WHO for k in LABEL] for f in (looks, waited))
        done = list(pool.map(trial, parts(step), chunksize=1))
        x, w = (pd.concat([f.result() for f in v], ignore_index=True) for v in (x, w))
    save(x, "looks")
    save(w, "waited")
    rows = pd.concat([r[0] for r in done], ignore_index=True)
    assert (rows.groupby(["who", "way", "segment"]).n.nunique() == r60.SMALL).all()
    save(rows[["who", "way", "n", "account", "segment", "cagr", "mdd", "entries", "signals", "evenings", "filled"]], "results")
    for who in WHO:
        for k in LABEL:
            some = [r for r in done if r[1:3] == (who, k)]
            pd.concat([r[3] for r in some], axis=1).sort_index(axis=1).to_pickle(CACHE / f"quarters_{who}_{k}.pkl")
            (sum(r[4] for r in some) / sum(r[5] for r in some)).to_pickle(CACHE / f"stocks_{who}_{k}.pkl")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["prepare", "check", "all", "summary"])
    p.add_argument("--workers", type=int, default=6)
    a = p.parse_args()
    for folder in (OUT, CACHE):
        folder.mkdir(parents=True, exist_ok=True)
    if a.stage == "prepare":
        with ProcessPoolExecutor(2) as pool:
            print(list(pool.map(prepare, LABEL)))
    elif a.stage == "check":
        with ProcessPoolExecutor(2) as pool:
            save(pd.DataFrame(pool.map(again, LABEL)), "same_as_57")
        print(read("same_as_57").to_string(index=False))
    elif a.stage == "all":
        everything(a.workers)
        save(same_day(), "same_as_60")
        print(read("same_as_60").to_string(index=False))
    else:
        for x in summarize():
            print(x.round(3).to_string(index=False), "\n")
