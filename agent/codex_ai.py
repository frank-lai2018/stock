"""透過官方 Codex CLI 的 ChatGPT 登入使用帳號額度，不讀取或複製登入 Token。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from datetime import datetime

from .ai import ResearchTools, output_schema, validate_notes
from . import news
from .research import ResearchError, TAIPEI

DEFAULT_MODEL = "gpt-6.2-sol"
TIMEOUT_SECONDS = 180
NEWS_TIMEOUT_SECONDS = 240
ANALYSIS_VERSION = "codex-research-news-v1"


def find_codex(configured=""):
    candidate = configured or shutil.which("codex.exe") or shutil.which("codex")
    if candidate:
        path = Path(candidate).expanduser()
        if path.is_file() and path.suffix.lower() not in (".cmd", ".bat", ".ps1"):
            return str(path.resolve())
        raise ResearchError("Codex 執行檔無效；STOCK_AGENT_CODEX_BIN 請指定 codex.exe 完整路徑")
    # 從一般終端啟動後端時，桌面 App 的 CLI 可能尚未加入 PATH。
    local = os.environ.get("LOCALAPPDATA")
    choices = list((Path(local) / "OpenAI" / "Codex" / "bin").glob("*/codex.exe")) if local else []
    if choices:
        return str(max(choices, key=lambda p: p.stat().st_mtime).resolve())
    raise ResearchError("找不到 Codex CLI；請安裝 Codex 並執行 codex login，以 ChatGPT 帳號登入")


def _environment():
    # 隔離 API 計費及上層 Codex 工作階段；只保留 Codex 自己管理登入所需的 HOME。
    return {k: v for k, v in os.environ.items()
            if not k.upper().startswith("OPENAI_")
            and (not k.upper().startswith("CODEX_") or k.upper() == "CODEX_HOME")}


def _run(command, *, cwd, env, prompt=None, timeout=TIMEOUT_SECONDS):
    try:
        return subprocess.run(command, input=prompt, cwd=cwd, env=env, timeout=timeout,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except subprocess.TimeoutExpired:
        raise ResearchError("Codex 研究逾時；未切換至付費 API") from None
    except OSError:
        raise ResearchError("Codex 無法啟動；請確認執行檔及登入狀態") from None


def analyze(report, model=DEFAULT_MODEL, *, executable="", search_news=True):
    if not report["stocks"]:
        return {"status": "skipped", "provider": "codex", "message": "本次無候選，未使用 Codex 額度。"}
    binary, env = find_codex(executable), _environment()
    tools = ResearchTools(report)
    # CLI 以一次結構化判讀接收同一組唯讀工具結果；不交出 DB 或帳戶資料。
    context = {name: tools.call(name, {}) for name in
               ("get_market_context", "list_candidates", "get_changes")}
    context["get_stock_evidence"] = [tools.call("get_stock_evidence", {"stock_id": sid}) for sid in tools.stocks]
    instructions = (Path(__file__).parent / "prompts.md").read_text(encoding="utf-8")
    started = datetime.now(TAIPEI).isoformat()
    news_instructions = ((Path(__file__).parent / "news_prompts.md").read_text(encoding="utf-8")
                         if search_news else "本次禁止搜尋網路，只根據下方快照產生 notes。")
    prompt = (instructions + "\n\n本次大盤、候選與個股工具結果已由程式預先查詢並附在下方。"
              "不執行命令、不讀檔。\n" + news_instructions
              + f"\n新聞搜尋基準（台北時間）：{started}；行情資料日：{report['as_of']}。\n"
              + json.dumps(context, ensure_ascii=False, allow_nan=False))
    with tempfile.TemporaryDirectory(prefix="stock-agent-codex-") as folder:
        work = Path(folder)
        # 僅詢問官方 CLI 的登入方式，不讀取 auth.json，也不輸出憑證。
        login = _run([binary, "--no-daemon", "-c", 'forced_login_method="chatgpt"', "login", "status"],
                     cwd=folder, env=env, timeout=15)
        if login.returncode or "logged in using chatgpt" not in (login.stdout + login.stderr).lower():
            raise ResearchError("Codex 尚未以 ChatGPT 帳號登入；請執行 codex login，未切換至付費 API")
        schema, output = work / "schema.json", work / "result.json"
        result_schema = output_schema(list(tools.stocks))
        if search_news:
            result_schema["properties"]["news"] = news.schema(list(tools.stocks))
            result_schema["required"].append("news")
        schema.write_text(json.dumps(result_schema), encoding="utf-8")
        command = [binary, "--no-daemon", "exec", "--ignore-user-config", "--ignore-rules",
                   "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only",
                   "--model", model, "--color", "never", "--json",
                   "--output-schema", str(schema), "--output-last-message", str(output)]
        for setting in ('forced_login_method="chatgpt"', 'model_provider="openai"',
                        'approval_policy="never"', 'web_search="live"' if search_news else 'web_search="disabled"',
                        'tools.web_search.context_size="low"',
                        'model_reasoning_effort="low"', "project_doc_max_bytes=0",
                        "features.shell_tool=false", "features.unified_exec=false",
                        "features.apps=false", "features.plugins=false", "features.hooks=false",
                        "features.browser_use=false", "features.computer_use=false",
                        "features.multi_agent=false", "features.multi_agent_v2=false",
                        "features.memories=false", "features.image_generation=false"):
            command.extend(["-c", setting])
        result = _run([*command, "-"], cwd=folder, env=env, prompt=prompt,
                      timeout=NEWS_TIMEOUT_SECONDS if search_news else TIMEOUT_SECONDS)
        # 原始 stderr 可能包含輸入或登入診斷，不對外顯示。
        if result.returncode or not output.is_file():
            raise ResearchError("Codex 研究未完成；請檢查帳號額度、模型權限或連線，未切換至付費 API")
        try:
            payload = json.loads(output.read_text(encoding="utf-8"))
            notes = validate_notes(payload, tools)
            events = [json.loads(line) for line in result.stdout.splitlines() if line.strip().startswith("{")]
            usage = next((x.get("usage", {}) for x in reversed(events) if x.get("type") == "turn.completed"), {})
            news_report = (news.validate(payload.get("news"), notes, events, searched_at=started, as_of=report["as_of"])
                           if search_news else {"status": "disabled", "message": "本次未搜尋新聞。"})
        except (OSError, TypeError, KeyError, ValueError, AttributeError):
            raise ResearchError("Codex 判讀格式或資料引用異常；已保留規則報告") from None
    return {"status": "completed", "provider": "codex", "model": model, "notes": notes,
            "billing": "chatgpt_account", "usage": usage, "tool_trace": tools.trace,
            "analysis_version": ANALYSIS_VERSION, "news": news_report,
            "evidence_delivery": "prefetched",
            "message": ("使用 Codex 帳號額度；已完成新聞搜尋。" if search_news else
                        "使用本機 Codex 登入的 ChatGPT 帳號額度；本次未搜尋新聞。")}
