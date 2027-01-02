"""Round 123. Stocks in custody (處置股): is their release a second chance to get on, and does it pay to leave them alone while they are locked up?
Claims, rules and gates were fixed first in research/lin_round123/design.md before any return of this round was computed.
Regressions are those of round 63, settings, weekdays and drawn numbers those of round 62; no database writes, and nothing official changes.

    python -X utf8 research_lin_round123.py count                    # how often it happens, no returns
    python -X utf8 research_lin_round123.py stocks --workers 4       # first part: the three claims
    python -X utf8 research_lin_round123.py accounts --workers 4     # second part: the two rules
    python -X utf8 research_lin_round123.py summary"""
import argparse
import json
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import research_lin_round121 as r121                                             # first: it keeps numpy to one thread
import numpy as np
import pandas as pd

r67, r64, r63, r62, r61, r60, r57, r52 = r121.r67, r121.r64, r121.r63, r121.r62, r121.r61, r121.r60, r121.r57, r121.r52
FULL, LABEL, SPANS, WHO, GROUPS = r121.FULL, r121.LABEL, r121.SPANS, r121.WHO, r63.GROUPS
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round123"
CACHE = r121.CACHE.parent / "lin_round123"
LONGEST, FRESH, FEW, SEED, FAKES = 30, 5, 10, 123, 1000                          # calendar days of an ordinary spell, days after the release, events a year needs, seed, relabelled worlds
BINS = r63.BINS | dict(month=(-10, 0, 10, 20, 40, 60, 100), week=(-10, -5, 0, 5, 10, 20, 30))
CLAIMS = dict(released="關完出來是再上車的機會", touched="處置中碰到五日線可以買", locked="被處置的股票代表強")
AFTER = (1, 5, 20, 40)                                                           # the claims are judged after 20 days, the rest is only described
WAYS = dict(now="現行規則", skip="不買處置中的股票", skip_random="隨便少買一樣多檔", again="出關再上車", again_random="隨便多買一樣多檔")
RULES = dict(skip="不買處置中的", again="出關再上車")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- who is in custody ----------

def day_of(text):
    """115/11/25 is 2026-11-25."""
    y, m, d = (int(v) for v in text.strip().split("/"))
    return pd.Timestamp(y + 1911, m, d)


def collect():
    """The announcements of both exchanges, saved as they were downloaded, as one line for every spell of an ordinary stock."""
    rows = []
    for file in sorted(CACHE.glob("*_20??.json")):
        d, market = json.loads(file.read_text(encoding="utf8")), file.name[:4]
        a = d if market == "twse" else d["tables"][0]
        at = {name: a["fields"].index(name) for name in ("公布日期", "證券代號", "證券名稱", "累計", "處置措施")} | dict(span=next(i for i, f in enumerate(a["fields"]) if f.startswith("處置起")))
        for r in a.get("data") or []:
            stock = str(r[at["證券代號"]]).strip()
            if re.fullmatch(r"[1-9]\d{3}", stock):
                start, end = re.split("[~～]", r[at["span"]])
                rows.append(dict(market=market, announced=day_of(r[at["公布日期"]]), stock=stock, name=str(r[at["證券名稱"]]).split("(")[0].strip(), times=str(r[at["累計"]]), start=day_of(start), end=day_of(end), kind=str(r[at["處置措施"]]).strip()))
    z = pd.DataFrame(rows).drop_duplicates(["market", "announced", "stock", "start", "end"])
    z.to_pickle(CACHE / "spells.pkl")
    return z


def spells():
    """Announced spells of at most LONGEST calendar days."""
    z = pd.read_pickle(CACHE / "spells.pkl")
    return z[(z.end - z.start).dt.days.between(0, LONGEST)]


def custody(z, days, ids):
    """Days by stocks: in custody. Spells that touch or overlap become one."""
    out, at = np.zeros((len(days), len(ids)), bool), {str(s): j for j, s in enumerate(ids)}
    for s, a, b in zip(z.stock, days.searchsorted(z.start), days.searchsorted(z.end, side="right")):
        if str(s) in at:
            out[a:b, at[str(s)]] = True
    return out


def events(inside, low, close, line):
    """The evenings of the three claims: the last day of a spell, its first touch of the five-day line that holds, and the evening before it starts."""
    after, before = np.vstack([inside[1:], np.zeros((1, inside.shape[1]), bool)]), np.vstack([np.zeros((1, inside.shape[1]), bool), inside[:-1]])
    released = inside & ~after
    released[-1] = False                                                         # nobody knows yet whether it goes on
    with np.errstate(invalid="ignore"):
        touch = inside & (low <= line) & (close >= line)
    count = np.cumsum(touch, axis=0)
    start = inside & ~before
    held = np.maximum.accumulate(np.where(start, count - touch, 0), axis=0)      # touches before this spell
    return dict(released=released, touched=touch & (count - held == 1), locked=~inside & after)


def marked(who, key):
    """The rows of round 63, one for every stock that may be looked at on an evening, with the events of this round."""
    m, x = r63.raw(who, key), pd.read_pickle(r63.CACHE / f"cells_{who}_{key}.pkl")
    c = m.b.c.ffill()
    seen = events(custody(spells(), m.days, m.ids), m.arrays[2], c.to_numpy(), c.rolling(5).mean().to_numpy())
    t = m.t0 + x.k.to_numpy()
    assert (pd.Series(m.days[t].to_period("Q").astype(str)) == x.quarter.to_numpy()).all()
    return x.assign(year=x.quarter.str[:4].astype(int), **{k: v[t, x.j] for k, v in seen.items()})


# ---------- first part: what comes after ----------

def controls(x):
    """Those of round 63 with more groups for stocks that have just risen a lot."""
    group = {k: np.digitize(x[k], BINS[k]) for k in ("today", "times", "week", "month", "times5")}
    group["today"] = group["today"] * (len(BINS["times"]) + 1) + group.pop("times")
    size, swing = (x[k].to_numpy() - x[k].mean() for k in ("size", "swing"))
    return np.column_stack([*(g[:, None] == np.unique(g) for g in group.values()), size, size ** 2, swing, swing ** 2]).astype(float)


def basis(x, evening):
    c = r63.within(controls(x), evening)
    c = c / np.sqrt((c ** 2).sum(axis=0)).clip(1e-12)
    value, vector = np.linalg.eigh(c.T @ c)
    keep = value > 1e-9 * value[-1]
    return c @ vector[:, keep] / np.sqrt(value[keep])


def study(case):
    """Year by year, as there are few events in a quarter before 2017: how much better the stocks of a claim did than others with the same evening, change, volume, size and swing; and the same with the event dealt at random."""
    who, key = case
    x, rows, luck = marked(who, key), [], []
    for h in AFTER:
        d = x[x[f"after_{h}"].notna()]
        for year, g in d.groupby("year"):
            some = [c for c in CLAIMS if g[c].sum() >= FEW]
            if not some:
                continue
            evening, y = pd.factorize(g.k)[0], g[f"after_{h}"].to_numpy()
            u, left = basis(g, evening), r63.within(y, evening)
            left = left - u @ (u.T @ left)
            for c in some:
                flag = g[c].to_numpy()
                rows.append(dict(who=who, name=c, after=h, year=year, events=int(flag.sum()), stocks=len(g), value=float(r63.effect(np.flatnonzero(flag)[None], left, evening, u)[0]), mean=y[flag].mean()))
                if h == 20:
                    cell = np.digitize(g.today, BINS["today"]) * 10 + np.digitize(g.times, BINS["times"])
                    rng = np.random.default_rng([SEED, 1, list(GROUPS).index(who), list(CLAIMS).index(c), year])
                    luck.append(dict(who=who, name=c, year=year, value=np.concatenate([r63.effect(r63.dealt(flag, cell, 100, rng), left, evening, u) for _ in range(FAKES // 100)])))
    return pd.DataFrame(rows), luck


def summed(q):
    rows = []
    for (who, name, h), g in q.groupby(["who", "name", "after"], sort=False):
        for p, v in [("全部", g), *g.groupby(np.select([g.year < 2017, g.year < 2024], SPANS[:2], SPANS[2]))]:
            mean, low, high = r63.spread(v.value) if len(v) > 1 else (v.value.iloc[0], np.nan, np.nan)
            rows.append(dict(who=who, name=name, after=h, period=p, years=len(v), events=int(v.events.sum()), mean=v["mean"].mean(), value=mean, low=low, high=high))
    return pd.DataFrame(rows)


def judged(s, luck):
    """One line for every claim: both groups, both together, and how often luck alone would have looked right."""
    x, rows = s[(s.after == 20) & (s.period == "全部")].set_index(["name", "who"]), []
    for c in CLAIMS:
        side = {w: r63.side(x.low[c, w], x.high[c, w], 1) for w in GROUPS}
        good = {w: r63.spread(np.stack([r["value"] for r in luck if (r["who"], r["name"]) == (w, c)]))[1] > 0 for w in GROUPS}
        rows.append(dict(claim=c, **side, answer=r63.answer(*side.values()), **{f"{w}_luck": 100 * v.mean() for w, v in good.items()}, both_luck=100 * np.logical_and(*good.values()).mean()))
    return pd.DataFrame(rows)


# ---------- second part: the two rules ----------

def drawn(on, many, days, *seed):
    """As many cells an evening as `many` says, at random from those of `on`; all of them if there are not enough."""
    out = np.zeros(on.shape, bool)
    for d in np.flatnonzero(many):
        u = np.random.default_rng([SEED, *seed, days[d].toordinal()]).random(on.shape[1])
        out[d, np.argsort(np.where(on[d], u, 2), kind="stable")[:min(many[d], int(on[d].sum()))]] = True
    return out


def versions(z, inside, n):
    """The market as today's rules, the two new rules and their random twins see it; n: number of the setting, every one draws for itself."""
    t, T = z.t, len(z.days)
    after = np.vstack([inside[1:], np.zeros((1, inside.shape[1]), bool)])
    last = np.where(inside & ~after, np.arange(T)[:, None], -T)                  # day of the latest release
    fresh = (np.arange(T)[:, None] - np.maximum.accumulate(last, axis=0) < FRESH)[t] & ~after[t]
    want = r61.wanted(z)
    locked = want & after[t]
    rest = z.pool & z.revenue & z.pattern & ~z.breakout & z.above[t][:, None]
    more = rest & fresh
    some, other = drawn(want, locked.sum(axis=1), z.days[t], 3, n), drawn(rest & ~fresh, more.sum(axis=1), z.days[t], 4, n)
    add = lambda cells: type(z)(**vars(z) | dict(breakout=z.breakout | cells))
    return dict(now=z, skip=r57.narrowed(z, ~locked), skip_random=r57.narrowed(z, ~some), again=add(more), again_random=add(other)), dict(wanted=int(want.sum()), locked=int(locked.sum()), more=int(more.sum()))


def trial(case):
    who, key, rows = case
    out, grown, zs = [], {}, [r61.market(who, key, x, r61.DAYS[x["day"]]) for x in rows]
    inside = custody(spells(), zs[0].days, zs[0].ids)
    made = [versions(z, inside, x["n"]) for x, z in zip(rows, zs)]
    lots = r67.shared_lots([m for v, _ in made for m in v.values()])
    for x, (ms, count) in zip(rows, made):
        for way, m, equity, bought in zip(ms, ms.values(), *r67.side_by_side(list(ms.values()), x, lots)):
            out.append(r52.measure(m, equity, bought).groupby("segment")[["cagr", "mdd", "entries"]].median().reset_index().assign(who=who, way=way, n=x["n"], account=key, **count))
            grown[way, x["n"]] = r52.quarters(m, equity)
    return pd.concat(out, ignore_index=True), who, key, pd.DataFrame(grown)


def accounts(workers, some=None, step=10):
    rows, done = sorted(r62.settings().to_dict("records")[:some], key=lambda x: (x["day"], x["n"])), []
    cases = [(who, k, rows[a:a + step]) for k in list(LABEL)[::-1] for who in WHO for a in range(0, len(rows), step)]
    with ProcessPoolExecutor(workers) as pool:
        for r in pool.map(trial, cases, chunksize=1):
            done.append(r)
            if len(done) % 25 == 0:
                print(len(done), "of", len(cases), flush=True)
    d = pd.concat([r[0] for r in done], ignore_index=True)
    save(d, "results")
    x = d[d.way == "now"].merge(r64.stored_now(), on=["who", "n", "segment"], suffixes=("", "_old"))
    save(x.groupby("who").apply(lambda g: pd.Series(dict(runs=len(g), **{k: (g[k] - g[f"{k}_old"]).abs().max() for k in ("cagr", "mdd", "entries")})), include_groups=False).reset_index(), "same_as_before")
    for who in WHO:
        pd.concat([pd.concat([r[3] for r in done if r[1:3] == (who, k)], axis=1).sort_index(axis=1) for k in LABEL]).to_pickle(CACHE / f"quarters_{who}.pkl")


def yearly():
    out = []
    for who in WHO:
        g = pd.read_pickle(CACHE / f"quarters_{who}.pkl").T.groupby(level=0).mean().T
        out.append((100 * g.groupby(g.index.str[:4]).sum()).reindex(columns=list(WAYS)).rename_axis("year").reset_index().assign(who=who))
    return pd.concat(out, ignore_index=True)


def gates(d, y):
    """The six conditions of round 63 for both rules in both rule sets."""
    rows = []
    for rule in RULES:
        a, twin = r63.against(d, rule), r63.against(d, rule, f"{rule}_random")
        middle, over = a.groupby(["who", "segment"])[["cagr", "mdd"]].median(), twin.groupby(["who", "segment"]).cagr.median()
        for who in ("Q", "E2"):
            x, g = a[(a.who == who) & (a.segment == FULL)].cagr, y[y.who == who]
            values = (("大多數數字都賺更多", 100 * float((x > r61.EPS).mean()), lambda v: v >= r61.SHARE), ("三個時期都沒有少賺", min(middle.cagr[who, s] for s in SPANS), lambda v: v >= -r61.EPS),
                      ("回檔沒有變深", min(middle.mdd[who, s] for s in SPANS), lambda v: v >= -r61.DEEPER - r61.EPS), ("不是碰巧", 100 * r61.flipped(g[rule] - g.now), lambda v: v < 100 * r61.SURE),
                      ("換一群股票也有用", min(middle.cagr["others", s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS), ("贏過隨便挑", min(over[who, s] for s in ("2012-16", FULL)), lambda v: v > r61.EPS))
            rows += [dict(rule=rule, who=who, gate=gate, value=v, passed=bool(ok(v))) for gate, v, ok in values]
    return pd.DataFrame(rows)


def middles(d):
    out = []
    for rule in RULES:
        for way, base in ((rule, "now"), (f"{rule}_random", "now"), (rule, f"{rule}_random")):
            g = r63.against(d, way, base).groupby(["who", "segment"], sort=False)
            out.append(g[["cagr", "mdd", "entries"]].median().assign(better=100 * g.cagr.apply(lambda v: (v > r61.EPS).mean())).reset_index().assign(way=way, base=base))
    return pd.concat(out, ignore_index=True)


# ---------- stages ----------

def count():
    """No outcome is read here."""
    rows, wide = [], []
    for who in GROUPS:
        for key in LABEL:
            x = marked(who, key)
            for c in CLAIMS:
                each = x.groupby("year")[c].sum()
                rows += [dict(who=who, claim=c, year=y, events=int(v)) for y, v in each.items()]
    for who in WHO:
        for key in LABEL:
            z = r61.market(who, key, r62.NOW, "daily")
            _, n = versions(z, custody(spells(), z.days, z.ids), 0)
            wide.append(dict(who=who, account=key, **n))
    save(pd.DataFrame(rows), "count")
    save(pd.DataFrame(wide), "count_rules")
    print(read("count").pivot(index="year", columns=["who", "claim"], values="events").to_string(), read("count_rules").to_string(), sep="\n")


def stocks(workers):
    with ProcessPoolExecutor(min(workers, 4)) as pool:
        done = list(pool.map(study, [(who, k) for who in GROUPS for k in LABEL]))
    q = pd.concat([r[0] for r in done], ignore_index=True)
    save(q, "yearly_gaps")
    s = summed(q)
    save(s, "comparisons")
    save(judged(s, [v for r in done for v in r[1]]), "judged")
    print(s[s.period == "全部"].round(2).to_string(), read("judged").to_string(), sep="\n")


def summary():
    d, etf = read("results"), r60.benchmark()
    y = yearly()
    save(y, "years")
    save(gates(d, y), "gates")
    save(middles(d), "against")
    save(d.assign(ahead=100. * (d.cagr > d.segment.map(etf.cagr))).groupby(["who", "way", "segment"], sort=False).agg(cagr=("cagr", "median"), mdd=("mdd", "median"), entries=("entries", "median"), ahead=("ahead", "mean")).reset_index(), "levels")
    c = d[d.way == "now"].drop_duplicates(["who", "n", "account"])
    save(c.assign(locked=100 * c.locked / c.wanted, more=100 * c.more / c.wanted).groupby(["who", "account"], sort=False)[["wanted", "locked", "more"]].mean().reset_index(), "share")
    for name in ("same_as_before", "gates", "against", "levels", "share"):
        print(name, read(name).round(3).to_string(), sep="\n")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("stage", choices=["count", "stocks", "accounts", "summary"])
    a.add_argument("--workers", type=int, default=4)
    a.add_argument("--some", type=int)
    a = a.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    dict(count=count, stocks=lambda: stocks(a.workers), accounts=lambda: accounts(a.workers, a.some), summary=summary)[a.stage]()
