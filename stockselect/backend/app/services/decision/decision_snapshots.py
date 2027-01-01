"""只由 nightly 保存的模型基準與個人配置；查詢不建立資料表、不改歷史快照。"""
import json
from datetime import datetime, timedelta, timezone

from dotenv import dotenv_values
from psycopg2.extensions import parse_dsn

from ... import db
from ...paths import BACKEND_DIR
from ...strategies import strategy_policy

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
    db.execute(SCHEMA)
    value = dotenv_values(BACKEND_DIR / ".env").get("DATABASE_URL")
    role = parse_dsn(value).get("user") if value else None
    if role:
        db.execute('GRANT SELECT ON decision_capture,decision_scan_snapshot TO "' + role.replace('"', '""') + '"')


def exists():
    return bool(db.query("SELECT to_regclass('public.decision_capture') AS t")[0]["t"])


def save(response, kind, capture_version):
    return db.execute(
        "INSERT INTO decision_capture(observed_date,model_version,mode,gate,account_kind,capture_version,response) "
        "VALUES(%(d)s,%(v)s,%(m)s,%(g)s,%(k)s,%(c)s,%(r)s::jsonb) ON CONFLICT DO NOTHING",
        {"d": response["as_of"], "v": response["settings"]["model_version"], "m": response["mode"],
         "g": response.get("gate") or "trend_template", "k": kind, "c": capture_version,
         "r": json.dumps(response, ensure_ascii=False, default=str, allow_nan=False)})


def latest(kind="model", mode="momentum", gate="trend_template", as_of=None, metadata_only=False):
    if not exists():
        return None
    rows = db.query(
        "SELECT observed_date,created_at,capture_version" + ("" if metadata_only else ",response") + " FROM decision_capture "
        "WHERE account_kind=%(k)s AND mode=%(m)s AND gate=%(g)s "
        "AND (%(d)s::date IS NULL OR observed_date<=%(d)s::date) "
        "ORDER BY observed_date DESC,created_at DESC LIMIT 1",
        {"k": kind, "m": mode, "g": gate, "d": as_of})
    if not rows:
        return None
    from . import research_results
    saved = dict(rows[0])
    saved["compatible"] = saved["capture_version"].startswith(research_results.fingerprint() + "/" + strategy_policy.VERSION + "/")
    return saved


def reuse_scan(params, generation):
    """預設型態參數可直接重用nightly原始掃描；基本面門檻在候選上重套。"""
    if generation[0] != generation[1] or not generation[0]:
        return None
    if any(params.get(key, value) != value for key,value in (("recent",3),("lookback",5),("expiry",5))):
        return None
    if not exists():
        return None
    from ...strategies import decision_center
    from . import research_results
    rows = db.query("SELECT scan FROM decision_scan_snapshot WHERE observed_date=%(d)s AND fingerprint=%(f)s "
                    "AND min_amt<=%(a)s ORDER BY min_amt DESC LIMIT 1",
                    {"d":generation[0],"f":research_results.fingerprint(),"a":params["min_amt"]})
    if not rows:
        return None
    source=rows[0]["scan"]
    if source.get("data_health", {}).get("healthy") is not True or source.get("as_of") != str(generation[0]):
        return None
    limits={"eps":params.get("eps_min"),"rev_yoy":params.get("revenue_yoy_min"),
            "gross_margin_chg":params.get("gross_margin_chg_min"),"amt20":params["min_amt"]}
    items=[]
    for item in source["items"]:
        if any(value is not None and (item.get(key) is None or float(item[key])<value) for key,value in limits.items()):
            continue
        strategies=[s for s in item["strategies"] if params.get("include_lin_bojin") or s["key"]!="lin_bojin"]
        if strategies:
            items.append(decision_center._candidate(item,strategies,item["close"]))
    items.sort(key=lambda x:(x["state"]=="ready",x["consensus_count"],x["decision_score"],x.get("amt20") or 0),reverse=True)
    cond=["in_universe","security_type='stock'","amt20>=%(amt20)s"]
    for key in ("eps","rev_yoy","gross_margin_chg"):
        if limits[key] is not None:
            cond.append(f"{key}>=%({key})s")
    count=db.query("SELECT count(*)::int AS n FROM mv_stock_snapshot WHERE "+" AND ".join(cond),limits)[0]["n"]
    return {**source,"items":items,"scanned":count,"scan_source":"nightly"}


def attach_account(response, kind):
    capture_day = datetime.now(timezone(timedelta(hours=8))).date().isoformat()
    response["account_context"] = {
        "kind": kind, "label": "模型基準" if kind == "model" else "個人配置",
        "description": ("每日獨立以100萬元、現金100萬元、無既有持股比較；不是連續投資組合"
                        if kind == "model" else "套用交易帳持股與本次資金設定；畫面調整不寫入歷史"),
        "policy_version": strategy_policy.VERSION,
        # 保守只把當日盤後保存算作前向；歷史補跑不能冒充當時的預測。
        "forward_eligible": (str(response.get("as_of") or "") >= strategy_policy.FORWARD_FROM
                             and str(response.get("as_of")) == capture_day),
    }
    return response
