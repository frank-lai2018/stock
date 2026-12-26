"""通知用證交所休市表；不能把「開始／最後交易日」資訊列誤當休市。

當日有新行情時以 DB 交易日為準；只有沒有當日行情時才查官方休市表。
颱風等臨時停市若不在表內，以「當日行情未取得」提醒，不推舊買點。
"""
import json
import time
from datetime import date
from pathlib import Path
from urllib.request import urlopen

from .line_notify import LOCAL_DIR

HOLIDAY_URL = "https://openapi.twse.com.tw/v1/holidaySchedule/holidaySchedule"
OVERRIDES = Path(__file__).resolve().parents[1] / "market_closures.json"


def confirmed_closures():
    """版本化官方臨時休市公告；一般年度休市仍由官方表更新。"""
    try:
        rows = json.loads(OVERRIDES.read_text(encoding="utf-8"))
        return {key: row["reason"] for key, row in rows.items()
                if isinstance(row, dict) and row.get("source") and row.get("reason")}
    except (OSError, ValueError, AttributeError):
        return {}


def parse_holidays(rows, year):
    if not isinstance(rows, list) or len(rows) < 5:
        raise ValueError("休市表資料不足")
    dates = {}
    for row in rows:
        raw = str(row.get("Date", ""))
        if len(raw) != 7 or not raw.isdigit():
            raise ValueError("休市表日期格式異常")
        d = date(int(raw[:3]) + 1911, int(raw[3:5]), int(raw[5:7]))
        if d.year != year:
            raise ValueError("休市表年份不符")
        name = row.get("Name") or "官方休市日"
        if "開始交易" in name or "最後交易" in name:
            continue
        dates[d.isoformat()] = name
    return dates


def cached_years(path):
    """本機已存的休市表：{年份: {"fetched_at", "holidays"}}。證交所每年 12 月就只提供隔年的表，所以各年分開留著。"""
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        years = saved["years"] if "years" in saved else {str(saved["year"]): saved}      # 舊格式只有一個年份
        return {year: {"fetched_at": table["fetched_at"], "holidays": table["holidays"]} for year, table in years.items()
                if isinstance(table["fetched_at"], (int, float)) and isinstance(table["holidays"], dict)}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def closed_reason(requested, *, cache_path=None, opener=urlopen, now=time.time):
    if requested.isoformat() in confirmed_closures():
        return confirmed_closures()[requested.isoformat()]
    if requested.weekday() >= 5:
        return "週末休市"
    path = cache_path or LOCAL_DIR / "holiday_schedule.json"
    years = cached_years(path)
    cached = years.get(str(requested.year))
    # 已經過完的年份官方不再提供，用留下來的表，不必再問。
    if cached and (now() - cached["fetched_at"] < 86400 or requested.year < date.fromtimestamp(now()).year):
        return cached["holidays"].get(requested.isoformat())
    try:
        with opener(HOLIDAY_URL, timeout=10) as response:
            holidays = parse_holidays(json.load(response), requested.year)
        path.parent.mkdir(parents=True, exist_ok=True)
        years[str(requested.year)] = {"fetched_at": now(), "holidays": holidays}
        path.write_text(json.dumps({"years": years}, ensure_ascii=False), encoding="utf-8")
        return holidays.get(requested.isoformat())
    except (OSError, ValueError, KeyError, TypeError):
        # 無可信休市資訊時回 None；呼叫端顯示資料未取得，不當作正常更新成功。
        return cached["holidays"].get(requested.isoformat()) if cached else None
