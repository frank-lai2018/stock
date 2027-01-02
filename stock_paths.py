r"""stock_paths.py — 跟電腦有關的路徑統一從這裡拿。設定寫在專案根目錄的 .env（範本 .env.example）。

取值順序：環境變數 → .env → 預設值。沒有 .env 時用原本正式機的 H:\data，行為和以前一樣。
新程式請寫 `from stock_paths import DATA_DIR`，不要再寫死磁碟代號。BAT 由 load_env.bat 讀同一份 .env。

檢查目前設定：python stock_paths.py
"""
import os
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.path.join(ROOT, ".env")


def read_env(path=ENV_FILE):
    r"""讀 KEY=VALUE。不用 python-dotenv：它會把 "D:\backup" 裡的 \b 當成跳脫字元。"""
    values = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                key, sep, value = line.partition("=")
                if sep and not key.startswith("#"):
                    values[key.strip()] = value.strip().strip('"')
    return values


FILE = read_env()


def setting(name, default=""):
    return os.environ.get(name) or FILE.get(name) or default


def folder(name, default=""):
    """路徑設定；相對路徑以專案根目錄為準，不受執行位置影響。沒設定就回空字串。"""
    value = setting(name, default)
    return os.path.normpath(os.path.join(ROOT, value)) if value else ""


DATA_DIR = folder("STOCK_DATA_DIR", r"H:\data")              # 股價、籌碼、財報等 CSV 的根目錄
FUNDAMENTALS_DIR = os.path.join(DATA_DIR, "Fundamentals")
CHIPS_DIR = os.path.join(DATA_DIR, "Chips")
INDEX_DIR = os.path.join(DATA_DIR, "Index")
HOLDERS_DIR = os.path.join(DATA_DIR, "Holders")
CORP_ACTIONS_DIR = os.path.join(DATA_DIR, "CorpActions")
ETF_HOLD_DIR = os.path.join(DATA_DIR, "ETF_HOLD")
MEMORY_INBOX_DIR = folder("MEMORY_INBOX_DIR", os.path.join(DATA_DIR, "MemoryInbox"))
MEMORY_AUTO_FETCH = (setting("MEMORY_AUTO_FETCH", "all") or "all").strip().lower()

BACKUP_DIR = folder("STOCK_BACKUP_DIR")                      # 沒有預設值，備份時才要求設定
PG_BIN_DIR = folder("STOCK_PG_BIN")                          # 這兩個留空＝從 PATH 找
RCLONE_BIN_DIR = folder("STOCK_RCLONE_BIN")
RCLONE_REMOTE = setting("STOCK_RCLONE_REMOTE")


def main():
    print(f"設定檔：{ENV_FILE}" + ("" if os.path.exists(ENV_FILE) else "（沒有這個檔，以下是環境變數或預設值）"))
    for name, value in (("STOCK_DATA_DIR", DATA_DIR), ("STOCK_BACKUP_DIR", BACKUP_DIR),
                        ("MEMORY_INBOX_DIR", MEMORY_INBOX_DIR),
                        ("STOCK_PYTHON", setting("STOCK_PYTHON")), ("STOCK_PG_BIN", PG_BIN_DIR),
                        ("STOCK_RCLONE_BIN", RCLONE_BIN_DIR)):
        found = value and (os.path.exists(value) or shutil.which(value))
        print(f"  [{'OK' if found else '不存在' if value else '沒設定'}] {name} = {value}")
    print(f"  [OK] MEMORY_AUTO_FETCH = {MEMORY_AUTO_FETCH}")


if __name__ == "__main__":
    main()
