"""強哥雙引擎研究規則的前瞻追蹤：每天收盤後先登錄名單，之後再對帳。

定義直接呼叫第六輪回測的函式（research_lin_regime、research_lin_neck、research_lin_growth、research_lin_ai），
只讀資料庫與資料根目錄（.env 的 STOCK_DATA_DIR）的籌碼、指數檔，寫入獨立快取 .local/lin_forward，不動研究快照 .local/lin_v2。

- 引擎一（急跌右側底部）：等權科技指數距 60 日高點回檔 >= 10% 時，個股「右腳不破左腳＋收盤站上下降趨勢線且在頸線下」。
  當日大盤收漲列「買進」，收黑列「跳過」（第六輪：跳過優於改等收漲日）；跳過者照樣對帳，用來驗證跳過規則本身。
- 引擎二（順勢 AI 硬體週線突破）：只在週四收盤後判斷，加權指數站上季線列「買進」，否則列「跳過」。
  前 12 個完整週的高點不算整週休市的那一週（2026-12-25 起；之前登錄的週沒有遇到，紀錄不受影響）。
- 對帳一律為訊號日隔日開盤買，成本與跌停處理同回測：
  - 引擎二（第十一輪收斂主力 `T_trail15`）：初始 −20% 硬停損、收盤自買進後高點回落 15% 隔日開盤移動停利、加權與等權科技雙破 60 日季線隔日開盤清倉（因季線下跳過之對照列不套用雙破季線清倉，以檢驗跳過規則）。
  - 引擎一（觀察名單）：維持 ±20% 停利停損、最長 60 個交易日。
- 只有「訊號日之後的行情尚未存在、且在隔個平日 09:00 前」登錄的列才算前瞻樣本（genuine）；其餘標為補登。
- 雙引擎紀錄寫完後，daily／scan 接著更新研究基準（電子九業 Q＋三層排序、三成後放寬停利），見 research_lin_forward_q.py；
  它寫自己的 q_*.csv，失敗時雙引擎紀錄不受影響，只有本工作顯示失敗。

研究用，不是投資建議；不下單、不發通知（LINE 的週四名單與逐檔賣出提醒由 notify_lin_weekly.py、notify_lin_exits.py 另外發送）。

    python research_lin_forward.py daily --env-file <backend/.env>   # 更新資料、登錄當日名單、對帳
    （每晚 nightly.py 的 lin_forward 工作會自動以 daily --dsn 執行，平常不用手動跑）
    python research_lin_forward.py scan [--asof YYYY-MM-DD]           # 只用現有快取登錄與對帳
    python research_lin_forward.py evaluate                           # 只對帳
"""
import sys as _sys; from pathlib import Path as _Path; [_sys.path.insert(0, _p) for _p in (str(_Path(__file__).resolve().parents[1]), str(_Path(__file__).resolve().parent)) if _p not in _sys.path]
import argparse
import os
import traceback
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

import research_lin_ai as ai
import research_lin_growth as g
import research_lin_neck as n
import research_lin_neck_data as data
import research_lin_regime as rg

ROOT = Path(__file__).resolve().parents[1]
FWD = g.DATA.parent / "lin_forward"
OUT = ROOT / "research" / "lin_forward"
LOG = OUT / "forward_log.csv"
MARKET_LOG = OUT / "market_log.csv"
EVAL = OUT / "forward_eval.csv"
LATEST = OUT / "forward_latest.md"
TZ = ZoneInfo("Asia/Taipei")
BAR_START = "2024-06-01"      # W 底需 60 日新低＋兩腳 120 根＋右腳後 120 根，約 300 根即足夠
SALES_START = "2023-01-01"    # 三個月營收年增需回看 15 個月
RULE = g.EXITS["60d_20_20"]
E2_RULE = (None, None, 0.20)
E2_TRAIL = 0.15
PULLBACK = -0.10

META_COLS = ["signal_day", "recorded_at", "data_last_day", "genuine"]
LOG_COLS = META_COLS + ["engine", "stock", "name", "sector", "action", "reason", "robust_ok", "close",
                        "L1", "L2", "neck", "to_neck_pct", "yoy3", "growth", "seed", "fm20", "f5_lots", "m0", "m20"]


# ---------- 資料 ----------

def queries():
    return {
        "sector": g.QUERIES["sector"],
        "sales": f"""SELECT stock_id,revenue_month,revenue,available_date FROM monthly_revenue
                     WHERE revenue_month >= '{SALES_START}'""",
        "bars": f"""SELECT trade_date,stock_id,adj_open,adj_high,adj_low,adj_close,amount,volume
                    FROM price_daily JOIN stock USING(stock_id)
                    WHERE security_type='stock' AND trade_date >= '{BAR_START}'
                    AND adj_open>0 AND adj_low>0 AND adj_high>0 AND adj_close>0""",
    }


def refresh(env_file=None, folder=FWD, dsn=None):
    """自資料庫抽出近期行情與營收（唯讀），重建前瞻快取與籌碼矩陣。dsn（nightly 傳入）優先於 env_file。"""
    if env_file or dsn:
        from app import db
        if env_file:
            from dotenv import load_dotenv
            load_dotenv(env_file, override=False)
        db.DATABASE_URL = dsn or os.environ.get("DATABASE_URL", "")   # app.db 在 import 時已複製設定，需同步
    g.extract(folder, queries())
    cache = folder / "neck"
    data.prepare_bars(sources=[("new", folder)], cache=cache, sector_dir=folder)
    data.prepare_chips(cache=cache, labels=("new",), since=BAR_START)


# ---------- 登錄 ----------

def is_genuine(signal_day, data_last_day, now):
    """訊號日必須是快取最後一天，且登錄時間早於隔個平日 09:00（台北）。遇連假會偏保守。"""
    if pd.Timestamp(signal_day) != pd.Timestamp(data_last_day):
        return False
    nxt = (pd.Timestamp(signal_day) + pd.offsets.BDay(1)).date()
    return now < datetime.combine(nxt, time(9, 0), tzinfo=TZ)


def engine1_rows(b, s, mt, t, detect=n.detect):
    """引擎一：大盤回檔逾一成時，當天首次站上下降趨勢線的右側底部。大盤未回檔時引擎不運作、不登錄。"""
    m = mt.iloc[t]
    if not m.mkt_dd <= PULLBACK:
        return []
    dates = b.c.index
    stop = dates[t + 1] if t + 1 < len(dates) else None
    ev = detect(b, s["y"], s["y3"], dates[t], stop, chips=s)
    ev = ev[(ev.kind == "trend") & (ev.i == t)]
    up = bool(m.eq_up)
    rows = []
    for e in ev.itertuples(index=False):
        f5 = getattr(e, "f5", np.nan)
        rows.append(dict(
            engine="E1", stock=e.stock, action="buy" if up else "skip", reason="" if up else "大盤收黑",
            robust_ok=bool(m.eq_age2_up), L1=round(float(e.L1), 2), L2=round(float(e.L2), 2),
            neck=round(float(e.neck), 2), to_neck_pct=round(float(e.over_neck) * 100, 1),
            yoy3=round(float(e.yoy3), 2), growth=bool(e.growth), fm20=bool(getattr(e, "fm20", False)),
            f5_lots=round(f5 / 1000, 1) if np.isfinite(f5) else np.nan,
            m0=getattr(e, "m0", np.nan), m20=getattr(e, "m20", np.nan),
        ))
    return rows


def engine2_rows(b, mt, t, folder=FWD):
    """引擎二：週四收盤突破前 12 完整週高點、週線收紅、站上 50 日線、AI 硬體 9 題材、營收成長。"""
    d = b.c.index[t]
    if d.weekday() != 3:
        return []
    full_m, seed_m, _ = ai.load_l3_themes()
    ai9 = set().union(*(full_m[c] for c in ai.AI_HARDWARE_9))
    seeds = set().union(*(seed_m[c] for c in ai.AI_HARDWARE_9))
    ind = g.read_csv(folder, "sector").set_index("stock_id").industry
    growth = g.growth_table(g.read_csv(folder, "sales", ["revenue_month", "available_date"]))
    sig = g.signals(b, ind, growth, start_year=d.year, closed="skip")
    sig = sig[(sig.day == d) & (sig.setup == "breakout") & sig.stock.isin(ai9) & (sig.yoy > 0) & (sig.yoy3 >= 20)]
    on = bool(mt.tw_above60.iloc[t])
    return [dict(engine="E2", stock=x.stock, action="buy" if on else "skip", reason="" if on else "加權在季線下",
                 yoy3=round(float(x.yoy3), 2), growth=True, seed=x.stock in seeds) for x in sig.itertuples(index=False)]


def append_only(path, new, keys):
    """只把未出現過的 key 附加到檔尾，既有位元組一律不重寫（登錄後不可回填）。回傳實際新增筆數。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        new.to_csv(path, index=False, encoding="utf-8-sig")
        return len(new)
    old = pd.read_csv(path, dtype=str, keep_default_na=False)
    seen = set(map(tuple, old[keys].to_numpy()))
    fresh = np.array([tuple(k) not in seen for k in new[keys].astype(str).to_numpy()], dtype=bool)
    new = new.loc[fresh]
    extra = set(new.columns) - set(old.columns)
    if extra:
        raise ValueError(f"{path.name} 缺少欄位 {sorted(extra)}，請另開新檔而非改寫舊紀錄")
    if len(new):
        new.reindex(columns=old.columns).to_csv(path, mode="a", header=False, index=False, encoding="utf-8")
    return len(new)


def scan(asof=None, folder=FWD, now=None):
    b, s = data.load("new", cache=folder / "neck")
    dates, ids = b.c.index, b.c.columns
    t = len(dates) - 1 if asof is None else dates.get_loc(pd.Timestamp(asof))
    twse = rg.load_twse()
    mt = rg.market_regime_table(b, s, twse)
    now = now or datetime.now(TZ)
    day = dates[t]
    meta = dict(signal_day=day.date().isoformat(), recorded_at=now.isoformat(timespec="seconds"),
                data_last_day=dates[-1].date().isoformat(), genuine=is_genuine(day, dates[-1], now))

    rows = engine1_rows(b, s, mt, t) + engine2_rows(b, mt, t, folder)
    names = pd.Series(s["name"], index=ids) if "name" in s else pd.Series(ids, index=ids)
    sectors = pd.Series(s["sector"], index=ids)
    for r in rows:
        r.update(meta, name=names.get(r["stock"], r["stock"]), sector=sectors.get(r["stock"], ""),
                 close=round(float(b.c[r["stock"]].iloc[t]), 2))
    today = pd.DataFrame(rows, columns=LOG_COLS)

    m = mt.iloc[t]
    eq = mt.eq_idx
    low_day = eq.iloc[max(0, t - 9):t + 1].idxmin()
    pull, up, thu = bool(m.mkt_dd <= PULLBACK), bool(m.eq_up), day.weekday() == 3
    count = lambda e, a: int(((today.engine == e) & (today.action == a)).sum())
    mrow = dict(
        **meta,
        mkt_dd_pct=round(m.mkt_dd * 100, 2), eq_chg_pct=round((eq.iloc[t] / eq.iloc[t - 1] - 1) * 100, 2),
        eq_low10_day=low_day.date().isoformat(), eq_up=up, eq_age2_up=bool(m.eq_age2_up),
        tw=round(float(m.tw), 2), tw_above60=bool(m.tw_above60), m_dd60_pct=round(m.m_dd60 * 100, 2),
        engine1="on" if pull and up else ("paused_down_day" if pull else "off_no_pullback"),
        engine2=("on" if m.tw_above60 else "off_below_ma60") if thu else "not_thursday",
        e1_buy=count("E1", "buy"), e1_skip=count("E1", "skip"), e2_buy=count("E2", "buy"), e2_skip=count("E2", "skip"),
        twse_last=twse.index.max().date().isoformat(),
        chips_ok=bool(np.isfinite(s["m_bal"][t]).any()) if "m_bal" in s else False,
    )
    added = append_only(LOG, today, ["signal_day", "engine", "stock"])
    append_only(MARKET_LOG, pd.DataFrame([mrow]), ["signal_day"])
    print(f"{meta['signal_day']}：登錄 {added} 筆（今日訊號 {len(today)} 筆，genuine={meta['genuine']}）", flush=True)

    # 報告一律顯示「當初登錄」的內容；重跑結果若與登錄不同只提示，不改紀錄
    fresh = set(zip(today.engine, today.stock, today.action))
    mrow = pd.read_csv(MARKET_LOG, dtype={"signal_day": str}).set_index("signal_day").loc[meta["signal_day"]].to_dict()
    mrow["signal_day"] = meta["signal_day"]
    log = pd.read_csv(LOG, dtype={"stock": str, "signal_day": str})
    today = log[log.signal_day == meta["signal_day"]].reset_index(drop=True)
    for c in ("robust_ok", "growth", "seed", "fm20"):
        today[c] = today[c].map(lambda v: v is True or str(v) == "True")
    if fresh != set(zip(today.engine, today.stock, today.action)):
        print("警告：重算結果與當初登錄不同（可能是資料修正），報告與紀錄維持當初登錄內容", flush=True)
    if mrow["twse_last"] < meta["signal_day"]:
        print("警告：加權指數檔尚未更新到訊號日，季線判斷沿用舊值", flush=True)
    if not mrow["chips_ok"]:
        print("警告：訊號日融資資料缺漏", flush=True)
    return mrow, today


# ---------- 對帳 ----------

def forward_outcome(arrays, close, i, j, rule=RULE, *, bear_exit=None, trail=None):
    """與回測相同的進出場與成本，但不因持有期未滿而設限：已觸發即結案，其餘回傳持有中帳面報酬。

    預設 rule=RULE (60d, ±20%) 供引擎一與歷史基準使用；引擎二傳入 rule=E2_RULE, bear_exit, trail=0.15，
    收盤觸發移動停利或大盤雙破季線清倉皆於隔一交易日開盤執行，遇跌停鎖死或停牌順延至首個可賣出開盤。
    """
    o, h, l, enter, sell = arrays
    horizon, gain, loss = rule
    T = len(o)
    first = i + 1
    due = (first + horizon) if horizon is not None else None
    if first >= T:
        return dict(status="pending")
    if not enter[first, j]:
        return dict(status="untradable", entry_i=first)
    buy_raw = o[first, j]
    buy = buy_raw * 1.001
    stop = buy * (1 - loss) if loss else None
    target = buy * (1 + gain) if gain else None
    delayed_stop = False
    delayed_bear = False
    delayed_trail = False
    peak = buy_raw
    prev_trail_hit = False
    start_k = first if (loss or bear_exit is not None or trail is not None) else due
    for k in range(start_k, T):
        bear_due = delayed_bear or (bear_exit is not None and k > first and bool(bear_exit[k - 1]))
        trail_due = delayed_trail or prev_trail_hit
        time_due = (due is not None) and (k >= due)
        if not sell[k, j]:
            if stop and l[k, j] <= stop:
                delayed_stop = True
            if bear_due:
                delayed_bear = True
            if trail_due:
                delayed_trail = True
            if trail is not None:
                ck = close[k, j]
                if ck > peak:
                    peak = ck
                prev_trail_hit = bool(ck <= peak * (1.0 - trail))
            continue
        op = o[k, j]
        if delayed_stop or time_due:
            price, reason = op, "delayed_stop" if delayed_stop else "time"
        elif bear_due:
            price, reason = op, "bear_exit"
        elif trail_due:
            price, reason = op, "trail_exit"
        elif stop and op <= stop:
            price, reason = op, "gap_stop"
        elif target and op >= target:
            price, reason = op, "gap_target"
        elif stop and l[k, j] <= stop:
            price, reason = stop, "stop"
        elif target and h[k, j] >= target:
            price, reason = target, "target"
        else:
            if trail is not None:
                ck = close[k, j]
                if ck > peak:
                    peak = ck
                prev_trail_hit = bool(ck <= peak * (1.0 - trail))
            continue
        return dict(status="closed", entry_i=first, buy=buy, exit_i=k, reason=reason,
                    net=100 * (price * .999 / buy - 1 - .006))
    last = T - 1
    return dict(status="open", entry_i=first, buy=buy, held=last - first + 1,
                mark=100 * (close[last, j] * .999 / buy - 1 - .006))


def dual_below_ma60(b, s, twse=None):
    """回傳無前視的「加權與等權科技同日收在各自 60 日季線下」布林陣列；加權指數尚未更新之日期不誤觸發。"""
    tw_s = twse if twse is not None else rg.load_twse()
    mt = rg.market_regime_table(b, s, tw_s)
    valid_tw = (b.c.index <= tw_s.index.max()) if len(tw_s) else np.zeros(len(b.c), dtype=bool)
    return (~mt.tw_above60 & ~mt.eq_above60).to_numpy() & valid_tw


def evaluate(folder=FWD):
    if not LOG.exists():
        return None
    b, s = data.load("new", cache=folder / "neck")
    log = pd.read_csv(LOG, dtype={"stock": str, "signal_day": str})
    arrays = g.market_arrays(b)
    close = b.c.ffill().to_numpy()
    bear_arr = dual_below_ma60(b, s)
    dates, ids = b.c.index, b.c.columns
    res = []
    for r in log.itertuples(index=False):
        day = pd.Timestamp(r.signal_day)
        if day not in dates or r.stock not in ids:
            res.append(dict(status="no_data"))
            continue
        di, sj = dates.get_loc(day), ids.get_loc(r.stock)
        if r.engine == "E2":
            res.append(forward_outcome(
                arrays, close, di, sj, rule=E2_RULE,
                bear_exit=bear_arr if r.action == "buy" else None,
                trail=E2_TRAIL,
            ))
        else:
            res.append(forward_outcome(arrays, close, di, sj))
    res = pd.DataFrame(res, columns=["status", "entry_i", "buy", "exit_i", "reason", "net", "held", "mark"])
    res = res.rename(columns={"reason": "exit_reason"})          # 與登錄時的跳過原因 reason 區隔
    to_day = lambda x: dates[int(x)].date().isoformat() if pd.notna(x) else ""
    res["entry_day"] = res.entry_i.map(to_day)
    res["exit_day"] = res.exit_i.map(to_day)
    out = pd.concat([log, res.drop(columns=["entry_i", "exit_i"])], axis=1)
    out["as_of"] = dates[-1].date().isoformat()
    for c in ("buy", "net", "mark"):
        out[c] = out[c].astype(float).round(2)
    out.to_csv(EVAL, index=False, encoding="utf-8-sig")
    return out


def summary(ev):
    """依引擎與動作彙總；只計 genuine 列，補登列另計。"""
    rows = []
    for (eng, act, gen), x in ev.groupby(["engine", "action", "genuine"]):
        closed, opened = x[x.status == "closed"], x[x.status == "open"]
        rows.append(dict(engine=eng, action=act, genuine=gen, n=len(x),
                         pending=int((x.status == "pending").sum()), open=len(opened),
                         open_mark=round(opened.mark.mean(), 2) if len(opened) else np.nan,
                         closed=len(closed),
                         win=round((closed.net > 0).mean() * 100, 1) if len(closed) else np.nan,
                         mean=round(closed.net.mean(), 2) if len(closed) else np.nan))
    return pd.DataFrame(rows)


# ---------- 報告 ----------

ACTION = {"buy": "列入", "skip": "跳過"}
STATUS = {"pending": "待隔日開盤", "open": "持有中", "closed": "已出場", "untradable": "隔日無法成交", "no_data": "無資料"}
EXIT = {"target": "停利", "stop": "停損", "gap_target": "跳空停利", "gap_stop": "跳空停損",
        "delayed_stop": "跌停鎖死後停損", "time": "持有期滿",
        "trail_exit": "高點回落15%停利", "bear_exit": "雙破季線清倉"}
ENGINE = {"E1": "引擎一 右側底部", "E2": "引擎二 AI 週線突破"}
E1_TEXT = {"on": "**開啟**（回檔逾一成且大盤收漲）", "paused_down_day": "暫停（回檔逾一成但大盤收黑，當日訊號跳過）",
           "off_no_pullback": "關閉（大盤未回檔逾一成）"}
E2_TEXT = {"on": "**開啟**（週四、加權站上季線）", "off_below_ma60": "關閉（加權在季線下）", "not_thursday": "非週四，不判斷"}


def fmt(x, digits=1, sign=False, unit=""):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    return (f"{x:+.{digits}f}" if sign else f"{x:.{digits}f}") + unit


def write_latest(mrow, today, ev):
    yes = lambda v: "是" if v else "否"
    lines = [
        f"# 強哥雙引擎前瞻追蹤｜{mrow['signal_day']} 收盤", "",
        f"登錄時間 {mrow['recorded_at']}・{'前瞻登錄（訊號日後的行情尚未出現）' if mrow['genuine'] else '補登，不計入前瞻樣本'}"
        "・研究規則套用，不是投資建議", "",
        "## 大盤狀態", "",
        "| 項目 | 數值 |", "|---|---|",
        f"| 等權科技指數距 60 日高點 | {fmt(mrow['mkt_dd_pct'], 1, unit='%')} |",
        f"| 等權科技指數當日漲跌 | {fmt(mrow['eq_chg_pct'], 2, True, '%')}（10 日低點 {mrow['eq_low10_day']}） |",
        f"| 10 日低點已過 ≥ 2 天且收漲（穩健版） | {yes(mrow['eq_age2_up'])} |",
        f"| 加權指數站上季線 | {yes(mrow['tw_above60'])}（{mrow['tw']:,.2f}，指數檔至 {mrow['twse_last']}） |",
        f"| 全市場科技融資距 60 日高點 | {fmt(mrow['m_dd60_pct'], 1, unit='%')} |",
        f"| 引擎一 | {E1_TEXT[mrow['engine1']]} |",
        f"| 引擎二 | {E2_TEXT[mrow['engine2']]} |", "",
        "## 當日訊號", "",
    ]
    if today.empty:
        lines.append("無。")
    else:
        lines += ["| 引擎 | 股票 | 動作 | 收盤 | 左腳→右腳／頸線（距頸線） | 三月營收年增 | 外資五日 | 20 日融資減＋外資買 |",
                  "|---|---|---|---:|---|---:|---:|---|"]
        for r in today.itertuples(index=False):
            reason = r.reason if isinstance(r.reason, str) else ""      # blank reasons read back from CSV as NaN
            act = ACTION[r.action] + (f"（{reason}）" if reason else "")
            if r.engine == "E1":
                act += "" if r.action == "skip" else ("・穩健版亦符合" if r.robust_ok else "・穩健版不符")
                shape = f"{r.L1:,.2f}→{r.L2:,.2f}／{r.neck:,.2f}（{fmt(r.to_neck_pct, 1, True, '%')}）"
            else:
                shape = "核心／受惠種子股" if r.seed else "題材成分股"
            lines.append(f"| {ENGINE[r.engine]} | {r.name} {r.stock} | {act} | {r.close:,.2f} | {shape} | "
                         f"{fmt(r.yoy3, 0, True, '%')} | {fmt(r.f5_lots, 0, True, ' 張')} | {yes(r.fm20) if r.engine == 'E1' else '—'} |")
    lines += ["", "## 對帳（隔日開盤買；引擎二採雙破季線清倉＋高點回落 15% 停利＋−20% 停損，引擎一維持 ±20%／60 日，含成本）", ""]
    if ev is None or ev.empty:
        lines.append("尚無紀錄。")
    else:
        sm = summary(ev)
        lines += ["| 引擎 | 動作 | 樣本 | 筆數 | 待進場 | 持有中（平均帳面） | 已出場 | 勝率 | 平均淨報酬 |",
                  "|---|---|---|---:|---:|---|---:|---:|---:|"]
        for r in sm.itertuples(index=False):
            lines.append(f"| {ENGINE[r.engine]} | {ACTION[r.action]} | {'前瞻' if r.genuine else '補登'} | {r.n} | {r.pending} | "
                         f"{r.open}（{fmt(r.open_mark, 1, True, '%')}） | {r.closed} | {fmt(r.win, 1, unit='%')} | {fmt(r.mean, 2, True, '%')} |")
        lines += ["", "| 訊號日 | 引擎 | 股票 | 動作 | 狀態 | 進場日 | 出場日 | 報酬 |", "|---|---|---|---|---|---|---|---:|"]
        for r in ev.sort_values(["signal_day", "engine", "stock"], ascending=[False, True, True]).itertuples(index=False):
            ret = r.net if r.status == "closed" else (r.mark if r.status == "open" else np.nan)
            st = STATUS.get(r.status, r.status) + (f"（{EXIT.get(r.exit_reason, r.exit_reason)}）" if r.status == "closed" else "")
            lines.append(f"| {r.signal_day} | {r.engine} | {r.name} {r.stock} | {ACTION[r.action]} | {st} | "
                         f"{r.entry_day or '—'} | {r.exit_day or '—'} | {fmt(ret, 2, True, '%')} |")
    lines += ["", "帳戶回測至第十一輪收斂：引擎二（AI 硬體週線突破）採用「雙破季線清倉＋高點回落 15% 移動停利＋−20% 硬停損」作為主力模擬追蹤；引擎一（右側底部）只作觀察名單，「列入」不代表建議配置資金。", "",
              "「跳過」的訊號照樣對帳（引擎二因季線下跳過之對照列不套用雙破季線清倉，以檢驗跳過規則本身的效果）；只有前瞻樣本才拿來評估規則。價格為還原價，日後除權息可能使價位數字與登錄時不同，但報酬不受影響。", ""]
    LATEST.parent.mkdir(parents=True, exist_ok=True)
    LATEST.write_text("\n".join(lines), encoding="utf-8")


def follow_up(asof=None):
    """雙引擎紀錄已寫完才更新研究基準。那裡出錯只讓工作顯示失敗，不影響已寫好的紀錄。"""
    try:
        import research_lin_forward_q
        research_lin_forward_q.daily(asof)
    except Exception:
        traceback.print_exc()
        raise SystemExit("雙引擎前瞻紀錄已完成；研究基準（research_lin_forward_q）更新失敗，原因見上方訊息")


def main(argv=None):
    ap = argparse.ArgumentParser(description="強哥雙引擎研究規則前瞻追蹤（研究用）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("daily", "refresh"):
        p = sub.add_parser(name)
        p.add_argument("--env-file", help="含 DATABASE_URL 的 .env 路徑")
        p.add_argument("--dsn", help="PostgreSQL 連線字串（nightly 傳入；優先於 --env-file）")
    sub.add_parser("scan").add_argument("--asof", help="補登用；預設為快取最後一個交易日")
    sub.add_parser("evaluate")
    args = ap.parse_args(argv)
    if args.cmd in ("daily", "refresh"):
        refresh(args.env_file, dsn=args.dsn)
    if args.cmd in ("daily", "scan"):
        mrow, today = scan(getattr(args, "asof", None))
        write_latest(mrow, today, evaluate())
        print("已寫入", LATEST, flush=True)
        follow_up(getattr(args, "asof", None))
        if args.cmd == "daily":
            from app.services.lin import lin_prediction_daily
            lin_prediction_daily.daily(mrow["signal_day"])
    elif args.cmd == "evaluate":
        ev = evaluate()
        print(summary(ev).to_string(index=False) if ev is not None and len(ev) else "尚無紀錄", flush=True)


if __name__ == "__main__":
    main()
