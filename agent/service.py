"""僅在介面 POST 後啟動；狀態查詢與重新整理不會產生研究或呼叫 AI。"""
from copy import deepcopy
from datetime import datetime
from threading import Lock, Thread
from uuid import uuid4

from . import storage
from .cli import backend_modules, generate_report, read_snapshot
from .research import ResearchError, TAIPEI, validate_snapshot


def check_data_ready():
    """先做輕量日期檢查，快照未刷新時不花時間掃完整市場。"""
    from app import db
    row = db.query(
        "SELECT (SELECT max(trade_date) FROM price_daily) AS latest, "
        "min(as_of_date) AS snapshot_min,max(as_of_date) AS snapshot_max,count(*) AS candidates "
        "FROM mv_stock_snapshot WHERE in_universe AND security_type='stock' AND amt20>=20000000")[0]
    if not row["latest"] or not row["candidates"]:
        raise ResearchError("Agent 暫無完整選股資料，請先完成資料更新後重試。")
    if row["snapshot_min"] != row["latest"] or row["snapshot_max"] != row["latest"]:
        raise ResearchError(f"行情已到 {row['latest']}，選股快照尚未同步（{row['snapshot_max'] or '無日期'}）；請先完成夜間資料更新後重試。")


def manual_research(use_ai=False, search_news=True, refresh_news=False):
    digest, environment = backend_modules()
    check_data_ready()
    # 手動研究使用最新完整行情日，週末也可研究前一個交易日；健康檢查仍須通過。
    snapshot = read_snapshot(None, datetime.now(TAIPEI).date(), digest, historical=True)
    as_of = snapshot["response"].get("as_of")
    validate_snapshot(snapshot, requested=as_of, digest_version=digest.VERSION, profile=digest.LIN_PROFILE,
                      strategy_version=digest.lin_bojin.VERSION, historical=True)
    with storage.report_lock(snapshot["profile"], as_of):
        report = generate_report(snapshot, use_ai=use_ai, environment=environment,
                                 search_news=search_news, refresh_news=refresh_news)
        storage.save_report(report)
    return report


class AgentRunner:
    def __init__(self, worker=manual_research, latest=None):
        self.worker = worker
        self.latest = latest or self._latest
        self.lock = Lock()
        self.state = {"status": "idle", "job_id": None, "use_ai": False,
                      "started_at": None, "finished_at": None, "message": "尚未執行；按下按鈕才會開始研究。"}
        self.report = None
        self.loaded = False

    @staticmethod
    def _latest():
        from app.services.decision.decision_digest import LIN_PROFILE
        return storage.latest_report(LIN_PROFILE)

    def status(self):
        with self.lock:
            if not self.loaded:
                try:
                    self.report = self.latest()
                except Exception:
                    self.report = None
                self.loaded = True
            return {**deepcopy(self.state), "report": deepcopy(self.report)}

    def start(self, use_ai=False, search_news=True, refresh_news=False):
        with self.lock:
            if self.state["status"] == "running":
                raise ResearchError("已有 Agent 研究正在執行，請等待完成。")
            self.loaded = True
            self.state = {"status": "running", "job_id": uuid4().hex, "use_ai": use_ai,
                          "started_at": datetime.now(TAIPEI).isoformat(), "finished_at": None,
                          "search_news": bool(use_ai and search_news), "refresh_news": refresh_news,
                          "message": ("正在檢查行情、搜尋相關新聞並建立研究報告…" if use_ai and search_news else
                                      "正在讀取行情、檢查資料並建立研究報告…")}
            thread = Thread(target=self._run, args=(use_ai, search_news, refresh_news), name="manual-stock-agent", daemon=True)
            try:
                thread.start()
            except Exception:
                self.state.update(status="failed", message="Agent 工作無法啟動，請重試。")
                raise ResearchError(self.state["message"]) from None
            return deepcopy(self.state)

    def _run(self, use_ai, search_news=True, refresh_news=False):
        try:
            report = self.worker(use_ai, search_news=search_news, refresh_news=refresh_news)
            ai_status = report.get("ai", {}).get("status")
            message = ("研究完成；AI 未完成，已保留規則報告。" if ai_status in ("failed", "unconfigured") else "研究報告已完成。")
            with self.lock:
                self.report = report
                self.state.update(status="completed", message=message, finished_at=datetime.now(TAIPEI).isoformat())
        except Exception as exc:
            message = str(exc) if isinstance(exc, ResearchError) else f"研究未完成（{type(exc).__name__}），請確認資料更新後重試。"
            with self.lock:
                self.state.update(status="failed", message=message, finished_at=datetime.now(TAIPEI).isoformat())
