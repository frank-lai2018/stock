"""只由 nightly 保存的模型基準與個人配置；查詢不建立資料表、不改歷史快照。"""
from datetime import datetime, timedelta, timezone

from ...repositories import decision_records as repository
from ...strategies import strategy_policy


def latest(kind="model", mode="momentum", gate="trend_template", as_of=None, metadata_only=False):
    if not repository.exists():
        return None
    rows = repository.latest(kind, mode, gate, as_of, metadata_only)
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
    if not repository.exists():
        return None
    from ...strategies import decision_center
    from . import research_results
    rows = repository.scan(generation[0], research_results.fingerprint(), params["min_amt"])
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
    return {**source,"items":items,"scanned":repository.eligible_count(limits),"scan_source":"nightly"}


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
