"""強哥選股與策略離線研究程式與報告目錄。"""
from pathlib import Path
import sys

_HERE = Path(__file__).resolve().parent
for _p in (str(_HERE.parent), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
