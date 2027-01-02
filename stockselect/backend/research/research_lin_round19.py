"""Round 19: attack candles, post-breakout control consolidation, and secondary launches.
Pre-registered design: research/lin_round19/design.md. Research only; live strategy unchanged.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_round11 as r11
import research_lin_round12 as r12
import research_lin_round15 as r15
import research_lin_round17 as r17
import research_lin_round18 as r18

pf, g = r17.pf, r17.g
OUT = Path(__file__).resolve().parents[1] / "research" / "lin_round19"
CACHE = r17.CACHE.parent / "lin_round19"
FULL = r17.FULL
ALL_PER = "2012-26"
PERIODS = ("2012-16", "2017-23", "2024-26")
SEGS = ("2012-16", "2017-23", "2024-26", FULL)
POOLS = ("week", "day", "all")
MAIN_POOLS = ("week", "day")
VARIANTS = ("base", "P_ctrl", "F_ctrl", "E_mid3", "E_weak5", "S_only2", "S_reclaim", "S_mid3_re")
VARIANT_NAMES = dict(
    base="現行基準",
    P_ctrl="進場前控盤排序",
    F_ctrl="進場前控盤過濾",
    E_mid3="三日未守半汰弱",
    E_weak5="五日破半量弱汰弱",
    S_only2="只做二次發動",
    S_reclaim="連兩收破＋二次買回",
    S_mid3_re="三日未守半＋二次買回",
)
EPS = 1e-10


def save(df, name):
    df.to_csv(OUT / (name + ".csv"), index=False, encoding="utf-8-sig", float_format="%.8f")


def period_of(day, key):
    y = day.year
    if key == "2012-16":
        return "2012-16" if 2012 <= y < 2017 else None
    if 2017 <= y < 2024:
        return "2017-23"
    if 2024 <= y < 2027:
        return "2024-26"
    return None


def no_cross(dates, key, start_i, end_i):
    T = len(dates)
    if end_i >= T or start_i >= T:
        return False
    if key == "2012-16":
        return True
    return (dates[start_i].year >= 2024) or (dates[end_i].year < 2024)


def attack_bars(b, pool, sub):
    """Causal attack candle O/H/L/C/M known at signal close i (never uses Friday for Thursday weekly signals)."""
    i, j = sub.i.to_numpy(), sub.j.to_numpy()
    if pool in ("week", "all"):
        week = b.index.to_period("W-SUN")
        seen = b.o.notna().groupby(week).cumsum()
        oa = b.o.where(seen == 1).groupby(week).ffill().to_numpy()[i, j]
        ha = b.h.groupby(week).cummax().to_numpy()[i, j]
        la = b.l.groupby(week).cummin().to_numpy()[i, j]
    else:
        oa = b.o.to_numpy()[i, j]
        ha = b.h.to_numpy()[i, j]
        la = b.l.to_numpy()[i, j]
    ca = b.c.to_numpy()[i, j]
    assert np.isfinite(oa + ha + la + ca).all()
    assert (ca > oa).all() and (ha + EPS >= ca).all() and (la - EPS <= oa).all()
    return dict(O=oa, H=ha, L=la, C=ca, M=(oa + ca) / 2.0)


def pre_quality(o, low, c, vol, ratio, twse, sub, atk):
    """Four 0/1 features strictly using bars <= i, known at signal close i before i+1 open entry."""
    i, j = sub.i.to_numpy(), sub.j.to_numpy()
    n = len(sub)
    span = atk["H"] - atk["L"]
    r_sig = ratio[i, j]
    qa = ((span > 0)
          & ((atk["C"] - atk["L"]) + EPS >= 0.75 * span)
          & (atk["C"] + EPS >= 1.04 * atk["O"])
          & np.isfinite(r_sig)
          & (r_sig + EPS >= 1.2))
    qv = np.zeros(n, dtype=bool)
    qs = np.zeros(n, dtype=bool)
    qr = np.zeros(n, dtype=bool)

    for k in range(n):
        ti, tj = int(i[k]), int(j[k])
        if ti >= 10:
            cw = c[ti - 10:ti + 1, tj]
            vw = vol[ti - 9:ti + 1, tj]
            if np.isfinite(cw).all() and np.isfinite(vw).all():
                dc = np.diff(cw)
                up, dn = dc > 0, dc < 0
                if up.any() and not dn.any():
                    qv[k] = True
                elif up.any() and dn.any():
                    qv[k] = (vw[up].mean() + EPS >= 1.2 * vw[dn].mean())
        if ti >= 6:
            prev5 = c[ti - 6:ti - 1, tj]
            o5, c5, l5 = o[ti - 5:ti, tj], c[ti - 5:ti, tj], low[ti - 5:ti, tj]
            if np.isfinite(prev5).all() and np.isfinite(o5 + c5 + l5).all():
                no_black = ((o5 - c5) < 0.03 * prev5 - EPS).all()
                rising = (l5[2:].min() + EPS >= l5[:2].min())
                qs[k] = bool(no_black and rising)
        if ti >= 20:
            cw = c[ti - 20:ti + 1, tj]
            tw = twse[ti - 20:ti + 1]
            if np.isfinite(cw).all() and np.isfinite(tw).all():
                sr = cw[1:] / cw[:-1] - 1.0
                tr = tw[1:] / tw[:-1] - 1.0
                mdn = tr < 0
                if mdn.any():
                    qr[k] = bool(sr[mdn].mean() > tr[mdn].mean())

    score = qa.astype(int) + qv.astype(int) + qs.astype(int) + qr.astype(int)
    return dict(qa=qa, qv=qv, qs=qs, qr=qr, q_score=score)


def scan_post(o, h, low, c, vol, ratio, liquid, twse, sub, atk):
    """Causal post-breakout checkpoints (i+3, i+5) and secondary launch scan (i+2..i+20)."""
    i, j = sub.i.to_numpy(), sub.j.to_numpy()
    n, T = len(sub), len(o)
    ok3 = np.zeros(n, dtype=bool)
    h3 = np.zeros(n, dtype=bool)
    c3_below_m = np.zeros(n, dtype=bool)

    ok5 = np.zeros(n, dtype=bool)
    h5 = np.zeros(n, dtype=bool)
    vq = np.zeros(n, dtype=bool)
    vq_kind = np.full(n, "missing", dtype=object)
    sc = np.zeros(n, dtype=bool)
    rs_state = np.full(n, "missing", dtype=object)
    c5_below_m = np.zeros(n, dtype=bool)

    t2 = np.full(n, -1, dtype=int)
    kind2 = np.full(n, "none", dtype=object)

    for k in range(n):
        ti, tj = int(i[k]), int(j[k])
        ma, la, ha = float(atk["M"][k]), float(atk["L"][k]), float(atk["H"][k])

        if ti + 3 < T and np.isfinite(c[ti + 3, tj]):
            c3_below_m[k] = bool(c[ti + 3, tj] < ma - EPS)
        if ti + 3 < T and np.isfinite(c[ti + 1:ti + 4, tj]).all():
            ok3[k] = True
            h3[k] = bool((c[ti + 1:ti + 4, tj] + EPS >= ma).all())

        if ti + 5 < T:
            sl = slice(ti + 1, ti + 6)
            c6 = c[ti:ti + 6, tj]
            if np.isfinite(c6).all() and np.isfinite(o[sl, tj] + h[sl, tj] + low[sl, tj] + vol[sl, tj]).all():
                ok5[k] = True
                c5 = c6[1:]
                prev5 = c6[:-1]
                o5, l5, v5, r5 = o[sl, tj], low[sl, tj], vol[sl, tj], ratio[sl, tj]
                h5[k] = bool((c5 + EPS >= ma).all())
                c5_below_m[k] = bool(c5[-1] < ma - EPS)

                up, dn = c5 > prev5, c5 < prev5
                if up.any() and dn.any():
                    good = bool(v5[up].mean() > v5[dn].mean())
                    vq[k] = good
                    vq_kind[k] = "mixed_good" if good else "mixed_bad"
                elif not dn.any():
                    vq[k] = True
                    vq_kind[k] = "all_up"
                else:
                    good = bool(np.isfinite(r5[dn]).all() and (r5[dn] <= 0.8 + EPS).all())
                    vq[k] = good
                    vq_kind[k] = "shrink_rest" if good else "heavy_drop"

                no_black = ((o5 - c5) < 0.03 * prev5 - EPS).all()
                small_cnt = (np.abs(c5 - o5) <= 0.025 * prev5 + EPS).sum() >= 3
                step_low = (l5[3:].min() + EPS >= l5[:3].min()) and (c5[-1] + EPS >= la)
                sc[k] = bool(no_black and small_cnt and step_low)

                tw6 = twse[ti:ti + 6]
                if np.isfinite(tw6).all():
                    mdn = tw6[1:] < tw6[:-1]
                    if not mdn.any():
                        rs_state[k] = "untested"
                    else:
                        beat = (c5[-1] / c6[0] - 1.0) > (tw6[-1] / tw6[0] - 1.0)
                        held = (c5[mdn] + EPS >= ma).all()
                        rs_state[k] = "pass" if (held and beat) else "fail"

        e1 = ti + 1
        if e1 < T and np.isfinite(o[e1, tj]):
            floor20 = 0.80 * o[e1, tj]
            paused = False
            dipped = False
            peak_h = ha
            for t in range(ti + 1, min(ti + 20, T - 1) + 1):
                if not np.isfinite(o[t, tj] + h[t, tj] + low[t, tj] + c[t, tj] + vol[t, tj]):
                    break
                if low[t, tj] <= floor20 + EPS:
                    break
                if t >= ti + 2 and paused and c[t, tj] > peak_h + EPS:
                    if (c[t, tj] > o[t, tj]
                            and np.isfinite(ratio[t, tj])
                            and ratio[t, tj] + EPS >= 1.2
                            and liquid[t, tj]):
                        t2[k] = t
                        kind2[k] = "F2" if dipped else "C2"
                    break
                paused = paused or (c[t, tj] <= ha + EPS)
                peak_h = max(peak_h, float(h[t, tj]))
                dipped = dipped or (low[t, tj] < la - EPS) or (c[t, tj] < ma - EPS)

    ctrl = np.where(ok5, h5.astype(int) + vq.astype(int) + sc.astype(int), -1)
    return dict(ok3=ok3, h3=h3, c3_below_m=c3_below_m,
                ok5=ok5, h5=h5, vq=vq, vq_kind=vq_kind, sc=sc, rs_state=rs_state,
                c5_below_m=c5_below_m, ctrl=ctrl, t2=t2, kind2=kind2)


def swing_from_signal(arrays, close_ff, bear, sig_i, j):
    """Causal T_trail15 trade entering at sig_i + 1 open, returning (meta_dict, path_array) or None."""
    if sig_i < 0 or sig_i + 1 >= len(close_ff) or bear[sig_i]:
        return None
    res = r11.outcome_swing(arrays, close_ff, int(sig_i), int(j),
                            bear_exit=bear, horizon=None, gain=None, loss=0.20, trail=0.15)
    if res["status"] not in ("closed", "open"):
        return None
    e, buy = res["entry_i"], res["buy"]
    k = res["exit_i"] if res["status"] == "closed" else len(close_ff) - 1
    path = close_ff[e:k + 1, j] * 0.999 / buy - 0.006
    if res["status"] == "closed":
        path[-1] = 1.0 + res["net"] / 100.0
    return dict(entry=e, exit=k, closed=res["status"] == "closed",
                reason=res.get("reason", "open"), ret=float(path[-1] - 1.0)), path


def truncate_on_signal(sub, base_paths, signal_idx, calendar, o, tag):
    """Exit at next sellable open after signal_idx close if still holding and before original exit."""
    T = len(o)
    e, j, ex = (sub[col].to_numpy() for col in ("entry", "j", "exit"))
    valid = signal_idx < T
    proposed = np.where(valid, calendar[np.minimum(signal_idx + 1, T), j], T)
    before = (proposed < ex) | ((proposed == ex) & (sub.reason.eq("stop").to_numpy() | ~sub.closed.to_numpy()))
    change = valid & (proposed >= e) & (proposed < T) & before
    out = sub.copy()
    out.loc[change, "exit"] = proposed[change]
    out.loc[change, "closed"] = True
    out.loc[change, "reason"] = tag
    paths = []
    for idx, base_p in enumerate(base_paths):
        if change[idx]:
            end = int(proposed[idx])
            p = base_p[:end - int(e[idx]) + 1].copy()
            p[-1] = o[end, int(j[idx])] * 0.999 / (o[int(e[idx]), int(j[idx])] * 1.001) - 0.006
            paths.append(p)
        else:
            paths.append(base_p)
    return out, paths


def build_secondary_rows(sub, t2, arrays, close_ff, bear, require_early=False, early_tag=None):
    """Create secondary-launch candidate entries at t2 + 1 open, deduplicating same (entry, j)."""
    rows, paths = [], []
    seen = {}
    for idx in range(len(sub)):
        sig = int(t2[idx])
        if sig < 0:
            continue
        row = sub.iloc[idx]
        if require_early:
            if row.reason != early_tag or int(row.exit) > sig:
                continue
        built = swing_from_signal(arrays, close_ff, bear, sig, int(row.j))
        if built is None:
            continue
        meta, path = built
        key = (meta["entry"], int(row.j))
        cand = dict(
            engine="E2", j=int(row.j), i=sig, prio=row.prio, r9_idx=int(row.r9_idx),
            entry=meta["entry"], exit=meta["exit"], closed=meta["closed"],
            reason=meta["reason"], stock=row.stock, q_score=int(row.q_score),
            is_reentry=True, parent_i=int(row.i),
        )
        if key in seen:
            pos = seen[key]
            old = rows[pos]
            if (cand["prio"], -cand["parent_i"]) > (old["prio"], -old["parent_i"]):
                rows[pos] = cand
                paths[pos] = path
        else:
            seen[key] = len(rows)
            rows.append(cand)
            paths.append(path)
    if not rows:
        return sub.iloc[:0].copy(), []
    return pd.DataFrame(rows), paths


def load_pool_base(key, label, pool, b):
    if pool in MAIN_POOLS:
        dates, t0, sub, legs, length, _ = pd.read_pickle(r17.CACHE / f"{key}_{pool}_0.pkl")
        assert dates.equals(b.index)
        base_sub = sub[["engine", "j", "i", "prio", "r9_idx", "entry", "exit", "closed", "reason", "stock"]].copy()
        base_paths = [x[0] for x in legs]
        return dates, t0, base_sub, base_paths, length
    b12 = pd.read_pickle(r12.CACHE / (key + ".pkl"))
    dates = b12["dates"]
    assert dates.equals(b.index)
    tc, tp = b12["pools"]["all"]["T15"]
    base_sub = tc[["engine", "j", "i", "prio", "r9_idx", "entry", "exit", "closed", "reason", "stock"]].copy()
    return dates, b12["t0"], base_sub, list(tp), len(tc)


def benchmarks_by_conf(o, liquid_df, horizons=(5, 20, 60)):
    """Equal-weighted return from t_conf+1 open to t_conf+1+h open over stocks liquid at t_conf."""
    out = {}
    o_next = o.shift(-1)
    for h in horizons:
        raw = (o.shift(-(1 + h)) / o_next - 1.0).where(liquid_df)
        out[h] = raw.mean(axis=1).to_numpy()
    return out


def build_episode_table(key, pool, dates, sub, base_paths, atk, pre, post, arrays, close_ff, bear, bench):
    """Per-candidate feature & forward-return table with strict causal entry clocks."""
    o = arrays[0]
    T = len(dates)
    i_arr, j_arr = sub.i.to_numpy(), sub.j.to_numpy()
    e_arr, ex_arr = sub.entry.to_numpy(), sub.exit.to_numpy()
    base_ret = np.array([p[-1] - 1.0 for p in base_paths])

    def fwd_metrics(t_conf_arr, dedup_by_stock=False):
        n = len(t_conf_arr)
        res = {f"raw{h}": np.full(n, np.nan) for h in (5, 20, 60)}
        res.update({f"exc{h}": np.full(n, np.nan) for h in (5, 20, 60)})
        res["pre_ret"] = np.full(n, np.nan)
        res["wave_ret"] = np.full(n, np.nan)
        res["conf_day"] = [pd.NaT] * n
        res["kept"] = np.zeros(n, dtype=bool)
        used = set()
        for k in range(n):
            tc = int(t_conf_arr[k])
            if tc < 0:
                continue
            ti, tj = int(i_arr[k]), int(j_arr[k])
            per = period_of(dates[ti], key)
            if per is None:
                continue
            if dedup_by_stock:
                dk = (tj, tc)
                if dk in used:
                    continue
                used.add(dk)
            res["kept"][k] = True
            if not no_cross(dates, key, ti, tc + 1):
                continue
            t_in = tc + 1
            if t_in >= T or not np.isfinite(o[t_in, tj]) or o[t_in, tj] <= 0:
                continue
            res["conf_day"][k] = dates[tc]
            e1 = int(e_arr[k])
            if np.isfinite(o[e1, tj]) and o[e1, tj] > 0:
                res["pre_ret"][k] = o[t_in, tj] / o[e1, tj] - 1.0
            for h in (5, 20, 60):
                if no_cross(dates, key, ti, t_in + h) and np.isfinite(o[t_in + h, tj]):
                    r = o[t_in + h, tj] / o[t_in, tj] - 1.0
                    res[f"raw{h}"][k] = r
                    res[f"exc{h}"][k] = r - bench[h][tc]
            if tc == ti:
                res["wave_ret"][k] = base_ret[k]
            else:
                # For post-breakout checkpoints, evaluate future T_trail15 wave from t_in open.
                sw = swing_from_signal(arrays, close_ff, bear, tc, tj)
                if sw is not None:
                    res["wave_ret"][k] = sw[0]["ret"]
        return res

    f0 = fwd_metrics(i_arr)
    f3 = fwd_metrics(np.where(post["ok3"], i_arr + 3, -1))
    f5 = fwd_metrics(np.where(post["ok5"], i_arr + 5, -1))
    f2 = fwd_metrics(post["t2"], dedup_by_stock=True)

    df = pd.DataFrame(dict(
        account=key,
        pool=pool,
        period=[period_of(dates[int(x)], key) for x in i_arr],
        signal_day=dates[i_arr],
        stock=sub.stock.to_numpy(),
        j=j_arr,
        i=i_arr,
        entry=e_arr,
        base_exit=ex_arr,
        base_ret=base_ret,
        atk_o=atk["O"], atk_h=atk["H"], atk_l=atk["L"], atk_c=atk["C"], atk_m=atk["M"],
        qa=pre["qa"], qv=pre["qv"], qs=pre["qs"], qr=pre["qr"], q_score=pre["q_score"],
        ok3=post["ok3"], h3=post["h3"], held_at3=ex_arr >= (i_arr + 4),
        ok5=post["ok5"], h5=post["h5"], vq=post["vq"], vq_kind=post["vq_kind"],
        sc=post["sc"], rs_state=post["rs_state"], ctrl=post["ctrl"], held_at5=ex_arr >= (i_arr + 6),
        t2=post["t2"], kind2=post["kind2"], u2=f2["kept"],
        c0_day=pd.to_datetime(f0["conf_day"]), c0_exc5=f0["exc5"], c0_exc20=f0["exc20"], c0_exc60=f0["exc60"],
        c0_raw20=f0["raw20"], c0_wave=f0["wave_ret"],
        c3_day=pd.to_datetime(f3["conf_day"]), c3_pre=f3["pre_ret"], c3_exc5=f3["exc5"],
        c3_exc20=f3["exc20"], c3_exc60=f3["exc60"], c3_raw20=f3["raw20"], c3_wave=f3["wave_ret"],
        c5_day=pd.to_datetime(f5["conf_day"]), c5_pre=f5["pre_ret"], c5_exc5=f5["exc5"],
        c5_exc20=f5["exc20"], c5_exc60=f5["exc60"], c5_raw20=f5["raw20"], c5_wave=f5["wave_ret"],
        c2_day=pd.to_datetime(f2["conf_day"]), c2_pre=f2["pre_ret"], c2_exc5=f2["exc5"],
        c2_exc20=f2["exc20"], c2_exc60=f2["exc60"], c2_raw20=f2["raw20"], c2_wave=f2["wave_ret"],
    ))
    return df[df.period.notna()].reset_index(drop=True)


def prepare(source):
    key, label, *_ = source
    b = pd.read_pickle(r17.r16.CACHE / (label + ".pkl"))
    bear = pd.read_pickle(r12.r10.CACHE / (key + ".pkl"))["flags"]["X_dual60"].to_numpy()
    twse = pd.read_csv(r17.r16.OUT / "twse.csv", parse_dates=["date"]).set_index("date").price
    twse_arr = twse.reindex(b.index).ffill().to_numpy()
    arrays = g.market_arrays(b)
    o, h, low, enter, sell = arrays
    c = b.c.to_numpy()
    close_ff = b.c.ffill().to_numpy()
    vol = b.vol.to_numpy()
    liquid_df = b.amt.rolling(20).mean() >= 20e6
    liquid = liquid_df.to_numpy()
    ratio = (b.vol / b.vol.shift().rolling(20).mean()).to_numpy()
    calendar = r18.next_sale(sell)
    bench = benchmarks_by_conf(b.o, liquid_df)

    episodes, coverage = [], []
    for pool in POOLS:
        dates, t0, base_sub, base_paths, length = load_pool_base(key, label, pool, b)
        atk = attack_bars(b, pool, base_sub)
        pre = pre_quality(o, low, c, vol, ratio, twse_arr, base_sub, atk)
        post = scan_post(o, h, low, c, vol, ratio, liquid, twse_arr, base_sub, atk)
        base_sub = base_sub.assign(q_score=pre["q_score"], is_reentry=False, parent_i=base_sub.i.to_numpy())

        episodes.append(build_episode_table(key, pool, dates, base_sub, base_paths,
                                            atk, pre, post, arrays, close_ff, bear, bench))

        def store(variant, frame, paths, rank_mode="base"):
            frame = frame.reset_index(drop=True)
            pd.to_pickle((dates, t0, frame, paths, length, rank_mode),
                         CACHE / f"{key}_{pool}_{variant}.pkl")
            coverage.append(dict(
                account=key, pool=pool, variant=variant, candidates=len(frame),
                reentries=int(frame.is_reentry.sum()),
                early_exits=int(frame.reason.isin(["mid3", "weak5", "defense"]).sum()),
            ))

        store("base", base_sub, base_paths, "base")
        store("P_ctrl", base_sub, base_paths, "q_rank")

        keep_q = np.flatnonzero((base_sub.q_score >= 2).to_numpy())
        store("F_ctrl", base_sub.iloc[keep_q], [base_paths[idx] for idx in keep_q], "base")

        T = len(dates)
        sig_mid3 = np.where(post["c3_below_m"], base_sub.i.to_numpy() + 3, T)
        sub_mid3, paths_mid3 = truncate_on_signal(base_sub, base_paths, sig_mid3, calendar, o, "mid3")
        store("E_mid3", sub_mid3, paths_mid3, "base")

        weak5_hit = post["ok5"] & post["c5_below_m"] & (~post["vq"])
        sig_weak5 = np.where(weak5_hit, base_sub.i.to_numpy() + 5, T)
        sub_weak5, paths_weak5 = truncate_on_signal(base_sub, base_paths, sig_weak5, calendar, o, "weak5")
        store("E_weak5", sub_weak5, paths_weak5, "base")

        only2_sub, only2_paths = build_secondary_rows(base_sub, post["t2"], arrays, close_ff, bear)
        store("S_only2", only2_sub, only2_paths, "base")

        # Round 18 two-close breakdown on attack low L_a (= L for day, W for week/all).
        info_d = r18.scan(base_sub, atk["L"], o, low, c, np.zeros_like(sell),
                          r18.week_end(dates), sell, calendar)
        sub_d, paths_d = r18.adjusted(base_sub, [[p] for p in base_paths], atk["L"], info_d, "D", o)
        if pool in MAIN_POOLS:
            r18_code = r18.MAIN[pool] + "D"
            r18_path = r18.CACHE / f"{key}_{pool}_{r18_code}.pkl"
            if r18_path.exists():
                _, _, prev_sub, prev_paths, _ = pd.read_pickle(r18_path)
                for col in ("entry", "j", "exit", "closed", "reason"):
                    np.testing.assert_array_equal(sub_d[col].to_numpy(), prev_sub[col].to_numpy())
                np.testing.assert_allclose(np.concatenate(paths_d), np.concatenate(prev_paths), rtol=0, atol=1e-12)

        re_d_sub, re_d_paths = build_secondary_rows(sub_d, post["t2"], arrays, close_ff, bear,
                                                    require_early=True, early_tag="defense")
        comb_d = pd.concat([sub_d, re_d_sub], ignore_index=True)
        comb_d_paths = list(paths_d) + re_d_paths
        order_d = np.lexsort((comb_d.j.to_numpy(), comb_d.entry.to_numpy()))
        store("S_reclaim", comb_d.iloc[order_d], [comb_d_paths[idx] for idx in order_d], "base")

        re_m_sub, re_m_paths = build_secondary_rows(sub_mid3, post["t2"], arrays, close_ff, bear,
                                                    require_early=True, early_tag="mid3")
        comb_m = pd.concat([sub_mid3, re_m_sub], ignore_index=True)
        comb_m_paths = list(paths_mid3) + re_m_paths
        order_m = np.lexsort((comb_m.j.to_numpy(), comb_m.entry.to_numpy()))
        store("S_mid3_re", comb_m.iloc[order_m], [comb_m_paths[idx] for idx in order_m], "base")

    print("prepared", key, flush=True)
    return pd.concat(episodes, ignore_index=True), pd.DataFrame(coverage)


def trimmed_mean(x):
    vals = np.sort(np.asarray(x, dtype=float))
    if len(vals) == 0:
        return np.nan
    tail = len(vals) // 20
    core = vals[tail:len(vals) - tail] if tail > 0 else vals
    return float(core.mean())


def diff_t_stat(day_a, exc_a, day_b, exc_b, calendar, hold=20):
    """Two-group Bartlett-kernel calendar-time HAC t-stat; equals r15.t_stats(a - b) when dates match."""
    na, nb = len(exc_a), len(exc_b)
    if na < 2 or nb < 2:
        return np.nan
    ca = calendar.get_indexer(day_a)
    cb = calendar.get_indexer(day_b)
    assert (ca >= 0).all() and (cb >= 0).all()
    T = int(max(ca.max(), cb.max())) + 1
    diff = float(exc_a.mean() - exc_b.mean())
    # Scale each group by sqrt((n)/(n-1)) / n = 1 / sqrt(n*(n-1)) so single-group & paired match r15.t_stats.
    w = np.zeros(T, dtype=float)
    w[ca] += (exc_a - exc_a.mean()) / np.sqrt(na * (na - 1))
    w[cb] -= (exc_b - exc_b.mean()) / np.sqrt(nb * (nb - 1))
    ss = float(w @ w)
    hac = ss + sum(2.0 * (1.0 - k / hold) * float(w[k:] @ w[:-k]) for k in range(1, hold))
    v = hac if hac > 0 else ss
    return diff / np.sqrt(v) if v > 0 else np.nan


def group_slice_stats(sub_df, prefix, calendar):
    day_col = f"{prefix}_day"
    valid20 = sub_df.dropna(subset=[day_col, f"{prefix}_exc20"])
    waves = sub_df.dropna(subset=[f"{prefix}_wave"])
    if prefix in ("c3", "c5"):
        held_col = "held_at3" if prefix == "c3" else "held_at5"
        waves_held = sub_df[sub_df[held_col]].dropna(subset=[f"{prefix}_wave"])
    else:
        waves_held = waves
    if valid20.empty:
        return dict(signals=len(sub_df), obs20=0, days=0, pre_ret=np.nan, raw20=np.nan,
                    exc5=np.nan, exc20=np.nan, exc60=np.nan, med20=np.nan, trim20=np.nan,
                    nw20=np.nan, pos20=np.nan, wave_n=len(waves_held),
                    gt30=np.nan, gt50=np.nan)
    by_day = valid20.groupby(day_col)[f"{prefix}_exc20"].mean().sort_index()
    raw_day = valid20.groupby(day_col)[f"{prefix}_raw20"].mean()
    _, nw20 = r15.t_stats(by_day.to_numpy(), calendar.get_indexer(by_day.index), 20)
    out = dict(
        signals=len(sub_df),
        obs20=len(valid20),
        days=len(by_day),
        pre_ret=100.0 * sub_df[f"{prefix}_pre"].mean() if f"{prefix}_pre" in sub_df else 0.0,
        raw20=100.0 * raw_day.mean(),
        exc20=100.0 * by_day.mean(),
        med20=100.0 * by_day.median(),
        trim20=100.0 * trimmed_mean(by_day.to_numpy()),
        nw20=float(nw20) if np.isfinite(nw20) else np.nan,
        pos20=100.0 * (by_day > 0).mean(),
        wave_n=len(waves_held),
        gt30=100.0 * (waves_held[f"{prefix}_wave"] >= 0.30).mean() if len(waves_held) else np.nan,
        gt50=100.0 * (waves_held[f"{prefix}_wave"] >= 0.50).mean() if len(waves_held) else np.nan,
    )
    for h in (5, 60):
        vh = sub_df.dropna(subset=[day_col, f"{prefix}_exc{h}"])
        out[f"exc{h}"] = 100.0 * vh.groupby(day_col)[f"{prefix}_exc{h}"].mean().mean() if len(vh) else np.nan
    return out


HYPOTHESES = [
    ("H3", "三日守住攻擊K一半", "c3", lambda d: d[d.ok3 & d.h3], "c3", lambda d: d[d.ok3 & ~d.h3]),
    ("H5", "五日守住攻擊K一半", "c5", lambda d: d[d.ok5 & d.h5], "c5", lambda d: d[d.ok5 & ~d.h5]),
    ("VQ", "五日漲放量跌縮量", "c5", lambda d: d[d.ok5 & d.vq], "c5", lambda d: d[d.ok5 & ~d.vq]),
    ("SC", "五日碎步墊高蓄勢", "c5", lambda d: d[d.ok5 & d.sc], "c5", lambda d: d[d.ok5 & ~d.sc]),
    ("RS", "大盤下跌日仍守攻擊K", "c5", lambda d: d[d.ok5 & (d.rs_state == "pass")],
     "c5", lambda d: d[d.ok5 & (d.rs_state == "fail")]),
    ("CTRL2", "五日強控盤（≥2項）", "c5", lambda d: d[d.ok5 & (d.ctrl >= 2)],
     "c5", lambda d: d[d.ok5 & (d.ctrl < 2)]),
    ("A2", "二次發動（全部）", "c2", lambda d: d[d.u2], "c0", lambda d: d),
    ("C2", "守線控盤二次發動", "c2", lambda d: d[d.u2 & (d.kind2 == "C2")], "c0", lambda d: d),
    ("F2", "洗盤假跌破二次發動", "c2", lambda d: d[d.u2 & (d.kind2 == "F2")], "c0", lambda d: d),
    ("Q2", "進場前控盤品質（≥2項）", "c0", lambda d: d[d.q_score >= 2], "c0", lambda d: d[d.q_score < 2]),
]


def events_report(episodes, calendar):
    summary_rows, contrast_rows, score_rows = [], [], []
    for pool in POOLS:
        ep_pool = episodes[episodes.pool == pool]
        for per in (*PERIODS, ALL_PER):
            df = ep_pool if per == ALL_PER else ep_pool[ep_pool.period == per]
            base_stats = group_slice_stats(df, "c0", calendar)
            summary_rows.append(dict(pool=pool, period=per, code="BASE", group="hit",
                                     title="初始突破基準", **base_stats))

            # Score ladders: Q_score (0..4) at c0 and CTRL (0..3) at c5, plus VQ sub-kinds & RS untested
            for q in range(5):
                summary_rows.append(dict(pool=pool, period=per, code=f"Q_{q}", group="ladder",
                                         title=f"進場前品質 {q} 分", **group_slice_stats(df[df.q_score == q], "c0", calendar)))
            for ct in range(4):
                summary_rows.append(dict(pool=pool, period=per, code=f"CTRL_{ct}", group="ladder",
                                         title=f"五日控盤 {ct} 分", **group_slice_stats(df[df.ok5 & (df.ctrl == ct)], "c5", calendar)))
            for vk in ("mixed_good", "mixed_bad", "all_up", "shrink_rest", "heavy_drop"):
                score_rows.append(dict(pool=pool, period=per, kind="vq_sub", bucket=vk,
                                       **group_slice_stats(df[df.ok5 & (df.vq_kind == vk)], "c5", calendar)))
            score_rows.append(dict(pool=pool, period=per, kind="rs_sub", bucket="untested",
                                   **group_slice_stats(df[df.ok5 & (df.rs_state == "untested")], "c5", calendar)))

            for code, title, pa, sel_a, pb, sel_b in HYPOTHESES:
                da, db = sel_a(df), sel_b(df)
                sa = group_slice_stats(da, pa, calendar)
                sb = group_slice_stats(db, pb, calendar)
                summary_rows.append(dict(pool=pool, period=per, code=code, group="hit", title=title, **sa))
                summary_rows.append(dict(pool=pool, period=per, code=code, group="ref", title=title + "（對照）", **sb))

                va = da.dropna(subset=[f"{pa}_day", f"{pa}_exc20"])
                vb = db.dropna(subset=[f"{pb}_day", f"{pb}_exc20"])
                if len(va) and len(vb):
                    ga = va.groupby(f"{pa}_day")[f"{pa}_exc20"].mean().sort_index()
                    gb = vb.groupby(f"{pb}_day")[f"{pb}_exc20"].mean().sort_index()
                    t_diff = diff_t_stat(ga.index, ga.to_numpy(), gb.index, gb.to_numpy(), calendar, 20)
                    diff20 = 100.0 * (ga.mean() - gb.mean())
                else:
                    t_diff = np.nan
                    diff20 = np.nan
                contrast_rows.append(dict(
                    pool=pool, period=per, code=code, title=title,
                    hit_signals=sa["signals"], hit_days=sa["days"], ref_days=sb["days"],
                    hit_pre=sa["pre_ret"], hit_exc20=sa["exc20"], ref_exc20=sb["exc20"],
                    diff_exc20=diff20, nw_t=t_diff,
                    hit_gt30=sa["gt30"], ref_gt30=sb["gt30"],
                    diff_gt30=(sa["gt30"] - sb["gt30"]) if pd.notna(sa["gt30"]) and pd.notna(sb["gt30"]) else np.nan,
                    hit_gt50=sa["gt50"], ref_gt50=sb["gt50"],
                    diff_gt50=(sa["gt50"] - sb["gt50"]) if pd.notna(sa["gt50"]) and pd.notna(sb["gt50"]) else np.nan,
                ))

    summary_df = pd.DataFrame(summary_rows)
    contrast_df = pd.DataFrame(contrast_rows)
    verdicts = []
    for (pool, code), g_sub in contrast_df.groupby(["pool", "code"], sort=False):
        idx = g_sub.set_index("period")
        sub_p = idx.loc[list(PERIODS)]
        enough = bool((sub_p.hit_days >= 20).all() and (sub_p.ref_days >= 20).all())
        consistent = bool(sub_p.diff_exc20.notna().all() and (sub_p.diff_exc20 > 0).all())
        full_t = float(idx.loc[ALL_PER, "nw_t"]) if pd.notna(idx.loc[ALL_PER, "nw_t"]) else np.nan
        verdicts.append(dict(
            pool=pool, code=code, title=idx.loc[ALL_PER, "title"],
            min_hit_days=int(sub_p.hit_days.min()),
            consistent_3periods=consistent,
            diff_2012_16=idx.loc["2012-16", "diff_exc20"],
            diff_2017_23=idx.loc["2017-23", "diff_exc20"],
            diff_2024_26=idx.loc["2024-26", "diff_exc20"],
            diff_all=idx.loc[ALL_PER, "diff_exc20"],
            nw_t=full_t,
            diff_gt50=idx.loc[ALL_PER, "diff_gt50"],
            passed=bool(enough and consistent and np.isfinite(full_t) and full_t >= 2.5),
            strict_t3=bool(enough and consistent and np.isfinite(full_t) and full_t >= 3.0),
        ))
    save(summary_df, "events_summary")
    save(contrast_df, "contrasts")
    save(pd.DataFrame(score_rows), "diagnostics_sub")
    verdict_df = pd.DataFrame(verdicts)
    save(verdict_df, "event_verdict")
    save(episodes[episodes.pool == "week"], "week_episodes")
    return verdict_df


def simulate(task):
    key, pool, variant = task
    dates, t0, sub, paths, length, rank_mode = pd.read_pickle(CACHE / f"{key}_{pool}_{variant}.pkl")
    T = len(dates)
    spans = [(seg, *dates.searchsorted(pd.to_datetime([a, z])), a, z)
             for seg, k, a, z in pf.SEGMENTS if k == key]
    if sub.empty:
        rows = [dict(pool=pool, variant=variant, segment=seg, seed=seed,
                     cagr=0.0, mdd=0.0, total=0.0, sharpe=0.0, vol=0.0,
                     entries=0, reentries=0, early_exits=0, win=np.nan, gt50=0, invested=0.0)
                for seg, *_ in spans for seed in range(r17.N)]
        df = pd.DataFrame(rows)
        df.to_pickle(CACHE / f"sim_{key}_{pool}_{variant}.pkl")
        return task

    e, ex, rid, closed = [sub[k].to_numpy() for k in ("entry", "exit", "r9_idx", "closed")]
    is_re = sub.is_reentry.to_numpy(dtype=bool)
    is_early = sub.reason.isin(["mid3", "weak5", "defense"]).to_numpy()
    keep_prio = (pool != "all")
    seed_prio = sub.prio.to_numpy().astype(float) if keep_prio else np.zeros(len(sub), dtype=float)
    if rank_mode == "q_rank":
        rank = 10.0 * seed_prio + sub.q_score.to_numpy().astype(float)
    else:
        rank = seed_prio
    final = np.array([p[-1] for p in paths])
    zeros = np.full(len(sub), -1, dtype=int)

    rows = []
    for seed in range(r17.N):
        sub["prio"] = rank + np.random.default_rng(seed).random(length)[rid]
        eq, fills = pf.run_account(sub, paths, T, 10, np.random.default_rng(seed), "rank", ("E2",), t0=t0)
        ids = np.array([x[0] for x in fills], dtype=int)
        alloc = np.array([x[2] for x in fills], dtype=float)
        if len(ids):
            assert abs(eq[-1] - 1.0 - alloc @ (final[ids] - 1.0)) < 1e-9
            invested = r17.exposure(eq, ids, alloc, e, ex, closed, zeros, zeros, (1.0, 0.0, 0.0), final)
        else:
            invested = np.zeros(T)
        for seg, lo, hi, a, z in spans:
            entered = ids[(e[ids] >= lo) & (e[ids] < hi)] if len(ids) else ids
            sold = ids[(ex[ids] >= lo) & (ex[ids] < hi) & closed[ids]] if len(ids) else ids
            rows.append(dict(
                pool=pool, variant=variant, segment=seg, seed=seed,
                **pf.seg_metrics(eq, dates, a, z),
                entries=int(len(entered)),
                reentries=int(is_re[entered].sum()) if len(entered) else 0,
                early_exits=int(is_early[sold].sum()) if len(sold) else 0,
                win=float(100.0 * (final[sold] > 1.0).mean()) if len(sold) else np.nan,
                gt50=int((final[sold] >= 1.50).sum()) if len(sold) else 0,
                invested=float(invested[lo:hi].mean()),
            ))
    df = pd.DataFrame(rows)
    if variant == "base":
        if pool in MAIN_POOLS:
            ref = pd.read_csv(r17.OUT / "seeds.csv")
            ref = ref[(ref.pool == pool) & (ref.variant == "full") & ref.segment.isin(df.segment)]
            cols = ["cagr", "mdd", "sharpe", "entries", "invested"]
            a1 = df.set_index(["segment", "seed"]).sort_index()[cols]
            a2 = ref.set_index(["segment", "seed"]).sort_index()[cols]
            pd.testing.assert_frame_equal(a1, a2, check_exact=False, rtol=0, atol=1e-6)
        else:
            ref = pd.read_csv(r12.OUT / "paired.csv")
            ref = ref[(ref.variant == "all_T15") & ref.segment.isin(df.segment)]
            a1 = df.set_index(["segment", "seed"]).sort_index()[["cagr", "mdd", "sharpe"]]
            a2 = ref.set_index(["segment", "seed"]).sort_index()[["cagr", "mdd", "sharpe"]]
            pd.testing.assert_frame_equal(a1, a2, check_exact=False, rtol=0, atol=1e-6)
    df.to_pickle(CACHE / f"sim_{key}_{pool}_{variant}.pkl")
    return task


TASKS = [(key, pool, v) for key, *_ in pf.ACCOUNTS for pool in POOLS for v in VARIANTS]


def account_decision(group):
    a = group.set_index("segment")
    return bool(a.loc[FULL, "gain"] > 1e-8
                and a.loc[FULL, "risk"] >= -1e-8
                and a.loc[["2017-23", "2024-26"], "gain"].min() >= -1e-8)


def summarize_accounts(data):
    rows, paired_rows = [], []
    for (pool, segment), g_sub in data.groupby(["pool", "segment"], sort=False):
        table = {k: x.set_index("seed").sort_index() for k, x in g_sub.groupby("variant", sort=False)}
        base = table["base"]
        for v in VARIANTS:
            x = table[v]
            assert len(x) == r17.N and x.index.is_unique
            gain = x.cagr - base.cagr
            risk = x.mdd - base.mdd
            med = x.median(numeric_only=True).to_dict()
            rows.append(dict(
                pool=pool, segment=segment, variant=v, title=VARIANT_NAMES[v],
                **med,
                gain=float(gain.median()),
                risk=float(risk.median()),
                sharpe_diff=float((x.sharpe - base.sharpe).median()),
                beat=float(100.0 * (gain > 1e-8).mean()),
                p05=float(gain.quantile(0.05)),
                p95=float(gain.quantile(0.95)),
            ))
            if v in ("S_reclaim", "S_mid3_re"):
                parent_code = "E_mid3" if v == "S_mid3_re" else None
                if parent_code:
                    ref = table[parent_code]
                    dg = x.cagr - ref.cagr
                    paired_rows.append(dict(
                        pool=pool, segment=segment, variant=v, parent=parent_code,
                        gain=float(dg.median()), risk=float((x.mdd - ref.mdd).median()),
                        beat=float(100.0 * (dg > 1e-8).mean()),
                    ))
    acc = pd.DataFrame(rows)
    verdicts = []
    for (pool, v), g_sub in acc[acc.variant != "base"].groupby(["pool", "variant"], sort=False):
        idx = g_sub.set_index("segment")
        verdicts.append(dict(
            pool=pool, variant=v, title=VARIANT_NAMES[v],
            cagr_2017_26=idx.loc[FULL, "cagr"],
            mdd_2017_26=idx.loc[FULL, "mdd"],
            sharpe_2017_26=idx.loc[FULL, "sharpe"],
            gain_2012_16=idx.loc["2012-16", "gain"],
            gain_2017_23=idx.loc["2017-23", "gain"],
            gain_2024_26=idx.loc["2024-26", "gain"],
            gain_2017_26=idx.loc[FULL, "gain"],
            risk_2017_26=idx.loc[FULL, "risk"],
            beat_2017_26=idx.loc[FULL, "beat"],
            entries_2017_26=idx.loc[FULL, "entries"],
            reentries_2017_26=idx.loc[FULL, "reentries"],
            passed=account_decision(g_sub),
        ))
    verdict_df = pd.DataFrame(verdicts)

    # Also compare S_reclaim directly against Round 18 D (WD/LD) on week and day pools
    for pool in MAIN_POOLS:
        r18_acc = pd.read_csv(r18.OUT / "seeds.csv")
        d_code = r18.MAIN[pool] + "D"
        ref_d = r18_acc[(r18_acc.pool == pool) & (r18_acc.variant == d_code)]
        cur_s = data[(data.pool == pool) & (data.variant == "S_reclaim")]
        for seg in SEGS:
            a = cur_s[cur_s.segment == seg].set_index("seed").sort_index()
            b_ref = ref_d[ref_d.segment == seg].set_index("seed").sort_index()
            dg = a.cagr - b_ref.cagr
            paired_rows.append(dict(
                pool=pool, segment=seg, variant="S_reclaim", parent=f"R18_{d_code}",
                gain=float(dg.median()), risk=float((a.mdd - b_ref.mdd).median()),
                beat=float(100.0 * (dg > 1e-8).mean()),
            ))

    adopt_rows = []
    piv = verdict_df.pivot(index="variant", columns="pool", values="passed")
    gain_all = verdict_df[verdict_df.pool == "all"].set_index("variant")["gain_2017_26"]
    for v in VARIANTS[1:]:
        both_main = bool(piv.loc[v, "week"] and piv.loc[v, "day"])
        extra_ok = True if v not in ("P_ctrl", "F_ctrl", "S_reclaim") else bool(gain_all.loc[v] > 1e-8)
        adopt_rows.append(dict(variant=v, title=VARIANT_NAMES[v],
                               week_passed=bool(piv.loc[v, "week"]),
                               day_passed=bool(piv.loc[v, "day"]),
                               all_gain_pos=bool(gain_all.loc[v] > 1e-8),
                               adopt=bool(both_main and extra_ok)))

    save(acc, "accounts")
    save(verdict_df, "account_verdict")
    save(pd.DataFrame(paired_rows), "buyback_paired")
    adopt_df = pd.DataFrame(adopt_rows)
    save(adopt_df, "adopt")
    save(data, "seeds")
    return acc, verdict_df, adopt_df


def run(workers=6):
    CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    packs = []
    calendar = pd.DatetimeIndex([])
    for source in pf.ACCOUNTS:
        b = pd.read_pickle(r17.r16.CACHE / (source[1] + ".pkl"))
        calendar = calendar.union(b.index)
        pack = prepare(source)
        pd.to_pickle(pack, CACHE / (source[0] + "_meta.pkl"))
        packs.append(pack)
    episodes = pd.concat([p[0] for p in packs], ignore_index=True)
    coverage = pd.concat([p[1] for p in packs], ignore_index=True)
    save(coverage, "coverage")
    ev_verdict = events_report(episodes, calendar)

    with ProcessPoolExecutor(max_workers=workers) as ex:
        for n, task in enumerate(ex.map(simulate, TASKS), 1):
            if n % 12 == 0 or n == len(TASKS):
                print("accounts", n, "/", len(TASKS), task, flush=True)

    pieces = [pd.read_pickle(CACHE / f"sim_{key}_{pool}_{v}.pkl") for key, pool, v in TASKS]
    _, acc_verdict, adopt_df = summarize_accounts(pd.concat(pieces, ignore_index=True))
    print("=== Event Verdicts (passed or |t|>=2) ===")
    print(ev_verdict[ev_verdict.passed | (ev_verdict.nw_t.abs() >= 2.0)].to_string(index=False))
    print("=== Account Verdicts ===")
    print(acc_verdict[["pool", "variant", "cagr_2017_26", "mdd_2017_26",
                       "gain_2017_23", "gain_2024_26", "gain_2017_26", "risk_2017_26",
                       "beat_2017_26", "reentries_2017_26", "passed"]].round(2).to_string(index=False))
    print("=== Formal Adoption Check ===")
    print(adopt_df.to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=6)
    run(parser.parse_args().workers)
