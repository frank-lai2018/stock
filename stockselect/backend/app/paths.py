"""後端資料夾的位置。其他程式都從這裡取得，搬到哪一層都不用重新推算。"""
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
LOCAL_DIR = BACKEND_DIR / ".local"
