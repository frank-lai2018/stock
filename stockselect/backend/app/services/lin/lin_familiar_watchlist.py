"""Familiar-stock pocket watchlist (強哥熟股口袋觀察名單) from Round 74 & Dual-Track B study.

Point-in-time scan on `as_of`:
- Complement of `lin_new_watchlist`: examines stocks ALREADY named in broadcast titles or disclosed buy/add slips up to `as_of`.
- Two research views:
  1. `pocket` (近 20 場常標口袋股): stocks named in the most recent 20 broadcasts up to `as_of`, ordered by title count then 5-condition strength.
     (Round 74: top-20 pocket alone captures 84% [38/45] of repeat purchases on recently named stocks.)
  2. `turning` (曾點名熟股轉強): all previously titled or slip-disclosed stocks turning strong across 5 daily strength conditions + 20d momentum.
- Strictly point-in-time (`<= as_of`); does not alter E1, E2, or Q rankings.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_growth as g
import research_lin_neck_data as nd
from ...repositories import lin as repository
from . import lin_new_watchlist as nw

DEFAULT_LIMIT = 30
RECENT_STREAMS = 20

CONDITION_NAMES = ("突破60日高", "站上50日線", "營收成長", "外資連買3日", "營收創24月高")

METHODS = (
    dict(
        id="pocket",
        name="近 20 場常標口袋股",
        backtest="第 74 輪研究：強哥近七成買進來自熟股；只列近 20 場最常標的 20 檔口袋股，可涵蓋近期熟股再買進的 84%（38/45 筆）",
    ),
    dict(
        id="turning",
        name="曾點名熟股轉強",
        backtest="雙軌 B 軌研究：納入更早以前標過或秀過扣訊單的老面孔，依五項轉強條件（60 日突破、50 日線、營收成長、外資連買、營收創高）與動能排序",
    ),
)

RULES = [
    "熟股定義：截至訊號日當晚，曾出現在強哥直播標題或已公開買進／加碼扣訊單的普通股（與「獨立新股觀察名單」完全互斥互補）",
    "流動性門檻：當日有成交、近 60 個交易日至少交易 55 日、20 日均成交額至少 2,000 萬元",
    "五項轉強條件：收盤突破前 60 日最高價、站上 50 日均線、最新月營收年增 > 0% 且近三月年增 ≥ 20%、外資連買 3 日、月營收創 24 個月新高",
    "風險提醒：第 74 輪證實「像強哥會買的股票 ≠ 保證獲利」（弱市照買平均虧損更深），本名單僅供觀察熟股熱度與轉強狀態，進出場仍以正式策略與季線防線為準",
]


@lru_cache(maxsize=2)
def _cached_sales_metrics(sales_path: str, stamp: tuple) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return (yoy_df, yoy3_df, high24_df) indexed by `revenue_month` (MS) × `stock_id`."""
    folder = Path(sales_path).parent
    sales = g.read_csv(folder, "sales", ["revenue_month", "available_date"])
    yoy, yoy3 = g.growth_table(sales)

    values = sales.pivot(index="revenue_month", columns="stock_id", values="revenue")
    values = values.reindex(pd.date_range(values.index.min(), values.index.max(), freq="MS"))
    avail = sales.pivot(index="revenue_month", columns="stock_id", values="available_date").reindex_like(values)
    cutoff = values.index + pd.DateOffset(months=1, days=14)
    clean = values.where((values > 0) & avail.le(cutoff, axis=0))
    prior23 = clean.shift(1).rolling(23, min_periods=23).max()
    high24 = (clean > prior23).where(prior23.notna() & clean.notna())
    return yoy, yoy3, high24


def _familiar_history(day: pd.Timestamp) -> tuple[dict[str, int], dict[str, str], set[str], set[str], int]:
    """Point-in-time (`<= day`) familiar-stock stats:
    (named20_counts, last_titled_iso, ever_titled_set, disclosed_slip_set, total_shows_upto_day).
    """
    h_stamp = nw._stamp([nw.TITLES_R38, nw.TITLES_R74, nw.SLIPS_R49, repository.PREDICTIONS,
                         nw.ROOT / "research" / "lin_streams.json", repository.STREAMS])
    x_stamp = nw._stamp([nd.STOCK_XLSX])
    shows, slips = nw._cached_history(h_stamp, x_stamp)

    upto = [(s_day, codes) for s_day, codes in shows if s_day <= day]
    recent = upto[-RECENT_STREAMS:]
    named20: dict[str, int] = {}
    for _, codes in recent:
        for sid in codes:
            named20[sid] = named20.get(sid, 0) + 1

    ever_titled: set[str] = set()
    last_titled: dict[str, str] = {}
    for s_day, codes in upto:
        iso = s_day.date().isoformat()
        for sid in codes:
            ever_titled.add(sid)
            last_titled[sid] = iso

    disclosed = {sid for shown_day, sid in slips if shown_day <= day}
    return named20, last_titled, ever_titled, disclosed, len(upto)


def scan_familiar_stocks(
    day: pd.Timestamp,
    folder: Path,
    fallback_b: pd.DataFrame | None = None,
    fallback_s: dict | None = None,
    limit: int = DEFAULT_LIMIT,
    *, history_at_close=None, eligible: set[str] | None = None,
) -> dict:
    """Compute point-in-time familiar-stock pocket & turning-strong watchlists up to `day`."""
    day = pd.Timestamp(day)
    folder = Path(folder)
    bars_file = folder / "bars.csv"
    sector_file = folder / "sector.csv"
    panel = None
    if bars_file.exists() and (fallback_b is None or fallback_b.c.shape[1] >= 50):
        m_stamp = nw._stamp([bars_file, sector_file])
        x_stamp = nw._stamp([nd.STOCK_XLSX])
        candidate = nw._load_full_market(str(bars_file), str(sector_file), m_stamp, x_stamp)
        if day in candidate["days"]:
            panel = candidate
    if panel is None:
        if fallback_b is None:
            raise FileNotFoundError("找不到行情快取 bars.csv")
        panel = nw._panel_from_fallback(fallback_b, fallback_s or {})

    t = int(panel["days"].get_loc(day))
    ids = panel["ids"]
    names = panel["names"]
    sectors = panel["sectors"]

    named20_map, last_titled_map, ever_titled, disclosed, show_count = history_at_close or _familiar_history(day)
    seen_mask = np.array([(sid in ever_titled) or (sid in disclosed) for sid in ids], dtype=bool)
    named20 = np.array([named20_map.get(sid, 0) for sid in ids], dtype=np.int32)

    if t < 60 or len(ids) == 0:
        return dict(
            as_of=day.date().isoformat(),
            shows_count=show_count,
            seen_ready_count=0,
            pocket_ready_count=0,
            default_method=METHODS[0]["id"],
            limit=limit,
            methods=[dict(m, rows=[]) for m in METHODS],
            rules=RULES,
        )

    c_sub = panel["c"][: t + 1]
    h_sub = panel["h"][: t + 1]
    amt_sub = panel["amt"][: t + 1]

    last = nw._ffill_2d(c_sub)
    c_t = c_sub[t]
    last_t = last[t]
    bars60 = np.isfinite(c_sub[t - 59 : t + 1]).sum(axis=0)
    amt20 = np.nan_to_num(amt_sub[t - 19 : t + 1], nan=0.0).mean(axis=0)

    with np.errstate(divide="ignore", invalid="ignore"):
        rets60 = last[t - 59 : t + 1] / last[t - 60 : t] - 1.0
        r1 = rets60[-1]
        vol60 = np.where(np.isfinite(rets60).all(axis=0), np.std(rets60, axis=0, ddof=1), np.nan)
        r20 = last_t / last[t - 20] - 1.0
        r5 = last_t / last[t - 5] - 1.0
        ma20 = last[t - 19 : t + 1].mean(axis=0)
        bias20 = np.where(ma20 > 0, last_t / ma20 - 1.0, np.nan)
        ma50 = last[t - 49 : t + 1].mean(axis=0)

        prev_h = h_sub[t - 60 : t]
        valid_h = np.isfinite(prev_h).sum(axis=0) >= 55
        safe_prev_h = np.where(np.isfinite(prev_h), prev_h, -np.inf)
        max_h60 = np.where(valid_h, safe_prev_h.max(axis=0), np.nan)

    ready = (
        np.isfinite(c_t)
        & (bars60 >= nw.SEEN_BARS)
        & (amt20 >= nw.FLOOR)
        & np.isfinite(r1)
        & np.isfinite(r20)
        & np.isfinite(vol60)
        & np.isfinite(amt20)
    )

    # 5 daily strength conditions (point-in-time on `day`)
    flag_high60 = np.isfinite(max_h60) & (last_t > max_h60)
    flag_above50 = np.isfinite(ma50) & (last_t > ma50)

    yoy_arr = np.full(len(ids), np.nan, dtype=np.float64)
    yoy3_arr = np.full(len(ids), np.nan, dtype=np.float64)
    flag_rev_high = np.zeros(len(ids), dtype=bool)
    sales_file = folder / "sales.csv"
    if sales_file.exists():
        s_stamp = nw._stamp([sales_file])
        yoy_df, yoy3_df, h24_df = _cached_sales_metrics(str(sales_file), s_stamp)
        sm = g.sales_month(day)
        if sm in yoy_df.index:
            yoy_arr = yoy_df.loc[sm].reindex(ids).to_numpy(dtype=np.float64)
            yoy3_arr = yoy3_df.loc[sm].reindex(ids).to_numpy(dtype=np.float64)
        if sm in h24_df.index:
            h24_vals = h24_df.loc[sm].reindex(ids)
            flag_rev_high = (h24_vals == True).to_numpy(dtype=bool)  # noqa: E712
    elif fallback_b is not None and fallback_s:
        fb_map = {str(s): idx for idx, s in enumerate(fallback_b.c.columns)}
        y_src = fallback_s.get("y")
        y3_src = fallback_s.get("y3")
        for idx_i, sid in enumerate(ids):
            if sid in fb_map:
                col_i = fb_map[sid]
                if y_src is not None:
                    yoy_arr[idx_i] = float(y_src[-1, col_i])
                if y3_src is not None:
                    yoy3_arr[idx_i] = float(y3_src[-1, col_i])

    flag_growth = np.isfinite(yoy_arr) & np.isfinite(yoy3_arr) & (yoy_arr > 0) & (yoy3_arr >= 20.0)

    # Foreign 3-day consecutive net buy from `fallback_s["f_net"]` (already truncated to `<= day`)
    flag_foreign3 = np.zeros(len(ids), dtype=bool)
    foreign3_known = np.zeros(len(ids), dtype=bool)
    if fallback_b is not None and fallback_s and "f_net" in fallback_s and len(fallback_b) >= 3:
        f_net = fallback_s["f_net"]
        fb_cols = fallback_b.c.columns.astype(str)
        last3 = f_net[-3:]
        fin3 = np.isfinite(last3).all(axis=0)
        pos3 = fin3 & (last3 > 0).all(axis=0)
        f_lookup = dict(zip(fb_cols, zip(fin3, pos3)))
        for idx_i, sid in enumerate(ids):
            if sid in f_lookup:
                foreign3_known[idx_i], flag_foreign3[idx_i] = f_lookup[sid]

    flags_matrix = np.vstack([flag_high60, flag_above50, flag_growth, flag_foreign3, flag_rev_high])
    cond_count = flags_matrix.sum(axis=0).astype(np.int32)

    def _build_row(rank_no: int, j: int) -> dict:
        sid = str(ids[j])
        matched = [label for label, hit in zip(CONDITION_NAMES, flags_matrix[:, j]) if hit]
        return dict(
            rank=rank_no,
            stock=sid,
            name=str(names[j]),
            sector=str(sectors[j]),
            close=round(float(last_t[j]), 2),
            named20=int(named20[j]),
            ever_titled=sid in ever_titled,
            last_titled=last_titled_map.get(sid),
            has_slip=sid in disclosed,
            cond_count=int(cond_count[j]),
            cond_labels=matched,
            foreign3=bool(flag_foreign3[j]) if foreign3_known[j] else None,
            amt20_m=round(float(amt20[j]) / 1e6, 1),
            bias20_pct=round(float(bias20[j]) * 100.0, 1) if np.isfinite(bias20[j]) else None,
            r20_pct=round(float(r20[j]) * 100.0, 1) if np.isfinite(r20[j]) else None,
            r5_pct=round(float(r5[j]) * 100.0, 1) if np.isfinite(r5[j]) else None,
            yoy3=round(float(yoy3_arr[j]), 1) if np.isfinite(yoy3_arr[j]) else None,
        )

    pocket_ix = np.flatnonzero(ready & (named20 > 0))
    if eligible is not None:
        eligible.update(ids[pocket_ix].tolist())
    if len(pocket_ix):
        pocket_order = pocket_ix[
            np.lexsort((ids[pocket_ix], -amt20[pocket_ix], -cond_count[pocket_ix], -named20[pocket_ix]))
        ][:limit]
        pocket_rows = [_build_row(no, int(j)) for no, j in enumerate(pocket_order, start=1)]
    else:
        pocket_rows = []

    seen_ix = np.flatnonzero(ready & seen_mask)
    if len(seen_ix):
        safe_r20 = np.nan_to_num(r20[seen_ix], nan=-999.0)
        turning_order = seen_ix[
            np.lexsort((ids[seen_ix], -amt20[seen_ix], -named20[seen_ix], -safe_r20, -cond_count[seen_ix]))
        ][:limit]
        turning_rows = [_build_row(no, int(j)) for no, j in enumerate(turning_order, start=1)]
    else:
        turning_rows = []

    return dict(
        as_of=day.date().isoformat(),
        shows_count=show_count,
        seen_ready_count=int(len(seen_ix)),
        pocket_ready_count=int(len(pocket_ix)),
        default_method="pocket",
        limit=limit,
        methods=[
            dict(METHODS[0], rows=pocket_rows),
            dict(METHODS[1], rows=turning_rows),
        ],
        rules=RULES,
    )
