"""Independent check of round 58: the official pages and the files of companies that left the exchange are read again with another parser, and rising margins, the days on which they are known, accounts,
random deletions, other lists, coefficients, ranges, shares, labels, gates and decisions are worked out again with plain loops, without importing the programs of rounds 52, 57 and 58.
First, in isolated mode because the pages come from outside:  python -I -X utf8 research_lin_round58_audit.py pages
Then:                                                          python -X utf8 -W ignore research_lin_round58_audit.py [workers]"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
import json
import math
import pickle
import re
import sys

HERE = Path(__file__).resolve().parents[1]
OUT, LOCAL = HERE / "research" / "lin_round58", HERE / ".local" / "lin_round58"
KEYS, PERIODS, FULL = ("2012-16", "2017-26"), ("2012-16", "2017-23", "2024-26"), "2017-26"
RULES = ("breakout", "revenue", "pattern", "order", "above", "weak", "trail", "margin")
GROUPS = ("electronics", "others", "survivors")
NEEDED = ("營業收入", "營業毛利(毛損)", "營業淨利(淨損)")                       # the headings of ordinary companies
FIRST = 4 * 2013 + 1                                                     # quarters are numbered 4 * year + season; from this one on there is only one report
SOME = (0, 3, 18, 44, 83, 111, 125, 127)                                 # combinations that are run once more, always with rising margins
SETS, TURNS, FAKES = (0, 57, 199), (0, 123, 499), (0, 57, 199)
VIEWS = dict(main=("main", 40, True, None), quarter=("quarter", 40, True, None), twice=("twice", 40, True, None), gross=("gross", 40, True, None), operating=("operating", 40, True, None), point=("point", 40, True, None),
             level=("level", 40, True, None), hold20=("main", 20, True, None), hold60=("main", 60, True, None), below=("main", 40, False, None), new=("main", 40, True, True), old=("main", 40, True, False))
STRATEGIES, WAYS = ("Q", "E2"), ("now", "add", "swap")


# ---------- raw pages (isolated mode; standard library only) ----------

class Cells(HTMLParser):
    """Text of every table cell, row by row."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.open = [], False

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        if tag in ("td", "th"):
            self.rows = self.rows or [[]]
            self.rows[-1].append("")
            self.open = True

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self.open = False

    def handle_data(self, text):
        if self.open:
            self.rows[-1][-1] += text


def amount(text):
    text = text.replace(",", "")
    return float(text) if re.fullmatch(r"-?\d+(\.\d+)?", text) else None


def pages():
    """{(stock, year, season): three figures of the year so far, or None for a report without them}, per official table; and the single quarters of the companies that left."""
    out = {t: {} for t in ("t51sb13", "t51sb08", "t163sb06")}
    files = sorted((LOCAL / "mops").glob("*.html"), key=lambda p: (p.stem.split("_")[1] == "otc", p.stem))      # the second market overwrites the first
    for path in files:
        table, _, year, season = path.stem.split("_")
        reader, at, width = Cells(), None, 0
        reader.feed(path.read_text("utf-8"))
        for row in reader.rows:
            c = ["".join(x.split()) for x in row]
            if c and c[0] == "公司代號":
                names = {n: k for k, n in enumerate(c)}
                if table == "t163sb06":
                    at = [next(k for n, k in names.items() if n.startswith(w)) for w in ("營業收入", "毛利率", "營業利益率")]
                else:
                    at = [names[n] for n in NEEDED] if all(n in names for n in NEEDED) else []
                width = len(c)
            elif c and at is not None and len(c) == width and re.fullmatch(r"\d{4}", c[0]):
                out[table][c[0], int(year) + 1911, int(season)] = tuple(amount(c[k]) for k in at) if at else None
    gone = defaultdict(dict)
    for path in (LOCAL / "finmind").glob("*.json"):
        for r in json.loads(path.read_text("utf-8")):
            y, m, _ = map(int, r["date"].split("-"))
            gone[path.stem, y, m // 3][r["type"]] = float(r["value"])
    out["gone"] = {k: tuple(v.get(n) for n in ("Revenue", "GrossProfit", "OperatingIncome")) for k, v in gone.items()}
    (LOCAL / "audit_pages.pkl").write_bytes(pickle.dumps(out))
    print({k: len(v) for k, v in out.items()}, len(files), "pages")


if __name__ == "__main__" and sys.argv[1:] == ["pages"]:
    pages()
    sys.exit()

import numpy as np
import pandas as pd

from research_lin_round51_audit import critical, spread
from research_lin_round52_audit import books, summary, trade
from research_lin_round57_audit import market


# ---------- margins ----------

def percent(x):
    """Gross and operating margin of (revenue, gross profit, operating income)."""
    if x is None or any(v is None or v != v for v in x) or x[0] <= 0:
        return None
    return 100 * x[1] / x[0], 100 * x[2] / x[0]


def single(table):
    """One quarter by itself, from the year so far."""
    out = {}
    for (stock, y, s), x in table.items():
        before = (0, 0, 0) if s == 1 else table.get((stock, y, s - 1))
        if x is not None and before is not None and None not in x and None not in before:
            out[stock, 4 * y + s] = percent(tuple(a - b for a, b in zip(x, before)))
    return {k: v for k, v in out.items() if v}


@lru_cache(maxsize=1)
def reports():
    raw = pickle.loads((LOCAL / "audit_pages.pkl").read_bytes())
    own = {}
    for r in pd.read_pickle(LOCAL / "database.pkl").itertuples():
        own[r.stock, 4 * r.quarter.year + r.quarter.quarter] = percent((r.revenue, r.gross, r.operating))
    gone = {(s, 4 * y + q): percent(x) for (s, y, q), x in raw["gone"].items()}
    since = lambda x, after: {k: v for k, v in x.items() if v and (k[1] >= FIRST) == after}
    return dict(group=single(raw["t51sb13"]), alone=single(raw["t51sb08"]), gone_before=since(gone, False), since=since(own, True), gone=since(gone, True)), {s for s, y, _ in raw["t51sb13"] if y == 2012}


def difference(stock, q, back):
    """Points by which the margins of a quarter differ from those of an earlier one, both on the same basis."""
    b, filed = reports()
    for x in b.values():
        if (stock, q) in x and (stock, q - back) in x:
            now, ago = x[stock, q], x[stock, q - back]
            return now[0] - ago[0], now[1] - ago[1]
    now, ago = b["since"].get((stock, q)), b["group"].get((stock, q - back))
    if ago is None and stock not in filed:
        ago = b["alone"].get((stock, q - back))
    return (now[0] - ago[0], now[1] - ago[1]) if now and ago else None


def final_day(q):
    y, s = divmod(q - 1, 4)
    return pd.Timestamp(*((y, 5, 15), (y, 8, 14) if y >= 2013 else (y, 9, 13), (y, 11, 14), (y + 1, 3, 31))[s])


def known_quarter(day):
    q = 4 * day.year + 4
    while final_day(q) >= day:
        q -= 1
    return q, (day - final_day(q)).days


@lru_cache(maxsize=None)
def status(stock, q):
    """What can be said about one report: 1, 0 or unknown for every definition, and the level of the gross margin."""
    year, last, before = difference(stock, q, 4), difference(stock, q, 1), difference(stock, q - 1, 4)
    yes = lambda x, test: math.nan if x is None else float(test(x))
    main = lambda x: yes(x, lambda v: v[0] > 0 and v[1] > 0)
    level = next((x[stock, q][0] for x in reports()[0].values() if (stock, q) in x), math.nan)
    return dict(main=main(year), quarter=main(last), twice=main(year) * main(before), gross=yes(year, lambda v: v[0] > 0), operating=yes(year, lambda v: v[1] > 0), point=yes(year, lambda v: v[0] >= 1 and v[1] >= 1), level=level)


@lru_cache(maxsize=2)
def marks(who, key):
    """Every definition for every stock in the pool of every Thursday; unknown outside the pool."""
    m = market(who, key)
    out, age = {k: np.full(m.pool.shape, np.nan) for k in ("main", "quarter", "twice", "gross", "operating", "point", "level")}, []
    for k, i in enumerate(m.t):
        q, days = known_quarter(m.days[i])
        age.append(days)
        for j in np.flatnonzero(m.pool[k]):
            for name, v in status(m.ids[j], q).items():
                out[name][k, j] = v
        level = np.sort(out["level"][k][np.isfinite(out["level"][k])])
        spot = (len(level) - 1) * 2 / 3
        cut = level[int(spot)] + (spot - int(spot)) * (level[min(int(spot) + 1, len(level) - 1)] - level[int(spot)])
        out["level"][k] = np.where(np.isfinite(out["level"][k]), out["level"][k] > cut, np.nan)
    return out, np.array(age)


def cells(case):
    """Marks that differ from the program's inside the pool, and the table of counts."""
    who, key = case
    m, (mine, age) = market(who, key), marks(who, key)
    rows, theirs = [], np.load(LOCAL / f"marks_{who}_{key}.npz")
    ids = [str(s) for s in (pd.read_pickle(HERE / ".local" / "lin_round57" / f"others_{key}.pkl") if who == "others" else pd.read_pickle(HERE / ".local" / "lin_round52" / f"{key}_filled.pkl"))["ids"]]
    at = [m.ids.index(s) for s in ids]
    for name, x in mine.items():
        x = x[:, at]
        y = np.where(m.pool[:, at], theirs[name], np.nan)
        rows.append((f"{who} {key} {name} 標記不同的股票數", 0, int((~((x == y) | (np.isnan(x) & np.isnan(y)))).sum())))
    rows.append((f"{who} {key} 期限過後天數不同的週四", 0, int((theirs["age"] != age).sum())))
    count, x = [], mine["main"]
    for y in sorted({m.days[i].year for i in m.t}):
        n = c = up = sold = sold_up = b = b_known = b_up = evenings = 0
        for k, i in enumerate(m.t):
            if m.days[i].year == y:
                evenings += 1
                for j in np.flatnonzero(m.pool[k]):
                    three = m.breakout[k, j] and m.revenue[k, j] and m.pattern[k, j] and m.above[i]
                    known, rises = x[k, j] == x[k, j], x[k, j] == 1
                    n, c, up, b, b_known, b_up = n + 1, c + known, up + rises, b + three, b_known + (three and known), b_up + (three and rises)
                    sold, sold_up = sold + (m.revenue[k, j] and known), sold_up + (m.revenue[k, j] and rises)
        count.append(dict(who=who, year=y, evenings=evenings, pool=n / evenings, known=100 * c / n, up=100 * up / c, up_with_revenue=100 * sold_up / sold, breakouts=b, breakouts_known=b_known, breakouts_up=b_up))
    return rows, count


# ---------- accounts ----------

def only(m, keep):
    return SimpleNamespace(**vars(m) | dict(pool=m.pool & keep))


def rising(who, key):
    return marks(who, key)[0]["main"] == 1


def account(case):
    """One combination of the seven rules with rising margins only, or one form of a strategy."""
    who, key, on, n = case
    if who in STRATEGIES:
        m, bit = market("electronics", key), 127 if on != "swap" else 125
        m = m if on == "now" else only(m, rising("electronics", key))
        curves, counts = books(m, bit, n, who == "E2")
        return case, summary(m, curves, counts), None
    m = only(market(who, key), rising(who, key))
    curves, counts = books(m, on, n)
    quarter = np.array([f"{d.year}Q{d.quarter}" for d in m.days])
    ends = [np.flatnonzero(quarter == q)[-1] for q in pd.unique(quarter[m.t0:])]
    level = np.log(curves[:, [m.t0 - 1, *ends]]).mean(axis=0)
    return case, summary(m, curves, counts), pd.Series(np.diff(level), index=quarter[ends])


def shuffled(case):
    """The same number of candidates on every Thursday, but random ones."""
    rule, key, way, n = case
    m, up, official = market("electronics", key), rising("electronics", key), rule == "E2"
    rng, keep = np.random.default_rng([58, 2, STRATEGIES.index(rule), KEYS.index(key), WAYS.index(way), n]), np.zeros(m.pool.shape, bool)
    for k in range(len(m.t)):
        j = [x for x in np.flatnonzero(m.pool[k]) if m.breakout[k, x] and (m.core[x] if official else m.pattern[k, x]) and (way == "swap" or m.revenue[k, x])]
        keep[k, j] = rng.permutation(up[k, j])
    assert all(keep[k].sum() <= up[k].sum() for k in range(len(m.t)))
    x = only(m, keep)
    return case, {p: np.median(v, axis=1) for p, v in summary(x, *books(x, 125 if way == "swap" else 127, 100, official)).items()}


def other_list(case):
    """One other list, in all three forms."""
    rule, key, n = case
    m, up = market("electronics", key), rising("electronics", key)
    order = np.random.default_rng([58, 3, STRATEGIES.index(rule), KEYS.index(key), n]).permutation(len(m.ids))
    if rule == "E2":
        signals = np.zeros(len(m.ids), int)
        for k, i in enumerate(m.t):
            if m.above[i]:
                signals += m.pool[k] & m.breakout[k] & m.revenue[k]
        want, got, take = signals[m.core].sum(), 0, []
        for j in order:
            take.append(j)
            got += signals[j]
            if got >= want:
                break
    else:
        take = order[:len(order) // 2]
    on = np.isin(np.arange(len(m.ids)), take)
    base = SimpleNamespace(**vars(m) | dict(core=on)) if rule == "E2" else only(m, on)
    d = {way: summary(m, *books(base if way == "now" else only(base, up), 125 if way == "swap" else 127, 100, rule == "E2")) for way in WAYS}
    return case, len(take), {(way, p): (np.median(d["now"][p][0]), np.median(d[way][p][0]), np.median(d[way][p][0] - d["now"][p][0]), np.median(d[way][p][1] - d["now"][p][1])) for way in ("add", "swap") for p in d["now"]}


# ---------- stock by stock ----------

def later(m, i, j, hold):
    on = np.flatnonzero(m.sell[i + 1 + hold:, j])
    return 100 * ((m.o[i + 1 + hold + on[0], j] if len(on) else m.last[-1, j]) / m.o[i + 1, j] - 1)


def evenings(case):
    """One row per Thursday; a set number shuffles the margins among the stocks of the evening."""
    who, key, tag = case
    m, (x, age), rows = market(who, key), marks(who, key), []
    look, hold, above, new = VIEWS["main" if isinstance(tag, int) else tag]
    rng = np.random.default_rng([58, 4, tag]) if isinstance(tag, int) else None
    for k, i in enumerate(m.t):
        if i + 1 + hold >= len(m.days) or bool(m.above[i]) != above:
            continue
        j = np.flatnonzero(m.pool[k] & (x[look][k] == x[look][k]))
        up = x[look][k, j] > 0
        if rng is not None:
            up = rng.permutation(up)
        if new is not None and (age[k] <= 28) != new:
            continue
        y = np.array([later(m, i, v, hold) for v in j])
        sold = m.revenue[k, j]
        columns = [m.breakout[k, j], sold, m.pattern[k, j], np.where(m.foreign[k, j], np.where(m.high[k, j], 2, 1), 0), up]
        fine = [c for c, v in enumerate(columns) if (v > 0).sum() >= 3 and (v == 0).sum() >= 3]
        a = np.column_stack([np.ones(len(y)), *[columns[c].astype(float) for c in fine]])
        b = np.linalg.pinv(a.T @ a) @ (a.T @ y)
        row = {("breakout", "revenue", "pattern", "order", "margin")[c]: b[1 + n] for n, c in enumerate(fine)}
        part = lambda on: sum(y[on]) / on.sum() if on.any() else np.nan
        whole = sum(y) / len(y)
        rows.append(dict(who=who, what=tag, day=m.days[i + 1]) | row | dict(gap=part(up) - part(~up), both=part(up & sold) - whole, only_revenue=part(~up & sold) - whole, only_margin=part(up & ~sold) - whole, neither=part(~up & ~sold) - whole))
    return pd.DataFrame(rows)


# ---------- added after the results were known: single trades and idle money ----------

def single_trades(case):
    """Every breakout with growing revenue above the season line: its result under the selling rules and whether its margins were rising."""
    who, key = case
    m, x = market(who, key), marks(who, key)[0]["main"]
    return pd.DataFrame([dict(market=who, account=key, day=m.days[i], stock=m.ids[j], ret=100 * (trade(m, int(i), int(j), True, True)[0][-1] - 1), up=x[k, j], strong=bool(m.pattern[k, j]), core=bool(who == "electronics" and m.core[j]))
                         for k, i in enumerate(m.t) if m.above[i] for j in np.flatnonzero(m.pool[k] & m.breakout[k] & m.revenue[k])])


def ledger(case):
    """1,000 accounts, one after the other: which part of them makes every trade, and how much of the money is in stocks."""
    rule, key, way = case
    m, up = market("electronics", key), marks("electronics", key)[0]["main"]
    T, official, todo, paths, count = len(m.days), rule == "E2", [], {}, defaultdict(int)
    for k, i in enumerate(m.t):
        j = [x for x in np.flatnonzero(m.pool[k]) if m.above[i] and m.breakout[k, x] and (m.core[x] if official else m.pattern[k, x]) and (way == "swap" or m.revenue[k, x]) and (way == "now" or up[k, x] == 1)]
        if j:
            u = np.array([np.random.default_rng([43, int(m.ids[x]), m.days[i].toordinal()]).random(1000) for x in j])
            u += 2 * (m.seeded[j] if official else np.where(m.foreign[k, j], np.where(m.high[k, j], 2, 1), 0))[:, None]
            todo.append((int(i) + 1, j, np.argsort(-u, axis=0)))
            for x in j:
                paths[int(i) + 1, x] = trade(m, int(i), int(x), True, True)
    share = np.zeros(T)
    for a in range(1000):
        cash, inside, held, back = np.ones(T), np.zeros(T), {}, 0.
        for d, j, order in todo:
            held = {x: end for x, end in held.items() if end >= d}
            for x in (j[n] for n in order[:, a]):
                worth = cash[d - 1] + inside[d - 1]
                if len(held) >= 10 or cash[d] < worth / 20:
                    break
                if x in held:
                    continue
                v, ended = paths[d, x]
                money, end = min(worth / 10, cash[d]), d + len(v) - 1
                cash[d:] -= money
                inside[d:end + 1] += money * v
                if ended:
                    cash[end + 1:] += money * v[-1]
                held[x] = end if ended else T
                count[d, x] += 1
        share += inside / (cash + inside)
    spans = {"2012-16": [("2012-16", "2012", "2017")], FULL: [("2017-23", "2017", "2024"), ("2024-26", "2024", "2027"), (FULL, "2017", "2027")]}[key]
    parts = {p: 100 * np.mean(share[(m.days >= a) & (m.days < z)] / 1000) for p, a, z in spans}
    return case, {(m.days[d - 1], m.ids[x]): (count[d, x] / 1000, 100 * (v[-1] - 1)) for (d, x), (v, _) in paths.items()}, parts


# ---------- shares, labels, gates ----------

def dividends(v):
    """Share of every rule from what each group of rules adds beyond its smaller groups. v: 256 rows."""
    d = np.array(v, float)
    for k in range(8):
        for s in range(256):
            if s >> k & 1:
                d[s] -= d[s ^ 1 << k]
    return np.array([sum(d[s] / bin(s).count("1") for s in range(256) if s >> k & 1) for k in range(8)])


def labels(q, s):
    """q: growth by quarter and combination, margins as the eighth bit; s: ranges stock by stock."""
    v = q[[str(c) for c in range(256)]].to_numpy().T
    year = np.array([int(c[:4]) for c in q.index])
    era = np.where(year < 2017, PERIODS[0], np.where(year < 2024, PERIODS[1], PERIODS[2]))
    turn = lambda log, on: 100 * log * (math.exp(4 * v[255, on].mean()) - math.exp(4 * v[0, on].mean())) / (4 * v[255, on].mean() - 4 * v[0, on].mean())
    share, every, n, rows = dividends(v), np.ones(len(year), bool), len(year), []
    half = lambda x, p: critical(n - 1, p) * math.sqrt(((x - x.mean()) ** 2).sum() * n / (n - 1)) / n
    for k, name in enumerate(RULES):
        mean, wide = share[k].mean(), half(share[k], .01)
        parts = [4 * share[k][era == p].mean() for p in PERIODS]
        better = 100 * np.mean([v[x | 1 << k].sum() > v[x].sum() for x in range(256) if not x >> k & 1])
        sure = mean > wide or (name in s.index and s.low[name] > 0)
        mark = ("站得住" if sure else "可能有用") if min(parts) > 0 and better >= 75 else "幫倒忙" if max(parts) < 0 and better <= 25 else "看不出來"
        rows.append(dict(key=name, verdict=mark, gain=turn(4 * mean, every), low=turn(4 * (mean - wide), every), high=turn(4 * (mean + wide), every), contexts=better, **{f"gain_{p}": turn(x, era == p) for p, x in zip(PERIODS, parts)}))
    d = share[7] - share[1]
    return pd.DataFrame(rows).set_index("key"), dict(gap=turn(4 * d.mean(), every), low=turn(4 * (d.mean() - half(d, .05)), every), high=turn(4 * (d.mean() + half(d, .05)), every))


def run(workers=6):
    rows = []

    def check(what, theirs, mine, close=1e-6):
        same = theirs == mine if isinstance(theirs, str) else abs(theirs - mine) <= close or (np.isnan(theirs) and np.isnan(mine))
        rows.append(dict(what=what, program=theirs, audit=mine, same=bool(same)))

    r = lambda name, folder=OUT, **q: pd.read_csv(folder / f"{name}.csv", encoding="utf-8-sig", **q)
    main = [(rule, k, way, 1000) for k in KEYS[::-1] for rule in STRATEGIES for way in WAYS]
    some = [(who, k, s, 300) for k in KEYS[::-1] for who in GROUPS for s in SOME]
    fake = [(rule, k, way, n) for k in KEYS[::-1] for rule in STRATEGIES for way in ("add", "swap") for n in SETS]
    turns = [(rule, k, n) for k in KEYS[::-1] for rule in STRATEGIES for n in TURNS]
    looks = [(who, k, tag) for who in GROUPS for tag in (VIEWS if who != "survivors" else ("main",)) for k in KEYS] + [(who, k, n) for who in GROUPS[:2] for n in FAKES for k in KEYS]
    with ProcessPoolExecutor(workers) as pool:
        pairs = [(who, k) for who in GROUPS[:2] for k in KEYS]
        jobs = [[pool.submit(f, c) for c in x] for f, x in ((account, main + some), (ledger, [c[:3] for c in main]), (shuffled, fake), (other_list, turns), (evenings, looks), (cells, pairs), (single_trades, pairs))]
        first, books_, second, third, fourth, fifth, singles = ([f.result() for f in x] for x in jobs)
    # marks and counts
    for part, _ in fifth:
        for what, theirs, mine in part:
            check(what, theirs, mine)
    c, mine = r("counts").set_index(["who", "year"]), pd.DataFrame([x for _, part in fifth for x in part]).set_index(["who", "year"])
    check("逐年檔數表的列數", len(c), len(mine))
    for name in c.columns:
        check(f"逐年檔數表 {name}，最大差異", 0., float((c[name] - mine[name].reindex(c.index)).abs().max()))
    # the database against the official table of the same quarters
    site, own, total = pickle.loads((LOCAL / "audit_pages.pkl").read_bytes())["t163sb06"], {}, {}
    for x in pd.read_pickle(LOCAL / "database.pkl").sort_values(["stock", "quarter"]).itertuples():
        y, s = x.quarter.year, x.quarter.quarter
        before = (0, 0, 0) if s == 1 else total.get((x.stock, y, s - 1))
        if before:                                                       # a missing figure adds nothing to the year so far, and that quarter itself cannot be compared
            total[x.stock, y, s] = tuple(a + (0 if b != b else b) for a, b in zip(before, (x.revenue, x.gross, x.operating)))
            if x.revenue == x.revenue and x.gross == x.gross and x.operating == x.operating:
                own[x.stock, y, s] = percent(total[x.stock, y, s])
    pairs = {k: (site[k][1:], own[k]) for k in site if own.get(k) and None not in site[k][1:]}
    off = [max(abs(a - b) for a, b in zip(*v)) for v in pairs.values()]
    up = lambda k, w: all(pairs[k][w][n] > pairs[k[0], k[1] - 1, k[2]][w][n] for n in (0, 1))
    both = [k for k in pairs if (k[0], k[1] - 1, k[2]) in pairs]
    for name, v in dict(quarters=len(pairs), companies=len({k[0] for k in pairs}), equal=100 * np.mean([x <= .02 for x in off]), close=100 * np.mean([x <= .5 for x in off]), compared=len(both), same_rise=100 * np.mean([up(k, 0) == up(k, 1) for k in both])).items():
        check(f"資料庫與官方彙總表 {name}", float(r("agreement")[name][0]), float(v), .01)
    # accounts
    t, kept = r("accounts").set_index(["rule", "way", "segment"]), {case: spans for case, spans, _ in first}
    for rule, key, way, n in main:
        for p, x in kept[rule, key, way, n].items():
            base = kept[rule, key, "now", n][p]
            got = dict(cagr=np.median(x[0]), mdd=np.median(x[1]), entries=np.median(x[2]), more=np.median(x[0] - base[0]), better=100 * np.mean(x[0] - base[0] > 1e-9), mdd_gap=np.median(x[1]) - np.median(base[1]))
            for name, v in got.items():
                check(f"{rule} {way} {p} {name}", float(t.loc[(rule, way, p), name]), float(v))
    quarters, middle = {who: r(f"quarters_{who}").set_index("quarter") for who in GROUPS}, {who: r(f"middle_{who}") for who in GROUPS}
    for (who, key, on, n), spans, growth in first:
        if who in GROUPS:
            check(f"{who} 組合 {on} 加毛利率 {key} 每季平均成長，最大差異", 0., float(np.abs(quarters[who][str(on)].reindex(growth.index) - growth).max()), 1e-7)
            x = middle[who][middle[who].on == on].set_index("segment")
            for p, y in spans.items():
                check(f"{who} 組合 {on} 加毛利率 {p} 年化、回檔、筆數中位數，最大差異", 0., float(np.abs(x.loc[p, ["cagr", "mdd", "entries"]].to_numpy(float) - np.median(y, axis=1)).max()))
    w = r("deleted").set_index(["rule", "way", "set", "segment"])
    for (rule, key, way, n), spans in second:
        for p, y in spans.items():
            check(f"隨機刪除 {rule} {way} 第 {n} 次 {p}，最大差異", 0., float(np.abs(w.loc[(rule, way, n, p), ["cagr", "mdd", "entries"]].to_numpy(float) - y).max()))
    x = r("lists").set_index(["rule", "way", "n", "segment"])
    for (rule, key, n), size, got in third:
        for (way, p), v in got.items():
            y = x.loc[(rule, way, n, p)]
            check(f"別的名單 {rule} {way} 第 {n} 份 {p}，最大差異", 0., float(np.abs(y[["now", "then", "more", "deeper"]].to_numpy(float) - v).max()))
            check(f"別的名單 {rule} {way} 第 {n} 份 {p} 公司數", int(y.companies), size)
    # stock by stock
    d, s = pd.concat(fourth, ignore_index=True), r("stocks")
    era = np.where(d.day < pd.Timestamp("2017-01-01"), PERIODS[0], np.where(d.day < pd.Timestamp("2024-01-01"), PERIODS[1], PERIODS[2]))
    for (who, what, key), g in s[s.evenings > 0].groupby(["who", "what", "key"], sort=False):
        worst, on = 0., (d.who == who) & (d.what == what) & d[key].notna()
        for y in g.itertuples():
            v = d[on & ((y.period == "全部") | (era == y.period))]
            worst = max(worst, abs(y.evenings - len(v)), *np.abs(np.array([y.value, y.low, y.high]) - spread(v[key].to_numpy(), np.ones(len(v)), v.day, .01)))
        check(f"個股 {who} {what} {key} 平均與範圍，最大差異", 0., float(worst), 1e-4)
    f = r("fake").set_index(["who", "set"])
    for who in GROUPS[:2]:
        for n in FAKES:
            v = d[(d.who == who) & (d.what == n) & d.margin.notna()]
            for name, y in zip(("value", "low", "high"), spread(v.margin.to_numpy(), np.ones(len(v)), v.day, .01)):
                check(f"假標記 {who} 第 {n} 組 {name}", float(f.loc[(who, n), name]), float(y), 1e-4)
        g = f.loc[who]
        check(f"假標記 {who} 範圍沒包含零的組數", int(g.out.sum()), int(((g.low > 0) | (g.high < 0)).sum()))
    # labels and answers
    older = dict(electronics=r("quarters_filled", HERE / "research" / "lin_round52").set_index("quarter"), **{who: r(f"quarters_{who}", HERE / "research" / "lin_round57").set_index("quarter") for who in GROUPS[1:]})
    one, v, a, mark, gap = s[(s.what == "main") & (s.period == "全部")].set_index(["who", "key"]), r("verdict").set_index(["who", "key"]), r("against").set_index("who"), {}, {}
    for who in GROUPS:
        q = pd.concat([older[who], quarters[who].rename(columns=lambda c: str(int(c) + 128))], axis=1)
        got, gap[who] = labels(q, one.loc[who])
        mark[who] = got.verdict["margin"]
        for k in RULES:
            check(f"{who} {k} 判定", v.verdict[who, k], got.verdict[k])
            check(f"{who} {k} 貢獻、範圍、情境、時期，最大差異", 0., float(np.abs(v.loc[(who, k), got.columns[1:]].to_numpy(float) - got.loc[k, got.columns[1:]].to_numpy(float)).max()), 1e-4)
        for name, y in gap[who].items():
            check(f"{who} 毛利率減月營收 {name}", float(a[name][who]), float(y), 1e-4)
    useful = [mark[who] in ("站得住", "可能有用") for who in GROUPS[:2]]
    first_word = "有用" if all(useful) else "只在一群有用" if any(useful) else "幫倒忙" if mark["electronics"] == mark["others"] == "幫倒忙" else "看不出來"
    x, y = gap["electronics"], gap["others"]
    second_word = "毛利率比較有用" if min(x["gap"], y["gap"]) > 0 and max(x["low"], y["low"]) > 0 else "月營收比較有用" if max(x["gap"], y["gap"]) < 0 and min(x["high"], y["high"]) < 0 else "分不出高下"
    z = r("answers").iloc[0]
    check("第一問", z["first"], first_word)
    check("第二問", z["second"], second_word)
    for who in GROUPS:
        check(f"第一問 {who}", z[who], mark[who])
    # gates, from the tables on file
    g, x, w = r("gates").set_index(["rule", "way", "gate"]), r("lists"), r("deleted")
    for rule in STRATEGIES:
        for way in ("add", "swap"):
            y, z, n = t.loc[(rule, way)], w[(w.rule == rule) & (w.way == way) & (w.segment == FULL)].set_index("set").cagr, x[(x.rule == rule) & (x.way == way)]
            beaten = 100 * np.mean([z[-1] - z[k] > 1e-9 for k in range(200)])
            better, worst = 100 * np.mean(n[n.segment == FULL].more > 1e-9), min(np.median(n[n.segment == p].more) for p in PERIODS)
            lines = {"多數順序賺更多": (y.better[FULL], y.better[FULL] >= 75), "三個時期都沒有少賺": (min(y.more[p] for p in PERIODS), min(y.more[p] for p in PERIODS) >= -1e-9),
                     "回檔沒有變深": (min(y.mdd_gap[p] for p in PERIODS), min(y.mdd_gap[p] for p in PERIODS) >= -1 - 1e-9), "不是碰巧": (beaten, beaten >= 95), "換名單也有用": (better, better >= 80 and worst >= -1e-9)}
            for name, (value, ok) in lines.items():
                check(f"五關 {rule} {way} {name}", float(g.loc[(rule, way, name), "value"]), float(value), 1e-5)
                check(f"五關 {rule} {way} {name} 過不過", bool(g.loc[(rule, way, name), "passed"]), bool(ok))
            word = "建議放進前瞻紀錄" if first_word == "有用" and all(ok for _, ok in lines.values()) else "不改"
            check(f"決定 {rule} {way}", g.loc[(rule, way, "多數順序賺更多"), "decision"], word)
    # added after the results were known
    b, mine = r("breakouts", dtype=dict(stock=str), parse_dates=["day"]), pd.concat(singles, ignore_index=True)
    y = b.merge(mine, on=["market", "account", "day", "stock"], how="outer", suffixes=("", "_own"), indicator=True)
    check("營收成長的突破筆數", len(b), len(mine))
    check("突破清單不同的筆數", 0, int((y._merge != "both").sum()))
    check("突破每筆報酬，最大差異", 0., float((y.ret - y.ret_own).abs().max()))
    check("突破當晚毛利率標記不同的筆數", 0, int((~((y.up == y.up_own) | (y.up.isna() & y.up_own.isna()))).sum()))
    check("突破的型態或名單標記不同的筆數", 0, int((((y.q >= 2) != y.strong) | ((y.market == "electronics") & (y.core.astype(bool) != y.core_own))).sum()))
    z = r("by_margin").set_index(["market", "group", "up"])
    check("毛利率分組表的列數", len(z), 10)
    for who, group, up in z.index:
        d = mine[(mine.market == who) & (mine.strong if group == "Q" else mine.core if group == "E2" else True) & mine.up.notna()]
        e, sides = d[d.up == up].ret, defaultdict(lambda: ([], []))
        for v in d.itertuples():
            sides[v.day][int(v.up)].append(v.ret)
        both = [(day, sum(u) / len(u) - sum(w) / len(w)) for day, (w, u) in sides.items() if w and u]
        mean, low, high = spread(np.array([v for _, v in both]), np.ones(len(both)), [day for day, _ in both], .05)
        got = dict(breakouts=len(e), ret=sum(e) / len(e), middle=np.median(e), doubled=sum(e >= 100), evenings=len(both), gap=mean, low=low, high=high)
        for name, v in got.items():
            check(f"毛利率分組 {who} {group} {'上升' if up else '沒上升'} {name}", float(z.loc[(who, group, up), name]), float(v), 1e-4)
    x, own, parts = r("trades", dtype=dict(stock=str), parse_dates=["day"]).set_index(["rule", "account", "day", "stock"]), defaultdict(dict), r("invested").set_index(["rule", "way", "segment"]).invested
    for (rule, key, way), got, inside in books_:
        for (day, stock), v in got.items():
            own[rule, key, day, stock][way] = v
        for p, v in inside.items():
            check(f"資金在股票裡的比例 {rule} {way} {p}", float(parts[rule, way, p]), float(v))
    check("三種買法的交易筆數", len(x), len(own))
    check("三種買法的交易清單", "一樣", "一樣" if set(x.index) == set(own) else "不同")
    worst, years = dict.fromkeys(("now", "add", "swap", "ret", "add_effect", "swap_effect"), 0.), defaultdict(lambda: [0., 0.])
    for k, line in zip(x.index, x.itertuples()):
        v = own[k]
        share, ret = {way: v[way][0] if way in v else 0. for way in WAYS}, next(iter(v.values()))[1]
        effect = {f"{way}_effect": (share[way] - share["now"]) * ret / 10 for way in ("add", "swap")}
        for name, value in dict(**share, ret=ret, **effect).items():
            worst[name] = max(worst[name], abs(getattr(line, name) - value))
        for n, name in enumerate(effect):
            years[k[0], k[2].year][n] += effect[name]
    for name, v in worst.items():
        check(f"每筆交易 {name}，最大差異", 0., float(v))
    y = r("effects").set_index(["rule", "year"])
    check("逐年影響的列數", len(y), len(years))
    check("逐年影響，最大差異", 0., float(max(abs(y.loc[k, f"{way}_effect"] - v[n]) for k, v in years.items() for n, way in enumerate(("add", "swap")))))
    x = pd.DataFrame(rows)
    x.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig", float_format="%.8f")
    print(x[~x.same].to_string(index=False) if not x.same.all() else "", "same", int(x.same.sum()), "of", len(x))


if __name__ == "__main__":
    run(*map(int, sys.argv[1:]))
