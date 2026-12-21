"""第十六輪，位置、量能與日 K 棒。見 research/lin_round16/design.md。"""
import numpy as np
import pandas as pd

from research_lin_round15 import ROOT, CACHE, PERIODS, ALL, daily, t_stats

OUT = ROOT / "research" / "lin_round16"
COST = .008
NAMES = dict(A="盤整帶量突破", B="高檔爆量長紅", C="支撐縮量下影",
             D="突破縮量回測", E="逆勢帶量收紅", F="量縮兩黑轉強")
STAGES = dict(P="帶量突破", D=NAMES["D"], R="再度帶量突破")
BASIC = dict(L="全部長紅", W="全部長下影", U="全部強紅", S1="上輪光頭長紅")
LABELS = {**BASIC, **NAMES, **STAGES}
for key, title in NAMES.items():
    LABELS[key+"0"] = title+"（不限量）"
    LABELS[key+"-"] = title+"（未達量能條件）"


def features(b, market):
    o, h, l, c, vol = (b[k] for k in ("o", "h", "l", "c", "vol"))
    p = c.shift()
    liquid = b.amt.rolling(20).mean() >= 20e6
    ratio = vol / vol.shift().rolling(20).mean()
    hi, lo = h.shift().rolling(60).max(), l.shift().rolling(60).min()
    ma = p.rolling(20).mean()
    span = h - l
    eps = 1e-10
    body = c - o
    up, down = h - np.maximum(o, c), np.minimum(o, c) - l
    red = (body > 0) & (body + eps >= .04*p)
    long = red & (up <= .2*span + eps)
    strong = (body > 0) & (c > p) & (up <= .3*span + eps)
    wick = ((span + eps >= .03*p) & (down + eps >= 2*body.abs()) &
            (down + eps >= .5*span) & (up <= .2*span + eps))
    prior_bear = ((body < 0) & (-body <= .02*p + eps)).shift(fill_value=False)
    fall = market.reindex(c.index).pct_change(fill_method=None) <= -.02 + eps
    rally = (p >= p.shift(20)*1.25 - eps) & (p >= lo + .75*(hi-lo) - eps)
    support = ((ma > ma.shift(5)) & (p > ma) & (l >= ma*.98 - eps) &
               (l <= ma*1.02 + eps) & (c >= ma))
    breakout = long & (c > hi)
    active = ratio >= 1.5
    bases = {
        "A": (breakout & (hi <= lo*1.25 + eps), active),
        "B": (long & rally, ratio >= 2),
        "C": (wick & support, ratio <= .8),
        "E": (strong.mul(fall, axis=0), active),
        "F": (long & prior_bear & prior_bear.shift(fill_value=False) & (p >= (hi+lo)/2)
              & (c > h.shift().rolling(2).max()), active & (ratio.shift() <= .8) & (ratio.shift(2) <= .8)),
    }
    masks = {"L": long & liquid, "W": wick & liquid, "U": strong & liquid,
             "S1": red & (up <= .1*span + eps) & liquid}
    for k, (base, condition) in bases.items():
        valid = liquid & ratio.notna()
        if k == "F":
            valid = valid & ratio.shift().notna() & ratio.shift(2).notna()
        masks[k+"0"] = base & valid
        masks[k] = masks[k+"0"] & condition
        masks[k+"-"] = masks[k+"0"] & ~condition
    return masks, liquid, breakout & active & liquid, hi, ratio


REASONS = dict(untouched="十日內未回到支撐區", failed="回測前或當日失守", volume="守住但量未縮",
               filled="守住且縮量", missing="缺報價", illiquid="回測日流動性不足")


def paths(b, start, line, ratio, liquid):
    """Scan chronologically, using only the first touch and the first later close through the high."""
    o, h, l, c = (b[k].to_numpy() for k in "ohlc")
    level, v, ok = (x.to_numpy() for x in (line, ratio, liquid))
    valid = np.isfinite(o + h + l + c + v)
    cooldown = np.full(o.shape[1], -1)
    flags = {k: np.zeros(o.shape, bool) for k in ("P", "D", "D-", "R")}
    rows = []
    for i, j in zip(*np.nonzero(start.to_numpy())):
        if i <= cooldown[j]:
            continue
        cooldown[j] = i + 20
        flags["P"][i, j] = True
        floor, top = level[i, j], h[i, j]
        d = r = touch = None
        reason = "untouched"
        for t in range(i+1, min(i+16, len(o))):
            if d is None and t > i+10:
                break
            if not valid[t, j] or l[t, j] < .98*floor - 1e-10 or c[t, j] < floor:
                if d is None:
                    reason = "missing" if not valid[t, j] else "failed"
                break
            if d is None:
                if l[t, j] > 1.02*floor + 1e-10:
                    continue
                if not ok[t, j]:
                    reason = "illiquid"
                    break
                touch = t
                if v[t, j] > .8:
                    reason = "volume"
                    flags["D-"][t, j] = True
                    break
                flags["D"][t, j] = True
                reason = "filled"
                d = t
            elif c[t, j] > top:
                if ok[t, j] and c[t, j] > o[t, j] and v[t, j] >= 1.2:
                    flags["R"][t, j] = True
                    r = t
                break
        rows.append((j, i, d, r, touch, reason))
    flags["D0"] = flags["D"] | flags["D-"]
    return {k: pd.DataFrame(a, index=b.index, columns=b.o.columns) for k, a in flags.items()}, rows


def same_start(o, rows):
    """Keep cash when no trigger. Do not condition P returns on a later D or R signal."""
    x = o.to_numpy()
    plans = []
    for j, i, d, r, touch, reason in rows:
        if i + 21 >= len(x):
            continue
        entry = [x[t+1, j] if t is not None else 1. for t in (i, d, r)]
        end = x[i+21, j]
        if not np.isfinite([end, *entry]).all() or min(end, *entry) <= 0:
            continue
        rec = dict(day=o.index[i], stock=o.columns[j], exit_day=o.index[i+21])
        for k, t, price in zip(STAGES, (i, d, r), entry):
            filled = t is not None
            rec[k+"_signal"] = o.index[t] if filled else pd.NaT
            rec[k+"_fill"] = int(filled)
            rec[k+"_raw"] = end/price-1 if filled else 0.
            rec[k+"_net"] = rec[k+"_raw"] - COST*filled
        rec["reason"] = reason
        rec["touch"] = o.index[touch] if touch is not None else pd.NaT
        rec["unfiltered_net"] = end/x[touch+1, j]-1-COST if touch is not None else 0.
        plans.append(rec)
    return pd.DataFrame(plans)


def contrast(data):
    """Difference on days with both groups. Base market cancels."""
    five = data[data.hold == 5]
    pieces = []
    for k in NAMES:
        a, b = [five[five.code == code][["day", "raw", "n"]] for code in (k, k+"-")]
        df = a.merge(b, on="day", suffixes=("_hit", "_miss"), validate="one_to_one")
        pieces.append(df.assign(code=k, delta=df.raw_hit-df.raw_miss))
    return pd.concat(pieces, ignore_index=True)


def stats(df, key, calendar, hold):
    a = df.sort_values("day")
    clock = calendar.get_indexer(a.day)
    assert (clock >= 0).all() and a.day.is_unique
    return t_stats(a[key].to_numpy(), clock, hold)[1]


def summaries(events, plans, calendar):
    result, diffs, strategies = [], [], []
    for period in [*PERIODS, ALL]:
        data = events if period == ALL else events[events.period == period]
        paired = plans if period == ALL else plans[plans.period == period]
        groups = dict(list(data.groupby(["code", "hold"])))
        for k, name in LABELS.items():
            for hold in (1, 5, 20):
                g = groups.get((k, hold), data.iloc[:0])
                result.append(dict(period=period, code=k, name=name, hold=hold,
                                   signals=g.n.sum(), days=len(g), raw=g.raw.mean(), excess=g.excess.mean(),
                                   gap=g.gap.mean(), nw=stats(g, "excess", calendar, hold),
                                   ahead=(g.excess > 0).mean()))
        diff = contrast(data)
        for k in NAMES:
            g = diff[diff.code == k]
            diffs.append(dict(period=period, code=k, days=len(g), hit=g.raw_hit.mean(),
                              miss=g.raw_miss.mean(), excess=g.delta.mean(), nw=stats(g, "delta", calendar, 5)))
        for k in STAGES:
            filled = paired[k+"_fill"].astype(bool)
            pnl = paired[k+"_net"] - paired.P_net
            g = paired.assign(delta=pnl, timing=pnl.where(filled, 0), skipped=pnl.where(~filled, 0))
            means = g.groupby("day").mean(numeric_only=True).reset_index()
            strategies.append(dict(period=period, code=k, starts=len(g), days=len(means),
                                   trades=filled.sum(), raw=means[k+"_raw"].mean(), net=means[k+"_net"].mean(),
                                   timing=means.timing.mean(), skipped=means.skipped.mean(),
                                   excess=means.delta.mean(), nw=stats(means, "delta", calendar, 20)))
    return [pd.DataFrame(rows) for rows in (result, diffs, strategies)]


def judge(summary, diffs, plans):
    rows = []
    five = summary[summary.hold == 5]
    for kind, df, keys in [("signal", five, "ABCDEF"), ("volume", diffs, "ABCDEF"),
                           ("wait", plans, "DR")]:
        for k in keys:
            s = df[df.code == k].set_index("period")
            direction = -1 if k == "B" else 1
            x = s.loc[list(PERIODS)]
            enough = x.days.min() >= 30
            same = (direction*x.excess > 0).all()
            significant = direction*s.loc[ALL, "nw"] >= 3
            rows.append(dict(kind=kind, code=k, adequate=enough, direction_ok=same,
                             passed=enough and same and significant))
    step = five[five.code.isin(STAGES)].pivot(index="period", columns="code", values="excess")
    enough = five[(five.period != ALL) & five.code.isin(STAGES)].days.min() >= 30
    better = (step.loc[list(PERIODS), "R"] > step.loc[list(PERIODS), "P"]).all()
    rows.append(dict(kind="sequence", code="PDR", adequate=enough, direction_ok=better,
                     passed=enough and better and step.loc[ALL,"P"] < step.loc[ALL,"D"] < step.loc[ALL,"R"]))
    return pd.DataFrame(rows)


def diagnose(ledger):
    rows = []
    for period in [*PERIODS, ALL]:
        g = ledger if period == ALL else ledger[ledger.period == period]
        counts = g.groupby("day").day.transform("size")
        weights = 1 / (counts * g.day.nunique())
        for reason, name in REASONS.items():
            match = g.reason == reason
            if not match.any():
                continue
            w = weights[match]
            part = g[match]
            rows.append(dict(period=period, reason=reason, name=name, starts=len(part),
                             direct=(w*part.P_net).sum(), delta=(w*(part.D_net-part.P_net)).sum(),
                             unfiltered=(w*part.unfiltered_net).sum(min_count=len(part)),
                             missing=part.unfiltered_net.isna().sum()))
    return pd.DataFrame(rows)


def verify_reference(summary):
    ref = pd.read_csv(OUT.parent/"lin_round15"/"stocks_summary.csv")
    cols = ["period", "hold", "signals", "days", "raw", "excess", "gap", "nw"]
    expected = ref[(ref.code=="S1") & (ref.hold>0)][cols].reset_index(drop=True)
    got = summary[summary.code=="S1"][cols].reset_index(drop=True)
    pd.testing.assert_frame_equal(got, expected, check_exact=False, atol=1e-9, rtol=0)


def run():
    market = pd.read_csv(OUT/"twse.csv", parse_dates=["date"]).set_index("date").price
    events, ledgers = [], []
    for source in ("old", "new"):
        bars = pd.read_pickle(CACHE/(source+".pkl"))
        assert market.reindex(bars.index).notna().all()
        masks, liquid, start, line, ratio = features(bars, market)
        for period, (src, first, stop) in PERIODS.items():
            if src != source:
                continue
            ix = (bars.index.year >= first) & (bars.index.year < stop)
            b = bars[ix]
            stages, rows = paths(b, start[ix], line[ix], ratio[ix], liquid[ix])
            models = {k: v[ix] for k, v in masks.items()}
            models.update(stages)
            data = daily(b.o, b.c, liquid[ix], models)
            events.append(data[data.hold > 0].assign(period=period))
            ledgers.append(same_start(b.o, rows).assign(period=period))
        del masks, bars, b, models
    ledger = pd.concat(ledgers, ignore_index=True)
    summary, diffs, plans = summaries(pd.concat(events, ignore_index=True), ledger, market.index)
    verify_reference(summary)
    verdict = judge(summary, diffs, plans)
    for name, frame in [("summary", summary), ("volume", diffs), ("plans", plans),
                        ("ledger", ledger), ("diagnosis", diagnose(ledger)), ("verdict", verdict)]:
        frame.to_csv(OUT/(name+".csv"), index=False, encoding="utf-8-sig", float_format="%.9f")
    print(verdict.to_string(index=False))


if __name__ == "__main__":
    run()

