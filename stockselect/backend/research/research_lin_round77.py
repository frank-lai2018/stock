"""Round 77. On the evening of a day on which the members sold, can it be heard in the stream? And does it mean anything for what comes next?
Rules, questions and gates were fixed first in research/lin_round77/design.md; the days of the sales are in sells.csv, read from slides only.
What he says comes from research_lin_round77_hear.py: text of every stream, in pieces of 20 seconds, kept on this computer only. The study counts words and writes the counts to counts.csv."""
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
import json
import re
import sys

import numpy as np
import pandas as pd

import research_lin_round72 as r72
import research_lin_round74 as r74

OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round77"
SAID = Path(__file__).resolve().parents[1] / ".local" / "lin_said"
SELL = ("调节", "调结", "获利了结", "获利了解", "落袋", "出一半", "卖一半", "获利出", "出清", "减码", "降低持股", "停利", "卖掉", "出掉")
CARE = ("不要追", "不追高", "别追", "追高", "过热", "拉高出货", "居高思危", "乖离", "套牢", "停损", "保守", "观望", "小心")
NOTICE = re.compile("绩效|审慎|自负")                                               # the standing words of caution at the end
BACK, LEAST, MANY, AHEAD, MOVE, SEED, FAKES = 60, 20, 80, 10, 20, 77, 200
KINDS = ("basket", "index")


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig", float_format="%.8f")


def read(name, **q):
    return pd.read_csv(OUT / f"{name}.csv", dtype={"stock": str}, encoding="utf-8-sig", **q)


# ---------- what he said ----------

def count(text, words):
    """How often each word is said; a shorter word inside a longer one of the list is not counted twice."""
    out, longest = dict.fromkeys(words, 0), re.compile("|".join(sorted(words, key=len, reverse=True)))
    for w in longest.findall(text):
        out[w] += 1
    return out


def pieces(video):
    return [(t, s) for t, s in json.loads((SAID / f"{video}.json").read_text(encoding="utf8")) if not NOTICE.search(s)]


def counts():
    rows = []
    for r in pd.read_csv(OUT.parent / "lin_round49" / "streams.csv", encoding="utf-8-sig").sort_values(["day", "video"]).itertuples():
        text = "".join(s for _, s in pieces(r.video))
        a, b = count(text, SELL), count(text, CARE)
        rows.append(dict(video=r.video, day=r.day, characters=len(text), sell=sum(a.values()), care=sum(b.values()), **a, **b))
    return pd.DataFrame(rows)


def placed(rate):
    """Where every stream stands among the 60 before it, from 0 to 100; the first ones have no place."""
    rate, out = np.asarray(rate, float), np.full(len(rate), np.nan)
    for i in range(LEAST, len(rate)):
        past = rate[max(0, i - BACK):i]
        out[i] = 100 * ((past < rate[i]).sum() + (past == rate[i]).sum() / 2) / len(past)
    return out


# ---------- question 1: the evenings of the sales ----------

def sales():
    return pd.read_csv(OUT / "sells.csv", encoding="utf-8-sig", parse_dates=["day", "shown"], dtype={"stocks": str})


def evenings(day, s):
    """The first stream on or after every dated day of a sale."""
    days = [d for d, k in zip(s.day, s.kind) if k != "undated"]
    return np.searchsorted(day.to_numpy(), np.array(days, "datetime64[ns]"))


def slid(place, at):
    """Average place of the evenings, and how often the same pattern does as well when it slides along the calendar."""
    p = place[LEAST:]
    x = (at - LEAST) % len(p)
    all_ = np.array([p[(x + k) % len(p)].mean() for k in range(len(p))])
    return all_[0], (all_ >= all_[0] - 1e-9).mean()


def heard(place, at):
    at = at[at >= LEAST]                                                           # with fewer than 20 streams before it an evening has no place
    mean, p = slid(place, at)
    many = 100 * (place[at] >= MANY).mean()
    return [dict(gate="那晚講得比較多", value=mean, other=100 * p, passed=mean > 50 and p < .05), dict(gate="夠明顯", value=many, other=np.nan, passed=many >= 50)]


# ---------- question 2: what follows ----------

def followed(m, o, c, ahead):
    """For every stream: his titled stocks against all candidates, and TAIEX, from the next opening to the close of the last day, in percent."""
    shows, rows = {s.video: s for s in m.shows}, []
    for r in c.itertuples():
        t = m.days.searchsorted(r.day, side="right") - 1
        row = dict(basket=np.nan, index=np.nan, stocks=0)
        if t + ahead < len(m.days):
            pool = m.f.ready[t] & m.buyable[t + 1]
            j = m.ids.get_indexer(shows[r.video].stocks) if r.video in shows else np.array([], int)
            j = np.array([k for k in j if k >= 0 and pool[k]], int)
            gain = m.last[t + ahead] / m.o[t + 1] - 1
            row |= dict(index=100 * (o.close[m.days[t + ahead]] / o.open[m.days[t + 1]] - 1), stocks=len(j))
            if len(j):
                row["basket"] = 100 * (gain[j].mean() - gain[pool].mean())
        rows.append(row)
    return pd.DataFrame(rows)


def gap(flag, x):
    ok = np.isfinite(x)
    return x[flag & ok].mean() - x[~flag & ok].mean()


def weaker(flag, x):
    """Difference after the evenings with many hints; how often it is as low when the flags slide along; and the two halves."""
    now, n = gap(flag, x), len(flag)
    all_ = np.array([gap(np.roll(flag, k), x) for k in range(MOVE, n - MOVE + 1)])
    half = [gap(flag[a:b], x[a:b]) for a, b in ((0, n // 2), (n // 2, n))]
    return now, (1 + (all_ <= now + 1e-9).sum()) / (1 + len(all_)), half


def judged(place, f):
    rows, use = [], np.isfinite(place)
    for kind in KINDS:
        now, p, half = weaker(place[use] >= MANY, f[kind].to_numpy()[use])
        rows += [dict(kind=kind, gate="比較弱", value=now, other=100 * p, passed=now < 0 and p < .025), dict(kind=kind, gate="前後都一樣", value=half[0], other=half[1], passed=max(half) < 0)]
    return rows


# ---------- only for explanation ----------

def ways(c, m, o):
    """Other horizons and the words of caution."""
    rows = []
    rates = dict(sell=c.sell / c.characters, care=c.care / c.characters, both=(c.sell + c.care) / c.characters)
    for ahead in (5, 10, 20):
        f = followed(m, o, c, ahead)
        for words, rate in rates.items():
            place = placed(rate)
            use = np.isfinite(place)
            for kind in KINDS:
                now, p, half = weaker(place[use] >= MANY, f[kind].to_numpy()[use])
                rows.append(dict(words=words, ahead=ahead, kind=kind, gap=now, chance=100 * p, first=half[0], second=half[1]))
    return pd.DataFrame(rows)


def by_sale(c, place, care, at, s):
    rows, dated = [], s[s.kind != "undated"].reset_index(drop=True)
    for r, i in zip(dated.itertuples(), at):
        rows.append(dict(day=r.day, what=r.what, stream=c.day[i], video=c.video[i], sell=c.sell[i], rate=1000 * c.sell[i] / c.characters[i], place=place[i], care_place=care[i], before=place[i - 1], after=place[i + 1] if i + 1 < len(place) else np.nan, shown=r.shown))
    return pd.DataFrame(rows)


def states(m, s):
    """The single stocks he sold: how they stood on the day of the sale, and what became of them."""
    rows, at = [], lambda a, t, j: a[t, j] if t < len(m.days) else np.nan
    for r in s[s.stocks.notna() & (s.kind != "undated")].itertuples():
        for code in r.stocks.split():
            t, j = m.days.get_loc(r.day), m.ids.get_loc(code)
            rows.append(dict(day=r.day, stock=code, name=m.name.iloc[j], r5=100 * (m.last[t - 1, j] / m.last[t - 6, j] - 1), r20=100 * (m.last[t - 1, j] / m.last[t - 21, j] - 1), high20=100 * (m.last[t - 1, j] / np.nanmax(m.last[t - 20:t, j]) - 1), opened=100 * (m.o[t, j] / m.last[t - 1, j] - 1),
                             **{f"d{n}": 100 * (at(m.last, t + n, j) / m.o[t, j] - 1) for n in (0, 5, 10, 20)}))
    return pd.DataFrame(rows)


def words_used(c, at):
    """Each word per 1,000 characters on the evenings of the sales and on all others."""
    on = np.zeros(len(c), bool)
    on[at] = True
    rate = lambda w, k: 1000 * c.loc[k, w].sum() / c.characters[k].sum()
    return pd.DataFrame([dict(word=w, group="賣" if w in SELL else "小心", times=int(c[w].sum()), sale=rate(w, on), other=rate(w, ~on)) for w in (*SELL, *CARE)])


# ---------- is the program right? ----------

def fakes(c, f, at):
    """Meaningless scores: how often do they pass?"""
    rng, rows = np.random.default_rng([SEED, 1]), []
    for k in range(FAKES):
        place = placed(rng.permutation((c.sell / c.characters).to_numpy()))
        a, b = heard(place, at), judged(place, f)
        rows.append(dict(k=k, heard=all(r["passed"] for r in a), more=a[0]["passed"], basket=b[0]["passed"] and b[1]["passed"], index=b[2]["passed"] and b[3]["passed"]))
    return pd.DataFrame(rows)


def samples(number=20):
    """Pieces with words about selling, drawn at random, to be read by eye. Stays on this computer."""
    rng, rows = np.random.default_rng([SEED, 2]), []
    for r in read("counts").itertuples():
        rows += [dict(day=r.day, video=r.video, second=t, text=s) for t, s in pieces(r.video) if any(w in s for w in SELL)]
    return [rows[k] for k in sorted(rng.choice(len(rows), number, replace=False))]


CAPTIONS = SAID.parent / "lin_caps"


def numbers(lines):
    """(minute, number) of every number of three digits or more: the one thing that is the same in his words and in the English captions."""
    return {(int(t // 60), n) for t, s in lines for n in re.findall(r"\d{3,}", re.sub(r"(?<=\d),(?=\d{3})", "", s)) if n not in ("2025", "2026")}


def captioned():
    """Streams that also have captions of YouTube: do the numbers of the text fit the captions of the same stream better than those of any other?"""
    theirs, rows = {}, []
    for f in sorted(CAPTIONS.glob("*.en-orig.json3")):
        x = [(e["tStartMs"] / 1000, "".join(g["utf8"] for g in e["segs"])) for e in json.loads(f.read_text(encoding="utf8"))["events"] if e.get("segs")]
        theirs[f.name.split(".")[0]] = numbers(x)
    near = lambda a, b: sum(any((m + k, n) in b for k in (-1, 0, 1)) for m, n in a) / max(len(a), 1)
    for r in read("counts").itertuples():
        if r.video in theirs:
            own = numbers(json.loads((SAID / f"{r.video}.json").read_text(encoding="utf8")))
            fit = {v: 100 * near(own, n) for v, n in theirs.items()}
            rows.append(dict(video=r.video, day=r.day, numbers=len(own), fit=fit.pop(r.video), next_best=max(fit.values())))
    return pd.DataFrame(rows)


# ---------- everything ----------

@lru_cache(maxsize=1)
def world():
    return r74.market(), r72.market()


def run():
    if all((SAID / f"{v}.json").exists() for v in pd.read_csv(OUT.parent / "lin_round49" / "streams.csv", encoding="utf-8-sig").video):
        save(counts(), "counts")
    c, s, (m, o) = read("counts", parse_dates=["day"]), sales(), world()
    place, care = placed(c.sell / c.characters), placed(c.care / c.characters)
    at, f = evenings(c.day, s), followed(m, o, c, AHEAD)
    save(c[["video", "day"]].assign(place=place, care_place=care, many=place >= MANY, **f), "evenings")
    save(pd.DataFrame(heard(place, at)), "heard")
    save(pd.DataFrame(judged(place, f)), "judged")
    save(by_sale(c, place, care, at, s), "by_sale")
    save(ways(c, m, o), "ways")
    save(states(m, s), "states")
    save(words_used(c, at), "words")
    save(fakes(c, f, at), "fakes")
    save(captioned(), "captioned")
    for n in ("heard", "judged", "by_sale", "ways", "states", "words", "captioned"):
        print(n, read(n).round(2).to_string(), sep="\n", flush=True)
    print(read("fakes").drop(columns="k").mean())


if __name__ == "__main__":
    if sys.argv[1:] == ["samples"]:
        for r in samples():
            print(r["day"], r["video"], r["second"], r["text"])
    else:
        run()
