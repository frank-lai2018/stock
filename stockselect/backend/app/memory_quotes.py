"""記憶體日報價。網頁、排程與移機共用相同的驗證及只增不改的匯入流程。"""
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from io import StringIO
from pathlib import Path
import re
from urllib.parse import urlsplit

from psycopg2.extras import execute_values

from . import db
import stock_paths

TAIPEI = timezone(timedelta(hours=8))
INBOX = Path(stock_paths.folder("MEMORY_INBOX_DIR", str(Path(stock_paths.DATA_DIR) / "MemoryInbox")))
FIELDS = ("series", "kind", "quoted_on", "published_at", "usd", "source", "url", "note", "recorded_at")
# 規格固定計價單位，不把晶圓、模組和裸晶片混算。關聯僅供觀察。
GROUPS = [
    ("DDR4", [("ddr4_8", "8Gb 3200"), ("ddr4_16", "16Gb 3200")], ["2408", "2344", "3260", "4967", "8271"]),
    ("DDR5", [("ddr5_16", "16Gb 4800/5600")], ["2408", "3260", "4967", "8271"]),
    ("NOR Flash", [("nor_128", "128Mb"), ("nor_256", "256Mb")], ["2337", "2344"]),
    ("SLC NAND", [("slc_1", "1Gb 128MB×8"), ("slc_2", "2Gb 256MB×8")], ["2337", "2344"]),
    ("MLC NAND", [("mlc_32", "32Gb 4GB×8"), ("mlc_64", "64Gb 8GB×8")], ["2337", "8299"]),
    ("TLC NAND", [("tlc_512", "512Gb Wafer"), ("tlc_256", "256Gb Wafer")], ["8299", "3260", "4967", "8271"]),
    ("eMMC", [("emmc_64", "64GB"), ("emmc_32", "32GB")], ["8299", "3260"]),
    ("HBM", [("hbm3e", "HBM3E 24GB"), ("hbm4", "HBM4 36GB")], ["3711", "6239"]),
]
ROLES = {"2408": "製造", "2344": "製造", "2337": "製造", "8299": "控制 IC／儲存",
         "3260": "模組", "4967": "模組", "8271": "模組", "3711": "封測觀察", "6239": "封測觀察"}
SERIES = {key for _, specs, _ in GROUPS for key, _ in specs}
KINDS = ("spot", "contract", "outlook")


def _text(data, key, size):
    value = (data.get(key) or "").strip()
    if (len(value) > size or re.search(r"[\x00-\x1f]", value)
            or value.startswith(("=", "+", "-", "@"))):
        raise ValueError(f"{key} 最多 {size} 字，請勿使用控制字元或以公式符號開頭")
    return value


def _parse(row, now, restore):
    series, kind = row["series"].strip(), row["kind"].strip()
    if series not in SERIES or kind not in KINDS:
        raise ValueError("規格代碼或報價類型錯誤")
    pub = row["published_at"].strip()
    try:
        day = datetime.strptime(row["quoted_on"].strip(), "%Y-%m-%d").date()
        published = datetime.strptime(pub, "%Y-%m-%d" if len(pub) == 10 else "%Y-%m-%d %H:%M")
    except ValueError:
        raise ValueError("請填 YYYY-MM-DD，公布時間可另加 HH:MM") from None
    if published.date() < day or published > now.replace(tzinfo=None):
        raise ValueError("公布時間不可早於報價日或晚於現在（台北時間）")
    source, url, note = _text(row, "source", 120), _text(row, "url", 500), _text(row, "note", 500)
    if not source:
        raise ValueError("必須註明來源")
    if url:
        link = urlsplit(url)
        if link.scheme not in ("https", "http") or not link.hostname or link.username is not None:
            raise ValueError("來源網址僅接受不含帳密的 http/https 連結")
    raw = row["usd"].strip()
    if kind == "outlook":
        if raw or not note:
            raise ValueError("展望只填文字說明，價格留白")
        usd = None
    else:
        if not re.fullmatch(r"[0-9]{1,12}(\.[0-9]{1,6})?", raw) or Decimal(raw) <= 0:
            raise ValueError("美元均價必須大於零，最多 12 位整數及 6 位小數")
        usd = Decimal(raw)
    recorded = now
    if row.get("recorded_at"):
        if not restore:
            raise ValueError("含 recorded_at 的備份請用移機指令匯入")
        try:
            recorded = datetime.fromisoformat(row["recorded_at"])
        except ValueError:
            raise ValueError("備份的登錄時間格式不正確") from None
        if recorded.tzinfo is None or recorded > now or recorded < published.replace(tzinfo=TAIPEI):
            raise ValueError("備份的登錄時間不正確")
    return (series, kind, day, published, len(pub) == 10, usd, source, url, note, recorded)


def parse_csv(content, *, restore=False):
    reader = csv.DictReader(StringIO(content.lstrip("\ufeff"), newline=""), strict=True)
    rows = {}
    now = datetime.now(TAIPEI)
    try:
        fields = reader.fieldnames or []
        if (len(fields) != len(set(fields)) or not set(FIELDS[:6]).issubset(fields)
                or set(fields) - set(FIELDS)):
            raise ValueError("欄名不符，請使用範本")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("欄位數量不符")
            record = _parse(row, now, restore)
            key = record[:4]
            if key in rows and rows[key] != record:
                raise ValueError("檔案內同一規格、類型、報價日及公布時間有不同內容")
            rows[key] = record
    except (ValueError, csv.Error) as exc:
        raise ValueError(f"CSV 第 {reader.line_num} 列，{exc}") from None
    if not rows and not restore:
        raise ValueError("CSV 沒有資料列")
    return list(rows.values())


COLUMNS = "series,kind,quoted_on,published_at,date_only,usd,source,url,note,recorded_at"


def save(rows, preview=False):
    """鎖定同時進行的網頁與批次操作。有衝突時整批回滾，不覆蓋舊機資料。"""
    new = []
    with db._wcursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(728352017)")
        # 按「規格、類型、報價日、公布時間」比對，重複匯入保留原登錄時間。
        for start in range(0, len(rows), 500):
            batch = rows[start:start+500]
            execute_values(cur, f"""SELECT {COLUMNS} FROM public.memory_quote
                WHERE (series,kind,quoted_on,published_at) IN (%s)""",
                [r[:4] for r in batch], page_size=500)
            existing = {tuple(r.values())[:4]: tuple(r.values())[4:-1] for r in cur.fetchall()}
            for row in batch:
                if row[:4] not in existing:
                    new.append(row)
                elif existing[row[:4]] != row[4:-1]:
                    raise ValueError(f"{row[0]} {row[1]} {row[2]} 與已存資料衝突，整批未寫入。更正請另填較晚的公布時間")
        if new and not preview:
            execute_values(cur, f"INSERT INTO public.memory_quote ({COLUMNS}) VALUES %s", new)
    return {"total": len(rows), "new": len(new), "skipped": len(rows)-len(new), "preview": preview}


def export_csv():
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(FIELDS)
    for row in db.query(f"SELECT {COLUMNS} FROM public.memory_quote ORDER BY 1,2,3,4"):
        stamp = row["published_at"]
        row["published_at"] = stamp.strftime("%Y-%m-%d" if row["date_only"] else "%Y-%m-%d %H:%M")
        row["recorded_at"] = row["recorded_at"].astimezone(timezone.utc).isoformat()
        writer.writerow([row[key] for key in FIELDS])
    return stream.getvalue()


def scan(directory=INBOX):
    result = {"files": 0, "new": 0, "skipped": 0, "errors": []}
    if not directory.is_dir():
        result["errors"].append("找不到記憶體收件夾，請確認路徑並執行 memory_admin.py init")
        return result
    for path in sorted(directory.glob("*.csv")):
        if not path.is_file() or path.is_symlink():
            continue
        try:
            stats = save(parse_csv(path.read_text(encoding="utf-8-sig")))
            result["new"] += stats["new"]
            result["skipped"] += stats["skipped"]
            archive = directory / "done"
            archive.mkdir(exist_ok=True)
            path.rename(archive / (datetime.now().strftime("%Y%m%d_%H%M%S_%f_") + path.name))
            result["files"] += 1
        except (ValueError, OSError) as exc:
            detail = str(exc) if isinstance(exc, ValueError) else "無法讀取或歸檔，請檢查檔案權限"
            result["errors"].append(f"{path.name}　{detail}")
    return result
