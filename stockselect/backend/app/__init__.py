from pathlib import Path
import sys

_RESEARCH = str(Path(__file__).resolve().parents[1] / "research")
if _RESEARCH not in sys.path:
    sys.path.insert(0, _RESEARCH)
