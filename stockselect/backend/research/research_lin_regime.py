"""強哥選股研究第六輪：大盤止跌／去槓桿總開關、破底翻（Spring）與週線雙底檢驗。

只讀本機快取與指數檔，不改正式選股策略。檢驗三個核心問題：
1. 個股「破底翻」（跌破前低後迅速站回、或再站上下降趨勢線）能否補齊力旺、萊德、立端等買點且具跨期超額報酬？
2. 改用「週線級別 W 底」是否優於日線 3 根確認的 W 底？
3. 大盤總開關（加權年線向上、全市場融資去槓桿、大盤自身止跌收漲／不再破低）能否過濾 2015、2022、2026/08 空頭延續段，
   並與順勢「AI 硬體週線突破＋大盤季線」組成雙引擎分工？
"""
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_ai as ai
import research_lin_growth as g
import research_lin_neck as n
import research_lin_neck_data as data

OUT = Path(__file__).resolve().parents[1] / "research" / "lin_regime"
TWSE_CSV = data.INDEX_DIR / "TWSE.csv"


def load_twse():
    if TWSE_CSV.exists():
        return pd.read_csv(TWSE_CSV, parse_dates=["date"]).set_index("date").price.sort_index()
    fallback = Path(__file__).resolve().parents[1] / "research" / "lin_barek_twse.csv"
    return pd.read_csv(fallback, parse_dates=["day"]).set_index("day").close.sort_index()


def market_regime_table(b, s, twse=None):
    """建立無前視的大盤位置、止跌狀態與全市場配對融資指數。"""
    dates = b.c.index
    liquid = b.amt.rolling(20).mean() >= 20e6
    ret = b.c.pct_change(fill_method=None).where(liquid.shift(1, fill_value=False))
    eq = (1 + ret.mean(axis=1).fillna(0)).cumprod()
    tw = (twse if twse is not None else load_twse()).reindex(dates).ffill()

    # 融資：單日缺快照最多補 3 日，並僅用前後皆有值的同批股票計算日變動率再累乘，消除樣本跳動
    if "m_bal" in s:
        mb = pd.DataFrame(s["m_bal"], index=dates, columns=b.c.columns).ffill(limit=3)

        def matched_chg(k):
            prev = mb.shift(k)
            ok = mb.notna() & prev.notna()
            num = mb.where(ok).sum(axis=1)
            den = prev.where(ok).sum(axis=1)
            return pd.Series(np.where(den > 0, num / den - 1, np.nan), index=dates)

        m_chg5 = matched_chg(5)
        m_chg20 = matched_chg(20)
        m_idx = (1 + matched_chg(1).fillna(0.0)).cumprod()
        m_dd60 = m_idx / m_idx.rolling(60, min_periods=20).max() - 1
    else:
        nan_s = pd.Series(np.nan, index=dates)
        m_chg5 = m_chg20 = m_dd60 = nan_s

    tw_ma60 = tw.rolling(60, min_periods=40).mean()
    tw_ma240 = tw.rolling(240, min_periods=200).mean()
    age10 = eq.rolling(10).apply(lambda w: 9 - int(np.argmin(w)), raw=True)
    eq_up = eq > eq.shift(1)

    return pd.DataFrame(dict(
        eq_idx=eq,
        mkt_dd=eq / eq.rolling(60).max() - 1,
        tw=tw,
        tw_dd=tw / tw.rolling(60).max() - 1,
        tw_above60=tw > tw_ma60,
        tw_above240=tw > tw_ma240,
        tw_ma240_up=tw_ma240 > tw_ma240.shift(20),
        eq_up=eq_up,
        eq_age2_up=(age10 >= 2) & eq_up,
        eq_age3_up=(age10 >= 3) & eq_up,
        eq_above5=eq > eq.rolling(5).mean(),
        eq_above10=eq > eq.rolling(10).mean(),
        eq_above20=eq > eq.rolling(20).mean(),
        eq_above60=eq > eq.rolling(60).mean(),
        m_chg5=m_chg5,
        m_chg20=m_chg20,
        m_dd60=m_dd60,
    ), index=dates)


def defer_to_up_day(ev, eq_up, low, dates, max_wait=5):
    """大盤收黑日的訊號不當日進場，改等 max_wait 個交易日內第一個「大盤收漲日」收盤後、隔日開盤進場。

    等待期間（含進場判斷日）個股最低價跌破右腳 L2 即放棄；超過 max_wait 日仍無收漲日也放棄。
    只用判斷日（含）以前的資料。回傳全部事件：i0 為原訊號日，entered 標示是否成交，
    成交者的 i／day 改為新的判斷日；當日已收漲的訊號維持原日（waited = 0）。
    """
    up = np.asarray(eq_up, dtype=bool)
    T = len(up)
    new_i, waited = [], []
    for i, j, L2 in zip(ev.i.to_numpy(), ev.j.to_numpy(), ev.L2.to_numpy()):
        k_hit = -1
        if up[i]:
            k_hit = i
        else:
            for k in range(i + 1, min(T, i + max_wait + 1)):
                if low[k, j] < L2:
                    break
                if up[k]:
                    k_hit = k
                    break
        new_i.append(k_hit)
        waited.append(k_hit - i if k_hit >= 0 else -1)
    out = ev.copy()
    out["i0"] = out.i
    out["entered"] = np.asarray(new_i) >= 0
    out["waited"] = waited
    out["i"] = np.where(out.entered, new_i, out.i0)
    out["day0"] = dates[out.i0.to_numpy()]
    out["day"] = dates[out.i.to_numpy()]
    return out


def spring_patterns(o, h, l, c, max_undercut=0.15, min_undercut=0.005, max_under_bars=20):
    """無前視的破底翻（Spring）偵測：
    左腳 L1 與 W 底同定義（60 日新低、前段跌幅 >= 20%），反彈 >= 8% 至 N 後跌破 L1*(1 - min_undercut)，
    於 max_under_bars 根內重新收盤站回 L1 之上（期間最低 L2 >= L1*(1 - max_undercut)）。
    """
    T = len(c)
    events = []
    used_breakdowns = set()
    for p1 in n.pivot_lows(l):
        if p1 < n.LOOKBACK or p1 + n.RIGHT >= T:
            continue
        L1 = l[p1]
        if np.isnan(L1) or L1 > np.nanmin(l[p1 - n.LOOKBACK:p1]):
            continue
        if np.isnan(h[p1 - n.LOOKBACK:p1]).all():
            continue
        pk = p1 - n.LOOKBACK + int(np.nanargmax(h[p1 - n.LOOKBACK:p1]))
        P = h[pk]
        if P / L1 - 1 < n.DROP:
            continue
        hi_lim = min(T, p1 + n.SPAN[1] + 1)
        under = np.flatnonzero(l[p1 + 1:hi_lim] < L1 * (1 - min_undercut))
        if not len(under):
            continue
        d = p1 + 1 + int(under[0])
        if d - p1 < n.SPAN[0] or d in used_breakdowns:
            continue
        pn = p1 + 1 + int(np.nanargmax(h[p1 + 1:d]))
        N = h[pn]
        if N / L1 - 1 < n.HEIGHT:
            continue
        end_r = min(T, d + max_under_bars + 1)
        r = None
        for t in range(d, end_r):
            if l[t] < L1 * (1 - max_undercut):
                break
            if c[t] > L1:
                r = t
                break
        if r is None:
            continue
        used_breakdowns.add(d)
        p2 = d + int(np.nanargmin(l[d:r + 1]))
        L2 = l[p2]
        stop = min(T, r + 60)
        brk_l2 = np.flatnonzero(l[r + 1:stop] < L2)
        invalid = (r + 1 + int(brk_l2[0])) if len(brk_l2) else stop
        up_n = np.flatnonzero(c[r:invalid] > N)
        brk_n = (r + int(up_n[0])) if len(up_n) else None
        pre = brk_n if brk_n is not None else invalid

        ev = {}
        if c[r] < N:
            ev["spring_reclaim"] = r
        slope = (N - P) / (pn - pk) if pn > pk else 0.0
        if slope < 0 and pre > r:
            ks = np.arange(r, pre)
            line = N + (ks - pn) * slope
            hit = np.flatnonzero(c[ks] > line)
            if len(hit):
                ev["spring_trend"] = int(ks[hit[0]])
        if brk_n is not None:
            ev["spring_break"] = brk_n
        events.append((p1, pn, p2, r, pk, L1, N, L2, P, ev))
    return events


def detect_springs(b, y, y3, start, stop=None, chips=None, max_undercut=0.15):
    dates, ids = b.c.index, b.c.columns
    O, H, L, C = (b[k].to_numpy() for k in "ohlc")
    liquid = (b.amt.rolling(20).mean() >= 20e6).to_numpy()
    first = dates.searchsorted(pd.Timestamp(start))
    last = len(dates) if stop is None else dates.searchsorted(pd.Timestamp(stop))
    rows = []
    for j in range(len(ids)):
        if np.isnan(C[:, j]).all():
            continue
        for p1, pn, p2, r, pk, L1, N, L2, P, ev in spring_patterns(O[:, j], H[:, j], L[:, j], C[:, j], max_undercut=max_undercut):
            for kind, i in ev.items():
                if first <= i < last and liquid[i, j]:
                    rows.append((kind, i, j, p1, pn, p2, L1, N, L2))
    t = pd.DataFrame(rows, columns="kind i j p1 pn p2 L1 neck L2".split())
    t = t.astype({k: "int64" for k in ("i", "j", "p1", "pn", "p2")})   # 無訊號時避免 object 欄無法索引日期
    t = t.sort_values(["kind", "i", "j"]).drop_duplicates(["kind", "i", "j"]).reset_index(drop=True)
    t["day"] = dates[t.i]
    t["stock"] = ids[t.j]
    t["yoy"] = y[t.i, t.j]
    t["yoy3"] = y3[t.i, t.j]
    t["growth"] = (t.yoy > 0) & (t.yoy3 >= 20)
    if chips is not None and "f_net" in chips:
        t = n.attach_chips(t, chips)
    return t


def detect_weekly_w(b, start, stop=None, tol=0.0):
    """已完成週 K（W-FRI）上的 W 底偵測，無前視，以該週最後交易日為訊號日、隔週首交易日開盤進。"""
    dates, ids = b.c.index, b.c.columns
    wk_o = b.o.resample("W-FRI").first()
    wk_h = b.h.resample("W-FRI").max()
    wk_l = b.l.resample("W-FRI").min()
    wk_c = b.c.resample("W-FRI").last()
    day_idx = pd.Series(np.arange(len(dates)), index=dates).resample("W-FRI").last().dropna().astype(int)
    valid_wks = day_idx.index
    O, H, L, C = (x.reindex(valid_wks).to_numpy() for x in (wk_o, wk_h, wk_l, wk_c))
    d_map = day_idx.to_numpy()
    liquid = (b.amt.rolling(20).mean() >= 20e6).to_numpy()
    first = dates.searchsorted(pd.Timestamp(start))
    last = len(dates) if stop is None else dates.searchsorted(pd.Timestamp(stop))

    saved = (n.LEFT, n.RIGHT, n.SPAN, n.LOOKBACK, n.DROP, n.HEIGHT, n.TOL, n.LIFE)
    n.LEFT, n.RIGHT, n.SPAN, n.LOOKBACK, n.DROP, n.HEIGHT, n.TOL, n.LIFE = 4, 2, (4, 52), 26, 0.20, 0.10, tol, 52
    try:
        rows = []
        for j in range(len(ids)):
            if np.isnan(C[:, j]).all():
                continue
            for pat in n.w_patterns(H[:, j], L[:, j], C[:, j]):
                ev, _, _ = n.scan_events(O[:, j], H[:, j], L[:, j], C[:, j], None, pat)
                for kind, wi in ev.items():
                    di = int(d_map[wi])
                    if first <= di < last and liquid[di, j]:
                        rows.append((kind, di, j))
    finally:
        n.LEFT, n.RIGHT, n.SPAN, n.LOOKBACK, n.DROP, n.HEIGHT, n.TOL, n.LIFE = saved
    t = (pd.DataFrame(rows, columns=["kind", "i", "j"]).astype({"i": "int64", "j": "int64"})
         .sort_values(["kind", "i", "j"]).drop_duplicates(["kind", "i", "j"]).reset_index(drop=True))
    t["day"] = dates[t.i]
    t["stock"] = ids[t.j]
    return t


DEFER_WAITS = (3, 5, 10)


def run_regime_switches(twse):
    """檢驗大盤回檔逾一成＋右腳不破前低＋站上趨勢線下，各種大盤總開關的效果與段落拆解。

    另測「大盤收黑日的訊號延後至收漲日進場」（defer_to_up_day），回答收黑日訊號該跳過還是等待。
    """
    frames, def_frames = [], []
    for lbl, start, stop in [("old", "2012-01-01", "2017-01-01"), ("new", "2017-01-01", None)]:
        b, s = data.load(lbl)
        mt = market_regime_table(b, s, twse)
        arrays = g.market_arrays(b)
        ev = n.detect(b, s["y"], s["y3"], start, stop, chips=s)
        ev = ev[ev.kind == "trend"].copy()
        for col in mt.columns:
            ev[col] = mt[col].to_numpy()[ev.i]
        b60 = n.benchmark(b, arrays, 60)
        for rname in ("60d", "60d_20_20"):
            tt = g.trade_table(ev, arrays, b.c.index, g.EXITS[rname], len(b.c))
            if rname == "60d":
                tt["excess"] = tt.net - b60.reindex(tt.day).to_numpy()
            tt["rule"] = rname
            frames.append(tt)
        low = b.l.to_numpy()
        for w in DEFER_WAITS:
            dv = defer_to_up_day(ev[ev.mkt_dd <= -0.10], mt.eq_up.to_numpy(), low, b.c.index, w)
            dv["wait"] = w
            gone = dv[~dv.entered].copy()
            for rname in ("60d", "60d_20_20"):
                tt = g.trade_table(dv[dv.entered], arrays, b.c.index, g.EXITS[rname], len(b.c))
                if rname == "60d":
                    tt["excess"] = tt.net - b60.reindex(tt.day).to_numpy()
                tt["rule"] = rname
                def_frames.append(tt)
                def_frames.append(gone.assign(rule=rname))
    tr = pd.concat(frames, ignore_index=True)
    dr = pd.concat(def_frames, ignore_index=True)

    switches = [
        ("base", "原規則（大盤回檔逾一成）", lambda x: x.mkt_dd <= -0.10),
        ("eq_up", "大盤當日止跌收漲", lambda x: (x.mkt_dd <= -0.10) & x.eq_up),
        ("eq_down", "大盤當日仍在下跌", lambda x: (x.mkt_dd <= -0.10) & ~x.eq_up),
        ("eq_age2_up", "大盤10日低已過≥2天＋收漲", lambda x: (x.mkt_dd <= -0.10) & x.eq_age2_up),
        ("eq_above5", "大盤站上5日均線", lambda x: (x.mkt_dd <= -0.10) & x.eq_above5),
        ("eq_above10", "大盤站上10日均線", lambda x: (x.mkt_dd <= -0.10) & x.eq_above10),
        ("tw_ma240_up", "加權年線向上", lambda x: (x.mkt_dd <= -0.10) & x.tw_ma240_up),
        ("tw_ma240_down", "加權年線下彎", lambda x: (x.mkt_dd <= -0.10) & ~x.tw_ma240_up),
        ("m_dd60_5", "全市場融資自高點減≥5%", lambda x: (x.mkt_dd <= -0.10) & (x.m_dd60 <= -0.05)),
        ("m_chg20_3", "全市場融資近20日急減≥3%", lambda x: (x.mkt_dd <= -0.10) & (x.m_chg20 <= -0.03)),
    ]
    rows = []
    for rname in ("60d", "60d_20_20"):
        sub = tr[tr.rule == rname]
        for key, label, fn in switches:
            for period, a, z in n.PERIODS:
                p = sub[(sub.day >= a) & (sub.day < z) & fn(sub)].sort_values(["i", "j"], kind="stable")
                c = g.independent(p).dropna(subset=["net"])
                if c.empty:
                    continue
                has_ex = "excess" in c and c.excess.notna().any()
                w_ci, m_ci, ep = n.block_ci(c, "net")
                _, ex_ci, _ = n.block_ci(c, "excess") if has_ex else ([None, None], [None, None], 0)
                rows.append(dict(
                    rule=rname, switch=key, label=label, period=period,
                    n=len(c), episodes=ep,
                    win=round((c.net > 0).mean() * 100, 1), win_ci=w_ci,
                    mean=round(c.net.mean(), 2), median=round(c.net.median(), 2), mean_ci=m_ci,
                    excess=round(c.excess.mean(), 2) if has_ex else None,
                    excess_ci=ex_ci if has_ex else None,
                ))

    # 逐回檔段落拆解（60d_20_20，保留 >= 8 筆段落）
    sub_tp = tr[(tr.rule == "60d_20_20") & (tr.mkt_dd <= -0.10)]
    ep_parts = [g.independent(sub_tp[(sub_tp.day >= a) & (sub_tp.day < z)].sort_values(["i", "j"], kind="stable")).dropna(subset=["net"])
                for _, a, z in n.PERIODS]
    ep_df = pd.concat(ep_parts, ignore_index=True)
    ep_df["ep"] = n.episodes(ep_df.day).reindex(ep_df.day).to_numpy()
    # 收黑日訊號延後進場：期間依「原訊號日」切分，才能與當日進場的 eq_down 比較同一批訊號
    def_rows = []
    for rname in ("60d", "60d_20_20"):
        for w in DEFER_WAITS:
            sub = dr[(dr.rule == rname) & (dr.wait == w)]
            for key, label, fn in [
                ("down_defer", f"收黑日訊號改等{w}日內收漲日進場", lambda x: ~x.eq_up),
                ("wait_policy", f"收漲日當日進＋收黑日等{w}日內收漲日", lambda x: x.eq_up | ~x.eq_up),
            ]:
                for period, a, z in n.PERIODS:
                    pool = sub[(sub.day0 >= a) & (sub.day0 < z) & fn(sub)]
                    if pool.empty:
                        continue
                    c = g.independent(pool[pool.entered].sort_values(["i", "j"], kind="stable")).dropna(subset=["net"])
                    if c.empty:
                        continue
                    has_ex = "excess" in c and c.excess.notna().any()
                    w_ci, m_ci, ep = n.block_ci(c, "net")
                    def_rows.append(dict(
                        rule=rname, wait=w, variant=key, label=label, period=period,
                        signals=len(pool), entered_pct=round(pool.entered.mean() * 100, 1),
                        mean_wait=round(pool[pool.entered].waited.mean(), 2),
                        n=len(c), episodes=ep,
                        win=round((c.net > 0).mean() * 100, 1), win_ci=w_ci,
                        mean=round(c.net.mean(), 2), median=round(c.net.median(), 2), mean_ci=m_ci,
                        excess=round(c.excess.mean(), 2) if has_ex else None,
                    ))

    dd5 = dr[(dr.rule == "60d_20_20") & (dr.wait == 5) & ~dr.eq_up]
    ep_rows = []
    for _, grp in ep_df.groupby("ep"):
        if len(grp) < 8:
            continue
        d0, d1 = grp.day.min(), grp.day.max()
        span = d0.strftime("%Y/%m") if d0.strftime("%Y/%m") == d1.strftime("%Y/%m") else f"{d0.strftime('%Y/%m')}–{d1.strftime('%m')}"
        up_g, dn_g = grp[grp.eq_up], grp[~grp.eq_up]
        a2_g = grp[grp.eq_age2_up]
        ma_g = grp[grp.tw_ma240_up]
        pool = dd5[(dd5.day0 >= d0) & (dd5.day0 <= d1)]
        df_g = g.independent(pool[pool.entered].sort_values(["i", "j"], kind="stable")).dropna(subset=["net"])
        ep_rows.append(dict(
            defer_signals=len(pool), defer_gone=int((~pool.entered).sum()),
            defer_n=len(df_g), defer_win=round((df_g.net > 0).mean() * 100, 1) if len(df_g) else None,
            defer_mean=round(df_g.net.mean(), 1) if len(df_g) else None,
            span=span, start=str(d0.date()), end=str(d1.date()),
            n=len(grp), win=round((grp.net > 0).mean() * 100, 1), mean=round(grp.net.mean(), 1),
            up_n=len(up_g), up_win=round((up_g.net > 0).mean() * 100, 1) if len(up_g) else None,
            up_mean=round(up_g.net.mean(), 1) if len(up_g) else None,
            dn_n=len(dn_g), dn_win=round((dn_g.net > 0).mean() * 100, 1) if len(dn_g) else None,
            dn_mean=round(dn_g.net.mean(), 1) if len(dn_g) else None,
            age2_n=len(a2_g), age2_win=round((a2_g.net > 0).mean() * 100, 1) if len(a2_g) else None,
            ma240_n=len(ma_g), ma240_win=round((ma_g.net > 0).mean() * 100, 1) if len(ma_g) else None,
        ))
    ep_out = pd.DataFrame(ep_rows)
    lead = [c for c in ep_out.columns if not c.startswith("defer_")]
    return pd.DataFrame(rows), ep_out[lead + [c for c in ep_out.columns if c.startswith("defer_")]], pd.DataFrame(def_rows)


def run_springs_and_weekly(twse):
    """破底翻與週線級別 W 底三期回測，並輸出近期個案對照。"""
    sp_frames, wk_frames = [], []
    for lbl, start, stop in [("old", "2012-01-01", "2017-01-01"), ("new", "2017-01-01", None)]:
        b, s = data.load(lbl)
        mt = market_regime_table(b, s, twse)
        arrays = g.market_arrays(b)
        b60 = n.benchmark(b, arrays, 60)

        ev_sp = detect_springs(b, s["y"], s["y3"], start, stop, chips=s)
        ev_sp["mkt_dd"] = mt["mkt_dd"].to_numpy()[ev_sp.i]
        ev_sp["eq_up"] = mt["eq_up"].to_numpy()[ev_sp.i]
        t_sp = g.trade_table(ev_sp, arrays, b.c.index, g.EXITS["60d"], len(b.c))
        t_sp["excess"] = t_sp.net - b60.reindex(t_sp.day).to_numpy()
        sp_frames.append(t_sp)

        ev_wk = detect_weekly_w(b, start, stop, tol=0.0)
        ev_wk["mkt_dd"] = mt["mkt_dd"].to_numpy()[ev_wk.i]
        t_wk = g.trade_table(ev_wk, arrays, b.c.index, g.EXITS["60d"], len(b.c))
        t_wk["excess"] = t_wk.net - b60.reindex(t_wk.day).to_numpy()
        wk_frames.append(t_wk)

    sp_all = pd.concat(sp_frames, ignore_index=True)
    sp_rows = []
    conds = [
        ("all", lambda x: x.index == x.index),
        ("pullback", lambda x: x.mkt_dd <= -0.10),
        ("pullback_eq_up", lambda x: (x.mkt_dd <= -0.10) & x.eq_up),
        ("pullback_growth", lambda x: (x.mkt_dd <= -0.10) & x.growth),
        ("pullback_fm20", lambda x: (x.mkt_dd <= -0.10) & x.fm20),
    ]
    for kind in ("spring_reclaim", "spring_trend", "spring_break"):
        sub = sp_all[sp_all.kind == kind]
        for cname, cfn in conds:
            for period, a, z in n.PERIODS:
                p = sub[(sub.day >= a) & (sub.day < z) & cfn(sub)].sort_values(["i", "j"], kind="stable")
                c = g.independent(p).dropna(subset=["net"])
                if c.empty:
                    continue
                sp_rows.append(dict(
                    kind=kind, filter=cname, period=period, n=len(c),
                    win=round((c.net > 0).mean() * 100, 1),
                    mean=round(c.net.mean(), 2),
                    excess=round(c.excess.mean(), 2),
                ))

    wk_all = pd.concat(wk_frames, ignore_index=True)
    wk_rows = []
    for kind in ("confirm", "trend", "break"):
        sub = wk_all[wk_all.kind == kind]
        for cname, cfn in [("all", lambda x: x.index == x.index), ("pullback", lambda x: x.mkt_dd <= -0.10)]:
            for period, a, z in n.PERIODS:
                p = sub[(sub.day >= a) & (sub.day < z) & cfn(sub)].sort_values(["i", "j"], kind="stable")
                c = g.independent(p).dropna(subset=["net"])
                if c.empty:
                    continue
                wk_rows.append(dict(
                    kind="weekly_" + kind, filter=cname, period=period, n=len(c),
                    win=round((c.net > 0).mean() * 100, 1),
                    mean=round(c.net.mean(), 2),
                    excess=round(c.excess.mean(), 2),
                ))

    # 近期直播提及個案在破底翻偵測器的命中紀錄
    b_new, s_new = data.load("new")
    dts, ids = b_new.c.index, b_new.c.columns
    names = dict(zip(ids, s_new["name"])) if "name" in s_new else {}
    case_rows = []
    for sid in ("3529", "7717", "6245", "6173", "3661"):
        j = ids.get_loc(sid)
        o, h, l, c = (b_new[k].iloc[:, j].to_numpy() for k in "ohlc")
        pats = [x for x in spring_patterns(o, h, l, c, max_undercut=0.20) if dts[x[3]] >= pd.Timestamp("2026-10-01")]
        if not pats:
            case_rows.append(dict(stock=sid, name=names.get(sid, sid), matched=False))
        for p1, pn, p2, r, pk, L1, N, L2, P, ev in pats:
            case_rows.append(dict(
                stock=sid, name=names.get(sid, sid), matched=True,
                left_day=str(dts[p1].date()), L1=round(float(L1), 2),
                neck_day=str(dts[pn].date()), neck=round(float(N), 2),
                undercut_day=str(dts[p2].date()), L2=round(float(L2), 2),
                undercut_pct=round((L2 / L1 - 1) * 100, 2),
                reclaim_day=str(dts[ev["spring_reclaim"]].date()) if "spring_reclaim" in ev else None,
                trend_day=str(dts[ev["spring_trend"]].date()) if "spring_trend" in ev else None,
                break_day=str(dts[ev["spring_break"]].date()) if "spring_break" in ev else None,
            ))
    return pd.DataFrame(sp_rows), pd.DataFrame(wk_rows), pd.DataFrame(case_rows)


def run_ai_weekly_regime(twse):
    """檢驗順勢規則（AI 硬體核心 9 題材＋週四突破 12 週高＋營收成長）加上大盤季線／回檔開關。"""
    full_m, _, _ = ai.load_l3_themes()
    ai9_ids = set().union(*(full_m[c] for c in ai.AI_HARDWARE_9))
    ind = g.read_csv(g.DATA, "sector").set_index("stock_id").industry
    rows = []
    for lbl, start_y, periods in [("old", 2012, [("2012-16", "2012", "2017")]),
                                  ("new", 2017, [("2017-23", "2017", "2024"), ("2024-26", "2024", "2027")])]:
        b, s = data.load(lbl)
        folder = g.DATA / "early" if lbl == "old" else g.DATA
        growth = g.growth_table(g.read_csv(folder, "sales", ["revenue_month", "available_date"]))
        sigs = g.signals(b, ind, growth, start_year=start_y)
        sigs = sigs[(sigs.setup == "breakout") & sigs.stock.isin(ai9_ids) & (sigs.yoy > 0) & (sigs.yoy3 >= 20)].copy()
        mt = market_regime_table(b, s, twse)
        for col in ("mkt_dd", "eq_above60", "tw_above60", "tw_ma240_up"):
            sigs[col] = mt[col].to_numpy()[sigs.i]
        arrays = g.market_arrays(b)
        dts = b.c.index
        for period, a, z in periods:
            end_idx = dts.searchsorted(pd.Timestamp(z)) if z != "2027" else len(dts)
            tt = g.trade_table(sigs[(sigs.day >= a) & (sigs.day < z)], arrays, dts, g.EXITS["60d_20_20"], end_idx)
            for key, label, fn in [
                ("all", "無大盤濾網", lambda x: x.index == x.index),
                ("not_pullback", "大盤回檔未逾一成（順勢區）", lambda x: x.mkt_dd > -0.10),
                ("tw_above60", "加權指數站上季線", lambda x: x.tw_above60),
                ("eq_above60", "等權科技指數站上季線", lambda x: x.eq_above60),
                ("tw_ma240_up", "加權年線向上", lambda x: x.tw_ma240_up),
            ]:
                c = g.independent(tt[fn(tt)].sort_values(["i", "j"], kind="stable")).dropna(subset=["net"])
                rows.append(dict(
                    period=period, filter=key, label=label, n=len(c),
                    win=round((c.net > 0).mean() * 100, 1),
                    mean=round(c.net.mean(), 2),
                    median=round(c.net.median(), 2),
                ))
    return pd.DataFrame(rows)


def run_all():
    OUT.mkdir(parents=True, exist_ok=True)
    twse = load_twse()
    sw_df, ep_df, def_df = run_regime_switches(twse)
    sw_df.to_csv(OUT / "regime_switches.csv", index=False, encoding="utf-8-sig")
    ep_df.to_csv(OUT / "regime_episodes.csv", index=False, encoding="utf-8-sig")
    def_df.to_csv(OUT / "regime_defer.csv", index=False, encoding="utf-8-sig")
    sp_df, wk_df, case_df = run_springs_and_weekly(twse)
    sp_df.to_csv(OUT / "spring_summary.csv", index=False, encoding="utf-8-sig")
    wk_df.to_csv(OUT / "weekly_w_summary.csv", index=False, encoding="utf-8-sig")
    case_df.to_csv(OUT / "spring_cases.csv", index=False, encoding="utf-8-sig")
    ai_df = run_ai_weekly_regime(twse)
    ai_df.to_csv(OUT / "ai_regime_summary.csv", index=False, encoding="utf-8-sig")
    print("Saved all Round 6 outputs to", OUT, flush=True)


if __name__ == "__main__":
    run_all()
