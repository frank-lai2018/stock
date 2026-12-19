"""強漲後回檔的縮量長下影：當日等待、僅隔日可轉強，全程只供提前觀察。"""
from .execution import day, number

PATTERN = "pullback_shadow"
LABEL = "強漲回檔・縮量長下影（實驗）"
VERSION = "pullback-shadow-v1"
MIN_BARS = 40
PEAK_LOOKBACK = 10
GAIN_LOOKBACK = 20
MIN_GAIN = .20
MIN_PULLBACK = .05
MAX_PULLBACK = .25
MAX_VOLUME_RATIO = .60
MIN_LOWER_SHADOW = .50
MAX_BODY = .40
MIN_CLOSE_POSITION = .70
FOLLOW_DAYS = 3
RISK_PCT = .08
VOLUME_NOTE = "量縮可能受處置／分盤撮合影響；不據此認定惜售，交易限制待核對"
RULE = ("獨立提前觀察：RS≥70、站上往上的20日線；前10交易日最高點（同高取最近）之收盤較其20日前漲≥20%，"
        "自該高點至訊號低點回檔5%～25%；下影≥振幅50%、實體≤40%、收盤位於上方30%，量≤此前20日均量0.6倍。"
        "訊號當日待確認；僅下一交易日收紅、實體≥50%、收盤位於上方30%且高於訊號高點，才標為隔日轉強觀察。"
        "轉強仍不配置；至訊號後第3交易日追蹤，觸及訊號低點、轉強後收回訊號高點以下或逾期即終止。")


def _trend(bars):
    return (len(bars) >= 25 and bars[-1]["close"] > sum(b["close"] for b in bars[-20:]) / 20
            > sum(b["close"] for b in bars[-25:-5]) / 20)


def seed(bars):
    """純價量形態，只看這根收盤前已有資料；RS 由每個掃描日的 observation 過濾。"""
    if len(bars) < MIN_BARS or not _trend(bars):
        return None
    cur = bars[-1]
    spread = cur["high"] - cur["low"]
    avg = sum(b["volume"] for b in bars[-21:-1]) / 20
    if spread <= 0 or avg <= 0 or cur["volume"] <= 0:
        return None
    lower = (min(cur["open"], cur["close"]) - cur["low"]) / spread
    body = abs(cur["close"] - cur["open"]) / spread
    position = (cur["close"] - cur["low"]) / spread
    ratio = cur["volume"] / avg
    if not (lower >= MIN_LOWER_SHADOW and body <= MAX_BODY and position >= MIN_CLOSE_POSITION
            and ratio <= MAX_VOLUME_RATIO):
        return None
    i = max(range(len(bars) - PEAK_LOOKBACK - 1, len(bars) - 1), key=lambda j: (bars[j]["high"], j))
    peak = bars[i]
    gain = peak["close"] / bars[i - GAIN_LOOKBACK]["close"] - 1
    pullback = 1 - cur["low"] / peak["high"]
    if not (gain >= MIN_GAIN and MIN_PULLBACK <= pullback <= MAX_PULLBACK and cur["high"] < peak["high"]):
        return None
    return {"signal_date": str(day(cur["trade_date"])), "signal_high": cur["high"],
            "signal_low": cur["low"], "signal_close": cur["close"], "peak_date": str(day(peak["trade_date"])),
            "peak_high": peak["high"], "gain20_pct": round(gain * 100, 2),
            "pullback_pct": round(pullback * 100, 2), "lower_shadow_pct": round(lower * 100, 2),
            "body_pct": round(body * 100, 2), "close_position_pct": round(position * 100, 2),
            "volume_ratio": round(ratio, 3)}


def observation(bars, rs, factor=1, market_calendar=None):
    rs = number(rs)
    if rs is None or rs < 70 or not _trend(bars):
        return None
    for age in range(FOLLOW_DAYS + 1):
        prefix = bars[:len(bars) - age]
        found = seed(prefix)
        if not found:
            continue
        confirmation_date = None
        if age:
            after = bars[-age:]
            turn = after[0]  # 只認訊號的「下一交易日」，不准延後補確認。
            if market_calendar is not None:
                next_market_day = min((day(d) for d in market_calendar
                                       if day(prefix[-1]["trade_date"]) < day(d) <= day(bars[-1]["trade_date"])), default=None)
                if next_market_day != day(turn["trade_date"]):
                    continue  # 停牌／缺日不能把數天後的復牌 K 當成隔日轉強。
            spread = turn["high"] - turn["low"]
            if (spread <= 0 or turn["volume"] <= 0 or turn["close"] <= turn["open"]
                    or (turn["close"] - turn["open"]) / spread < .5
                    or (turn["close"] - turn["low"]) / spread < MIN_CLOSE_POSITION
                    or any(b["low"] <= found["signal_low"] or b["close"] <= found["signal_high"] for b in after)):
                continue
            confirmation_date = str(day(turn["trade_date"]))
        result = dict(found)
        for key in ("signal_high", "signal_low", "signal_close", "peak_high"):
            result[key] = round(found[key] / factor, 2)
        cap = found["signal_low"] / (1 - RISK_PCT)
        beyond = bars[-1]["close"] > cap
        confirmation = ("隔日收盤已越過訊號高點，持續提前觀察" if age else "等待下一交易日收紅並收過訊號高點，否則本次觀察終止")
        if beyond:
            confirmation += "；超過8%結構風險參考上限，暫不追價"
        confirmation += "；尚未確認原強哥買點，不配置部位"
        result.update(eligible=True, type=PATTERN, label=LABEL, version=VERSION,
                      stage="turned" if age else "pending", turned=bool(age), age_days=age,
                      confirmation_date=confirmation_date, confirmation=confirmation,
                      risk_reference_max=round(cap / factor, 2), exceeds_risk_reference=beyond,
                      structure_risk_pct=round((1 - found["signal_low"] / bars[-1]["close"]) * 100, 2),
                      extension_pct=round((bars[-1]["close"] / found["peak_high"] - 1) * 100, 2),
                      volume_note=VOLUME_NOTE, reason="長下影分支僅列提前觀察，不是買進訊號")
        return result
    return None


def waiting_strategy(observed, key, version, source):
    checks = [
        {"label": "RS≥70、站上往上的20日線", "passed": True, "reason": "當日趨勢條件通過"},
        {"label": "強漲後回檔", "passed": True, "reason": f"前段漲{observed['gain20_pct']:g}%；回檔{observed['pullback_pct']:g}%"},
        {"label": "縮量長下影", "passed": True, "reason": f"下影{observed['lower_shadow_pct']:g}%；量比{observed['volume_ratio']:g}"},
        {"label": "隔日轉強觀察", "passed": observed["turned"], "reason": observed["confirmation"]},
        {"label": "原強哥可執行買點", "passed": False, "reason": "本分支不授權成交或配置"},
    ]
    info = {"version": version, "setup_type": PATTERN, "setup_label": LABEL, "pattern_name": LABEL,
            "neckline": None, "breakout_date": None, "age_days": None, "extension_pct": None,
            "volume_ratio": observed["volume_ratio"], "close_position_pct": observed["close_position_pct"],
            "invalid_below": None, "max_entry": None, "checks": checks, "source": source}
    return {"key": key, "label": "強哥", "score": 60, "status": "waiting", "signal_state": "waiting",
            "stage": PATTERN, "pattern": PATTERN, "pattern_name": LABEL, "signal_date": None,
            "entry": None, "stop": None, "target": None, "risk_pct": None, "rr": None, "max_entry": None,
            "blockers": [observed["reason"], observed["confirmation"]], "notes": [source, VOLUME_NOTE],
            "parts": {}, "pattern_prior": None, "lin_bojin": info}
