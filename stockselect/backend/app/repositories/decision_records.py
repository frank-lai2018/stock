"""每日決策的保存和查詢（decision_capture、decision_scan_snapshot），決策歷史，以及通知、風險和模擬帳戶用的行情。

選股規則用的查詢在 decision_rules.py，那個檔案列入規則版本，這個不列入。
"""
import json

from dotenv import dotenv_values
from psycopg2.extensions import parse_dsn

from .. import db
from ..paths import BACKEND_DIR
from . import portfolio

SCHEMA = """
CREATE TABLE IF NOT EXISTS decision_capture (
    observed_date date NOT NULL, model_version text NOT NULL, mode text NOT NULL,
    gate text NOT NULL, account_kind text NOT NULL CHECK(account_kind IN ('model','personal','notification')),
    capture_version text NOT NULL, response jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(observed_date,model_version,gate,account_kind,capture_version)
);
CREATE INDEX IF NOT EXISTS idx_decision_capture_latest
ON decision_capture(account_kind,mode,gate,observed_date DESC);
CREATE TABLE IF NOT EXISTS decision_scan_snapshot (
    observed_date date NOT NULL, fingerprint text NOT NULL, min_amt bigint NOT NULL,
    scan jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(observed_date,fingerprint,min_amt)
);
"""


def prepare():
    """建立資料表，並讓 .env 裡的帳號可以讀取。只由夜間排程和建表指令呼叫，網頁查詢不建立資料表。"""
    db.execute(SCHEMA)
    value = dotenv_values(BACKEND_DIR / ".env").get("DATABASE_URL")
    role = parse_dsn(value).get("user") if value else None
    if role:
        db.execute('GRANT SELECT ON decision_capture,decision_scan_snapshot TO "' + role.replace('"', '""') + '"')


def exists():
    return bool(db.query("SELECT to_regclass('public.decision_capture') AS t")[0]["t"])


# ---- 每日決策 ----
def save(response, kind, capture_version):
    """已經保存過的不覆蓋；回傳寫入筆數。"""
    return db.execute(
        "INSERT INTO decision_capture(observed_date,model_version,mode,gate,account_kind,capture_version,response) "
        "VALUES(%(d)s,%(v)s,%(m)s,%(g)s,%(k)s,%(c)s,%(r)s::jsonb) ON CONFLICT DO NOTHING",
        {"d": response["as_of"], "v": response["settings"]["model_version"], "m": response["mode"],
         "g": response.get("gate") or "trend_template", "k": kind, "c": capture_version,
         "r": json.dumps(response, ensure_ascii=False, default=str, allow_nan=False)})


def latest(kind, mode, gate, as_of, metadata_only):
    """最近一次保存的決策；metadata_only 不讀取決策內容。"""
    return db.query(
        "SELECT observed_date,created_at,capture_version" + ("" if metadata_only else ",response") + " FROM decision_capture "
        "WHERE account_kind=%(k)s AND mode=%(m)s AND gate=%(g)s "
        "AND (%(d)s::date IS NULL OR observed_date<=%(d)s::date) "
        "ORDER BY observed_date DESC,created_at DESC LIMIT 1",
        {"k": kind, "m": mode, "g": gate, "d": as_of})


def model_captures(day):
    """當天保存的每一份模型決策。"""
    return db.query("SELECT mode,gate,capture_version,response FROM decision_capture WHERE observed_date=%(d)s AND account_kind='model'",{'d':day})


def forward_captures(mode, gate, capture_version, start, latest):
    """同一版規則在當日盤後保存、資料完整的模型決策，由舊到新。"""
    return db.query(
        "SELECT observed_date,response FROM decision_capture WHERE account_kind='model' "
        "AND mode=%(mode)s AND gate=%(gate)s AND capture_version=%(version)s "
        "AND observed_date BETWEEN %(start)s AND %(latest)s "
        "AND response #>> '{account_context,forward_eligible}'='true' "
        "AND response #>> '{data_health,healthy}'='true' "
        "AND created_at>=(observed_date+time '13:30') AT TIME ZONE 'Asia/Taipei' "
        "AND created_at<(observed_date+1)::timestamp AT TIME ZONE 'Asia/Taipei' "
        "ORDER BY observed_date",
        {"mode": mode, "gate": gate, "version": capture_version,
         "start": start, "latest": latest})


# ---- 原始掃描 ----
def scan(day, fingerprint, min_amt):
    """同一版規則在當天保存的掃描，成交金額門檻不高於 min_amt；有好幾份時取最接近的。"""
    return db.query("SELECT scan FROM decision_scan_snapshot WHERE observed_date=%(d)s AND fingerprint=%(f)s "
                    "AND min_amt<=%(a)s ORDER BY min_amt DESC LIMIT 1",
                    {"d":day,"f":fingerprint,"a":min_amt})


def scans(day):
    """當天保存的每一份掃描，由新到舊。"""
    return db.query('SELECT fingerprint,scan,created_at FROM decision_scan_snapshot WHERE observed_date=%(d)s ORDER BY created_at DESC',{'d':day})


def eligible_count(limits):
    """符合成交金額 amt20 和各項基本面下限的股票檔數；下限是 None 表示不限制。"""
    cond=["in_universe","security_type='stock'","amt20>=%(amt20)s"]
    for key in ("eps","rev_yoy","gross_margin_chg"):
        if limits[key] is not None:
            cond.append(f"{key}>=%({key})s")
    return db.query("SELECT count(*)::int AS n FROM mv_stock_snapshot WHERE "+" AND ".join(cond),limits)[0]["n"]


# ---- 決策歷史（decision_signal_log） ----
def _signal_filter(version, gate, only, hidden, stock_id, strategy, outcome, date_from, date_to, selected_only):
    """（WHERE 內容, 參數, 入選欄位的寫法）。條件是 None 表示不限制。

    only 只看一個策略，hidden 是不顯示的策略。
    gate 是 None 時入選結果在主要欄位，否則在 gate_selection 裡那個篩選條件底下。
    """
    cond = ["d.model_version=%(version)s"]
    params = {"version": version}
    if only is not None:
        cond.append("d.strategy=%(own)s")
        params["own"] = only
    if hidden is not None:
        cond.append("NOT (d.strategy = ANY(%(experiments)s))")
        params["experiments"] = hidden
    if gate is None:
        sel = {"is_selected": "d.is_selected", "selection_reason": "d.selection_reason",
               "suggested_shares": "d.suggested_shares", "position_value": "d.position_value"}
    else:
        g = "d.gate_selection->%(gate)s"
        sel = {"is_selected": f"({g}->>'selected')::boolean", "selection_reason": f"({g}->>'reason')",
               "suggested_shares": f"({g}->>'shares')::numeric", "position_value": f"({g}->>'value')::numeric"}
        params["gate"] = gate
    if stock_id is not None:
        cond.append("d.stock_id=%(stock_id)s")
        params["stock_id"] = stock_id
    if strategy is not None:
        cond.append("d.strategy=%(strategy)s")
        params["strategy"] = strategy
    if outcome is not None:
        cond.append("d.outcome_status=%(outcome)s")
        params["outcome"] = outcome
    if date_from is not None:
        cond.append("d.observed_date >= %(date_from)s::date")
        params["date_from"] = date_from
    if date_to is not None:
        cond.append("d.observed_date <= %(date_to)s::date")
        params["date_to"] = date_to
    if selected_only:
        cond.append(f"{sel['is_selected']} IS TRUE")
    return " AND ".join(cond), params, sel


def signal_summary(**filters):
    """各種結果的筆數、入選筆數和平均 R 值；條件見 _signal_filter。"""
    where, params, sel = _signal_filter(**filters)
    return db.query(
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


def signals(limit, **filters):
    """符合條件的訊號，由新到舊，同一天入選的在前；條件見 _signal_filter。"""
    where, params, sel = _signal_filter(**filters)
    return db.query(
        "SELECT d.strategy,d.stock_id,d.observed_date,d.model_version,d.decision_status,"
        "d.score,d.score_bucket,d.pattern,d.entry,d.stop,d.target,d.horizon,d.cost_pct,"
        "d.outcome_status,d.outcome_date,d.outcome_r,d.outcome_days,d.candidate_state,"
        "d.decision_score,d.consensus_count,d.lead_strategy,"
        + ",".join(f"{expr} AS {name}" for name, expr in sel.items()) +
        ",d.snapshot,d.execution_result,d.gate_selection,d.created_at "
        f"FROM decision_signal_log d WHERE {where} "
        f"ORDER BY d.observed_date DESC,{sel['is_selected']} DESC NULLS LAST,d.decision_score DESC NULLS LAST,"
        "d.score DESC,d.stock_id,d.strategy LIMIT %(limit)s", {**params, "limit": limit})


def signal_days(version):
    """最近 120 個訊號日各有幾筆訊號、幾檔股票，由新到舊。"""
    return db.query(
        "SELECT observed_date,count(*)::int AS signals,count(DISTINCT stock_id)::int AS stocks "
        "FROM decision_signal_log WHERE model_version=%(version)s "
        "GROUP BY observed_date ORDER BY observed_date DESC LIMIT 120",
        {"version": version})


def latest_closes(stock_ids):
    """{股票: 最新一天的收盤}"""
    return {r["stock_id"]: r for r in db.query(
        "SELECT DISTINCT ON (stock_id) stock_id,trade_date,close "
        "FROM price_daily WHERE stock_id=ANY(%(ids)s) "
        "ORDER BY stock_id,trade_date DESC", {"ids": stock_ids})}


def profiles(stock_ids):
    """{股票: 選股快照的名稱和產業}"""
    return {r["stock_id"]: r for r in db.query(
        "SELECT stock_id,name,industry FROM mv_stock_snapshot "
        "WHERE stock_id=ANY(%(ids)s)", {"ids": stock_ids})}


def closes_after(stock_ids, day):
    """day 之後（不含當天）的還原收盤，由舊到新。"""
    return db.query(
        "SELECT stock_id,trade_date,adj_close AS close FROM price_daily "
        "WHERE stock_id=ANY(%(ids)s) AND trade_date>%(since)s "
        "ORDER BY stock_id,trade_date", {"ids": stock_ids, "since": day})


# ---- 持股和行情 ----
def admin_trades(as_of):
    """管理者截至 as_of 的交易，包含沒有標記使用者的舊紀錄；交易帳還沒建立時是空的。"""
    if not portfolio.storage_ready():
        return []
    return db.query("SELECT t.id,t.stock_id,t.action,t.trade_date,t.shares,t.price,t.fee,t.tax "
                    "FROM trade_log t LEFT JOIN app_user u ON u.id=t.user_id "
                    "WHERE (t.user_id IS NULL OR u.role='admin') AND t.trade_date<=%(d)s ORDER BY t.trade_date,t.id", {"d": as_of})


def bars(stock_ids, start, end):
    """還原日線，raw_* 是未還原的價格；由舊到新。"""
    return db.query(
        "SELECT stock_id,trade_date,adj_open AS open,adj_high AS high,adj_low AS low,adj_close AS close,"
        " open AS raw_open,high AS raw_high,low AS raw_low,close AS raw_close,volume,amount "
        "FROM price_daily WHERE stock_id=ANY(%(ids)s) AND trade_date BETWEEN %(start)s AND %(end)s "
        "ORDER BY stock_id,trade_date", {"ids": stock_ids, "start": start, "end": end})


def last_bars(stock_ids, day):
    """每檔截至 day 最近 150 根還原日線，由舊到新。"""
    return db.query(
        "SELECT * FROM (SELECT stock_id,trade_date,adj_open AS open,adj_high AS high,adj_low AS low,"
        "adj_close AS close,volume,amount,row_number() OVER(PARTITION BY stock_id ORDER BY trade_date DESC) rn "
        "FROM price_daily WHERE stock_id=ANY(%(ids)s) AND trade_date<=%(d)s) x "
        "WHERE rn<=150 ORDER BY stock_id,trade_date", {"ids": stock_ids, "d": day})


def adjustment_factors(stock_ids, dates):
    """指定日期的還原因子（還原收盤 ÷ 原始收盤）。"""
    return db.query(
        "SELECT stock_id,trade_date,adj_close/NULLIF(close,0) AS factor FROM price_daily "
        "WHERE stock_id=ANY(%(ids)s) AND trade_date=ANY(%(dates)s::date[])",
        {"ids": stock_ids, "dates": dates})
