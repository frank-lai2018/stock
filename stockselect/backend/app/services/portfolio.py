"""持股診斷和交易復盤。

持股（未平倉部位）和已實現損益都由交易帳 trade_log 經 ledger 的先進先出配對推導。
"""
from datetime import date

from ..repositories import portfolio as repository
from ..repositories import stock as stocks
from ..strategies import diagnose, ledger, review
from .errors import ServiceError
from .screen import last_patterns
from .stock import levels as compute_levels


def portfolio(user_id, year, peak_min, giveback, stop_pct):
    """未平倉持股、診斷、損益和停利監控；參數說明見 routers/portfolio.py。"""
    repository.ensure_tables()
    txns = repository.trades(user_id)
    cur_year = date.today().year
    years = sorted({t["trade_date"].year for t in txns} | {cur_year}, reverse=True)
    year = year or cur_year
    if not txns:
        return {"items": [], "summary": None, "realized": [], "as_of": None,
                "year": year, "years": years}

    by = {}
    for t in txns:
        by.setdefault(t["stock_id"], []).append(t)
    leds = {sid: ledger.build(ts) for sid, ts in by.items()}

    open_ids = [sid for sid, l in leds.items() if l["net_shares"] > 1e-9]
    snaps = stocks.snapshots(open_ids) if open_ids else {}
    pats = last_patterns(open_ids)

    # 進場後最高價 + 那天的日期（停利監控用；未還原價，對齊實際成交價）
    peaks = {}
    spans = [(sid, leds[sid]["last_open_date"]) for sid in open_ids if leds[sid].get("last_open_date")]
    if spans:
        for r in repository.peaks([x[0] for x in spans], [x[1] for x in spans]):
            peaks[r["stock_id"]] = (float(r["high"]), r["trade_date"].isoformat())
    alerts_cnt = {"trim": 0, "watch": 0, "stop": 0}

    items, as_of = [], None
    tot_mv = tot_cost = 0.0
    levels_cnt = {"strong": 0, "watch": 0, "reduce": 0}
    rs_sum = rs_n = accum_n = distrib_n = 0
    ind_val = {}
    for sid in open_ids:
        l = leds[sid]
        s = snaps.get(sid)
        close = float(s["close"]) if s and s.get("close") is not None else None
        net_shares, avg_cost = l["net_shares"], l["avg_cost"]
        mkt_val = net_shares * close if close is not None else None
        cost_val = net_shares * avg_cost if avg_cost is not None else None
        unreal = (mkt_val - cost_val) if (mkt_val is not None and cost_val is not None) else None
        unreal_pct = (close / avg_cost - 1) if (close is not None and avg_cost) else None

        dg = diagnose.diagnose(s) if s else {"score": None, "level": "watch", "facets": {}, "reasons": []}
        try:
            lv = compute_levels(sid)
        except Exception:
            lv = []
        res = next((x["price"] for x in lv if x["type"] == "resistance"), None)
        sup = next((x["price"] for x in lv if x["type"] == "support"), None) \
            or next((x["price"] for x in lv if x["type"] == "neckline"), None)

        # 停利監控：曾經最多賺多少 → 現在回吐了幾成
        pk, pk_date = peaks.get(sid, (None, None))
        peak_gain = (pk / avg_cost - 1) if (pk and avg_cost) else None
        give = (peak_gain - unreal_pct) if (peak_gain is not None and unreal_pct is not None) else None
        give_ratio = (give / peak_gain) if (peak_gain and peak_gain > 0 and give is not None) else None
        alert = None
        if unreal_pct is not None and unreal_pct <= stop_pct:
            alert = "stop"                                   # 已虧損逾門檻 → 停損提醒
        elif peak_gain is not None and peak_gain >= peak_min and give_ratio is not None:
            if give_ratio >= giveback:
                alert = "trim"                               # 賺過又吐回大半 → 該考慮停利
            elif give_ratio >= giveback * 0.6:
                alert = "watch"
        if alert:
            alerts_cnt[alert] += 1

        if s and s.get("as_of_date"):
            as_of = s["as_of_date"].isoformat()
        items.append({
            "stock_id": sid, "name": s["name"] if s else sid, "industry": s.get("industry") if s else None,
            "shares": net_shares, "cost": avg_cost, "close": close,
            "market_value": mkt_val, "unrealized": unreal, "unrealized_pct": unreal_pct,
            "realized": l["realized_pnl"],
            "score": dg["score"], "level": dg["level"], "facets": dg["facets"], "reasons": dg["reasons"],
            "rs_rating": s.get("rs_rating") if s else None,
            "vpa_accum_20d": s.get("vpa_accum_20d") if s else None,
            "vpa_distrib_20d": s.get("vpa_distrib_20d") if s else None,
            "support": sup, "resistance": res,
            "last_patterns": pats.get(sid, []),
            "entry_date": leds[sid].get("first_open_date"),
            "basis_date": leds[sid].get("last_open_date"),      # 均價成立日＝最後一次加碼
            "peak_price": pk, "peak_date": pk_date, "peak_gain": peak_gain,
            "giveback": give, "giveback_ratio": give_ratio, "alert": alert,
        })
        levels_cnt[dg["level"]] += 1
        if s and s.get("rs_rating") is not None:
            rs_sum += float(s["rs_rating"]); rs_n += 1
        if s and s.get("mf_accumulate"):
            accum_n += 1
        if s and s.get("mf_distribute"):
            distrib_n += 1
        if mkt_val:
            tot_mv += mkt_val
            ind = (s.get("industry") if s else None) or "其他"
            ind_val[ind] = ind_val.get(ind, 0) + mkt_val
        if cost_val:
            tot_cost += cost_val

    # 已實現：只取 year 當年賣出配對完成的交易（依賣出日，新到舊）
    ystr = str(year)
    realized = []
    for sid, l in leds.items():
        nm = snaps.get(sid, {}).get("name") if snaps.get(sid) else None
        if not nm:
            nm = stocks.name(sid)
        for c in l["closed"]:
            if c["sell_date"][:4] == ystr:
                realized.append({**c, "stock_id": sid, "name": nm})
    realized.sort(key=lambda x: x["sell_date"], reverse=True)
    realized_total = sum(c["pnl"] for c in realized)
    wins = sum(1 for c in realized if c["pnl"] > 0)

    top_ind = max(ind_val.items(), key=lambda kv: kv[1]) if ind_val else None
    unreal_total = tot_mv - tot_cost
    summary = {
        "n": len(items),
        "total_value": tot_mv or None,
        "total_cost": tot_cost or None,
        "unrealized": unreal_total if tot_cost else None,
        "unrealized_pct": (unreal_total / tot_cost) if tot_cost else None,
        "realized_total": realized_total,
        "total_pnl": realized_total + (unreal_total if tot_cost else 0),
        "closed_n": len(realized),
        "win_rate": round(wins / len(realized) * 100, 1) if realized else None,
        "levels": levels_cnt,
        "avg_rs": round(rs_sum / rs_n) if rs_n else None,
        "accum_n": accum_n, "distrib_n": distrib_n,
        "top_industry": top_ind[0] if top_ind else None,
        "top_industry_share": round(top_ind[1] / tot_mv * 100, 1) if (top_ind and tot_mv) else None,
        "alerts": alerts_cnt,
        "year": year,
    }
    return {"items": items, "summary": summary, "realized": realized, "as_of": as_of,
            "year": year, "years": years}


def trades_review(user_id):
    """交易復盤；回傳內容見 routers/portfolio.py。"""
    repository.ensure_tables()
    txns = repository.trades_with_type(user_id)
    if not txns:
        return {"count": 0, "summary": None, "cuts": {}, "periods": {"months": [], "years": []}, "items": []}

    by = {}
    for t in txns:
        by.setdefault(t["stock_id"], []).append(t)
    closed = []
    for sid, ts in by.items():
        for c in ledger.build(ts)["closed"]:
            closed.append({**c, "stock_id": sid})
    if not closed:
        return {"count": 0, "summary": None, "cuts": {}, "periods": {"months": [], "years": []}, "items": []}

    # 每檔只載自己的交易區間（買進日往前 400 天供均線/52週高，到最後賣出日）
    span = {}
    for c in closed:
        a, b = span.get(c["stock_id"], (c["buy_date"], c["sell_date"]))
        span[c["stock_id"]] = (min(a, c["buy_date"]), max(b, c["sell_date"]))
    ids = sorted(span)
    d0 = [span[i][0] for i in ids]
    d1 = [span[i][1] for i in ids]
    meta = stocks.profiles(ids)
    px, val = {}, {}
    for r in repository.review_prices(ids, d0, d1):
        p = px.setdefault(r["stock_id"], {"d": [], "c": [], "h": [], "l": [], "a": []})
        p["d"].append(r["trade_date"].isoformat())
        p["c"].append(float(r["close"] or 0)); p["h"].append(float(r["high"] or 0))
        p["l"].append(float(r["low"] or 0)); p["a"].append(float(r["adj_close"] or 0))
    for r in repository.review_per(ids, d0, d1):
        v = val.setdefault(r["stock_id"], {"d": [], "per": []})
        v["d"].append(r["trade_date"].isoformat()); v["per"].append(r["per"])

    rows = review.enrich(closed, px, val, meta)
    rows.sort(key=lambda r: r["sell_date"], reverse=True)
    return {"count": len(rows), "summary": review.summarize(rows), "cuts": review.cuts(rows),
            "periods": review.by_period(rows), "items": rows}


def list_trades(user_id, year, stock_id):
    repository.ensure_tables()
    return repository.trade_list(user_id, year, stock_id)


def add_trade(user_id, t):
    repository.ensure_tables()
    sid = (t.stock_id or "").strip()
    act = (t.action or "").strip().lower()
    if act not in ("buy", "sell"):
        raise ServiceError(400, "action 需為 buy 或 sell")
    if not stocks.exists(sid):
        raise ServiceError(404, f"查無此股：{sid}")
    if t.shares is None or t.shares <= 0 or t.price is None or t.price < 0:
        raise ServiceError(400, "股數需 >0、價格需 ≥0")
    return {"ok": True, "id": repository.add_trade(
        user_id, sid, act, t.trade_date, t.shares, t.price, t.fee, t.tax, t.trade_type, t.note)}


def delete_trade(user_id, trade_id):
    repository.ensure_tables()
    n = repository.delete_trade(trade_id, user_id)
    if not n:
        raise ServiceError(404, "查無此交易紀錄或無權刪除")
    return {"ok": True, "deleted": n}
