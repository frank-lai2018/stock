import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))
import stock_paths  # 專案根目錄：資料路徑統一讀根目錄的 .env

load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL", "")
CORS_ORIGINS = [o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]

# 認證與 Session 設定（Session 存於 PostgreSQL app_session，Cookie 只放隨機權杖）
AUTH_COOKIE_NAME = os.environ.get("AUTH_COOKIE_NAME", "stockselect_session")
AUTH_COOKIE_SECURE = os.environ.get("AUTH_COOKIE_SECURE", "false").strip().lower() in ("1", "true", "yes")
AUTH_SESSION_DAYS = max(1, int(os.environ.get("AUTH_SESSION_DAYS", "7")))
AUTH_REMEMBER_DAYS = max(1, int(os.environ.get("AUTH_REMEMBER_DAYS", "30")))
AUTH_ALLOW_REGISTER = os.environ.get("AUTH_ALLOW_REGISTER", "true").strip().lower() in ("1", "true", "yes")

# 官方券商分點 CSV 收件資料夾（人工下載後全部丟進這裡，按一鍵掃描自動辨識入庫並歸檔）；沒設定就放資料根目錄底下
BROKER_INBOX_DIR = stock_paths.folder("BROKER_INBOX_DIR", os.path.join(stock_paths.DATA_DIR, "BrokerInbox"))
