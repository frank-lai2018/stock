"""Frozen Round 11 screeners (E2 upgraded to T_trail15), sharing signals with forward tracking."""
import json
import math
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_forward as fw

VERSION = "lin-round11-v1"
CACHE = fw.ROOT / ".local" / "lin_forward"
STRATEGIES = [
    dict(id="E1", name="右側底部", usage="觀察名單", rules=[
        "等權科技指數距 60 日高點回檔至少 10%，當日收漲",
        "電子科技股，20 日均成交額至少 2,000 萬元",
        "左腳創 60 日新低，前高至少為左腳低點的 1.2 倍（自前高下跌約 16.67% 以上），反彈至少 8%",
        "右腳不低於左腳，首次收盤站上下降趨勢線，仍在頸線下",
        "20 日融資減少且 5 日外資買超優先，其次營收成長",
    ]),
    dict(id="E2", name="AI 硬體週線突破", usage="主力模擬追蹤", rules=[
        "週四收盤判斷，加權指數站上 60 日季線",
        "AI 硬體九大題材（含 CPO、PCB、伺服器、散熱、CoWoS 等），20 日均成交額至少 2,000 萬元",
        "突破前 12 個完整曆週最高價、當週收紅、站上 50 日均線",
        "近三月合計營收年增至少 20%，單月營收年增大於 0%，核心／受惠種子股優先",
        "三道出場防線：初始買價 −20% 硬停損；收盤自買進後最高價回落 15% 隔日開盤移動停利；加權與等權科技雙破 60 日季線隔日開盤全數清倉",
    ]),
]


def clean(value):
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, np.generic):
        return clean(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def scan(asof=None, folder=CACHE):
    """Pure scan. Truncate all arrays before detection to prevent historical lookahead."""
    folder = Path(folder)
    b, s = fw.data.load("new", cache=folder / "neck")
    latest = b.c.index[-1]
    day = pd.Timestamp(asof) if asof else latest
    if day not in b.c.index:
        raise ValueError("查詢日期沒有行情，請選擇快取內的交易日")
    t = b.c.index.get_loc(day)
    if t < 59:
        raise ValueError("此日期之前不足 60 個交易日，無法判斷大盤條件")
    total = len(b)
    b = b.iloc[:t + 1].copy()
    s = {k: v[:t + 1] if isinstance(v, np.ndarray) and v.ndim >= 2 and len(v) == total else v
         for k, v in s.items()}
    twse = fw.rg.load_twse().loc[:day]
    mt = fw.rg.market_regime_table(b, s, twse)
    m = mt.iloc[-1]
    index_current = day in twse.index and pd.notna(twse.get(day))
    warnings = []
    if not index_current:
        warnings.append("加權指數缺少查詢日資料，AI 策略暫停判斷")
    if t < 300:
        warnings.append("此日期之前的底部形態歷史不足 300 根，較長形態可能未被偵測")
    chip_ok = "m_bal" in s and bool(np.isfinite(s["m_bal"][-1]).any())
    if not chip_ok:
        warnings.append("當日融資資料缺漏，籌碼排序可能不完整")
    e1 = fw.engine1_rows(b, s, mt, t)
    e2 = fw.engine2_rows(b, mt, t, folder) if index_current else []
    names = dict(zip(b.c.columns, s.get("name", b.c.columns)))
    sectors = dict(zip(b.c.columns, s["sector"]))
    rows = []
    for r in e1 + e2:
        r = dict(r)
        sid = r["stock"]
        r.update(name=str(names.get(sid, sid)), sector=str(sectors.get(sid, "")),
                 close=float(b.c[sid].iloc[-1]), signal_day=day.date().isoformat(),
                 status="qualified" if r.pop("action") == "buy" else "blocked")
        r["priority"] = (2 * int(r.get("fm20", False)) + int(r.get("growth", False))
                         if r["engine"] == "E1" else int(r.get("seed", False)))
        rows.append(r)
    rows.sort(key=lambda r: (r["engine"], r["status"] != "qualified", -r["priority"], r["stock"]))
    pull, up = bool(m.mkt_dd <= fw.PULLBACK), bool(m.eq_up)
    eq_above60 = bool(m.eq_above60)
    bear_exit = (bool((not m.tw_above60) and (not eq_above60)) if index_current else None)
    thu = day.weekday() == 3
    states = {
        "E1": "運作中" if pull and up else ("暫停，大盤收黑" if pull else "未達一成回檔"),
        "E2": (
            ("非週四，不開新倉・雙破季線觸發清倉" if bear_exit else "非週四，不開新倉")
            if not thu else
            ("指數資料不足" if not index_current else
             ("運作中" if m.tw_above60 else ("暫停・雙破季線觸發清倉" if bear_exit else "暫停，加權在季線下")))
        ),
    }
    thursdays = b.index[b.index.day_of_week == 3]
    strategies = [dict(x, state=states[x["id"]],
                       qualified=sum(r["engine"] == x["id"] and r["status"] == "qualified" for r in rows),
                       blocked=sum(r["engine"] == x["id"] and r["status"] == "blocked" for r in rows))
                  for x in STRATEGIES]
    return clean(dict(version=VERSION, as_of=day.date().isoformat(),
                     data_last_day=latest.date().isoformat(),
                     generated_at=datetime.now(fw.TZ).isoformat(timespec="seconds"),
                     latest_thursday=thursdays[-1].date().isoformat() if len(thursdays) else None,
                     market=dict(drawdown_pct=float(m.mkt_dd * 100), eq_up=up,
                                 eq_above_ma60=eq_above60,
                                 robust_ok=bool(m.eq_age2_up), taiex=float(m.tw),
                                 above_ma60=bool(m.tw_above60) if index_current else None,
                                 bear_exit=bear_exit,
                                 index_last_day=twse.index[-1].date().isoformat() if len(twse) else None),
                     strategies=strategies, rows=rows, warnings=warnings,
                     exit_rules="引擎二（AI 突破，第十一輪 T_trail15）：訊號隔日開盤模擬進場，初始買價 −20% 硬停損，收盤自買進後最高價回落 15% 隔日開盤移動停利，加權與等權科技雙破 60 日季線隔日開盤全數清倉。引擎一（觀察名單）：隔日開盤進場，停利／停損各 20%，最長 60 個交易日。單邊滑價 0.1%、來回稅費 0.6%；跌停鎖死順延出場。",
                     limitations="引擎一僅供觀察，不建議配置資金。AI 題材清單有事後歸納偏誤，股票池有存續偏誤；引擎二 T_trail15 於 2017–2026 帳戶回測超越 0050（年化 23.75%、最大回檔 −24.32%），仍屬樣本內探索結果，須持續累積前瞻樣本驗證。"))


def fingerprint(folder=CACHE):
    paths = list((folder / "neck").glob("new*")) + [folder / "sales.csv", folder / "sector.csv",
             fw.rg.TWSE_CSV, fw.rg.OUT.parent / "lin_barek_twse.csv", fw.ai.SNAPSHOT_PATH, fw.ai.THEME_DEFS_PATH]
    return tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in paths if p.exists())


@lru_cache(maxsize=8)
def cached_scan(asof, stamp):
    # Return immutable JSON so callers cannot mutate a cached result.
    return json.dumps(scan(asof), ensure_ascii=False, allow_nan=False)


def report(asof=None):
    return json.loads(cached_scan(asof, fingerprint()))
