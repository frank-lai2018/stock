"""券商分點標籤對照：常見本土隔日沖主力分點與八大官股行庫。

可透過 stockselect/backend/.local/broker_tags.json 追加或覆寫自訂隔日沖分點：
  {"daytrade_brokers": {"9268": "凱基-台北", ...}}
"""
from __future__ import annotations

import json
from pathlib import Path

OVERRIDE_PATH = Path(__file__).resolve().parents[1] / ".local" / "broker_tags.json"

# 常見本土隔日沖主力分點（4 碼分點代號，區分大小寫）
DEFAULT_DAYTRADE_BROKERS = {
    "9268": "凱基-台北",
    "9217": "凱基-松山",
    "9236": "凱基-虎尾",
    "9658": "富邦-建國",
    "9692": "富邦-嘉義",
    "9697": "富邦-虎尾",
    "9875": "元大-土城永寧",
    "779Z": "國票-安和",
    "918e": "群益金鼎-大安",
    "918M": "群益金鼎-嘉義",
}

# 八大官股券商總公司前 3 碼代號（對應全部總分公司分點）
GOV_BANK_PREFIXES = {
    "102": "合庫",
    "103": "土銀",
    "104": "臺銀",
    "111": "臺企銀",
    "123": "彰銀",
    "538": "第一金",
    "700": "兆豐",
    "930": "華南永昌",
}


def load_daytrade_brokers():
    brokers = dict(DEFAULT_DAYTRADE_BROKERS)
    if OVERRIDE_PATH.exists():
        try:
            custom = json.loads(OVERRIDE_PATH.read_text(encoding="utf-8"))
            if isinstance(custom, dict) and isinstance(custom.get("daytrade_brokers"), dict):
                brokers.update({str(k).strip(): str(v).strip() for k, v in custom["daytrade_brokers"].items() if str(k).strip()})
        except (OSError, ValueError):
            pass
    return brokers


def is_daytrade_broker(broker_id, daytrade_map=None):
    mapping = load_daytrade_brokers() if daytrade_map is None else daytrade_map
    return str(broker_id or "").strip() in mapping


def is_gov_bank(broker_id):
    code = str(broker_id or "").strip()
    return len(code) >= 3 and code[:3] in GOV_BANK_PREFIXES


def summarize_tags(branches, total_volume_shares):
    """計算隔日沖分點買超占比（占當日總成交股數%）與八大官股淨買賣股數。"""
    daytrade_map = load_daytrade_brokers()
    dt_buy_net = 0
    dt_buyers = []
    gov_net = 0
    for b in branches:
        bid = str(b.get("broker_id") or "").strip()
        net = int(b.get("net") or 0)
        is_dt = is_daytrade_broker(bid, daytrade_map)
        is_gov = is_gov_bank(bid)
        b["is_daytrade"] = is_dt
        b["is_gov_bank"] = is_gov
        if is_dt and net > 0:
            dt_buy_net += net
            dt_buyers.append({
                "broker_id": bid,
                "name": b.get("name") or daytrade_map.get(bid, bid),
                "net_shares": net,
            })
        if is_gov:
            gov_net += net
    dt_buyers.sort(key=lambda x: x["net_shares"], reverse=True)
    vol = float(total_volume_shares or 0)
    dt_pct = round(dt_buy_net / vol * 100.0, 2) if vol > 0 else 0.0
    return {
        "daytrade_buy_shares": dt_buy_net,
        "daytrade_buy_pct": dt_pct,
        "daytrade_buyers": dt_buyers,
        "gov_bank_net_shares": gov_net,
    }
