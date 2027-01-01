"""短期掃描快取：同一條件冷啟動只計算一次，每位呼叫者取得獨立副本。"""
from concurrent.futures import Future
from copy import deepcopy
from threading import Lock
from time import monotonic


class ScanCache:
    def __init__(self, ttl=300, max_entries=20):
        self.ttl, self.max_entries = ttl, max_entries
        self.entries, self.pending, self.lock = {}, {}, Lock()

    def get(self, compute, *, force=False, **kwargs):
        key = tuple(sorted(kwargs.items()))
        with self.lock:
            hit = self.entries.get(key)
            if not force and hit and monotonic() - hit[0] < self.ttl:
                return deepcopy(hit[1])
            future = self.pending.get(key)
            if force:
                self.entries.pop(key, None)
                # 強制重算不等待較早的一般掃描；同時重算的請求共用最新工作。
                if future is not None and not getattr(future, "forced", False):
                    future = None
            owner = future is None
            if owner:
                future = self.pending[key] = Future()
                future.forced = force
        if not owner:
            return deepcopy(future.result())
        try:
            result = compute(**kwargs)
            with self.lock:
                # 舊工作較晚完成時，不得蓋回強制重算的結果。
                if self.pending.get(key) is future:
                    self.entries[key] = (monotonic(), result)
                if len(self.entries) > self.max_entries:
                    oldest = min(self.entries, key=lambda k: self.entries[k][0])
                    self.entries.pop(oldest)
            future.set_result(result)
            return deepcopy(result)
        except BaseException as exc:
            future.set_exception(exc)
            raise
        finally:
            with self.lock:
                if self.pending.get(key) is future:
                    self.pending.pop(key, None)
