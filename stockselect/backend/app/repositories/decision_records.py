"""每日決策的保存和查詢（decision_capture、decision_scan_snapshot），以及通知、風險和模擬帳戶用的行情。"""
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
