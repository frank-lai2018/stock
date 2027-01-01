"""手動策略研究：獨立程序、跨程序防重與本機狀態；GET 不啟動或建立檔案。"""
from contextlib import contextmanager
from datetime import date, datetime, timezone
import errno
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from threading import Lock
import traceback
from uuid import uuid4
from zoneinfo import ZoneInfo

from ...paths import BACKEND_DIR, LOCAL_DIR

ROOT = BACKEND_DIR
LOCAL = LOCAL_DIR / "decision_research"
DEFAULT_START = "2024-07-01"
_progress_callback = None
_processes = {}


class ResearchBusy(RuntimeError):
    pass


def stamp():
    return datetime.now(timezone.utc).isoformat()


def normalize_dates(start_date=DEFAULT_START, end_date=None):
    """訊號日期範圍；不把截止日當作出場結算日。呼叫前不建立檔案或程序。"""
    def parse(value, label):
        if type(value) is date:
            return value
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError(f"{label}請使用 YYYY-MM-DD 格式")
        try:
            return date.fromisoformat(value)
        except ValueError:
            raise ValueError(f"{label}不是有效日期") from None

    start = parse(start_date, "訊號起日")
    end = parse(end_date, "訊號截止日") if end_date is not None else None
    today = datetime.now(ZoneInfo("Asia/Taipei")).date()
    if start > today or (end is not None and end > today):
        raise ValueError("研究日期不可晚於今天（台灣時間）")
    if end is not None and start > end:
        raise ValueError("訊號截止日不可早於訊號起日")
    return {"start_date": start.isoformat(), "end_date": end.isoformat() if end else None}


def redact(value):
    return re.sub(r"postgres(?:ql)?://[^\s\"']+", "[已隱藏連線字串]", str(value))


@contextmanager
def file_lock(path, create=True):
    """Windows/POSIX 非阻塞檔案鎖；程序異常結束時由 OS 釋放。"""
    path = Path(path)
    if create:
        path.parent.mkdir(parents=True, exist_ok=True)
    stream = path.open("a+b" if create else "r+b")
    acquired = False
    try:
        if create and path.stat().st_size == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            acquired = True
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise ResearchBusy("已有策略研究或 Walk-forward 正在執行，請等待完成。") from None
            raise
        yield
    finally:
        if acquired:
            stream.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_UN)
        stream.close()


def research_lock(local=None):
    return file_lock((local or LOCAL) / "research.lock")


def _external_running(local):
    path = local / "research.lock"
    if not path.exists():
        return False
    try:
        with file_lock(path, create=False):
            return False
    except ResearchBusy:
        return True


def pid_alive(pid):
    if not pid:
        return False
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel.OpenProcess(0x1000, False, int(pid))
        if not handle:
            return ctypes.get_last_error() == 5  # 沒有權限不推定已結束。
        try:
            code = wintypes.DWORD()
            return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _read(local):
    path = local / "state.json"
    if not path.exists():
        return {"status": "idle", "job_id": None, "message": "按下按鈕才會重跑研究。"}
    return json.loads(path.read_text(encoding="utf-8"))


def _write(local, state):
    local.mkdir(parents=True, exist_ok=True)
    temp = local / f"state.{uuid4().hex}.tmp"
    try:
        temp.write_text(json.dumps(state, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        temp.replace(local / "state.json")
    finally:
        temp.unlink(missing_ok=True)


def status(local=None):
    local = local or LOCAL
    for job, process in list(_processes.items()):
        if process.poll() is not None:
            _processes.pop(job, None)
    state = _read(local)
    if state["status"] == "running" and not pid_alive(state.get("pid")):
        # 啟動中的父程序尚在登記 PID 時，不把這個短暫狀態當成中斷。
        launching = (not state.get("pid") and
                     (datetime.now(timezone.utc) - datetime.fromisoformat(state["started_at"])).total_seconds() < 30)
        if not launching:
            state = {**state, "status": "interrupted", "message": "研究程序已中斷；原報告保留，可重新執行。"}
    external = state["status"] != "running" and _external_running(local)
    return {**state, "external_running": external}


def start(local=None, *, start_date=DEFAULT_START, end_date=None, lot_size=1):
    from ... import config
    from . import research_results
    parameters = normalize_dates(start_date, end_date)
    if lot_size not in (1, 1000):
        raise ValueError("交易單位僅支援零股或整張")
    if lot_size != 1:
        parameters["lot_size"] = lot_size
    local = local or LOCAL
    with file_lock(local / "launch.lock"):
        current = status(local)
        if current["status"] == "running" or current["external_running"]:
            raise ResearchBusy("已有策略研究或 Walk-forward 正在執行，請等待完成。")
        job_id = uuid4().hex
        state = {"status": "running", "job_id": job_id, "pid": None,
                 "fingerprint": research_results.fingerprint(), "started_at": stamp(), "finished_at": None,
                 "stage": "loading", "message": "正在啟動研究並載入歷史資料…", "completed": None, "total": None,
                 "parameters": parameters}
        _write(local, state)
        python = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        command = [str(python) if python.exists() else sys.executable, "-u", "-m", "app.services.decision.research_jobs",
                   "--job-id", job_id]
        env = os.environ.copy()
        env.update(DATABASE_URL=config.DATABASE_URL, PYTHONIOENCODING="utf-8")
        try:
            # 獨立程序不隨 API reload 結束；憑證只走環境變數，不放在指令或回應。
            with (local / f"{job_id}.log").open("ab") as log:
                process = subprocess.Popen(command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                           stdout=log, stderr=subprocess.STDOUT,
                                           creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                                           start_new_session=os.name != "nt")
            _processes[job_id] = process
            state["pid"] = process.pid
            _write(local, state)
        except Exception:
            state.update(status="failed", finished_at=stamp(), message="研究程序無法啟動，請確認 Python 與本機資料夾權限。")
            _write(local, state)
            raise RuntimeError(state["message"]) from None
    return state


def report_progress(stage, message, completed=None, total=None):
    print(message, flush=True)
    if _progress_callback:
        _progress_callback(stage, message, completed, total)


def run_job(job_id, local=None, worker=None, target=None):
    """只由獨立 worker 執行；先產出旁檔，成功且版本一致才替換可讀報告。"""
    from . import research_results
    global _progress_callback
    local = local or LOCAL
    # 等啟動者寫完 PID；非阻塞鎖短暫重試，不占用 HTTP 請求。
    import time
    for attempt in range(100):
        try:
            with file_lock(local / "launch.lock"):
                state = _read(local)
                if state.get("job_id") != job_id or state.get("status") != "running":
                    return 1
                break
        except ResearchBusy:
            if attempt == 99:
                return 1
            time.sleep(0.1)
    state["pid"] = os.getpid()
    staged = local / f"{job_id}.json"
    state_lock = Lock()

    def progress(stage, message, completed, total):
        with state_lock:
            state.update(stage=stage, message=redact(message), completed=completed, total=total)
            _write(local, state)

    try:
        with research_lock(local):
            if research_results.fingerprint() != state["fingerprint"]:
                raise RuntimeError("策略程式已變更，請按重跑取得目前版本的研究。")
            saved_parameters = dict(state.get("parameters", {}))
            lot_size = saved_parameters.pop("lot_size", 1)
            parameters = normalize_dates(**saved_parameters)
            if lot_size != 1:
                parameters["lot_size"] = lot_size
            _progress_callback = progress
            if worker is None:
                import backtest_decision_center as backtest
                sys.argv = [str(ROOT / "backtest_decision_center.py"), "--start", parameters["start_date"], "--workers", "4",
                            "--capital", "1000000", "--lot-size", str(lot_size), "--report-json", str(staged)]
                if parameters["end_date"]:
                    sys.argv += ["--end", parameters["end_date"]]
                backtest.main()
            else:
                worker(staged)
            result = json.loads(staged.read_text(encoding="utf-8"))
            if (research_results.fingerprint() != state["fingerprint"] or
                    result.get("fingerprint") != state["fingerprint"]):
                raise RuntimeError("執行期間策略版本改變，未替換報告；請重新執行。")
            if result.get("status") != "in_sample" or not result.get("variants"):
                raise RuntimeError("研究未產出完整策略報告，原報告保留。")
            result["research_request"] = parameters
            staged.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf-8")
            target = target or research_results.report_path(lot_size)
            target.parent.mkdir(parents=True, exist_ok=True)
            staged.replace(target)
            state.update(status="completed", stage="completed", message="同版本策略研究已完成，報告已更新。",
                         finished_at=stamp(), computed_at=result.get("computed_at"), completed=None, total=None)
            _write(local, state)
        return 0
    except (Exception, SystemExit) as exc:
        print(redact(traceback.format_exc()), file=sys.stderr, flush=True)
        state.update(status="failed", message=("研究未完成：" + redact(exc))[:700], finished_at=stamp())
        _write(local, state)
        return 1
    finally:
        _progress_callback = None
        staged.unlink(missing_ok=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--job-id", required=True)
    args = parser.parse_args()
    # 以正式模組身分執行，讓 backtest 的 progress callback 使用同一個模組。
    from app.services.decision.research_jobs import run_job as execute_job
    raise SystemExit(execute_job(args.job_id))
