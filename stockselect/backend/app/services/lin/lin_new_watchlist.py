"""Independent new-stock watchlist (獨立新股觀察名單) from the 15-round unseen-stock study.

Point-in-time scan on `as_of`:
- Universe: all common stocks (tech + non-tech) trading on `as_of`, >= 55 trading days in the last 60 sessions,
  and 20-day average turnover >= 20M NTD, with finite 1d/20d returns and 60d volatility.
- Unseen (未見股): never named in broadcast titles up to `as_of` and never shown in disclosed buy/add slips up to `as_of`.
- Does not alter E1, E2, or Q rankings, forward logs, or LINE notifications.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import re

import numpy as np
import pandas as pd

import research_lin_neck_data as nd
from ...paths import BACKEND_DIR
from ...repositories import lin as repository
from . import lin_streams

ROOT = BACKEND_DIR
TITLES_R38 = ROOT / "research" / "lin_round38" / "titles.csv"
TITLES_R74 = ROOT / "research" / "lin_round74" / "titles_more.csv"
SLIPS_R49 = ROOT / "research" / "lin_round49" / "slips.csv"

FLOOR = 20_000_000.0
SEEN_BARS = 55
DEFAULT_LIMIT = 20

# 與第 38、74 輪及 lin_streams 一致的標題別名對照
TITLE_ALIASES = {
    "世界先進": "5347", "騰輝": "6672", "定穎": "3715", "昇陽半": "8028", "中華資": "7765",
    "麗台": "2465", "台績電": "2330", "大銀微": "4576", "聯均": "3450", "精誠科": "6191",
    "達興材": "5234", "京元電": "2449", "立積電": "6770", "華星光光": "4979", "十詮": "4967",
    "竹陞科": "6739", "富士達": "6805", "巨友科": "8227", "智源": "3035", "一銓": "2486",
    "再度命中群創": "3481", "世芯": "3661", "萊德光電": "7717",
}
EPISODE_ALIASES = {
    ("zFIHwoGrQM8", "東捷"): "6697",
    ("k2d8q2Evv4A", "東捷"): "6697",
}
NOISE_TAGS = {"AI", "再度命中"}

METHODS = (
    dict(
        id="leader",
        name="強於市場與同業",
        keys=("amt20", "r20", "r5", "peer5"),
        features=["20日均額", "20日月強度", "5日週強度", "5日同業超額"],
        backtest="15 輪研究獨立前 10 名涵蓋 9/32 檔首買股（28.1%）、前 20 名涵蓋 15/32 檔（46.9%），前 10 名每日平均換入 3.7 檔",
    ),
    dict(
        id="pressure",
        name="接近前高且收盤強",
        keys=("amt20", "high60", "close_pos", "vol_ratio"),
        features=["20日均額", "接近60日前高", "當日收盤位置", "當日量比"],
        backtest="15 輪研究獨立前 5 名涵蓋 5/32 檔首買股（15.6%）、前 10 名涵蓋 6/32 檔（18.8%），觀察臨近 60 日高點且收在當日高檔的未見股",
    ),
)

RULES = [
    "候選母體：全市場普通股（含電子與非電子），當日有成交、近 60 個交易日至少交易 55 日、20 日均成交額至少 2,000 萬元",
    "未見股定義：截至訊號日當晚，未曾出現在強哥直播標題，也未曾出現在已公開的買進／加碼扣訊單（僅用訊號日當晚以前已知紀錄）",
    "排序方式：依四項特徵在當晚未見股池內的百分位（0–100，缺值置中為 50）等權平均排序，同分依 20 日均額與股票代號排序",
    "研究定位：15 輪新股研究顯示沒有做法能同時提高新股與全體涵蓋率，因此保留原雙策略與研究基準排名，本名單僅供獨立觀察，不代表買進建議",
]


def watch_paths(folder: Path) -> list[Path]:
    """Paths whose modifications invalidate the cached watchlist."""
    return [
        folder / "bars.csv",
        folder / "sector.csv",
        TITLES_R38,
        TITLES_R74,
        SLIPS_R49,
        repository.PREDICTIONS,
        ROOT / "research" / "lin_streams.json",
        repository.STREAMS,
        nd.STOCK_XLSX,
    ]


def _stamp(paths: list[Path]) -> tuple:
    return tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in paths if p.exists())


def _read_xlsx_names_stdlib(xlsx_path: Path) -> dict[str, str]:
    """Fallback stdlib reader for `台股股票代碼NEW.xlsx` when `.venv` lacks `openpyxl`."""
    import xml.etree.ElementTree as ET
    import zipfile

    if not xlsx_path.exists():
        return {}
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(xlsx_path) as zf:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sroot = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sroot.findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.findall(".//m:t", ns)))
        sheet_name = next((n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")), None)
        if not sheet_name:
            return {}
        wroot = ET.fromstring(zf.read(sheet_name))
        rows_out: list[dict[str, str]] = []
        for row in wroot.findall(".//m:sheetData/m:row", ns):
            cells: dict[str, str] = {}
            for c in row.findall("m:c", ns):
                ref = re.sub(r"\d+", "", c.attrib.get("r", ""))
                ctype = c.attrib.get("t", "")
                if ctype == "inlineStr":
                    val = "".join(t.text or "" for t in c.findall(".//m:t", ns))
                else:
                    v_el = c.find("m:v", ns)
                    raw_v = v_el.text if v_el is not None and v_el.text is not None else ""
                    val = shared[int(raw_v)] if ctype == "s" and raw_v.isdigit() and int(raw_v) < len(shared) else raw_v
                cells[ref] = val.strip()
            if cells:
                rows_out.append(cells)
        if not rows_out:
            return {}
        header = rows_out[0]
        code_col = next((col for col, label in header.items() if label == "股票代碼"), None)
        name_col = next((col for col, label in header.items() if label == "中文名稱"), None)
        if not code_col or not name_col:
            return {}
        return {
            r[code_col]: r.get(name_col, "")
            for r in rows_out[1:]
            if r.get(code_col)
        }


@lru_cache(maxsize=2)
def _cached_names(xlsx_stamp: tuple) -> dict[str, str]:
    try:
        return nd.stock_names()
    except ImportError:
        return _read_xlsx_names_stdlib(nd.STOCK_XLSX)


def _build_name_lookup(names: dict[str, str]) -> dict[str, str]:
    lookup = {}
    for sid, label in names.items():
        sid = str(sid).strip()
        if not sid:
            continue
        lookup[sid] = sid
        clean_label = str(label or "").strip()
        if clean_label:
            lookup[clean_label] = sid
            stem = re.sub(r"[-*].*$", "", clean_label).strip()
            if stem:
                lookup[stem] = sid
    return lookup


def _resolve_tag(video: str, tag: str, lookup: dict[str, str]) -> str | None:
    if tag in NOISE_TAGS:
        return None
    stripped = re.sub(r"-?(KY|ky)$", "", tag).rstrip("*")
    return (
        EPISODE_ALIASES.get((video, tag))
        or TITLE_ALIASES.get(tag)
        or lookup.get(tag)
        or lookup.get(stripped)
    )


@lru_cache(maxsize=4)
def _cached_history(history_stamp: tuple, xlsx_stamp: tuple) -> tuple[list[tuple[pd.Timestamp, tuple[str, ...]]], list[tuple[pd.Timestamp, str]]]:
    """Return ([(show_day, (stock_ids...)), ...], [(shown_day, stock_id), ...])."""
    names = _cached_names(xlsx_stamp)
    lookup = _build_name_lookup(names)
    shows_by_video: dict[str, tuple[pd.Timestamp, tuple[str, ...]]] = {}

    for csv_path in (TITLES_R38, TITLES_R74):
        if not csv_path.exists():
            continue
        df = pd.read_csv(csv_path, dtype=str, encoding="utf-8-sig")
        for row in df.itertuples(index=False):
            m = re.search(r"(20\d\d)/(\d{1,2})/(\d{1,2})", str(row.title))
            if not m:
                continue
            day = pd.Timestamp(*map(int, m.groups()))
            tags = [t for t in re.findall(r"[#＃]\s*([^\s#＃]+)", str(row.title)) if t not in NOISE_TAGS]
            codes = tuple(dict.fromkeys(c for t in tags if (c := _resolve_tag(str(row.video), t, lookup))))
            shows_by_video[str(row.video)] = (day, codes)

    try:
        for ep in lin_streams.archive():
            if ep.video in shows_by_video:
                continue
            day = pd.Timestamp(ep.day)
            codes = tuple(dict.fromkeys(c for t in ep.tags if (c := _resolve_tag(ep.video, t, lookup))))
            shows_by_video[ep.video] = (day, codes)
    except Exception:
        pass

    shows = sorted(shows_by_video.values(), key=lambda x: x[0])

    slips: list[tuple[pd.Timestamp, str]] = []
    if SLIPS_R49.exists():
        sdf = pd.read_csv(SLIPS_R49, dtype={"stock": str}, parse_dates=["day", "shown"], encoding="utf-8-sig")
        sdf = sdf[sdf["act"].isin(["buy", "add"]) & sdf["shown"].notna() & sdf["stock"].notna()]
        slips = [(pd.Timestamp(r.shown), str(r.stock).strip()) for r in sdf.itertuples(index=False)]

    slips.extend((pd.Timestamp(day), stock) for day, stock in repository.disclosures())
    return shows, slips


def seen_stocks(day: pd.Timestamp, extra_names: dict[str, str] | None = None) -> tuple[set[str], set[str]]:
    """Return (titled_stocks_up_to_day, slip_stocks_shown_up_to_day) using only information available on `day`."""
    h_stamp = _stamp([TITLES_R38, TITLES_R74, SLIPS_R49, repository.PREDICTIONS,
                      ROOT / "research" / "lin_streams.json", repository.STREAMS])
    x_stamp = _stamp([nd.STOCK_XLSX])
    shows, slips = _cached_history(h_stamp, x_stamp)
    titled = {sid for s_day, codes in shows if s_day <= day for sid in codes}
    disclosed = {sid for shown_day, sid in slips if shown_day <= day}
    return titled, disclosed


@lru_cache(maxsize=2)
def _load_full_market(bars_path: str, sector_path: str, market_stamp: tuple, xlsx_stamp: tuple) -> dict:
    """Load full-market daily arrays (all common stocks) from `.local/lin_forward/bars.csv` + `sector.csv`."""
    raw = pd.read_csv(
        bars_path,
        dtype={"stock_id": str},
        parse_dates=["trade_date"],
        usecols=["trade_date", "stock_id", "adj_high", "adj_low", "adj_close", "amount", "volume"],
    )
    raw["stock_id"] = raw["stock_id"].str.strip()
    days = pd.DatetimeIndex(sorted(raw["trade_date"].unique()))
    ids = pd.Index(sorted(s for s in raw["stock_id"].unique() if s != "0050"))
    raw = raw[raw["stock_id"].isin(ids)]

    i = days.get_indexer(raw["trade_date"])
    j = ids.get_indexer(raw["stock_id"])
    shape = (len(days), len(ids))
    arrays = {}
    for key, col in (("h", "adj_high"), ("l", "adj_low"), ("c", "adj_close"), ("amt", "amount"), ("vol", "volume")):
        arr = np.full(shape, np.nan, dtype=np.float64)
        arr[i, j] = raw[col].to_numpy(dtype=np.float64)
        arrays[key] = arr

    sectors_map: dict[str, str] = {}
    sp = Path(sector_path)
    if sp.exists():
        sec_df = pd.read_csv(sp, dtype=str).fillna("")
        sectors_map = dict(zip(sec_df["stock_id"].str.strip(), sec_df["industry"].str.strip()))
    names_map = _cached_names(xlsx_stamp)

    return dict(
        days=days,
        ids=ids.to_numpy(dtype=str),
        sectors=np.array([sectors_map.get(s, "") for s in ids], dtype=str),
        names=np.array([names_map.get(s, s) for s in ids], dtype=str),
        **arrays,
    )


def _panel_from_fallback(b: pd.DataFrame, s: dict) -> dict:
    """Fallback panel when `bars.csv` is absent or mocked in unit tests; `b` is already truncated to `<= day`."""
    ids = b.c.columns.astype(str).to_numpy()
    keep = ids != "0050"
    ids = ids[keep]
    sectors = np.asarray(s.get("sector", np.repeat("", len(b.c.columns))), dtype=str)[keep]
    names = np.asarray(s.get("name", b.c.columns.astype(str)), dtype=str)[keep]
    return dict(
        days=b.c.index,
        ids=ids,
        sectors=sectors,
        names=names,
        h=b.h.to_numpy(dtype=np.float64)[:, keep],
        l=b.l.to_numpy(dtype=np.float64)[:, keep],
        c=b.c.to_numpy(dtype=np.float64)[:, keep],
        amt=b.amt.to_numpy(dtype=np.float64)[:, keep],
        vol=b.vol.to_numpy(dtype=np.float64)[:, keep],
    )


def _ffill_2d(arr: np.ndarray) -> np.ndarray:
    """Row-wise forward fill along axis 0 (time) without mutating `arr`."""
    rows, cols = arr.shape
    idx = np.where(np.isfinite(arr), np.arange(rows)[:, None], -1)
    np.maximum.accumulate(idx, axis=0, out=idx)
    return np.where(idx >= 0, arr[np.maximum(idx, 0), np.arange(cols)], np.nan)


def _places_1d(values: np.ndarray, pool: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return (places in [-1, 1], percentiles in [0, 100]) inside `pool`; missing values sit at 0 / 50."""
    valid = pool & np.isfinite(values)
    n = int(valid.sum())
    if n <= 1:
        places = np.zeros(len(values), dtype=np.float64)
        return places, 50.0 + 50.0 * places
    ranks = pd.Series(np.where(valid, values, np.nan)).rank(method="average")
    places = ((ranks - 1.0) / (n - 1.0) * 2.0 - 1.0).fillna(0.0).to_numpy(dtype=np.float64)
    return places, 50.0 + 50.0 * places


def scan_new_stocks(
    day: pd.Timestamp,
    folder: Path,
    fallback_b: pd.DataFrame | None = None,
    fallback_s: dict | None = None,
    limit: int = DEFAULT_LIMIT,
    *, history_at_close=None, eligible: set[str] | None = None,
) -> dict:
    """Compute the independent unseen-stock watchlist as of `day` with strict truncation `<= day`."""
    day = pd.Timestamp(day)
    bars_file = Path(folder) / "bars.csv"
    sector_file = Path(folder) / "sector.csv"
    panel = None
    if bars_file.exists() and (fallback_b is None or fallback_b.c.shape[1] >= 50):
        m_stamp = _stamp([bars_file, sector_file])
        x_stamp = _stamp([nd.STOCK_XLSX])
        candidate = _load_full_market(str(bars_file), str(sector_file), m_stamp, x_stamp)
        if day in candidate["days"]:
            panel = candidate
    if panel is None:
        if fallback_b is None:
            raise FileNotFoundError("找不到行情快取 bars.csv")
        panel = _panel_from_fallback(fallback_b, fallback_s or {})

    t = int(panel["days"].get_loc(day))
    ids = panel["ids"]
    names = panel["names"]
    sectors = panel["sectors"]

    # Strictly slice up to t + 1 before any feature calculation to prevent historical lookahead.
    c_sub = panel["c"][: t + 1]
    h_sub = panel["h"][: t + 1]
    l_sub = panel["l"][: t + 1]
    amt_sub = panel["amt"][: t + 1]
    vol_sub = panel["vol"][: t + 1]

    titled, disclosed = history_at_close[2:4] if history_at_close else seen_stocks(day)
    cold = np.array([(sid not in titled) and (sid not in disclosed) for sid in ids], dtype=bool)

    if t < 60 or len(ids) == 0:
        return dict(
            as_of=day.date().isoformat(),
            ready_count=0,
            unseen_count=0,
            default_method=METHODS[0]["id"],
            limit=limit,
            methods=[dict({k: v for k, v in m.items() if k != "keys"}, rows=[]) for m in METHODS],
            rules=RULES,
        )

    last = _ffill_2d(c_sub)
    c_t = c_sub[t]
    last_t = last[t]
    bars60 = np.isfinite(c_sub[t - 59 : t + 1]).sum(axis=0)
    amt20 = np.nan_to_num(amt_sub[t - 19 : t + 1], nan=0.0).mean(axis=0)

    with np.errstate(divide="ignore", invalid="ignore"):
        rets60 = last[t - 59 : t + 1] / last[t - 60 : t] - 1.0
        r1 = rets60[-1]
        vol60 = np.where(np.isfinite(rets60).all(axis=0), np.std(rets60, axis=0, ddof=1), np.nan)
        r20 = last_t / last[t - 20] - 1.0
        r5 = last_t / last[t - 5] - 1.0

        prev_h = h_sub[t - 60 : t]
        valid_h = np.isfinite(prev_h).sum(axis=0) >= 54
        safe_prev_h = np.where(np.isfinite(prev_h), prev_h, -np.inf)
        max_h60 = np.where(valid_h, safe_prev_h.max(axis=0), np.nan)
        high60 = np.where(max_h60 > 0, last_t / max_h60, np.nan)

        span = h_sub[t] - l_sub[t]
        close_pos = np.where(np.isfinite(span) & (span > 0), (last_t - l_sub[t]) / span, np.nan)

        prev_v = vol_sub[t - 20 : t]
        count_v = np.isfinite(prev_v).sum(axis=0)
        sum_v = np.nan_to_num(prev_v, nan=0.0).sum(axis=0)
        mean_v = np.where(count_v >= 15, sum_v / np.maximum(1, count_v), np.nan)
        vol_ratio = np.where(mean_v > 0, vol_sub[t] / mean_v, np.nan)

    ready = (
        np.isfinite(c_t)
        & (bars60 >= SEEN_BARS)
        & (amt20 >= FLOOR)
        & np.isfinite(r1)
        & np.isfinite(r20)
        & np.isfinite(vol60)
        & np.isfinite(amt20)
    )
    pool = ready & cold
    if eligible is not None:
        eligible.update(ids[pool].tolist())

    # Peer 5-day average return across other `ready` stocks in the same industry (require >= 3 comparable peers).
    peer_mean = np.full(len(ids), np.nan, dtype=np.float64)
    for ind in np.unique(sectors[sectors != ""]):
        idx_ind = np.flatnonzero(sectors == ind)
        good = ready[idx_ind] & np.isfinite(r5[idx_ind])
        part = np.where(good, r5[idx_ind], 0.0)
        others = int(good.sum()) - good.astype(int)
        peer_mean[idx_ind] = np.where(others >= 3, (part.sum() - part) / np.maximum(1, others), np.nan)
    peer5 = r5 - peer_mean

    raw_features = dict(
        amt20=amt20,
        r20=r20,
        r5=r5,
        peer5=peer5,
        high60=high60,
        close_pos=close_pos,
        vol_ratio=vol_ratio,
    )
    places_map, pct_map = {}, {}
    for key, arr in raw_features.items():
        pl, pc = _places_1d(arr, pool)
        places_map[key] = pl
        pct_map[key] = pc

    unseen_ix = np.flatnonzero(pool)
    method_payloads = []
    for spec in METHODS:
        if len(unseen_ix) == 0:
            method_payloads.append(dict({k: v for k, v in spec.items() if k != "keys"}, rows=[]))
            continue
        score = np.mean([places_map[k] for k in spec["keys"]], axis=0)
        score_pct = 50.0 + 50.0 * score
        order = unseen_ix[np.lexsort((ids[unseen_ix], -amt20[unseen_ix], -score[unseen_ix]))][:limit]
        rows = []
        for rank_no, j in enumerate(order, start=1):
            rows.append(
                dict(
                    rank=rank_no,
                    stock=str(ids[j]),
                    name=str(names[j]),
                    sector=str(sectors[j]),
                    close=round(float(last_t[j]), 2),
                    score_pct=round(float(score_pct[j]), 1),
                    amt20_m=round(float(amt20[j]) / 1e6, 1),
                    amt_rank=round(float(pct_map["amt20"][j]), 1),
                    r20_pct=round(float(r20[j]) * 100.0, 1),
                    r20_rank=round(float(pct_map["r20"][j]), 1),
                    r5_pct=round(float(r5[j]) * 100.0, 1) if np.isfinite(r5[j]) else None,
                    r5_rank=round(float(pct_map["r5"][j]), 1),
                    peer5_pct=round(float(peer5[j]) * 100.0, 1) if np.isfinite(peer5[j]) else None,
                    peer5_rank=round(float(pct_map["peer5"][j]), 1),
                    to_high60_pct=round(float(high60[j] - 1.0) * 100.0, 1) if np.isfinite(high60[j]) else None,
                    high60_rank=round(float(pct_map["high60"][j]), 1),
                    close_pos_pct=round(float(close_pos[j]) * 100.0, 1) if np.isfinite(close_pos[j]) else None,
                    close_pos_rank=round(float(pct_map["close_pos"][j]), 1),
                    vol_ratio=round(float(vol_ratio[j]), 2) if np.isfinite(vol_ratio[j]) else None,
                    vol_rank=round(float(pct_map["vol_ratio"][j]), 1),
                )
            )
        method_payloads.append(dict({k: v for k, v in spec.items() if k != "keys"}, rows=rows))

    return dict(
        as_of=day.date().isoformat(),
        ready_count=int(ready.sum()),
        unseen_count=int(pool.sum()),
        default_method=METHODS[0]["id"],
        limit=limit,
        methods=method_payloads,
        rules=RULES,
    )
