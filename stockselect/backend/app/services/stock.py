"""個股頁：K 線、籌碼、壓力支撐、型態、ETF、股利、獲利能力和本益比河流圖。"""
from ..repositories import stock as repository
from ..strategies import patterns, vpa
from . import main_cost, wave_cost
from .errors import ServiceError

UNITS = {"D": None, "W": "week", "M": "month", "Q": "quarter"}      # 日線不用合併


def _unit(tf, allowed):
    """週期代號 → 合併日線用的單位。"""
    tf = tf.upper()
    if tf not in allowed:
        raise ServiceError(400, f"tf 需為 {' / '.join(allowed)}")
    return UNITS[tf]


def prices(stock_id, tf, bars, adj, with_cost):
    unit, n = _unit(tf, ("D", "W", "M")), max(1, min(int(bars), 5000))
    rows = (repository.period_prices(stock_id, unit, n, adj, with_cost) if unit
            else repository.daily_prices(stock_id, n, adj, with_cost))
    if with_cost:
        wave_cost.add_to_chart(stock_id, rows, adj=bool(adj))
        main_cost.add_to_chart(stock_id, rows)
    return rows


def refresh_main_cost(stock_id):
    rows = repository.latest_trade(stock_id)
    if not rows:
        raise ServiceError(422, "缺少最新個股行情或不支援此類商品")
    try:
        main_cost.store.ensure()
        result = main_cost.update(stock_id, rows[0]['trade_date'], tracked=True, force=True)
        if result['date'] != str(rows[0]['trade_date']):
            raise ValueError('缺當日資料')
        return result
    except (OSError, ArithmeticError, ValueError) as exc:
        raise ServiceError(502, "來源未更新或未通過行情核對，已保留原有資料") from exc


def chips(stock_id, days):
    n = max(1, min(int(days), 500))
    inst = repository.inst_trades(stock_id, n)
    margin = repository.margin_balances(stock_id, n)
    return {"inst": list(reversed(inst)), "margin": list(reversed(margin))}


def margin(stock_id, tf, bars):
    return repository.margin(stock_id, _unit(tf, tuple(UNITS)), max(1, min(int(bars), 2000)))


def inst(stock_id, tf, bars):
    return repository.inst(stock_id, _unit(tf, tuple(UNITS)), max(1, min(int(bars), 2000)))


def levels(stock_id, bars=120, tf="D"):
    """壓力和支撐價位；說明見 routers/stock.py。"""
    rows = repository.level_bars(stock_id, _unit(tf, ("D", "W", "M")), max(30, min(int(bars), 800)))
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
        neck = sorted(sup, key=lambda c: (-c["n"], close - c["price"]))[0]   # 測試最多次的支撐；和強哥畫的頸線不同（第 136 輪 28 次只對 2 次）
        out.append({"type": "neckline", "label": "多次測試的支撐", "price": neck["price"], "touches": neck["n"]})
        near = sorted(sup, key=lambda c: close - c["price"])[0]              # 近期支撐＝離現價最近
        if abs(near["price"] - neck["price"]) > 0.02 * neck["price"]:        # 與上一條不同價才另畫
            out.append({"type": "support", "label": "近期支撐", "price": near["price"], "touches": near["n"]})
    return out


def stock_patterns(stock_id, days):
    bars = list(reversed(repository.candles(stock_id, max(10, min(int(days), 500)))))
    out = []
    for i in range(len(bars)):
        window = bars[max(0, i - 20):i + 1]         # 帶前文（約一個月趨勢判斷）
        for key in patterns.detect(window):
            d = bars[i]["trade_date"]
            out.append({"date": d.isoformat() if hasattr(d, "isoformat") else str(d),
                        "pattern": key, "name": patterns.CATALOG[key][0], "dir": patterns.CATALOG[key][1]})
    return out


def stock_vpa(stock_id, days):
    n = max(30, min(int(days), 500))
    bars = list(reversed(repository.candles_with_volume(stock_id, n + 25)))      # 多取 25 根供前文計算均量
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


def etf_info(stock_id):
    rows = repository.etf_daily(stock_id)
    if not rows:
        return {"latest": None, "history": []}
    latest = dict(rows[0])
    px = repository.close_on(stock_id, latest["trade_date"])
    if not px:                                        # 淨值日無對應收盤 → 取最近收盤
        px = repository.latest_close(stock_id)
    close = float(px[0]["close"]) if px and px[0].get("close") is not None else None
    nav = float(latest["nav"]) if latest.get("nav") is not None else None
    latest["close"] = close
    latest["premium_discount"] = round((close - nav) / nav * 100, 3) if (close and nav) else None
    return {"latest": latest, "history": list(reversed(rows))}


def dividends(stock_id):
    rows = repository.dividends(stock_id)
    ttm = repository.cash_dividend_ttm(stock_id)
    px = repository.latest_close(stock_id)
    for r in rows:                                    # 去除 FinMind 小數雜訊（6.000036 → 6）
        for k in ("cash_dividend", "stock_dividend"):
            if r.get(k) is not None:
                r[k] = round(float(r[k]), 4)
    ttm_cash = round(float(ttm[0]["ttm_cash"]), 4) if ttm else 0.0
    close = float(px[0]["close"]) if px and px[0].get("close") else None
    yld = (ttm_cash / close * 100) if (close and ttm_cash) else None
    return {"items": rows, "ttm_cash": ttm_cash, "ttm_count": ttm[0]["n"] if ttm else 0,
            "ttm_yield": round(yld, 2) if yld is not None else None}


def fundamentals(stock_id):
    """皆降序（新→舊）"""
    return {"monthly_revenue": repository.monthly_revenue(stock_id),
            "quarterly": repository.quarterly_fundamentals(stock_id)}


def profitability(stock_id, quarters):
    n = max(4, min(int(quarters), 40))
    rows = repository.profitability(stock_id, n + 4)          # 多取 4 季供年增比較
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


def valuation(stock_id, years):
    """本益比河流圖；算法說明見 routers/stock.py。"""
    y = max(1, min(int(years), 10))
    rows = repository.valuations(stock_id, y * 366)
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
