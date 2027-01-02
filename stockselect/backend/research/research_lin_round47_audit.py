"""Independent list selection and daily account replay using the stored signal paths."""
from collections import defaultdict
import numpy as np
import pandas as pd

import research_lin_round47 as q


def annual(market, signals, kind, saved, window=120):
    out = []
    for year, rows in signals.groupby(signals.day.dt.year):
        end = market.days < pd.Timestamp(year, 1, 1)
        days = market.days[end][-window:]
        assert len(days) == window
        universe = market.ids[market.member[end][-1]]
        if kind == "amount":
            score = market.b.amt.loc[days, universe].fillna(0).sum()
        else:
            closes = market.b.c.loc[days, universe]
            score = closes.iloc[-1].div(closes.iloc[0]).replace([np.inf, -np.inf], np.nan)
        names = score.dropna().nlargest(150).index.tolist()
        if saved is not None:
            assert names == saved[(saved.year == year) & (saved.kind == kind)].stock.tolist()
        out.extend(rows.index[rows.stock.isin(names)])
    return sorted(out)


def sample(key, signals, n):
    rng = np.random.default_rng([47, 0, ["2012-16", "2017-26"].index(key), n])
    groups = signals.groupby("stock").groups
    places = []
    for name in rng.permutation(sorted(groups)):
        places.extend(groups[name])
        if len(places) >= signals.core.sum():
            return sorted(places)
    raise AssertionError("Insufficient signals")


def replay(m, way, idx):
    t, paths = m.sold[way]
    entries = defaultdict(list)
    for k in idx:
        entries[t.entry.iat[k]].append(k)
    names = t.stock.tolist()
    results = []
    for seed in range(100):
        balance, held, value = 1., {}, np.ones(len(m.days))
        ranks = m.luck[seed, t.k.to_numpy()]
        for day in range(m.t0, len(value)):
            for stock in list(held):
                first, price, size = held[stock]
                if day == first + len(price):
                    balance += size * price[-1]
                    del held[stock]
            unit = value[day-1] / 10
            for k in sorted(entries.get(day, ()), key=ranks.__getitem__, reverse=True):
                if len(held) == 10 or balance < unit / 2:
                    break
                if names[k] not in held:
                    size = min(balance, unit)
                    balance -= size
                    held[names[k]] = day, paths[k], size
            value[day] = balance + sum(size * price[day-first] for first, price, size in held.values())
        for seg, a, z in q.b43.spans_of(m.key):
            metrics = q.b43.pf.seg_metrics(value, m.days, a, z)
            results.append((seg, seed, metrics["cagr"], metrics["mdd"]))
    return pd.DataFrame(results, columns=["segment", "seed", "cagr", "mdd"]).set_index(["segment", "seed"]).sort_index()


def audit(key):
    m = q.load(key)
    market = q.b43.market(key, q.b43.STEPS[-1])
    t = m.free[0]
    np.testing.assert_array_equal(market.ids[t.j], t.stock)
    saved = q.read("lists").set_index(["kind", "n", "segment"])
    cases = [(kind, 0, annual(market, t, kind, m.members)) for kind in q.BEFORE]
    cases += [("random", n, sample(key, t, n)) for n in (0, 247, 499)]
    for kind, n, idx in cases:
        np.testing.assert_array_equal(idx, q.signals_of(m, kind, n))
        accounts = {}
        for way in q.WAYS:
            direct = replay(m, way, idx)
            fast = q.account(m, m.sold[way], np.array(idx)).sort_index()
            np.testing.assert_allclose(direct, fast, atol=1e-9, rtol=0)
            accounts[way] = direct
        diff = (accounts["neck"] - accounts["now"]).groupby("segment").median()
        for seg, row in diff.iterrows():
            np.testing.assert_allclose(row, saved.loc[(kind, n, seg), ["more", "deeper"]].astype(float), atol=1e-8, rtol=0)
        print(key, kind, n, len(idx), "OK", flush=True)


def sensitivity(key):
    """Post-hoc alternative: 120 daily changes, requiring 121 closing prices."""
    m = q.load(key)
    market = q.b43.market(key, q.b43.STEPS[-1])
    idx = annual(market, m.free[0], "rise", None, window=121)
    return q.compare(m, np.array(idx), False)


def priority():
    """Post-hoc bridge to the previous round: vary priority and order count separately."""
    m = q.load(q.FULL)
    idx = q.signals_of(m, "ai")
    rows = []
    for n in (100, 1000):
        for enabled in (True, False):
            layer = m.free[0].seeded.to_numpy()[idx] if enabled else 0
            account = {w: q.account(m, m.sold[w], idx, layer, n).loc[q.FULL] for w in q.WAYS}
            diff = (account["neck"] - account["now"]).median()
            rows.append(dict(orders=n, priority=enabled, more=diff.cagr, deeper=diff.mdd))
    q.save(pd.DataFrame(rows), "priority")


if __name__ == "__main__":
    for key in q.LABEL:
        audit(key)
    priority()
    q.save(pd.concat([sensitivity(k) for k in q.LABEL]), "rise_120_changes")
