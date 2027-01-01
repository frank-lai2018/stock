"""看圖練習器：隨機抽一段被截斷的 K 線，先判斷、再揭曉，並累積統計。

為什麼要這個：學裸K最大的問題是「事後諸葛」——看歷史圖時後面早就畫出來了，
怎麼看都覺得理所當然。這裡強制的流程是 **先出手 → 才揭曉 → 記錄對錯**，
累積幾百次之後，你會有自己的判斷勝率，而不是「讀完書覺得自己懂了」。

防作弊設計（重要，否則練假的）：
  1. /new 回傳的 bars **不含未來**，未來只在 /reveal 時另外撈。
  2. 不回傳 stock_id / name，**日期也換成合成時間軸**——看到「2330」或
     「2020-03-19」等於直接看到答案。真實身分存在 DB，揭曉時才給。
  3. **必須先 /answer 才能 /reveal**，避免手滑先看答案再說自己猜對了。
  4. 已揭曉的題目不能改答案（answered_at / revealed_at 都會鎖）。

判定：以 T 日收盤為基準，看 horizon 個交易日後的報酬。
  多→漲為對、空→跌為對、中性→波動在 neutral_band 內為對。
"""
from ..repositories import drill as repository
from ..repositories import stock as stocks
from .errors import ServiceError

NEUTRAL_BAND = 0.03         # 中性判定：|報酬| < 3% 算盤整
SYNTH_START = 946684800     # 2000-01-01 UTC；合成時間軸起點（純粹給圖表用）
SYNTH_STEP = 86400


def _synth(bars, offset=0):
    """把真實日線換成合成時間軸（隱藏年代），只保留 OHLCV。"""
    out = []
    for i, b in enumerate(bars):
        out.append({
            "timestamp": (SYNTH_START + (offset + i) * SYNTH_STEP) * 1000,   # klinecharts 用毫秒
            "open": float(b["open"]), "high": float(b["high"]),
            "low": float(b["low"]), "close": float(b["close"]),
            "volume": int(b["volume"] or 0),
        })
    return out


def new_drill(bars, horizon):
    repository.ensure_tables()
    bars = max(40, min(int(bars), 400))
    horizon = max(1, min(int(horizon), 120))

    for _ in range(12):                       # 少數個股歷史不足，重抽幾次
        row = repository.random_stock()
        if not row:
            raise ServiceError(500, "母體是空的（mv_stock_snapshot 沒資料？）")
        sid = row[0]["stock_id"]
        pick = repository.random_cutoff(sid, bars, horizon)
        if pick:
            break
    else:
        raise ServiceError(500, "抽不到符合長度的樣本，請調小 bars / horizon")

    t = pick[0]["trade_date"]
    hist = repository.bars_until(sid, t, bars)
    if len(hist) < 40:
        raise ServiceError(500, "抽到的樣本歷史不足，請再抽一次")

    rid = repository.add(sid, t, len(hist), horizon)
    return {"id": rid, "horizon": horizon, "bars": _synth(hist),
            "last_close": round(float(hist[-1]["close"]), 2)}


def answer(rid, direction, support, resistance, entry, stop, confidence, note):
    repository.ensure_tables()
    rows = repository.answer_state(rid)
    if not rows:
        raise ServiceError(404, "找不到這題")
    if rows[0]["answered_at"]:
        raise ServiceError(400, "這題已經作答過了，不能改答案")
    if direction not in ("bull", "bear", "neutral"):
        raise ServiceError(400, "dir 需為 bull / bear / neutral")
    repository.save_answer(rid, direction, support, resistance, entry, stop,
                           max(1, min(int(confidence), 5)), (note or "")[:300])
    return {"ok": True}


def reveal(rid):
    repository.ensure_tables()
    rows = repository.find(rid)
    if not rows:
        raise ServiceError(404, "找不到這題")
    r = rows[0]
    if not r["answered_at"]:
        raise ServiceError(400, "請先作答再揭曉——先看答案就練不到東西了")

    fut = repository.bars_after(r["stock_id"], r["as_of"], r["horizon"])
    if not fut:
        raise ServiceError(500, "這題沒有未來資料（資料被刪過？）")

    base = repository.close_on(r["stock_id"], r["as_of"])[0]["c"]
    base = float(base)
    ret = float(fut[-1]["close"]) / base - 1
    hi = max(float(b["high"]) for b in fut) / base - 1
    lo = min(float(b["low"]) for b in fut) / base - 1
    d = r["ans_dir"]
    correct = (ret > 0) if d == "bull" else (ret < 0) if d == "bear" else abs(ret) < NEUTRAL_BAND

    if not r["revealed_at"]:                   # 只在第一次揭曉時寫入，重看不會蓋掉
        repository.save_result(rid, round(base, 4), round(ret, 6), round(hi, 6), round(lo, 6), correct)

    name = stocks.profile(r["stock_id"])
    return {
        "id": rid, "correct": correct,
        "stock_id": r["stock_id"], "name": (name[0]["name"] if name else None),
        "industry": (name[0]["industry"] if name else None),
        "as_of": r["as_of"].isoformat(),
        "future": _synth(fut, offset=r["bars_before"]),      # 接在歷史後面的合成時間軸
        "future_dates": [b["trade_date"].isoformat() for b in fut],
        "base_close": round(base, 2),
        "fwd_ret": round(ret, 4), "fwd_high_pct": round(hi, 4), "fwd_low_pct": round(lo, 4),
        "ans_dir": d, "ans_confidence": r["ans_confidence"],
    }


def stats():
    repository.ensure_tables()
    tot = repository.totals()
    by_dir = repository.totals_by_direction()
    by_conf = repository.totals_by_confidence()

    def rate(n, ok):
        return round(ok / n, 4) if n else None

    return {
        "n": tot["n"], "correct": tot["ok"], "accuracy": rate(tot["n"], tot["ok"]),
        "avg_ret": round(float(tot["avg_ret"]), 4) if tot["avg_ret"] is not None else None,
        "by_dir": [{"dir": r["ans_dir"], "n": r["n"], "accuracy": rate(r["n"], r["ok"]),
                    "avg_ret": round(float(r["avg_ret"]), 4) if r["avg_ret"] is not None else None}
                   for r in by_dir],
        "by_confidence": [{"confidence": r["c"], "n": r["n"], "accuracy": rate(r["n"], r["ok"])}
                          for r in by_conf],
    }


def history(limit):
    repository.ensure_tables()
    rows = repository.history(max(1, min(int(limit), 300)))
    for r in rows:
        r["as_of"] = r["as_of"].isoformat()
        r["revealed_at"] = r["revealed_at"].isoformat()
        for k in ("fwd_ret", "fwd_high_pct", "fwd_low_pct"):
            if r[k] is not None:
                r[k] = float(r[k])
    return rows
