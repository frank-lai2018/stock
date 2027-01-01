"""全市場波段成本線：投信 FIFO、外資 FIFO、突破日錨定 VWAP。

完全使用本機 PostgreSQL 官方日資料（price_daily + inst_trades + corp_action），
無外部請求、全市場 2,300+ 檔皆可計算，且嚴格遵守因果順序（無前視偏差）：
  1) 投信／外資 FIFO 成本線：以還原價空間的當日全市場均價（adj_vwap = amount/volume × adj_close/close）
     作為買超成本，長倉先進先出扣抵賣超；遇除權／分割／減資（share_ratio ≠ 1）同步縮放未平倉股數，
     現金股利由還原價自動吸收不中斷。超過 240 個交易日的舊批次自然滾出波段窗口。
  2) 突破日錨定 VWAP（AVWAP）：以因果條件偵測「收盤創近 60 日新高 + 量 ≥ 前 20 日均量 1.5 倍 + 收紅漲」
     的波段首日突破為錨點（15 個交易日內不重複重設，避免連續噴出把錨點推到最高點），
     累計錨點至今的還原價成交量加權均價；錨點超過 240 個交易日則視為過期。
"""
from __future__ import annotations

from collections import deque
from datetime import date, datetime
from math import isfinite

from .. import db

FIFO_WINDOW_DAYS = 240       # 波段 FIFO 批次最長保留交易日數（約 1 年）
MIN_FIFO_SHARES = 1000.0     # 至少剩餘 1 張才視為有效持倉，避免除權零股殘留
AVWAP_HIGH_DAYS = 60         # 創近 60 個交易日（約一季）新高
AVWAP_VOL_DAYS = 20          # 前 20 日均量基準
AVWAP_VOL_RATIO = 1.5        # 帶量倍數門檻
AVWAP_COOLDOWN_DAYS = 15     # 突破後 N 個交易日內不重設錨點（鎖定波段起漲首日）
AVWAP_MAX_AGE_DAYS = 240     # 錨點超過約 1 年未再突破則視為過期
HISTORY_PAD_DAYS = 320       # 圖表／批次查詢往前多抓的暖身交易日數

LABELS = {
    "trust_cost_above": "收盤站上投信波段成本（免費PG）",
    "trust_cost_near": "接近投信波段成本：距離 ±5% 內（免費PG）",
    "trust_cost_support": "回測投信成本支撐：成本上行且收盤 0%～+5%（免費PG）",
    "foreign_cost_above": "收盤站上外資波段成本（免費PG）",
    "avwap_above": "收盤站上突破日錨定 VWAP（免費PG）",
    "avwap_near": "接近突破日錨定 VWAP：收盤 0%～+5%（免費PG）",
}

SCHEMA = """CREATE TABLE IF NOT EXISTS wave_cost_state (
    stock_id VARCHAR(16) PRIMARY KEY,
    as_of DATE NOT NULL,
    close NUMERIC(12,4),
    adj_close NUMERIC(12,4),
    trust_cost NUMERIC(12,4),
    trust_adj_cost NUMERIC(12,4),
    trust_lots NUMERIC(14,2),
    trust_gap_pct NUMERIC(10,4),
    trust_rising BOOLEAN,
    foreign_cost NUMERIC(12,4),
    foreign_adj_cost NUMERIC(12,4),
    foreign_lots NUMERIC(14,2),
    foreign_gap_pct NUMERIC(10,4),
    foreign_rising BOOLEAN,
    avwap NUMERIC(12,4),
    avwap_adj NUMERIC(12,4),
    avwap_anchor_date DATE,
    avwap_days SMALLINT,
    avwap_gap_pct NUMERIC(10,4),
    updated_at TIMESTAMP
)"""


def ensure_table():
    db.execute(SCHEMA)
    db.execute("CREATE INDEX IF NOT EXISTS idx_wave_cost_as_of ON wave_cost_state (as_of)")


def _num(value):
    try:
        v = float(value)
        return v if isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _iso(value):
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def _daily_adj_vwap(bar):
    """計算單日還原價成交均價；優先用官方 amount/volume，異常或缺失時退回典型價。"""
    close = _num(bar.get("close"))
    adj_close = _num(bar.get("adj_close"))
    high = _num(bar.get("high"))
    low = _num(bar.get("low"))
    vol = _num(bar.get("volume"))
    amt = _num(bar.get("amount"))
    if close is None or close <= 0 or adj_close is None or adj_close <= 0:
        return None
    ratio = adj_close / close
    if vol is not None and vol > 0 and amt is not None and amt > 0:
        raw_vwap = amt / vol
        if high is not None and low is not None and low - 0.01 <= raw_vwap <= high + 0.01:
            return raw_vwap * ratio
        if high is None or low is None:
            return raw_vwap * ratio
    adj_h = _num(bar.get("adj_high"))
    adj_l = _num(bar.get("adj_low"))
    if adj_h is not None and adj_l is not None and adj_h > 0 and adj_l > 0:
        return (adj_h + adj_l + adj_close) / 3.0
    return adj_close


class _WaveFifo:
    """長倉先進先出波段成本追蹤器（在還原價空間計算，支援股數縮放與窗口過期）。"""

    def __init__(self, window_days=FIFO_WINDOW_DAYS, min_shares=MIN_FIFO_SHARES):
        self.window_days = int(window_days)
        self.min_shares = float(min_shares)
        self.lots: deque[list[float | int]] = deque()   # [bar_index, qty_shares, adj_vwap]
        self.qty = 0.0
        self.value = 0.0

    def apply_share_ratio(self, ratio):
        if ratio is None or ratio <= 0 or abs(ratio - 1.0) < 1e-9 or not self.lots:
            return
        for lot in self.lots:
            lot[1] *= ratio
        self.qty *= ratio
        self.value *= ratio

    def step(self, idx, net_shares, adj_vwap):
        # 1) 滾出超過波段窗口的舊批次
        cutoff = idx - self.window_days
        while self.lots and self.lots[0][0] <= cutoff:
            _, q, p = self.lots.popleft()
            self.qty -= q
            self.value -= q * p

        # 2) 套用當日法人買賣超
        if net_shares is not None and adj_vwap is not None and adj_vwap > 0:
            if net_shares > 0:
                self.lots.append([idx, float(net_shares), float(adj_vwap)])
                self.qty += float(net_shares)
                self.value += float(net_shares) * float(adj_vwap)
            elif net_shares < 0:
                rem = float(-net_shares)
                while rem > 1e-9 and self.lots:
                    lot = self.lots[0]
                    take = min(rem, lot[1])
                    lot[1] -= take
                    self.qty -= take
                    self.value -= take * lot[2]
                    rem -= take
                    if lot[1] <= 1e-6:
                        self.lots.popleft()

        if self.qty < 1e-6 or not self.lots:
            self.lots.clear()
            self.qty = 0.0
            self.value = 0.0
            return None, 0.0

        if self.qty < self.min_shares:
            return None, self.qty

        cost = self.value / self.qty
        return (cost if isfinite(cost) and cost > 0 else None), self.qty


def compute_series(bars, share_ratios=None, *, fifo_window=FIFO_WINDOW_DAYS):
    """對單檔股票由舊到新計算每日波段成本序列。

    bars 每筆需含：trade_date, open, high, low, close, adj_open, adj_high, adj_low, adj_close,
    volume, amount；可選 trust_net, foreign_net（已含外資自營或分開皆可，若傳 foreign_dealer_net 會自動加總）。
    share_ratios：{YYYY-MM-DD: ratio}（來自 corp_action.share_ratio ≠ 1 的乘積）。
    """
    ratios = {str(k)[:10]: float(v) for k, v in (share_ratios or {}).items() if _num(v) and float(v) > 0}
    trust_fifo = _WaveFifo(window_days=fifo_window)
    foreign_fifo = _WaveFifo(window_days=fifo_window)

    # AVWAP 狀態（均以還原價空間計算，並同步套用 share_ratio）
    anchor_idx = None
    anchor_date = None
    avwap_vol = 0.0
    avwap_val = 0.0
    last_breakout_idx = -10_000

    adj_highs: list[float] = []
    adj_closes: list[float] = []
    volumes: list[float] = []

    out = []
    for i, bar in enumerate(bars):
        day = _iso(bar["trade_date"])[:10]
        ratio = ratios.get(day)
        if ratio is not None and abs(ratio - 1.0) >= 1e-9:
            trust_fifo.apply_share_ratio(ratio)
            foreign_fifo.apply_share_ratio(ratio)
            if anchor_idx is not None:
                avwap_vol *= ratio
                avwap_val *= ratio

        close = _num(bar.get("close"))
        adj_close = _num(bar.get("adj_close"))
        adj_open = _num(bar.get("adj_open"))
        adj_high = _num(bar.get("adj_high"))
        vol = _num(bar.get("volume")) or 0.0
        adj_vwap = _daily_adj_vwap(bar)

        trust_net = _num(bar.get("trust_net"))
        fn = _num(bar.get("foreign_net"))
        fdn = _num(bar.get("foreign_dealer_net"))
        foreign_net = None if (fn is None and fdn is None) else ((fn or 0.0) + (fdn or 0.0))

        t_adj, t_shares = trust_fifo.step(i, trust_net, adj_vwap)
        f_adj, f_shares = foreign_fifo.step(i, foreign_net, adj_vwap)

        # 因果偵測波段首日突破：創近 60 日高 + 量 ≥ 前 20 日均量 1.5 倍 + 收紅且收漲
        if (i >= AVWAP_HIGH_DAYS and adj_close is not None and adj_open is not None
                and adj_vwap is not None and vol > 0):
            prev_high_60 = max(adj_highs[i - AVWAP_HIGH_DAYS:i])
            prev_vol_20 = sum(volumes[i - AVWAP_VOL_DAYS:i]) / AVWAP_VOL_DAYS
            prev_close = adj_closes[i - 1]
            is_breakout = (
                prev_high_60 > 0
                and prev_vol_20 > 0
                and adj_close > prev_high_60
                and vol >= prev_vol_20 * AVWAP_VOL_RATIO
                and adj_close > adj_open
                and adj_close > prev_close
            )
            if is_breakout:
                if anchor_idx is None or (i - last_breakout_idx) > AVWAP_COOLDOWN_DAYS:
                    anchor_idx = i
                    anchor_date = day
                    avwap_vol = 0.0
                    avwap_val = 0.0
                last_breakout_idx = i

        avwap_adj = None
        avwap_days = None
        cur_anchor = anchor_date
        if anchor_idx is not None:
            age = i - anchor_idx + 1
            if age > AVWAP_MAX_AGE_DAYS:
                anchor_idx = None
                anchor_date = None
                avwap_vol = 0.0
                avwap_val = 0.0
                cur_anchor = None
            else:
                if vol > 0 and adj_vwap is not None:
                    avwap_vol += vol
                    avwap_val += vol * adj_vwap
                if avwap_vol > 0:
                    avwap_adj = avwap_val / avwap_vol
                    avwap_days = age

        adj_highs.append(adj_high if adj_high is not None else (adj_close or 0.0))
        adj_closes.append(adj_close if adj_close is not None else 0.0)
        volumes.append(vol)

        # 換算回當日原始價座標（便於顯示原始價與對照）
        raw_scale = (close / adj_close) if (close and adj_close and adj_close > 0) else None
        t_raw = (t_adj * raw_scale) if (t_adj is not None and raw_scale is not None) else None
        f_raw = (f_adj * raw_scale) if (f_adj is not None and raw_scale is not None) else None
        a_raw = (avwap_adj * raw_scale) if (avwap_adj is not None and raw_scale is not None) else None

        out.append({
            "date": day,
            "close": close,
            "adj_close": adj_close,
            "trust_adj_cost": round(t_adj, 6) if t_adj is not None else None,
            "trust_cost": round(t_raw, 4) if t_raw is not None else None,
            "trust_lots": round(t_shares / 1000.0, 2) if t_shares else 0.0,
            "foreign_adj_cost": round(f_adj, 6) if f_adj is not None else None,
            "foreign_cost": round(f_raw, 4) if f_raw is not None else None,
            "foreign_lots": round(f_shares / 1000.0, 2) if f_shares else 0.0,
            "avwap_adj": round(avwap_adj, 6) if avwap_adj is not None else None,
            "avwap": round(a_raw, 4) if a_raw is not None else None,
            "avwap_anchor_date": cur_anchor,
            "avwap_days": avwap_days,
        })
    return out


def _gap_pct(close, cost):
    if close is None or cost is None or cost <= 0:
        return None
    return round((close / cost - 1.0) * 100.0, 4)


def summarize(points):
    """由日序列產生最新交易日摘要（含乖離率與 5 日成本上行判斷）。"""
    if not points:
        return {}
    last = points[-1]
    prev5 = points[-6] if len(points) >= 6 else None
    ac = last["adj_close"]

    t_gap = _gap_pct(ac, last["trust_adj_cost"])
    f_gap = _gap_pct(ac, last["foreign_adj_cost"])
    a_gap = _gap_pct(ac, last["avwap_adj"])

    t_rising = (
        prev5 is not None
        and last["trust_adj_cost"] is not None
        and prev5["trust_adj_cost"] is not None
        and last["trust_adj_cost"] > prev5["trust_adj_cost"]
    )
    f_rising = (
        prev5 is not None
        and last["foreign_adj_cost"] is not None
        and prev5["foreign_adj_cost"] is not None
        and last["foreign_adj_cost"] > prev5["foreign_adj_cost"]
    )

    return {
        "as_of": last["date"],
        "close": last["close"],
        "adj_close": ac,
        "trust_cost": last["trust_cost"],
        "trust_adj_cost": last["trust_adj_cost"],
        "trust_lots": last["trust_lots"],
        "trust_gap_pct": t_gap,
        "trust_rising": t_rising if last["trust_adj_cost"] is not None else None,
        "foreign_cost": last["foreign_cost"],
        "foreign_adj_cost": last["foreign_adj_cost"],
        "foreign_lots": last["foreign_lots"],
        "foreign_gap_pct": f_gap,
        "foreign_rising": f_rising if last["foreign_adj_cost"] is not None else None,
        "avwap": last["avwap"],
        "avwap_adj": last["avwap_adj"],
        "avwap_anchor_date": last["avwap_anchor_date"],
        "avwap_days": last["avwap_days"],
        "avwap_gap_pct": a_gap,
    }


def _load_share_ratios(stock_ids, start_date=None, end_date=None):
    if not stock_ids:
        return {}
    conds = ["stock_id = ANY(%(ids)s)", "share_ratio IS NOT NULL", "share_ratio > 0", "share_ratio <> 1"]
    params = {"ids": list(stock_ids)}
    if start_date:
        conds.append("action_date >= %(s)s")
        params["s"] = start_date
    if end_date:
        conds.append("action_date <= %(e)s")
        params["e"] = end_date
    rows = db.query(
        "SELECT stock_id, action_date, share_ratio FROM corp_action WHERE " + " AND ".join(conds),
        params,
    )
    out = {}
    for r in rows:
        sid = r["stock_id"]
        d = _iso(r["action_date"])[:10]
        cur = out.setdefault(sid, {})
        cur[d] = cur.get(d, 1.0) * float(r["share_ratio"])
    return out


def load_batch_bars(stock_ids, start_date=None, end_date=None, limit_bars=None):
    """批次由 PostgreSQL 載入價量＋三大法人（由舊到新）。"""
    if not stock_ids:
        return {}
    params = {"ids": list(stock_ids)}
    if limit_bars:
        end_cond = ""
        if end_date:
            end_d = date.fromisoformat(_iso(end_date)[:10])
            # 每年約 245 交易日，往前抓 max(limit_bars * 1.8, 540) 日曆天足夠涵蓋 limit_bars 根日線，避免全表掃描 16 年
            floor_d = date.fromordinal(max(1, end_d.toordinal() - max(int(limit_bars * 2), 560)))
            end_cond = " AND p.trade_date BETWEEN %(floor_d)s AND %(e)s"
            params["floor_d"] = floor_d
            params["e"] = end_d
        params["n"] = int(limit_bars)
        sql = (
            "SELECT stock_id, trade_date, open, high, low, close, adj_open, adj_high, adj_low, adj_close, "
            "volume, amount, trust_net, foreign_net, foreign_dealer_net FROM ("
            "  SELECT p.stock_id, p.trade_date, p.open, p.high, p.low, p.close, "
            "         p.adj_open, p.adj_high, p.adj_low, p.adj_close, p.volume, p.amount, "
            "         i.trust_net, i.foreign_net, i.foreign_dealer_net, "
            "         row_number() OVER (PARTITION BY p.stock_id ORDER BY p.trade_date DESC) AS rn "
            "  FROM price_daily p "
            "  LEFT JOIN inst_trades i ON i.stock_id = p.stock_id AND i.trade_date = p.trade_date "
            f"  WHERE p.stock_id = ANY(%(ids)s) AND p.adj_close IS NOT NULL{end_cond}"
            ") z WHERE rn <= %(n)s ORDER BY stock_id, trade_date"
        )
    else:
        conds = ["p.stock_id = ANY(%(ids)s)", "p.adj_close IS NOT NULL"]
        if start_date:
            conds.append("p.trade_date >= %(s)s")
            params["s"] = start_date
        if end_date:
            conds.append("p.trade_date <= %(e)s")
            params["e"] = end_date
        sql = (
            "SELECT p.stock_id, p.trade_date, p.open, p.high, p.low, p.close, "
            "p.adj_open, p.adj_high, p.adj_low, p.adj_close, p.volume, p.amount, "
            "i.trust_net, i.foreign_net, i.foreign_dealer_net "
            "FROM price_daily p "
            "LEFT JOIN inst_trades i ON i.stock_id = p.stock_id AND i.trade_date = p.trade_date "
            "WHERE " + " AND ".join(conds) + " ORDER BY p.stock_id, p.trade_date"
        )
    grouped = {}
    for row in db.query(sql, params):
        grouped.setdefault(row["stock_id"], []).append(row)
    return grouped


def compute_stock_series(stock_id, start_date=None, end_date=None, limit_bars=None):
    """單檔即時由 PostgreSQL 計算三條波段成本日序列。"""
    bars = load_batch_bars([stock_id], start_date=start_date, end_date=end_date, limit_bars=limit_bars).get(stock_id, [])
    if not bars:
        return []
    ratios = _load_share_ratios([stock_id], start_date=bars[0]["trade_date"], end_date=bars[-1]["trade_date"]).get(stock_id)
    return compute_series(bars, ratios)


def add_to_chart(stock_id, rows, *, adj=True):
    """將投信 FIFO、外資 FIFO、突破日錨定 VWAP 疊加至日／週／月 K 線資料列。

    需在呼叫 main_cost.add_to_chart 之前呼叫（或各自讀 last_day），不破壞既有 main_cost 欄位。
    """
    if not rows:
        return rows
    first_day = _iso(rows[0].get("last_day") or rows[0]["trade_date"])[:10]
    last_day = _iso(rows[-1].get("last_day") or rows[-1]["trade_date"])[:10]
    # 往前多抓足夠的暖身交易日（~450 日曆天 ≈ 300 交易日）確保左端 FIFO 與突破錨點完整
    start_pad = date.fromisoformat(first_day).toordinal() - 480
    series = compute_stock_series(stock_id, start_date=date.fromordinal(max(1, start_pad)), end_date=last_day)
    by_day = {p["date"]: p for p in series}

    t_key = "trust_adj_cost" if adj else "trust_cost"
    f_key = "foreign_adj_cost" if adj else "foreign_cost"
    a_key = "avwap_adj" if adj else "avwap"

    for row in rows:
        day = _iso(row.get("last_day") or row["trade_date"])[:10]
        p = by_day.get(day)
        row["trust_cost"] = round(p[t_key], 4) if (p and p[t_key] is not None) else None
        row["foreign_cost"] = round(p[f_key], 4) if (p and p[f_key] is not None) else None
        row["avwap"] = round(p[a_key], 4) if (p and p[a_key] is not None) else None

    summary = summarize(series)
    if summary:
        rows[-1]["wave_cost_info"] = {
            "date": summary["as_of"],
            "adj": bool(adj),
            "trust_cost": round(summary[t_key], 2) if summary[t_key] is not None else None,
            "trust_gap_pct": summary["trust_gap_pct"],
            "trust_lots": summary["trust_lots"],
            "trust_rising": summary["trust_rising"],
            "foreign_cost": round(summary[f_key], 2) if summary[f_key] is not None else None,
            "foreign_gap_pct": summary["foreign_gap_pct"],
            "foreign_lots": summary["foreign_lots"],
            "foreign_rising": summary["foreign_rising"],
            "avwap": round(summary[a_key], 2) if summary[a_key] is not None else None,
            "avwap_anchor_date": summary["avwap_anchor_date"],
            "avwap_days": summary["avwap_days"],
            "avwap_gap_pct": summary["avwap_gap_pct"],
        }
    return rows


def read_states(stock_ids, as_of=None):
    """由 wave_cost_state 讀取已落地的最新波段成本；若表不存在或日期不符則回空或補算。"""
    if not stock_ids:
        return {}
    exists = db.query("SELECT to_regclass('public.wave_cost_state') AS t")[0]["t"] is not None
    if not exists:
        return {}
    rows = db.query("SELECT * FROM wave_cost_state WHERE stock_id = ANY(%(ids)s)", {"ids": list(stock_ids)})
    out = {}
    for r in rows:
        if as_of and _iso(r["as_of"])[:10] != _iso(as_of)[:10]:
            continue
        out[r["stock_id"]] = {
            "as_of": _iso(r["as_of"])[:10],
            "close": _num(r["close"]),
            "adj_close": _num(r["adj_close"]),
            "trust_cost": _num(r["trust_cost"]),
            "trust_adj_cost": _num(r["trust_adj_cost"]),
            "trust_lots": _num(r["trust_lots"]),
            "trust_gap_pct": _num(r["trust_gap_pct"]),
            "trust_rising": r["trust_rising"],
            "foreign_cost": _num(r["foreign_cost"]),
            "foreign_adj_cost": _num(r["foreign_adj_cost"]),
            "foreign_lots": _num(r["foreign_lots"]),
            "foreign_gap_pct": _num(r["foreign_gap_pct"]),
            "foreign_rising": r["foreign_rising"],
            "avwap": _num(r["avwap"]),
            "avwap_adj": _num(r["avwap_adj"]),
            "avwap_anchor_date": _iso(r["avwap_anchor_date"])[:10] if r["avwap_anchor_date"] else None,
            "avwap_days": int(r["avwap_days"]) if r["avwap_days"] is not None else None,
            "avwap_gap_pct": _num(r["avwap_gap_pct"]),
        }
    return out


def compute_summaries(stock_ids, as_of=None):
    """對指定股票即時由 PostgreSQL 批次算出截至 as_of 的波段成本摘要。"""
    if not stock_ids:
        return {}
    grouped = load_batch_bars(stock_ids, end_date=as_of, limit_bars=HISTORY_PAD_DAYS)
    if not grouped:
        return {}
    min_d = min(bars[0]["trade_date"] for bars in grouped.values() if bars)
    max_d = max(bars[-1]["trade_date"] for bars in grouped.values() if bars)
    ratios = _load_share_ratios(list(grouped.keys()), start_date=min_d, end_date=max_d)
    out = {}
    for sid, bars in grouped.items():
        if not bars:
            continue
        if as_of and _iso(bars[-1]["trade_date"])[:10] != _iso(as_of)[:10]:
            continue
        out[sid] = summarize(compute_series(bars, ratios.get(sid)))
    return out


def attach_scan(scan, codes=None):
    """為決策中心掃描候選附上 wave_cost 摘要（優先讀 wave_cost_state，缺漏自動即時補算）。"""
    items = scan.get("items", [])
    if not items:
        return scan
    if codes is not None and not (set(codes) & LABELS.keys()):
        return scan
    ids = [r["stock_id"] for r in items]
    as_of = scan.get("as_of")
    states = read_states(ids, as_of=as_of)
    missing = [sid for sid in ids if sid not in states]
    if missing:
        states.update(compute_summaries(missing, as_of=as_of))
    return {**scan, "items": [{**r, "wave_cost": states.get(r["stock_id"])} for r in items]}


def check(data, code):
    """決策中心加強條件評估（無資料或不合門檻一律不通過）。"""
    if not data:
        return {"passed": False, "reason": "無波段成本資料（可能尚無投信／外資部位或近期無突破錨點）"}
    if code in ("trust_cost_above", "trust_cost_near", "trust_cost_support"):
        cost = _num(data.get("trust_cost"))
        gap = _num(data.get("trust_gap_pct"))
        if cost is None or gap is None:
            return {"passed": False, "reason": "無投信有效波段部位（近一年無剩餘持倉）"}
        if code == "trust_cost_above":
            ok = gap > 0
            return {"passed": ok, "reason": f"投信成本 {cost:.2f} 元，收盤乖離 {gap:+.2f}%（需 > 0%）"}
        if code == "trust_cost_near":
            ok = abs(gap) <= 5.0 + 1e-9
            return {"passed": ok, "reason": f"投信成本 {cost:.2f} 元，收盤乖離 {gap:+.2f}%（需 ±5% 內）"}
        rising = data.get("trust_rising") is True
        ok = rising and 0.0 <= gap <= 5.0 + 1e-9
        trend = "成本上行" if rising else "成本未上行"
        return {"passed": ok, "reason": f"投信成本 {cost:.2f} 元（{trend}），乖離 {gap:+.2f}%（需上行且 0%～+5%）"}
    if code == "foreign_cost_above":
        cost = _num(data.get("foreign_cost"))
        gap = _num(data.get("foreign_gap_pct"))
        if cost is None or gap is None:
            return {"passed": False, "reason": "無外資有效波段部位（近一年無剩餘持倉）"}
        ok = gap > 0
        return {"passed": ok, "reason": f"外資成本 {cost:.2f} 元，收盤乖離 {gap:+.2f}%（需 > 0%）"}
    if code in ("avwap_above", "avwap_near"):
        cost = _num(data.get("avwap"))
        gap = _num(data.get("avwap_gap_pct"))
        anchor = data.get("avwap_anchor_date") or "—"
        if cost is None or gap is None:
            return {"passed": False, "reason": "近一年無帶量創 60 日高突破錨點"}
        if code == "avwap_above":
            ok = gap > 0
            return {"passed": ok, "reason": f"突破 VWAP {cost:.2f} 元（錨點 {anchor}），乖離 {gap:+.2f}%（需 > 0%）"}
        ok = 0.0 <= gap <= 5.0 + 1e-9
        return {"passed": ok, "reason": f"突破 VWAP {cost:.2f} 元（錨點 {anchor}），乖離 {gap:+.2f}%（需 0%～+5%）"}
    raise ValueError(f"不支援的波段成本條件：{code}")
