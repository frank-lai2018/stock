"""強哥研究總整理與各輪報告：只讀取 research 資料夾裡已經寫好的檔案。"""
import html
import re

from ...paths import BACKEND_DIR

ROOT = BACKEND_DIR / "research"
MANUAL = "LIN_SCREEN.md"      # 放在 backend 底下，總整理會連到它
NAME = re.compile(r"lin_\w+(/\w+)?\.(html|md|csv)", re.ASCII)
PAGE = """<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{margin:0;padding:28px 5%;color:#183338;font:16px/1.8 system-ui,"Microsoft JhengHei",sans-serif}}pre{{margin:0;font:inherit;white-space:pre-wrap;overflow-wrap:anywhere}}</style></head><body><pre>{text}</pre></body></html>"""


def find(name):
    """報告的檔案位置；只接受 research 底下 lin_ 開頭的報告與明細，其他名稱一律當成找不到。"""
    if name == MANUAL:
        return BACKEND_DIR / MANUAL
    path = ROOT / name
    if not NAME.fullmatch(name) or not path.is_file():
        raise FileNotFoundError(name)
    return path


def overview():
    """最新一份總整理。連到上一層的說明改成同一層，網站上才點得開。"""
    pages = sorted(ROOT.glob("lin_overview_*.html"))
    if not pages:
        raise FileNotFoundError("lin_overview")
    return pages[-1].read_text(encoding="utf-8").replace(f'href="../{MANUAL}"', f'href="{MANUAL}"')


def page(path):
    """報告的網頁內容：有排版好的 html 就用它，只有 md 的照原文顯示。"""
    ready = path.with_suffix(".html")
    if ready.is_file():
        return ready.read_text(encoding="utf-8")
    return PAGE.format(title=html.escape(path.stem), text=html.escape(path.read_text(encoding="utf-8-sig")))
