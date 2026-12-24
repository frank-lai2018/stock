"""Brooks 月選。只讀每晚 ai_brook/brooks_research/monthly.py 算好的檔案，不查資料庫、不改名單。"""
import json
from datetime import date
from pathlib import Path

CACHE = Path(__file__).resolve().parents[1] / ".local" / "brooks" / "latest.json"
STALE_DAYS = 5


def report(path=CACHE, today=None):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    late = ((today or date.today()) - date.fromisoformat(data["as_of"])).days
    data["warnings"] = [f"資料停在 {data['as_of']}，已經 {late} 天沒有更新。如果不是連假，請檢查每晚更新。"] if late > STALE_DAYS else []
    return data
