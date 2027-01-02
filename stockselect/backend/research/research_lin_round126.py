"""Round 126. Foreign investors are short a record number of index futures: only hedging, or a warning?
Definitions, questions and thresholds were fixed first in research/lin_round126/design.md before any return of this round was computed.
Candles are those of round 71, days are matched as in round 72; no accounts unless an answer calls for them, no database writes, and nothing official changes."""
import argparse
import json
import os
import time
import urllib.request
from functools import lru_cache
from pathlib import Path

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

import research_lin_round71 as r71
import research_lin_round72 as r72

OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round126"
CACHE = r72.CACHE.parent / "lin_round126"
SEED, DRAWS, WORLDS, SURE = 126, 10000, 1000, .03
AHEAD, APART, LAST = 20, 20, 240
NEAR, HIGHEST, MORE = .97, 60, 4                                             # within 3% of the highest price of 60 days; four days of more shorts
DROP, COVERED = -1., .9                                                      # an index down 1%; covering among the largest tenth of 240 days
NAMES = dict(record="空單創一年新高", warning="高檔黑 K 加空單連增", covered="大跌日大幅回補")
PAST = dict(record=5, warning=MORE, covered=1)                               # days of the index an event is matched on
SIGN = dict(record=1, warning=-1, covered=1)                                 # which way he says the index goes; for record: not down
QUOTED = {"2025-07-14": -59873, "2026-05-08": -54530}                        # contracts he read out on air, to the last digit or as "nearly sixty thousand"
NAMED = dict(warning="2026-05-08", covered="2026-12-07")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


def fetch():
    """Open interest of the three institutions in TX futures, one file a year, from the free public API."""
    for y in range(2011, 2027):
        f = CACHE / f"tx_{y}.json"
        if not f.exists():
            url = f"https://api.finmindtrade.com/api/v4/data?dataset=TaiwanFuturesInstitutionalInvestors&data_id=TX&start_date={y}-01-01&end_date={y}-12-31"
            with urllib.request.urlopen(url, timeout=60) as r:
                got = json.load(r)
            assert got["status"] == 200, got
            f.write_text(json.dumps(got["data"], ensure_ascii=False), encoding="utf-8")
            time.sleep(2)


@lru_cache(maxsize=1)
def held():
    """Contracts foreign investors are long minus short at the end of every day."""
    x = pd.concat([pd.DataFrame(json.loads(f.read_text(encoding="utf-8"))) for f in sorted(CACHE.glob("tx_*.json"))])
    x = x[x.institutional_investors == "外資"]
    net = (x.long_open_interest_balance_volume - x.short_open_interest_balance_volume).astype(float)
    net.index = pd.DatetimeIndex(x.date, name="date")
    return net.sort_index()


@lru_cache(maxsize=1)
def market():
    """The index since 2011 with foreign positions; sixty days of prices before that are kept for the highest price."""
    c = r71.candles().loc["2010-06":]
    return c.assign(net=held().reindex(c.index), top=c.high.rolling(HIGHEST).max(), today=100 * (c.close / c.close.shift() - 1)).loc["2011":]


def signals(x):
    change, black = x.net.diff(), x.close < x.open
    more = (change < 0).astype(float).rolling(MORE).min() == 1
    return pd.DataFrame(dict(record=(x.net < 0) & (x.net < x.net.shift().rolling(LAST).min()),
                             warning=black & (x.close >= NEAR * x.top) & more,
                             covered=black & (x.today <= DROP) & (change > change.shift().rolling(LAST).quantile(COVERED))))


def checks(x):
    s = signals(x)
    rows = [dict(check="期貨與加權指數的交易日不同", value=len(held().loc[:x.index[-1]].index.symmetric_difference(x.index)), wanted=0), dict(check="沒有外資部位的日子", value=int(x.net.isna().sum()), wanted=0)]
    rows += [dict(check=f"{d} 外資淨部位", value=int(x.net[d]), wanted=v) for d, v in QUOTED.items()]
    rows += [dict(check=f"{d} 抓到{NAMES[k]}", value=int(s.loc[d, k]), wanted=1) for k, d in NAMED.items()]
    return pd.DataFrame(rows)


def events_of(x, name, ahead=AHEAD, some=None):
    """Events with a known outcome, first ones only, and the movement of the index they are matched on."""
    value, past = r72.gains(x, ahead), (100 * (x.close / x.close.shift(PAST[name]) - 1)).to_numpy()
    at = r71.firsts(np.flatnonzero(signals(x)[name]), APART)
    return at[np.isfinite(value[at]) & np.isfinite(past[at]) & (True if some is None else some[at])], value, past


def asked(x, name, ahead=AHEAD, some=None, among=None):
    """The events, and for each the days of the same year on which the index had moved about as much."""
    at, value, past = events_of(x, name, ahead, some)
    fine = np.isfinite(value) & (True if among is None else among)
    return at, r72.pool_of(at, past, fine, x.index.year.to_numpy()), value


def judged(name, up, down):
    """up and down: how often random days do at least as well, and no better."""
    if name == "record":
        return "說反了" if down < SURE else "沒有被推翻"
    right, wrong = (up, down) if SIGN[name] > 0 else (down, up)
    return "說對了" if right < SURE else "說反了" if wrong < SURE else "看不出來"


def compared(at, pools, v, rng, draws=DRAWS):
    luck, mean = np.mean([v[p][rng.integers(0, len(p), draws)] for p in pools], axis=0), float(v[at].mean())
    low, high = np.quantile(mean - luck, (.025, .975))
    return dict(times=len(at), up_times=int((v[at] > 0).sum()), mean=mean, median=float(np.median(v[at])), usual=float(np.mean([v[p].mean() for p in pools])), low=float(low), high=float(high),
                up=float((luck >= mean - 1e-9).mean()), down=float((luck <= mean + 1e-9).mean()))


def claims(x):
    rows = []
    for i, name in enumerate(NAMES):
        at, pools, v = asked(x, name)
        got = compared(at, pools, v, np.random.default_rng([SEED, 1, i]))
        rows.append(dict(claim=name, **got, pool=float(np.mean([len(p) for p in pools])), answer=judged(name, got["up"], got["down"])))
    return pd.DataFrame(rows)


def fake_claims(x, worlds=WORLDS, draws=2000, seed=2):
    """The same questions with a random comparable day in place of every event."""
    rows = []
    for i, name in enumerate(NAMES):
        (_, pools, v), rng, got = asked(x, name), np.random.default_rng([SEED, seed, i]), []
        for _ in range(worlds):
            r = compared(np.array([p[rng.integers(0, len(p))] for p in pools]), pools, v, rng, draws)
            got.append(judged(name, r["up"], r["down"]))
        rows.append(dict(claim=name, right=100 * np.mean([g == "說對了" for g in got]), wrong=100 * np.mean([g == "說反了" for g in got])))
    return pd.DataFrame(rows)


def fake_again(x):
    """Five times as many worlds with more draws, added after one share of the first thousand came out above the limit of 4%."""
    return fake_claims(x, 5 * WORLDS, 5000, 6)


def each_time(x):
    s, rows, v = signals(x), [], {n: r72.gains(x, n) for n in (5, AHEAD, 60)}
    for name in NAMES:
        past = 100 * (x.close / x.close.shift(PAST[name]) - 1)
        for i in r71.firsts(np.flatnonzero(s[name]), APART):
            rows.append(dict(claim=name, day=x.index[i], net=x.net.iloc[i], change=x.net.diff().iloc[i], close=x.close.iloc[i], before=past.iloc[i], **{f"after_{n}": v[n][i] for n in v}))
    return pd.DataFrame(rows)


def extra(x):
    """Only to explain: other horizons, the two halves, and a warning against other black days near the highest price."""
    late, near, rows = np.asarray(x.index.year >= 2019), ((x.close < x.open) & (x.close >= NEAR * x.top)).to_numpy(), []
    for i, name in enumerate(NAMES):
        cases = [("看 5 天", 5, None, None), ("看 60 天", 60, None, None), ("2011–2018 年", AHEAD, ~late, None), ("2019–2026 年", AHEAD, late, None)]
        for k, (what, ahead, some, among) in enumerate(cases + ([("只和其他高檔黑 K 比", AHEAD, None, near)] if name == "warning" else [])):
            rows.append(dict(claim=name, name=what, **compared(*asked(x, name, ahead, some, among), np.random.default_rng([SEED, 3, i, k]))))
    return pd.DataFrame(rows)


def record_details(x):
    """Descriptive only. Keep each original comparison pool when examining the influence of individual records."""
    at, pools, value = asked(x, "record")
    observed = value[at]
    usual = np.array([value[p].mean() for p in pools])
    return pd.DataFrame(dict(day=x.index[at], observations=[len(p) for p in pools],
                             observed=observed, usual=usual, gap=observed - usual))


def everything():
    x = market()
    got = checks(x)
    assert (got.value == got.wanted).all(), got
    for name, table in (("checks", got), ("claims", claims(x)), ("fake", fake_claims(x)), ("each_time", each_time(x)), ("extra", extra(x)), ("record_details", record_details(x))):
        save(table, name)
        yield name, read(name)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["fetch", "index", "again"])
    a = p.parse_args()
    for folder in (OUT, CACHE):
        folder.mkdir(parents=True, exist_ok=True)
    if a.stage == "fetch":
        fetch()
    elif a.stage == "again":
        save(fake_again(market()), "fake_again")
        print(read("fake_again").to_string(index=False))
    else:
        for name, t in everything():
            if name != "each_time":
                print(t.round(3).to_string(index=False), "\n")
