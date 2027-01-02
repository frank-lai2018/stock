"""選股：預設策略、條件篩選、財報成長排行、型態突破掃描和決策排行。"""
import contextlib

from ..repositories import screen as repository
from ..strategies import patterns, swings
from ..strategies.breakout_rank import score_breakout
from . import wave_cost
from .decision import decision_themes
from .errors import ServiceError
from .growth import fundamental_trends, passes


def last_patterns(stock_ids):
    """{股票: 最後交易日 K 棒的陰陽線型態}。單次查詢批次處理。"""
    if not stock_ids:
        return {}
    by = {}
    for b in repository.last_bars(stock_ids):
        by.setdefault(b["stock_id"], []).append(b)
    return {sid: [{"name": patterns.CATALOG[k][0], "dir": patterns.CATALOG[k][1]}
                  for k in patterns.detect(bars)] for sid, bars in by.items()}


def attach_last_pattern(rows):
    """為每列附上「最後交易日 K 棒」的陰陽線型態（無則空清單）。"""
    found = last_patterns([r["stock_id"] for r in rows])
    for r in rows:
        r["last_patterns"] = found.get(r["stock_id"], [])


def attach_recent_eps(rows, n=4):
    """為每列附上近 n 季 EPS（新到舊）供前端過濾；含 null（該季缺料）以如實反映連續季。"""
    ids = [r["stock_id"] for r in rows]
    if not ids:
        return
    by = {}
    for e in repository.recent_eps(ids, n):
        by.setdefault(e["stock_id"], []).append(e["eps"])
    for r in rows:
        r["eps_recent"] = by.get(r["stock_id"], [])


def _attach_wave_cost(rows):
    """為選股結果附上全市場波段成本線（投信/外資 FIFO 與突破日錨定 VWAP）。"""
    ids = [r["stock_id"] for r in rows]
    if not ids:
        return
    states = wave_cost.read_states(ids)
    for r in rows:
        st = states.get(r["stock_id"])
        if not st:
            continue
        r["trust_cost"] = st["trust_cost"]
        r["trust_gap_pct"] = st["trust_gap_pct"]
        r["trust_rising"] = st["trust_rising"]
        r["foreign_cost"] = st["foreign_cost"]
        r["foreign_gap_pct"] = st["foreign_gap_pct"]
        r["avwap"] = st["avwap"]
        r["avwap_anchor_date"] = st["avwap_anchor_date"]
        r["avwap_gap_pct"] = st["avwap_gap_pct"]


def split_ids(text, cap=500):
    """逗號分隔的股票代號 → 去空白、轉大寫、去重（保留順序）；自選股一次分析多檔用。"""
    out = []
    for x in (text or "").split(","):
        x = x.strip().upper()
        if x and x not in out:
            out.append(x)
    return out[:cap]


# 預設策略（一鍵套用的條件組合）
STRATEGIES = {
    "momentum": {
        "name": "動能股",
        "desc": "12-1 動能強 + 站上季線 + 法人買超 + 有量",
        "filters": {"ret_12_1_min": 0.15, "above_ma60": True,
                    "inst_net_20d_min": 0, "amt20_min": 20000000, "in_universe": True},
        "sort": "ret_12_1",
    },
    "garp": {
        "name": "價值成長 (GARP)",
        "desc": "高 ROE + 低本益比 + 營收成長 + 低負債",
        "filters": {"roe_min": 15, "per_max": 15, "rev_yoy_min": 10,
                    "debt_ratio_max": 60, "in_universe": True},
        "sort": "roe",
    },
    "dividend": {
        "name": "高息存股",
        "desc": "高殖利率 + ROE 穩健 + 低負債",
        "filters": {"dividend_yield_min": 4, "roe_min": 8,
                    "debt_ratio_max": 50, "in_universe": True},
        "sort": "dividend_yield",
    },
    "chip": {
        "name": "籌碼強勢",
        "desc": "法人買超 + 站上季線 + 融資未過熱",
        "filters": {"inst_net_20d_min": 0, "above_ma60": True,
                    "margin_chg_20d_max": 0, "in_universe": True},
        "sort": "inst_net_20d",
    },
    "minervini": {
        "name": "趨勢範本 (Minervini)",
        "desc": "《超級績效》8 條趨勢範本：站上50/150/200MA、多頭排列、200MA翻揚、距52週高<25%、RS≥70",
        "filters": {"trend_template": True, "in_universe": True},
        "sort": "rs_rating",
        "limit": 100,
    },
    "vcp": {
        "name": "VCP 收縮買點 (Minervini)",
        "desc": "《超級績效》VCP：趨勢範本成立 + 近期波動收縮(振幅≤10%且較前期更緊) + 量縮 + 貼近平台高點(樞紐)",
        "filters": {"vcp": True, "in_universe": True},
        "sort": "rs_rating",
    },
    "renko_trend": {
        "name": "趨勢範本 + 磚形圖確認",
        "desc": "《超級績效》趨勢範本 + 《Beyond Candlesticks》磚形圖為多且連 2 塊以上、"
                "三線反轉同向（降噪確認）。註：磚形圖是過濾層不是訊號，單獨用無優勢",
        "filters": {"trend_template": True, "renko_bull": True, "renko_run_min": 2,
                    "renko_tlb_agree": True, "in_universe": True},
        "sort": "rs_rating",
        "limit": 100,
    },
    "renko_fresh": {
        "name": "磚形圖剛翻多",
        "desc": "《Beyond Candlesticks》磚形圖近 10 個交易日內由空翻多、三線反轉同向確認 + 站上季線。"
                "偏早期訊號，務必配合基本面/籌碼一起看",
        "filters": {"renko_fresh_bull": True, "renko_tlb_agree": True,
                    "above_ma60": True, "in_universe": True},
        "sort": "renko_flip_days",
        "limit": 100,
    },
    "mf_accumulate": {
        "name": "主力承接",
        "desc": "《不說謊的價量》VPA：近20日承接訊號(停損量/承接量/測試無賣壓)淨多 + 大戶或法人進場",
        "filters": {"mf_accumulate": True, "in_universe": True},
        "sort": "vpa_accum_20d",
    },
    "eps_accel": {
        "name": "盈餘加速",
        "desc": "《超級績效》盈餘動能：EPS 年增率逐季擴大 + 連兩季季增 + 毛利率不衰退 + 站上季線",
        "filters": {"eps_yoy_accel": True, "eps_accel": True, "gross_margin_chg_min": 0,
                    "above_ma60": True, "in_universe": True},
        "sort": "eps_yoy",
    },
    "chip_concentrate": {
        "name": "籌碼集中",
        "desc": "大戶連 2 週以上增加 + 散戶佔比下降 + 法人買超 + 融資沒過熱（使用率<30%）",
        "filters": {"big1000_up_weeks_min": 2, "retail_chg_max": 0, "inst_net_20d_min": 0,
                    "margin_util_max": 30, "in_universe": True},
        "sort": "big1000_chg",
    },
    "cheap_quality": {
        "name": "便宜的好公司",
        "desc": "本益比落在近 3 年低檔（百分位≤30）+ ROE 佳 + 毛利率季增 + EPS 年增為正",
        "filters": {"per_pctile_max": 30, "roe_min": 10, "gross_margin_chg_min": 0,
                    "eps_yoy_min": 0, "in_universe": True},
        "sort": "roe",
    },
    "mf_distribute": {
        "name": "主力出貨",
        "desc": "《不說謊的價量》VPA 警示：近20日出貨訊號(無買氣/量價背離/買盤高潮)淨多 + 大戶或法人退場 + 高檔",
        "filters": {"mf_distribute": True, "in_universe": True},
        "sort": "vpa_distrib_20d",
    },
    "wave_cost_support": {
        "name": "法人成本＋突破VWAP",
        "desc": "免費全市場波段成本線：趨勢範本 + 站上投信波段 FIFO 成本 + 站上突破日錨定 VWAP（零外部請求）",
        "filters": {"trend_template": True, "trust_above_cost": True, "avwap_above": True, "in_universe": True},
        "sort": "rs_rating",
        "limit": 100,
    },
    # 型態突破（W底/頭肩底/三重底/圓弧底/V反轉/杯柄）改由獨立頁「型態突破」/breakout 掃描，
    # 走 /screen/pattern-breakout（波段偵測，非 MV 篩選），不放在此策略清單。
}


def screen(filters, sort, desc, limit):
    rows = repository.snapshots(filters, sort, desc, max(1, min(int(limit), 500)))
    attach_last_pattern(rows)
    _attach_wave_cost(rows)
    decision_themes.attach_item_themes(rows)
    as_of = rows[0]["as_of_date"].isoformat() if rows and rows[0].get("as_of_date") else None
    return {"count": len(rows), "as_of": as_of, "items": rows}


# 財報成長排行榜可排序的欄位（key → 中文名），前端下拉直接用
GROWTH_SORTS = {
    "eps_yoy": "EPS 年增率",
    "eps_qoq": "EPS 季增率",
    "eps_ttm": "近四季 EPS",
    "gross_margin_chg": "毛利率季增",
    "op_margin_chg": "營益率季增",
    "gross_margin": "毛利率",
    "op_margin": "營益率",
    "roe": "ROE",
    "rev_yoy": "月營收年增",
    "per_pctile": "本益比位階",
}


def growth(sort, desc, security_type, industry, min_amt, accel, theme_codes, limit):
    if sort not in GROWTH_SORTS:
        raise ServiceError(400, f"不支援的排序：{sort}")
    codes = list(decision_themes.parse_codes(theme_codes)) if theme_codes.strip() else []
    rows = repository.growth_ranking(sort, desc, max(0, int(min_amt)), security_type, industry, accel, codes,
                                     max(1, min(int(limit), 800)))
    decision_themes.attach_item_themes(rows)
    as_of = rows[0]["as_of_date"].isoformat() if rows and rows[0].get("as_of_date") else None
    return {"count": len(rows), "as_of": as_of, "sorts": GROWTH_SORTS, "items": rows}


_PAT_GROUP = {k: g for g, ks in swings.GROUPS.items() for k in ks}   # pattern → 所屬組


def backtest():
    by, horizons, computed = {}, set(), None
    for r in repository.backtest_stats():
        horizons.add(r["horizon"])
        if r["computed_at"]:
            computed = r["computed_at"].isoformat()
        p = r["pattern"]
        by.setdefault(p, {"pattern": p, "pattern_name": swings.PATTERN_NAMES.get(p, p),
                          "group": _PAT_GROUP.get(p), "n": r["n"], "horizons": {}})
        f = lambda c: float(r[c]) if r[c] is not None else None   # noqa: E731
        by[p]["horizons"][r["horizon"]] = {
            "n": r["n"], "win_rate": f("win_rate"), "avg_ret": f("avg_ret"),
            "median_ret": f("median_ret"), "avg_excess": f("avg_excess"), "win_excess": f("win_excess"),
        }
    return {"computed_at": computed, "horizons": sorted(horizons),
            "items": sorted(by.values(), key=lambda x: (x["group"] or "", -(x["n"] or 0)))}


def backtest_events(pattern, limit):
    if pattern not in swings.ALL:
        raise ServiceError(400, f"未知型態：{pattern}")
    rows = repository.backtest_events(pattern, max(1, min(int(limit), 1000)))
    for r in rows:
        r["trigger_date"] = r["trigger_date"].isoformat() if r["trigger_date"] else None
    decision_themes.attach_item_themes(rows)
    return {"pattern": pattern, "pattern_name": swings.PATTERN_NAMES.get(pattern, pattern),
            "count": len(rows), "items": rows}


def breakout_patterns(group):
    grp = swings.GROUPS.get(group, swings.DETECTORS)
    return [{"key": k, "name": swings.PATTERN_NAMES[k], "bull": k in swings.BULL_KEYS} for k in grp]


def pattern_breakout(pattern, group, limit, security_type, min_amt, mode, near_band, recent, stock_id, stock_ids):
    """全市場掃描型態；參數說明見 routers/screen.py。"""
    rec = max(1, min(int(recent), 25))
    if pattern in ("", "all"):
        keys = list(swings.BULL_KEYS) if group == "bull" else list(swings.GROUPS.get(group, swings.DETECTORS))
    else:
        keys = [p for p in pattern.split(",") if p in swings.ALL]
    if not keys:
        raise ServiceError(400, f"未知型態：{pattern}")

    sid = stock_id.strip().upper()
    picked = [sid] if sid else split_ids(stock_ids)
    snap = {r["stock_id"]: r for r in repository.breakout_snapshots(picked, security_type, min_amt)}
    ids = list(snap.keys())
    if not ids:
        if sid:
            raise ServiceError(404, f"找不到股票代號：{sid}")
        return {"count": 0, "as_of": None, "items": []}

    by = {}
    for b in repository.breakout_bars(ids):
        by.setdefault(b["stock_id"], []).append(b)

    near = near_band if mode == "near" else None
    ctx = swings.near_mode(near) if near is not None else contextlib.nullcontext()
    out = []
    with ctx:
        for sid, bars in by.items():
            for key in keys:                          # 依優先序，取第一個命中的型態
                bk = swings.ALL[key](bars, recent=rec)
                if bk:
                    # bull 是「多方決策」集合；整理型態可能回傳 bear，略過後繼續找下一種多方型態。
                    if group == "bull" and bk.get("dir") == "bear":
                        continue
                    # 決策頁需要一致的參考風險：最後 14 日 ATR、目前還原收盤。
                    if len(bars) >= 15:
                        trs = []
                        for prev, cur in zip(bars[-15:-1], bars[-14:]):
                            pc = float(prev["close"])
                            hi, lo = float(cur["high"]), float(cur["low"])
                            trs.append(max(hi - lo, abs(hi - pc), abs(lo - pc)))
                        bk["atr14"] = round(sum(trs) / len(trs), 4) if trs else None
                    bk["current_adj_close"] = round(float(bars[-1]["close"]), 4)
                    if near is not None:              # 附上「距突破%」（尚需上漲/下跌多少才觸發）
                        lvl, cl = bk.get("neckline"), bk.get("breakout_close")
                        if bk.get("dir") == "bear":
                            bk["near_pct"] = round(cl / lvl - 1, 4) if lvl else None
                        else:
                            bk["near_pct"] = round(lvl / cl - 1, 4) if cl else None
                    row = dict(snap[sid])
                    if near is None:                  # 突破後至今漲跌%（觀察這次選出的後續走勢）
                        cl, bc = row.get("close"), bk.get("breakout_close")
                        if cl is not None and bc:
                            bk["since_pct"] = round(float(cl) / float(bc) - 1, 4)
                    row["breakout"] = bk
                    row["pattern"] = key
                    row["pattern_name"] = swings.PATTERN_NAMES[key]
                    out.append(row)
                    break
    if near is not None:                              # 接近突破：越接近排越前
        out.sort(key=lambda r: (r["breakout"].get("near_pct") if r["breakout"].get("near_pct") is not None else 9,
                                -(r.get("rs_rating") or 0)))
    else:
        out.sort(key=lambda r: (r["breakout"]["breakout_date"], r.get("rs_rating") or 0), reverse=True)
    out = out[:max(1, min(int(limit), 500))]
    attach_last_pattern(out)
    attach_recent_eps(out)                            # 近 4 季 EPS（供前端「每季 EPS >」過濾）
    decision_themes.attach_item_themes(out)
    first_snap = next(iter(snap.values()), {})
    as_of_date = out[0].get("as_of_date") if out else first_snap.get("as_of_date")
    as_of = as_of_date.isoformat() if as_of_date else None
    return {"count": len(out), "as_of": as_of, "items": out}


def breakout_ranking(*, security_type="stock", min_amt=20000000, recent=3, limit=200, stock_id="", stock_ids="",
                     pattern="", eps_min=None, revenue_month_streak=0, revenue_quarter_streak=0,
                     gross_margin_quarter_streak=0):
    """多方突破決策排行；參數說明見 routers/screen.py。"""
    picked = bool(stock_id.strip() or split_ids(stock_ids))
    pat = "" if picked else pattern.strip()
    if pat and pat not in swings.BULL_KEYS:
        raise ServiceError(400, f"未知多方型態：{pat}")
    scan = pattern_breakout(pattern=pat or "all", group="bull", limit=500,
                            security_type=security_type, min_amt=max(0, int(min_amt)),
                            mode="breakout", near_band=None, recent=recent, stock_id=stock_id, stock_ids=stock_ids)
    # 成長過濾：每列附 fundamental_trend（表格的「成長過濾」欄），再依門檻篩
    trends = fundamental_trends([r["stock_id"] for r in scan["items"]])
    month_n = 0 if picked else max(0, min(int(revenue_month_streak), 6))
    quarter_n = 0 if picked else max(0, min(int(revenue_quarter_streak), 4))
    margin_n = 0 if picked else max(0, min(int(gross_margin_quarter_streak), 4))
    eps_floor = None if picked or eps_min is None else float(eps_min)
    kept = []
    for row in scan["items"]:
        row["fundamental_trend"] = trends.get(row["stock_id"], {})
        if eps_floor is not None and (row.get("eps") is None or float(row["eps"]) < eps_floor):
            continue
        if passes(row["fundamental_trend"], month_n, quarter_n, margin_n):
            kept.append(row)
    scan["items"] = kept
    bt = {r["pattern"]: dict(r) for r in repository.backtest_stats_20d()}
    for row in scan["items"]:
        row["decision"] = score_breakout(row, bt.get(row.get("pattern")))
    scan["items"].sort(key=lambda r: (
        {"priority": 2, "watch": 1, "skip": 0}[r["decision"]["status"]],
        r["decision"]["score"], r.get("rs_rating") or 0), reverse=True)
    scan["items"] = scan["items"][:max(1, min(int(limit), 500))]
    scan["count"] = len(scan["items"])
    scan["summary"] = {
        k: sum(1 for r in scan["items"] if r["decision"]["status"] == k)
        for k in ("priority", "watch", "skip")
    }
    scan["method"] = "規則評分 v1；分數用於同批相對排序，不代表預測報酬"
    if stock_id.strip():
        scan["analysis"] = {
            "stock_id": stock_id.strip().upper(),
            "matched": bool(scan["items"]),
            "reason": None if scan["items"] else f"近 {max(1, min(int(recent), 25))} 日沒有已確認的多方型態突破",
        }
    return scan
