"""從同次夜間快照建立可核對的事實；AI 不計算或更動選股條件。"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import date, datetime, timedelta, timezone

from . import VERSION

TAIPEI = timezone(timedelta(hours=8))
STATE_LABELS = {"selected": "配置入選", "ready": "買點通過、未配置", "observation": "提前觀察", "waiting": "等待確認"}


class ResearchError(RuntimeError):
    """可顯示於日誌的錯誤，不包含連線字串或 API 回應本文。"""


def source_hash(snapshot):
    raw = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, default=str, allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError, OverflowError):
        return None


def validate_snapshot(snapshot, *, requested, digest_version, profile, strategy_version,
                      historical=False, now=None):
    """正式產出只使用當日、同版本、12 小時內且已刷新成功的通知快照。"""
    response = snapshot.get("response") or {}
    settings = response.get("settings") or {}
    current = now or datetime.now(TAIPEI)
    created = datetime.fromisoformat(snapshot.get("created_at", ""))
    if (snapshot.get("version") != digest_version or snapshot.get("profile") != profile
            or response.get("lin_bojin_config", {}).get("version") != strategy_version
            or response.get("gate") != "lin_bojin" or response.get("mode") != "trend_hold"
            or settings.get("ranking") != "rs" or settings.get("lot_size") != 1
            or settings.get("latest_quarter_eps_gt") != 0):
        raise ResearchError("Agent 快照策略／版本／EPS 篩選設定不符")
    if snapshot.get("requested_date") != str(requested) or response.get("as_of") != str(requested):
        raise ResearchError("Agent 快照行情日期與排程日不符")
    if date.fromisoformat(str(requested)) > current.date():
        raise ResearchError("Agent 不接受未來行情日期")
    if not historical and (date.fromisoformat(str(requested)) != current.date()
                           or created.tzinfo is None
                           or not 0 <= (current - created).total_seconds() < 12 * 3600):
        raise ResearchError("Agent 快照過期；僅供歷史預覽")
    if response.get("data_health", {}).get("healthy") is not True or response.get("scanned", 0) <= 0:
        raise ResearchError("Agent 所需選股資料尚未更新完成")
    if any((number(x.get("eps")) or 0) <= 0 for x in response.get("items", [])):
        raise ResearchError("Agent 候選必須符合最新單季 EPS > 0")


def _stock(item, as_of):
    sid = str(item["stock_id"])
    info = item.get("lin_bojin") or {}
    observations = info.get("observations") or ([info["observation"]] if info.get("observation") else [])
    observations = [x for x in observations if x.get("eligible")]
    ready = item.get("state") == "ready" and item.get("momentum_ok") is True
    state = "selected" if ready and item.get("selected") else "ready" if ready else "observation" if observations else "waiting"
    checks = [{"label": x.get("label"), "passed": x.get("passed") is True, "reason": x.get("reason")}
              for x in info.get("checks", [])]
    next_steps = [line for c in item.get("entry_conditions", []) if c.get("strategy") == "lin_bojin"
                  for line in c.get("lines", [])]
    blockers = [text for s in item.get("strategies", []) if s.get("key") == "lin_bojin"
                for text in s.get("blockers", [])]
    risks = list(dict.fromkeys([*blockers, *[x.get("volume_note") for x in observations if x.get("volume_note")],
                               *([item["selection_reason"]] if item.get("selection_reason") and state != "selected" else [])]))
    # 只擷取市場／財報事實；不把帳戶淨值、持股、股數、憑證送給模型。
    facts = [
        {"id": f"{sid}:fundamentals", "source": f"decision_snapshot/{as_of}/items/{sid}/eps,rev_yoy,gross_margin_chg",
         "data": {"latest_quarter_eps": number(item.get("eps")), "revenue_yoy_pct": number(item.get("rev_yoy")),
                  "gross_margin_change_pp": number(item.get("gross_margin_chg"))}},
        {"id": f"{sid}:signal", "source": f"decision_snapshot/{as_of}/items/{sid}/lin_bojin",
         "data": {"status": STATE_LABELS[state], "setup": info.get("setup_label"), "pattern": info.get("pattern_name"),
                  "close": number(item.get("raw_close")) or number(item.get("close")), "rs": number(item.get("rs_rating")),
                  "neckline": info.get("neckline"), "volume_ratio": info.get("volume_ratio"), "checks": checks}},
        {"id": f"{sid}:observation", "source": f"decision_snapshot/{as_of}/items/{sid}/lin_bojin/observations",
         "data": observations},
        {"id": f"{sid}:next", "source": f"decision_snapshot/{as_of}/items/{sid}/entry_conditions",
         "data": next_steps},
        {"id": f"{sid}:risk", "source": f"decision_snapshot/{as_of}/items/{sid}/strategies/blockers,selection_reason",
         "data": risks},
    ]
    return {"stock_id": sid, "name": item.get("name") or sid, "state": state,
            "themes": [x["name"] for x in item.get("display_themes", []) if x.get("name")],
            "eps": number(item.get("eps")), "rs": number(item.get("rs_rating")),
            "setup": info.get("setup_label"), "checks": checks, "next_steps": next_steps,
            "risks": risks, "observations": observations, "facts": facts}


def build_report(snapshot, previous=None, warning_jobs=()):
    response = snapshot["response"]
    as_of = response["as_of"]
    stocks = [_stock(x, as_of) for x in response.get("items", []) if x.get("lin_bojin")]
    order = {"selected": 0, "ready": 1, "observation": 2, "waiting": 3}
    stocks.sort(key=lambda x: (order[x["state"]], -(x["rs"] or 0), x["stock_id"]))
    previous = previous if previous and previous.get("profile") == snapshot["profile"] and previous.get("as_of", "") < as_of else None
    before = {x["stock_id"]: x for x in previous["stocks"]} if previous else {}
    current = {x["stock_id"]: x for x in stocks}
    changes = []
    if previous:
        for sid, stock in current.items():
            old = before.get(sid)
            def signal_key(row):
                return (row["state"], row.get("setup"), [(o.get("type"), o.get("signal_date"), o.get("turned"),
                        o.get("exceeds_risk_reference")) for o in row.get("observations", [])])
            kind = "new" if old is None else "changed" if signal_key(old) != signal_key(stock) else "continued"
            changes.append({"stock_id": sid, "name": stock["name"], "kind": kind,
                            "before": old["state"] if old else None, "after": stock["state"]})
        for sid, old in before.items():
            if sid not in current:
                changes.append({"stock_id": sid, "name": old["name"], "kind": "not_listed", "before": old["state"],
                                "after": None, "reason": "本次快照未續列；可能為條件、EPS、流動性或資料範圍改變，不能據此宣稱觸及停損或型態失效"})
    warnings = ["強哥圖卡研究版尚未完成同版本回測及前瞻驗證。",
                "財報公告日期未附於通知快照，報告沿用選股引擎已提供的最新單季資料。"]
    if response.get("total", len(stocks)) > len(response.get("items", [])):
        warnings.append("本次快照有筆數上限，未續列不代表訊號失效。")
    if warning_jobs:
        warnings.append("其他更新未完成：" + "、".join(warning_jobs))
    return {"version": VERSION, "as_of": as_of, "profile": snapshot["profile"],
            "source_hash": source_hash(snapshot), "source_created_at": snapshot["created_at"],
            "created_at": datetime.now(TAIPEI).isoformat(), "strategy": response.get("gate_label") or "強哥圖卡研究版",
            "mode": "trend_hold", "horizon": 60, "eps_rule": "latest_quarter_eps > 0",
            "market": {k: (response.get("market") or {}).get(k) for k in ("above", "close", "ma", "as_of")},
            "scanned": response["scanned"], "counts": {s: sum(x["state"] == s for x in stocks) for s in STATE_LABELS},
            "baseline_date": previous["as_of"] if previous else None, "stocks": stocks, "changes": changes,
            "warnings": warnings, "ai": {"status": "disabled", "message": "規則報告；未使用 AI"}}


def line_text(report):
    counts = report["counts"]
    lines = ["🤖 盤後研究與觀察追蹤", f"資料 {report['as_of']}｜趨勢持有60日｜最新單季EPS>0",
             f"配置 {counts['selected']}｜買點未配置 {counts['ready']}｜提前觀察 {counts['observation']}｜等待 {counts['waiting']}"]
    if report["baseline_date"]:
        kinds = [x["kind"] for x in report["changes"]]
        lines.append(f"對照 {report['baseline_date']}：新增{kinds.count('new')}、狀態改變{kinds.count('changed')}、未續列{kinds.count('not_listed')}")
        lines.append("未續列只表示本次名單變動，須再核對原因。")
    else:
        lines.append("首次建立追蹤基準；尚無前次報告可比較。")
    ai = report["ai"]
    if ai.get("status") == "completed":
        for note in ai.get("notes", [])[:2]:
            stock = next(x for x in report["stocks"] if x["stock_id"] == note["stock_id"])
            lines += [f"• {stock['stock_id']} {stock['name']}（{STATE_LABELS[stock['state']]}）", note["explanation"],
                      "待核對：" + note["watch_for"]]
    else:
        lines.append(ai.get("message") or "AI 未完成；已保存規則報告。")
    lines.append("完整事實、條件與來源保存在本機 agent/.local/reports。")
    return "\n".join(lines)


def markdown(report):
    lines = [f"# 盤後選股研究 {report['as_of']}", "", f"策略設定：{report['profile']}；最新單季 EPS > 0。",
             f"比較基準：{report['baseline_date'] or '首次執行，無基準'}", "", "## AI 判讀", "",
             report["ai"].get("message", "AI 僅解釋快照事實；訊號與配置由原引擎決定。")]
    for note in report["ai"].get("notes", []):
        lines += ["", f"### {note['stock_id']}", note["explanation"], "待核對：" + note["watch_for"],
                  "依據：" + "、".join(note["evidence_ids"])]
    news = report["ai"].get("news") or {}
    if news.get("searched_at"):
        lines += ["", "## 新聞研究", "", f"行情資料日：{report['as_of']}；新聞搜尋時間：{news['searched_at']}。",
                  "快取：" + ("重用一小時內研究" if report.get("ai_reused") else "本次實際搜尋"),
                  news.get("limitations", "")]
        labels = {"found": "找到相關消息", "no_recent": "未找到近期相關消息", "unavailable": "來源不可用", "partial": "部分來源未通過檢查"}
        for group in news.get("stocks", []):
            lines += ["", f"### {group['stock_id']}｜近 {group['window_days']} 天｜{labels[group['status']]}"]
            for item in group["items"]:
                # 用純文字標題與獨立 URL，避免外部標題破壞 Markdown 連結語法。
                title = str(item["title"]).replace("\n", " ")
                lines += ["", title, f"來源：<{item['url']}>",
                          f"日期：{item['published_date'] or '未確認'}；分類：{item['kind']}；依據：{item['id']}",
                          *(["行情日後消息：屬最新補充，非當時選股已知資訊。"] if item.get("after_market_date") else []),
                          item["summary"], "關聯：" + item["relevance"], "待核對：" + item["watch_for"]]
        if news.get("rejected_items"):
            lines += ["", f"排除 {news['rejected_items']} 則來源、日期或格式不符的消息。"]
    elif news.get("message"):
        lines += ["", "新聞狀態：" + news["message"]]
    lines += ["", "## 名單與變化", "", json.dumps(report["counts"], ensure_ascii=False), ""]
    for change in report["changes"]:
        lines.append(f"- {change['stock_id']} {change['name']}：{change['kind']}；{change.get('before')} → {change.get('after')}")
    for stock in report["stocks"]:
        lines += ["", f"## {stock['stock_id']} {stock['name']}｜{STATE_LABELS[stock['state']]}",
                  f"族群：{'／'.join(stock['themes']) or '待補'}；最新單季 EPS：{stock['eps']}；RS：{stock['rs']}", ""]
        lines += [f"- {'通過' if c['passed'] else '待確認'}：{c['label']}；{c['reason']}" for c in stock["checks"]]
        lines += ["", "接下來確認：", *["- " + x for x in stock["next_steps"]], "", "限制與風險：", *["- " + x for x in stock["risks"]]]
        lines += ["", "可回查的快照事實：", "```json", json.dumps(stock["facts"], ensure_ascii=False, indent=2), "```"]
    lines += ["", "## 資料限制", "", *["- " + x for x in report["warnings"]], "", f"來源 SHA256：{report['source_hash']}"]
    return "\n".join(lines) + "\n"
