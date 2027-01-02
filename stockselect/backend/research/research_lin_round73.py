"""Round 73. Eight candle patterns of the index that he has named on air: does any of them tell more than the last three days already did?
Definitions, questions and thresholds were fixed first in research/lin_round73/design.md before any return of this round was computed.
Candles are those of round 71, days are matched as in round 72; no accounts unless a pattern is right, no database writes, and nothing official changes."""
import argparse
import os
from pathlib import Path

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

import research_lin_round71 as r71
import research_lin_round72 as r72

OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round73"
SEED, DRAWS, WORLDS, SURE, ALL_SURE = 73, 10000, 1000, .01, .05
AHEAD, APART, PAST = 20, 20, 3
NAMES = dict(eats="一紅吃三黑，王者歸來", jumps="三級跳，直達天際", flat="平頭紅 K，買盤力道強", cross="低檔十字，醞釀轉折", tee="創高 T 字線，凌空高飛", island="低檔島狀反轉", sandwich="兩黑夾一紅，空方型態", star="高檔流星，賣壓")
SIGN = dict.fromkeys(NAMES, 1) | dict(sandwich=-1, star=-1)                # which way he says the index goes
NAMED = dict(eats="2026-04-01", jumps="2025-12-23", flat="2026-05-21", cross="2026-07-30", tee="2026-09-24", sandwich="2026-12-04")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


def patterns(x):
    """One column of yes and no for every pattern, known at the close of the day."""
    o, h, l, c = (x[k] for k in ("open", "high", "low", "close"))
    p, reach = c.shift(), (h - l).where(h > l)
    top, bottom = x[["open", "close"]].max(axis=1), x[["open", "close"]].min(axis=1)
    upper, lower, body = (h - top) / reach, (bottom - l) / reach, top - bottom
    red, black = c > o, c < o
    before = lambda v, k: v.shift(k, fill_value=False)
    high, low = h.rolling(60).max(), l.rolling(60).min()
    falling = before(black, 1) & before(black, 2) & before(black, 3) & (c.shift(1) < c.shift(2)) & (c.shift(2) < c.shift(3))
    half = (pd.concat([o.shift(k) for k in (1, 2, 3)], axis=1).max(axis=1) + c.shift(1)) / 2
    gap = l > h.shift()
    island = pd.Series(False, x.index)
    for k in range(1, 11):                                                   # an island of k days between a gap down and today's gap up
        its_high, its_low = h.shift().rolling(k).max(), l.shift().rolling(k).min()
        island |= (l > its_high) & (its_high < l.shift(k + 1)) & (its_low <= low.shift())
    return pd.DataFrame(dict(eats=falling & red & (c >= half), jumps=gap & before(gap, 1) & before(gap, 2), flat=red & (100 * body / p >= 2) & (lower < .05) & (upper < .2), cross=(body < .1 * reach) & (upper >= .2) & (lower >= .2) & ((c - low) <= .25 * (high - low)),
                             tee=(lower >= .6) & (upper < .15) & (c >= .98 * high), island=island, sandwich=black & before(red, 1) & before(black, 2) & (c < c.shift(2)) & (c < o.shift(1)), star=(upper >= .5) & (lower < .2) & (h >= high)))[list(NAMES)]


def asked(x, name, ahead=AHEAD, some=None):
    """Events of a pattern with a known outcome, and the days of the same year on which the last three days had moved the index as much."""
    value, years = r72.gains(x, ahead), x.index.year.to_numpy()
    fine, past = np.isfinite(value), (100 * (x.close / x.close.shift(PAST) - 1)).to_numpy()
    events = r71.firsts(np.flatnonzero(patterns(x)[name]), APART)
    events = events[fine[events] & np.isfinite(past[events]) & (True if some is None else some[events])]
    return events, r72.pool_of(events, past, fine, years), value


def draws_of(pools, value, rng, draws=DRAWS):
    """Means of random days, one of every pool."""
    return np.mean([value[p][rng.integers(0, len(p), draws)] for p in pools], axis=0)


def judged(right, wrong, sure=SURE):
    return "說對了" if right < sure else "說反了" if wrong < sure else "看不出來"


def claims(x):
    """Every pattern by itself; and all eight together, each weighing the same."""
    rows, luck, gap = [], [], []
    for i, (name, sign) in enumerate(SIGN.items()):
        events, pools, v = asked(x, name)
        usual = np.mean([v[p].mean() for p in pools])
        some, mean = draws_of(pools, v, np.random.default_rng([SEED, 1, i])), v[events].mean()
        right, wrong = float((sign * some >= sign * mean - 1e-9).mean()), float((sign * some <= sign * mean + 1e-9).mean())
        luck.append(sign * (some - usual))
        gap.append(sign * (mean - usual))
        rows.append(dict(pattern=name, says=sign, times=len(events), as_said=int((sign * v[events] > 0).sum()), mean=mean, median=float(np.median(v[events])), usual=usual, usual_as_said=100 * float(np.mean([(sign * v[p] > 0).mean() for p in pools])), pool=float(np.mean([len(p) for p in pools])), right=right, wrong=wrong, answer=judged(right, wrong)))
    luck, gap = np.mean(luck, axis=0), float(np.mean(gap))
    right, wrong = float((luck >= gap - 1e-9).mean()), float((luck <= gap + 1e-9).mean())
    return pd.DataFrame(rows), pd.DataFrame([dict(gap=gap, right=right, wrong=wrong, answer=judged(right, wrong, ALL_SURE))])


def fake_claims(x, worlds=WORLDS, draws=2000):
    """The same questions with a random comparable day in place of every event."""
    got, gaps, lucks = {}, np.zeros(worlds), np.zeros((worlds, draws))
    for i, (name, sign) in enumerate(SIGN.items()):
        (events, pools, v), rng = asked(x, name), np.random.default_rng([SEED, 2, i])
        usual, answers = np.mean([v[p].mean() for p in pools]), []
        for w in range(worlds):
            mean, some = np.mean([v[p[rng.integers(0, len(p))]] for p in pools]), draws_of(pools, v, rng, draws)
            answers.append(judged((sign * some >= sign * mean - 1e-9).mean(), (sign * some <= sign * mean + 1e-9).mean()))
            gaps[w] += sign * (mean - usual) / len(SIGN)
            lucks[w] += sign * (some - usual) / len(SIGN)
        got[name] = answers
    got["all"] = [judged((l >= g - 1e-9).mean(), (l <= g + 1e-9).mean(), ALL_SURE) for g, l in zip(gaps, lucks)]
    return pd.DataFrame([dict(pattern=k, right=100 * np.mean([a == "說對了" for a in v]), wrong=100 * np.mean([a == "說反了" for a in v])) for k, v in got.items()])


def each_time(x):
    """Every event that counts, with what came before and after."""
    s, rows = patterns(x), []
    past, v = 100 * (x.close / x.close.shift(PAST) - 1), {n: r72.gains(x, n) for n in (1, 5, AHEAD, 60)}
    for name in NAMES:
        for i in r71.firsts(np.flatnonzero(s[name]), APART):
            rows.append(dict(pattern=name, day=x.index[i], close=x.close.iloc[i], before=past.iloc[i], **{f"after_{n}": v[n][i] for n in v}))
    return pd.DataFrame(rows)


def named(x):
    """What followed the days he listed himself."""
    v = {n: r72.gains(x, n) for n in (5, AHEAD, 60)}
    return pd.DataFrame([dict(pattern=k, day=d, found=bool(patterns(x).loc[d, k]), **{f"after_{n}": v[n][x.index.get_loc(pd.Timestamp(d))] for n in v}) for k, d in NAMED.items()])


def extra(x):
    """Only to explain: other horizons, and before and after 2012."""
    late, rows = np.asarray(x.index.year >= 2012), []
    for i, (name, sign) in enumerate(SIGN.items()):
        for k, (what, ahead, some) in enumerate((("抱 1 天", 1, None), ("抱 5 天", 5, None), ("抱 60 天", 60, None), ("1999–2011 年", AHEAD, ~late), ("2012–2026 年", AHEAD, late))):
            events, pools, v = asked(x, name, ahead, some)
            mean, luck = v[events].mean(), draws_of(pools, v, np.random.default_rng([SEED, 3, i, k]))
            rows.append(dict(pattern=name, name=what, times=len(events), mean=mean, usual=np.mean([v[p].mean() for p in pools]), right=float((sign * luck >= sign * mean - 1e-9).mean())))
    return pd.DataFrame(rows)


def index():
    x = r71.candles()
    one, together = claims(x)
    for name, table in (("claims", one), ("together", together), ("fake", fake_claims(x)), ("each_time", each_time(x)), ("named", named(x)), ("extra", extra(x))):
        save(table, name)
        yield name, read(name)


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for name, x in index():
        if name != "each_time":
            print(x.round(3).to_string(index=False), "\n")
