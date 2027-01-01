"""免費記憶體報價自動抓取（方案 1 官方公開 API ＋ 方案 2 免登入公開網頁快照）。

設計原則：
1. 支援三種模式：api（Silicon Analysts + MemoryIndex）、web（DRAMeXchange + CFM eMMC）、all（兩者整合）。
2. 所有寫入皆經過 memory_quotes.parse_csv 與 memory_quotes.save，共用相同的格式驗證與交易鎖。
3. 具備三大資料保護：
   - 既有同鍵（規格、類型、報價日、公布時間）不覆蓋、不因來源備註字樣不同而整批報錯。
   - MemoryIndex 免費端點僅採用 basis='reported' 且真實 as_of 推進的紀錄，過濾休市模擬雜訊。
   - CFM 深圳通路口徑與既有非 CFM 口徑價差逾 25% 時預設隔離略過，避免單一序列混算漲跌幅。
"""
import calendar
import csv
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from io import StringIO
import json
import re
import urllib.request

from .. import db
from . import memory_quotes as quotes

MODES = ("all", "api", "web", "off")
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

SA_DDR4_URL = "https://siliconanalysts.com/api/v1/market-data/dram-ddr4-price"
SA_HBM_URL = "https://siliconanalysts.com/api/v1/market-data/hbm-pricing"
MI_PRICES_URL = "https://memoryindex.io/api/public/v1/prices"
DX_HOME_URL = "https://www.dramexchange.com/"
CFM_EMMC_URL = "https://www.chinaflashmarket.com/price/emmc"

DX_SPEC_MAP = {
    "ddr5 16gb (2gx8) 4800/5600": "ddr5_16",
    "ddr4 16gb (2gx8) 3200": "ddr4_16",
    "ddr4 8gb (1gx8) 3200": "ddr4_8",
    "slc 2gb 256mbx8": "slc_2",
    "slc 1gb 128mbx8": "slc_1",
    "mlc 64gb 8gbx8": "mlc_64",
    "mlc 32gb 4gbx8": "mlc_32",
    "512gb tlc": "tlc_512",
    "256gb tlc": "tlc_256",
}
CFM_SPEC_MAP = {
    "emmc 32gb 5.1": "emmc_32",
    "emmc 64gb 5.1": "emmc_64",
}
MI_SPEC_MAP = {
    "ddr5-16g": "ddr5_16",
    "ddr4-16g": "ddr4_16",
    "ddr4-8g": "ddr4_8",
}


class _TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self._table = None
        self._row = None
        self._cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._table = []
        elif tag == "tr" and self._table is not None:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None:
            text = re.sub(r"\s+", " ", "".join(self._cell)).strip()
            self._row.append(text)
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if any(self._row):
                self._table.append(self._row)
            self._row = None
        elif tag == "table" and self._table is not None:
            if self._table:
                self.tables.append(self._table)
            self._table = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def default_fetcher(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(600_000).decode("utf-8", errors="replace")


def _clean_note(text, limit=240):
    cleaned = re.sub(r"[\x00-\x1f]+", " ", (text or "")).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if cleaned.startswith(("=", "+", "-", "@")):
        cleaned = "備註 " + cleaned
    return cleaned[:limit]


def _clean_price(raw):
    text = (str(raw) if raw is not None else "").strip().lstrip("$").replace(",", "")
    try:
        val = Decimal(text)
    except InvalidOperation:
        return None
    if val <= 0:
        return None
    formatted = f"{val.quantize(Decimal('0.000001')):f}".rstrip("0").rstrip(".")
    return formatted if re.fullmatch(r"[0-9]{1,12}(\.[0-9]{1,6})?", formatted) else None


def _parse_english_date(raw):
    text = (raw or "").strip()
    for fmt in ("%b %d, %Y", "%B %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _clamp_published_str(pub_dt, quoted_day, now_naive, with_time=True):
    if pub_dt > now_naive:
        pub_dt = now_naive
    if pub_dt.date() < quoted_day:
        quoted_day = pub_dt.date()
    return quoted_day.strftime("%Y-%m-%d"), pub_dt.strftime("%Y-%m-%d %H:%M" if with_time else "%Y-%m-%d")


def fetch_silicon_analysts(fetcher=default_fetcher, now=None):
    """方案 1A：Silicon Analysts 免費公開 API（DDR4 8Gb 月度現貨/合約歷史 ＋ HBM3E/HBM4 長約議價展望）。"""
    now_naive = (now or datetime.now(quotes.TAIPEI)).astimezone(quotes.TAIPEI).replace(tzinfo=None)
    today = now_naive.date()
    items = []

    ddr4_payload = json.loads(fetcher(SA_DDR4_URL))
    for pt in ddr4_payload.get("data", {}).get("dataPoints", []):
        if pt.get("data_type") != "Confirmed" or pt.get("is_projection"):
            continue
        skey = pt.get("series_key")
        if skey not in ("ddr4-8gb", "ddr4-8gb-spot"):
            continue
        price = _clean_price(pt.get("value_mid"))
        pub_day = _parse_english_date(pt.get("source_date"))
        if not price or not pub_day or pub_day > today:
            continue
        note_raw = pt.get("source_note") or ""
        as_of_match = re.search(r"as of ([A-Z][a-z]{2,8} \d{1,2}, \d{4})", note_raw)
        quoted_day = _parse_english_date(as_of_match.group(1)) if as_of_match else None
        if not quoted_day:
            sort_key = int(pt.get("period_sort_key") or 0)
            year, month = divmod(sort_key, 100)
            if 2000 <= year <= 2100 and 1 <= month <= 12:
                last_day = calendar.monthrange(year, month)[1]
                quoted_day = min(date(year, month, last_day), pub_day)
            else:
                quoted_day = pub_day
        if quoted_day > pub_day:
            quoted_day = pub_day
        kind = "contract" if skey == "ddr4-8gb" else "spot"
        period = (pt.get("period_label") or "").strip()
        label = "月度固定交易合約均價" if kind == "contract" else "月底現貨參考均價"
        url = (pt.get("source_url") or "").strip()
        if not url.startswith(("http://", "https://")):
            url = "https://siliconanalysts.com/market-data/dram-ddr4-price"
        items.append({
            "series": "ddr4_8",
            "kind": kind,
            "quoted_on": quoted_day.strftime("%Y-%m-%d"),
            "published_at": pub_day.strftime("%Y-%m-%d"),
            "usd": price,
            "source": "Silicon Analysts（DRAMeXchange 公開彙整）",
            "url": url[:500],
            "note": _clean_note(f"DDR4 8Gb {label}（{period}）" if period else f"DDR4 8Gb {label}"),
            "provider": "silicon_analysts",
        })

    hbm_payload = json.loads(fetcher(SA_HBM_URL))
    outlooks = {}
    for pt in hbm_payload.get("data", {}).get("dataPoints", []):
        skey = (pt.get("series_key") or "").lower()
        if skey.startswith("hbm3e"):
            series = "hbm3e"
        elif skey.startswith("hbm4"):
            series = "hbm4"
        else:
            continue
        pub_day = _parse_english_date(pt.get("source_date"))
        val = pt.get("value_mid")
        if not pub_day or pub_day > today or val is None:
            continue
        period = (pt.get("period_label") or "").strip()
        src_name = (pt.get("source_name") or "Silicon Analysts").strip()
        url = (pt.get("source_url") or "").strip()
        if not url.startswith(("http://", "https://")):
            url = "https://siliconanalysts.com/data/hbm-pricing"
        piece = f"{period}：約 ${val}/GB（{src_name}）" if period else f"長約估算約 ${val}/GB（{src_name}）"
        key = (series, pub_day.strftime("%Y-%m-%d"))
        if key not in outlooks:
            outlooks[key] = {
                "series": series,
                "kind": "outlook",
                "quoted_on": key[1],
                "published_at": key[1],
                "usd": "",
                "source": "Silicon Analysts（HBM 長約追蹤）",
                "url": url[:500],
                "notes": [piece],
                "provider": "silicon_analysts",
            }
        elif piece not in outlooks[key]["notes"]:
            outlooks[key]["notes"].append(piece)

    for entry in outlooks.values():
        notes = entry.pop("notes")
        prefix = "HBM3E 長約議價展望｜" if entry["series"] == "hbm3e" else "HBM4 長約議價展望｜"
        entry["note"] = _clean_note(prefix + "；".join(notes))
        items.append(entry)

    return items


def fetch_memory_index(fetcher=default_fetcher, now=None):
    """方案 1B：MemoryIndex.io 免金鑰 Free Slice API（DDR5/DDR4 主力現貨，自動過濾非 reported 與模糊日期）。"""
    now_naive = (now or datetime.now(quotes.TAIPEI)).astimezone(quotes.TAIPEI).replace(tzinfo=None)
    today_str = now_naive.strftime("%Y-%m-%d")
    payload = json.loads(fetcher(MI_PRICES_URL))
    items = []
    for row in payload.get("memory", []):
        series = MI_SPEC_MAP.get(row.get("id"))
        as_of = (row.get("as_of") or "").strip()
        if not series or row.get("basis") != "reported" or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", as_of):
            continue
        if as_of > today_str:
            continue
        price = _clean_price(row.get("spot_usd"))
        if not price:
            continue
        items.append({
            "series": series,
            "kind": "spot",
            "quoted_on": as_of,
            "published_at": as_of,
            "usd": price,
            "source": "MemoryIndex Free API（引述 TrendForce）",
            "url": "https://memoryindex.io/memory-prices",
            "note": _clean_note("免費 API 現貨均價（延遲一盤次）"),
            "provider": "memory_index",
            "fallback_spot": True,
        })
    return items


def fetch_dramexchange(fetcher=default_fetcher, now=None):
    """方案 2A：DRAMeXchange 首頁免登入公開現貨表（涵蓋 DDR5、DDR4、SLC、MLC、TLC Wafer 共 9 項規格）。"""
    now_naive = (now or datetime.now(quotes.TAIPEI)).astimezone(quotes.TAIPEI).replace(tzinfo=None)
    html = fetcher(DX_HOME_URL)
    parser = _TableParser()
    parser.feed(html)

    stamp_re = re.compile(
        r"Last Update:\s*([A-Za-z]{3})\.?\s*(\d{1,2})\s+(\d{4})\s+(\d{1,2}:\d{2})\s*\(GMT\+8\)",
        re.I,
    )
    current_dt = None
    items = []

    for table in parser.tables:
        flat_first = " ".join(table[0])
        match = stamp_re.search(flat_first)
        if match and len(table) == 1:
            mon, day, year, hm = match.groups()
            try:
                current_dt = datetime.strptime(f"{mon} {int(day):02d} {year} {hm}", "%b %d %Y %H:%M")
            except ValueError:
                current_dt = None
            continue

        if not current_dt or not table or "Item" not in table[0]:
            continue
        headers = [h.lower() for h in table[0]]
        try:
            avg_idx = headers.index("session average")
        except ValueError:
            continue
        high_idx = headers.index("session high") if "session high" in headers else None
        low_idx = headers.index("session low") if "session low" in headers else None
        chg_idx = next((i for i, h in enumerate(headers) if "change" in h), None)

        quoted_str, pub_str = _clamp_published_str(current_dt, current_dt.date(), now_naive, with_time=True)
        for row in table[1:]:
            if len(row) <= avg_idx:
                continue
            norm_name = re.sub(r"\s+", " ", row[0]).strip().lower()
            series = DX_SPEC_MAP.get(norm_name)
            if not series:
                continue
            price = _clean_price(row[avg_idx])
            if not price:
                continue
            parts = []
            if low_idx is not None and high_idx is not None and len(row) > max(low_idx, high_idx):
                parts.append(f"區間 {row[low_idx]}~{row[high_idx]}")
            if chg_idx is not None and len(row) > chg_idx and row[chg_idx]:
                parts.append(f"單次 {row[chg_idx].replace(' ', '')}")
            detail = f"（{'，'.join(parts)}）" if parts else ""
            items.append({
                "series": series,
                "kind": "spot",
                "quoted_on": quoted_str,
                "published_at": pub_str,
                "usd": price,
                "source": "DRAMeXchange 公開現貨表",
                "url": DX_HOME_URL,
                "note": _clean_note(f"盤均價{detail}"),
                "provider": "dramexchange",
            })
    return items


def fetch_cfm_emmc(fetcher=default_fetcher, now=None):
    """方案 2B：CFM 閃存市場免登入公開 eMMC 報價表（eMMC 32GB / 64GB）。"""
    now_naive = (now or datetime.now(quotes.TAIPEI)).astimezone(quotes.TAIPEI).replace(tzinfo=None)
    html = fetcher(CFM_EMMC_URL)
    stamp_match = re.search(r"icon-reload[^>]*>\s*</span>\s*(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2})", html, re.I)
    if not stamp_match:
        stamp_match = re.search(r"(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2})", html)
    if not stamp_match:
        raise ValueError("CFM eMMC 頁面找不到更新時間")
    pub_dt = datetime.strptime(f"{stamp_match.group(1)} {stamp_match.group(2)}", "%Y-%m-%d %H:%M")
    quoted_str, pub_str = _clamp_published_str(pub_dt, pub_dt.date(), now_naive, with_time=True)

    parser = _TableParser()
    parser.feed(html)
    items = []
    for table in parser.tables:
        if not table or "产品" not in table[0][0]:
            continue
        for row in table[1:]:
            if len(row) < 4:
                continue
            norm_name = re.sub(r"\s+", " ", row[0]).strip().lower()
            series = CFM_SPEC_MAP.get(norm_name)
            if not series:
                continue
            price = _clean_price(row[1])
            if not price:
                continue
            chg = row[3].strip()
            rng = f"區間 {row[6].lstrip('$')}~{row[5].lstrip('$')}，" if len(row) >= 7 and row[5] and row[6] else ""
            items.append({
                "series": series,
                "kind": "spot",
                "quoted_on": quoted_str,
                "published_at": pub_str,
                "usd": price,
                "source": "CFM 閃存市場公開現貨表",
                "url": CFM_EMMC_URL,
                "note": _clean_note(f"eMMC 5.1 週報價（{rng}單週 {chg}）"),
                "provider": "cfm",
                "basis_group": "cfm",
            })
    return items


def collect_quotes(mode="all", fetcher=default_fetcher, now=None):
    """依模式抓取外部來源，單一來源失敗時保留錯誤訊息並繼續其他來源。"""
    mode = (mode or "all").strip().lower()
    if mode not in MODES:
        raise ValueError(f"不支援的抓取模式 {mode}，請用 all、api、web 或 off")
    if mode == "off":
        return {"mode": mode, "items": [], "sources": {}, "errors": []}

    plan = []
    if mode in ("all", "web"):
        plan.extend([("dramexchange", fetch_dramexchange), ("cfm", fetch_cfm_emmc)])
    if mode in ("all", "api"):
        plan.extend([("silicon_analysts", fetch_silicon_analysts), ("memory_index", fetch_memory_index)])

    items, sources, errors = [], {}, []
    for name, fn in plan:
        try:
            batch = fn(fetcher=fetcher, now=now)
            sources[name] = len(batch)
            items.extend(batch)
        except Exception as exc:
            sources[name] = 0
            errors.append(f"{name}: {exc}")
    return {"mode": mode, "items": items, "sources": sources, "errors": errors}


def _existing_state():
    """讀取資料庫現有鍵值與各規格最新報價，供去重、防雜訊與跨口徑隔離判斷。"""
    rows = db.query("""
        SELECT series, kind, quoted_on,
               to_char(published_at, CASE WHEN date_only THEN 'YYYY-MM-DD' ELSE 'YYYY-MM-DD HH24:MI' END) AS pub,
               usd, source
        FROM public.memory_quote
        ORDER BY series, kind, quoted_on, published_at
    """)
    keys = set()
    latest = {}
    dates_by_sk = {}
    for r in rows:
        day_str = r["quoted_on"].strftime("%Y-%m-%d")
        sk = (r["series"], r["kind"])
        keys.add((r["series"], r["kind"], day_str, r["pub"]))
        dates_by_sk.setdefault(sk, set()).add(day_str)
        latest[sk] = (day_str, r["usd"], r["source"] or "")
    return keys, latest, dates_by_sk


def filter_candidates(items, existing_keys=None, latest_by_sk=None, dates_by_sk=None, allow_source_switch=False):
    """過濾重複鍵、MemoryIndex 延遲雜訊與 CFM 跨口徑跳空，回傳 (待寫入列, 略過數, 提示清單)。"""
    existing_keys = existing_keys or set()
    latest_by_sk = dict(latest_by_sk or {})
    dates_by_sk = {k: set(v) for k, v in (dates_by_sk or {}).items()}

    # 記錄本次批次中非 fallback 的最新 spot 日期（讓 DRAMeXchange 優先於 MemoryIndex 延遲切片）
    primary_spot_max = {}
    for it in items:
        if it["kind"] == "spot" and not it.get("fallback_spot"):
            cur = primary_spot_max.get(it["series"], "")
            if it["quoted_on"] > cur:
                primary_spot_max[it["series"]] = it["quoted_on"]

    accepted = []
    seen_keys = set()
    skipped = 0
    notices = []

    for it in items:
        sk = (it["series"], it["kind"])
        key = (it["series"], it["kind"], it["quoted_on"], it["published_at"])

        if key in existing_keys or key in seen_keys:
            skipped += 1
            continue

        # 保護 1：MemoryIndex 免費切片僅在資料庫與本次主來源皆無 >= as_of 的現貨紀錄時才採用
        if it.get("fallback_spot"):
            known_dates = dates_by_sk.get(sk, set())
            max_known = max(known_dates) if known_dates else ""
            max_primary = primary_spot_max.get(it["series"], "")
            if (max_known and max_known >= it["quoted_on"]) or (max_primary and max_primary >= it["quoted_on"]):
                skipped += 1
                continue

        # 保護 2：Silicon Analysts 月度歷史現貨點若該日已有精確時間現貨紀錄則略過
        if it.get("provider") == "silicon_analysts" and it["kind"] == "spot":
            if it["quoted_on"] in dates_by_sk.get(sk, set()):
                skipped += 1
                continue

        # 保護 3：CFM 深圳通路口徑與既有非 CFM 紀錄價差逾 25% 時預設隔離，避免假性暴漲暴跌
        if it.get("basis_group") == "cfm" and not allow_source_switch and sk in latest_by_sk:
            prev_day, prev_usd, prev_src = latest_by_sk[sk]
            if prev_usd and "CFM" not in prev_src.upper():
                new_usd = Decimal(it["usd"])
                ratio = abs(new_usd - prev_usd) / prev_usd
                if ratio > Decimal("0.25"):
                    skipped += 1
                    notices.append(
                        f"{it['series']} 已有非 CFM 口徑紀錄（{prev_day} {prev_usd.normalize()} USD），"
                        f"已自動隔離 CFM 不同口徑報價（{new_usd} USD）以免混算漲跌幅"
                    )
                    continue

        seen_keys.add(key)
        dates_by_sk.setdefault(sk, set()).add(it["quoted_on"])
        accepted.append(it)

    return accepted, skipped, notices


def to_standard_csv(items):
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    fields = quotes.FIELDS[:-1]
    writer.writerow(fields)
    for it in items:
        writer.writerow([it.get(k, "") for k in fields])
    return stream.getvalue()


def sync_online(mode="all", *, preview=False, allow_source_switch=False, fetcher=default_fetcher, now=None):
    """抓取線上免費報價並透過標準驗證管道入庫（或預覽）。"""
    collected = collect_quotes(mode=mode, fetcher=fetcher, now=now)
    raw_items = collected["items"]
    if not raw_items:
        return {
            "mode": collected["mode"],
            "fetched": 0,
            "new": 0,
            "skipped": 0,
            "preview": preview,
            "sources": collected["sources"],
            "notices": [],
            "errors": collected["errors"],
        }

    existing_keys, latest_by_sk, dates_by_sk = _existing_state()
    accepted, pre_skipped, notices = filter_candidates(
        raw_items,
        existing_keys=existing_keys,
        latest_by_sk=latest_by_sk,
        dates_by_sk=dates_by_sk,
        allow_source_switch=allow_source_switch,
    )

    saved_new = 0
    saved_skipped = 0
    if accepted:
        csv_text = to_standard_csv(accepted)
        parsed = quotes.parse_csv(csv_text)
        stats = quotes.save(parsed, preview=preview)
        saved_new = stats["new"]
        saved_skipped = stats["skipped"]

    return {
        "mode": collected["mode"],
        "fetched": len(raw_items),
        "new": saved_new,
        "skipped": pre_skipped + saved_skipped,
        "preview": preview,
        "sources": collected["sources"],
        "notices": notices,
        "errors": collected["errors"],
    }
