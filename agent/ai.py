"""有界限的 Responses API 工具循環；只有讀取快照的工具。"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .research import ResearchError, STATE_LABELS

API_URL = "https://api.openai.com/v1/responses"
DEFAULT_MODEL = "gpt-5-mini"
MAX_TURNS = 5
MAX_TOOL_CALLS = 16


def _tool(name, description, properties=None):
    properties = properties or {}
    return {"type": "function", "name": name, "description": description, "strict": True,
            "parameters": {"type": "object", "properties": properties,
                           "required": list(properties), "additionalProperties": False}}


class ResearchTools:
    def __init__(self, report):
        self.report = report
        self.stocks = {x["stock_id"]: x for x in report["stocks"][:8]}
        self.inspected = set()
        self.trace = []

    def schemas(self):
        return [
            _tool("get_market_context", "取得報告日期、策略設定、大盤狀態、候選統計與資料限制"),
            _tool("list_candidates", "取得本次最多八檔可研究候選，先看引擎狀態，優先配置與可執行名單"),
            _tool("get_changes", "取得與上一份同版本報告比較的名單變化，非每日漲跌報酬"),
            _tool("get_stock_evidence", "取得候選的財報、型態條件、觀察、限制及來源，撰寫判讀前必須查詢",
                  {"stock_id": {"type": "string", "enum": list(self.stocks)}}),
        ]

    def call(self, name, arguments):
        allowed = {"get_market_context", "list_candidates", "get_changes", "get_stock_evidence"}
        if name not in allowed or not isinstance(arguments, dict):
            raise ResearchError("Agent 提出未允許的工具")
        expected = {"stock_id"} if name == "get_stock_evidence" else set()
        if set(arguments) != expected:
            raise ResearchError("Agent 工具參數不符")
        self.trace.append({"tool": name, **arguments})
        if name == "get_market_context":
            return {key: self.report[key] for key in ("as_of", "profile", "market", "counts", "warnings")}
        if name == "list_candidates":
            return [{"stock_id": x["stock_id"], "name": x["name"], "status": STATE_LABELS[x["state"]],
                     "eps": x["eps"], "rs": x["rs"]} for x in self.stocks.values()]
        if name == "get_changes":
            return {"baseline_date": self.report["baseline_date"],
                    "changes": [x for x in self.report["changes"] if x["stock_id"] in self.stocks]}
        sid = arguments["stock_id"]
        if sid not in self.stocks:
            raise ResearchError("Agent 查詢的股票不在本次可研究名單")
        self.inspected.add(sid)
        return self.stocks[sid]


def output_schema(stock_ids):
    return {"type": "object", "properties": {"notes": {"type": "array", "maxItems": 3, "items": {
        "type": "object", "properties": {
            "stock_id": {"type": "string", "enum": stock_ids},
            "explanation": {"type": "string"}, "watch_for": {"type": "string"},
            "evidence_ids": {"type": "array", "items": {"type": "string"}}},
        "required": ["stock_id", "explanation", "watch_for", "evidence_ids"], "additionalProperties": False}}},
        "required": ["notes"], "additionalProperties": False}


def _request(payload, key, *, opener=urlopen):
    request = Request(API_URL, data=json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8"),
                      headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}, method="POST")
    try:
        with opener(request, timeout=45) as response:
            return json.load(response)
    except HTTPError as exc:
        # 錯誤本文可能回顯輸入，僅輸出狀態碼。
        raise ResearchError(f"OpenAI 呼叫失敗（HTTP {exc.code}）") from None
    except (URLError, TimeoutError, OSError):
        raise ResearchError("OpenAI 網路連線失敗或逾時") from None
    except (TypeError, ValueError, UnicodeError):
        raise ResearchError("OpenAI 回應格式異常") from None


def validate_notes(result, tools):
    notes = result.get("notes")
    if not isinstance(notes, list) or len(notes) > 3:
        raise ResearchError("AI 判讀格式或筆數不符")
    seen = set()
    for note in notes:
        sid = note.get("stock_id")
        if sid not in tools.inspected or sid in seen:
            raise ResearchError("AI 判讀未查證股票或重複列出股票")
        seen.add(sid)
        allowed = {x["id"] for x in tools.stocks[sid]["facts"]}
        refs = note.get("evidence_ids")
        if not isinstance(refs, list) or not refs or not set(refs) <= allowed:
            raise ResearchError("AI 判讀引用不存在或不屬於該股的事實")
        for field in ("explanation", "watch_for"):
            if not isinstance(note.get(field), str) or not note[field].strip() or len(note[field]) > 180:
                raise ResearchError("AI 判讀文字過長或缺漏")
    return notes


def analyze(report, key, model=DEFAULT_MODEL, *, request_fn=None):
    if not report["stocks"]:
        return {"status": "skipped", "message": "本次無候選，保留空名單與追蹤變化；未呼叫 AI。"}
    tools = ResearchTools(report)
    instructions = (Path(__file__).resolve().parent / "prompts.md").read_text(encoding="utf-8")
    history = [{"role": "user", "content": "請查詢工具，完成本次盤後研究。先確認大盤與名單，再查證最多三檔的事實。"}]
    request_fn = request_fn or (lambda payload: _request(payload, key))
    usage = {"input_tokens": 0, "output_tokens": 0}
    for turn in range(MAX_TURNS):
        payload = {"model": model, "store": False, "instructions": instructions, "input": history,
                   "tools": tools.schemas(), "tool_choice": "required" if turn == 0 else "none" if turn == MAX_TURNS - 1 else "auto",
                   "include": ["reasoning.encrypted_content"], "max_output_tokens": 2500,
                   "text": {"format": {"type": "json_schema", "name": "aftermarket_research", "strict": True,
                                       "schema": output_schema(list(tools.stocks))}}}
        if model == DEFAULT_MODEL:
            payload["reasoning"] = {"effort": "low"}
        response = request_fn(payload)
        if response.get("status") != "completed":
            raise ResearchError("AI 未完成研究，保留規則報告")
        for key_name in usage:
            usage[key_name] += int((response.get("usage") or {}).get(key_name) or 0)
        output = response.get("output", [])
        calls = [x for x in output if x.get("type") == "function_call"]
        if calls:
            if len(tools.trace) + len(calls) > MAX_TOOL_CALLS:
                raise ResearchError("Agent 已達工具呼叫上限")
            # store=False 的推理模型須連同 reasoning 項目原樣回傳。
            history.extend(output)
            for call in calls:
                result = tools.call(call["name"], json.loads(call["arguments"]))
                history.append({"type": "function_call_output", "call_id": call["call_id"],
                                "output": json.dumps(result, ensure_ascii=False, allow_nan=False)})
            continue
        texts = [c["text"] for x in output if x.get("type") == "message"
                 for c in x.get("content", []) if c.get("type") == "output_text"]
        try:
            notes = validate_notes(json.loads("".join(texts)), tools)
        except (TypeError, KeyError, ValueError):
            raise ResearchError("AI 最終判讀格式異常") from None
        if not {"get_market_context", "list_candidates"} <= {x["tool"] for x in tools.trace}:
            raise ResearchError("AI 尚未查核大盤與候選清單，保留規則報告")
        return {"status": "completed", "model": model, "notes": notes, "usage": usage, "tool_trace": tools.trace}
    raise ResearchError("Agent 已達研究步驟上限，保留規則報告")
