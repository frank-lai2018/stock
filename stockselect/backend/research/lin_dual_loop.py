"""Local minute timer. Run from backend with pythonw lin_dual_loop.py. Stop with --stop."""
import datetime as dt
import json
import msvcrt
import os
from pathlib import Path
import subprocess
import sys
import time
from lin_dual_git import begin_round, finish_round

BASE = Path(__file__).resolve().parents[1]
os.chdir(BASE)
D = Path(".local/lin_dual")
D.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(D / "packages"))
import psutil

STOP = D / "stop"
STATUS = D / "status.json"
LOG = D / "history.log"
GUARD = D / "lock"


def status(state, **info):
    data = dict(time=dt.datetime.now().isoformat(timespec="seconds"), pid=os.getpid(), state=state, **info)
    tmp = STATUS.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
    tmp.replace(STATUS)
    with LOG.open("a", encoding="utf8") as f:
        print(json.dumps(data, ensure_ascii=False), file=f)


def tick():
    cpu = max(psutil.cpu_percent(.2) for _ in range(5))
    if cpu >= 40:
        status("busy", cpu=cpu)
        return
    if begin_round(D):
        status("recovered", commit=finish_round(D))
        return
    with (D / "worker.log").open("a", encoding="utf8") as f:
        child = psutil.Popen([sys.executable, "-u", str(Path(__file__).with_name(str(Path(__file__).with_name("research_lin_new.py"))))], stdout=f, stderr=f,
                             stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        peak, count, quiet, worker_seconds = cpu, 0, 0, 0.
        paused = False
        cores = psutil.cpu_count()
        start = time.monotonic()
        try:
            status("running", worker=child.pid, cpu=cpu)
            while child.poll() is None:
                cpu = psutil.cpu_percent(.1)
                peak = max(peak,cpu)
                if child.poll() is not None:
                    break
                if STOP.exists() or time.monotonic() - start > 180:
                    child.kill()
                    break
                times = child.cpu_times()
                worker_seconds = times.user + times.system
                if not paused and cpu >= 50:
                    child.suspend()
                    paused, count = True, count + 1
                    quiet = 0
                elif paused:
                    quiet = quiet+1 if cpu<35 else 0
                    if quiet>=5:
                        child.resume()
                        paused = False
                else:
                    # Reserve half of the single assigned logical CPU for other work.
                    child.suspend()
                    idle_cpu = psutil.cpu_percent(.1)
                    peak = max(peak,idle_cpu)
                    if idle_cpu>=50:
                        paused, count, quiet = True, count+1, 0
                    else:
                        child.resume()
        except psutil.NoSuchProcess:
            pass
        finally:
            if child.poll() is None:
                child.kill()
            code = child.wait()
        elapsed = time.monotonic()-start
        worker_pct = round(100*worker_seconds/(cores*elapsed),2)
        if code==0 and psutil.cpu_percent(.2)>=50:
            status("commit_pending",peak_sample=peak,worker_avg_pct=worker_pct,pauses=count)
            return
        commit = finish_round(D)
        status({0: "completed", 10: "waiting_for_data"}.get(code, "failed"),
               exit=code, commit=commit, pauses=count, peak_sample=peak, worker_avg_pct=worker_pct,
               elapsed=round(elapsed, 2))


def main():
    if "--stop" in sys.argv:
        STOP.touch()
        return
    with GUARD.open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return
        STOP.unlink(missing_ok=True)
        p = psutil.Process()
        if psutil.cpu_count() < 2:
            raise RuntimeError("Need at least two logical processors")
        p.cpu_affinity([p.cpu_affinity()[-1]])
        p.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
            os.environ[k] = "1"
        os.environ["PYTHONUTF8"] = "1"
        while not STOP.exists():
            start = time.monotonic()
            try:
                tick()
            except Exception as exc:
                status("error", error=repr(exc))
            if "--once" in sys.argv:
                return
            while time.monotonic() - start < 60 and not STOP.exists():
                time.sleep(min(1,max(0,60-(time.monotonic()-start))))
        status("stopped")


if __name__ == "__main__":
    main()
