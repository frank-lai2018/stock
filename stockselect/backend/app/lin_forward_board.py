"""Read-only forward-tracking reconciliation board (前瞻追蹤對帳看板) for `/lin-screener`.

Reads nightly append-only logs and evaluation CSVs under `research/lin_forward/`:
- `forward_eval.csv` & `market_log.csv` (E2 正式策略 & E1 右側底部觀察)
- `q_eval.csv`, `q_weeks.csv`, `q_latest.md` (Q 研究基準：15% 停利 vs 三成後放寬 20% & 0050 對照)
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import re

import numpy as np
import pandas as pd

import research_lin_forward as fw
import research_lin_forward_q as fq


def _files(out_dir: Path) -> list[Path]:
    return [
        out_dir / "forward_eval.csv",
        out_dir / "market_log.csv",
        out_dir / "q_eval.csv",
        out_dir / "q_weeks.csv",
        out_dir / "q_latest.md",
    ]


def _stamp(out_dir: Path) -> tuple:
    return tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in _files(out_dir) if p.exists())


def _bool(val) -> bool:
    return str(val).strip().lower() == "true"


def _num(val, digits: int = 2) -> float | None:
    try:
        f = float(val)
        return round(f, digits) if np.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _parse_q_accounts_md(md_path: Path) -> list[dict]:
    """Parse pre-computed 200-order median account table from `q_latest.md` if present."""
    if not md_path.exists():
        return []
    text = md_path.read_text(encoding="utf-8")
    in_table = False
    accounts = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("| 帳戶 | 進場筆數 |"):
            in_table = True
            continue
        if in_table:
            if not s.startswith("|"):
                break
            if s.startswith("|---"):
                continue
            parts = [c.strip() for c in s.strip("|").split("|")]
            if len(parts) >= 5:
                accounts.append(
                    dict(
                        name=parts[0],
                        entries=parts[1],
                        total_return=parts[2],
                        range_90=parts[3],
                        max_drawdown=parts[4],
                    )
                )
    return accounts


@lru_cache(maxsize=4)
def _cached_board(out_dir_str: str, stamp: tuple) -> dict:
    out_dir = Path(out_dir_str)
    eval_path = out_dir / "forward_eval.csv"
    market_path = out_dir / "market_log.csv"
    q_eval_path = out_dir / "q_eval.csv"
    q_weeks_path = out_dir / "q_weeks.csv"
    q_md_path = out_dir / "q_latest.md"

    last_market = None
    if market_path.exists():
        mdf = pd.read_csv(market_path, dtype={"signal_day": str})
        if len(mdf):
            r = mdf.sort_values("signal_day").iloc[-1]
            last_market = dict(
                signal_day=str(r.signal_day),
                recorded_at=str(r.recorded_at),
                genuine=_bool(r.genuine),
                tw=_num(r.tw, 2),
                tw_above60=_bool(r.tw_above60),
            )

    dual_summary = []
    dual_rows = []
    as_of = None
    if eval_path.exists():
        ev = pd.read_csv(eval_path, dtype={"stock": str, "signal_day": str}, keep_default_na=False)
        if len(ev):
            ev["genuine_bool"] = ev["genuine"].map(_bool)
            ev["net_num"] = ev["net"].map(lambda v: _num(v, 2))
            ev["mark_num"] = ev["mark"].map(lambda v: _num(v, 2))
            as_of = str(ev["as_of"].iloc[-1]) or (last_market["signal_day"] if last_market else None)

            # Order summary: E2 before E1, buy before skip, genuine before backfill
            order_key = lambda k: (0 if k[0] == "E2" else 1, 0 if k[1] == "buy" else 1, 0 if k[2] else 1)
            grouped = sorted(ev.groupby(["engine", "action", "genuine_bool"]), key=lambda item: order_key(item[0]))
            for (eng, act, gen), g in grouped:
                closed = g[g["status"] == "closed"]
                opened = g[g["status"] == "open"]
                c_nets = [v for v in closed["net_num"] if v is not None]
                o_marks = [v for v in opened["mark_num"] if v is not None]
                dual_summary.append(
                    dict(
                        engine=eng,
                        engine_label=fw.ENGINE.get(eng, eng),
                        action=act,
                        action_label="符合列入" if act == "buy" else "跳過對照",
                        genuine=bool(gen),
                        sample_label="前瞻登錄" if gen else "補登對照",
                        total=int(len(g)),
                        pending=int((g["status"] == "pending").sum()),
                        open=int(len(opened)),
                        open_mean_pct=round(float(np.mean(o_marks)), 2) if o_marks else None,
                        closed=int(len(closed)),
                        win_rate_pct=round(float(np.mean([v > 0 for v in c_nets]) * 100.0), 1) if c_nets else None,
                        closed_mean_pct=round(float(np.mean(c_nets)), 2) if c_nets else None,
                    )
                )

            sorted_ev = ev.sort_values(["signal_day", "engine", "stock"], ascending=[False, False, True])
            for r in sorted_ev.itertuples(index=False):
                st = str(r.status)
                exit_label = fw.EXIT.get(str(r.exit_reason), str(r.exit_reason)) if st == "closed" and r.exit_reason else ""
                ret_pct = r.net_num if st == "closed" else (r.mark_num if st == "open" else None)
                dual_rows.append(
                    dict(
                        signal_day=str(r.signal_day),
                        engine=str(r.engine),
                        engine_label="正式策略 E2" if r.engine == "E2" else "右側底部 E1",
                        stock=str(r.stock),
                        name=str(r.name),
                        sector=str(r.sector),
                        action=str(r.action),
                        action_label="符合列入" if r.action == "buy" else "跳過",
                        skip_reason=str(r.reason or ""),
                        genuine=bool(r.genuine_bool),
                        status=st,
                        status_label=fw.STATUS.get(st, st) + (f"（{exit_label}）" if exit_label else ""),
                        entry_day=str(r.entry_day) if r.entry_day else None,
                        exit_day=str(r.exit_day) if r.exit_day else None,
                        buy_price=_num(r.buy, 2),
                        held_days=int(float(r.held)) if str(r.held) not in ("", "nan") and _num(r.held, 0) is not None else None,
                        return_pct=ret_pct,
                    )
                )

    q_info = dict(
        started=False,
        min_months=fq.MIN_MONTHS,
        min_closed=fq.MIN_CLOSED,
        weeks_count=0,
        genuine_weeks=0,
        latest_week=None,
        closed_both_count=0,
        hit30_count=0,
        wide_gap_pts=None,
        accounts=[],
        rows=[],
    )
    if q_weeks_path.exists():
        wdf = pd.read_csv(q_weeks_path, dtype={"signal_day": str})
        if len(wdf):
            q_info["started"] = True
            q_info["weeks_count"] = int(len(wdf))
            q_info["genuine_weeks"] = int((wdf["genuine"].map(_bool)).sum())
            lw = wdf.sort_values("signal_day").iloc[-1]
            q_info["latest_week"] = dict(
                signal_day=str(lw.signal_day),
                genuine=_bool(lw.genuine),
                tw_above60=_bool(lw.tw_above60),
                breakouts=int(lw.breakouts),
                sales_ok=int(lw.sales_ok),
                qualified=int(lw.qualified),
            )
            q_info["accounts"] = _parse_q_accounts_md(q_md_path)

    if q_eval_path.exists():
        qev = pd.read_csv(q_eval_path, dtype={"stock": str, "signal_day": str}, keep_default_na=False)
        if len(qev):
            if qev["as_of"].iloc[-1]:
                as_of = max(filter(None, [as_of, str(qev["as_of"].iloc[-1])]))
            held = qev[(qev["status"] == "held") & (qev["action"] == "buy") & qev["genuine"].map(_bool)]
            both_closed = held[(held["base_status"] == "closed") & (held["wide_status"] == "closed")]
            won30 = held[held["hit30_day"] != ""]
            q_info["closed_both_count"] = int(len(both_closed))
            q_info["hit30_count"] = int(len(won30))
            if len(won30):
                gaps = [(_num(w, 2) or 0.0) - (_num(b, 2) or 0.0) for w, b in zip(won30["wide_net"], won30["base_net"])]
                q_info["wide_gap_pts"] = round(float(np.mean(gaps)), 2)

            q_sorted = qev.sort_values(["signal_day", "tier", "stock"], ascending=[False, False, True]).head(fq.SHOWN)
            for r in q_sorted.itertuples(index=False):
                tier_i = int(float(r.tier)) if str(r.tier) != "" else 0
                base_net = _num(r.base_net, 2)
                wide_net = _num(r.wide_net, 2)
                q_info["rows"].append(
                    dict(
                        signal_day=str(r.signal_day),
                        stock=str(r.stock),
                        name=str(r.name),
                        tier=tier_i,
                        order=fq.TIER.get(tier_i, "三"),
                        action=str(r.action),
                        action_label="符合列入" if r.action == "buy" else "季線下跳過",
                        genuine=_bool(r.genuine),
                        status=str(r.status),
                        entry_day=str(r.entry_day) or None,
                        hit30_day=str(r.hit30_day) or None,
                        base_status=str(r.base_status),
                        base_exit_day=str(r.base_exit_day) or None,
                        base_net_pct=base_net,
                        wide_status=str(r.wide_status),
                        wide_exit_day=str(r.wide_exit_day) or None,
                        wide_net_pct=wide_net,
                    )
                )

    return dict(
        as_of=as_of,
        last_market=last_market,
        dual_summary=dual_summary,
        dual_rows=dual_rows,
        q_tracking=q_info,
    )


def report(out_dir: Path = fw.OUT) -> dict:
    out_dir = Path(out_dir)
    return _cached_board(str(out_dir), _stamp(out_dir))
