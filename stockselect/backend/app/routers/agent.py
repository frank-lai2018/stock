"""掛載根目錄 agent/ 的手動研究介面；不在載入時啟動工作。"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.web import router
