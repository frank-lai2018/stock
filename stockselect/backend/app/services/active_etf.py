"""主動式 ETF：各檔概況、跨投信共識、每單位持股變化、對照投信買賣超和回測判讀。

資料來源和各項定義見 主動ETF追蹤設計.md。共識一律以「投信家數」計：同一家投信的兩檔 ETF 同時買，不算兩個獨立判斷；
而且只算規模占比 ≥ 1% 的投信（etf_issuer_share.major）。
"""
from collections import defaultdict
from statistics import median

from ..repositories import active_etf as repository
from ..repositories import stock as stocks
from .errors import ServiceError

BUY = ("new", "add")          # 主動買進（共識計數用）
SELL = ("exit", "cut")        # 主動賣出
BASKET_MIN = 4                # 持股籃主策略：≥4 家投信持有（backtest_etf_basket.py 的 basket4_m）
REL_WINDOW = 20               # 每單位持股變化的預設窗口（持股日）
REL_TOL = 0.10                # 每單位持股 ±10% 以上才算相對加重／減輕
LAG_DAYS, LAG_MIN_N = 40, 60  # 持股日對齊檢查：近 40 個持股日、至少 60 筆主動買賣才判斷


def _is_real(shares, weight):
    """真部位（非佔位股）：同 repository 的 _REAL，給已經查出來的列用。"""
    w = float(weight) if weight is not None else None
    return w is not None and (w >= 0.05 or (w >= 0.01 and float(shares or 0) > 1000))


def _issuers():
    """{投信: {"share": 規模占比, "major": 是否計入家數}}（etf_issuer_share：各 ETF 最新持股日的淨資產依投信加總）。"""
    return {r["issuer"]: {"share": float(r["share"] or 0), "major": bool(r["major"])}
            for r in repository.issuer_shares()}


def overview():
    funds = repository.funds()
    iss = _issuers()
    covered = [f for f in funds if f["adapter"]]
    for f in covered:
        f["major"] = iss.get(f["issuer"], {}).get("major", False)
    total = sum(float(f["aum"] or 0) for f in funds)
    cov = sum(float(f["aum"] or 0) for f in covered)
    dates = repository.flow_dates(60)
    return {
        "as_of": dates[0].isoformat() if dates else None,
        "dates": [d.isoformat() for d in dates],
        "coverage": {"n_covered": len(covered), "n_total": len(funds), "aum_covered": cov, "aum_total": total,
                     "pct": cov / total if total else None,
                     "issuers": sorted({f["issuer"] for f in covered}),
                     "issuer_share": sorted(({"issuer": k, **v} for k, v in iss.items()), key=lambda x: -x["share"]),
                     "min_share": 0.01, "basket_min": BASKET_MIN,
                     "uncovered": [{"etf_id": f["etf_id"], "name": f["name"], "issuer": f["issuer"]}
                                   for f in funds if not f["adapter"]]},
        "funds": covered,
    }


def consensus(date=None, days=1, side="buy", limit=50):
    ds = repository.flow_dates(days, date)
    if not ds:
        return {"dates": [], "rows": []}
    acts = BUY if side == "buy" else SELL
    rows = repository.consensus(ds, acts, BUY, SELL)
    key = "n_buy" if side == "buy" else "n_sell"
    sign = -1 if side == "buy" else 1
    # 窗口拉長時，同一檔可能有人加碼、有人減碼：只列「淨主動金額」方向一致的，避免淨買 148 億的股票出現在共識賣出
    rows = [r for r in rows if r[key] > 0 and sign * float(r["active_amount"] or 0) < 0]
    rows.sort(key=lambda r: (-r[key], sign * float(r["active_amount"] or 0)))
    return {"dates": [d.isoformat() for d in sorted(ds)], "side": side, "rows": rows[:limit]}


def _per_unit(etf_ids, until=None, window=REL_WINDOW):
    """各 ETF 近 window 個持股日的「每單位持股」變化（股數 ÷ 單位數，扣掉申購贖回）。
    期初股數換算到本日的股本基礎＝本日股數 − 期間 etf_flow 的實際買賣（d_shares 已扣配股、分割），不必另外找倍數。
      pu＝本日股數 ÷ 換算後期初股數 ÷ 單位數比例 − 1；excess＝本日股數 − 換算後期初股數 × 單位數比例
      （比「跟著申購贖回等比例增減」多買的股數）。status：new／exit／up（pu ≥ +10%）／down（≤ −10%）／flat。
    上市不滿 window 個持股日的 ETF 不算。回傳 {etf_id: {"t0", "t1", "units_ratio", "rows": {code: {...}}}}。"""
    by = defaultdict(list)
    for s in repository.unit_history(list(etf_ids), until):
        by[s["etf_id"]].append(s)
    win = {}
    for eid, ss in by.items():
        if len(ss) > window and ss[-1]["units"] and ss[-1 - window]["units"]:
            win[eid] = (ss[-1 - window]["as_of"], ss[-1]["as_of"],
                        float(ss[-1]["units"]) / float(ss[-1 - window]["units"]))
    if not win:
        return {}
    ids = list(win)
    t0s, t1s = [win[e][0] for e in ids], [win[e][1] for e in ids]
    hold = repository.window_holdings(ids, t0s, t1s)
    flows = repository.window_flows(ids, t0s, t1s)
    px = {(r["stock_id"], r["trade_date"]): float(r["close"])
          for r in repository.closes(sorted({h["code"] for h in hold}), sorted(set(t1s)))}
    start, end = defaultdict(dict), defaultdict(dict)
    for h in hold:
        (end if h["is_end"] else start)[h["etf_id"]][h["code"]] = (float(h["shares"]), _is_real(h["shares"], h["weight"]))
    dsum = {(f["etf_id"], f["stock_id"]): float(f["d"] or 0) for f in flows}
    out = {}
    for eid in ids:
        t0, t1, ku = win[eid]
        rows = {}
        for code in set(start[eid]) | set(end[eid]):
            sh1, real1 = end[eid].get(code, (0.0, False))
            real0 = start[eid].get(code, (0.0, False))[1]
            if not (real0 or real1):
                continue
            base = sh1 - dsum.get((eid, code), 0.0)              # 期初股數換算到本日的股本基礎
            if real1 and (not real0 or base <= 0):
                status, pu, excess = "new", None, sh1
            elif not real1:
                status, pu, excess = "exit", -1.0, -max(base, 0.0) * ku
            else:
                pu = sh1 / base / ku - 1
                status = "up" if pu >= REL_TOL else "down" if pu <= -REL_TOL else "flat"
                excess = sh1 - base * ku
            close = px.get((code, t1))
            rows[code] = {"status": status, "pu": pu, "excess": excess,
                          "excess_amount": excess * close if close else None}
        out[eid] = {"t0": t0, "t1": t1, "units_ratio": ku, "rows": rows}
    return out


def fund(etf_id, date):
    meta = repository.fund(etf_id.upper())
    if not meta:
        raise ServiceError(404, f"找不到主動式 ETF {etf_id}")
    m = meta[0]
    snaps = repository.fund_snapshots(m["etf_id"])
    if not snaps:
        return {**m, "as_of": None, "dates": [], "snapshot": None, "flows": [], "holdings": [], "futures": [],
                "history": [], "pu_window": REL_WINDOW, "pu_base": None}
    have = {s["as_of"] for s in snaps}
    d = date if date in have else snaps[-1]["as_of"]
    snap = next(s for s in snaps if s["as_of"] == d)
    flows = repository.fund_flows(m["etf_id"], d)
    holdings = repository.fund_holdings(m["etf_id"], d)
    pu = _per_unit([m["etf_id"]], until=d).get(m["etf_id"])
    for h in holdings:
        r = (pu or {}).get("rows", {}).get(h["stock_id"])
        h["pu"], h["pu_status"] = (r["pu"], r["status"]) if r else (None, None)
    futures = repository.fund_futures(m["etf_id"], d)
    return {**m, "as_of": d.isoformat(), "dates": [s["as_of"].isoformat() for s in reversed(snaps)][:120],
            "snapshot": snap, "flows": flows, "holdings": holdings, "futures": futures,
            "history": snaps[-250:], "pu_window": REL_WINDOW, "pu_base": pu["t0"].isoformat() if pu else None}


def stock(stock_id, days):
    sid = stock_id.upper()
    holders = repository.stock_holders(sid)
    iss = _issuers()
    for h in holders:
        h["real"] = _is_real(h["shares"], h["weight"])
        h["major"] = iss.get(h["issuer"], {}).get("major", False)
    holders = [h for h in holders if h["real"] or h["last_move"]]
    pu = _per_unit([h["etf_id"] for h in holders]) if holders else {}
    for h in holders:
        r = pu.get(h["etf_id"], {}).get("rows", {}).get(sid)
        h["pu"], h["pu_status"] = (r["pu"], r["status"]) if r else (None, None)
    total = sum(float(h["shares"] or 0) for h in holders if h["real"])
    n_major = len({h["issuer"] for h in holders if h["real"] and h["major"]})
    issued = repository.shares_issued(sid)
    ds = repository.snapshot_days(days)
    series = []
    if ds and holders:
        pts = repository.holding_history(sid, min(ds), [h["etf_id"] for h in holders])
        by = {}
        for p in pts:
            by.setdefault(p["etf_id"], {})[p["as_of"]] = float(p["shares"])
        dates = sorted(ds)
        for h in holders:
            got = by.get(h["etf_id"], {})
            series.append({"etf_id": h["etf_id"], "name": h["name"],
                           "points": [[d.isoformat(), got.get(d, 0.0)] for d in dates]})
    events = repository.stock_events(sid)
    fds = repository.flow_dates(20)
    vs_trust = repository.stock_vs_trust(sid, fds) if fds else []
    return {"stock_id": sid, "holders": holders, "total_shares": total,
            "n_issuers": n_major, "n_issuers_minor": len({h["issuer"] for h in holders if h["real"] and not h["major"]}),
            "n_etfs": sum(1 for h in holders if h["real"]), "basket_min": BASKET_MIN, "in_basket": n_major >= BASKET_MIN,
            "held_pct": total / float(issued[0]["shares_issued"]) if issued and total else None,
            "pu_window": REL_WINDOW, "series": series, "events": events, "vs_trust": vs_trust}


def relative(date, window, side, limit):
    issuer_of = {f["etf_id"]: f["issuer"] for f in repository.tracked_funds()}
    iss = _issuers()
    res = _per_unit(list(issuer_of), until=date, window=window)
    per = defaultdict(lambda: defaultdict(lambda: {"amt": 0.0, "up": False, "down": False}))
    detail = defaultdict(list)
    for eid, wd in res.items():
        issuer = issuer_of[eid]
        for code, r in wd["rows"].items():
            p = per[code][issuer]
            p["amt"] += r["excess_amount"] or 0.0
            p["up"] |= r["status"] in ("new", "up")
            p["down"] |= r["status"] in ("exit", "down")
            if r["status"] != "flat":
                detail[code].append({"etf_id": eid, "issuer": issuer, "major": iss.get(issuer, {}).get("major", False),
                                     "status": r["status"], "pu": r["pu"], "excess_amount": r["excess_amount"],
                                     "t0": wd["t0"].isoformat(), "t1": wd["t1"].isoformat()})
    want = "up" if side == "up" else "down"
    rows = []
    for code, by in per.items():
        n = {"up": 0, "down": 0, "up_minor": 0, "down_minor": 0}
        for issuer, p in by.items():
            tail = "" if iss.get(issuer, {}).get("major", False) else "_minor"
            if p["up"] and p["amt"] > 0:
                n["up" + tail] += 1
            if p["down"] and p["amt"] < 0:
                n["down" + tail] += 1
        amt = sum(p["amt"] for p in by.values())
        if not n[want] or (amt > 0) != (want == "up"):
            continue                                              # 淨方向要一致（同 consensus）
        rows.append({"stock_id": code, "n_up": n["up"], "n_up_minor": n["up_minor"], "n_down": n["down"],
                     "n_down_minor": n["down_minor"], "rel_amount": amt,
                     "detail": sorted(detail[code], key=lambda x: -abs(x["excess_amount"] or 0))})
    rows.sort(key=lambda r: (-r["n_" + want], -abs(r["rel_amount"])))
    rows = rows[:limit]
    info = stocks.profiles([r["stock_id"] for r in rows]) if rows else {}
    for r in rows:
        r["name"], r["industry"] = (info.get(r["stock_id"]) or {}).get("name"), (info.get(r["stock_id"]) or {}).get("industry")
    ends = [wd["t1"] for wd in res.values()]
    return {"as_of": max(ends).isoformat() if ends else None, "window": window, "side": side, "tol": REL_TOL,
            "n_funds": len(res), "n_funds_total": len(issuer_of), "rows": rows}


def _lag_check(since):
    """各 ETF 自 since 起的主動買賣方向 vs 投信買賣超：當天／前一天／後一天的一致率（依實際買賣金額加權）。
    持股日對齊的話當天最高；前後一天明顯比較高（+5 個百分點以上、而且至少 LAG_MIN_N 筆）就標 suspect。
    小基金的買賣占投信買賣超太小，一致率接近雜訊，所以不到 LAG_MIN_N 筆的不判斷。"""
    rows = repository.trust_agreement(since)
    for r in rows:
        same, other = r["same"], max(float(x) for x in (r["prev"] or 0, r["next"] or 0))
        r["suspect"] = r["n"] >= LAG_MIN_N and same is not None and other >= float(same) + 0.05
        r["enough"] = r["n"] >= LAG_MIN_N
    return rows


def vs_trust(date, top, days):
    ds = repository.flow_dates(days, date)
    if not ds:
        return {"as_of": None, "top": top, "rows": [], "series": [], "lag": []}
    by = defaultdict(list)
    for r in repository.top_trades(ds, top):
        tn = r["trust_net"]
        r["same"] = bool(tn) and (float(r["etf_shares"]) > 0) == (float(tn) > 0)
        r["share"] = float(r["etf_shares"]) / float(tn) if r["same"] else None
        by[r["trade_date"]].append(r)
    series = []
    for d in sorted(by):
        rs = [r for r in by[d] if r["trust_net"]]
        shares = [r["share"] for r in rs if r["share"] is not None]
        series.append({"date": d.isoformat(), "n": len(rs), "same": sum(1 for r in rs if r["same"]),
                       "median_share": median(shares) if shares else None})
    return {"as_of": ds[0].isoformat(), "top": top, "rows": by.get(ds[0], []), "series": series,
            "lag_days": LAG_DAYS, "lag_since": ds[min(len(ds), LAG_DAYS) - 1].isoformat(), "lag_min_n": LAG_MIN_N,
            "lag": _lag_check(ds[min(len(ds), LAG_DAYS) - 1])}


_SIGNAL_ORDER = ["basket", "buy2", "buy1", "new", "sell2", "sell1", "exit"]
COST = 0.006                  # 來回成本（手續費＋證交稅）：超額要大過它才有實用價值


def _verdict(r):
    """判讀：往預期方向超過成本、|t|≥2、六成以上月份同方向 → effective；明顯反方向 → reverse；其餘 none。"""
    x = r["avg_excess_mkt"] if r["signal"] == "basket" else r["avg_excess_basket"]
    if x is None or r["t_stat"] is None:
        return "none"
    sign = r["sign"] or 1
    dx, dt = sign * float(x), sign * float(r["t_stat"])
    ok = r["months_ok"] / r["months"] if r["months"] else 0
    if dx >= COST and dt >= 2 and ok >= 0.6:
        return "effective"
    if dx <= -COST and dt <= -2:
        return "reverse"
    return "none"


def backtest():
    rows = repository.signal_backtests()
    if rows is None:
        return {"computed_at": None, "cost": COST, "rows": []}
    for r in rows:
        sign = r["sign"] or 1
        win = float(r["win_excess_basket"]) if r["win_excess_basket"] is not None else None
        r["hit"] = None if win is None else (win if sign > 0 else 1 - win)
        r["months_ok"] = (r["month_pos"] if sign > 0 else (r["months"] or 0) - (r["month_pos"] or 0)) \
            if r["months"] is not None else None
        r["verdict"] = _verdict(r)
    rows.sort(key=lambda r: (_SIGNAL_ORDER.index(r["signal"]) if r["signal"] in _SIGNAL_ORDER else 99, r["horizon"]))
    return {"computed_at": max((r["computed_at"] for r in rows), default=None), "cost": COST, "rows": rows}


_BASKET_ORDER = ["basket4_m", "basket4_vw", "basket4_w", "basket5_m", "basket3_m", "basket2_m", "basket1_m",
                 "00981A", "0050"]


def basket():
    rows = repository.basket_summary()
    if rows is None:
        return {"computed_at": None, "rows": [], "curves": {}}
    rows.sort(key=lambda r: _BASKET_ORDER.index(r["strategy"]) if r["strategy"] in _BASKET_ORDER else 99)
    curves = {}
    for p in repository.basket_curves():
        curves.setdefault(p["strategy"], []).append([p["trade_date"].isoformat(), float(p["nav"])])
    return {"computed_at": max((r["computed_at"] for r in rows), default=None), "rows": rows, "curves": curves}


def today(top):
    ov = overview()
    brief = lambda r: {"stock_id": r["stock_id"], "name": r["name"], "n_buy": r["n_buy"],   # noqa: E731
                       "n_sell": r["n_sell"], "n_buy_minor": r["n_buy_minor"], "n_sell_minor": r["n_sell_minor"],
                       "active_amount": r["active_amount"],
                       "etfs": sorted({x["etf_id"] for x in r["detail"] if x["action"] in BUY + SELL})}
    buys = consensus(days=1, side="buy", limit=top)["rows"]
    sells = consensus(days=1, side="sell", limit=top)["rows"]
    return {"as_of": ov["as_of"], "coverage": ov["coverage"],
            "updated": [f["etf_id"] for f in ov["funds"] if f["as_of"] and f["as_of"].isoformat() == ov["as_of"]],
            "n_funds": len(ov["funds"]), "buys": [brief(r) for r in buys], "sells": [brief(r) for r in sells]}
