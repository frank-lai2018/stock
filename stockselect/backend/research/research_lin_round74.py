"""Round 74. Can the stocks 強哥 tells his members to buy be found on the evening before, before he says so in public?
Rules, questions and gates were fixed first in research/lin_round74/design.md. Offline: a read-only copy of the database up to 2026-12-24.
Everything on evening t uses what was public that evening: prices and chips of day t, streams aired and slips shown up to day t."""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
import argparse
import re

import numpy as np
import pandas as pd

import research_lin_round38 as r38
import research_lin_round39 as r39
import research_lin_round49 as r49
import research_lin_round51 as r51

OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round74"
CACHE = Path(__file__).resolve().parents[1] / ".local" / "lin_round74"
OLD = tuple(r51.TASTE)
CHIPS = dict(trust5="投信 5 日買超", margin20="融資 20 日增幅", foreign_own="外資持股", etfs="主動 ETF 檔數", rev_yoy="營收年增率", price="股價", cap="市值", tech="是不是電子股")
POCKET = dict(named20="近 20 場標過幾場", ever="以前標過沒有", slip="以前秀過扣訊單沒有")
PEERS = dict(peers5="同產業近 5 日平均漲跌", peers_named="近 20 場同產業被他標過幾檔")
LABELS = {**r51.LABELS, **CHIPS, **POCKET, **PEERS, "ai": "AI 供應鏈題材"}
NEW = (*OLD, *CHIPS, *POCKET, *PEERS)
WAYS = dict(old=OLD, new=NEW, no_chips=(*OLD, *POCKET, *PEERS), no_pocket=(*OLD, *CHIPS, *PEERS), no_peers=(*OLD, *CHIPS, *POCKET), with_ai=(*NEW, "ai"))
WAY_LABELS = dict(old="舊口味", new="新口味", amount="只看成交金額", pocket="只看口袋", luck="隨便挑", no_chips="新口味，拿掉籌碼與公司", no_pocket="新口味，拿掉口袋", no_peers="新口味，拿掉同業", with_ai="新口味，加上 AI 題材")
RIDGES, SEED, DRAWS = (.3, 1., 3., 10., 30.), 74, 10_000
START, SIZE, SIZES, RECENT, BEFORE, AHEAD, HOT = pd.Timestamp("2025-10-01"), 20, (10, 20, 30, 50), 20, 5, 10, .09
QUARTERS = ("2025Q4", "2026Q1", "2026Q2", "2026Q3", "2026Q4")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", dtype={"stock": str}, encoding="utf-8-sig", **q)


# ---------- what was public ----------

@lru_cache(maxsize=None)
def copied(name):
    dates = dict(prices=["trade_date"], calendar=["trade_date"], revenue=["revenue_month", "available_date"], quarter=["period_date", "available_date"], inst=["trade_date"], margin=["trade_date"], holding=["trade_date"], etf=["as_of"])
    x = pd.read_csv(CACHE / f"{name}.csv", dtype={"stock_id": str, "industry": str}, parse_dates=dates.get(name, []))
    if "stock_id" in x:
        x["stock_id"] = x.stock_id.str.strip()
    return x


def titles():
    """All titles in broadcast order: those of round 38 and the streams since."""
    x = pd.concat([pd.read_csv(p, dtype=str, encoding="utf-8-sig") for p in (r38.OUT / "titles.csv", OUT / "titles_more.csv")], ignore_index=True)
    return x.drop_duplicates("video")


def streams(names):
    rows = []
    for q in titles().itertuples():
        day, tags = r38.parse(q.title)
        found, unknown = r38.codes(q.video, tags, names)
        rows.append(SimpleNamespace(video=q.video, day=day, stocks=found, unknown=unknown))
    return sorted(rows, key=lambda s: s.day)


def slips():
    return r49.read("slips", parse_dates=["day", "shown"])


def grid(m, x, col, day="trade_date"):
    """Days by stocks, the figure of that very day."""
    i, j = m.days.get_indexer(x[day]), m.ids.get_indexer(x.stock_id)
    a = np.full((len(m.days), len(m.ids)), np.nan)
    ok = (i >= 0) & (j >= 0)
    a[i[ok], j[ok]] = x[col].to_numpy(float)[ok]
    return a


def published(m, x, col):
    """Days by stocks, the newest figure already published that evening."""
    x = x[x.stock_id.isin(m.ids)].sort_values("available_date", kind="stable")
    return r39.released(m, x.assign(j=m.ids.get_indexer(x.stock_id)), col)


def market(upto=None):
    """Prices as arrays, days by stocks. upto: forget everything after that day."""
    cut = lambda x, c="trade_date": x if upto is None else x[x[c] <= upto]
    info = copied("stocks").set_index("stock_id")
    days = pd.DatetimeIndex(cut(copied("calendar")).trade_date)
    raw = cut(copied("prices"))
    cols = ["open", "high", "low", "close", "adj_open", "adj_high", "adj_low", "adj_close", "volume", "amount"]
    raw = raw[raw[cols].gt(0).all(axis=1) & raw.trade_date.isin(days)]
    ids = pd.Index(sorted(copied("prices").stock_id.unique()))
    z = {c: grid(SimpleNamespace(days=days, ids=ids), raw, c) for c in cols}
    m = r38.prepare(days, ids, z, info.name, info.industry)
    m.raw, m.industry, m.upto = z, info.industry.reindex(ids).fillna("").to_numpy(str), upto
    m.names = {re.sub(r"[-*].*$", "", n).strip(): s for s, n in m.name.dropna().items()}
    m.shows = [s for s in streams(m.names) if upto is None or s.day <= upto]
    m.f = r38.traits(m)
    return m


def pocket(m):
    """Evening by evening: in how many of the last 20 titles, in any earlier title, on any slip already shown."""
    tags = np.zeros((len(m.shows), len(m.ids)))
    for i, s in enumerate(m.shows):
        j = m.ids.get_indexer(s.stocks)
        tags[i, j[j >= 0]] = 1
    total = np.vstack([np.zeros(len(m.ids)), np.cumsum(tags, axis=0)])
    aired = np.searchsorted([s.day.to_datetime64() for s in m.shows], m.days.to_numpy(), side="right")
    x = slips()
    x = x[x.act.isin(["buy", "add"]) & x.stock.isin(m.ids)]
    first = np.full(len(m.ids), len(m.days))
    np.minimum.at(first, m.ids.get_indexer(x.stock), m.days.searchsorted(x.shown))
    return dict(named20=total[aired] - total[np.maximum(aired - RECENT, 0)], ever=(total[aired] > 0).astype(float), slip=(np.arange(len(m.days))[:, None] >= first).astype(float))


def traits(m):
    """Every condition, days by stocks, as known on the evening of the day."""
    cut = lambda x, c: x if m.upto is None else x[x[c] <= m.upto]
    f, z, last, c = m.f, m.raw, pd.DataFrame(m.last), pd.DataFrame(m.c)
    high, low, volume = pd.DataFrame(z["adj_high"]), z["low"], pd.DataFrame(z["volume"])
    top = pd.DataFrame(z["high"]).shift(1).to_numpy()
    before = c.shift(1).rolling(60, min_periods=40).max().to_numpy()
    flow = volume.fillna(0).rolling(5).sum().to_numpy()
    flow = np.where(flow > 0, flow, np.nan)
    t = dict(amount=f.amt20, bias=(last / last.rolling(20).mean() - 1).to_numpy(), r1=m.day, r5=(last / last.shift(5) - 1).to_numpy(), r20=f.r20, volume=(volume / volume.shift(1).rolling(20, min_periods=15).mean()).to_numpy(),
             top60=(last / high.rolling(60, min_periods=40).max() - 1).to_numpy(), gap=np.where(np.isfinite(top) & np.isfinite(low), low > top, np.nan), done=np.where(np.isfinite(before) & np.isfinite(m.c), m.c > before, np.nan), price=z["close"])
    x = cut(copied("inst"), "trade_date")
    for col, k in (("foreign_net", "foreign5"), ("trust_net", "trust5")):
        t[k] = pd.DataFrame(grid(m, x, col)).rolling(5, min_periods=4).sum().to_numpy() / flow
    debt = pd.DataFrame(grid(m, cut(copied("margin"), "trade_date"), "margin_balance")).ffill(limit=5)
    t["margin20"] = (debt / debt.shift(20).where(lambda d: d > 0) - 1).to_numpy()
    x = cut(copied("holding"), "trade_date")
    t["foreign_own"] = pd.DataFrame(grid(m, x, "foreign_ratio")).ffill(limit=5).to_numpy()
    t["cap"] = pd.DataFrame(grid(m, x, "shares_issued")).ffill(limit=5).to_numpy() * z["close"]
    v = cut(copied("revenue"), "available_date").sort_values(["stock_id", "revenue_month"])
    best = v.groupby("stock_id").revenue.transform(lambda r: r.shift(1).rolling(23, min_periods=23).max())
    v = v.assign(rev_high=np.where(best.notna(), v.revenue > best, np.nan))
    t["rev_high"], t["rev_yoy"] = published(m, v, "rev_high"), published(m, v, "yoy_pct")
    x, own = cut(copied("etf"), "as_of"), np.zeros(m.c.shape)
    for _, g in x[x.stock_id.isin(m.ids)].groupby("etf_id"):                # what every fund held at its newest report
        now, seen = np.zeros(m.c.shape), np.zeros(len(m.days), bool)
        i = m.days.searchsorted(g.as_of)
        ok = i < len(m.days)
        now[i[ok], m.ids.get_indexer(g.stock_id)[ok]], seen[i[ok]] = 1, True
        newest = np.maximum.accumulate(np.where(seen, np.arange(len(m.days)), -1))
        own += np.where(newest[:, None] >= 0, now[np.maximum(newest, 0)], 0)
    t["etfs"], t["tech"] = own, np.tile((m.group != "非電子").astype(float), (len(m.days), 1))
    t |= pocket(m)
    r5, named = np.where(f.ready, t["r5"], np.nan), (t["named20"] > 0).astype(float)
    t["peers5"], t["peers_named"] = np.full(m.c.shape, np.nan), np.zeros(m.c.shape)
    for g in np.unique(m.industry[m.industry != ""]):
        on = np.flatnonzero(m.industry == g)
        part, count = np.nan_to_num(r5[:, on]), np.isfinite(r5[:, on])
        others = count.sum(axis=1, keepdims=True) - count
        t["peers5"][:, on] = np.where(others > 0, (part.sum(axis=1, keepdims=True) - part) / np.maximum(others, 1), np.nan)
        t["peers_named"][:, on] = named[:, on].sum(axis=1, keepdims=True) - named[:, on]
    full, _, _ = r39.load_l3_themes()
    t["ai"] = np.tile(m.ids.isin(set().union(*(full.get(k, set()) for k in r39.AI_BROAD_16))).astype(float), (len(m.days), 1))
    return {k: np.asarray(t[k], float) for k in WAYS["with_ai"]}


def standings(t, pool):
    """Every condition as a rank from -1 to 1 among the candidates of the evening; what is not known sits in the middle."""
    return np.stack([r51.places(a, pool) for a in t.values()], axis=2)


@lru_cache(maxsize=1)
def world():
    m = market()
    m.t = traits(m)
    m.x, m.keys = standings(m.t, m.f.ready), list(m.t)
    m.events = events(m)
    return m


# ---------- what he bought and what he named ----------

def events(m):
    """One row per purchase on a slip and per newly named stock. t: the evening before; known: the day it became public."""
    p = r49.purchases(slips(), m)
    rows = [dict(kind="slip", stock=r.stock, j=r.j, t=r.t - 1, day=r.day, known=r.shown) for r in p.itertuples()]
    bought = {(r.stock, r.t) for r in p.itertuples()}
    for i, sid, _ in r38.newly_named(m.shows, RECENT):
        if sid not in m.ids:
            continue
        s, j = m.days.searchsorted(m.shows[i].day, side="right") - 1, m.ids.get_loc(sid)
        if any((sid, d) in bought for d in range(s - BEFORE, s + 1)):
            continue
        up = [d for d in range(s - 2, s + 1) if m.day[d, j] >= HOT]
        d = up[0] if up else s
        rows.append(dict(kind="title", stock=sid, j=j, t=d - 1, day=m.days[d], known=m.shows[i].day, rose=bool(up)))
    e = pd.DataFrame(rows)
    e["ready"] = m.f.ready[e.t, e.j]
    return e.assign(name=m.name.iloc[e.j].to_numpy(), named=m.t["named20"][e.t, e.j] > 0, ever=m.t["ever"][e.t, e.j] > 0, tech=m.group[e.j] != "非電子").sort_values(["day", "kind", "stock"], ignore_index=True)


def lesson(m, e, tech=False, ranks=None):
    """The choices to learn from: one block per event, his stock first, then everything else he could have picked that evening.
    A newly named stock is only compared with stocks that had not been named either."""
    parts, start, taken = [], [], e.groupby("t").j.agg(set)
    ranks, n = m.x if ranks is None else ranks, 0
    for r in e.itertuples():
        pool = m.f.ready[r.t].copy()
        if r.kind == "title":
            pool &= m.t["named20"][r.t] == 0
        if tech:
            pool &= m.group != "非電子"
        pool[list(taken[r.t])] = False
        rest = np.flatnonzero(pool)
        parts.append(ranks[r.t, np.r_[r.j, rest]])
        start.append(n)
        n += len(rest) + 1
    return SimpleNamespace(x=np.concatenate(parts), start=np.array(start), size=np.diff(np.r_[start, n]), month=e.known.dt.strftime("%Y-%m").to_numpy(), n=len(e))


def chances(x, s, w):
    """How likely the model makes every stock of every event; each event adds up to one."""
    v = x @ w
    v -= np.repeat(np.maximum.reduceat(v, s.start), s.size)
    q = np.exp(v)
    return q / np.repeat(np.add.reduceat(q, s.start), s.size)


def fit(x, s, ridge, w=None, on=None, close=1e-9):
    """Conditional logit with a ridge penalty on the events `on`. x: the conditions used, all events below each other.
    Newton steps, cut in half as long as they make things worse: far from the answer a full step jumps too far."""
    on, w = np.ones(s.n, bool) if on is None else on, np.zeros(x.shape[1]) if w is None else w
    first, some = x[s.start[on]].sum(axis=0), np.repeat(on, s.size)
    worth = lambda q, w: np.log(q[s.start[on]]).sum() - ridge * (w @ w) / 2
    q = chances(x, s, w)
    now = worth(q, w)
    for _ in range(100):
        a = x * (q * some)[:, None]
        mean = np.add.reduceat(a, s.start)
        g, h = first - mean.sum(axis=0) - ridge * w, a.T @ x - mean.T @ mean + ridge * np.eye(len(w))
        step = np.linalg.solve(h, g)
        while True:
            q = chances(x, s, w + step)
            new = worth(q, w + step)
            if new >= now - 1e-9 or np.abs(step).max() < close:
                break
            step = step / 2
        w, now = w + step, new
        if np.abs(step).max() < close:
            return w
    raise RuntimeError("the weights did not settle")


def tuned(x, s):
    """The penalty that guesses left-out months best, looking at the lesson only."""
    score, w = {}, None
    for r in RIDGES[::-1]:
        w = fit(x, s, r, w)
        score[r] = 0.
        for u in np.unique(s.month):
            out = s.month == u
            score[r] += np.log(chances(x, s, fit(x, s, r, w, ~out, 1e-6))[s.start[out]]).sum()
    return max(RIDGES, key=score.get)


def months(m):
    return pd.period_range(START, m.days[-1], freq="M")


def learned(case):
    """Weights for one month of purchases, from what had become public before its first day."""
    way, month, ridge = case
    m = world()
    e = m.events[m.events.ready & (m.events.known < month.start_time)]
    s = lesson(m, e)
    x = s.x[:, [m.keys.index(k) for k in WAYS[way]]]
    ridge = ridge or tuned(x, s)
    return dict(way=way, month=str(month), events=len(e), ridge=ridge, **dict(zip(WAYS[way], fit(x, s, ridge))))


# ---------- the lists ----------

def scores(m, weights):
    """Days by stocks for every way: the score on the evening before a possible purchase; -inf outside the pool. Evenings before the first tested month stay empty."""
    pool, out = m.f.ready, {}
    buy = pd.PeriodIndex(np.r_[m.days[1:], [m.days[-1] + pd.offsets.BDay(1)]], freq="M").astype(str)
    for way, g in weights.groupby("way", sort=False):
        cols, s = [m.keys.index(k) for k in WAYS[way]], np.full(pool.shape, -np.inf)
        for r in g.to_dict("records"):
            on = buy == r["month"]
            s[on] = np.where(pool[on], m.x[on][:, :, cols] @ np.array([r[k] for k in WAYS[way]]), -np.inf)
        out[way] = s
    tested = (buy >= str(START.to_period("M")))[:, None]
    amount = m.x[:, :, m.keys.index("amount")]
    out["amount"] = np.where(pool & tested, amount, -np.inf)
    out["pocket"] = np.where(pool & tested, m.t["named20"] + (amount + 1) / 4, -np.inf)
    return out


def position(s, t, j):
    """Place of a stock on the list of that evening; ties count half; 9999 if it is no candidate."""
    if not np.isfinite(s[t, j]):
        return 9999.
    return 1 + (s[t] > s[t, j] + 1e-12).sum() + ((np.abs(s[t] - s[t, j]) <= 1e-12).sum() - 1) / 2


def tests(m, out):
    """Where his stocks stood the evening before, one row per event and way."""
    e, rows = m.events[m.events.day >= START], []
    for r in e.itertuples():
        for way, s in out.items():
            five = [position(s, t, r.j) for t in range(max(r.t - 4, 0), r.t + 1) if np.isfinite(s[t]).any()]
            rows.append(dict(kind=r.kind, day=r.day, stock=r.stock, name=r.name, known=r.known, named=r.named, ever=r.ever, tech=r.tech, ready=r.ready, rose=r.rose, way=way, position=position(s, r.t, r.j), best5=min(five), pool=int(m.f.ready[r.t].sum())))
    return pd.DataFrame(rows).assign(month=lambda d: d.day.dt.strftime("%Y-%m"), quarter=lambda d: d.day.dt.to_period("Q").astype(str))


def hits(d, size=SIZE, col="position"):
    return 100 * (d[col] <= size).mean()


def found(d):
    rows = []
    cuts = [("全部", lambda x: x), *((q, lambda x, q=q: x[x.quarter == q]) for q in QUARTERS), ("買進前標過", lambda x: x[x.named]), ("買進前沒標過", lambda x: x[~x.named]), ("更早以前標過", lambda x: x[~x.named & x.ever]), ("從沒標過", lambda x: x[~x.ever]), ("電子股", lambda x: x[x.tech]), ("非電子股", lambda x: x[~x.tech])]
    for kind in ("slip", "title"):
        for name, f in cuts:
            x = f(d[d.kind == kind])
            for way, g in x.groupby("way", sort=False):
                rows.append(dict(kind=kind, part=name, way=way, events=len(g), **{f"top{n}": hits(g, n) for n in SIZES}, five=hits(g, SIZE, "best5"), median=g.position.median(), luck=100 * np.minimum(1, SIZE / g.pool).mean()))
    return pd.DataFrame(rows)


def by_chance(gap, rng, draws=DRAWS):
    """How often random signs for the months give at least this sum."""
    gap = np.asarray(gap, float)
    total = (rng.choice([-1., 1.], (draws, len(gap))) * gap).sum(axis=1)
    return (1 + (total >= gap.sum() - 1e-9).sum()) / (draws + 1)


def verdict(d):
    x = d[(d.kind == "slip")].assign(hit=lambda q: q.position <= SIZE)
    y = x.pivot_table(index="month", columns="way", values="hit", aggfunc="sum")
    p = by_chance(y.new - y.old, np.random.default_rng([SEED, 1]))
    new, old = (hits(x[x.way == w]) for w in ("new", "old"))
    q = x[x.way == "new"].groupby("quarter").hit.mean().reindex(QUARTERS) * 100
    title = hits(d[(d.kind == "title") & (d.way == "new")])
    return pd.DataFrame([dict(gate="新口味比舊口味好", value=new - old, other=100 * p, passed=new > old and p < .05), dict(gate="抓得到一半", value=new, other=np.nan, passed=new >= 50),
                         dict(gate="每一季都穩定", value=q.min(), other=np.nan, passed=(q >= 100 / 3 - 1e-9).all()), dict(gate="沒標過的也抓得到", value=title, other=np.nan, passed=title >= 100 / 3 - 1e-9)])


# ---------- question 1: the order of things ----------

def order(m):
    """For every purchase: named in the 20 streams before, first title afterwards, and whether it had risen 9% in a day by then."""
    p, day, rows = r49.purchases(slips(), m), np.array([s.day.to_datetime64() for s in m.shows]), []
    for r in p.itertuples():
        i = np.searchsorted(day, r.day.to_datetime64())                    # the first stream on or after the day of purchase
        before = [s for s in m.shows[max(0, i - RECENT):i] if r.stock in s.stocks]
        after = [k for k in range(i, min(i + RECENT, len(m.shows))) if r.stock in m.shows[k].stocks]
        row = dict(day=r.day, stock=r.stock, name=r.name, before=len(before), slip_wait=m.days.searchsorted(r.shown, side="right") - 1 - r.t, title_wait=np.nan, rose=np.nan, first_day=m.day[r.t, r.j] >= HOT, gain=np.nan)
        if after:
            t = m.days.searchsorted(m.shows[after[0]].day, side="right") - 1
            row |= dict(title_wait=t - r.t, rose=float((m.day[r.t:t + 1, r.j] >= HOT).any()), gain=100 * (m.last[t, r.j] / m.last[r.t - 1, r.j] - 1))
        rows.append(row)
    return pd.DataFrame(rows)


def order_summary(o):
    rows = []
    for name, x in (("全部", o), ("買進前 20 場沒標過", o[o.before == 0]), ("買進前 20 場標過", o[o.before > 0])):
        y = x[x.title_wait.notna()]
        rows.append(dict(part=name, purchases=len(x), later=len(y), same_day=100 * (y.title_wait == 0).mean(), wait=y.title_wait.median(), rose=100 * y.rose.mean(), first_day=100 * x.first_day.mean(), gain=y.gain.median(), slip_wait=x.slip_wait.median()))
    return pd.DataFrame(rows)


# ---------- only for explanation ----------

def precise(m, out):
    """Of the twenty stocks of an evening, how many he bought or named within the next ten trading days; and what became of those that jumped the next day."""
    p = r49.purchases(slips(), m)
    bought, said = np.zeros(m.c.shape, bool), np.zeros(m.c.shape, bool)
    bought[p.t, p.j] = True
    for s in m.shows:
        j = m.ids.get_indexer(s.stocks)
        said[m.days.searchsorted(s.day, side="right") - 1, j[j >= 0]] = True
    either, rows, jumps = bought | said, [], []
    fresh = m.t["named20"] == 0
    for t in range(len(m.days) - 1 - AHEAD):
        if m.days[t + 1] < START:
            continue
        ahead = slice(t + 1, t + 1 + AHEAD)
        pool = np.flatnonzero(m.f.ready[t])
        for way in ("old", "new", "amount", "pocket", "luck"):
            j = pool if way == "luck" else np.argsort(-out[way][t], kind="stable")[:SIZE]
            share = len(j) / SIZE
            on = fresh[t, j]
            rows.append(dict(day=m.days[t], way=way, slip=bought[ahead][:, j].any(axis=0).sum() / share, either=either[ahead][:, j].any(axis=0).sum() / share, fresh=on.sum() / share, fresh_named=(said[ahead][:, j].any(axis=0) & on).sum() / share))
            up = j[(m.day[t + 1, j] >= HOT) & on]
            jumps += [dict(way=way, day=m.days[t + 1], stock=m.ids[k], named=bool(said[t + 1:t + 3, k].any())) for k in up]
    d, u = pd.DataFrame(rows), pd.DataFrame(jumps)
    a = d.groupby("way", sort=False)[["slip", "either", "fresh", "fresh_named"]].mean()
    b = u.groupby("way", sort=False).named.agg(jumped="size", jumped_named=lambda v: 100 * v.mean())
    return a.join(b).reset_index()


def followed(m, out, hold=20):
    """Buy the twenty stocks of an evening at the next open and hold twenty trading days, before costs. For reference only."""
    rows = []
    for t in range(len(m.days) - 1 - hold):
        if m.days[t + 1] < START:
            continue
        r = m.exit[t + 1 + hold] / m.o[t + 1] - 1
        pool = m.f.ready[t] & m.buyable[t + 1]
        own = lambda s: r[[j for j in np.argsort(-s[t], kind="stable")[:SIZE] if pool[j]]]
        rows.append(dict(day=m.days[t + 1], new=100 * np.nanmean(own(out["new"])), old=100 * np.nanmean(own(out["old"])), every=100 * np.nanmean(r[pool]), etf=100 * r[m.etf]))
    d = pd.DataFrame(rows)
    return pd.concat([d.assign(quarter="全部"), d.assign(quarter=d.day.dt.to_period("Q").astype(str))]).groupby("quarter", sort=False)[["new", "old", "every", "etf"]].mean().assign(evenings=lambda q: [len(d), *d.day.dt.to_period("Q").value_counts(sort=False)]).reset_index()


def tonight(m, out, t=-1):
    """The list of the newest evening, with what the research rule of round 62 asks of a stock left out: this is his taste, not advice."""
    s = out["new"][t]
    j = np.argsort(-s, kind="stable")[:SIZE]
    return pd.DataFrame(dict(day=m.days[t], place=np.arange(1, SIZE + 1), stock=m.ids[j], name=m.name.iloc[j].to_numpy(), industry=m.industry[j], old_place=[position(out["old"], len(m.days) + t if t < 0 else t, k) for k in j], score=s[j],
                             **{k: m.t[k][t, j] for k in ("amount", "bias", "r1", "r20", "foreign5", "rev_high", "named20", "ever", "slip")}))


# ---------- is the program right? ----------

def left_out(s, month):
    """Places of his stocks when every month is guessed from the other months, as in round 51."""
    place = np.zeros(s.n)
    for u in np.unique(month):
        v = s.x @ fit(s.x, s, r51.RIDGE, on=month != u)
        for k in np.flatnonzero(month == u):
            i, n = s.start[k], s.size[k]
            place[k] = 1 + (v[i + 1:i + n] > v[i] + 1e-12).sum()
    return place


def same_as_before(m):
    """Round 51 once more: electronics, slips only, the month left out. On its own arrays, then on the new copy of the data."""
    n, then = r51.load(r51.KEYS[1]), r51.read("found").position
    p = r51.purchases(n)
    own = SimpleNamespace(x=standings({k: n.traits[k] for k in OLD}, n.ready), f=SimpleNamespace(ready=n.ready), t=dict(named20=np.zeros(n.ready.shape)))
    e = m.events[(m.events.kind == "slip") & m.events.ready & m.events.tech]
    ranks = standings({k: m.t[k] for k in OLD}, m.f.ready & (m.group != "非電子"))
    month = lambda d: d.day.dt.strftime("%Y-%m").to_numpy()
    rows = [("第五十一輪存檔", then), ("第五十一輪的資料，這輪的程式", left_out(lesson(own, p.assign(kind="slip", known=p.shown)), month(p))), ("這輪的資料和程式", left_out(lesson(m, e, tech=True, ranks=ranks), month(e)))]
    return pd.DataFrame([dict(what=k, events=len(v), in10=int((v <= 10).sum()), in20=int((v <= 20).sum()), top10=100 * (v <= 10).mean(), top20=100 * (v <= 20).mean()) for k, v in rows])


def nobody(case):
    """His stocks replaced by any candidate of the evening: learn and test again."""
    seed, ridges = case
    m, rng = world(), np.random.default_rng([SEED, 2, seed])
    e = m.events[m.events.ready].copy()
    free = [np.flatnonzero(m.f.ready[r.t] & ((m.t["named20"][r.t] == 0) | (r.kind == "slip"))) for r in e.itertuples()]
    e["j"] = [int(rng.choice(p)) for p in free]
    cols, got = [m.keys.index(k) for k in NEW], []
    for month in months(m):
        now = e[(e.kind == "slip") & (e.day.dt.to_period("M") == month)]
        if len(now):
            q = lesson(m, e[e.known < month.start_time])
            w = fit(q.x[:, cols], q, ridges[str(month)], close=1e-6)
            s = np.where(m.f.ready, 0., -np.inf)
            for t in now.t.unique():
                s[t] = np.where(m.f.ready[t], m.x[t][:, cols] @ w, -np.inf)
            got += [(position(s, r.t, r.j) <= SIZE, SIZE / m.f.ready[r.t].sum()) for r in now.itertuples()]
    return dict(seed=seed, events=len(got), hit=100 * np.mean([a for a, _ in got]), luck=100 * np.mean([b for _, b in got]))


def forgetful(upto):
    """All conditions of one evening once more from data that ends that evening: the largest difference."""
    m = world()
    t = m.days.get_loc(upto)
    n = market(upto)
    a, on = traits(n), m.f.ready[t]
    gap = max(np.nanmax(np.abs(np.nan_to_num(a[k][-1][on], nan=-9e9) - np.nan_to_num(m.t[k][t][on], nan=-9e9)) / np.maximum(1, np.abs(np.nan_to_num(m.t[k][t][on])))) for k in m.keys)
    return dict(day=upto, stocks=int(on.sum()), pool_same=bool((n.f.ready[-1] == m.f.ready[t]).all()), gap=float(gap))


# ---------- everything ----------

def run(workers):
    OUT.mkdir(parents=True, exist_ok=True)
    m = world()
    save(m.events.drop(columns=["j", "t"]), "events")
    o = order(m)
    save(o, "order")
    save(order_summary(o), "order_summary")
    save(same_as_before(m), "same_as_before")
    evenings = m.days[np.sort(np.random.default_rng([SEED, 3]).choice(np.arange(m.days.searchsorted(START), len(m.days)), 12, replace=False))]
    with ProcessPoolExecutor(workers) as pool:
        w = pd.DataFrame(pool.map(learned, [(way, u, None) for u in list(months(m))[::-1] for way in ("new", "old")]))
        same = w[w.way == "new"].set_index("month").ridge
        w = pd.concat([w, pd.DataFrame(pool.map(learned, [(way, u, same[str(u)]) for u in months(m) for way in WAYS if way not in ("new", "old")]))])
        w = w.sort_values(["way", "month"], key=lambda c: c.map({k: i for i, k in enumerate(WAYS)}) if c.name == "way" else c, ignore_index=True)
        save(w, "weights")
        print("weights", flush=True)
        ridges = w[w.way == "new"].set_index("month").ridge.to_dict()
        left = pool.map(forgetful, evenings)
        save(pd.DataFrame(pool.map(nobody, [(s, ridges) for s in range(20)])), "nobody")
        save(pd.DataFrame(left), "forgetful")
    out = scores(m, w)
    d = tests(m, out)
    save(d, "tests")
    save(found(d), "found")
    save(verdict(d), "verdict")
    save(precise(m, out), "precise")
    save(followed(m, out), "followed")
    save(tonight(m, out), "tonight")
    for n in ("same_as_before", "nobody", "forgetful", "order_summary", "verdict", "found", "precise", "followed", "tonight"):
        print(n, read(n).round(2).to_string(), sep="\n", flush=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--workers", type=int, default=4)
    run(a.parse_args().workers)
