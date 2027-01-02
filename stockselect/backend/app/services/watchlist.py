"""自選股：清單檢視、決策檢視，以及分類和成員的維護。"""
import bisect
from datetime import date

from ..repositories import stock as stocks
from ..repositories import watchlist as repository
from ..strategies import target_track
from .errors import ServiceError
from .growth import fundamental_trends
from .patterns import screen_price_action
from .screen import attach_last_pattern, attach_recent_eps, breakout_ranking


def _bt_map():
    """載入 pattern_backtest → {pattern: {horizon: {avg, wr}}} + 持有期清單。表不存在回 ({}, [])。
    avg 轉成小數（表內存百分比），供自選股「vs 型態歷史」對照。"""
    m, hs = {}, set()
    for r in repository.backtest_returns():
        hs.add(r["horizon"])
        m.setdefault(r["pattern"], {})[r["horizon"]] = {
            "avg": (float(r["avg_ret"]) / 100) if r["avg_ret"] is not None else None,
            "wr": float(r["win_rate"]) if r["win_rate"] is not None else None,
        }
    return m, sorted(hs)


def _pick_horizon(horizons, elapsed):
    """依突破後已經過的交易日，挑對照用的回測持有期：取 ≥elapsed 的最小者；超過最大則用最大並標記。"""
    for h in horizons:
        if h >= elapsed:
            return h, False
    return horizons[-1], True                      # 已過觀察期，仍以最長持有期當參考


def _attach_target_track(items):
    """為有突破快照的列附上「量測滿足價」達成追蹤 row["target_track"]。

    一次撈齊所有股票自最早突破日起的還原價日線，再依各自的突破日切片——
    逐檔發 query 會有幾百次來回。
    """
    todo = [(r, r["breakout"]) for r in items
            if r.get("breakout") and r["breakout"].get("target") and r["breakout"].get("breakout_date")]
    if not todo:
        return
    ids = sorted({r["stock_id"] for r, _ in todo})
    since = min(bk["breakout_date"][:10] for _, bk in todo)
    by, dates = {}, {}
    for b in repository.bars_since(ids, since):
        by.setdefault(b["stock_id"], []).append(b)
    for sid, bs in by.items():
        dates[sid] = [b["trade_date"] for b in bs]
    for r, bk in todo:
        bs = by.get(r["stock_id"])
        if not bs:
            continue
        i = bisect.bisect_left(dates[r["stock_id"]], date.fromisoformat(bk["breakout_date"][:10]))
        t = target_track.track(bk, bs[i:])
        if t:
            if t.get("hit_date"):                     # date → 字串，給 JSON
                t["hit_date"] = t["hit_date"].isoformat()
            r["target_track"] = t


def _entry_of(ids):
    """取一批股票『目前收盤 + 資料日』作為進場價（優先 mv，缺則退回 price_daily 最新）。"""
    out = {}
    for r in repository.snapshot_closes(ids):
        if r.get("close") is not None:
            out[r["stock_id"]] = (r["close"], r.get("as_of_date"))
    missing = [i for i in ids if i not in out]
    for i in missing:
        r = repository.last_close(i)
        if r:
            out[i] = (r[0]["close"], r[0]["trade_date"])
    return out


# ---- 分類 ----
def categories():
    repository.ensure_tables()
    return repository.categories()


def add_category(name):
    repository.ensure_tables()
    name = (name or "").strip()
    if not name:
        raise ServiceError(400, "分類名稱不可空白")
    if len(name) > 60:
        raise ServiceError(400, "分類名稱過長（上限 60 字）")
    if repository.name_exists(name):
        raise ServiceError(409, f"分類已存在：{name}")
    return {"ok": True, **repository.add_category(name)}


def rename_category(cid, name):
    repository.ensure_tables()
    name = (name or "").strip()
    if not name:
        raise ServiceError(400, "分類名稱不可空白")
    if repository.name_used_by_others(name, cid):
        raise ServiceError(409, f"分類已存在：{name}")
    if not repository.rename_category(cid, name):
        raise ServiceError(404, "查無分類")
    return {"ok": True}


def delete_category(cid):
    repository.ensure_tables()
    return {"ok": True, "deleted": repository.delete_category(cid)}


# ---- 成員 ----
def category_items(cid):
    repository.ensure_tables()
    wls = repository.items(cid)
    if not wls:
        return {"count": 0, "as_of": None, "items": []}

    ids = [w["stock_id"] for w in wls]
    snap = stocks.snapshots(ids)
    bt, horizons = _bt_map()                              # 型態回測期望值（對照用）
    cal = repository.trading_days()                       # 交易日曆（算突破後幾個交易日）
    missing = [i for i in ids if i not in snap]           # mv 沒有的（下市/非母體）補名稱
    names = stocks.profiles(missing) if missing else {}

    items, as_of = [], None
    for w in wls:
        sid = w["stock_id"]
        s = snap.get(sid)
        if s:
            row = dict(s)
            if s.get("as_of_date"):
                as_of = s["as_of_date"].isoformat()
        else:
            nm = names.get(sid, {})
            row = {"stock_id": sid, "name": nm.get("name") or sid, "industry": nm.get("industry"),
                   "security_type": None, "rs_rating": None, "close": None, "ret_3m": None}
        snp = w.get("snapshot") or {}
        if snp.get("breakout"):
            bk = dict(snp["breakout"])                       # 複製，不動到原快照
            cl = row.get("close")                            # 即時收盤（來自 mv 最新）
            since = None
            if cl is not None and bk.get("breakout_close"):
                since = round(float(cl) / float(bk["breakout_close"]) - 1, 4)   # 突破後至今漲跌%（即時）
                bk["since_pct"] = since
            row["breakout"] = bk
            # vs 型態歷史：突破後 N 個交易日的實際（順型態方向）報酬 對比 回測同期期望
            pat = snp.get("pattern")
            bd = bk.get("breakout_date")
            if pat and bd and since is not None and horizons and as_of and cal:
                elapsed = (bisect.bisect_right(cal, date.fromisoformat(as_of))
                           - bisect.bisect_right(cal, date.fromisoformat(bd[:10])))
                elapsed = max(elapsed, 0)
                sign = -1 if bk.get("dir") == "bear" else 1  # 空方型態：跌為順勢
                actual_adj = round(sign * since, 4)
                h, over = _pick_horizon(horizons, elapsed)
                ref = (bt.get(pat) or {}).get(h) or {}
                exp = ref.get("avg")
                row["track"] = {
                    "days": elapsed, "horizon": h, "over": over,
                    "actual": actual_adj,
                    "exp_ret": round(exp, 4) if exp is not None else None,
                    "win_rate": ref.get("wr"),
                    "rel": round(actual_adj - exp, 4) if exp is not None else None,
                }
        row["pattern"] = snp.get("pattern")
        row["pattern_name"] = snp.get("pattern_name")
        row["watchlist_id"] = w["id"]
        row["added_at"] = w["created_at"].isoformat() if w["created_at"] else None
        row["note"] = w.get("note")
        ep = w.get("entry_price")                          # 進場價 + 持有至今報酬（即時）
        row["entry_price"] = float(ep) if ep is not None else None
        row["entry_date"] = w["entry_date"].isoformat() if w.get("entry_date") else None
        cl = row.get("close")
        row["hold_pct"] = (round(float(cl) / float(ep) - 1, 4)
                           if (ep and cl is not None) else None)
        items.append(row)
    _attach_target_track(items)                        # 量測滿足價：是否達標/幾天到/還差多少
    attach_last_pattern(items)
    attach_recent_eps(items)                           # 近 4 季 EPS（供前端「每季 EPS >」過濾）
    return {"count": len(items), "as_of": as_of, "items": items,
            "target_summary": target_track.summarize([i.get("target_track") for i in items])}


# ---- 決策檢視（裸 K／突破）：同決策頁的「指定個股分析」，不套母體、流動性、證券類別與基本面門檻 ----
def _no_signal_rows(ids, reason, trends=False):
    """沒有訊號的成員也列出（前端排最後、灰字）；mv 沒有的（下市／暫停交易）補名稱。"""
    if not ids:
        return []
    snap = {r["stock_id"]: r for r in repository.member_snapshots(ids)}
    missing = [i for i in ids if i not in snap]
    names = stocks.profiles(missing) if missing else {}
    ft = fundamental_trends([i for i in ids if i in snap]) if trends else {}
    rows = []
    for sid in ids:
        if sid in snap:
            row = {**dict(snap[sid]), "reason": reason}
            if trends:
                row["fundamental_trend"] = ft.get(sid, {})
        else:
            nm = names.get(sid, {})
            row = {"stock_id": sid, "name": nm.get("name") or sid, "industry": nm.get("industry"),
                   "reason": "沒有最新行情（可能已下市或暫停交易）"}
        row["decision"] = None
        rows.append(row)
    return rows


def _decision_view(mem, res, empty_reason, trends=False):
    """有訊號的照決策頁排序在前，沒有的依清單順序接在後面；每列附 watchlist_id 供移出。"""
    got = {r["stock_id"] for r in res["items"]}
    items = res["items"] + _no_signal_rows([m["stock_id"] for m in mem if m["stock_id"] not in got],
                                           empty_reason, trends)
    wid = {m["stock_id"]: m["id"] for m in mem}
    for r in items:
        r["watchlist_id"] = wid.get(r["stock_id"])
    as_of = res.get("as_of") or next(
        (r["as_of_date"].isoformat() for r in items if r.get("as_of_date")), None)
    return {"count": len(items), "n_signal": len(res["items"]), "as_of": as_of,
            "method": res.get("method"), "items": items}


def category_price_action(cid, lookback, expiry):
    repository.ensure_tables()
    mem = repository.members(cid)
    if not mem:
        return {"count": 0, "n_signal": 0, "as_of": None, "items": []}
    res = screen_price_action(stock_ids=",".join(m["stock_id"] for m in mem),
                              lookback=lookback, expiry=expiry, limit=500)
    lb = max(1, min(int(lookback), 10))
    return _decision_view(mem, res, f"近 {lb} 根 K 棒沒有可評估的裸 K 訊號", trends=True)


def category_breakout(cid, recent):
    repository.ensure_tables()
    mem = repository.members(cid)
    if not mem:
        return {"count": 0, "n_signal": 0, "as_of": None, "items": []}
    res = breakout_ranking(stock_ids=",".join(m["stock_id"] for m in mem), recent=recent, limit=500)
    rec = max(1, min(int(recent), 25))
    return _decision_view(mem, res, f"近 {rec} 日沒有已確認的多方型態突破", trends=True)


def add_item(category_id, stock_id, snapshot, note):
    repository.ensure_tables()
    sid = (stock_id or "").strip()
    if not repository.category_exists(category_id):
        raise ServiceError(404, "查無分類")
    if not stocks.exists(sid):
        raise ServiceError(404, f"查無此股：{sid}")
    px, dt = _entry_of([sid]).get(sid, (None, None))     # 進場價＝加入當下收盤
    return {"ok": True, "id": repository.add_item(category_id, sid, snapshot, note, px, dt)}


def add_items_bulk(category_id, items):
    repository.ensure_tables()
    if not repository.category_exists(category_id):
        raise ServiceError(404, "查無分類")
    ids = [(r.stock_id or "").strip() for r in items if (r.stock_id or "").strip()]
    if not ids:
        return {"ok": True, "added": 0, "skipped": 0}
    valid = stocks.existing(ids)
    entry = _entry_of([i for i in ids if i in valid]) if valid else {}
    added = 0
    for r in items:
        sid = (r.stock_id or "").strip()
        if sid not in valid:
            continue
        px, dt = entry.get(sid, (None, None))                # 進場價＝加入當下收盤
        repository.add_bulk_item(category_id, sid, r.snapshot, px, dt)
        added += 1
    return {"ok": True, "added": added, "skipped": len(items) - added}


def delete_item(item_id):
    repository.ensure_tables()
    return {"ok": True, "deleted": repository.delete_item(item_id)}
