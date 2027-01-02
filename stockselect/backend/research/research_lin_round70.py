"""Round 70. The "red envelope rally": does the market rise more than usual before the Lunar New Year, and should the two rule sets ignore the market then?
Definitions, questions and gates were fixed first in research/lin_round70/design.md before any return of this round was computed.
Settings and weekdays are those of round 62, index and engine are those of round 67; no database writes, and nothing official changes."""
import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

import research_lin_round63 as r63
import research_lin_round67 as r67

r64, r62, r61, r57, r52 = r67.r64, r67.r62, r67.r61, r67.r57, r67.r52
FULL, LABEL, SPANS, NOW, WHO = r62.FULL, r62.LABEL, r62.SPANS, r62.NOW, r61.WHO
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round70"
CACHE = r57.CACHE.parent / "lin_round70"
SEED, DRAWS, WORLDS, SEASON, AFTER = 70, 10000, 1000, 60, 20
LENGTHS, YEARS = (20, 40, 60), range(2000, 2027)
CLAIMS = {20: "1 月的紅包行情", 60: "從 11 月抱到年前"}
RULES, WAYS = ("both", "buy"), dict(now="現行規則", both="年前不看大盤", buy="年前照買、該賣照賣", both_random="隨便挑一段不看大盤", buy_random="隨便挑一段照買")
# first day of the lunar year
NEW_YEAR = pd.to_datetime("1999-02-16 2000-02-05 2001-01-24 2002-02-12 2003-02-01 2004-01-22 2005-02-09 2006-01-29 2007-02-18 2008-02-07 2009-01-26 2010-02-14 2011-02-03 2012-01-23 2013-02-10 2014-01-31 2015-02-19 2016-02-08 "
                          "2017-01-28 2018-02-16 2019-02-05 2020-01-25 2021-02-12 2022-02-01 2023-01-22 2024-02-10 2025-01-29 2026-02-17 2027-02-06".split())
LAST_2027 = pd.Timestamp("2027-02-01")                                     # official table for 2027: last day of trading before the holidays
CLOSED = pd.to_datetime(["2026-12-25", "2027-01-01"])


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- the calendar ----------

@lru_cache(maxsize=1)
def calendar():
    """All trading days, with those of the table for 2027 up to the last one before the holidays; and the place of the last day before every lunar year."""
    past = r67.taiex().index
    coming = pd.bdate_range(past[-1] + pd.Timedelta(days=1), LAST_2027).difference(CLOSED)
    days = past.append(coming)
    return days, dict(zip(NEW_YEAR.year, np.searchsorted(days.values, NEW_YEAR.values, side="left") - 1))


def holidays():
    """The last day before every lunar year, and whether the break after it is the longest of that winter."""
    days, last = calendar()
    rows = []
    for y in YEARS:
        winter = days[(days >= f"{y}-01-05") & (days <= f"{y}-03-10")]
        gap = np.diff(winter.values).astype("timedelta64[D]").astype(int)
        rows.append(dict(year=y, new_year=NEW_YEAR[NEW_YEAR.year == y][0], last=days[last[y]], next=days[last[y] + 1], days_closed=int((days[last[y] + 1] - days[last[y]]).days), longest=int(gap.max()), agrees=winter[gap.argmax()] == days[last[y]]))
    return pd.DataFrame(rows)


def window(days, ends, length):
    """Marks on these days: the `length` trading days that end with each of `ends` (places in the calendar)."""
    every, _ = calendar()
    on = np.zeros(len(every), bool)
    for e in ends:
        on[max(0, e - length + 1):e + 1] = True
    return pd.Series(on, every).reindex(days, fill_value=False).to_numpy(bool)


def before(days, length):
    return window(days, calendar()[1].values(), length)


def random_ends(n, length):
    """For every year one stretch of the same length that lies between two holidays and does not touch the days before the second."""
    _, last = calendar()
    years = sorted(last)
    return [int(np.random.default_rng([SEED, 3, n, y]).integers(last[y - 1] + length, last[y] - length + 1)) for y in years[1:]]


# ---------- first part: the index ----------

def gains(close, length):
    """Gain in percent from `length` trading days earlier to this day."""
    return 100 * (close / close.shift(length) - 1)


def pools(close, length):
    """For every year the gains that end on any day after the last holidays up to the last day before these; the first days of 1999 have none, because the index starts there."""
    days, last = calendar()
    g = gains(close, length).to_numpy()
    out = [g[last[y - 1] + 1:last[y] + 1] for y in YEARS]
    return [p[np.isfinite(p)] for p in out]


def against_any_day(actual, pool, rng, draws=DRAWS):
    """Mean of the years, the usual mean, and how often random days of the same years do at least as well, or no better."""
    luck = np.mean([p[rng.integers(0, len(p), draws)] for p in pool], axis=0)
    mean = float(np.mean(actual))
    return mean, float(np.mean([p.mean() for p in pool])), float((luck >= mean - 1e-12).mean()), float((luck <= mean + 1e-12).mean())


def judged(above, below):
    return "說對了" if above < .05 else "說反了" if below < .05 else "看不出來"


def claims(close):
    rows = []
    for length in LENGTHS:
        pool = pools(close, length)
        actual = np.array([p[-1] for p in pool])
        mean, usual, above, below = against_any_day(actual, pool, np.random.default_rng([SEED, 1, length]))
        rows.append(dict(length=length, years=len(pool), mean=mean, median=float(np.median(actual)), up=int((actual > 0).sum()), usual=usual, usual_up=100 * float(np.mean([(p > 0).mean() for p in pool])), above=above, below=below, answer=judged(above, below) if length in CLAIMS else ""))
    return pd.DataFrame(rows)


def fake_claims(close, worlds=WORLDS, draws=2000):
    """The same question with one random day a year in place of the last day before the holidays."""
    rows = []
    for length in CLAIMS:
        pool, rng = pools(close, length), np.random.default_rng([SEED, 2, length])
        got = []
        for _ in range(worlds):
            _, _, above, below = against_any_day([p[rng.integers(0, len(p))] for p in pool], pool, rng, draws)
            got.append(judged(above, below))
        rows.append(dict(length=length, right=100 * np.mean([g == "說對了" for g in got]), wrong=100 * np.mean([g == "說反了" for g in got])))
    return pd.DataFrame(rows)


def years(close):
    """Every year by itself; the state of the market 20 days before the last day, as it could be seen then."""
    days, last = calendar()
    season, rows = close.rolling(SEASON).mean(), []
    for y in YEARS:
        i = last[y]
        rows.append(dict(year=y, last=days[i], close=close.iloc[i], **{f"before_{n}": 100 * (close.iloc[i] / close.iloc[i - n] - 1) for n in LENGTHS}, start=days[i - 20], under_season=bool(close.iloc[i - 20] < season.iloc[i - 20]),
                         after=100 * (close.iloc[i + AFTER] / close.iloc[i] - 1)))
    return pd.DataFrame(rows)


def extra(close):
    """Looked at after the results: is it only some years, and what if the index stands below its season line at the start, as it does now? Those years are compared with days that started below the line as well."""
    days, last = calendar()
    under, rows = (close < close.rolling(SEASON).mean()).to_numpy(), []
    for length in CLAIMS:
        g, pool = gains(close, length).to_numpy(), pools(close, length)
        actual = np.array([p[-1] for p in pool])
        best = np.argsort(-actual, kind="stable")[:3]
        groups = [("2000-2011", np.array(YEARS) < 2012, pool), ("2012-2026", np.array(YEARS) >= 2012, pool), ("拿掉年前漲最多的三年", ~np.isin(np.arange(len(actual)), best), pool)]
        for name, state in (("一開始在季線下", under), ("一開始在季線上", ~under)):
            started = np.r_[np.zeros(length, bool), state[:-length]] & np.isfinite(g)
            groups.append((name, np.array([started[last[y]] for y in YEARS]), [g[k][started[k]] for y in YEARS for k in [np.arange(last[y - 1] + 1, last[y] + 1)]]))
        for k, (name, some, ps) in enumerate(groups):
            mean, usual, above, below = against_any_day(actual[some], [p for p, ok in zip(ps, some) if ok], np.random.default_rng([SEED, 3, length, k]))
            rows.append(dict(length=length, years_of=name, years=int(some.sum()), up=int((actual[some] > 0).sum()), mean=mean, median=float(np.median(actual[some])), usual=usual, above=above))
    return pd.DataFrame(rows)


def profile(close, step=20, reach=6):
    """Mean gain of every twenty trading days around the last day before the holidays."""
    _, last = calendar()
    c, rows = close.to_numpy(), []
    for b in range(-reach, reach):
        g = [100 * (c[last[y] + (b + 1) * step] / c[last[y] + b * step] - 1) for y in YEARS if last[y] + b * step >= 0 and last[y] + (b + 1) * step < len(c)]
        rows.append(dict(start=b * step, end=(b + 1) * step, years=len(g), mean=float(np.mean(g)), median=float(np.median(g)), up=int((np.array(g) > 0).sum())))
    return pd.DataFrame(rows)


def today(close):
    days, last = calendar()
    i = len(close) - 1
    return pd.DataFrame([dict(day=close.index[-1], close=close.iloc[-1], season=close.rolling(SEASON).mean().iloc[-1], last=days[last[2027]], days_left=last[2027] - i, starts_20=days[last[2027] - 19])])


def stocks():
    """Breakouts with growing revenue, bought on evenings in the 40 days before the holidays and on all others: the 40 days after."""
    rows = []
    for who in ("Q", "others"):
        parts = []
        for key in LABEL:
            z = r61.market(who, key, NOW, "daily")
            r, on = r52.afterwards(z, 40), z.breakout & z.revenue
            k, j = np.nonzero(on & np.isfinite(r))
            parts.append(pd.DataFrame(dict(day=z.days[z.t[k]], near=before(z.days, 40)[z.t[k]], under=~np.asarray(z.above, bool)[z.t[k]], gain=r[k, j])))
        d = pd.concat(parts, ignore_index=True)
        for under in (False, True):
            for near in (True, False):
                v = d[(d.under == under) & (d.near == near)]
                rows.append(dict(who=who, under_season=under, near=near, stocks=len(v), evenings=v.day.nunique(), winters=(v.day + pd.Timedelta(days=60)).dt.year.nunique(), gain=v.gain.mean(), win=100 * (v.gain > 0).mean()))
    return pd.DataFrame(rows)


def first():
    x = r67.taiex()
    for name, table in (("holidays", holidays()), ("claims", claims(x)), ("fake", fake_claims(x)), ("each_year", years(x)), ("extra", extra(x)), ("profile", profile(x)), ("today", today(x)), ("stocks", stocks())):
        save(table, name)
        yield read(name)


# ---------- second part: accounts ----------

def settings():
    z, rng = r62.settings(), np.random.default_rng([SEED, 4])
    return z.assign(length=np.array(LENGTHS)[rng.permutation(np.arange(len(z)) % len(LENGTHS))])


def ways(who):
    return RULES if who == "others" else (*RULES, *(f"{r}_random" for r in RULES))


def trial(case):
    who, key, rows = case
    out, grown, zs = [], {}, [r61.market(who, key, x, r61.DAYS[x["day"]]) for x in rows]
    lots = r67.shared_lots(zs)
    for x, z in zip(rows, zs):
        marks = dict(true=before(z.days, x["length"]), random=window(z.days, random_ends(x["n"], x["length"]), x["length"]))
        on = r67.chosen(z).any(axis=1)
        ms = [r67.seen_as(z, way.split("_")[0], marks["random" if way.endswith("_random") else "true"]) for way in ways(who)]
        for way, m, equity, bought in zip(ways(who), ms, *r67.side_by_side(ms, x, lots)):
            span = slice(z.t0, None)
            out.append(r52.measure(m, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index()
                       .assign(who=who, way=way, n=x["n"], account=key, evenings=int(on.sum()), more_evenings=int((on & m.above[z.t] & ~z.above[z.t]).sum()), sell_days=int(z.bear[span].sum()), fewer_sell_days=int((z.bear[span] & ~m.bear[span]).sum())))
            grown[way, x["n"]] = r52.quarters(m, equity)
    return pd.concat(out, ignore_index=True), who, key, pd.DataFrame(grown)


def work(case):
    return r67.check(case) if len(case) == 4 else trial(case)


def parts(step=10):
    rows = settings().to_dict("records")
    by_day = sorted(rows, key=lambda x: (x["day"], x["n"]))
    return [(who, k, rows[:10], None) for k in LABEL for who in WHO] + [(who, k, by_day[a:a + step]) for k in list(LABEL)[::-1] for who in WHO for a in range(0, len(rows), step)]


def everything(workers):
    save(settings()[["n", "day", "length"]], "settings")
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
        out.append(g.reindex(columns=list(WAYS)).rename_axis("year").reset_index().assign(who=who))
    return pd.concat(out, ignore_index=True)


def gates(d, y):
    rows = []
    for rule in RULES:
        a, twin = r63.against(d, rule), r63.against(d[d.who != "others"], rule, f"{rule}_random")
        middle, over = a.groupby(["who", "segment"])[["cagr", "mdd"]].median(), twin.groupby(["who", "segment"]).cagr.median()
        for who in ("Q", "E2"):
            x, g = a[(a.who == who) & (a.segment == FULL)].cagr, y[y.who == who]
            values = (("大多數數字都賺更多", 100 * float((x > r61.EPS).mean()), lambda v: v >= r61.SHARE), ("三個時期都沒有少賺", min(middle.cagr[who, s] for s in SPANS), lambda v: v >= -r61.EPS),
                      ("回檔沒有變深", min(middle.mdd[who, s] for s in SPANS), lambda v: v >= -r61.DEEPER - r61.EPS), ("不是碰巧", 100 * r61.flipped(g[rule] - g.now), lambda v: v < 100 * r61.SURE),
                      ("換一群股票也有用", min(middle.cagr["others", s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS), ("贏過隨便挑一段", min(over[who, s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS))
            rows += [dict(rule=rule, who=who, gate=gate, value=v, passed=bool(ok(v))) for gate, v, ok in values]
    return pd.DataFrame(rows)


def middles(d, z=None):
    """Middle difference and percent of settings that are better; with z once for every length."""
    out = []
    for rule in RULES:
        for way, base in ((rule, "now"), (f"{rule}_random", "now"), (rule, f"{rule}_random")):
            a, by = r63.against(d if "random" not in way + base else d[d.who != "others"], way, base), ["who", "segment"]
            if z is not None:
                a, by = a.merge(z[["n", "length"]], on="n"), [*by, "length"]
            g = a.groupby(by, sort=False)
            out.append(g[["cagr", "mdd", "entries"]].median().assign(better=100 * g.cagr.apply(lambda v: (v > r61.EPS).mean())).reset_index().assign(way=way, base=base))
    return pd.concat(out, ignore_index=True)


def touched(z):
    x = read("results").drop_duplicates(["who", "way", "n", "account"]).merge(z[["n", "length"]], on="n")
    cols = ["evenings", "more_evenings", "sell_days", "fewer_sell_days"]
    return pd.concat([x.groupby(["who", "way", "account"], as_index=False)[cols].mean().assign(length=0), x.groupby(["who", "way", "account", "length"], as_index=False)[cols].mean()], ignore_index=True)


def second():
    d, y, z = all_accounts(), yearly(), settings()
    for name, t in (("years", y), ("gates", gates(d, y)), ("against", middles(d)), ("by_length", middles(d, z)), ("touched", touched(z))):
        save(t, name)
        yield read(name)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["index", "accounts", "summary"])
    p.add_argument("--workers", type=int, default=2)
    a = p.parse_args()
    for folder in (OUT, CACHE):
        folder.mkdir(parents=True, exist_ok=True)
    if a.stage == "accounts":
        everything(a.workers)
    else:
        for x in first() if a.stage == "index" else second():
            print(x.round(3).to_string(index=False), "\n")
