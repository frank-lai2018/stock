"""Independent check of round 53: candidates, calendars, trades, accounts, random lists, smaller positions and every gate are worked out again
from the raw arrays (the plain programs written for the audit of round 52) and from the saved tables, without importing round 53 or its programs."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from research_lin_round52_audit import LOCAL, SPANS, books, raw, ready

HERE = Path(__file__).resolve().parents[1]
OUT, WORK = HERE / "research" / "lin_round53", HERE / ".local" / "lin_round53"
KEYS, ERAS, WHOLE = ("2012-16", "2017-26"), ("2012-16", "2017-23", "2024-26"), "2017-26"
LISTS, WRONG = (0, 123, 321, 499), (-1, 0, 57, 199)


# ---------- the market's calendars ----------

def calendar(m, way):
    """Evenings after which everything is sold."""
    T, tw = len(m.days), pd.read_pickle(LOCAL / f"tw_{m.key}.pkl")
    if way == "none":
        return np.zeros(T, bool)
    if way == "two":
        return m.weak & np.r_[False, m.weak[:-1]]
    if way == "neck":
        low = pd.read_csv(HERE / "research" / "lin_round46" / "taiex.csv", encoding="utf-8-sig", parse_dates=["day"]).set_index("day").low
        low = np.array([low[d] for d in m.days])
        return np.array([t >= 120 and tw[t] < low[t - 120:t - 19].min() for t in range(T)])
    return m.weak.copy()


def first_days(m, by=0):
    """Only the first evening of every weak spell, all moved by as many sessions."""
    out, start = np.zeros(len(m.days), bool), m.t0
    for t in range(start, len(m.days)):
        if m.weak[t] and (t == start or not m.weak[t - 1]):
            out[start + (t - start + by) % (len(m.days) - start)] = True
    return out


# ---------- accounts ----------

def figures(m, curves):
    out = {}
    for name, a, z in SPANS[m.key]:
        on = np.flatnonzero((m.days >= a) & (m.days < z))
        x = np.concatenate([curves[:, on[0] - 1:on[0]], curves[:, on]], axis=1)
        x = x / x[:, :1]
        years = (m.days[on[-1]] - m.days[on[0] - 1]).days / 365.25
        out[name] = x, 100 * (x[:, -1] ** (1 / years) - 1), 100 * (x / np.maximum.accumulate(x, axis=1) - 1).min(axis=1), years
    return out


def smaller(x, depth, years):
    """For one account: try a thousand shares of the money and read off the one that falls as deep, and what it earns."""
    daily, shares = x[1:] / x[:-1] - 1, np.linspace(0, 1, 1001)
    if 100 * (x / np.maximum.accumulate(x) - 1).min() >= depth:
        return 100., 100 * (x[-1] ** (1 / years) - 1)
    path = np.vstack([np.ones(1001), np.cumprod(1 + daily[:, None] * shares, axis=0)])
    fall = 100 * (path / np.maximum.accumulate(path, axis=0) - 1).min(axis=0)
    k = np.flatnonzero(fall < depth)[0]
    part = (fall[k - 1] - depth) / (fall[k - 1] - fall[k])
    earned = 100 * (path[-1] ** (1 / years) - 1)
    return 100 * (shares[k - 1] + part * .001), earned[k - 1] + part * (earned[k] - earned[k - 1])


def middle(m, sold, free):
    """The medians of one list: both ways, and the smaller position."""
    a, b, out = figures(m, sold), figures(m, free), {}
    for seg in a:
        (_, now, fall, years), (x, none, deep, _) = a[seg], b[seg]
        less = np.array([smaller(x[k], fall[k], years) for k in range(len(x))])
        out[seg] = dict(now=np.median(now), none=np.median(none), now_mdd=np.median(fall), none_mdd=np.median(deep), share=np.median(less[:, 0]), less=np.median(less[:, 1]),
                        change=np.median(now - none), shallower=np.median(fall - deep), saved=np.median(now - less[:, 1]))
    return out


def signals(m):
    """Every breakout with revenue growth above the season line."""
    return [(int(i), int(j)) for k, i in enumerate(m.t) if m.above[i] for j in np.flatnonzero(m.breakout[k] & m.revenue[k])]


def random_list(m, n):
    """Stocks drawn one after another until they bring as many signals as the official list."""
    count = {}
    for _, j in signals(m):
        count[m.ids[j]] = count.get(m.ids[j], 0) + 1
    names, target, seen, got = np.array(sorted(count)), sum(c for s, c in count.items() if m.core[m.ids.index(s)]), 0, []
    for s in np.random.default_rng([47, 0, KEYS.index(m.key), n]).permutation(names):
        got.append(s)
        seen += count[s]
        if seen >= target:
            break
    return np.isin(m.ids, got)


def official(case):
    """1,000 accounts of one strategy under one calendar, next to the saved ones."""
    key, rule, way = case
    m = ready(key)
    m.weak = calendar(m, way)
    curves, counts = books(m, 127, 1000, rule == "E2")
    x = pd.read_pickle(WORK / "skip" / ("lin_round46" if way == "neck" else "lin_round44") / f"done_{key}_{way}.pkl")["rows"]
    x, gap = x[(x.rule == rule) & (x.setting == "main")], 0.
    for seg, (_, rate, fall, _) in figures(m, curves).items():
        s = x[x.segment == seg].sort_values("seed")
        gap = max(gap, np.abs(s.cagr - rate).max(), np.abs(s.mdd - fall).max())
    return case, gap, curves if rule == "E2" and way in ("now", "none") else None


def one_list(case):
    key, n = case
    m = ready(key)
    m.core, m.seeded = (m.core if n < 0 else random_list(m, n)), np.zeros(len(m.ids), bool)
    got = {}
    for way in ("now", "none"):
        m.weak = calendar(ready(key), way)
        got[way] = books(m, 127, 100, True)[0]
    return case, middle(m, got["now"], got["none"])


def wrong(n):
    m = ready(WHOLE)
    T = len(m.days)
    m.weak = first_days(m, 0 if n < 0 else int(np.random.default_rng([44, 1, n]).integers(20, T - m.t0 - 20)))
    f = figures(m, books(m, 127, 100, True)[0])
    return n, {seg: (np.median(x[1]), np.median(x[2])) for seg, x in f.items()}


# ---------- the gates, from the saved tables ----------

def table(folder, k, name):
    return pd.read_csv(folder / f"lin_round{k}" / f"{name}.csv", encoding="utf-8-sig", dtype=dict(stock=str))


def gates(folder):
    """Do the judgements of rounds 43 to 48 hold? In the order of the list."""
    s, luck = table(folder, 43, "steps"), table(folder, 43, "luck").set_index("segment")
    at = lambda rule, step, seg, c="cagr": s[(s.rule == rule) & (s.step == step) & (s.segment == seg)][c].item()
    out = [at("Q", "original", WHOLE) - at("Q", "revenue", WHOLE) < 1, not luck.beaten[WHOLE] > 97.5, at("Q", "revenue", WHOLE) > at("Q", "revenue", WHOLE, "etf"), at("Q", "revenue", "2012-16") > at("Q", "revenue", "2012-16", "etf"),
           at("Q", "revenue", WHOLE, "mdd") > at("Q", "revenue", WHOLE, "etf_mdd"), all(at("Wide30", "revenue", e) > at("Q", "revenue", e) for e in ERAS)]
    a = table(folder, 44, "accounts")
    a = a[(a.rule == "Q") & (a.setting == "main")].set_index(["way", "segment"])
    out.append(all(a.mdd_change_none[("now", e)] >= -1e-8 for e in ERAS) and a.change_none[("now", WHOLE)] >= -1e-8)
    one, noise = table(folder, 44, "single"), table(folder, 44, "noise")
    noise = noise[(noise.segment == WHOLE) & (noise.set >= 0)]
    wide = {w: np.quantile(x.cagr, .95) - np.quantile(x.cagr, .05) for w, x in noise.groupby("way")}
    for w in ("two", "three", "deep1", "deep2", "half", "drop10"):
        alone = one[(one.way == w) & (one.segment == WHOLE) & one.spell.notna()].change
        out.append(all(a.change_now[(w, e)] >= -1e-8 and a.mdd_change_now[(w, e)] >= -1 - 1e-8 for e in ERAS) and alone.min() >= -1e-8 and wide[w] <= wide["now"] + 1e-8)
    for k, ways, name in ((45, ("neck", "line", "loss", "gain20", "behind", "sold"), "draws"), (46, ("neck", "switch", "bounce", "regain", "low"), "sets")):
        a, one, x = table(folder, k, "accounts"), table(folder, k, "single"), table(folder, k, name)
        a = a[a.setting == "main"].set_index(["rule", "way", "segment"])
        for rule in ("Q", "E2"):
            for w in ways:
                alone = one[(one.rule == rule) & (one.way == w) & (one.segment == WHOLE) & one.spell.notna()].change
                d = x[(x.rule == rule) & (x.way == w) & (x.segment == WHOLE)]
                better = 100 * np.mean(d[d.set >= 0].cagr.to_numpy() < d[d.set == -1].cagr.item() - 1e-8)
                out.append(all(a.change_now[(rule, w, e)] >= -1e-8 and a.mdd_change_now[(rule, w, e)] >= -1 - 1e-8 for e in ERAS) and alone.min() >= -1e-8 and better > 95)
    x = table(folder, 47, "lists")
    r = x[x.kind == "random"]
    mid = r.groupby("segment")[["more", "deeper"]].median()
    out.append(100 * (r[r.segment == WHOLE].more > 0).mean() >= 80 and all(mid.more[e] > 0 and mid.deeper[e] >= -1 for e in ERAS) and all(x[(x.kind == k) & (x.segment == WHOLE)].more.item() > 0 for k in ("amount", "rise")))
    a, one = table(folder, 48, "accounts"), table(folder, 48, "single")
    a = a[a.rule == "Q"].set_index(["setting", "way", "segment"])
    lead = a.loc[("main", "highs")]
    out.append(one[(one.rule == "Q") & (one.segment == WHOLE)].low.item() > 0 and lead.better[WHOLE] >= 75 and a.gain[("main", "reverse", WHOLE)] < 0 and all(lead.gain[e] > 0 and lead.risk[e] >= -1 for e in ERAS)
               and a.gain[("exclude5", "highs", WHOLE)] > 0)
    return [bool(v) for v in out]


def decide(lists, dates):
    kinds = {}
    for name in ("official", "random"):
        d = lists[lists.kind == name]
        mid = lambda c, seg: np.median(d[d.segment == seg][c])
        if any(mid("shallower", e) < -1e-8 for e in ERAS):
            kinds[name] = "沒有用"
        elif mid("change", WHOLE) >= -1e-8:
            kinds[name] = "有用"
        else:
            kinds[name] = "划算的保險" if mid("saved", WHOLE) > 0 else "不划算的保險"
    good = [k in ("有用", "划算的保險") for k in kinds.values()]
    d = dates[dates.segment == WHOLE]
    return kinds["official"], kinds["random"], "留著" if all(good) else "看不出來，維持現狀" if any(good) else "建議拿掉", 100 * np.mean(d[d.set >= 0].cagr.to_numpy() < d[d.set == -1].cagr.item() - 1e-8)


# ---------- everything ----------

def cells(key):
    """Candidates: the old ones are all still there, new ones only on Thursdays on which nothing could be bought before."""
    m = ready(key)
    old, new = [pd.read_pickle(WORK / w / "lin_round44" / f"{key}.pkl")["t"] for w in ("blank", "skip")]
    a, b, mine = [set(zip(x.i, x.j)) for x in (old, new)] + [set(signals(m))]
    empty = {int(i) for i, p in zip(m.t, m.pool_old) if not p.any()}
    return [(f"{key} 修正後的候選，和另外算的不同", 0, len(b ^ mine)), (f"{key} 原有候選少掉的", 0, len(a - b)), (f"{key} 多出來的候選，不在空窗週四的", 0, sum(i not in empty for i, _ in b - a)),
            (f"{key} 多出來的候選", len(b) - len(a), sum(i in empty for i, _ in mine))]


def run():
    rows = []

    def check(what, theirs, mine, close=1e-6):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name: pd.read_csv(OUT / f"{name}.csv", encoding="utf-8-sig")
    lists, dates = r("lists").set_index(["kind", "n", "segment"]).sort_index(), r("dates").set_index(["set", "segment"])
    cases = [(k, rule, way) for k in KEYS[::-1] for rule in ("E2", "Q") for way in ("now", "none", "neck", "two")]
    with ProcessPoolExecutor(6) as pool:
        if not all((LOCAL / f"audit_{k}.pkl").exists() for k in KEYS):
            list(pool.map(raw, KEYS))
        list(pool.map(index, KEYS))
        first, second = [pool.submit(official, c) for c in cases], [pool.submit(one_list, (k, n)) for k in KEYS[::-1] for n in (-1, *LISTS)]
        third, fourth = [pool.submit(wrong, n) for n in WRONG], [pool.submit(cells, k) for k in KEYS]
        for f in fourth:
            for x in f.result():
                check(*x)
        curves = {}
        for f in first:
            (key, rule, way), gap, c = f.result()
            check(f"{key} {rule} {way}：1,000 個帳戶最大差異", 0., gap)
            if c is not None:
                curves[key, way] = c
        whole = [pool.submit(middle, ready(k), curves[k, "now"], curves[k, "none"]) for k in KEYS]
        for f in whole:
            for seg, x in f.result().items():
                for c, v in x.items():
                    check(f"正式策略 {seg} {c}", lists[c][("official", 0, seg)], v, 2e-4)
        for f in second:
            (key, n), got = f.result()
            for seg, x in got.items():
                for c, v in x.items():
                    check(f"{'AI 名單不分先後' if n < 0 else f'隨機名單 {n}'} {seg} {c}", lists[c][("ai", 0, seg) if n < 0 else ("random", n, seg)], v, 2e-4)
        for f in third:
            n, got = f.result()
            for seg, (rate, fall) in got.items():
                check(f"移動日期 {n} {seg} 年化", dates.cagr[(n, seg)], rate)
                check(f"移動日期 {n} {seg} 回檔", dates.mdd[(n, seg)], fall)
    j = r("judgements")
    for c, folder in (("holds", HERE / "research"), ("corrected", WORK / "skip" / "out"), ("other_way", WORK / "calendar" / "out")):
        for what, theirs, mine in zip(j.what, j[c], gates(folder)):
            check(f"判定（{c}）{what}", float(theirs), float(mine))
    for what, holds, a, b, result in zip(j.what, j.holds, j.corrected, j.other_way, j.result):
        check(f"改判 {what}", result, "照舊" if a == holds else "看不穩，維持原結論" if b == holds else "改判")
    d = r("decision").iloc[0]
    for what, theirs, mine in zip(("正式策略的分類", "隨機名單的分類", "決定", "贏過幾成移動日期"), (d.official, d.random, d.decision, float(d.dates_beaten)), decide(r("lists"), r("dates"))):
        check(what, theirs, mine)
    t = pd.DataFrame(rows)
    t.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig", float_format="%.8f")
    print(t[~t.same].to_string(index=False) if not t.same.all() else "", "same", int(t.same.sum()), "of", len(t))


def index(key):
    import research_lin_round43 as b43
    pd.to_pickle(b43.load(key).tw.to_numpy(float), LOCAL / f"tw_{key}.pkl")


if __name__ == "__main__":
    run()
