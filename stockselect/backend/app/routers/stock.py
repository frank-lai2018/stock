"""個股 API：快照 / K 線 / 籌碼 / 基本面。"""
from fastapi import APIRouter, Depends, HTTPException

from .. import auth, db
from ..services import holder_data, main_cost, wave_cost
from ..strategies import patterns, vpa

router = APIRouter(prefix="/api/stock", tags=["stock"])


@router.get("/{stock_id}")
def detail(stock_id: str):
    rows = db.query("SELECT * FROM mv_stock_snapshot WHERE stock_id=%(id)s", {"id": stock_id})
    if not rows:
        raise HTTPException(404, "查無此股或尚無快照（確認 mv_stock_snapshot 已建/刷新）")
    return rows[0]


@router.get("/{stock_id}/prices")
def prices(stock_id: str, tf: str = "D", bars: int = 250, adj: int = 1, with_cost: bool = False):
    """K 線 OHLCV。tf=D/W/M（日/週/月；W/M 由日線 resample）；adj=1 用還原價。回傳由舊到新。"""
    n = max(1, min(int(bars), 5000))
    o, h, l, c = (("adj_open", "adj_high", "adj_low", "adj_close") if adj
                  else ("open", "high", "low", "close"))   # 白名單欄位，安全內插
    if tf.upper() == "D":
        extra = ", close AS raw_price" if with_cost else ""
        sql = (f"SELECT * FROM (SELECT trade_date, {o} AS open, {h} AS high, {l} AS low, "
               f"{c} AS close, volume{extra} FROM price_daily WHERE stock_id=%(id)s "
               f"ORDER BY trade_date DESC LIMIT %(n)s) z ORDER BY trade_date")
        rows = db.query(sql, {"id": stock_id, "n": n})
        if with_cost:
            wave_cost.add_to_chart(stock_id, rows, adj=bool(adj))
            main_cost.add_to_chart(stock_id, rows)
        return rows
    unit = {"W": "week", "M": "month"}.get(tf.upper())
    if not unit:
        raise HTTPException(400, "tf 需為 D / W / M")
    extra = (", max(trade_date) AS last_day, (array_agg(close ORDER BY trade_date DESC))[1] AS raw_price"
             if with_cost else "")
    sql = (f"SELECT * FROM ("
           f"  SELECT date_trunc(%(u)s, trade_date)::date AS trade_date,"
           f"         (array_agg({o} ORDER BY trade_date))[1] AS open,"
           f"         max({h}) AS high, min({l}) AS low,"
           f"         (array_agg({c} ORDER BY trade_date DESC))[1] AS close,"
           f"         sum(volume) AS volume{extra}"
           f"  FROM price_daily WHERE stock_id=%(id)s GROUP BY 1 ORDER BY 1 DESC LIMIT %(n)s"
           f") z ORDER BY trade_date")
    rows = db.query(sql, {"id": stock_id, "u": unit, "n": n})
    if with_cost:
        wave_cost.add_to_chart(stock_id, rows, adj=bool(adj))
        main_cost.add_to_chart(stock_id, rows)
    return rows


@router.post("/{stock_id}/main-cost")
def refresh_main_cost(stock_id: str, user: dict = Depends(auth.require_admin)):
    rows = db.query("SELECT trade_date FROM price_daily JOIN stock USING(stock_id) "
                    "WHERE stock_id=%(id)s AND security_type='stock' AND volume>0 "
                    "AND trade_date=(SELECT max(trade_date) FROM price_daily)", {"id": stock_id})
    if not rows:
        raise HTTPException(422, "缺少最新個股行情或不支援此類商品")
    try:
        main_cost.store.ensure()
        result = main_cost.update(stock_id, rows[0]['trade_date'], tracked=True, force=True)
        if result['date'] != str(rows[0]['trade_date']):
            raise ValueError('缺當日資料')
        return result
    except (OSError, ArithmeticError, ValueError) as exc:
        raise HTTPException(502, "來源未更新或未通過行情核對，已保留原有資料") from exc


@router.get("/{stock_id}/chips")
def chips(stock_id: str, days: int = 60):
    """法人淨買超 + 融資餘額 時序（由舊到新）。"""
    n = max(1, min(int(days), 500))
    inst = db.query(
        "SELECT trade_date, "
        "(coalesce(foreign_net,0)+coalesce(trust_net,0)+coalesce(dealer_self_net,0)"
        "+coalesce(dealer_hedge_net,0)+coalesce(foreign_dealer_net,0)) AS inst_net, "
        "foreign_net, trust_net "
        "FROM inst_trades WHERE stock_id=%(id)s ORDER BY trade_date DESC LIMIT %(n)s",
        {"id": stock_id, "n": n})
    margin = db.query(
        "SELECT trade_date, margin_balance, short_balance FROM margin_trading "
        "WHERE stock_id=%(id)s ORDER BY trade_date DESC LIMIT %(n)s",
        {"id": stock_id, "n": n})
    return {"inst": list(reversed(inst)), "margin": list(reversed(margin))}


@router.get("/{stock_id}/margin")
def margin(stock_id: str, tf: str = "D", bars: int = 60):
    """融資融券明細：餘額 + 增減（餘額差）+ 券資比 + 融資使用率。tf=D/W/M/Q（週月季取期末餘額）。由舊到新。

    券資比＝融券餘額 ÷ 融資餘額；融資使用率＝融資餘額 ÷ 融資限額（限額≈發行股數的 25%，單位張）。
    """
    n = max(1, min(int(bars), 2000))
    params = {"id": stock_id, "n": n}
    tfu = tf.upper()
    base = ("SELECT m.trade_date, m.margin_balance, m.short_balance, sh.shares_issued "
            "FROM margin_trading m "
            "LEFT JOIN shareholding sh ON sh.stock_id = m.stock_id AND sh.trade_date = m.trade_date "
            "WHERE m.stock_id=%(id)s")
    if tfu == "D":
        src = base
    else:
        unit = {"W": "week", "M": "month", "Q": "quarter"}.get(tfu)
        if not unit:
            raise HTTPException(400, "tf 需為 D / W / M / Q")
        params["u"] = unit
        src = ("SELECT date_trunc(%(u)s, trade_date)::date AS trade_date, "
               "(array_agg(margin_balance ORDER BY trade_date DESC))[1] AS margin_balance, "
               "(array_agg(short_balance ORDER BY trade_date DESC))[1] AS short_balance, "
               "(array_agg(shares_issued ORDER BY trade_date DESC) "
               "   FILTER (WHERE shares_issued IS NOT NULL))[1] AS shares_issued "
               f"FROM ({base}) b GROUP BY 1")
    sql = (
        "SELECT trade_date, margin_balance, short_balance, margin_chg, short_chg, "
        "       short_margin_ratio, margin_util FROM ("
        "  SELECT trade_date, margin_balance, short_balance, "
        "    margin_balance - lag(margin_balance) OVER (ORDER BY trade_date) AS margin_chg, "
        "    short_balance - lag(short_balance) OVER (ORDER BY trade_date) AS short_chg, "
        "    CASE WHEN margin_balance>0 THEN round(short_balance::numeric/margin_balance*100,4) END AS short_margin_ratio, "
        "    CASE WHEN shares_issued>0 "
        "         THEN round(margin_balance::numeric/(shares_issued/1000.0*0.25)*100,2) END AS margin_util, "
        "    row_number() OVER (ORDER BY trade_date DESC) AS rn "
        f"  FROM ({src}) g"
        ") z WHERE rn <= %(n)s ORDER BY trade_date")
    return db.query(sql, params)


@router.get("/{stock_id}/inst")
def inst(stock_id: str, tf: str = "D", bars: int = 60):
    """三大法人買賣超（外資／投信／自營＋合計，單位：張）。tf=D/W/M/Q（法人為流量，週月季『加總』）。由舊到新。
    外資＝foreign_net＋foreign_dealer_net；自營＝dealer_self_net＋dealer_hedge_net；投信＝trust_net。"""
    n = max(1, min(int(bars), 2000))
    params = {"id": stock_id, "n": n}
    tfu = tf.upper()
    fo = "(coalesce(foreign_net,0)+coalesce(foreign_dealer_net,0))"
    de = "(coalesce(dealer_self_net,0)+coalesce(dealer_hedge_net,0))"
    tr = "coalesce(trust_net,0)"
    if tfu == "D":
        src = (f"SELECT trade_date, {fo} AS fo, {tr} AS tr, {de} AS de "
               "FROM inst_trades WHERE stock_id=%(id)s")
    else:
        unit = {"W": "week", "M": "month", "Q": "quarter"}.get(tfu)
        if not unit:
            raise HTTPException(400, "tf 需為 D / W / M / Q")
        params["u"] = unit
        src = (f"SELECT date_trunc(%(u)s, trade_date)::date AS trade_date, "
               f"sum({fo}) AS fo, sum({tr}) AS tr, sum({de}) AS de "
               "FROM inst_trades WHERE stock_id=%(id)s GROUP BY 1")
    sql = (
        "SELECT trade_date, "
        "  round(fo/1000.0) AS foreign_lots, round(tr/1000.0) AS trust_lots, "
        "  round(de/1000.0) AS dealer_lots, round((fo+tr+de)/1000.0) AS total_lots, "
        "  fo AS foreign_shares, tr AS trust_shares, de AS dealer_shares, "
        "  (fo+tr+de) AS total_shares FROM ("
        "  SELECT trade_date, fo, tr, de, row_number() OVER (ORDER BY trade_date DESC) AS rn "
        f"  FROM ({src}) g"
        ") z WHERE rn <= %(n)s ORDER BY trade_date")
    return db.query(sql, params)


@router.get("/{stock_id}/levels")
def levels(stock_id: str, bars: int = 120, tf: str = "D"):
    """自動偵測近期壓力(現價上方)與頸線/支撐(現價下方)：轉折高低點群集，回傳價位。
    tf=D/W/M：依當時週期先聚合再抓轉折，使壓力/支撐符合所看的日/週/月 K 線。"""
    n = max(30, min(int(bars), 800))
    tfu = tf.upper()
    if tfu == "D":
        rows = db.query(
            "SELECT * FROM (SELECT trade_date, adj_high AS h, adj_low AS l, adj_close AS c "
            "FROM price_daily WHERE stock_id=%(id)s ORDER BY trade_date DESC LIMIT %(n)s) z "
            "ORDER BY trade_date", {"id": stock_id, "n": n})
    else:
        unit = {"W": "week", "M": "month"}.get(tfu)
        if not unit:
            raise HTTPException(400, "tf 需為 D / W / M")
        rows = db.query(
            "SELECT * FROM ("
            "  SELECT date_trunc(%(u)s, trade_date)::date AS trade_date,"
            "         max(adj_high) AS h, min(adj_low) AS l,"
            "         (array_agg(adj_close ORDER BY trade_date DESC))[1] AS c"
            "  FROM price_daily WHERE stock_id=%(id)s GROUP BY 1 ORDER BY 1 DESC LIMIT %(n)s"
            ") z ORDER BY trade_date", {"id": stock_id, "u": unit, "n": n})
    if len(rows) < 20:
        return []
    highs = [float(r["h"]) for r in rows]
    lows = [float(r["l"]) for r in rows]
    close = float(rows[-1]["c"])
    k = 3                                                # pivot：±k 根內的極值
    ph = [highs[i] for i in range(k, len(rows) - k) if highs[i] == max(highs[i - k:i + k + 1])]
    pl = [lows[i] for i in range(k, len(rows) - k) if lows[i] == min(lows[i - k:i + k + 1])]

    def cluster(vals):
        out = []
        for v in sorted(vals):
            if out and abs(v - out[-1]["m"]) <= 0.02 * out[-1]["m"]:   # 2% 內視為同一價位
                c = out[-1]; c["v"].append(v); c["m"] = sum(c["v"]) / len(c["v"])
            else:
                out.append({"v": [v], "m": v})
        return [{"price": round(c["m"], 2), "n": len(c["v"])} for c in out]

    res = [c for c in cluster(ph) if c["price"] > close * 1.005]        # 壓力：現價上方
    sup = [c for c in cluster(pl) if c["price"] < close * 0.995]        # 支撐群：現價下方
    out = []
    if res:
        res.sort(key=lambda c: (-c["n"], c["price"] - close))          # 多測試優先、其次最近
        out.append({"type": "resistance", "label": "壓力", "price": res[0]["price"], "touches": res[0]["n"]})
    if sup:
        neck = sorted(sup, key=lambda c: (-c["n"], close - c["price"]))[0]   # 頸線＝測試最多次
        out.append({"type": "neckline", "label": "頸線", "price": neck["price"], "touches": neck["n"]})
        near = sorted(sup, key=lambda c: close - c["price"])[0]              # 近期支撐＝離現價最近
        if abs(near["price"] - neck["price"]) > 0.02 * neck["price"]:        # 與頸線不同價才另畫
            out.append({"type": "support", "label": "近期支撐", "price": near["price"], "touches": near["n"]})
    return out


@router.get("/{stock_id}/patterns")
def stock_patterns(stock_id: str, days: int = 90):
    """近 N 交易日每根 K 棒偵測到的陰陽線型態（由舊到新）。"""
    n = max(10, min(int(days), 500))
    rows = db.query(
        "SELECT trade_date, adj_open AS open, adj_high AS high, adj_low AS low, adj_close AS close "
        "FROM price_daily WHERE stock_id=%(id)s ORDER BY trade_date DESC LIMIT %(n)s",
        {"id": stock_id, "n": n})
    bars = list(reversed(rows))
    out = []
    for i in range(len(bars)):
        window = bars[max(0, i - 20):i + 1]         # 帶前文（約一個月趨勢判斷）
        for key in patterns.detect(window):
            d = bars[i]["trade_date"]
            out.append({"date": d.isoformat() if hasattr(d, "isoformat") else str(d),
                        "pattern": key, "name": patterns.CATALOG[key][0], "dir": patterns.CATALOG[key][1]})
    return out


@router.get("/{stock_id}/vpa")
def stock_vpa(stock_id: str, days: int = 90):
    """近 N 交易日每根 K 棒的 VPA 價量訊號（主力承接/測試/出貨；由舊到新）。"""
    n = max(30, min(int(days), 500))
    rows = db.query(
        "SELECT trade_date, adj_open AS open, adj_high AS high, adj_low AS low, "
        "adj_close AS close, volume FROM price_daily WHERE stock_id=%(id)s "
        "ORDER BY trade_date DESC LIMIT %(n)s",
        {"id": stock_id, "n": n + 25})            # 多取 25 根供前文計算均量
    bars = list(reversed(rows))
    start = max(0, len(bars) - n)                  # 只回報近 n 根的訊號
    out = []
    for i in range(start, len(bars)):
        window = bars[max(0, i - 24):i + 1]        # 帶前文（均量/均振幅/趨勢）
        for key in vpa.detect(window):
            name, direction, phase = vpa.CATALOG[key]
            d = bars[i]["trade_date"]
            out.append({"date": d.isoformat() if hasattr(d, "isoformat") else str(d),
                        "signal": key, "name": name, "dir": direction, "phase": phase})
    return out


@router.get("/{stock_id}/etf")
def etf_info(stock_id: str):
    """ETF 淨值/規模 + 折溢價（折溢價 = (收盤市價 − 淨值)/淨值）。無資料回 latest=None。"""
    rows = db.query(
        "SELECT trade_date, nav, prev_nav, units, aum, nav_chg_pct FROM etf_daily "
        "WHERE stock_id=%(id)s ORDER BY trade_date DESC LIMIT 60", {"id": stock_id})
    if not rows:
        return {"latest": None, "history": []}
    latest = dict(rows[0])
    px = db.query("SELECT close FROM price_daily WHERE stock_id=%(id)s AND trade_date=%(d)s",
                  {"id": stock_id, "d": latest["trade_date"]})
    if not px:                                        # 淨值日無對應收盤 → 取最近收盤
        px = db.query("SELECT close FROM price_daily WHERE stock_id=%(id)s "
                      "ORDER BY trade_date DESC LIMIT 1", {"id": stock_id})
    close = float(px[0]["close"]) if px and px[0].get("close") is not None else None
    nav = float(latest["nav"]) if latest.get("nav") is not None else None
    latest["close"] = close
    latest["premium_discount"] = round((close - nav) / nav * 100, 3) if (close and nav) else None
    return {"latest": latest, "history": list(reversed(rows))}


@router.get("/{stock_id}/dividends")
def dividends(stock_id: str):
    """配息/配股歷史（近 3 年）+ 近 12 個月現金配息合計與年化配息率（ETF/個股皆適用）。"""
    rows = db.query(
        "SELECT announce_date, year_label, cash_dividend, stock_dividend, "
        "ex_cash_date, ex_stock_date, cash_pay_date FROM dividend "
        "WHERE stock_id=%(id)s ORDER BY COALESCE(ex_cash_date, announce_date) DESC LIMIT 36",
        {"id": stock_id})
    # 近 12 個月現金配息合計（以除息日為準）
    ttm = db.query(
        "SELECT COALESCE(sum(cash_dividend),0) AS ttm_cash, count(*) AS n "
        "FROM dividend WHERE stock_id=%(id)s AND ex_cash_date >= "
        "(SELECT max(trade_date) FROM price_daily) - 365", {"id": stock_id})
    px = db.query("SELECT close FROM price_daily WHERE stock_id=%(id)s "
                  "ORDER BY trade_date DESC LIMIT 1", {"id": stock_id})
    for r in rows:                                    # 去除 FinMind 小數雜訊（6.000036 → 6）
        for k in ("cash_dividend", "stock_dividend"):
            if r.get(k) is not None:
                r[k] = round(float(r[k]), 4)
    ttm_cash = round(float(ttm[0]["ttm_cash"]), 4) if ttm else 0.0
    close = float(px[0]["close"]) if px and px[0].get("close") else None
    yld = (ttm_cash / close * 100) if (close and ttm_cash) else None
    return {"items": rows, "ttm_cash": ttm_cash, "ttm_count": ttm[0]["n"] if ttm else 0,
            "ttm_yield": round(yld, 2) if yld is not None else None}


@router.get("/{stock_id}/fundamentals")
def fundamentals(stock_id: str):
    """月營收 + 季度基本面（近期）。"""
    rev = db.query(
        "SELECT revenue_month, revenue, yoy_pct, mom_pct FROM monthly_revenue "
        "WHERE stock_id=%(id)s ORDER BY revenue_month DESC LIMIT 24", {"id": stock_id})
    fq = db.query(
        "SELECT period_date, revenue, gross_profit, operating_income, net_income, eps, roe, "
        "  gross_margin, op_margin, net_margin, debt_ratio "
        "FROM fundamentals_quarterly WHERE stock_id=%(id)s ORDER BY period_date DESC LIMIT 12",
        {"id": stock_id})
    return {"monthly_revenue": rev, "quarterly": fq}   # 皆降序（新→舊）


@router.get("/{stock_id}/profitability")
def profitability(stock_id: str, quarters: int = 20):
    """獲利能力趨勢：近 N 季 毛利率／營益率／淨利率 + EPS，含季增(QoQ)/年增(YoY)。由舊到新。

    盈餘加速（Minervini）：EPS 一季比一季高（accel_qoq）、年增率逐季擴大（accel_yoy）。
    """
    n = max(4, min(int(quarters), 40))
    rows = db.query(
        "SELECT * FROM (SELECT period_date, eps, gross_margin, op_margin, net_margin, roe, "
        "  revenue, gross_profit, operating_income, net_income "
        "  FROM fundamentals_quarterly WHERE stock_id=%(id)s "
        "  ORDER BY period_date DESC LIMIT %(n)s) z ORDER BY period_date",
        {"id": stock_id, "n": n + 4})              # 多取 4 季供年增比較
    f = lambda v: float(v) if v is not None else None      # noqa: E731
    out = []
    for i, r in enumerate(rows):
        eps, prev, yr = f(r["eps"]), f(rows[i - 1]["eps"]) if i >= 1 else None, f(rows[i - 4]["eps"]) if i >= 4 else None
        g = lambda a, b: (round((a - b) / abs(b) * 100, 2)       # noqa: E731  分母取絕對值：由虧轉盈才有意義
                          if (a is not None and b not in (None, 0)) else None)
        out.append({
            "period_date": r["period_date"].isoformat(),
            "eps": eps, "eps_qoq": g(eps, prev), "eps_yoy": g(eps, yr),
            "gross_margin": f(r["gross_margin"]), "op_margin": f(r["op_margin"]),
            "net_margin": f(r["net_margin"]), "roe": f(r["roe"]),
            "revenue": r["revenue"], "net_income": r["net_income"],
        })
    for i, o in enumerate(out):                    # 盈餘加速旗標（要有前兩季/去年同季才判定）
        p1, p2 = out[i - 1] if i >= 1 else None, out[i - 2] if i >= 2 else None
        o["accel_qoq"] = bool(p1 and p2 and None not in (o["eps"], p1["eps"], p2["eps"])
                              and o["eps"] > p1["eps"] > p2["eps"] and o["eps"] > 0)
        o["accel_yoy"] = bool(p1 and o["eps_yoy"] is not None and p1["eps_yoy"] is not None
                              and o["eps_yoy"] > p1["eps_yoy"] and o["eps_yoy"] > 0)
    return out[-n:]


@router.get("/{stock_id}/holders")
def holders(stock_id: str, weeks: int = 104):
    """完整集保週表（舊到新）。收盤價取資料日或之前最近交易日。"""
    return holder_data.series([stock_id], weeks=weeks, with_prices=True).get(stock_id, [])


@router.get("/{stock_id}/holders/report")
def holders_report(stock_id: str, weeks: int = 104):
    rows = holder_data.series([stock_id], weeks=weeks, with_prices=True).get(stock_id, [])
    return {"items": rows, **holder_data.summary(rows)}


@router.get("/{stock_id}/valuation")
def valuation(stock_id: str, years: int = 3):
    """本益比河流圖：股價 + 由「歷史 PER 分位 × 當日隱含 EPS」換算的價格帶，判斷貴不貴。

    隱含 EPS＝收盤 ÷ 當日 PER（即近四季 EPS）；帶 k＝該股近 N 年 PER 的第 k 百分位 × 隱含 EPS。
    收盤穿到高帶＝相對歷史偏貴，掉到低帶＝相對歷史偏便宜。
    """
    y = max(1, min(int(years), 10))
    rows = db.query(
        "SELECT * FROM (SELECT v.trade_date, v.per, v.pbr, v.dividend_yield, p.close "
        "  FROM valuation_daily v JOIN price_daily p "
        "    ON p.stock_id = v.stock_id AND p.trade_date = v.trade_date "
        "  WHERE v.stock_id=%(id)s AND v.trade_date > (SELECT max(trade_date) FROM price_daily) - %(d)s "
        "  ORDER BY v.trade_date DESC) z ORDER BY trade_date",
        {"id": stock_id, "d": y * 366})
    pers = sorted(float(r["per"]) for r in rows if r["per"] and float(r["per"]) > 0)
    if not pers:
        return {"count": 0, "bands": {}, "items": [], "per_now": None, "per_pctile": None}

    def q(p):                                        # 百分位（線性內插）
        i = p * (len(pers) - 1)
        lo, hi = int(i), min(int(i) + 1, len(pers) - 1)
        return round(pers[lo] + (pers[hi] - pers[lo]) * (i - lo), 2)

    bands = {"p10": q(0.10), "p25": q(0.25), "p50": q(0.50), "p75": q(0.75), "p90": q(0.90)}
    items = []
    for r in rows:
        per = float(r["per"]) if r["per"] else None
        close = float(r["close"]) if r["close"] is not None else None
        e = (close / per) if (per and per > 0 and close) else None    # 當日隱含 EPS（近四季）
        items.append({
            "trade_date": r["trade_date"].isoformat(), "close": close, "per": per,
            "pbr": float(r["pbr"]) if r["pbr"] else None,
            "dividend_yield": float(r["dividend_yield"]) if r["dividend_yield"] else None,
            **{k: (round(v * e, 2) if e else None) for k, v in bands.items()},
        })
    per_now = items[-1]["per"] if items else None
    pctile = (round(100.0 * sum(1 for p in pers if p <= per_now) / len(pers), 1)
              if per_now and per_now > 0 else None)
    return {"count": len(items), "bands": bands, "per_now": per_now, "per_pctile": pctile,
            "eps_ttm_now": round(items[-1]["close"] / per_now, 2) if (per_now and items[-1]["close"]) else None,
            "items": items}
