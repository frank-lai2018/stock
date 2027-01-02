"""Round 53. Fill the hole after a holiday week and run rounds 43 to 48 again, word for word; then decide whether the official strategy should sell with the market.
Questions, gates and the decision were fixed first in research/lin_round53/design.md. No database writes; the older programs and their results stay as they are."""
import argparse
import os
import shutil
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from functools import partial
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_round43 as b43
import research_lin_round44 as r44
import research_lin_round45 as r45
import research_lin_round46 as r46
import research_lin_round47 as r47
import research_lin_round48 as r48
from research_lin_round52 import ceiling

FULL, PERIODS, LABEL, EPS = b43.FULL, b43.PERIODS, b43.LABEL, b43.EPS
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round53"
ROOT = b43.CACHE.parent / "lin_round53"
ROUNDS = {43: b43, 44: r44, 45: r45, 46: r46, 47: r47, 48: r48}
BLANK, SKIP, OTHER = "blank", "skip", "calendar"                                    # the old way, the correction, and the other way to fill the hole
SETS, STEP = 200, 25


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig", **q)


# ---------- the older rounds with another way to count the twelve weeks ----------

def signals(b, tw, t0, closed=SKIP):
    """The breakouts of round 20; only the highest price of the twelve weeks before comes from round 52."""
    high = ceiling(b, closed=closed)
    ma = b.c.rolling(50).mean()
    ok = (b.c > ma) & (b.amt.rolling(20).mean() >= 20e6)
    above = tw > tw.rolling(60, min_periods=40).mean()
    rows = []
    for i in np.flatnonzero(above & (b.index.weekday == 3)):
        if i < t0 or i + 1 >= len(b):
            continue
        d = b.index[i]
        opening = b.o.loc[d - pd.Timedelta(days=3):d].bfill().iloc[0]
        mask = ok.iloc[i] & (b.c.iloc[i] > high.loc[d + pd.Timedelta(days=3)]) & (b.c.iloc[i] > opening)
        rows.extend((i, j) for j in np.flatnonzero(mask))
    x = pd.DataFrame(rows, columns=["i", "j"]).astype(int)
    x["stock"] = b.c.columns[x.j]
    x["ext"] = b.c.to_numpy()[x.i, x.j] / ma.to_numpy()[x.i, x.j] - 1
    return x


def forget():
    """What the older programs keep in memory belongs to one way of counting only."""
    for f in (b43.load, r44.load, r45.load, r46.load, r46.again, r47.load):
        f.cache_clear()


def highs_and_lows(target):
    """The index prices of round 46; they are copied, not fetched again."""
    shutil.copy(Path(r46.__file__).resolve().parents[1] / "research" / "lin_round46" / "taiex.csv", target / "taiex.csv")


@contextmanager
def world(closed):
    """Rounds 43 to 48 as they were written, but with this way of counting weeks, with folders of their own, and with workers that do the same."""
    root, before = ROOT / closed, []

    def put(module, **new):
        before.append((module, {k: getattr(module, k) for k in new}))
        for k, v in new.items():
            setattr(module, k, v)

    put(b43.r, signals=partial(signals, closed=closed))
    for k, module in ROUNDS.items():
        new = dict(OUT=root / "out" / f"lin_round{k}", CACHE=root / f"lin_round{k}", ProcessPoolExecutor=partial(ProcessPoolExecutor, initializer=enter, initargs=(closed,)))
        put(module, **{name: v for name, v in new.items() if hasattr(module, name)})
    put(r46, fetch=partial(highs_and_lows, r46.OUT))
    forget()
    try:
        yield root
    finally:
        for module, old in reversed(before):
            for k, v in old.items():
                setattr(module, k, v)
        forget()


def enter(closed):
    """For the workers: they stay in this world until they end."""
    global _world
    _world = world(closed)
    _world.__enter__()


def summary43():
    """Round 43's own tables that depend on the breakouts."""
    d = pd.concat([pd.read_pickle(b43.CACHE / f"done_{k}_{s}.pkl")["rows"] for k in LABEL for s in b43.STEPS], ignore_index=True)
    etf = b43.benchmark()
    s = b43.steps_table(d, etf)
    lucky = b43.luck_table(pd.concat([pd.read_pickle(f) for f in sorted(b43.CACHE.glob("mirror_*.pkl"))], ignore_index=True))
    for name, x in dict(steps=s, settings=b43.settings_table(d, etf), luck=lucky, verdict=b43.verdict(s, lucky)).items():
        b43.save(x, name)


def last_round():
    r48.main()


def rerun(closed, workers):
    """Everything of rounds 43 to 48 that rests on weekly breakouts, by the programs of those rounds."""
    with world(closed) as root:
        for k, module in ROUNDS.items():
            module.OUT.mkdir(parents=True, exist_ok=True)
            (root / f"lin_round{k}").mkdir(parents=True, exist_ok=True)
        for key in LABEL:
            if not (b43.CACHE / f"{key}.pkl").exists():
                os.link(b43.fetch.CACHE / f"{key}.pkl", b43.CACHE / f"{key}.pkl")                # the same prices; only read
        with b43.ProcessPoolExecutor(workers) as pool:
            list(pool.map(b43.work, [(k, s) for k in reversed(LABEL) for s in b43.STEPS]))
            step = b43.SETS // 4
            list(pool.map(b43.mirror_job, [(k, a, step + (a < 0)) for k in LABEL for a in (-1, *range(step, b43.SETS, step))]))
        summary43()
        with b43.ProcessPoolExecutor(1) as side:
            other = side.submit(last_round)
            for module in (r44, r45, r46, r47):
                module.main("all", workers)
            other.result()


# ---------- does it give back what is known? ----------

TABLES = {43: ("steps", "settings", "luck", "verdict"), 44: ("accounts", "single", "noise", "dates", "useful", "verdict", "spells", "calendars", "split", "years", "fund", "bought", "curve_2012-16", "curve_2017-26"),
          45: ("accounts", "single", "draws", "verdict", "aftermath", "strong_or_weak", "split", "curve_2012-16", "curve_2017-26"),
          46: ("accounts", "single", "sets", "verdict", "signals", "states", "breaks", "fund", "split", "strong_or_weak", "leaders", "curve_2012-16", "curve_2017-26"),
          47: ("members", "lists", "summary", "verdict", "groups"), 48: ("titles", "signals", "groups", "single", "reproduced", "accounts", "paired", "verdict")}


def table(folder, k, name):
    return pd.read_csv(folder / f"lin_round{k}" / f"{name}.csv", encoding="utf-8-sig", dtype=dict(stock=str))


def gap(a, b):
    """Largest difference between the numbers of two tables; everything else has to be the same."""
    assert list(a.columns) == list(b.columns) and len(a) == len(b), (list(a.columns), list(b.columns), len(a), len(b))
    worst = 0.
    for c in a:
        x, y = a[c], b[c]
        if x.dtype.kind in "fi" and y.dtype.kind in "fi":
            assert (x.isna() == y.isna()).all(), c
            worst = max(worst, float((x - y).abs().max()) if x.notna().any() else 0.)
        else:
            assert (x.fillna("") == y.fillna("")).all(), c
    return worst


def same_as_before():
    """With the old way of counting, the rerun has to be every saved table of rounds 43 to 48."""
    old, new = OUT.parent, ROOT / BLANK / "out"
    return pd.DataFrame([dict(round=k, table=name, rows=len(table(old, k, name)), gap=gap(table(old, k, name), table(new, k, name))) for k, names in TABLES.items() for name in names])


def same_as_round_52():
    """With the correction, baseline and official strategy are the 1,000 accounts of round 52, which has another account program."""
    import research_lin_round52 as r52
    rows = []
    for key in LABEL:
        m = r52.load(key + "_filled")
        for rule, x, way, on in (("Q", m, "now", r52.ALL), ("Q", m, "none", r52.ALL ^ r52.bits("weak")), ("E2", r52.official(m), "now", r52.ALL), ("E2", r52.official(m), "none", r52.ALL ^ r52.bits("weak"))):
            mine = r52.measure(x, *r52.accounts(x, on, r44.N)).set_index(["segment", "seed"])
            old = pd.read_pickle(ROOT / SKIP / "lin_round44" / f"done_{key}_{way}.pkl")["rows"]
            old = old[(old.rule == rule) & (old.setting == "main")].set_index(["segment", "seed"]).loc[mine.index]
            rows.append(dict(account=key, rule=rule, way=way, accounts=len(old), gap=float((old[["cagr", "mdd", "entries"]] - mine[["cagr", "mdd", "entries"]]).abs().to_numpy().max())))
    return pd.DataFrame(rows)


# ---------- the 37 judgements ----------

WAYS44 = dict(two="連兩天轉弱才賣", three="連三天轉弱才賣", deep1="跌破季線 1% 才賣", deep2="跌破季線 2% 才賣", half="先賣一半", drop10="電子股跌一成才賣")
WAYS45 = dict(neck="留低點沒破的", line="留季線上的", loss="留沒賠錢的", gain20="留賺兩成的", behind="留比電子股強的", sold="留外資買超的")
WAYS46 = dict(neck="跌破頸線才出場", switch="買賣都看頸線", bounce="破頸線後等反彈再賣", regain="站回頸線才再買", low="留盤中低點沒破的")
STRATEGY = dict(Q="研究基準", E2="正式策略")


def answers(folder):
    """What the older gates say, read from the tables of those rounds."""
    v = table(folder, 43, "verdict").iloc[0]
    rows = [(43, "研究基準沒有虛胖", v.grade in ("understated", "none")), (43, "倖存者偏差不明顯", not v.bias_shown), (43, "研究基準 2017–26 贏 0050", v.beats_etf_2017_26_after),
            (43, "研究基準 2012–16 贏 0050", v.beats_etf_2012_16_after), (43, "研究基準回檔比 0050 淺", v.shallower_after), (43, "三成後放寬停利，三期都領先", v.wide30_after)]
    rows += [(44, "研究基準看大盤出場有用", table(folder, 44, "useful").answer[0] == "useful")]
    rows += [(44, WAYS44[r.way], r.passed) for r in table(folder, 44, "verdict").itertuples()]
    for k, names in ((45, WAYS45), (46, WAYS46)):
        rows += [(k, f"{STRATEGY[r.rule]}：{names[r.way]}", r.passed) for r in table(folder, k, "verdict").itertuples()]
    rows += [(47, "隨機名單看頸線出場比較好", table(folder, 47, "verdict").passed.all()), (48, "同業一起突破，先買創高最多的", table(folder, 48, "verdict").passed.all())]
    return pd.DataFrame(rows, columns=["round", "what", "holds"]).astype(dict(holds=bool))


def judged(old, new, other):
    """A judgement changes only if both ways of filling the hole say so; if they disagree, the old one stays."""
    assert (old.what == new.what).all() and (old.what == other.what).all()
    word = lambda a, b, c: "照舊" if b == a else "改判" if c != a else "看不穩，維持原結論"
    return old.assign(corrected=new.holds, other_way=other.holds, result=[word(*x) for x in zip(old.holds, new.holds, other.holds)])


def conditions(folder):
    """The single conditions behind the judgements, for the table of what moved."""
    rows = []
    for k, first in ((44, 0), (45, 1), (46, 1)):
        v = table(folder, k, "verdict")
        for c in [c for c in v if v[c].dtype == bool and c != "passed"]:
            rows += [dict(round=k, rule=r.rule if first else "Q", way=r.way, condition=c, holds=getattr(r, c)) for r in v.itertuples()]
    for k, name in ((47, "what"), (48, "gate")):
        rows += [dict(round=k, rule="E2" if k == 47 else "Q", way="", condition=getattr(r, name), holds=r.passed, value=r.value) for r in table(folder, k, "verdict").itertuples()]
    return pd.DataFrame(rows)


def main_accounts():
    """Baseline and official strategy under the rules that were in question, before and after the correction."""
    out = []
    for closed, folder in ((BLANK, OUT.parent), (SKIP, ROOT / SKIP / "out"), (OTHER, ROOT / OTHER / "out")):
        s, w = table(folder, 46, "accounts"), table(folder, 43, "steps")
        s = s[(s.setting == "main") & s.way.isin(["now", "none", "neck"])]
        w = w[(w.rule == "Wide30") & (w.step == b43.STEPS[-1])].assign(way="wide30", rule="Q")
        out.append(pd.concat([s, w])[["rule", "way", "segment", "cagr", "mdd", "entries", "etf", "etf_mdd"]].assign(weeks=closed))
    return pd.concat(out, ignore_index=True)


# ---------- should the official strategy sell with the market? ----------

def falls(path):
    """Deepest fall of every row; each starts with the value before its first day."""
    return (path / np.maximum.accumulate(path, axis=1) - 1).min(axis=1)


def mixed(daily, share):
    """Accounts that keep this share of their money in the strategy, adjusted every day, and the rest in cash without interest."""
    return np.column_stack([np.ones(len(daily)), np.cumprod(1 + share[:, None] * daily, axis=1)])


def diluted(free, depth, steps=30):
    """The share with which an account falls as deep as `depth`, and its path. All of the money if it never falls that deep: nothing is borrowed."""
    daily = free[:, 1:] / free[:, :-1] - 1
    low, high = np.zeros(len(free)), np.ones(len(free))
    for _ in range(steps):
        middle = (low + high) / 2
        deep = falls(mixed(daily, middle)) < depth
        low, high = np.where(deep, low, middle), np.where(deep, middle, high)
    share = np.where(falls(free) >= depth, 1., low)
    return share, mixed(daily, share)


def price(m, sold, free):
    """Order by order: both ways, and the strategy without the market exit but with so little money that it falls as deep as with it."""
    out = []
    for seg, a, z in b43.spans_of(m.key):
        lo, hi = m.days.searchsorted(pd.to_datetime([a, z]))
        x, y = [e[:, lo - 1:hi] / e[:, [lo - 1]] for e in (sold, free)]
        years = (m.days[hi - 1] - m.days[lo - 1]).days / 365.25
        rate = lambda v: 100 * (v[:, -1] ** (1 / years) - 1)
        share, path = diluted(y, falls(x))
        out.append(pd.DataFrame(dict(segment=seg, seed=np.arange(len(x)), now=rate(x), none=rate(y), now_mdd=100 * falls(x), none_mdd=100 * falls(y), share=100 * share, less=rate(path), less_mdd=100 * falls(path))))
    d = pd.concat(out, ignore_index=True)
    return d.assign(change=d.now - d.none, shallower=d.now_mdd - d.none_mdd, saved=d.now - d.less)


def equity(m, trades, idx, n):
    """One list of round 47 with one kind of trades, without any priority."""
    t, paths = trades
    return b43.book(t.iloc[idx].reset_index(drop=True), [paths[k] for k in idx], m.turn[:n, idx], m.t0, len(m.days), b43.SLOTS, np.ones(len(idx), bool))[0]


def official(key):
    """The official strategy with its 1,000 orderings."""
    m, got = r44.load(key), {}
    for way in ("now", "none"):
        s, legs = r44.run(m, way, m.sell, "E2")
        got[way] = b43.measure(m, s, legs, r44.ranks(s, r44.N))[1]
    return price(m, got["now"], got["none"])


def lists(case):
    """Lists of round 47: the middle of 100 orderings each."""
    key, kind, first, count = case
    m, out = r47.load(key), []
    for n in range(first, first + count):
        idx = r47.signals_of(m, kind, n)
        d = price(m, equity(m, m.sold["now"], idx, r47.FEW), equity(m, m.free, idx, r47.FEW))
        out.append(d.drop(columns="seed").groupby("segment").median().reset_index().assign(kind=kind, n=n))
    print(*case, flush=True)
    return pd.concat(out)


def moved(case):
    """Round 44's wrong dates for the official strategy: all selling dates moved together; set -1 are the real ones."""
    key, first, count = case
    m = r44.load(key)
    u, out = r44.ranks(r44.run(m, "now", m.sell, "E2")[0], r44.FEW), []
    for n in range(first, first + count):
        by = 0 if n < 0 else int(np.random.default_rng([r44.SEED, 1, n]).integers(20, len(m.days) - m.t0 - 20))
        sell = m.sell | dict(now=r44.shifted(m.sell["now"], m.t0, by))
        out.append(r44.medians(b43.measure(m, *r44.run(m, "now", sell, "E2"), u)[0]).assign(set=n, moved=by))
    return pd.concat(out)


def second(workers, closed=SKIP):
    with ProcessPoolExecutor(workers, initializer=enter, initargs=(closed,)) as pool:
        keys = list(reversed(LABEL))
        jobs = [pool.submit(lists, (k, kind, a, min(STEP, size - a))) for k in keys for kind, size in dict(random=r47.DRAWN["random"], **dict.fromkeys(("ai", *r47.BEFORE), 1)).items() for a in range(0, size, STEP)]
        dates = [pool.submit(moved, (FULL, a, min(STEP, SETS - a))) for a in range(-1, SETS, STEP)]
        own = pd.concat(pool.map(official, keys), ignore_index=True)
        every, wrong = [pd.concat([j.result() for j in x], ignore_index=True) for x in (jobs, dates)]
    assert sorted(set(wrong.set)) == list(range(-1, SETS)) and len(wrong) == (SETS + 1) * len(b43.spans_of(FULL))
    tail = "" if closed == SKIP else f"_{closed}"
    middle = own.drop(columns="seed").groupby("segment").median().reset_index().assign(kind="official", n=0)
    save(pd.concat([middle, every], ignore_index=True), "lists" + tail)
    save(wrong, "dates" + tail)
    save(own, "official" + tail)


def kind_of(change, shallower, saved):
    """The three kinds of the design; an insurance is also told apart by its price."""
    if not all(shallower[p] >= -EPS for p in PERIODS):
        return "沒有用"
    if change >= -EPS:
        return "有用"
    return "划算的保險" if saved > EPS else "不划算的保險"


def decision(own, drawn):
    good, bad = ("有用", "划算的保險"), ("沒有用", "不划算的保險")
    return "留著" if own in good and drawn in good else "建議拿掉" if own in bad and drawn in bad else "看不出來，維持現狀"


def middles(x):
    """Per kind of list and period: the middle list, and how many lists do better with the market exit."""
    g = x.groupby(["kind", "segment"])
    out = g[["now", "none", "less", "now_mdd", "none_mdd", "share", "change", "shallower", "saved"]].median()
    return out.assign(lists=g.size(), richer=100 * g.change.apply(lambda v: (v > EPS).mean()), calmer=100 * g.shallower.apply(lambda v: (v > EPS).mean()), cheap=100 * g.saved.apply(lambda v: (v > EPS).mean())).reset_index()


def decided(s, dates):
    q = s.set_index(["kind", "segment"])
    kind = {k: kind_of(q.change[(k, FULL)], q.shallower[k], q.saved[(k, FULL)]) for k in ("official", "random")}
    x = dates[dates.segment == FULL]
    beaten = 100 * float((x[x.set >= 0].cagr < x[x.set < 0].cagr.iloc[0] - EPS).mean())
    return pd.DataFrame([dict(official=kind["official"], random=kind["random"], decision=decision(kind["official"], kind["random"]), dates_beaten=beaten, timing=beaten > 95)])


# ---------- everything ----------

def summarize():
    old, new, other = [answers(f) for f in (OUT.parent, ROOT / SKIP / "out", ROOT / OTHER / "out")]
    j = judged(old, new, other)
    save(j, "judgements")
    c = [conditions(f) for f in (OUT.parent, ROOT / SKIP / "out", ROOT / OTHER / "out")]
    save(c[0].assign(corrected=c[1].holds, other_way=c[2].holds, corrected_value=c[1].value), "conditions")
    a = main_accounts()
    save(a, "accounts")
    years = pd.concat([table(f, 44, "years").assign(weeks=w) for w, f in ((BLANK, OUT.parent), (SKIP, ROOT / SKIP / "out"))])
    save(years, "years")
    s = middles(read("lists"))
    save(s, "middles")
    v = decided(s, read("dates"))
    save(v, "decision")
    return j, a, s, v


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["rerun", "check", "second", "summary"])
    p.add_argument("--closed", default=SKIP, choices=[BLANK, SKIP, OTHER], help="how the weeks without any trading are counted; blank is the old way")
    p.add_argument("--workers", type=int, default=6)
    a = p.parse_args()
    if a.stage == "rerun":
        rerun(a.closed, a.workers)
    elif a.stage == "check":
        x, y = same_as_before(), same_as_round_52()
        save(x, "same_as_before")
        save(y, "same_as_round_52")
        print(x.to_string(index=False), y.to_string(index=False), sep="\n")
    elif a.stage == "second":
        second(a.workers, a.closed)
    else:
        for x in summarize():
            print(x.round(2).to_string(index=False), "\n")
