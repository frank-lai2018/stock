"""選股規則用的 SQL：大盤、每日掃描、訊號紀錄（decision_signal_log）和結算、目前持股、分數校準和研究基準。

這個檔案列入規則版本，只放會影響選股、紀錄和績效的查詢。網頁顯示用的查詢放在其他 repository，改畫面才不會被當成規則變更。
"""
from .. import db

_ensured = False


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


# ---- 大盤和每日掃描 ----
def latest_price_date():
    return db.query("SELECT max(trade_date) AS d FROM price_daily")[0]["d"]


def index_closes(index_id, days, as_of=None):
    """指數截至 as_of 最近 days 個交易日的收盤，由新到舊；沒有指定 as_of 時不限日期。"""
    params = {"id": index_id, "n": days}
    cond = ""
    if as_of:
        cond = " AND trade_date <= %(d)s"
        params["d"] = as_of
    return db.query("SELECT trade_date, close FROM market_index WHERE index_id=%(id)s" + cond +
                    " ORDER BY trade_date DESC LIMIT %(n)s", params)


def snapshots(min_amt, eps_min, revenue_yoy_min, gross_margin_chg_min):
    """符合成交金額和各項基本面下限的個股快照；基本面下限是 None 表示不限制。"""
    cond = ["in_universe", "security_type='stock'", "amt20 >= %(amt)s"]
    params = {"amt": max(0, int(min_amt))}
    if eps_min is not None:
        cond.append("eps >= %(eps)s"); params["eps"] = float(eps_min)
    if revenue_yoy_min is not None:
        cond.append("rev_yoy >= %(rev)s"); params["rev"] = float(revenue_yoy_min)
    if gross_margin_chg_min is not None:
        cond.append("gross_margin_chg >= %(gm)s"); params["gm"] = float(gross_margin_chg_min)
    return db.query(f"SELECT * FROM mv_stock_snapshot WHERE {' AND '.join(cond)}", params)


def scan_bars(stock_ids, since, limit):
    """每檔從 since 起最近 limit 根還原日線，由舊到新；raw_close 是未還原的收盤。"""
    return db.query(
        "SELECT stock_id,trade_date,adj_open AS open,adj_high AS high,adj_low AS low,"
        " adj_close AS close,raw_close,volume,amount FROM ("
        " SELECT stock_id,trade_date,adj_open,adj_high,adj_low,adj_close,close AS raw_close,volume,amount,"
        " row_number() OVER (PARTITION BY stock_id ORDER BY trade_date DESC) rn"
        " FROM price_daily WHERE stock_id=ANY(%(ids)s) AND trade_date>=%(since)s) z"
        " WHERE rn<=%(n)s ORDER BY stock_id,trade_date",
        {"ids": stock_ids, "n": limit, "since": since})


def pattern_backtests():
    """{型態: 20 日歷史統計}，只供顯示；統計表還沒建立時是空的。"""
    exists = db.query("SELECT to_regclass('public.pattern_backtest') AS t")[0]["t"]
    if not exists:
        return {}
    rows = db.query(
        "SELECT pattern,n,win_rate,avg_ret,median_ret,avg_excess,computed_at "
        "FROM pattern_backtest WHERE horizon=20")
    return {r["pattern"]: dict(r) for r in rows}


# ---- 訊號紀錄和結算 ----
def pending_signals(versions, cutoff, force):
    """cutoff 以前還沒有結果的訊號；這個交易日已經檢查過的略過，force 時不略過。"""
    return db.query(
        "SELECT strategy,stock_id,observed_date,model_version,execution_spec "
        "FROM decision_signal_log WHERE outcome_status='pending' AND model_version=ANY(%(versions)s) "
        "AND observed_date<%(cutoff)s AND (%(force)s OR settled_as_of IS NULL OR settled_as_of<%(cutoff)s) "
        "ORDER BY strategy,stock_id,observed_date,model_version",
        {"versions": versions, "cutoff": cutoff, "force": force})


def settlement_bars(stock_ids, since, until):
    """還原日線，raw_* 是未還原的價格；由舊到新。"""
    return db.query(
        "SELECT stock_id,trade_date,open AS raw_open,high AS raw_high,low AS raw_low,close AS raw_close,"
        "adj_open AS open,adj_high AS high,adj_low AS low,adj_close AS close,volume,amount "
        "FROM price_daily WHERE stock_id=ANY(%(ids)s) AND trade_date>=%(since)s AND trade_date<=%(until)s "
        "ORDER BY stock_id,trade_date", {"ids": stock_ids, "since": since, "until": until})


def price_days(since, until):
    """有行情的日期，由舊到新。"""
    return [r["trade_date"] for r in db.query(
        "SELECT DISTINCT trade_date FROM price_daily WHERE trade_date>=%(since)s AND trade_date<=%(until)s "
        "ORDER BY trade_date", {"since": since, "until": until})]


def save_outcomes(rows):
    """寫入結算結果，已經有結果的不覆寫。

    每列是（狀態, 出場日, R 值, 天數, 成交內容, 策略, 股票, 觀察日, 模型版本, 結算到哪一天）。
    """
    db.execute_many(
        "UPDATE decision_signal_log AS d SET outcome_status=v.status,outcome_date=v.outcome_date,"
        "outcome_r=v.outcome_r,outcome_days=v.outcome_days,execution_result=v.result,settled_as_of=v.cutoff,updated_at=now() "
        "FROM (VALUES %s) AS v(status,outcome_date,outcome_r,outcome_days,result,strategy,stock_id,observed_date,model_version,cutoff) "
        "WHERE d.strategy=v.strategy AND d.stock_id=v.stock_id AND d.observed_date=v.observed_date "
        "AND d.model_version=v.model_version AND d.outcome_status='pending' "
        "AND (d.settled_as_of IS NULL OR d.settled_as_of<=v.cutoff)",
        rows, template="(%s,%s::date,%s::numeric,%s::int,%s::jsonb,%s,%s,%s::date,%s,%s::date)",
        advisory_lock=731_904_221, deadlock_retries=2)


def signal_count(day, version):
    return db.query(
        "SELECT count(*)::int AS n FROM decision_signal_log "
        "WHERE observed_date=%(d)s AND model_version=%(v)s",
        {"d": day, "v": version})[0]["n"]


def add_signals(rows):
    """新增訊號。同一天同一筆已經存在時，只補上空白的欄位和新的篩選條件；兩次的規則版本不同就不更新。"""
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
        rows,
        template="(%s,%s,%s::date,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,"
                 "%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s::jsonb)",
        advisory_lock=731_904_221, deadlock_retries=2)


# ---- 目前持股 ----
def trades(user_id=None):
    """交易帳，由舊到新；指定使用者時只取自己的。交易帳還沒建立，或還沒有使用者欄位時是空的。"""
    exists = db.query("SELECT to_regclass('public.trade_log') AS t")[0]["t"]
    if not exists:
        return []
    if user_id is None:
        return db.query(
            "SELECT id,stock_id,action,trade_date,shares,price,fee,tax FROM trade_log ORDER BY trade_date,id")
    has_col = db.query(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_schema='public' AND table_name='trade_log' AND column_name='user_id'"
    )
    if not has_col:
        return []
    return db.query(
        "SELECT id,stock_id,action,trade_date,shares,price,fee,tax "
        "FROM trade_log WHERE user_id=%(uid)s ORDER BY trade_date,id",
        {"uid": user_id},
    )


def holding_snapshots(stock_ids):
    """{股票: 名稱、產業和最新收盤}"""
    return {r["stock_id"]: r for r in db.query(
        "SELECT stock_id,name,industry,close,last_price_date FROM mv_stock_snapshot WHERE stock_id=ANY(%(ids)s)",
        {"ids": stock_ids})}


# ---- 分數校準和研究基準 ----
def calibration_days(version, fingerprint, as_of, horizon):
    """每個訊號日、策略和分數組的結算統計；只計同一版規則，而且到 as_of 已經過了 horizon 個交易日的訊號。"""
    return db.query(
        "SELECT strategy,score_bucket,observed_date,count(*) AS n,array_agg(stock_id) AS stocks,"
        " count(target) AS with_target,count(*) FILTER (WHERE target IS NOT NULL AND outcome_status='win') AS hits,"
        " count(*) FILTER (WHERE outcome_r>0) AS positive_n,sum(outcome_r) AS sum_r "
        "FROM decision_signal_log WHERE model_version=%(version)s "
        "AND execution_spec->>'calibration_fingerprint'=%(fingerprint)s "
        "AND outcome_status IN ('win','loss','timeout','trend') AND outcome_r IS NOT NULL "
        "AND outcome_date<=COALESCE(%(as_of)s::date,CURRENT_DATE) "
        "AND observed_date<=(SELECT trade_date FROM market_index WHERE index_id='TWSE' "
        "AND trade_date<=COALESCE(%(as_of)s::date,CURRENT_DATE) ORDER BY trade_date DESC OFFSET %(horizon)s LIMIT 1) "
        "GROUP BY strategy,score_bucket,observed_date ORDER BY strategy,score_bucket,observed_date",
        {"version": version, "fingerprint": fingerprint, "as_of": as_of, "horizon": horizon})


def benchmark(start):
    """0050 從 start 起的還原開盤和收盤，由舊到新。"""
    return db.query(
        "SELECT trade_date,adj_open AS open,adj_close AS close FROM price_daily "
        "WHERE stock_id='0050' AND trade_date>=%(start)s ORDER BY trade_date", {"start": start})
