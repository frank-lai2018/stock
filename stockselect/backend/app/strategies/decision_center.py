"""今日決策中心：盤後訊號、隔日成交與分開保存的策略實驗。

momentum 是 20 日基準；trend_hold 是跌破 50 日線隔日出場、最長 60 日的實驗。
整理突破、週線突破、支撐轉強、W 底測右底是實驗策略：只在自己的篩選條件下使用，各有進場條件與追價上限。
支撐轉強與 W 底測右底的進場是「隔日盤中漲到觸發價才買」（entry_type=buy_stop，只限隔日），出場照模式。
classic 保留策略原本的停損／目標。
各模式使用 v3 版本與 execution 共用成交引擎；舊版紀錄封存保留。
型態先驗只供參考，不影響決策中心突破評分。分數校準與型態先驗分開呈現。
"""
from __future__ import annotations

import json
import math
from copy import deepcopy
from datetime import date, timedelta

from .. import db
from . import consolidation, execution, ledger, lin_bojin, price_action, strategy_policy, support_reclaim, swings, w_bottom, weekly_breakout
from .breakout_rank import score_breakout


LEGACY_MODES = {"classic": "decision-center-v1", "momentum": "decision-center-v2-momentum"}
MODEL_VERSION = "decision-center-v3-classic"
MOMENTUM_VERSION = "decision-center-v3-momentum"
MODES = {"classic": MODEL_VERSION, "momentum": MOMENTUM_VERSION,
         "trend_hold": "decision-center-v3-hold"}
DEFAULT_MODE = "momentum"
HORIZON = 20
ROUND_TRIP_COST = 0.006
MOMENTUM_STOP_PCT = 0.08       # 動能模式固定停損：進場價下 8%（回測 −8% 與 −10% 幾乎相同，取部位較大的 8%）
MARKET_INDEX = "TWSE"          # 加權股價指數；market_index 的 TAIEX 是報酬指數，2026-07 後已停更
MARKET_MA_DAYS = 60
# 動能模式的篩選條件。trend_template 的入選結果存在主要欄位（is_selected 等），其餘存 gate_selection。
# 「兩者都要」回測與 breakout 幾乎相同（521 檔次有 520 檔相同，可執行的突破 98% 已有趨勢模板），未列入。
PRIMARY_GATE = "trend_template"
DEFAULT_GATE = "trend_template"
GATES = {"trend_template": "趨勢模板", "breakout": "型態突破", "consolidation": "整理突破（實驗）",
         "weekly": "週線突破（實驗）", "reclaim": "支撐轉強（實驗）", "w_bottom": "W 底測右底（實驗）",
         "lin_bojin": lin_bojin.LABEL}
GATE_RULES = {
    "trend_template": "可執行訊號＋趨勢模板成立（多頭排列、RS ≥ 70）",
    "breakout": "型態突破可執行（量比 ≥ 1.5、離頸線 5% 內、RS ≥ 70）",
    "consolidation": "趨勢模板＋整理量縮、振幅收縮後突破 20 日高，成交額 ≥1.5 倍；隔日追價上限為平台＋1 ATR",
    "weekly": "週線站上往上的 30 週線、週收盤突破前 52 週最高週收盤（整理 ≥ 6 週）；突破後約 4 週內，"
              "日線收在壓力線～+5% 且為突破週收盤或收盤高於前一日高點才進場；隔日追價上限為壓力線 +5%",
    "reclaim": "強勢股（20 日漲 ≥ 10%、站上往上的 20 日線、近 10 日振幅 ≤ 15% 且收盤離高點 5% 內）"
               "放量黑 K 回測近 5 日支撐、隔天紅 K 收復黑 K 半身；再隔一天盤中漲過紅 K 高點一檔才買，沒到就作廢",
    "w_bottom": "近 20 日曾單日漲 ≥ 8%、自高點回檔 8～15%，縮量回測 5～12 日前的左底（高 0～3%、頸線至少高 6%）；"
                "隔天盤中漲過當日高點一檔才買，開盤高於觸發價 2% 放棄，沒到就作廢",
    "lin_bojin": "日線多方型態或已確認週線前高壓力帶＋RS ≥70＋往上的20日線；首次頸線放量長紅突破、回測頸線再轉強、跳空越過頸線擇一；"
                 "收盤及隔日含滑價成交價均不高於頸線5%，突破後收盤低於固定頸線2%作廢；量縮收復支撐另列提前觀察、不配置部位（圖卡研究版）",
}
# 實驗策略只在自己的篩選條件下使用；其他條件（含原始規則）只用型態突破與裸 K。
GATE_STRATEGY = {"consolidation": "consolidation", "weekly": "weekly", "reclaim": "reclaim", "w_bottom": "w_bottom",
                 "lin_bojin": "lin_bojin"}
BUY_STOP_GATES = ("reclaim", "w_bottom")
EXPERIMENT_KEYS = frozenset(GATE_STRATEGY.values())

_ensured = False


def strategy_used(key, gate, momentum=True):
    """這個策略在此篩選條件下是否使用。"""
    own = GATE_STRATEGY.get(gate) if momentum else None
    return key == own if own else key not in EXPERIMENT_KEYS


def _f(value, default=None):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _iso(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


def score_bucket(score):
    """以 10 分為一組；100 分仍歸在 90-100，避免單獨一格。"""
    s = max(0, min(100, int(_f(score, 0) or 0)))
    lo = min((s // 10) * 10, 90)
    return f"{lo}-{100 if lo == 90 else lo + 9}"


def normalize_mode(mode):
    return mode if mode in MODES else DEFAULT_MODE


def normalize_gate(gate):
    return gate if gate in GATES else DEFAULT_GATE


def ensure_tables():
    global _ensured
    if _ensured:
        return
    db.execute(
        "CREATE TABLE IF NOT EXISTS decision_signal_log ("
        " strategy VARCHAR(24) NOT NULL, stock_id VARCHAR(16) NOT NULL,"
        " observed_date DATE NOT NULL, model_version VARCHAR(40) NOT NULL,"
        " decision_status VARCHAR(16), score NUMERIC, score_bucket VARCHAR(12),"
        " pattern VARCHAR(40), entry NUMERIC, stop NUMERIC, target NUMERIC,"
        " horizon INT NOT NULL DEFAULT 20, cost_pct NUMERIC NOT NULL DEFAULT 0.006,"
        " outcome_status VARCHAR(12) NOT NULL DEFAULT 'pending',"
        " outcome_date DATE, outcome_r NUMERIC, outcome_days INT,"
        " created_at TIMESTAMP DEFAULT now(), updated_at TIMESTAMP DEFAULT now(),"
        " PRIMARY KEY(strategy,stock_id,observed_date,model_version))")
    db.execute(
        "CREATE INDEX IF NOT EXISTS idx_decision_signal_pending "
        "ON decision_signal_log(outcome_status,observed_date)")
    # 舊版只有策略校準所需欄位；以下欄位保存當時的決策畫面，供歷史追蹤回看。
    db.execute(
        "ALTER TABLE decision_signal_log "
        "ADD COLUMN IF NOT EXISTS candidate_state VARCHAR(16),"
        "ADD COLUMN IF NOT EXISTS decision_score NUMERIC,"
        "ADD COLUMN IF NOT EXISTS consensus_count INT,"
        "ADD COLUMN IF NOT EXISTS lead_strategy VARCHAR(24),"
        "ADD COLUMN IF NOT EXISTS is_selected BOOLEAN,"
        "ADD COLUMN IF NOT EXISTS selection_reason TEXT,"
        "ADD COLUMN IF NOT EXISTS suggested_shares NUMERIC,"
        "ADD COLUMN IF NOT EXISTS position_value NUMERIC,"
        "ADD COLUMN IF NOT EXISTS snapshot JSONB,"
        "ADD COLUMN IF NOT EXISTS gate_selection JSONB,"
        "ADD COLUMN IF NOT EXISTS execution_spec JSONB,"
        "ADD COLUMN IF NOT EXISTS execution_result JSONB,"
        "ADD COLUMN IF NOT EXISTS settled_as_of DATE")
    db.execute(
        "CREATE INDEX IF NOT EXISTS idx_decision_signal_observed "
        "ON decision_signal_log(observed_date DESC,stock_id)")
    _ensured = True


def _pattern_backtests():
    exists = db.query("SELECT to_regclass('public.pattern_backtest') AS t")[0]["t"]
    if not exists:
        return {}
    rows = db.query(
        "SELECT pattern,n,win_rate,avg_ret,median_ret,avg_excess,computed_at "
        "FROM pattern_backtest WHERE horizon=20")
    return {r["pattern"]: dict(r) for r in rows}


def market_regime(as_of=None):
    """加權指數與 60 日均線的相對位置；動能模式只在指數站上 60 日線時開新倉。

    資料不足或未更新到 as_of 時 above=None，阻擋新倉。
    """
    params = {"id": MARKET_INDEX, "n": MARKET_MA_DAYS}
    cond = ""
    if as_of:
        cond = " AND trade_date <= %(d)s"
        params["d"] = as_of
    rows = db.query("SELECT trade_date, close FROM market_index WHERE index_id=%(id)s" + cond +
                    " ORDER BY trade_date DESC LIMIT %(n)s", params)
    base = {"index": MARKET_INDEX, "name": "加權指數", "ma_days": MARKET_MA_DAYS}
    if not rows:
        return {**base, "date": None, "close": None, "ma": None, "above": None, "gap_pct": None}
    close = float(rows[0]["close"])
    if as_of and _iso(rows[0]["trade_date"]) != _iso(as_of):
        return {**base, "date": _iso(rows[0]["trade_date"]), "close": round(close, 2),
                "ma": None, "above": None, "gap_pct": None, "reason": "大盤資料未更新到選股日"}
    if len(rows) < MARKET_MA_DAYS:
        return {**base, "date": _iso(rows[0]["trade_date"]), "close": round(close, 2),
                "ma": None, "above": None, "gap_pct": None}
    ma = sum(float(r["close"]) for r in rows) / len(rows)
    return {**base, "date": _iso(rows[0]["trade_date"]), "close": round(close, 2), "ma": round(ma, 2),
            "above": close > ma, "gap_pct": round((close / ma - 1) * 100, 2)}


def _atr14(bars):
    if len(bars) < 15:
        return None
    values = []
    for prev, cur in zip(bars[-15:-1], bars[-14:]):
        pc = float(prev["close"])
        hi, lo = float(cur["high"]), float(cur["low"])
        values.append(max(hi - lo, abs(hi - pc), abs(lo - pc)))
    return round(sum(values) / len(values), 4) if values else None


def _breakout_strategy(snapshot, bars, recent, backtests):
    for key in swings.BULL_KEYS:
        breakout = swings.ALL[key](bars, recent=recent)
        if not breakout or breakout.get("dir") == "bear":
            continue
        breakout["atr14"] = _atr14(bars)
        breakout["current_adj_close"] = round(float(bars[-1]["close"]), 4)
        # 先驗只作資訊；不能把整段歷史回測結果混入當時的入選門檻。
        # 集保千張大戶 2026-07 起才有資料，回測一律為空；實盤也不計，入選分數才和回測一致。
        row = {**snapshot, "breakout": breakout, "pattern": key, "big1000_chg": None}
        decision = score_breakout(row)
        if decision["status"] == "skip":
            return None
        prior = backtests.get(key)
        pattern_prior = None
        if prior:
            pattern_prior = {
                "source": "pattern_20d",
                "n": int(prior.get("n") or 0),
                "positive_rate": _f(prior.get("win_rate")),
                "avg_ret_pct": _f(prior.get("avg_ret")),
                "median_ret_pct": _f(prior.get("median_ret")),
                "avg_excess_pct": _f(prior.get("avg_excess")),
                "computed_at": _iso(prior.get("computed_at")),
            }
        return {
            "key": "breakout", "label": "型態突破", "score": decision["score"],
            "status": decision["status"], "signal_state": "triggered",
            "pattern": key, "pattern_name": swings.PATTERN_NAMES[key],
            "entry": decision["entry"], "stop": decision["stop"],
            "target": decision["target"], "risk_pct": decision["risk_pct"],
            "rr": decision["rr"], "blockers": decision["blockers"],
            "notes": decision["notes"], "parts": decision["parts"],
            "signal_date": breakout.get("breakout_date"), "pattern_prior": pattern_prior,
        }
    return None


def _price_action_strategy(bars, lookback, expiry):
    decision = price_action.analyze(bars, lookback, expiry)
    if not decision or decision.get("direction") != "bull" or decision.get("conclusion") == "skip":
        return None
    return {
        "key": "price_action", "label": "裸 K", "score": decision["score"],
        "status": decision["conclusion"], "signal_state": decision["status"],
        "pattern": decision["pattern"], "pattern_name": decision["pattern_name"],
        "entry": decision["entry"], "stop": decision["stop"],
        "target": decision["target"], "risk_pct": decision["risk_pct"],
        "rr": decision["rr"], "blockers": decision["blockers"],
        "notes": decision["notes"], "parts": decision["parts"],
        "signal_date": decision["signal_date"], "trigger_date": decision["trigger_date"],
        "structure_name": decision["structure_name"], "locations": decision["locations"],
        "pattern_prior": None,
    }


def _weekly_strategy(bars, as_of=None):
    """週線突破只收可進場／等進場點／接近三種狀態；不成立（skip）不列為候選。"""
    setup = weekly_breakout.analyze(bars, as_of)
    return setup if setup and setup["status"] != "skip" else None


def _buy_stop_strategies(bars):
    """支撐轉強、W 底測右底：今天收盤成立就是可執行（隔日盤中漲到觸發價才買）。"""
    return [x for x in (support_reclaim.analyze(bars), w_bottom.analyze(bars)) if x]


def _candidate(snapshot, strategies, current_close=None):
    status_rank = {"priority": 4, "waiting": 3, "watch": 2, "skip": 0}
    lead = max(strategies, key=lambda x: (status_rank.get(x["status"], 0), x["score"]))
    ready = any(x["status"] == "priority" for x in strategies)
    waiting = not ready and any(x["status"] == "waiting" for x in strategies)
    state = "ready" if ready else "waiting" if waiting else "watch"
    consensus_bonus = 6 if len(strategies) > 1 else 0
    return {
        "stock_id": snapshot["stock_id"], "name": snapshot.get("name"),
        "industry": snapshot.get("industry") or "其他",
        # 停損／目標都由還原 K 線產生，進場基準必須使用同一價格座標。
        "close": _f(current_close, _f(snapshot.get("close"))),
        "raw_close": _f(snapshot.get("raw_close"), _f(snapshot.get("close"))),
        "price_factor": _f(snapshot.get("price_factor"), 1.0),
        "price_date": _iso(snapshot.get("price_date")),
        "amt20": _f(snapshot.get("amt20")), "rs_rating": _f(snapshot.get("rs_rating")),
        "eps": _f(snapshot.get("eps")), "eps_ttm": _f(snapshot.get("eps_ttm")),
        "eps_yoy": _f(snapshot.get("eps_yoy")), "rev_yoy": _f(snapshot.get("rev_yoy")),
        "gross_margin": _f(snapshot.get("gross_margin")),
        "gross_margin_chg": _f(snapshot.get("gross_margin_chg")),
        "trend_template": bool(snapshot.get("trend_template")),
        "state": state, "consensus_count": len(strategies),
        "base_score": max(x["score"] for x in strategies),
        "consensus_bonus": consensus_bonus, "calibration_adjustment": 0,
        "decision_score": round(min(100, max(x["score"] for x in strategies) + consensus_bonus), 1),
        "lead_strategy": lead["key"], "strategies": strategies,
        "lin_bojin": next((s.get("lin_bojin") for s in strategies if s["key"] == lin_bojin.KEY), None),
    }


def scan_market(min_amt=20_000_000, recent=3, lookback=5, expiry=5,
                eps_min=None, revenue_yoy_min=None, gross_margin_chg_min=None, include_lin_bojin=False):
    """一次取 320 根 K 棒：型態突破、裸 K、整理突破、支撐轉強、W 底測右底用最後 150 根，週線突破用全部。"""
    cond = ["in_universe", "security_type='stock'", "amt20 >= %(amt)s"]
    params = {"amt": max(0, int(min_amt))}
    if eps_min is not None:
        cond.append("eps >= %(eps)s"); params["eps"] = float(eps_min)
    if revenue_yoy_min is not None:
        cond.append("rev_yoy >= %(rev)s"); params["rev"] = float(revenue_yoy_min)
    if gross_margin_chg_min is not None:
        cond.append("gross_margin_chg >= %(gm)s"); params["gm"] = float(gross_margin_chg_min)
    latest = db.query("SELECT max(trade_date) AS d FROM price_daily")[0]["d"]
    rows = db.query(f"SELECT * FROM mv_stock_snapshot WHERE {' AND '.join(cond)}", params)
    snapshots = {r["stock_id"]: dict(r) for r in rows}
    if not snapshots:
        return {"as_of": _iso(latest), "items": [], "scanned": 0,
                "data_health": {"healthy": bool(latest), "stale_prices": 0}}
    bars_rows = db.query(
        "SELECT stock_id,trade_date,adj_open AS open,adj_high AS high,adj_low AS low,"
        " adj_close AS close,raw_close,volume,amount FROM ("
        " SELECT stock_id,trade_date,adj_open,adj_high,adj_low,adj_close,close AS raw_close,volume,amount,"
        " row_number() OVER (PARTITION BY stock_id ORDER BY trade_date DESC) rn"
        " FROM price_daily WHERE stock_id=ANY(%(ids)s) AND trade_date>=%(since)s) z"
        " WHERE rn<=%(n)s ORDER BY stock_id,trade_date",
        {"ids": list(snapshots), "n": weekly_breakout.BARS_NEEDED,
         "since": weekly_breakout.history_start(latest)})
    grouped = {}
    for row in bars_rows:
        grouped.setdefault(row["stock_id"], []).append(row)
    market_calendar = sorted({row["trade_date"] for row in bars_rows})
    backtests = _pattern_backtests()
    out = []
    stale = 0
    for sid, history in grouped.items():
        bars = history[-150:]
        if len(bars) < 30:
            continue
        if bars[-1]["trade_date"] != latest:
            stale += 1
            continue
        snap = snapshots[sid]
        snap.update(raw_close=bars[-1]["raw_close"], price_date=bars[-1]["trade_date"],
                    price_factor=float(bars[-1]["close"]) / float(bars[-1]["raw_close"]))
        strategies = []
        breakout = _breakout_strategy(snap, bars, max(1, min(int(recent), 25)), backtests)
        if breakout:
            strategies.append(breakout)
        pa = _price_action_strategy(bars, max(1, min(int(lookback), 10)),
                                    max(1, min(int(expiry), 10)))
        if pa:
            strategies.append(pa)
        setup = consolidation.analyze(bars)
        if setup:
            strategies.append(setup)
        weekly = _weekly_strategy(history, latest)
        if weekly:
            strategies.append(weekly)
        strategies += _buy_stop_strategies(bars)
        if include_lin_bojin:
            setup = lin_bojin.analyze(history, snap.get("rs_rating"), market_calendar=market_calendar)
            if setup:
                strategies.append(setup)
        if strategies:
            out.append(_candidate(snap, strategies, bars[-1].get("close")))
    out.sort(key=lambda x: (x["state"] == "ready", x["consensus_count"],
                            x["decision_score"], x.get("amt20") or 0), reverse=True)
    as_of = next((r.get("as_of_date") for r in rows if r.get("as_of_date")), None)
    healthy = latest is not None and as_of == latest
    return {"as_of": _iso(latest), "items": out, "scanned": len(snapshots),
            "data_health": {"healthy": healthy, "snapshot_date": _iso(as_of), "stale_prices": stale,
                            "reason": None if healthy else "選股快照尚未更新到最新行情"}}


def execution_spec(item, strategy, mode=DEFAULT_MODE):
    """保存觀察日原始價格計畫；成交時另依實際開盤重算停損與部位。"""
    momentum = mode != "classic"
    factor = _f(item.get("price_factor"), 1.0) or 1.0
    entry = _f(item.get("raw_close"), _f(item.get("close")))
    spec = {
        "observed_date": None, "entry": entry,
        "stop": entry * (1 - MOMENTUM_STOP_PCT) if momentum else _f(strategy.get("stop"), 0) / factor,
        "target": None if momentum else _f(strategy.get("target"), 0) / factor,
        "stop_pct": MOMENTUM_STOP_PCT if momentum else None,
        "horizon": 60 if mode == "trend_hold" else HORIZON,
        "exit_ma": 50 if mode == "trend_hold" else 0,
        "max_entry": _f(strategy.get("max_entry"), 0) / factor if strategy.get("max_entry") else None,
        "cost_pct": ROUND_TRIP_COST, "slippage": execution.SLIPPAGE,
        "execution_version": execution.EXECUTION_VERSION,
    }
    trigger = _buy_stop_trigger(item, strategy)
    if trigger:
        # 隔日盤中漲到觸發價才買；停損照模式（成交價下 8%），參考進場改用觸發價
        spec.update(entry_type="buy_stop", trigger=trigger, entry=trigger,
                    max_gap_pct=strategy.get("max_gap_pct"), execution_version=execution.BUY_STOP_VERSION)
        if momentum:
            spec["stop"] = trigger * (1 - MOMENTUM_STOP_PCT)
    if strategy.get("key") == lin_bojin.KEY:
        spec.update(strategy_version=lin_bojin.VERSION, lin_bojin=strategy.get("lin_bojin"))
    return spec


def _buy_stop_trigger(item, strategy):
    """隔日盤中買進的觸發價（觀察日原始價）；不是這類策略回 None。"""
    if strategy.get("entry_type") != "buy_stop":
        return None
    factor = _f(item.get("price_factor"), 1.0) or 1.0
    return _f(strategy.get("trigger_raw")) or (_f(strategy.get("trigger"), 0) / factor or None)


def settle_pending(as_of=None, force=False):
    """新版共用隔日成交模型；舊版紀錄保留原結果，不混入新版校準。"""
    ensure_tables()
    cutoff = execution.day(as_of) if as_of else db.query("SELECT max(trade_date) AS d FROM price_daily")[0]["d"]
    if cutoff is None:
        return 0
    pending = db.query(
        "SELECT strategy,stock_id,observed_date,model_version,execution_spec "
        "FROM decision_signal_log WHERE outcome_status='pending' AND model_version=ANY(%(versions)s) "
        "AND observed_date<%(cutoff)s AND (%(force)s OR settled_as_of IS NULL OR settled_as_of<%(cutoff)s) "
        "ORDER BY strategy,stock_id,observed_date,model_version",
        {"versions": list(MODES.values()), "cutoff": cutoff, "force": force})
    if not pending:
        return 0
    since = min(r["observed_date"] for r in pending) - timedelta(days=250)
    ids = sorted({r["stock_id"] for r in pending})
    bars = db.query(
        "SELECT stock_id,trade_date,open AS raw_open,high AS raw_high,low AS raw_low,close AS raw_close,"
        "adj_open AS open,adj_high AS high,adj_low AS low,adj_close AS close,volume,amount "
        "FROM price_daily WHERE stock_id=ANY(%(ids)s) AND trade_date>=%(since)s AND trade_date<=%(until)s "
        "ORDER BY stock_id,trade_date", {"ids": ids, "since": since, "until": cutoff})
    calendar = [r["trade_date"] for r in db.query(
        "SELECT DISTINCT trade_date FROM price_daily WHERE trade_date>=%(since)s AND trade_date<=%(until)s "
        "ORDER BY trade_date", {"since": since, "until": cutoff})]
    by = {}
    for bar in bars:
        by.setdefault(bar["stock_id"], []).append(bar)
    updates, settled = [], 0
    for row in pending:
        spec = row.get("execution_spec")
        if isinstance(spec, str):
            spec = json.loads(spec)
        if not spec:
            continue
        result = execution.simulate(by.get(row["stock_id"], []), spec, calendar, cutoff)
        settled += result["status"] != "pending"
        updates.append((result["status"], result["exit_date"], result["outcome_r"], result["days"],
                        json.dumps(result, ensure_ascii=False, default=_iso),
                        row["strategy"], row["stock_id"], row["observed_date"], row["model_version"], cutoff))
    if updates:
        updates.sort(key=lambda row: (row[5], row[6], row[7], row[8]))
        db.execute_many(
            "UPDATE decision_signal_log AS d SET outcome_status=v.status,outcome_date=v.outcome_date,"
            "outcome_r=v.outcome_r,outcome_days=v.outcome_days,execution_result=v.result,settled_as_of=v.cutoff,updated_at=now() "
            "FROM (VALUES %s) AS v(status,outcome_date,outcome_r,outcome_days,result,strategy,stock_id,observed_date,model_version,cutoff) "
            "WHERE d.strategy=v.strategy AND d.stock_id=v.stock_id AND d.observed_date=v.observed_date "
            "AND d.model_version=v.model_version AND d.outcome_status='pending' "
            "AND (d.settled_as_of IS NULL OR d.settled_as_of<=v.cutoff)",
            updates, template="(%s,%s::date,%s::numeric,%s::int,%s::jsonb,%s,%s,%s::date,%s,%s::date)",
            advisory_lock=731_904_221, deadlock_retries=2)
    return settled


def record_candidates(scan, response=None, mode=DEFAULT_MODE, gate=DEFAULT_GATE, *, calibration_fingerprint=None):
    """保存今天已觸發的觀察與決策快照；同日重整不覆寫第一份快照。

    scan 保留全市場候選，用於策略校準；response 是套用資金、持股與產業限制後
    的畫面結果，用於保存「當時為何入選／未入選」及建議部位。舊呼叫端只傳
    scan 仍可正常累積訊號，只是沒有完整的畫面快照。
    動能類模式以實際隔日成交價下 8% 停損；trend_hold 最長 60 日，其餘 20 日。
    trend_template 寫主要欄位與快照；實驗策略（整理突破、週線突破）另保存追價限制與成交結果。
    其他條件只把入選、理由、部位寫進 gate_selection[gate]，同一筆紀錄先寫先贏。
    """
    ensure_tables()
    observed = scan.get("as_of")
    if not observed:
        return 0
    mode = normalize_mode(mode)
    gate = normalize_gate(gate)
    version = MODES[mode]
    primary = mode == "classic" or gate == PRIMARY_GATE
    rendered = {item["stock_id"]: item for item in (response or {}).get("items", [])}
    values = []
    for item in scan.get("items", []):
        current = _f(item.get("raw_close"), _f(item.get("close")))
        shown = rendered.get(item["stock_id"], item)
        plan = shown.get("position_plan") or {}
        selection = (shown.get("selected"), shown.get("selection_reason"),
                     plan.get("suggested_shares"), plan.get("position_value"))
        snapshot = gate_selection = None
        if primary:
            snapshot = json.dumps(shown, ensure_ascii=False, default=_iso)
        else:
            # 超出畫面 limit 的候選沒有入選結果；不寫，留給之後完整的一次（每晚 limit=500）補上。
            if item["stock_id"] in rendered:
                gate_detail = dict(zip(("selected", "reason", "shares", "value"), selection))
                gate_detail.update(decision_score=shown.get("decision_score"),
                                   candidate_state=shown.get("state"), consensus_count=shown.get("consensus_count"),
                                   lead_strategy=shown.get("lead_strategy"))
                gate_selection = json.dumps(
                    {gate: gate_detail}, ensure_ascii=False)
            selection = (None, None, None, None)
        for strategy in item.get("strategies", []):
            if strategy["key"] == lin_bojin.KEY and (mode == "classic" or gate != lin_bojin.KEY):
                continue  # 圖卡研究版只保存自己的決策快照，不寫入其他主買點的紀錄。
            if strategy.get("signal_state") != "triggered" or strategy.get("status") not in ("priority", "watch"):
                continue
            if mode == "classic" and strategy["key"] in EXPERIMENT_KEYS:
                continue
            spec = execution_spec(item, strategy, mode)
            spec["observed_date"] = observed
            if calibration_fingerprint:
                spec["calibration_fingerprint"] = calibration_fingerprint
            stop, target = spec["stop"], spec["target"]
            basis = spec["entry"] if spec.get("entry_type") == "buy_stop" else current   # 盤中買進記觸發價
            if not basis or not stop or not 0 < stop < basis or (target is not None and target <= basis):
                continue
            # 實驗策略有獨立的追價上限與成交結果，只在它自己的條件下標示入選。
            strategy_selection = selection
            strategy_gate_selection = gate_selection
            if not strategy_used(strategy["key"], gate):
                strategy_selection = (False, "此策略未用於本篩選條件", None, None) if primary else (None, None, None, None)
                if strategy_gate_selection:
                    strategy_gate_selection = json.dumps({gate: {"selected": False, "reason": "此策略未用於本篩選條件"}})
            values.append((strategy["key"], item["stock_id"], observed, version,
                           strategy["status"], strategy["score"], score_bucket(strategy["score"]),
                           strategy.get("pattern"), basis, stop, target, spec["horizon"], ROUND_TRIP_COST,
                           shown.get("state"), shown.get("decision_score"),
                           shown.get("consensus_count"), shown.get("lead_strategy"),
                           *strategy_selection, strategy_gate_selection,
                           json.dumps(shown, ensure_ascii=False, default=_iso)
                           if strategy["key"] == lin_bojin.KEY and strategy_used(strategy["key"], gate) and item["stock_id"] in rendered
                           else snapshot,
                           json.dumps(spec, ensure_ascii=False, default=_iso)))
    if not values:
        return 0
    values.sort(key=lambda row: (row[0], row[1], row[2], row[3]))
    before = db.query(
        "SELECT count(*)::int AS n FROM decision_signal_log "
        "WHERE observed_date=%(d)s AND model_version=%(v)s",
        {"d": observed, "v": version})[0]["n"]
    db.execute_many(
        "INSERT INTO decision_signal_log "
        "(strategy,stock_id,observed_date,model_version,decision_status,score,score_bucket,pattern,"
        " entry,stop,target,horizon,cost_pct,candidate_state,decision_score,consensus_count,"
        " lead_strategy,is_selected,selection_reason,suggested_shares,position_value,"
        " gate_selection,snapshot,execution_spec) "
        "VALUES %s ON CONFLICT (strategy,stock_id,observed_date,model_version) DO UPDATE SET "
        " candidate_state=COALESCE(decision_signal_log.candidate_state,EXCLUDED.candidate_state),"
        " decision_score=COALESCE(decision_signal_log.decision_score,EXCLUDED.decision_score),"
        " consensus_count=COALESCE(decision_signal_log.consensus_count,EXCLUDED.consensus_count),"
        " lead_strategy=COALESCE(decision_signal_log.lead_strategy,EXCLUDED.lead_strategy),"
        " is_selected=COALESCE(decision_signal_log.is_selected,EXCLUDED.is_selected),"
        " selection_reason=COALESCE(decision_signal_log.selection_reason,EXCLUDED.selection_reason),"
        " suggested_shares=COALESCE(decision_signal_log.suggested_shares,EXCLUDED.suggested_shares),"
        " position_value=COALESCE(decision_signal_log.position_value,EXCLUDED.position_value),"
        # jsonb || 右邊的鍵優先：已存在的篩選條件結果不被覆寫，新的條件補進去。
        " gate_selection=NULLIF(COALESCE(EXCLUDED.gate_selection,'{}'::jsonb)"
        "||COALESCE(decision_signal_log.gate_selection,'{}'::jsonb),'{}'::jsonb),"
        " snapshot=COALESCE(decision_signal_log.snapshot,EXCLUDED.snapshot),"
        " execution_spec=COALESCE(decision_signal_log.execution_spec,EXCLUDED.execution_spec),updated_at=now() "
        "WHERE (decision_signal_log.execution_spec->>'calibration_fingerprint') IS NOT DISTINCT FROM "
        "(EXCLUDED.execution_spec->>'calibration_fingerprint')",
        values,
        template="(%s,%s,%s::date,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,"
                 "%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s::jsonb)",
        advisory_lock=731_904_221, deadlock_retries=2)
    after = db.query(
        "SELECT count(*)::int AS n FROM decision_signal_log "
        "WHERE observed_date=%(d)s AND model_version=%(v)s",
        {"d": observed, "v": version})[0]["n"]
    return max(0, int(after) - int(before))


def decision_history(stock_id=None, strategy=None, outcome_status=None,
                     date_from=None, date_to=None, selected_only=False, limit=500, mode=DEFAULT_MODE,
                     gate=DEFAULT_GATE, legacy=False):
    """讀取決策歷史，並用最新收盤估算尚未結算訊號的目前 R。

    動能模式的 gate 只決定「當時是否入選」與理由、部位從哪裡讀；訊號與結算各條件共用。
    """
    mode = normalize_mode(mode)
    gate = normalize_gate(gate)
    version = LEGACY_MODES.get(mode, "no-legacy") if legacy else MODES[mode]
    primary = mode == "classic" or gate == PRIMARY_GATE
    latest = db.query("SELECT max(trade_date) AS d FROM price_daily")[0]["d"]

    cond = ["d.model_version=%(version)s"]
    params = {"version": version, "limit": max(1, min(int(limit), 1000))}
    if not legacy:
        own = GATE_STRATEGY.get(gate) if mode != "classic" else None
        if own:
            cond.append("d.strategy=%(own)s")
            params["own"] = own
        else:
            cond.append("NOT (d.strategy = ANY(%(experiments)s))")
            params["experiments"] = sorted(EXPERIMENT_KEYS)
    if primary:
        sel = {"is_selected": "d.is_selected", "selection_reason": "d.selection_reason",
               "suggested_shares": "d.suggested_shares", "position_value": "d.position_value"}
    else:
        g = "d.gate_selection->%(gate)s"
        sel = {"is_selected": f"({g}->>'selected')::boolean", "selection_reason": f"({g}->>'reason')",
               "suggested_shares": f"({g}->>'shares')::numeric", "position_value": f"({g}->>'value')::numeric"}
        params["gate"] = gate
    if stock_id:
        cond.append("d.stock_id=%(stock_id)s")
        params["stock_id"] = str(stock_id).strip()
    if strategy in ("breakout", "price_action", *EXPERIMENT_KEYS):
        cond.append("d.strategy=%(strategy)s")
        params["strategy"] = strategy
    if outcome_status in ("pending", "win", "loss", "timeout", "trend", "skipped"):
        cond.append("d.outcome_status=%(outcome)s")
        params["outcome"] = outcome_status
    if date_from:
        cond.append("d.observed_date >= %(date_from)s::date")
        params["date_from"] = _iso(date_from)
    if date_to:
        cond.append("d.observed_date <= %(date_to)s::date")
        params["date_to"] = _iso(date_to)
    if selected_only:
        cond.append(f"{sel['is_selected']} IS TRUE")
    where = " AND ".join(cond)

    summary = db.query(
        "SELECT count(*)::int AS total,"
        " count(*) FILTER (WHERE outcome_status='pending')::int AS pending,"
        " count(*) FILTER (WHERE outcome_status='win')::int AS win,"
        " count(*) FILTER (WHERE outcome_status='loss')::int AS loss,"
        " count(*) FILTER (WHERE outcome_status='timeout')::int AS timeout,"
        " count(*) FILTER (WHERE outcome_status='trend')::int AS trend,"
        " count(*) FILTER (WHERE outcome_status='skipped')::int AS skipped,"
        f" count(*) FILTER (WHERE {sel['is_selected']} IS TRUE)::int AS selected,"
        " avg(outcome_r) FILTER (WHERE outcome_status<>'pending') AS avg_r "
        f"FROM decision_signal_log d WHERE {where}", params)[0]
    rows = db.query(
        "SELECT d.strategy,d.stock_id,d.observed_date,d.model_version,d.decision_status,"
        "d.score,d.score_bucket,d.pattern,d.entry,d.stop,d.target,d.horizon,d.cost_pct,"
        "d.outcome_status,d.outcome_date,d.outcome_r,d.outcome_days,d.candidate_state,"
        "d.decision_score,d.consensus_count,d.lead_strategy,"
        + ",".join(f"{expr} AS {name}" for name, expr in sel.items()) +
        ",d.snapshot,d.execution_result,d.gate_selection,d.created_at "
        f"FROM decision_signal_log d WHERE {where} "
        f"ORDER BY d.observed_date DESC,{sel['is_selected']} DESC NULLS LAST,d.decision_score DESC NULLS LAST,"
        "d.score DESC,d.stock_id,d.strategy LIMIT %(limit)s", params)

    ids = sorted({row["stock_id"] for row in rows})
    latest_by_stock = {}
    stock_meta = {}
    bars_by_stock = {}
    if ids:
        for row in db.query(
                "SELECT DISTINCT ON (stock_id) stock_id,trade_date,close "
                "FROM price_daily WHERE stock_id=ANY(%(ids)s) "
                "ORDER BY stock_id,trade_date DESC", {"ids": ids}):
            latest_by_stock[row["stock_id"]] = row
        for row in db.query(
                "SELECT stock_id,name,industry FROM mv_stock_snapshot "
                "WHERE stock_id=ANY(%(ids)s)", {"ids": ids}):
            stock_meta[row["stock_id"]] = row
        if rows:
            since = min(row["observed_date"] for row in rows)
            for bar in db.query(
                    "SELECT stock_id,trade_date,adj_close AS close FROM price_daily "
                    "WHERE stock_id=ANY(%(ids)s) AND trade_date>%(since)s "
                    "ORDER BY stock_id,trade_date", {"ids": ids, "since": since}):
                bars_by_stock.setdefault(bar["stock_id"], []).append(bar)

    items = []
    for raw in rows:
        row = dict(raw)
        gate_detail = row.pop("gate_selection", None) or {}
        if isinstance(gate_detail, str):
            gate_detail = json.loads(gate_detail)
        if not primary:
            for key in ("decision_score", "candidate_state", "consensus_count", "lead_strategy"):
                row[key] = gate_detail.get(gate, {}).get(key)
        replay = row.pop("execution_result", None) or {}
        if isinstance(replay, str):
            replay = json.loads(replay)
        snap = row.pop("snapshot", None) or {}
        if isinstance(snap, str):
            try:
                snap = json.loads(snap)
            except json.JSONDecodeError:
                snap = {}
        meta = stock_meta.get(row["stock_id"], {})
        strategy_snap = next(
            (x for x in snap.get("strategies", []) if x.get("key") == row["strategy"]), {})
        latest_row = latest_by_stock.get(row["stock_id"], {})
        latest_close = _f(latest_row.get("close"))
        entry, stop = _f(row.get("entry")), _f(row.get("stop"))
        unit = entry - stop if entry is not None and stop is not None else None
        current_r = None
        if not legacy and replay.get("current_r") is not None:
            current_r = round(float(replay["current_r"]), 2)
        progress_days = sum(
            1 for bar in bars_by_stock.get(row["stock_id"], [])
            if bar["trade_date"] > row["observed_date"])
        # 快照是 trend_template 的畫面；其他篩選條件不能拿它補入選與部位。
        fallback = snap if primary else {}
        items.append({
            **{key: _iso(value) for key, value in row.items()},
            "name": snap.get("name") or meta.get("name") or row["stock_id"],
            "industry": snap.get("industry") or meta.get("industry") or "其他",
            "pattern_name": strategy_snap.get("pattern_name") or row.get("pattern"),
            "candidate_state": row.get("candidate_state") or fallback.get("state"),
            "decision_score": _f(row.get("decision_score"), _f(fallback.get("decision_score"))),
            "consensus_count": row.get("consensus_count") if row.get("consensus_count") is not None else fallback.get("consensus_count"),
            "is_selected": row.get("is_selected") if row.get("is_selected") is not None else fallback.get("selected"),
            "selection_reason": row.get("selection_reason") or fallback.get("selection_reason"),
            "suggested_shares": _f(row.get("suggested_shares"), _f((fallback.get("position_plan") or {}).get("suggested_shares"))),
            "position_value": _f(row.get("position_value"), _f((fallback.get("position_plan") or {}).get("position_value"))),
            "latest_date": _iso(latest_row.get("trade_date")),
            "latest_close": latest_close,
            "current_r": current_r,
            "progress_days": replay.get("days", min(progress_days, int(row.get("horizon") or HORIZON))),
            "actual_entry": replay.get("actual_entry_raw"), "entry_date": replay.get("entry_date"),
            "actual_exit": replay.get("exit_price_raw"), "net_return": replay.get("net_return"),
            "execution_state": replay.get("execution_state"), "execution_reason": replay.get("reason"),
        })

    dates = db.query(
        "SELECT observed_date,count(*)::int AS signals,count(DISTINCT stock_id)::int AS stocks "
        "FROM decision_signal_log WHERE model_version=%(version)s "
        "GROUP BY observed_date ORDER BY observed_date DESC LIMIT 120",
        {"version": version})
    return {
        "as_of": _iso(latest),
        "count": int(summary.get("total") or 0),
        "summary": {
            "total": int(summary.get("total") or 0),
            "pending": int(summary.get("pending") or 0),
            "win": int(summary.get("win") or 0),
            "loss": int(summary.get("loss") or 0),
            "timeout": int(summary.get("timeout") or 0),
            "trend": int(summary.get("trend") or 0), "skipped": int(summary.get("skipped") or 0),
            "selected": int(summary.get("selected") or 0),
            "avg_r": round(_f(summary.get("avg_r"), 0), 2) if summary.get("avg_r") is not None else None,
        },
        "dates": [{**dict(row), "observed_date": _iso(row["observed_date"])} for row in dates],
        "items": items,
        "model_version": version,
        "mode": mode,
        "gate": gate if mode != "classic" else None,
        "legacy": legacy,
    }


def calibration_rows(mode=DEFAULT_MODE, *, as_of=None):
    from ..services.decision import decision_calibration
    mode = normalize_mode(mode)
    return decision_calibration.rows(MODES[mode], 60 if mode == "trend_hold" else HORIZON, as_of)


def current_holdings(user_id=None, include_legacy_journals=False):
    from ..services.decision import holding_risk

    exists = db.query("SELECT to_regclass('public.trade_log') AS t")[0]["t"]
    if not exists:
        return {"items": [], "stock_ids": set(), "industry_counts": {}}
    if user_id is not None:
        has_col = db.query(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema='public' AND table_name='trade_log' AND column_name='user_id'"
        )
        if not has_col:
            return {"items": [], "stock_ids": set(), "industry_counts": {}}
        transactions = db.query(
            "SELECT id,stock_id,action,trade_date,shares,price,fee,tax "
            "FROM trade_log WHERE user_id=%(uid)s ORDER BY trade_date,id",
            {"uid": int(user_id)},
        )
    else:
        transactions = db.query(
            "SELECT id,stock_id,action,trade_date,shares,price,fee,tax FROM trade_log ORDER BY trade_date,id")
    by = {}
    for txn in transactions:
        by.setdefault(txn["stock_id"], []).append(txn)
    open_positions = {sid: ledger.build(txns) for sid, txns in by.items()}
    open_positions = {sid: pos for sid, pos in open_positions.items() if pos["net_shares"] > 1e-9}
    if not open_positions:
        return {"items": [], "stock_ids": set(), "industry_counts": {}}
    snaps = {r["stock_id"]: r for r in db.query(
        "SELECT stock_id,name,industry,close,last_price_date FROM mv_stock_snapshot WHERE stock_id=ANY(%(ids)s)",
        {"ids": list(open_positions)})}
    items, counts = [], {}
    for sid, pos in open_positions.items():
        snap = snaps.get(sid, {})
        industry = snap.get("industry") or "其他"
        counts[industry] = counts.get(industry, 0) + 1
        close = _f(snap.get("close"))
        items.append({
            "stock_id": sid, "name": snap.get("name") or sid, "industry": industry,
            "shares": pos["net_shares"], "close": close,
            "price_date": _iso(snap.get("last_price_date")),
            "market_value": close * pos["net_shares"] if close is not None else None,
        })
    if user_id is None:
        holding_risk.attach(items, open_positions, MOMENTUM_STOP_PCT)
    else:
        holding_risk.attach(
            items, open_positions, MOMENTUM_STOP_PCT,
            user_id=int(user_id), include_legacy_journals=include_legacy_journals,
        )
    return {"items": items, "stock_ids": set(open_positions), "industry_counts": counts,
            "risk_amount": sum(x["risk_amount"] for x in items),
            "risk_estimated": any(x["risk_estimated"] for x in items)}


def _position_plan(entry, stop, target, capital, risk_per_trade_pct, max_position_pct,
                   lot_size=1000, available_capital=None, exit_rule=None):
    """以進場到停損的價差反推部位。target=None 表示不設目標（動能模式以到期出場）。"""
    entry, stop, target = _f(entry), _f(stop), _f(target)
    if not entry or not stop or not (0 < stop < entry) or (target is not None and target <= entry):
        return {"valid": False, "reason": "進場、停損或目標價無法形成有效多方計畫"}
    unit_risk = entry - stop
    risk_budget = capital * risk_per_trade_pct / 100
    cap_limit = min(capital * max_position_pct / 100,
                    available_capital if available_capital is not None else capital)
    by_risk = math.floor(risk_budget / unit_risk)
    by_capital = math.floor(cap_limit / entry)
    if available_capital is not None:
        by_capital = min(by_capital, math.floor(available_capital / (entry * (1 + ROUND_TRIP_COST / 2))))
    odd_lot = max(0, min(by_risk, by_capital))
    size = max(1, int(lot_size))
    suggested = (odd_lot // size) * size
    if suggested <= 0 and odd_lot > 0 and size > 1:
        suggested = odd_lot
        mode = "零股"
    else:
        mode = "整張" if size >= 1000 else "零股"
    value = suggested * entry
    risk_amount = suggested * unit_risk
    return {
        "valid": suggested > 0, "reason": None if suggested > 0 else "資金或單筆風險額度不足",
        "entry": round(entry, 2), "stop": round(stop, 2),
        "target": round(target, 2) if target is not None else None,
        "rr": round((target - entry) / unit_risk, 2) if target is not None else None,
        "exit_rule": exit_rule,
        "unit_risk": round(unit_risk, 2), "risk_budget": round(risk_budget),
        "suggested_shares": suggested, "board_lot_shares": (odd_lot // 1000) * 1000,
        "odd_lot_capacity": odd_lot, "order_mode": mode,
        "position_value": round(value), "capital_pct": round(value / capital * 100, 1),
        "estimated_entry_cost": round(value * ROUND_TRIP_COST / 2, 2),
        "risk_amount": round(risk_amount), "actual_risk_pct": round(risk_amount / capital * 100, 2),
    }


def _breakout_ready(item):
    """型態突破達可執行（priority）：分數 ≥ 75 且無阻擋（量比 ≥ 1.5、離頸線 0～5%、RS ≥ 70 等，見 score_breakout）。"""
    return any(s["key"] == "breakout" and s["status"] == "priority" for s in item["strategies"])


def _gate_ok(item, gate):
    """動能模式的篩選條件；breakout 可執行本身就是可執行訊號，trend_template 另需任一策略可執行（呼叫端檢查）。
    週線突破、支撐轉強、W 底測右底看自己的條件，不要求日線趨勢模板。"""
    if gate == "breakout":
        return bool(item.get("breakout_ready"))
    if gate in ("weekly", "lin_bojin", *BUY_STOP_GATES):
        return any(s["key"] == gate and s["status"] == "priority" for s in item["strategies"])
    if gate == "consolidation":
        return bool(item.get("trend_template")) and any(
            s["key"] == "consolidation" and s["status"] == "priority" for s in item["strategies"])
    return bool(item.get("trend_template"))


def _gate_reason(item, gate):
    if gate == lin_bojin.KEY:
        setup = next((s for s in item["strategies"] if s["key"] == lin_bojin.KEY), None)
        return (setup.get("blockers") or ["等待頸線突破或回測再轉強"])[0] if setup else "沒有強哥選股條件訊號"
    if gate in BUY_STOP_GATES:
        return "沒有" + GATES[gate].replace("（實驗）", "") + "訊號"
    if gate == "weekly":
        setup = next((s for s in item["strategies"] if s["key"] == "weekly"), None)
        if not setup:
            return "沒有週線突破訊號"
        return "週線突破尚未到日線進場點" + (f"（{setup['blockers'][0]}）" if setup.get("blockers") else "")
    if gate == "consolidation":
        setup = next((s for s in item["strategies"] if s["key"] == "consolidation"), None)
        return ("趨勢模板未成立" if not item.get("trend_template") else
                (setup.get("blockers") or ["整理突破尚未確認"])[0] if setup else "沒有整理突破訊號")
    if gate == "breakout":
        bk = next((s for s in item["strategies"] if s["key"] == "breakout"), None)
        if not bk:
            return "沒有型態突破：篩選條件為型態突破，裸 K 訊號不單獨入選"
        blockers = bk.get("blockers") or []
        return "型態突破只到觀察級" + (f"（{blockers[0]}）" if blockers else "") + "：篩選條件要求型態突破可執行"
    return "趨勢模板未成立：動能模式只在多頭排列、RS ≥ 70 的股票上找進場點"


def method_text(mode, gate=DEFAULT_GATE):
    if mode == "classic":
        return "原始規則：多策略共識 + 可執行狀態 + 現有持股產業上限 + 固定風險部位；分數校準滿 30 筆才影響名次"
    exit_text = "跌破 50 日線後隔日開盤出場，最長 60 日" if mode == "trend_hold" else f"第 {HORIZON} 個交易日收盤出場"
    entry_text = "隔日盤中漲到觸發價才進場（只限隔日）" if gate in BUY_STOP_GATES else "隔日開盤進場"
    return (f"動能模式（篩選：{GATES[gate]}）：{GATE_RULES[gate]}＋加權指數站上 {MARKET_MA_DAYS} 日線才開新倉，"
            f"依 RS 評等排序；{entry_text}、停損實際進場價下 {int(MOMENTUM_STOP_PCT * 100)}%、不設目標，{exit_text}")


def build_decision_response(scan, calibrations, holdings, capital=1_000_000,
                            risk_per_trade_pct=0.75, max_new_positions=3,
                            max_industry_positions=2, max_position_pct=25,
                            lot_size=1000, limit=200, mode=DEFAULT_MODE, market=None, gate=DEFAULT_GATE,
                            available_capital=None, max_total_positions=10, max_total_risk_pct=4,
                            ranking="rs", enforce_policy=False):
    """套用模式規則、持股產業上限與資金限制，挑出本次新倉。

    momentum：ready 且通過篩選條件（gate）者才可入選，加權指數跌破 60 日線時不開新倉，
    依 RS → 決策分 → 成交額排序；出場為進場價下 8% 停損、不設目標、20 日到期。
    gate=trend_template（預設）時裸 K 只在趨勢模板股上當進場時機；breakout 只收可執行的型態突破。
    classic：依共識 → 決策分（含校準）→ 成交額排序，出場用領頭策略自己的停損／目標。
    market 由呼叫端傳入（market_regime(as_of)），回測時可帶入當日的大盤狀態。
    只有本模式／篩選條件用不到的策略（例如趨勢模板下只有整理突破）的股票不列為候選。
    """
    mode = normalize_mode(mode)
    gate = normalize_gate(gate)
    policy = strategy_policy.policy(mode, gate)
    momentum = mode != "classic"
    if ranking not in ("rs", "growth_quality") or (not momentum and ranking != "rs"):
        raise ValueError("排序僅支援 rs／growth_quality；原始規則不支援營收品質排序")
    items = []
    for item in deepcopy(scan.get("items", [])):
        item["strategies"] = [s for s in item["strategies"] if strategy_used(s["key"], gate, momentum)]
        if item["strategies"]:
            items.append(item)
    cmap = {(r["strategy"], r["score_bucket"]): r for r in calibrations}
    for item in items:
        active = item["strategies"]
        item["consensus_count"] = len(active)
        item["consensus_bonus"] = 6 if len(active) > 1 else 0
        item["base_score"] = max((s["score"] for s in active), default=0)
        lead = max(active, key=lambda s: (s["status"] == "priority", s["score"]), default=None)
        item["lead_strategy"] = lead["key"] if lead else None
        item["state"] = ("ready" if any(s["status"] == "priority" for s in active) else
                         "waiting" if any(s["status"] == "waiting" for s in active) else "watch")
        best_live = None
        for strategy in item["strategies"]:
            live = cmap.get((strategy["key"], score_bucket(strategy["score"])))
            strategy["score_calibration"] = live
            if live and (best_live is None or live["n"] > best_live["n"]):
                best_live = live
        # 原始規則需至少 30 個訊號日才小幅調整；動能模式以 RS 排序。
        adjustment = (max(-5, min(5, best_live["avg_r"] * 4))
                      if not momentum and best_live and best_live.get("signal_days", best_live["n"]) >= 30 else 0)
        item["calibration_adjustment"] = round(adjustment, 1)
        item["decision_score"] = round(min(100, item["base_score"] + item["consensus_bonus"] + adjustment), 1)
        item["calibration"] = best_live
        prior = next((x.get("pattern_prior") for x in item["strategies"] if x.get("pattern_prior")), None)
        item["historical_reference"] = best_live or prior
        item["breakout_ready"] = _breakout_ready(item)
        item["momentum_ok"] = _gate_ok(item, gate)

    if momentum:
        def momentum_key(item):
            key = (item["state"] == "ready" and item["momentum_ok"], item["state"] == "ready")
            if ranking == "growth_quality":
                score = (item.get("growth_quality") or {}).get("score")
                key += (score is not None, score or 0)
            return key + (item.get("rs_rating") or 0, item["decision_score"], item.get("amt20") or 0)
        items.sort(key=momentum_key, reverse=True)
    else:
        items.sort(key=lambda x: (x["state"] == "ready", x["consensus_count"],
                                  x["decision_score"], x.get("amt20") or 0), reverse=True)
    market_blocked = momentum and (not market or market.get("above") is not True)
    data_blocked = scan.get("data_health", {}).get("healthy") is False
    exit_rule = ("跌破 50 日線後隔日開盤出場，最長 60 日" if mode == "trend_hold" else
                 f"第 {HORIZON} 個交易日收盤出場") if momentum else None
    held_ids = set(holdings.get("stock_ids", set()))
    industry_counts = dict(holdings.get("industry_counts", {}))
    selected = 0
    remaining = max(0, min(float(capital), float(available_capital))) if available_capital is not None else max(0, float(capital))
    risk_remaining = max(0, float(capital) * max_total_risk_pct / 100 - float(holdings.get("risk_amount") or 0))
    for item in items:
        lead = next((x for x in item["strategies"] if x["key"] == item["lead_strategy"]), {})
        trigger = _buy_stop_trigger(item, lead) if momentum else None
        entry = trigger or _f(item.get("raw_close"), _f(item.get("close"))) or _f(lead.get("entry"))
        if momentum:
            stop = entry * (1 - MOMENTUM_STOP_PCT) if entry else None
            target = None
        else:
            factor = _f(item.get("price_factor"), 1) or 1
            stop = _f(lead.get("stop"), 0) / factor
            target = _f(lead.get("target"), 0) / factor
        item["position_plan"] = _position_plan(
            entry, stop, target, max(1, float(capital)), max(0, min(float(risk_per_trade_pct), risk_remaining / max(1, float(capital)) * 100)),
            max(1, min(100, float(max_position_pct))), lot_size, remaining, exit_rule)
        if momentum and lead.get("max_entry"):
            item["position_plan"]["max_entry"] = round(lead["max_entry"] / (_f(item.get("price_factor"), 1) or 1), 2)
        item["position_plan"]["entry_rule"] = "次交易日開盤；成交後重算停損與股數"
        if trigger:
            gap = _f(lead.get("max_gap_pct"))
            item["position_plan"].update(entry_type="buy_stop", entry_rule=(
                f"次交易日盤中漲到 {trigger:.2f} 才買，沒到就作廢"
                + (f"；開盤高於 {trigger * (1 + gap):.2f} 放棄" if gap else "") + "；成交後重算停損與股數"))
            if gap:
                item["position_plan"]["max_entry"] = round(trigger * (1 + gap), 2)
        item["held"] = item["stock_id"] in held_ids
        item["selected"] = False
        if enforce_policy and not policy["can_allocate"]:
            item["selection_reason"] = policy["reason"]
            item["position_plan"].update(valid=False, suggested_shares=0, position_value=0, risk_amount=0)
        elif data_blocked:
            item["selection_reason"] = scan["data_health"].get("reason") or "必要資料未更新，暫停入選"
            item["position_plan"].update(valid=False, suggested_shares=0, position_value=0, risk_amount=0,
                                         reason=item["selection_reason"])
        elif item["held"]:
            item["selection_reason"] = "目前已持有，列為持股管理而非新倉"
        elif item["state"] != "ready":
            item["selection_reason"] = "訊號仍在等待／觀察，尚未列入可執行名單"
        elif momentum and not item["momentum_ok"]:
            item["selection_reason"] = _gate_reason(item, gate)
        elif market_blocked:
            item["selection_reason"] = (f"加權指數在 {MARKET_MA_DAYS} 日線下，暫停開新倉"
                                        if market and market.get("above") is False else "大盤資料不足或過期，暫停開新倉")
        elif industry_counts.get(item["industry"], 0) >= max(1, int(max_industry_positions)):
            item["selection_reason"] = f"{item['industry']}持股已達產業上限"
        elif len(held_ids) + selected >= max(1, int(max_total_positions)):
            item["selection_reason"] = "已達帳戶總持股上限"
        elif selected >= max(1, int(max_new_positions)):
            item["selection_reason"] = "已達本次新增部位上限"
        elif not item["position_plan"].get("valid"):
            item["selection_reason"] = item["position_plan"].get("reason")
        else:
            item["selected"] = True
            item["selection_reason"] = "通過訊號、產業與部位風險限制"
            selected += 1
            industry_counts[item["industry"]] = industry_counts.get(item["industry"], 0) + 1
            remaining = max(0, remaining - item["position_plan"]["position_value"] - item["position_plan"]["estimated_entry_cost"])
            risk_remaining = max(0, risk_remaining - item["position_plan"]["risk_amount"])
    total = len(items)  # 截到 limit 之前的候選數；畫面表格只列前 limit 檔
    items = items[:max(1, min(int(limit), 500))]
    summary = {
        "selected": sum(1 for x in items if x["selected"]),
        "ready": sum(1 for x in items if x["state"] == "ready"),
        "ready_momentum": sum(1 for x in items if x["state"] == "ready" and x["momentum_ok"]),
        "waiting": sum(1 for x in items if x["state"] == "waiting"),
        "watch": sum(1 for x in items if x["state"] == "watch"),
        "consensus": sum(1 for x in items if x["consensus_count"] > 1),
        "held": len(holdings.get("items", [])),
        "remaining_capital": round(remaining),
        "remaining_risk_budget": round(risk_remaining),
    }
    return {
        "as_of": scan.get("as_of"), "scanned": scan.get("scanned", 0),
        "count": len(items), "total": total, "summary": summary, "items": items,
        "mode": mode, "market": market, "market_blocked": market_blocked,
        "strategy_policy": policy,
        "data_health": scan.get("data_health", {}),
        "gate": gate if momentum else None, "gate_label": GATES[gate] if momentum else None,
        "holdings": {"items": holdings.get("items", []),
                     "industry_counts": holdings.get("industry_counts", {}),
                     "risk_amount": holdings.get("risk_amount", 0)},
        "calibration": calibrations,
        "settings": {
            "capital": float(capital), "risk_per_trade_pct": float(risk_per_trade_pct),
            "available_capital": float(available_capital) if available_capital is not None else float(capital),
            "max_total_positions": int(max_total_positions), "max_total_risk_pct": float(max_total_risk_pct),
            "max_new_positions": int(max_new_positions),
            "max_industry_positions": int(max_industry_positions),
            "max_position_pct": float(max_position_pct), "lot_size": int(lot_size),
            "model_version": MODES[mode], "horizon": 60 if mode == "trend_hold" else HORIZON,
            "round_trip_cost_pct": ROUND_TRIP_COST * 100,
            "stop_pct": MOMENTUM_STOP_PCT * 100 if momentum else None,
            "market_ma_days": MARKET_MA_DAYS if momentum else None,
            "gate": gate if momentum else None,
            "ranking": ranking,
            "execution_version": execution.EXECUTION_VERSION, "slippage_pct_per_side": execution.SLIPPAGE * 100,
        },
        "validation": {"status": "unvalidated", "message": "新版隔日成交／公司行動模型；舊版績效不適用。實驗條件需以同版本回測與前瞻結果驗證。"},
        "method": method_text(mode, gate).replace("依 RS 評等排序", "依營收成長品質分 → RS 排序（實驗；無評分者排後）")
                  if ranking == "growth_quality" else method_text(mode, gate),
    }
