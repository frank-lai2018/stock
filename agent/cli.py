"""python -m agent：手動盤後研究；介面與 CLI 共用 generate_report。"""
from __future__ import annotations

import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import sys

from . import ai, codex_ai, news, storage
from .research import ResearchError, TAIPEI, build_report, line_text, markdown, validate_snapshot
from datetime import date, datetime

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "stockselect" / "backend"


def backend_modules():
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    # 固定 .env 位置，從根目錄或排程啟動都使用同一份設定，不輸出內容。
    from dotenv import load_dotenv
    load_dotenv(BACKEND / ".env")
    from app.services import line_notify
    from app.services.decision import decision_digest
    return decision_digest, line_notify


def read_snapshot(path, requested, digest, *, historical=False):
    if path:
        return json.loads(path.read_text(encoding="utf-8"))
    from app.services.decision import daily_decision as daily
    scan = daily.scan_market(min_amt=20_000_000, recent=3, eps_min=0, include_lin_bojin=True)
    response = digest.build_response(scan, daily.current_holdings(), daily.market_regime(scan.get("as_of")), gate="lin_bojin")
    return digest.make_snapshot(response, scan.get("as_of") if historical else requested)


def generate_report(snapshot, *, state_dir=storage.LOCAL_DIR, use_ai=False, warning_jobs=(), environment,
                    search_news=True, refresh_news=False):
    previous = storage.previous_report(snapshot["profile"], snapshot["response"]["as_of"], state_dir)
    report = build_report(snapshot, previous, warning_jobs)
    cached = storage.same_day_report(report["profile"], report["as_of"], state_dir)
    comparable = ("stocks", "changes", "market", "warnings", "baseline_date", "counts")
    provider = environment.environment_value("STOCK_AGENT_PROVIDER") or "codex"
    model = (environment.environment_value("STOCK_AGENT_CODEX_MODEL") or codex_ai.DEFAULT_MODEL
             if provider == "codex" else environment.environment_value("STOCK_AGENT_MODEL") or ai.DEFAULT_MODEL)
    wants_news = bool(search_news and provider == "codex")
    if (use_ai and cached and cached["ai"].get("status") == "completed" and cached["ai"].get("model") == model
            and cached["ai"].get("provider", "openai") == provider
            and not (wants_news and refresh_news)
            and (provider != "codex" or cached["ai"].get("analysis_version") == codex_ai.ANALYSIS_VERSION)
            and news.cache_valid(cached["ai"], requested=wants_news)
            and all(cached.get(k) == report[k] for k in comparable)):
        report["ai"] = cached["ai"]
        report["ai_reused"] = True
    elif use_ai:
        try:
            if provider == "codex":
                report["ai"] = codex_ai.analyze(report, model, executable=environment.environment_value("STOCK_AGENT_CODEX_BIN"),
                                                search_news=wants_news)
            elif provider == "openai":
                key = environment.environment_value("OPENAI_API_KEY")
                if not key:
                    raise ResearchError("未設定 OPENAI_API_KEY")
                report["ai"] = ai.analyze(report, key, model)
                report["ai"]["provider"] = "openai"
                report["ai"]["news"] = {"status": "disabled", "message": "OpenAI API 模式暫不提供新聞搜尋；切換 codex 模式可使用。"}
            else:
                raise ResearchError("STOCK_AGENT_PROVIDER 只接受 codex 或 openai")
        except ResearchError as exc:
            report["ai"] = {"status": "unconfigured" if str(exc) == "未設定 OPENAI_API_KEY" else "failed",
                            "provider": provider, "message": str(exc) + "；已保留規則報告。"}
        except Exception:
            report["ai"] = {"status": "failed", "provider": provider, "message": "AI 判讀處理異常；已保留規則報告。"}
    report["line_text"] = line_text(report)
    return report


def run_research(snapshot, args, environment):
    report = generate_report(snapshot, state_dir=args.state_dir,
                             use_ai=not args.no_ai and (not args.dry_run or args.with_ai),
                             search_news=not args.no_news, refresh_news=args.refresh_news,
                             warning_jobs=[x for x in args.warning_jobs.split(",") if x], environment=environment)
    if args.dry_run:
        print("[預覽：未保存、未推播]\n" + markdown(report))
    else:
        path = storage.save_report(report, args.state_dir)
        if args.output:
            args.output.write_text(json.dumps(report, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        print(f"Agent：行情 {report['as_of']}｜AI {report['ai']['status']}｜報告 {path}")
    return 0


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser(description="盤後選股研究與觀察追蹤 Agent（強哥／趨勢持有60日）")
    parser.add_argument("--snapshot", type=Path, help="既有強哥通知快照；省略則唯讀重算")
    parser.add_argument("--date", help="排程日期；預設台北今天")
    parser.add_argument("--output", type=Path, help="輸出供 LINE 附加的同次研究報告 JSON")
    parser.add_argument("--state-dir", type=Path, default=storage.LOCAL_DIR)
    parser.add_argument("--warning-jobs", default="")
    parser.add_argument("--no-ai", action="store_true", help="只產生規則報告，不呼叫付費模型")
    parser.add_argument("--dry-run", action="store_true", help="只預覽、不保存、不推播；預設也不呼叫 AI")
    parser.add_argument("--with-ai", action="store_true", help="預覽時仍呼叫 AI（會使用所選 AI 來源的額度）")
    parser.add_argument("--no-news", action="store_true", help="AI 只判讀行情快照，不搜尋新聞")
    parser.add_argument("--refresh-news", action="store_true", help="略過一小時新聞快取，重新搜尋及判讀")
    args = parser.parse_args(argv)
    try:
        digest, environment = backend_modules()
        today = datetime.now(TAIPEI).date()
        requested = date.fromisoformat(args.date) if args.date else today
        snapshot = read_snapshot(args.snapshot, requested, digest, historical=args.dry_run)
        if args.dry_run and not args.date:
            requested = date.fromisoformat(snapshot["requested_date"])
        if not args.dry_run and requested != today:
            print("Agent：歷史／未來排程日略過正式研究。")
            return 0
        if not args.dry_run and snapshot["response"].get("as_of") != str(requested):
            from app.services.notification_calendar import closed_reason
            reason = closed_reason(requested)
            if reason:
                print(f"Agent：{reason}，略過正式研究。")
                return 0
        validate_snapshot(snapshot, requested=requested, digest_version=digest.VERSION, profile=digest.LIN_PROFILE,
                          strategy_version=digest.lin_bojin.VERSION, historical=args.dry_run)
        lock = nullcontext() if args.dry_run else storage.report_lock(snapshot["profile"], str(requested), args.state_dir)
        with lock:
            return run_research(snapshot, args, environment)
    except ResearchError as exc:
        print("Agent：" + str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Agent：處理失敗（{type(exc).__name__}）；未產生當日研究報告。", file=sys.stderr)
        return 1
