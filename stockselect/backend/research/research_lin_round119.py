"""Compare 1-evening vs 5-evening union coverage and observation stock-evenings."""
import numpy as np
import research_lin_next as nxt
from research_lin_quota import inputs, GROUPS


def rolling_union(mask, times, window=5):
    """Union over `window` consecutive signal evenings in `times`."""
    assert np.all(np.diff(times) == 1)
    out = np.zeros_like(mask, dtype=bool)
    for t in times[window - 1 :]:
        out[t] = mask[t - window + 1 : t + 1].any(axis=0)
    return out


def matched_length_top(rank, target_counts, valid_times):
    """Take top-K from `rank[t]` matching `target_counts[t]` on each valid evening."""
    out = np.zeros(rank.shape, dtype=bool)
    for t in valid_times:
        k = int(target_counts[t])
        out[t] = rank[t] <= k
        assert int(out[t].sum()) == k
    return out


def load_mask_from_daily(m, round_no):
    mask = np.zeros_like(m.pool, dtype=bool)
    rows = nxt.read(nxt.OUT / f"lin_round{round_no}/daily.csv")
    assert len(rows) == len(m.times)
    for row in rows:
        t = m.dates.index(row["evening"])
        codes = row["stocks"].split()
        assert len(codes) == 20 and len(set(codes)) == 20
        ix = [m.idx[c] for c in codes]
        assert np.all(m.pool[t, ix])
        mask[t, ix] = True
    return mask


def main():
    m = inputs()
    assert np.all(np.diff(m.times) == 1)
    valid_times = m.times[4:]
    valid_set = set(int(t) for t in valid_times)
    orders = [x for x in m.orders if x["t"] in valid_set]
    excluded = [x for x in m.orders if x["t"] not in valid_set]
    assert len(valid_times) == 294 and len(orders) == 101 and len(excluded) == 1

    r112 = load_mask_from_daily(m, 112)
    fixed5 = rolling_union(m.fixed, m.times, 5)
    orig5 = rolling_union(m.base, m.times, 5)
    r112_5 = rolling_union(r112, m.times, 5)
    fixed5_counts = fixed5.sum(axis=1)
    orig_same_len = matched_length_top(m.rank, fixed5_counts, valid_times)

    methods = [
        ("fixed1", "固定 12＋4＋4（前一晚）", m.fixed, m.fixed),
        ("fixed5", "固定 12＋4＋4（前五晚聯集）", fixed5, m.fixed),
        ("orig1", "研究原榜（前一晚）", m.base, m.base),
        ("orig5", "研究原榜（前五晚聯集）", orig5, m.base),
        ("r112_1", "第 112 輪（前一晚）", r112, r112),
        ("r112_5", "第 112 輪（前五晚聯集）", r112_5, r112),
        ("orig_matched", "原榜同長度（前一晚）", orig_same_len, m.base),
    ]

    fixed1_hits = sum(int(m.fixed[x["t"], x["j"]]) for x in orders)
    summary = []
    for key, label, mask, base_mask in methods:
        lengths = mask[valid_times].sum(axis=1)
        stock_evenings = int(lengths.sum())
        hits = sum(int(mask[x["t"], x["j"]]) for x in orders)
        base_hits = sum(int(base_mask[x["t"], x["j"]]) for x in orders)
        by_group = [sum(int(mask[x["t"], x["j"]]) for x in orders if m.kind[x["t"], x["j"]] == g) for g in range(3)]
        summary.append(dict(
            key=key,
            method=label,
            evenings=len(valid_times),
            mean_stocks=round(stock_evenings / len(valid_times), 2),
            min_stocks=int(lengths.min()),
            max_stocks=int(lengths.max()),
            distinct_all=int(mask[valid_times].any(axis=0).sum()),
            stock_evenings=stock_evenings,
            n=len(orders),
            hits=hits,
            extra=hits - base_hits,
            vs_fixed1=hits - fixed1_hits,
            per10000=round(10000.0 * hits / stock_evenings, 2),
            recent=by_group[0],
            older=by_group[1],
            fresh=by_group[2],
        ))

    daily = []
    for t in valid_times:
        daily.append(dict(
            evening=m.dates[t],
            day=m.dates[t + 1],
            fixed5_stocks=int(fixed5[t].sum()),
            orig5_stocks=int(orig5[t].sum()),
            r112_5_stocks=int(r112_5[t].sum()),
            orig_matched_stocks=int(orig_same_len[t].sum()),
        ))

    events = []
    for x in orders:
        t, j = x["t"], x["j"]
        events.append(dict(
            **x,
            group=GROUPS[m.kind[t, j]],
            fixed1=int(m.fixed[t, j]),
            fixed5=int(fixed5[t, j]),
            orig1=int(m.base[t, j]),
            orig5=int(orig5[t, j]),
            r112_1=int(r112[t, j]),
            r112_5=int(r112_5[t, j]),
            orig_matched=int(orig_same_len[t, j]),
        ))

    nxt.save(119, "summary", summary)
    nxt.save(119, "daily", daily)
    nxt.save(119, "events", events)

    by_key = {s["key"]: s for s in summary}
    f1, f5, o5, m112_5, om = (by_key[k] for k in ("fixed1", "fixed5", "orig5", "r112_5", "orig_matched"))
    tab = nxt.table(
        ["觀察方式", "每晚平均檔數", "全期不重複檔", "總觀察檔次", "命中／101", "較該法單晚多中", "每萬觀察檔次", "近期", "較早", "未標"],
        [[s["method"], f"{s['mean_stocks']:.2f}", s["distinct_all"], s["stock_evenings"],
          s["hits"], f"{s['extra']:+d}", f"{s['per10000']:.2f}",
          s["recent"], s["older"], s["fresh"]] for s in summary],
    )
    ex = excluded[0]
    nxt.publish(119, "把觀察名單拉長成近五晚聯集，多抓幾筆、要多看多少股票？", f"""**固定 12＋4＋4 拉長為五晚聯集後，命中從 {f1['hits']}／101 筆升至 {f5['hits']}／101 筆（多 {f5['extra']} 筆），但每晚平均需看 {f5['mean_stocks']:.2f} 檔（最少 {f5['min_stocks']}、最多 {f5['max_stocks']} 檔），每萬觀察檔次命中由 {f1['per10000']:.2f} 降至 {f5['per10000']:.2f}。** 若直接用前一晚原榜取完全相同的每晚檔數，命中為 {om['hits']}／101 筆（每萬檔次 {om['per10000']:.2f}）。

{tab}

## 比較口徑與觀察成本

僅納入訊號日前已有完整五個評分晚上的買進日，共 {len(valid_times)} 個訊號晚、{len(orders)} 筆公開買進（排除 {ex['day']} {ex['stock']} {ex['name']} 1 筆，因其訊號晚僅累積 2 晚榜單）。

- **觀察成本按訊號晚計一次。** 無論隔日有沒有公開買進，只要當晚採用該觀察名單，去重後的在榜股票數就計入當晚觀察檔次（一晚列一檔算 1 檔次）。同一晚隔日若有多筆買進，觀察檔次不重複累加。
- **控制名單長度比較。** 「原榜同長度（前一晚）」在每個訊號晚直接取研究原排名當晚前 K 檔（K 等於同晚固定 12＋4＋4 五晚聯集的不重複檔數），兩者總觀察檔次同為 {f5['stock_evenings']:,} 檔次，用來區分多抓到買進是因為「跨五晚留存」還是單純「名單變長」。
- **第 112 輪五晚聯集**命中 {m112_5['hits']}／101 筆（平均每晚 {m112_5['mean_stocks']:.2f} 檔，每萬檔次 {m112_5['per10000']:.2f}），研究原榜五晚聯集命中 {o5['hits']}／101 筆（平均每晚 {o5['mean_stocks']:.2f} 檔，每萬檔次 {o5['per10000']:.2f}）。

本輪衡量把觀察範圍放大後的涵蓋率與每席密度，不參與每日 20 席的單晚方法選拔，也不代表實際買進這麼多檔的報酬。""")


if __name__ == "__main__":
    main()
