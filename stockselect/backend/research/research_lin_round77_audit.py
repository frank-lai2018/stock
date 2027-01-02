"""Independent check of round 77: words are counted again in the text of every stream, places, slides along the calendar and gates in plain loops, gains from the copied price tables.
Nothing is imported from the study; only the checking program of round 74, for the price tables and the streams.
Run:  python -X utf8 -W ignore research_lin_round77_audit.py"""
from pathlib import Path
import bisect
import json
import math
import statistics

import pandas as pd

import research_lin_round74_audit as a74

HERE = Path(__file__).resolve().parents[1]
OUT, SAID = HERE / "research" / "lin_round77", HERE / ".local" / "lin_said"
SELL = "调节 调结 获利了结 获利了解 落袋 出一半 卖一半 获利出 出清 减码 降低持股 停利 卖掉 出掉".split()


def times(text):
    """Words about selling, read from left to right; the longest one that fits is taken."""
    n, i = 0, 0
    while i < len(text):
        w = max((w for w in SELL if text.startswith(w, i)), key=len, default="")
        n += bool(w)
        i += len(w) or 1
    return n


def check():
    rows = []
    def same(what, program, own, close=1e-6):
        ok = program == own if isinstance(program, str) else abs(float(program) - float(own)) <= close or (math.isnan(float(program)) and math.isnan(float(own)))
        rows.append(dict(what=what, program=program, audit=own, same=bool(ok)))
    w = a74.raw()
    days, last, first = list(w["days"]), w["last"], w["adj_open"]
    c, e = a74.table(OUT / "counts.csv", parse_dates=["day"]), a74.table(OUT / "evenings.csv")
    streams = sorted(a74.table(HERE / "research" / "lin_round49" / "streams.csv", parse_dates=["day"]).itertuples(), key=lambda r: (r.day, r.video))
    same("直播場數", len(c), len(streams))
    rate = []
    for r, q in zip(streams, c.itertuples()):
        text = "".join(s for _, s in json.loads((SAID / f"{r.video}.json").read_text(encoding="utf8")) if not any(k in s for k in ("绩效", "审慎", "自负")))
        n = times(text)
        same(f"賣的話 {r.day.date()} {r.video}", f"{q.video} {q.sell} {q.characters}", f"{r.video} {n} {len(text)}")
        rate.append(n / len(text))
    place = [math.nan] * len(rate)
    for i in range(20, len(rate)):
        past = rate[max(0, i - 60):i]
        place[i] = 100 * (sum(x < rate[i] for x in past) + .5 * sum(x == rate[i] for x in past)) / len(past)
        same(f"名次 {streams[i].video}", e.place[i], place[i])
    # the evenings of the sales
    told, s = [r.day for r in streams], a74.table(OUT / "sells.csv", parse_dates=["day"])
    at = [bisect.bisect_left(told, d) for d, k in zip(s.day, s.kind) if k != "undated"]
    at = [i for i in at if not math.isnan(place[i])]
    use, h = place[20:], a74.table(OUT / "heard.csv").set_index("gate")
    means = [statistics.fmean(use[(i - 20 + k) % len(use)] for i in at) for k in range(len(use))]
    p = sum(x >= means[0] - 1e-9 for x in means) / len(means)
    many = 100 * sum(place[i] >= 80 for i in at) / len(at)
    same("賣出那晚平均名次", h.value["那晚講得比較多"], means[0])
    same("平移後的機會", h.other["那晚講得比較多"], 100 * p)
    same("暗示很多的有幾成", h.value["夠明顯"], many)
    for k, x in (("那晚講得比較多", means[0] > 50 and p < .05), ("夠明顯", many >= 50)):
        same(f"過不過：{k}", str(h.passed[k]), str(x))
    # what follows
    tw = pd.DataFrame(json.loads((HERE / ".local" / "lin_round71" / "taiex.json").read_text()))
    tw.index = pd.to_datetime(tw.date)
    gains = dict(basket=[], index=[])
    for r, (_, codes) in zip(streams, w["shows"]):
        t = a74.day_index(r.day)
        if t + 10 >= len(days):
            gains["basket"].append(math.nan)
            gains["index"].append(math.nan)
            continue
        locked = lambda j: w["high"][t + 1, j] - w["low"][t + 1, j] <= 1e-4 and w["adj_close"][t + 1, j] / last[t, j] - 1 >= .095
        pool = [j for j in range(len(w["ids"])) if a74.evening(t)[0][j] and math.isfinite(first[t + 1, j]) and not locked(j)]
        gain = {j: last[t + 10, j] / first[t + 1, j] - 1 for j in pool}
        his = [gain[w["at"][k]] for k in codes if k in w["at"] and w["at"][k] in gain]
        gains["basket"].append(100 * (statistics.fmean(his) - statistics.fmean(gain.values())) if his else math.nan)
        gains["index"].append(100 * (float(tw.close[days[t + 10]]) / float(tw.open[days[t + 1]]) - 1))
    j = a74.table(OUT / "judged.csv").set_index(["kind", "gate"])
    for kind, v in gains.items():
        for i in range(0, len(v), 7):
            same(f"之後 10 天 {kind} {streams[i].video}", e[kind][i], v[i])
        flag, x = [q >= 80 for q in place[20:]], v[20:]
        def gap(f, y):
            a, b = [q for q, k in zip(y, f) if k and math.isfinite(q)], [q for q, k in zip(y, f) if not k and math.isfinite(q)]
            return statistics.fmean(a) - statistics.fmean(b)
        n = len(flag)
        now, moved = gap(flag, x), [gap(flag[-k:] + flag[:-k], x) for k in range(20, n - 19)]
        p, half = (1 + sum(q <= now + 1e-9 for q in moved)) / (1 + len(moved)), (gap(flag[:n // 2], x[:n // 2]), gap(flag[n // 2:], x[n // 2:]))
        same(f"{kind} 差幾點", j.value[kind, "比較弱"], now)
        same(f"{kind} 平移後的機會", j.other[kind, "比較弱"], 100 * p)
        same(f"{kind} 前半", j.value[kind, "前後都一樣"], half[0])
        same(f"{kind} 後半", j.other[kind, "前後都一樣"], half[1])
        same(f"過不過：{kind} 比較弱", str(j.passed[kind, "比較弱"]), str(now < 0 and p < .025))
        same(f"過不過：{kind} 前後都一樣", str(j.passed[kind, "前後都一樣"]), str(max(half) < 0))
    f = a74.table(OUT / "fakes.csv")
    for k in ("heard", "basket", "index"):
        same(f"防呆：假的分數很少過關 {k}", 1, int(f[k].mean() <= .1))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    a = check()
    a.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    print(a[~a.same].to_string())
    print(int(a.same.sum()), "of", len(a), "the same")
