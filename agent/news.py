"""新聞輸出格式、真實搜尋來源綁定及快取時效；不把模型提供的網址當作已查證來源。"""
from __future__ import annotations

from datetime import date, datetime, timedelta
import hashlib
import ipaddress
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .research import ResearchError, TAIPEI

VERSION = "stock-news-v1"
CACHE_MINUTES = 60
MAX_STOCKS = 3
MAX_ITEMS = 3
KIND_LABELS = {"announcement": "公告／原始發布（AI 分類）", "report": "媒體報導（AI 分類）", "rumor": "未證實消息"}


def schema(stock_ids):
    article = {"type": "object", "properties": {
        "source_ref": {"type": "string"}, "url": {"type": "string"},
        "published_date": {"type": ["string", "null"]},
        "kind": {"type": "string", "enum": list(KIND_LABELS)},
        "summary": {"type": "string"}, "relevance": {"type": "string"}, "watch_for": {"type": "string"}},
        "required": ["source_ref", "url", "published_date", "kind", "summary", "relevance", "watch_for"],
        "additionalProperties": False}
    stock = {"type": "object", "properties": {
        "stock_id": {"type": "string", "enum": stock_ids},
        "window_days": {"type": "integer", "enum": [7, 30]},
        "status": {"type": "string", "enum": ["found", "no_recent", "unavailable"]},
        "items": {"type": "array", "maxItems": MAX_ITEMS, "items": article}},
        "required": ["stock_id", "window_days", "status", "items"], "additionalProperties": False}
    return {"type": "array", "maxItems": MAX_STOCKS, "items": stock}


def canonical_url(value):
    if not isinstance(value, str) or len(value) > 2048 or any(ord(c) < 32 for c in value):
        raise ValueError("invalid URL")
    parts = urlsplit(value)
    host = (parts.hostname or "").lower()
    if (parts.scheme not in ("https", "http") or not host or parts.username or parts.password
            or parts.port not in (None, 80, 443) or "." not in host
            or host.endswith((".local", ".localhost", ".internal"))):
        raise ValueError("invalid URL")
    try:
        if not ipaddress.ip_address(host).is_global:
            raise ValueError("private URL")
    except ValueError as exc:
        if str(exc) == "private URL":
            raise
    query = sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                   if not k.lower().startswith("utm_") and k.lower() not in ("fbclid", "gclid"))
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path or "/", urlencode(query), ""))


def search_sources(events):
    sources, searches = {}, []
    for event in events:
        item = event.get("item") or {}
        if event.get("type") != "item.completed" or item.get("type") != "web_search":
            continue
        action = item.get("action") or {}
        searches.append({"query": str(item.get("query") or action.get("query") or "")[:300],
                         "action": action.get("type", "other")})
        for result in item.get("results") or []:
            if not isinstance(result, dict) or not result.get("ref_id") or not result.get("url"):
                continue
            try:
                url = canonical_url(result["url"])
            except (ValueError, TypeError):
                continue
            sources[result["ref_id"]] = {"url": url, "title": str(result.get("title") or url)[:300],
                                          "domain": urlsplit(url).hostname,
                                          "excerpt": str(result.get("snippet") or "")[:1500]}
    return sources, searches


def validate(groups, notes, events, *, searched_at, as_of):
    sources, trace = search_sources(events)
    if not any(x["action"] == "search" for x in trace):
        raise ResearchError("Codex 未實際執行新聞搜尋；已保留規則報告")
    if not isinstance(groups, list) or len(groups) > MAX_STOCKS:
        raise ResearchError("新聞研究格式或股票數量不符")
    expected = {n["stock_id"] for n in notes}
    if not expected:
        raise ResearchError("新聞研究未選擇任何候選股")
    if (any(not isinstance(g, dict) for g in groups)
            or len({g.get("stock_id") for g in groups}) != len(groups)
            or {g.get("stock_id") for g in groups} != expected):
        raise ResearchError("新聞研究必須對應本次 AI 判讀股票")
    searched = datetime.fromisoformat(searched_at).astimezone(TAIPEI)
    clean, rejected = [], 0
    for group in groups:
        days, status, items = group.get("window_days"), group.get("status"), group.get("items")
        if days not in (7, 30) or status not in ("found", "no_recent", "unavailable") or not isinstance(items, list) or len(items) > MAX_ITEMS:
            raise ResearchError("新聞期間、狀態或筆數不符")
        if (status == "found") != bool(items):
            raise ResearchError("新聞狀態與內容不符")
        accepted, seen = [], set()
        for item in items:
            try:
                source = sources[item["source_ref"]]
                url = canonical_url(item["url"])
                if url != source["url"] or url in seen or item["kind"] not in KIND_LABELS:
                    raise ValueError("unmatched source")
                published = date.fromisoformat(item["published_date"]) if item["published_date"] else None
                if published and not searched.date() - timedelta(days=days - 1) <= published <= searched.date():
                    raise ValueError("outside search window")
                for field in ("summary", "relevance", "watch_for"):
                    if not isinstance(item[field], str) or not item[field].strip() or len(item[field]) > 300:
                        raise ValueError("invalid article text")
                seen.add(url)
                accepted.append({**item, **source, "id": group["stock_id"] + ":news:" + hashlib.sha256(url.encode()).hexdigest()[:12],
                                 "published_date": published.isoformat() if published else None,
                                 "after_market_date": published > date.fromisoformat(as_of) if published else None,
                                 "coverage": "search_excerpt", "date_verification": "model_extracted"})
            except (KeyError, TypeError, ValueError):
                rejected += 1
        clean.append({"stock_id": group["stock_id"], "window_days": days,
                      "status": "partial" if len(accepted) != len(items) else status, "items": accepted})
    return {"version": VERSION, "status": "partial" if rejected or any(g["status"] == "unavailable" for g in clean) else "completed", "searched_at": searched_at,
            "market_as_of": as_of, "cache_minutes": CACHE_MINUTES, "stocks": clean,
            "rejected_items": rejected, "search_trace": trace,
            "limitations": "網址須來自本次搜尋工具實際回傳的來源；日期、分類與摘要由 AI 摘錄，搜尋摘要不代表已核對全文。"}


def cache_valid(ai, *, requested, now=None):
    news = ai.get("news") or {}
    if not requested:
        return news.get("status", "disabled") == "disabled"
    if news.get("version") != VERSION or news.get("status") != "completed":
        return False
    try:
        stamp = datetime.fromisoformat(news["searched_at"])
        current = now or datetime.now(TAIPEI)
        return (stamp.tzinfo is not None and stamp.astimezone(TAIPEI).date() == current.astimezone(TAIPEI).date()
                and 0 <= (current - stamp).total_seconds() < CACHE_MINUTES * 60)
    except (ValueError, KeyError, TypeError):
        return False
