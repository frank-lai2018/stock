"""Round 72. Is it the bottom when foreign investors sell like mad, and does the index stop falling once they turn to buying? Should the two rule sets ignore the season line then?
Definitions, questions and gates were fixed first in research/lin_round72/design.md before any return of this round was computed.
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
import research_lin_round71 as r71

r64, r62, r61, r57, r52 = r67.r64, r67.r62, r67.r61, r67.r57, r67.r52
FULL, LABEL, SPANS, NOW, WHO = r62.FULL, r62.LABEL, r62.SPANS, r62.NOW, r61.WHO
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round72"
CACHE = r57.CACHE.parent / "lin_round72"
SEED, DRAWS, WORLDS, SEASON, SURE = 72, 10000, 1000, 60, .03
SUM, LAST, LOWEST, TURN, RECENT = 5, 240, .05, 3, 20                         # five days together, against 240 before, lowest 5%; third day of buying, within 20 days
AHEAD, APART, CLOSE, FEWEST = 20, 20, 1., 10
LENGTHS = (10, 20, 40)
CLAIMS = dict(mad="外資賣到瘋就是底部", record="史上大賣超，彎腰撿便宜", turn="外資由賣轉買，台股就止跌")
PAST = dict(mad=SUM, record=1, turn=TURN)                                    # days of the index an event is matched on
RULES = ("mad", "turn")
WAYS = dict(now="現行規則", mad="外資賣到瘋就進場", turn="外資轉買就進場", mad_random="換個時間，不看季線（賣到瘋）", turn_random="換個時間，不看季線（轉買）")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- what foreign investors did ----------

def fetch():
    """Daily buying and selling of the whole market from the free public API, and forty random days from the exchange itself."""
    def get(url):
        with urllib.request.urlopen(url, timeout=90) as r:
            return json.load(r)
    d = get("https://api.finmindtrade.com/api/v4/data?" + urllib.parse.urlencode(dict(dataset="TaiwanStockTotalInstitutionalInvestors", start_date="2000-01-01", end_date="2026-12-24")))["data"]
    (CACHE / "total.json").write_text(json.dumps(d))
    days, official = sorted({r["date"] for r in d}), {}
    for k in sorted(np.random.default_rng([SEED, 9]).choice(len(days), 40, replace=False)):
        got = get(f"https://www.twse.com.tw/rwd/zh/fund/BFI82U?type=day&dayDate={days[k].replace('-', '')}&response=json")
        assert got["stat"] == "OK", got
        official[days[k]] = got["data"]
        time.sleep(3.5)
    (CACHE / "official.json").write_text(json.dumps(official))


@lru_cache(maxsize=1)
def market():
    """Open, close and turnover of TAIEX, and what foreign investors bought more than they sold, both in 100 million dollars."""
    t = pd.DataFrame(json.loads((r71.CACHE / "taiex.json").read_text()))
    t.index = pd.DatetimeIndex(t.pop("date"), name="date")
    x = pd.DataFrame(json.loads((CACHE / "total.json").read_text()))
    x = x[x["name"].isin(["Foreign_Investor", "Foreign_Dealer_Self"])]
    net = ((x.buy - x.sell) / 1e8).groupby(pd.to_datetime(x.date)).sum()
    o = pd.DataFrame(dict(open=t.open, close=t.close, money=t.Trading_money / 1e8)).loc[net.index[0]:].astype(float)
    return o.assign(net=net)


def same_source():
    x, o = r67.taiex(), market()
    number = lambda v: float(v.replace(",", ""))
    theirs = {pd.Timestamp(d): sum(number(r[3]) for r in rows if r[0].startswith("外資")) / 1e8 for d, rows in json.loads((CACHE / "official.json").read_text()).items()}
    return pd.DataFrame([dict(source="加權指數交易日", days=len(o), missing=int(len(x.loc[o.index[0]:].index.symmetric_difference(o.net.dropna().index))), differ=int((abs(o.close - x.reindex(o.index)) > .02).sum())),
                         dict(source="證交所外資買賣差額", days=len(theirs), missing=int(sum(d not in o.index for d in theirs)), differ=int(sum(abs(o.net[d] - v) > 1e-6 for d, v in theirs.items())))])


def signals(o):
    """mad: selling of five days weighs as much as in the worst 5% of the 240 days before; record: one day sold more than any of them; turn: third day of buying in a row, soon after such selling."""
    share, one = 100 * o.net.rolling(SUM).sum() / o.money.rolling(SUM).sum(), 100 * o.net / o.money
    mad = share <= share.shift().rolling(LAST).quantile(LOWEST)
    bought = o.net > 0
    third = bought & bought.shift(1, fill_value=False) & bought.shift(2, fill_value=False) & ~bought.shift(3, fill_value=True)
    recent = mad.astype(float).rolling(RECENT, min_periods=1).max().shift(TURN).fillna(0) > 0
    return pd.DataFrame(dict(mad=mad, record=one < one.shift().rolling(LAST).min(), turn=third & recent, share=share, one=one))


# ---------- first part: the index ----------

def gains(o, n):
    """From the next opening to the n-th close after this evening, in percent."""
    return (100 * (o.close.shift(-n) / o.open.shift(-1) - 1)).to_numpy()


def pool_of(events, past, fine, years, close=CLOSE, fewest=FEWEST):
    """For each event the days of the same year on which the index had moved about as much; at least the ten closest."""
    out = []
    for i in events:
        at = np.flatnonzero((years == years[i]) & fine & np.isfinite(past))
        apart = abs(past[at] - past[i])
        near = at[apart <= close]
        out.append(near if len(near) >= fewest else np.sort(at[np.argsort(apart, kind="stable")[:fewest]]))
    return out


def against(events, pools, value, rng, draws=DRAWS):
    """Mean of the events, the usual mean, and how often random days of the pools do at least as well, or no better."""
    actual = value[events]
    luck = np.mean([value[p][rng.integers(0, len(p), draws)] for p in pools], axis=0)
    mean = float(actual.mean())
    return actual, mean, float(np.mean([value[p].mean() for p in pools])), float((luck >= mean - 1e-9).mean()), float((luck <= mean + 1e-9).mean())


def judged(above, below):
    return "說對了" if above < SURE else "說反了" if below < SURE else "看不出來"


def asked(o, name, ahead=AHEAD, some=None, matched=True):
    """Events of a claim with a known outcome, each with the days it is compared with."""
    value, years = gains(o, ahead), o.index.year.to_numpy()
    fine, past = np.isfinite(value), (100 * (o.close / o.close.shift(PAST[name]) - 1)).to_numpy()
    events = r71.firsts(np.flatnonzero(signals(o)[name]), APART)
    events = events[fine[events] & (True if some is None else some[events])]
    return events, pool_of(events, past, fine, years) if matched else [np.flatnonzero((years == years[i]) & fine) for i in events], value


def claims(o):
    rows = []
    for i, name in enumerate(CLAIMS):
        events, pools, v = asked(o, name)
        actual, mean, usual, above, below = against(events, pools, v, np.random.default_rng([SEED, 1, i]))
        rows.append(dict(claim=name, times=len(events), up=int((actual > 0).sum()), mean=mean, median=float(np.median(actual)), usual=usual, pool=float(np.mean([len(p) for p in pools])), above=above, below=below, answer=judged(above, below)))
    return pd.DataFrame(rows)


def fake_claims(o, worlds=WORLDS, draws=2000):
    """The same questions with a random comparable day in place of every event."""
    rows = []
    for i, name in enumerate(CLAIMS):
        (events, pools, v), rng, got = asked(o, name), np.random.default_rng([SEED, 2, i]), []
        for _ in range(worlds):
            *_, above, below = against(np.array([p[rng.integers(0, len(p))] for p in pools]), pools, v, rng, draws)
            got.append(judged(above, below))
        rows.append(dict(claim=name, right=100 * np.mean([g == "說對了" for g in got]), wrong=100 * np.mean([g == "說反了" for g in got])))
    return pd.DataFrame(rows)


def each_time(o):
    """Every event that the first part counts, with what came before and after."""
    s, under, rows = signals(o), o.close < o.close.rolling(SEASON).mean(), []
    v = {n: gains(o, n) for n in (5, AHEAD, 60)}
    for name in CLAIMS:
        past = 100 * (o.close / o.close.shift(PAST[name]) - 1)
        for i in r71.firsts(np.flatnonzero(s[name]), APART):
            rows.append(dict(claim=name, day=o.index[i], net=o.net.iloc[i], share=s["one" if name == "record" else "share"].iloc[i], close=o.close.iloc[i], under_season=bool(under.iloc[i]), before=past.iloc[i], **{f"after_{n}": v[n][i] for n in v}))
    return pd.DataFrame(rows)


def extra(o):
    """Only to explain: other horizons, times and places, and compared with any day of the same year."""
    under, late, rows = (o.close < o.close.rolling(SEASON).mean()).to_numpy(), np.asarray(o.index.year >= 2012), []
    for i, name in enumerate(CLAIMS):
        for k, (what, ahead, some, matched) in enumerate((("抱 5 天", 5, None, True), ("抱 60 天", 60, None, True), ("2004–2011 年", AHEAD, ~late, True), ("2012–2026 年", AHEAD, late, True), ("加權在季線下", AHEAD, under, True), ("和同一年隨便哪一天比", AHEAD, None, False))):
            events, pools, v = asked(o, name, ahead, some, matched)
            actual, mean, usual, above, below = against(events, pools, v, np.random.default_rng([SEED, 3, i, k]))
            rows.append(dict(claim=name, name=what, times=len(events), up=int((actual > 0).sum()), mean=mean, usual=usual, above=above, below=below))
    return pd.DataFrame(rows)


def today(o):
    s = signals(o)
    last = {f"last_{k}": o.index[np.flatnonzero(s[k])[-1]] for k in CLAIMS}
    since = {f"since_{k}": len(o) - 1 - int(np.flatnonzero(s[k])[-1]) for k in CLAIMS}
    return pd.DataFrame([dict(day=o.index[-1], close=o.close.iloc[-1], season=o.close.rolling(SEASON).mean().iloc[-1], net=o.net.iloc[-1], share=s.share.iloc[-1], **last, **since)])


def first():
    o = market()
    for name, table in (("same_source", same_source()), ("claims", claims(o)), ("fake", fake_claims(o)), ("each_time", each_time(o)), ("extra", extra(o)), ("today", today(o))):
        save(table, name)
        yield read(name)


# ---------- second part: accounts ----------

def after(flags, length):
    """These days and the `length` - 1 days behind each of them."""
    return pd.Series(flags, dtype=float).rolling(length, min_periods=1).max().to_numpy() > 0


def moved(flags, years, n):
    """The days of every year pushed on together by the same random number of days, around the end of the year."""
    out = np.zeros(len(flags), bool)
    for y in np.unique(years):
        at = np.flatnonzero(years == y)
        out[at] = np.roll(flags[at], int(np.random.default_rng([SEED, 3, n, y]).integers(1, len(at))))
    return out


def seen(days, o, flags, length):
    return pd.Series(after(flags, length), o.index).reindex(days, fill_value=False).to_numpy(bool)


def settings():
    z, rng = r62.settings(), np.random.default_rng([SEED, 4])
    return z.assign(length=np.array(LENGTHS)[rng.permutation(np.arange(len(z)) % len(LENGTHS))])


def ways(who):
    return RULES if who == "others" else (*RULES, *(f"{r}_random" for r in RULES))


def trial(case):
    who, key, rows = case
    out, grown, zs = [], {}, [r61.market(who, key, x, r61.DAYS[x["day"]]) for x in rows]
    lots, o = r67.shared_lots(zs), market()
    s, by_year = signals(o), o.index.year.to_numpy()
    for x, z in zip(rows, zs):
        up = {way: seen(z.days, o, moved(s[way.split("_")[0]].to_numpy(), by_year, x["n"]) if way.endswith("_random") else s[way].to_numpy(), x["length"]) for way in ways(who)}
        on = r67.chosen(z).any(axis=1)
        ms = [r67.seen_as(z, "both", up[way]) for way in ways(who)]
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
                      ("換一群股票也有用", min(middle.cagr["others", s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS), ("贏過換個時間", min(over[who, s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS))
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
