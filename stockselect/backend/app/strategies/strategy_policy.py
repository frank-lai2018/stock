"""線上策略使用政策；歷史研究仍可重播停用策略，不代表可用實盤。"""
VERSION = "strategy-policy-20261024-v1"
FORWARD_FROM = "2026-10-24"


def policy(mode, gate):
    if mode == "classic":
        status, reason = "disabled", "原始規則歷史研究為負期望，停止配置新部位；保留候選供研究"
    elif gate == "w_bottom":
        status, reason = "disabled", "W 底測右底長短期研究均未證明有效，停止配置新部位"
    else:
        status, reason = "research", "歷史研究不等於樣本外驗證；持續收集固定版本的前向結果"
    return {"status": status, "label": "已停用" if status == "disabled" else "研究中",
            "can_allocate": status != "disabled", "reason": reason, "version": VERSION,
            "validated": False}


def empty_holdings():
    return {"items": [], "stock_ids": set(), "industry_counts": {}, "risk_amount": 0}


def model_settings():
    return {"capital": 1_000_000, "available_capital": 1_000_000, "lot_size": 1,
            "risk_per_trade_pct": 0.75, "max_new_positions": 3, "max_industry_positions": 2,
            "max_position_pct": 25, "max_total_positions": 10, "max_total_risk_pct": 4}
