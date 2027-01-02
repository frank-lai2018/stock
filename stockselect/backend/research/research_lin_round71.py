"""Round 71. Long lower shadows of the index, his "pile lines": do they mark the end of a fall, and should the two rule sets ignore the season line while the low of such a day holds?
Definitions, questions and gates were fixed first in research/lin_round71/design.md before any return of this round was computed.
Settings and weekdays are those of round 62, the engine is that of round 67; no database writes, and nothing official changes."""
import argparse
import json
import os
import time
import urllib.parse
import urllib.request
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
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round71"
CACHE = r57.CACHE.parent / "lin_round71"
SEED, DRAWS, WORLDS, SEASON, SURE = 71, 10000, 1000, 60, .02
BACK, SIZE, PART, AHEAD, APART, TWICE = 10, 1., .45, 20, 20, (5, 60)
SLOWER = dict(week=("W-SUN", 4, 2.), month=("ME", 3, 3.))                   # period, how many earlier ones the low undercuts, least lower shadow in percent
LENGTHS, NAMED = (20, 40, 60), pd.to_datetime(["2026-10-19", "2026-11-02", "2026-11-04", "2026-12-16"])
CLAIMS = dict(rise="接著會漲", gap="隔天跳空開高", holds="地板守得住", twice="雙地樁線，準備起飛", month="月 K 留長下影線，會繼續漲")
RULES = ("both", "buy")
WAYS = dict(now="現行規則", both="地板還在就不看季線", buy="地板還在就照買、該賣照賣", both_random="隨便挑創新低的日子，不看季線", buy_random="隨便挑創新低的日子，照買")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- the candles ----------

def fetch():
    """Open, high, low and close of TAIEX from the free public API, and twelve random months from the exchange itself."""
    def get(url):
        with urllib.request.urlopen(url, timeout=90) as r:
            return json.load(r)
    d = get("https://api.finmindtrade.com/api/v4/data?" + urllib.parse.urlencode(dict(dataset="TaiwanStockPrice", data_id="TAIEX", start_date="1998-01-01", end_date="2026-12-24")))["data"]
    (CACHE / "taiex.json").write_text(json.dumps(d))
    months = pd.period_range("1999-01", "2026-12", freq="M")
    official = []
    for m in sorted(np.random.default_rng([SEED, 9]).choice(len(months), 12, replace=False)):
        got = get(f"https://www.twse.com.tw/rwd/zh/TAIEX/MI_5MINS_HIST?date={months[m].strftime('%Y%m')}01&response=json")
        assert got["stat"] == "OK", got
        official += got["data"]
        time.sleep(4)
    (CACHE / "official.json").write_text(json.dumps(official))


@lru_cache(maxsize=1)
def candles():
    d = pd.DataFrame(json.loads((CACHE / "taiex.json").read_text()))
    return d.set_index(pd.DatetimeIndex(d["date"], name="date"))[["open", "max", "min", "close"]].rename(columns=dict(max="high", min="low")).astype(float)


def same_source():
    """The closes against those the other rounds use, and the twelve months against the exchange."""
    o, x = candles(), r67.taiex()
    number = lambda v: float(v.replace(",", ""))
    rows = [(pd.Timestamp(int(y) + 1911, int(m), int(d)), *map(number, r[1:])) for r in json.loads((CACHE / "official.json").read_text()) for y, m, d in [r[0].strip().split("/")]]
    t = pd.DataFrame(rows, columns=["date", *o.columns]).set_index("date")
    mine = o[o.index.to_period("M").isin(t.index.to_period("M"))]
    return pd.DataFrame([dict(source="資料庫收盤", days=len(x), missing=int(len(x.index.symmetric_difference(o.index))), differ=int((abs(o.close - x) > .02).sum())),
                         dict(source="證交所開高低收", days=len(t), missing=int(len(t.index.symmetric_difference(mine.index))), differ=int((abs(mine - t) > .02).any(axis=1).sum()))])


def marks(o, back=BACK, size=SIZE):
    """new: the low undercuts the lows of the `back` periods before, and the range is wide enough to hold such a shadow; pile: it closed far above that low."""
    p, body = o.close.shift(), o[["open", "close"]].min(axis=1)
    lower, upper, reach = body - o.low, o.high - o[["open", "close"]].max(axis=1), o.high - o.low
    new = (o.low < o.low.rolling(back).min().shift()) & (100 * reach / p >= size)
    return pd.DataFrame(dict(new=new, pile=new & (100 * lower / p >= size) & (lower >= PART * reach) & (lower > upper), shadow=100 * lower / p, part=100 * lower / reach))


def slower(o, freq):
    """Weeks or months as one candle each, dated by their last trading day; the last one is not over yet and is left out."""
    return o.assign(day=o.index).resample(freq).agg(dict(open="first", high="max", low="min", close="last", day="last")).dropna().iloc[:-1].set_index("day")


def firsts(at, apart=APART):
    """Of days that follow each other within `apart` trading days only the first one counts."""
    out = []
    for i in at:
        if not out or i - out[-1] > apart:
            out.append(int(i))
    return np.array(out, int)


def second_one(at, every, near=TWICE):
    """Those of `at` that had another one of `every` between 5 and 60 trading days before."""
    return np.array([i for i in at if ((i - every >= near[0]) & (i - every <= near[1])).any()], int)


# ---------- first part: the index ----------

def outcomes(o):
    """After every evening: the gain from the next opening to the n-th close, the gap at the next opening, and how low it closed within 20 days, all in percent of the close or opening it starts from."""
    c, start = o.close, o.open.shift(-1)
    out = {f"after_{n}": 100 * (c.shift(-n) / start - 1) for n in (5, AHEAD, 60)}
    lowest = pd.concat([c.shift(-k) for k in range(1, AHEAD + 1)], axis=1)
    return pd.DataFrame(out | dict(gap=100 * (start / c - 1), lowest=(100 * (lowest.min(axis=1) / c - 1)).where(lowest.notna().all(axis=1)), room=100 * (o.low / c - 1), next=100 * (c.shift(-1) / c - 1)))


def pool_of(events, new, fine, years=None):
    """For each event the days it is compared with: of the same year, falling to a new low as well."""
    at = np.flatnonzero(new & fine)
    return [at if years is None else at[years[at] == years[i]] for i in events]


def against(events, pools, value, room, rng, draws=DRAWS):
    """Mean of the events, the usual mean, and how often random days of the pools do at least as well, or no better. With room: percent that did not close below their own low; a random day has to fall by as much."""
    if room is None:
        actual, others = value[events], [value[p] for p in pools]
    else:
        actual, others = 100. * (value[events] >= room[events] - 1e-9), [100. * (value[p] >= room[i] - 1e-9) for i, p in zip(events, pools)]
    luck = np.mean([v[rng.integers(0, len(v), draws)] for v in others], axis=0)
    mean = float(actual.mean())
    return actual, mean, float(np.mean([v.mean() for v in others])), float((luck >= mean - 1e-9).mean()), float((luck <= mean + 1e-9).mean())


def judged(above, below):
    return "說對了" if above < SURE else "說反了" if below < SURE else "看不出來"


def questions(o):
    """For every claim: events, their pools, the outcome and, for the floor, the distance to the low."""
    m, r, years = marks(o), outcomes(o), o.index.year.to_numpy()
    every = np.flatnonzero(m.pile)
    at, out = firsts(every), {}
    for name, column, events in (("rise", f"after_{AHEAD}", at), ("gap", "gap", at), ("holds", "lowest", at), ("twice", f"after_{AHEAD}", second_one(at, every))):
        v = r[column].to_numpy()
        fine = np.isfinite(v)
        events = events[fine[events]]
        out[name] = (events, pool_of(events, m.new.to_numpy(), fine, years), v, r.room.to_numpy() if name == "holds" else None, o.index)
    s = slower(o, SLOWER["month"][0])
    k, v = marks(s, *SLOWER["month"][1:]), outcomes(s).next.to_numpy()
    fine = np.isfinite(v)
    events = np.flatnonzero(k.pile & fine)
    out["month"] = (events, pool_of(events, k.new.to_numpy(), fine), v, None, s.index)
    return out


def claims(o):
    rows = []
    for i, (name, (events, pools, v, room, _)) in enumerate(questions(o).items()):
        actual, mean, usual, above, below = against(events, pools, v, room, np.random.default_rng([SEED, 1, i]))
        rows.append(dict(claim=name, times=len(events), good=int((actual > 0).sum()), mean=mean, median=float(np.median(actual)), usual=usual, pool=float(np.mean([len(p) for p in pools])), above=above, below=below, answer=judged(above, below)))
    return pd.DataFrame(rows)


def fake_claims(o, worlds=WORLDS, draws=2000):
    """The same questions with a random day of the same year and the same kind in place of every event."""
    rows = []
    for i, (name, (events, pools, v, room, _)) in enumerate(questions(o).items()):
        rng, got = np.random.default_rng([SEED, 2, i]), []
        for _ in range(worlds):
            fake = np.array([p[rng.integers(0, len(p))] for p in pools])
            *_, above, below = against(fake, pools, v, room, rng, draws)
            got.append(judged(above, below))
        rows.append(dict(claim=name, right=100 * np.mean([g == "說對了" for g in got]), wrong=100 * np.mean([g == "說反了" for g in got])))
    return pd.DataFrame(rows)


def each_time(o):
    """Every pile line with what followed, also those that the first part counts only once."""
    m, r = marks(o), outcomes(o)
    at = np.flatnonzero(m.pile)
    under = (o.close < o.close.rolling(SEASON).mean()).to_numpy()
    x = pd.DataFrame(dict(day=o.index[at], low=o.low.iloc[at].to_numpy(), close=o.close.iloc[at].to_numpy(), shadow=m.shadow.iloc[at].to_numpy(), part=m.part.iloc[at].to_numpy(), under_season=under[at], counted=np.isin(at, firsts(at)), twice=np.isin(at, second_one(at, at)), named=o.index[at].isin(NAMED)))
    broken = [next((k for k in range(1, AHEAD + 1) if i + k < len(o) and o.close.iloc[i + k] < o.low.iloc[i]), 0) for i in at]
    return x.assign(gap=r.gap.iloc[at].to_numpy(), after_5=r.after_5.iloc[at].to_numpy(), after_20=r[f"after_{AHEAD}"].iloc[at].to_numpy(), broken=broken)


def extra(o):
    """Only to explain: other horizons, times, places and lengths of the shadow, and weeks as candles."""
    m, r, years = marks(o), outcomes(o), o.index.year.to_numpy()
    under, new, at = (o.close < o.close.rolling(SEASON).mean()).to_numpy(), m.new.to_numpy(), firsts(np.flatnonzero(m.pile))
    long = m.shadow.to_numpy() >= np.median(m.shadow.to_numpy()[at])
    all_days, rows = np.ones(len(o), bool), []
    cases = [("抱 5 天", "after_5", at, all_days), ("抱 60 天", "after_60", at, all_days)]
    for column, tail in ((f"after_{AHEAD}", ""), ("lowest", "，地板")):
        cases += [("加權在季線下" + tail, column, at[under[at]], under), ("1999–2011 年" + tail, column, at[years[at] < 2012], all_days), ("2012–2026 年" + tail, column, at[years[at] >= 2012], all_days),
                  ("下影線長的一半" + tail, column, at[long[at]], all_days), ("下影線短的一半" + tail, column, at[~long[at]], all_days)]
    for k, (name, column, events, some) in enumerate(cases):
        v = r[column].to_numpy()
        fine = np.isfinite(v)
        events = events[fine[events]]
        actual, mean, usual, above, _ = against(events, pool_of(events, new & some, fine, years), v, r.room.to_numpy() if column == "lowest" else None, np.random.default_rng([SEED, 3, k]))
        rows.append(dict(name=name, times=len(events), good=int((actual > 0).sum()), mean=mean, usual=usual, above=above))
    s = slower(o, SLOWER["week"][0])
    w, v = marks(s, *SLOWER["week"][1:]), 100 * (s.close.shift(-4) / s.close - 1).to_numpy()
    fine = np.isfinite(v)
    events = firsts(np.flatnonzero(w.pile & fine), 4)
    actual, mean, usual, above, _ = against(events, pool_of(events, w.new.to_numpy(), fine, s.index.year.to_numpy()), v, None, np.random.default_rng([SEED, 3, 99]))
    return pd.DataFrame([*rows, dict(name="週 K 地樁線，之後 4 週", times=len(events), good=int((actual > 0).sum()), mean=mean, usual=usual, above=above)])


def today(o):
    """Would the season line be ignored tonight?"""
    m = marks(o)
    i = int(np.flatnonzero(m.pile)[-1])
    return pd.DataFrame([dict(day=o.index[-1], close=o.close.iloc[-1], season=o.close.rolling(SEASON).mean().iloc[-1], last_pile=o.index[i], floor=o.low.iloc[i], days_since=len(o) - 1 - i, holds=bool((o.close.iloc[i + 1:] >= o.low.iloc[i]).all()))])


def first():
    o = candles()
    for name, table in (("same_source", same_source()), ("claims", claims(o)), ("fake", fake_claims(o)), ("each_time", each_time(o)), ("extra", extra(o)), ("today", today(o))):
        save(table, name)
        yield read(name)


# ---------- second part: accounts ----------

def floors(o, at, length):
    """Evenings on which a floor stands: at most `length` trading days since one of `at`, that day included, and no close below its low since."""
    c, low, on = o.close.to_numpy(), o.low.to_numpy(), np.zeros(len(o), bool)
    for i in at:
        k = c[i:i + length]
        fell = np.flatnonzero(k < low[i])
        on[i:i + (fell[0] if len(fell) else len(k))] = True
    return on


def random_days(o, n):
    """For every pile line another day of the same year that fell to a new low but closed near it; all of them if there are not enough."""
    m, years, rng, out = marks(o), o.index.year.to_numpy(), np.random.default_rng([SEED, 3, n]), []
    for y in np.unique(years[m.pile]):
        others, many = np.flatnonzero((m.new & ~m.pile).to_numpy() & (years == y)), int((m.pile.to_numpy() & (years == y)).sum())
        out.extend(rng.choice(others, min(many, len(others)), replace=False))
    return np.sort(np.array(out, int))


def seen(z, o, at, length):
    return pd.Series(floors(o, at, length), o.index).reindex(z.days, fill_value=False).to_numpy(bool)


def settings():
    z, rng = r62.settings(), np.random.default_rng([SEED, 4])
    return z.assign(length=np.array(LENGTHS)[rng.permutation(np.arange(len(z)) % len(LENGTHS))])


def ways(who):
    return RULES if who == "others" else (*RULES, *(f"{r}_random" for r in RULES))


def trial(case):
    who, key, rows = case
    out, grown, zs = [], {}, [r61.market(who, key, x, r61.DAYS[x["day"]]) for x in rows]
    lots, o = r67.shared_lots(zs), candles()
    piles = np.flatnonzero(marks(o).pile)
    for x, z in zip(rows, zs):
        up = dict(true=seen(z, o, piles, x["length"]), random=seen(z, o, random_days(o, x["n"]), x["length"]))
        on = r67.chosen(z).any(axis=1)
        ms = [r67.seen_as(z, way.split("_")[0], up["random" if way.endswith("_random") else "true"]) for way in ways(who)]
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
                      ("換一群股票也有用", min(middle.cagr["others", s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS), ("贏過隨便挑創新低的日子", min(over[who, s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS))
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
    p.add_argument("stage", choices=["fetch", "index", "accounts", "summary"])
    p.add_argument("--workers", type=int, default=2)
    a = p.parse_args()
    for folder in (OUT, CACHE):
        folder.mkdir(parents=True, exist_ok=True)
    if a.stage == "fetch":
        fetch()
    elif a.stage == "accounts":
        everything(a.workers)
    else:
        for x in first() if a.stage == "index" else second():
            print(x.round(3).to_string(index=False), "\n")
