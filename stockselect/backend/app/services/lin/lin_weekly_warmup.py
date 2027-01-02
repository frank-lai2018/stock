"""Mid-week 12-week breakout warmup radar (本週四突破預熱觀察) for `/lin-screener`.

Why this exists:
- Official E2 (AI 硬體週線突破) and Q (研究基準：全電子股週線突破) only trigger on Thursday closes.
- On Mon/Tue/Wed/Fri, users still want to preview which electronics stocks ALREADY meet the hard revenue
  (`yoy > 0` and `yoy3 >= 20%`), liquidity (`amt20 >= 20M`), and 50MA (`close > MA50`) gates and are either:
    1) Temporarily above the 12-complete-week high (`gap12_pct > 0`, waiting for Thursday close confirmation), or
    2) Within 5% below the 12-complete-week high (`-5% <= gap12_pct <= 0%`).
- On Thursdays, official breakouts appear in the main E2/Q table, while this section lists stocks within 0~5%
  below the 12-week high (or above high without a red weekly candle) as near-breakout watchlist candidates.
- Strictly point-in-time (`b` and `s` are already truncated to `<= day` before calling).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_ai as ai
import research_lin_forward as fw
import research_lin_forward_q as fq
import research_lin_growth as g
import research_lin_round19 as r19
import research_lin_round21 as r21
import research_lin_round22 as r22

NEAR_FLOOR_PCT = -5.0
LIMIT = 40


def scan_weekly_warmup(
    b: pd.DataFrame,
    s: dict,
    twse: pd.Series,
    folder: Path,
) -> dict:
    """Compute point-in-time 12-week breakout warmup candidates on truncated `b` (`b.index[-1] == day`)."""
    day = b.c.index[-1]
    t = len(b) - 1
    is_thursday = bool(day.weekday() == 3)
    ids = b.c.columns.astype(str)

    # Sunday timestamp of `day`'s calendar week (matches `d + 3 days` on Thursdays in r20/g.signals)
    sun = day + pd.Timedelta(days=6 - day.weekday())
    ceiling = g.past_weeks_high(b.h, closed="skip")
    if sun not in ceiling.index or t < 59 or len(ids) == 0:
        return dict(
            as_of=day.date().isoformat(),
            is_thursday=is_thursday,
            above_count=0,
            near_count=0,
            rows=[],
        )

    top12 = ceiling.loc[sun].to_numpy(dtype=np.float64)
    week_start = day - pd.Timedelta(days=day.weekday())
    week_open = b.o.loc[week_start:day].bfill().iloc[0].to_numpy(dtype=np.float64)
    c_t = b.c.iloc[-1].to_numpy(dtype=np.float64)
    ma50 = b.c.rolling(50).mean().iloc[-1].to_numpy(dtype=np.float64)
    amt20 = b.amt.rolling(20).mean().iloc[-1].to_numpy(dtype=np.float64)
    yoy = np.asarray(s["y"][-1], dtype=np.float64)
    yoy3 = np.asarray(s["y3"][-1], dtype=np.float64)

    with np.errstate(divide="ignore", invalid="ignore"):
        gap12_pct = np.where(top12 > 0, (c_t / top12 - 1.0) * 100.0, np.nan)
        ext50_pct = np.where(ma50 > 0, (c_t / ma50 - 1.0) * 100.0, np.nan)

    week_red = np.isfinite(week_open) & (c_t > week_open)
    base_ok = (
        np.isfinite(c_t)
        & np.isfinite(top12)
        & (top12 > 0)
        & (amt20 >= 20_000_000.0)
        & np.isfinite(ma50)
        & (c_t > ma50)
        & np.isfinite(yoy)
        & np.isfinite(yoy3)
        & (yoy > 0.0)
        & (yoy3 >= 20.0)
    )

    if is_thursday:
        # On Thursday, official red-candle breakouts (`c_t > top12 & week_red`) are already in main E2/Q tables.
        pick_mask = base_ok & (
            ((gap12_pct >= NEAR_FLOOR_PCT) & (gap12_pct <= 0.0))
            | ((gap12_pct > 0.0) & (~week_red))
        )
    else:
        pick_mask = base_ok & (gap12_pct >= NEAR_FLOOR_PCT)

    cand_j = np.flatnonzero(pick_mask)
    if len(cand_j) == 0:
        return dict(
            as_of=day.date().isoformat(),
            is_thursday=is_thursday,
            above_count=0,
            near_count=0,
            rows=[],
        )

    # AI Hardware 9 themes membership (for E2 badge)
    ai9, seeds = set(), set()
    try:
        full_m, seed_m, _ = ai.load_l3_themes()
        ai9 = set().union(*(full_m[c] for c in ai.AI_HARDWARE_9))
        seeds = set().union(*(seed_m[c] for c in ai.AI_HARDWARE_9))
    except Exception:
        pass

    # Compute Q's 4 pre-breakout control shapes (strictly causal on `b` <= day)
    tw_aligned = twse.reindex(b.index).ffill().to_numpy(dtype=np.float64)
    vol_ratio_all = (b.vol / b.vol.shift(1).rolling(20).mean()).to_numpy(dtype=np.float64)
    o_np, l_np, c_np, v_np = (
        b.o.to_numpy(dtype=np.float64),
        b.l.to_numpy(dtype=np.float64),
        b.c.to_numpy(dtype=np.float64),
        b.vol.to_numpy(dtype=np.float64),
    )

    # Build attack bar dictionary directly without requiring `ca > oa` assertion when `week_red` is False
    week_period = b.index.to_period("W-SUN")
    seen_first = b.o.notna().groupby(week_period).cumsum()
    oa_all = b.o.where(seen_first == 1).groupby(week_period).ffill().iloc[-1].to_numpy(dtype=np.float64)
    ha_all = b.h.groupby(week_period).cummax().iloc[-1].to_numpy(dtype=np.float64)
    la_all = b.l.groupby(week_period).cummin().iloc[-1].to_numpy(dtype=np.float64)

    sub = pd.DataFrame(dict(i=np.repeat(t, len(cand_j)), j=cand_j, stock=ids[cand_j]))
    atk = dict(
        O=oa_all[cand_j],
        H=ha_all[cand_j],
        L=la_all[cand_j],
        C=c_t[cand_j],
        M=(oa_all[cand_j] + c_t[cand_j]) / 2.0,
    )
    marks = r19.pre_quality(o_np, l_np, c_np, v_np, vol_ratio_all, tw_aligned, sub, atk)
    q_scores = marks["q_score"]
    shapes_list = [
        "、".join(label for label, hit in zip(fq.SHAPES.values(), row_hits) if hit)
        for row_hits in zip(*(marks[k] for k in fq.SHAPES))
    ]

    # Compute Q's 3-tier priority (F3 + H24)
    f3_arr = np.full(len(cand_j), np.nan, dtype=np.float64)
    if "f_net" in s and t >= 3:
        # Match r22.streak on `i - [1, 2, 3]` or latest 3 sessions up to t
        f3_arr = r22.streak(s["f_net"][t - np.arange(0, 3)][:, cand_j].T)

    h24_arr = np.full(len(cand_j), np.nan, dtype=np.float64)
    sales_file = Path(folder) / "sales.csv"
    if sales_file.exists():
        try:
            sh = fq.sales_history(Path(folder))
            sm = g.sales_month(day)
            present = [sid in sh.columns for sid in ids[cand_j]]
            if sm in sh.index and any(present):
                idx_present = np.flatnonzero(present)
                flags = r21.sales_flags(sh, [sm] * len(idx_present), ids[cand_j[idx_present]])
                h24_arr[idx_present] = np.asarray(flags["H24"], dtype=np.float64)
        except Exception:
            pass

    names = dict(zip(ids, np.asarray(s.get("name", ids), dtype=str)))
    sectors = dict(zip(ids, np.asarray(s.get("sector", np.repeat("", len(ids))), dtype=str)))

    rows = []
    above_count = 0
    near_count = 0
    for idx_k, j in enumerate(cand_j):
        sid = str(ids[j])
        gap = float(gap12_pct[j])
        red = bool(week_red[j])
        if gap > 0.0 and red:
            stage, stage_label, stage_rank = "above", "週間暫過 12 週高（待週四收盤確認）", 0
            above_count += 1
        elif gap > 0.0:
            stage, stage_label, stage_rank = "above_black", "過 12 週高但本週暫收黑", 1
            above_count += 1
        else:
            stage, stage_label, stage_rank = "near", "距 12 週高點 5% 內", 2
            near_count += 1

        f3_val = None if not np.isfinite(f3_arr[idx_k]) else bool(f3_arr[idx_k])
        h24_val = None if not np.isfinite(h24_arr[idx_k]) else bool(h24_arr[idx_k])
        tier = (2 if (f3_val and h24_val) else 1 if f3_val else 0)
        q_val = int(q_scores[idx_k])
        in_e2 = sid in ai9
        in_q = q_val >= 2

        rows.append(
            dict(
                _sort=(stage_rank, -round(gap, 4), -tier, -int(sid in seeds), sid),
                stock=sid,
                name=str(names.get(sid, sid)),
                sector=str(sectors.get(sid, "")),
                stage=stage,
                stage_label=stage_label,
                close=round(float(c_t[j]), 2),
                high12w=round(float(top12[j]), 2),
                gap12_pct=round(gap, 2),
                week_red=red,
                yoy3=round(float(yoy3[j]), 1),
                ext50_pct=round(float(ext50_pct[j]), 1) if np.isfinite(ext50_pct[j]) else None,
                vol_ratio=round(float(vol_ratio_all[t, j]), 2) if np.isfinite(vol_ratio_all[t, j]) else None,
                in_e2=in_e2,
                seed=sid in seeds,
                in_q=in_q,
                q=q_val,
                shapes=shapes_list[idx_k],
                tier=tier,
                order=fq.TIER[tier],
            )
        )

    rows.sort(key=lambda r: r.pop("_sort"))
    return dict(
        as_of=day.date().isoformat(),
        is_thursday=is_thursday,
        above_count=above_count,
        near_count=near_count,
        rows=rows[:LIMIT],
    )
