"""Round 67. "As long as the annual line points up, the market has not turned bearish": is that true of the index, and do the two rule sets gain if they act on it?
Definitions, questions and gates were fixed first in research/lin_round67/design.md before any return of this round was computed.
Settings and weekdays are those of round 62; no database writes, and nothing official changes."""
import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np
import pandas as pd

import research_lin_round62 as r62
import research_lin_round63 as r63
import research_lin_round64 as r64

r61, r60, r57, r52 = r62.r61, r62.r60, r62.r57, r62.r52
FULL, LABEL, SPANS, ALL, NOW, WHO = r62.FULL, r62.LABEL, r62.SPANS, r62.ALL, r62.NOW, r61.WHO
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round67"
CACHE = r57.CACHE.parent / "lin_round67"
SEED, FAKES = 67, 1000
LINES, BACKS, YEAR, SEASON = (220, 240, 260), (1, 5, 20), 240, 60          # days in the annual line, days back it is compared with; the ones used in words
AHEAD, FALL, APART, CALM = 60, .10, 240, 20                                # days ahead, size of a big fall, least shift of the time axis, days without the state before a new episode
LATER = (20, 60, 120)
WAYS = dict(now="現行規則", both="照多頭做", buy="只放寬買", hold="只少賣", both_blind="兩邊都不看大盤", buy_blind="買的時候不看大盤", hold_blind="大盤轉弱也不賣")
RULES = ("both", "buy", "hold")
CLAIMS = dict(rise="年線往上，之後比較會漲", calm="年線往上，之後比較不會大跌")
ERAS = {"1999-2011": ("1999", "2011"), "2012-2026": ("2012", "2026")}


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- the index and its annual line ----------

@lru_cache(maxsize=1)
def taiex():
    """Daily closes of TAIEX since January 1999."""
    d = pd.DataFrame(json.loads((CACHE / "taiex_finmind.json").read_text(encoding="utf-8"))["data"])
    return pd.Series(d.close.to_numpy(float), pd.to_datetime(d.date), name="close").sort_index()


def rising(close, line, back):
    """Is the average of `line` days higher than `back` days ago? Days without an answer count as falling."""
    level = close.rolling(line).mean()
    return level > level.shift(back)


def same_index():
    """The new closes against those the accounts use."""
    rows, x = [], taiex()
    for key in LABEL:
        tw = r61.b43.market(key, r61.b43.STEPS[-1]).tw
        y = x.reindex(tw.index)
        rows.append(dict(source=f"研究快取 {key}", days=len(tw), absent=int(y.isna().sum()), largest_gap_pct=100 * float((y / tw - 1).abs().max())))
    return pd.DataFrame(rows)


# ---------- first part: is it true of the index? ----------

def outcomes(close, days=AHEAD, fall=FALL):
    """Percent to the close `days` later, and whether some close in between is at least `fall` lower."""
    later = 100 * (close.shift(-days) / close - 1)
    lowest = close[::-1].rolling(days).min()[::-1].shift(-1)
    return later, (lowest <= close * (1 - fall)).astype(float).where(later.notna())


def gap(value, below, up):
    """Average of a value on the days below the season line, annual line up less annual line down."""
    a, b = value[below & up], value[below & ~up]
    return float(a.mean() - b.mean()) if len(a) and len(b) else np.nan


def turned(value, below, up, apart=APART):
    """The same gap for every way to turn the time axis of the annual line against that of the index, at least `apart` days away from the truth."""
    f = lambda v: np.fft.rfft(v)
    n, base = len(value), np.where(below, value, 0.)
    u = np.conj(f(up.astype(float)))
    total, count = (np.fft.irfft(f(v) * u, n) for v in (base, below.astype(float)))
    count = np.round(count)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = total / count - (base.sum() - total) / (below.sum() - count)
    return out[apart:n - apart + 1]


def judged(value, luck):
    luck = luck[np.isfinite(luck)]
    p, q = float((luck >= value - 1e-12).mean()), float((luck <= value + 1e-12).mean())
    return p, "說對了" if value > 0 and p < .05 else "說反了" if value < 0 and q < .05 else "看不出來"


def pieces(close):
    """What the first part needs, on the days on which everything is known. A big fall that does not happen counts in favour of the claim."""
    later, crash = outcomes(close)
    level = close.rolling(YEAR).mean()
    ok = (later.notna() & level.shift(1).notna()).to_numpy()
    below, up = (close < close.rolling(SEASON).mean()).to_numpy(), rising(close, YEAR, 1).to_numpy()
    return close.index[ok], dict(rise=later.to_numpy()[ok], calm=-100 * crash.to_numpy()[ok]), below[ok], up[ok]


def claims(close):
    days, values, below, up = pieces(close)
    rows = []
    for name, v in values.items():
        luck = turned(v, below, up)
        p, answer = judged(gap(v, below, up), luck)
        for era, (a, z) in {"全部": (str(days[0].year), str(days[-1].year)), **ERAS}.items():
            s = (days.year >= int(a)) & (days.year <= int(z))
            sign = 1 if name == "rise" else -1
            rows.append(dict(claim=name, era=era, days_up=int((s & below & up).sum()), days_down=int((s & below & ~up).sum()), up=sign * v[s & below & up].mean(), down=sign * v[s & below & ~up].mean(),
                             gap=gap(v[s], below[s], up[s]), p=p if era == "全部" else np.nan, answer=answer if era == "全部" else ""))
    return pd.DataFrame(rows)


def fake_claims(close, rounds=FAKES):
    """How often a claim passes in worlds in which it cannot be true: the annual line turned against the index, and an index whose daily steps are shuffled."""
    rng, out = np.random.default_rng([SEED, 1]), {("轉開的年線", c): [] for c in CLAIMS} | {("打亂的指數", c): [] for c in CLAIMS}
    _, values, below, up = pieces(close)
    step = np.diff(np.log(close.to_numpy()))
    for _ in range(rounds):
        u = np.roll(up, int(rng.integers(APART, len(up) - APART + 1)))
        path = pd.Series(close.iloc[0] * np.exp(np.r_[0, np.cumsum(rng.permutation(step))]), close.index)
        for world, (v, b, w) in (("轉開的年線", (values, below, u)), ("打亂的指數", pieces(path)[1:])):
            for c in CLAIMS:
                out[world, c].append(judged(gap(v[c], b, w), turned(v[c], b, w))[1] == "說對了")
    return pd.DataFrame([dict(world=w, claim=c, right=100 * float(np.mean(v))) for (w, c), v in out.items()])


def episodes(close):
    """Every time TAIEX fell below its season line while the annual line still pointed up, after at least CALM days without that state."""
    season, up = close.rolling(SEASON).mean(), rising(close, YEAR, 1)
    state = ((close < season) & up).to_numpy()
    first = close.rolling(YEAR).mean().shift(1).first_valid_index()
    rows = []
    for i in np.flatnonzero(state):
        if close.index[i] < first or state[max(0, i - CALM):i].any():
            continue
        row = dict(day=close.index[i], close=close.iloc[i])
        for h in LATER:
            row[f"after_{h}"] = 100 * (close.iloc[i + h] / close.iloc[i] - 1) if i + h < len(close) else np.nan
        ahead = close.iloc[i:i + LATER[-1] + 1]
        row["lowest"] = 100 * (ahead.min() / close.iloc[i] - 1)
        turn = np.flatnonzero(~up.to_numpy()[i:i + LATER[-1] + 1])
        rows.append(row | dict(line_turned_after=int(turn[0]) if len(turn) else np.nan, whole=i + LATER[-1] < len(close)))
    return pd.DataFrame(rows)


def today(close):
    """Where the index stands now, and the close at which the annual line would turn down on the next day."""
    level, season = close.rolling(YEAR).mean(), close.rolling(SEASON).mean()
    old = close.iloc[-YEAR:]
    return pd.DataFrame([dict(day=close.index[-1], close=close.iloc[-1], season=season.iloc[-1], annual=level.iloc[-1], annual_before=level.iloc[-2], rising=bool(level.iloc[-1] > level.iloc[-2]), turns_below=old.iloc[0],
                              room=100 * (old.iloc[0] / close.iloc[-1] - 1), old_top_ahead=old.iloc[:CALM].max(), old_top_60=old.iloc[:SEASON].max())])


def by_state(who, key):
    """Stocks that broke out with growing revenue, evening by evening: what the next 40 days brought, by the state of the market."""
    z = r61.market(who, key, NOW, "daily")
    r, on, t = r52.afterwards(z, 40), z.breakout & z.revenue, z.t
    up = line_of(z, YEAR, 1)
    state = np.where(z.above[t], "季線上", np.where(up[t], "季線下，年線往上", "季線下，年線往下"))
    ok = np.isfinite(r)
    many, pool = (on & ok).sum(axis=1), (z.pool & ok).sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean, base = np.where(on & ok, r, 0).sum(axis=1) / many, np.where(z.pool & ok, r, 0).sum(axis=1) / pool
        win = (on & ok & (r > 0)).sum(axis=1) / many
    d = pd.DataFrame(dict(who=who, account=key, day=z.days[t], state=state, stocks=many, gain=mean, pool=base, win=100 * win))
    return d[d.stocks > 0]


def states():
    d = pd.concat([by_state(who, key) for who in ("Q", "others") for key in LABEL], ignore_index=True)
    d["span"] = r52.span_of(pd.DatetimeIndex(d.day).to_period("Q").astype(str))
    rows = []
    for (who, state), g in d.groupby(["who", "state"], sort=False):
        for span, v in [("全部", g), *g.groupby("span")]:
            w = v.stocks / v.stocks.sum()
            rows.append(dict(who=who, state=state, span=span, evenings=len(v), stocks=int(v.stocks.sum()), months=pd.DatetimeIndex(v.day).to_period("M").nunique(), gain=(w * v.gain).sum(), pool=(w * v.pool).sum(), extra=(w * (v.gain - v.pool)).sum(), win=(w * v.win).sum()))
    return pd.DataFrame(rows)


def first():
    x = taiex()
    for name, table in (("same_index", same_index()), ("claims", claims(x)), ("fake", fake_claims(x)), ("episodes", episodes(x)), ("today", today(x)), ("states", states())):
        save(table, name)
        yield read(name)


# ---------- second part: accounts ----------

def settings():
    """The 500 settings of round 62; the nine ways to draw the annual line are dealt to them evenly and at random."""
    z, rng = r62.settings(), np.random.default_rng([SEED, 2])
    deal = rng.permutation(np.arange(len(z)) % (len(LINES) * len(BACKS)))
    return z.assign(line_days=np.array(LINES)[deal // len(BACKS)], back=np.array(BACKS)[deal % len(BACKS)])


def line_of(z, line, back):
    return rising(taiex(), line, back).reindex(z.days, fill_value=False).to_numpy(bool)


def seen_as(z, way, up):
    """The market z if the annual line has a say. blind: as if it always pointed up."""
    rule, blind = way.split("_")[0], way.endswith("_blind")
    up = np.ones(len(up), bool) if blind else up
    above, bear = np.asarray(z.above, bool), np.asarray(z.bear, bool)
    new = dict(both=dict(above=above | up, bear=bear & ~up), buy=dict(above=above | (up & ~bear)), hold=dict(bear=bear & ~up))[rule]
    return SimpleNamespace(**vars(z) | new)


def ways(who):
    """Outside electronics the blind twins are not needed."""
    return RULES if who == "others" else (*RULES, *(f"{r}_blind" for r in RULES))


def chosen(z):
    return z.breakout & z.revenue & z.pattern


def shared_lots(zs, n=r62.N):
    """The numbers of round 62, drawn once for all markets of zs that look on the same evenings: per evening the stocks that some of them wants, and the numbers of n accounts for them."""
    some, memory = np.logical_or.reduce([chosen(z) for z in zs]), {}

    def of(k):
        if k not in memory:
            j = np.flatnonzero(some[k])
            memory[k] = j, r62.lots(zs[0], k, j, n)
        return memory[k]
    return of


def side_by_side(ms, x, lots, n=r62.N):
    """r52.accounts with all seven rules for several versions of one market at once, n accounts each: the same days, prices and drawn numbers, but every version with its own stocks to choose from and its own market days.
    Returns equity and purchases, versions by accounts by days."""
    m, G = ms[0], len(ms)
    slots, loss, fall, T, N = x["slots"], x["stop"] / 100, x["trail"] / 100, len(m.days), G * n
    rows, week = np.arange(N), {int(i) + 1: k for k, i in enumerate(m.t)}
    want, above, bear, tier = np.stack([chosen(z) for z in ms]), np.stack([z.above for z in ms]), np.repeat(np.stack([z.bear for z in ms]), n, axis=0), [z.tier for z in ms]
    stock, day = np.full((N, slots), -1), np.zeros((N, slots), int)
    paid, peak, money = np.ones((N, slots)), np.zeros((N, slots)), np.zeros((N, slots))
    late, hit, freed = (np.zeros((N, slots), bool) for _ in range(3))
    cash, back, equity, bought, place = np.ones(N), np.zeros(N), np.ones((N, T)), np.zeros((N, T), np.int8), np.full(m.pool.shape[1], -1)
    for d in range(m.t0, T):
        cash += back
        stock[freed] = -1
        k = week.get(d)
        if k is not None and above[:, m.t[k]].any():
            j, drawn = lots(k)
            ok = want[:, k][:, j] & above[:, m.t[k]][:, None]
            free = (stock < 0).sum(axis=1)
            most = min(int(free.max()), int(ok.sum(axis=1).max()) if len(j) else 0)
            if most:
                u = np.concatenate([np.where(ok[g], drawn + 2 * tier[g][k, j], -np.inf) for g in range(G)])
                place[j] = np.arange(len(j))
                at = np.where(stock >= 0, place[stock], -1)
                place[j] = -1
                a, b = np.nonzero(at >= 0)
                u[a, at[a, b]] = -np.inf
                best = np.argpartition(-u, most - 1, axis=1)[:, :most]
                best = np.take_along_axis(best, np.argsort(-np.take_along_axis(u, best, axis=1), axis=1), axis=1)
                target = equity[:, d - 1] / slots
                for r in range(most):
                    who = np.flatnonzero((free > r) & np.isfinite(u[rows, best[:, r]]) & (cash >= target * r52.FILL))
                    if not len(who):
                        break
                    s, c = (stock[who] < 0).argmax(axis=1), j[best[who, r]]
                    spend = np.minimum(target[who], cash[who])
                    cash[who] -= spend
                    stock[who, s], day[who, s], money[who, s], paid[who, s], peak[who, s] = c, d, spend, m.o[d, c] * r52.BUY, m.o[d, c]
                    late[who, s], hit[who, s] = False, False
                    bought[who, d] += 1
        held = stock >= 0
        j = np.where(held, stock, 0)
        can, opening, close = held & m.sell[d][j], m.o[d][j], m.close[d][j]
        due = ((late | bear[:, [d - 1]]) & (day < d)) | hit
        stop = paid * (1 - loss)
        with np.errstate(invalid="ignore"):
            under, gap_down = m.low[d][j] <= stop, opening <= stop
        first = can & (due | gap_down)
        sold = first | (can & under)
        price = np.where(first, opening, stop)
        late = held & ~can & (due | under)
        rest = held & ~sold
        peak = np.where(rest, np.maximum(peak, close), peak)
        hit = rest & (close <= peak * (1 - fall))
        over = rest & (m.final[j] == d)
        price = np.where(sold, price, close)
        value = np.where(held, money * (price * r52.SELL / paid - r52.COST), 0.)
        freed = sold | over
        back = np.where(freed, value, 0).sum(axis=1)
        equity[:, d] = cash + value.sum(axis=1)
    return equity.reshape(G, n, T), bought.reshape(G, n, T)


def trial(case):
    who, key, rows = case
    out, grown, zs = [], {}, [r61.market(who, key, x, r61.DAYS[x["day"]]) for x in rows]
    lots = shared_lots(zs)
    for x, z in zip(rows, zs):
        up, on = line_of(z, x["line_days"], x["back"]), chosen(z).any(axis=1)
        ms = [seen_as(z, way, up) for way in ways(who)]
        for way, m, equity, bought in zip(ways(who), ms, *side_by_side(ms, x, lots)):
            span = slice(z.t0, None)
            out.append(r52.measure(m, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index()
                       .assign(who=who, way=way, n=x["n"], account=key, evenings=int(on.sum()), more_evenings=int((on & m.above[z.t] & ~z.above[z.t]).sum()), sell_days=int(z.bear[span].sum()), fewer_sell_days=int((z.bear[span] & ~m.bear[span]).sum())))
            grown[way, x["n"]] = r52.quarters(m, equity)
    return pd.concat(out, ignore_index=True), who, key, pd.DataFrame(grown)


def check(case):
    """Today's rules once more against the stored results of rounds 62 and 63."""
    who, key, rows, _ = case
    out = [r52.measure(z, *r63.played(z, x)).groupby("segment")[["cagr", "mdd", "entries"]].median().assign(n=x["n"]) for x in rows for z in [r61.market(who, key, x, r61.DAYS[x["day"]])]]
    x = pd.concat(out).reset_index().merge(r64.stored_now().query("who == @who"), on=["n", "segment"], suffixes=("", "_old"))
    return dict(who=who, account=key, runs=len(x), gap=float(np.max([(x[k] - x[f"{k}_old"]).abs().max() for k in ("cagr", "mdd", "entries")])))


def work(case):
    return check(case) if len(case) == 4 else trial(case)


def parts(step=10):
    """Settings that look on the same evening of the week go together, because they share the drawn numbers."""
    rows = settings().to_dict("records")
    by_day = sorted(rows, key=lambda x: (x["day"], x["n"]))
    return [(who, k, rows[:10], None) for k in LABEL for who in WHO] + [(who, k, by_day[a:a + step]) for k in list(LABEL)[::-1] for who in WHO for a in range(0, len(rows), step)]


def everything(workers):
    save(settings()[["n", "day", "line_days", "back"]], "settings")
    with ProcessPoolExecutor(workers) as pool:
        done = []
        for r in pool.map(work, parts(), chunksize=1):
            done.append(r)
            if len(done) % 15 == 0:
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


def stored_growth(who):
    """Growth quarter by quarter under today's rules, from rounds 62 and 63."""
    if who == "E2":
        return pd.read_pickle(r63.CACHE / "quarters_E2.pkl")["now"]
    return pd.read_pickle(r62.CACHE / f"quarters_{'others' if who == 'others' else 'electronics'}.pkl").xs(ALL, axis=1, level=1)


def growth(who):
    return pd.concat([pd.read_pickle(CACHE / f"quarters_{who}.pkl"), pd.concat({"now": stored_growth(who)}, axis=1)], axis=1)


def yearly():
    """Mean log growth of all settings, year by year, in percent."""
    out = []
    for who in WHO:
        g = growth(who).T.groupby(level=0).mean().T
        g = 100 * g.groupby(g.index.str[:4]).sum()
        out.append(g.reindex(columns=list(WAYS)).rename_axis("year").reset_index().assign(who=who))
    return pd.concat(out, ignore_index=True)


def gates(d, y):
    rows = []
    for rule in RULES:
        a, twin = r63.against(d, rule), r63.against(d[d.who != "others"], rule, f"{rule}_blind")
        middle, over = a.groupby(["who", "segment"])[["cagr", "mdd"]].median(), twin.groupby(["who", "segment"]).cagr.median()
        for who in ("Q", "E2"):
            x, g = a[(a.who == who) & (a.segment == FULL)].cagr, y[y.who == who]
            values = (("大多數數字都賺更多", 100 * float((x > r61.EPS).mean()), lambda v: v >= r61.SHARE), ("三個時期都沒有少賺", min(middle.cagr[who, s] for s in SPANS), lambda v: v >= -r61.EPS),
                      ("回檔沒有變深", min(middle.mdd[who, s] for s in SPANS), lambda v: v >= -r61.DEEPER - r61.EPS), ("不是碰巧", 100 * r61.flipped(g[rule] - g.now), lambda v: v < 100 * r61.SURE),
                      ("換一群股票也有用", min(middle.cagr["others", s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS), ("贏過乾脆不看大盤", min(over[who, s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS))
            rows += [dict(rule=rule, who=who, gate=gate, value=v, passed=bool(ok(v))) for gate, v, ok in values]
    return pd.DataFrame(rows)


def middles(d):
    """Middle difference and percent of settings that are better."""
    out = []
    for rule in RULES:
        for way, base in ((rule, "now"), (f"{rule}_blind", "now"), (rule, f"{rule}_blind")):
            a = r63.against(d if "blind" not in way + base else d[d.who != "others"], way, base)
            g = a.groupby(["who", "segment"], sort=False)
            out.append(g[["cagr", "mdd", "entries"]].median().assign(better=100 * g.cagr.apply(lambda v: (v > r61.EPS).mean())).reset_index().assign(way=way, base=base))
    return pd.concat(out, ignore_index=True)


def by_line(d, z):
    """The difference from today's rules for each of the nine ways to draw the line."""
    return pd.concat([r63.against(d, rule).merge(z[["n", "line_days", "back"]], on="n").groupby(["who", "segment", "line_days", "back"])[["cagr", "mdd"]].median().reset_index().assign(rule=rule) for rule in RULES], ignore_index=True)


def levels(d):
    """Middle account of every way itself."""
    return d.groupby(["who", "way", "segment"], sort=False)[["cagr", "mdd", "entries"]].median().reset_index()


def touched():
    x = read("results").drop_duplicates(["who", "way", "n", "account"])
    x = x.assign(more=100 * x.more_evenings / x.evenings, fewer=100 * x.fewer_sell_days / x.sell_days)
    return x.groupby(["who", "way", "account"], sort=False)[["evenings", "more_evenings", "more", "sell_days", "fewer_sell_days", "fewer"]].mean().reset_index()


def second():
    d, y = all_accounts(), yearly()
    save(y, "years")
    for name, table in (("gates", gates(d, y)), ("against", middles(d)), ("levels", levels(d)), ("by_line", by_line(d, settings())), ("touched", touched())):
        save(table, name)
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
            print(x.round(3).to_string(index=False), "\n", flush=True)
