"""官方完整券商日報匯入、收件資料夾自動辨識入庫、與 PostgreSQL 分點統計。

支援兩種來源並存（不互相覆蓋）：
  - official_csv：證交所／櫃買官方完整買賣日報表 CSV（含全部分點與家數差，可用於吃貨／倒貨篩選）
  - nstock_top15：候選股每日買賣超前 15 大分點排行（僅供隔日沖／官股快速檢視，不當作完整家數差）
"""
from __future__ import annotations

import csv
from contextlib import closing
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import sqlite3

from .. import config, db
from ..paths import LOCAL_DIR
from ..repositories import broker_flow as repository
from ..repositories import stock as stocks
from . import broker_tags
from .errors import ServiceError

ROOT = LOCAL_DIR / 'broker_flow'
LABELS = {
    'broker_accumulation': '主力吃貨跡象：Top15差額正、家數差負（實驗）',
    'broker_no_distribution': '避開主力倒貨：排除Top15差額負且家數差正（實驗）',
}
SOURCES = {
    'twse': 'https://bsr.twse.com.tw/bshtm/bsWelcome.aspx',
    'tpex': 'https://www.tpex.org.tw/zh-tw/mainboard/trading/info/brokerBS.html',
}

SUMMARY_SCHEMA = """CREATE TABLE IF NOT EXISTS broker_flow_summary (
    stock_id VARCHAR(16) NOT NULL,
    trade_date DATE NOT NULL,
    source VARCHAR(24) NOT NULL,
    market VARCHAR(8),
    signal VARCHAR(24),
    buy_volume BIGINT,
    sell_volume BIGINT,
    branch_count INT,
    buy_branches INT,
    sell_branches INT,
    branch_diff INT,
    top15_buy_net_shares BIGINT,
    top15_sell_net_shares BIGINT,
    top15_net_shares BIGINT,
    volume_coverage_pct NUMERIC(8,2),
    concentration_pct NUMERIC(10,4),
    daytrade_buy_shares BIGINT,
    daytrade_buy_pct NUMERIC(8,2),
    gov_bank_net_shares BIGINT,
    digest VARCHAR(64),
    source_url TEXT,
    observed_at TIMESTAMPTZ NOT NULL,
    payload JSONB,
    PRIMARY KEY (stock_id, trade_date, source)
)"""

DETAIL_SCHEMA = """CREATE TABLE IF NOT EXISTS broker_flow_detail (
    stock_id VARCHAR(16) NOT NULL,
    trade_date DATE NOT NULL,
    source VARCHAR(24) NOT NULL,
    broker_id VARCHAR(8) NOT NULL,
    broker_name TEXT,
    buy_shares BIGINT NOT NULL,
    sell_shares BIGINT NOT NULL,
    net_shares BIGINT NOT NULL,
    buy_amount NUMERIC(20,2),
    sell_amount NUMERIC(20,2),
    buy_avg_price NUMERIC(12,4),
    sell_avg_price NUMERIC(12,4),
    is_daytrade BOOLEAN NOT NULL DEFAULT FALSE,
    is_gov_bank BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (stock_id, trade_date, source, broker_id)
)"""

_pg_ready = False


class WaitingForPriceError(ValueError):
    """CSV 格式正確，但 price_daily 尚未更新至該交易日，保留於收件夾等待下次掃描。"""


def ensure_pg_tables():
    global _pg_ready
    if _pg_ready:
        return
    db.execute(SUMMARY_SCHEMA)
    db.execute("CREATE INDEX IF NOT EXISTS idx_broker_summary_date ON broker_flow_summary (trade_date DESC)")
    db.execute(DETAIL_SCHEMA)
    db.execute("CREATE INDEX IF NOT EXISTS idx_broker_detail_broker ON broker_flow_detail (broker_id, trade_date DESC)")
    _pg_ready = True


def decode_csv_bytes(raw: bytes) -> str:
    for enc in ('utf-8-sig', 'utf-8', 'cp950', 'big5'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError('CSV 檔案編碼無法解析（僅支援 UTF-8 / Big5 / CP950）')


def _parse_roc_or_ad_date(text: str):
    """解析 7 碼民國、8 碼西元或 YYYY/MM/DD、YYY/MM/DD。"""
    m = re.search(r'(\d{3,4})[/-](\d{1,2})[/-](\d{1,2})', text)
    if m:
        y, mo, d = map(int, m.groups())
        y = y + 1911 if y < 1911 else y
        try:
            return date(y, mo, d)
        except ValueError:
            return None
    m = re.search(r'(?<!\d)(\d{7,8})(?!\d)', text)
    if m:
        s = m[1]
        y = int(s[:-4])
        mo, d = int(s[-4:-2]), int(s[-2:])
        if len(s) == 7:
            y += 1911
        if 2000 <= y <= 2100:
            try:
                return date(y, mo, d)
            except ValueError:
                return None
    return None


def extract_hints(text: str, filename: str = ''):
    """從 CSV 標頭與檔名擷取候選股票代號與交易日期（不強制要求兩者皆存在）。"""
    head = '\n'.join(text.lstrip('\ufeff').splitlines()[:12])
    sid = None
    day = None

    m_sid = re.search(r'(?:證券代碼|證券代號|股票代號)\s*[,：:]\s*["\s]*(\d{4,6}[A-Z]?)', head)
    if m_sid:
        sid = m_sid[1].upper()

    for pat in (
        r'(?:交易日期|資料日期)\s*[,：:]\s*["\s]*(\d{3,4}[/-]\d{1,2}[/-]\d{1,2})',
        r'(?:交易日期|資料日期)[^\d\n]*(\d{7,8})(?!\d)',
    ):
        m_day = re.search(pat, head)
        if m_day:
            day = _parse_roc_or_ad_date(m_day[1])
            if day:
                break

    stem = Path(filename).stem if filename else ''
    if stem:
        if not day:
            # 檔名先找 8 碼西元日（20261218 / 2026-12-18）或 7 碼民國日（1151218）
            m_fn_day = re.search(r'(20\d{2})[-_]?(\d{2})[-_]?(\d{2})', stem)
            if m_fn_day:
                try:
                    day = date(int(m_fn_day[1]), int(m_fn_day[2]), int(m_fn_day[3]))
                except ValueError:
                    day = None
            else:
                m_roc = re.search(r'(?<!\d)(1[01]\d)(\d{2})(\d{2})(?!\d)', stem)
                if m_roc:
                    try:
                        day = date(int(m_roc[1]) + 1911, int(m_roc[2]), int(m_roc[3]))
                    except ValueError:
                        day = None
        if not sid:
            # 去除檔名中的日期片段與括號副本編號（如 2330 (1)），再取 4~6 碼代號
            cleaned = re.sub(r'20\d{2}[-_]?\d{2}[-_]?\d{2}', ' ', stem)
            cleaned = re.sub(r'(?<!\d)1[01]\d{5}(?!\d)', ' ', cleaned)
            cleaned = re.sub(r'\(\d+\)', ' ', cleaned)
            m_fn_sid = re.search(r'(?<![0-9A-Za-z])(\d{4,6}[A-Za-z]?)(?![0-9A-Za-z])', cleaned)
            if m_fn_sid:
                sid = m_fn_sid[1].upper()

    return {'stock_id': sid, 'trade_date': day}


def _parse_table_rows(text: str):
    """解析官方買賣日報表所有列，回傳分點聚合明細、總量與價格區間。"""
    offsets = []
    brokers = {}
    seen = set()
    min_price = None
    max_price = None

    for row in csv.reader(io.StringIO(text.lstrip('\ufeff'))):
        cells = [v.strip() for v in row]
        if '證券商' in cells and '買進股數' in cells and '賣出股數' in cells:
            offsets = [
                i for i in range(len(cells) - 4)
                if cells[i] in ('序', '序號')
                and cells[i + 1] == '證券商'
                and cells[i + 3:i + 5] == ['買進股數', '賣出股數']
            ]
            if not offsets:
                raise ValueError('CSV欄位順序不符，請使用官方完整買賣日報表（股數）')
            continue
        if not offsets:
            continue
        for off in offsets:
            block = cells[off:off + 5]
            if not block or not block[0]:
                continue
            if len(block) != 5 or not block[0].isdigit():
                raise ValueError('CSV資料列不完整或格式不符')
            seq, broker, price_s, buy_s, sell_s = block
            if seq in seen:
                raise ValueError('CSV序號重複，拒絕重複加總')
            seen.add(seq)
            try:
                price, buy, sell = (Decimal(v.replace(',', '')) for v in (price_s, buy_s, sell_s))
                if (not all(v.is_finite() and v >= 0 for v in (price, buy, sell))
                        or price <= 0
                        or buy != buy.to_integral_value()
                        or sell != sell.to_integral_value()):
                    raise InvalidOperation
            except InvalidOperation:
                raise ValueError('價格／買賣股數無效') from None
            code = re.match(r'^([0-9A-Za-z]{4})', broker)
            if not code:
                raise ValueError('缺少四碼券商分點代號，請匯入官方原始CSV')
            key = code[1]  # 大小寫分點代號不可合併。
            p_float = float(price)
            min_price = p_float if min_price is None else min(min_price, p_float)
            max_price = p_float if max_price is None else max(max_price, p_float)
            b_int, s_int = int(buy), int(sell)
            record = brokers.setdefault(
                key,
                {'broker_id': key, 'name': broker, 'buy': 0, 'sell': 0, 'buy_amount': Decimal(0), 'sell_amount': Decimal(0)},
            )
            record['buy'] += b_int
            record['sell'] += s_int
            record['buy_amount'] += price * b_int
            record['sell_amount'] += price * s_int

    if not brokers:
        raise ValueError('沒有完整分點資料，排行摘要／截圖無法當作完整日報')
    buy_total = sum(r['buy'] for r in brokers.values())
    sell_total = sum(r['sell'] for r in brokers.values())
    if buy_total <= 0 or buy_total != sell_total:
        raise ValueError('全表買進與賣出總股數不相等或為0，可能是不完整檔案')

    branch_list = []
    for r in brokers.values():
        net = r['buy'] - r['sell']
        b_amt = float(r['buy_amount'])
        s_amt = float(r['sell_amount'])
        branch_list.append({
            'broker_id': r['broker_id'],
            'name': r['name'],
            'buy': r['buy'],
            'sell': r['sell'],
            'net': net,
            'buy_amount': round(b_amt, 2),
            'sell_amount': round(s_amt, 2),
            'buy_avg_price': round(b_amt / r['buy'], 4) if r['buy'] > 0 else None,
            'sell_avg_price': round(s_amt / r['sell'], 4) if r['sell'] > 0 else None,
        })
    return branch_list, buy_total, sell_total, min_price, max_price


def parse_csv(text, sid, day):
    """TWSE／TPEx CSV 的序、證券商、成交單價、買進股數、賣出股數，可左右併排。"""
    day = date.fromisoformat(str(day))
    if not re.fullmatch(r'\d{4,6}[A-Z]?', sid):
        raise ValueError('股票代號格式不符')
    if day > date.today():
        raise ValueError('資料日期不可在未來')
    for match in re.finditer(r'(?:交易日期|資料日期)[^\d\n]*(\d{7,8})(?!\d)', text):
        stamp = match[1]
        y = int(stamp[:-4]); m = int(stamp[-4:-2]); d = int(stamp[-2:])
        if date(y + 1911 if len(stamp) == 7 else y, m, d) != day:
            raise ValueError('檔案日期與指定日期不符')
    for match in re.finditer(r'(?:交易日期|資料日期)\s*[,：:]\s*["\s]*(\d{3,4})[/-](\d{1,2})[/-](\d{1,2})', text):
        y, m, d = map(int, match.groups())
        if date(y + 1911 if y < 1911 else y, m, d) != day:
            raise ValueError('檔案日期與指定日期不符')
    for match in re.finditer(r'(?:證券代碼|證券代號|股票代號)\s*[,：:]\s*["\s]*(\d{4,6}[A-Z]?)', text):
        if match[1] != sid:
            raise ValueError('檔案股票代號與指定代號不符')

    branches, buy, sell, min_price, max_price = _parse_table_rows(text)
    tag_stats = broker_tags.summarize_tags(branches, buy)

    positives = sorted((r for r in branches if r['net'] > 0), key=lambda r: r['net'], reverse=True)
    negatives = sorted((r for r in branches if r['net'] < 0), key=lambda r: r['net'])
    top_buy = sum(r['net'] for r in positives[:15])
    top_sell = -sum(r['net'] for r in negatives[:15])
    net = top_buy - top_sell
    diff = len(positives) - len(negatives)
    signal = 'accumulation' if net > 0 and diff < 0 else 'distribution' if net < 0 and diff > 0 else 'neutral'
    return {
        'stock_id': sid, 'trade_date': str(day), 'source': 'official_csv', 'signal': signal,
        'buy_volume': buy, 'sell_volume': sell,
        'min_price': min_price, 'max_price': max_price,
        'branch_count': len(branches), 'buy_branches': len(positives), 'sell_branches': len(negatives),
        'branch_diff': diff, 'top15_buy_net_shares': top_buy, 'top15_sell_net_shares': top_sell,
        'top15_net_shares': net, 'top_buyers': positives[:5], 'top_sellers': negatives[:5],
        'branches': branches,
        **tag_stats,
    }


def persist_to_pg(data, branches=None, *, source='official_csv'):
    """將分點彙總與分點聚合明細寫入 PostgreSQL（冪等 upsert）。"""
    ensure_pg_tables()
    summary_payload = {k: v for k, v in data.items() if k != 'branches'}
    db.execute(
        "INSERT INTO broker_flow_summary ("
        " stock_id, trade_date, source, market, signal, buy_volume, sell_volume,"
        " branch_count, buy_branches, sell_branches, branch_diff,"
        " top15_buy_net_shares, top15_sell_net_shares, top15_net_shares,"
        " volume_coverage_pct, concentration_pct, daytrade_buy_shares, daytrade_buy_pct,"
        " gov_bank_net_shares, digest, source_url, observed_at, payload"
        ") VALUES ("
        " %(stock_id)s, %(trade_date)s, %(source)s, %(market)s, %(signal)s, %(buy_volume)s, %(sell_volume)s,"
        " %(branch_count)s, %(buy_branches)s, %(sell_branches)s, %(branch_diff)s,"
        " %(top15_buy_net_shares)s, %(top15_sell_net_shares)s, %(top15_net_shares)s,"
        " %(volume_coverage_pct)s, %(concentration_pct)s, %(daytrade_buy_shares)s, %(daytrade_buy_pct)s,"
        " %(gov_bank_net_shares)s, %(digest)s, %(source_url)s, %(observed_at)s, %(payload)s::jsonb"
        ") ON CONFLICT (stock_id, trade_date, source) DO UPDATE SET "
        " market=EXCLUDED.market, signal=EXCLUDED.signal, buy_volume=EXCLUDED.buy_volume,"
        " sell_volume=EXCLUDED.sell_volume, branch_count=EXCLUDED.branch_count,"
        " buy_branches=EXCLUDED.buy_branches, sell_branches=EXCLUDED.sell_branches,"
        " branch_diff=EXCLUDED.branch_diff, top15_buy_net_shares=EXCLUDED.top15_buy_net_shares,"
        " top15_sell_net_shares=EXCLUDED.top15_sell_net_shares, top15_net_shares=EXCLUDED.top15_net_shares,"
        " volume_coverage_pct=EXCLUDED.volume_coverage_pct, concentration_pct=EXCLUDED.concentration_pct,"
        " daytrade_buy_shares=EXCLUDED.daytrade_buy_shares, daytrade_buy_pct=EXCLUDED.daytrade_buy_pct,"
        " gov_bank_net_shares=EXCLUDED.gov_bank_net_shares, digest=EXCLUDED.digest,"
        " source_url=EXCLUDED.source_url, observed_at=EXCLUDED.observed_at, payload=EXCLUDED.payload",
        {
            'stock_id': data['stock_id'],
            'trade_date': data['trade_date'],
            'source': source,
            'market': data.get('market'),
            'signal': data.get('signal'),
            'buy_volume': data.get('buy_volume'),
            'sell_volume': data.get('sell_volume'),
            'branch_count': data.get('branch_count'),
            'buy_branches': data.get('buy_branches'),
            'sell_branches': data.get('sell_branches'),
            'branch_diff': data.get('branch_diff'),
            'top15_buy_net_shares': data.get('top15_buy_net_shares'),
            'top15_sell_net_shares': data.get('top15_sell_net_shares'),
            'top15_net_shares': data.get('top15_net_shares'),
            'volume_coverage_pct': data.get('volume_coverage_pct'),
            'concentration_pct': data.get('concentration_pct'),
            'daytrade_buy_shares': data.get('daytrade_buy_shares', 0),
            'daytrade_buy_pct': data.get('daytrade_buy_pct', 0.0),
            'gov_bank_net_shares': data.get('gov_bank_net_shares', 0),
            'digest': data.get('digest'),
            'source_url': data.get('source_url'),
            'observed_at': data['observed_at'],
            'payload': json.dumps(summary_payload, ensure_ascii=False),
        },
    )
    rows = branches if branches is not None else data.get('branches') or []
    if rows:
        db.execute(
            "DELETE FROM broker_flow_detail WHERE stock_id=%(s)s AND trade_date=%(d)s AND source=%(src)s",
            {'s': data['stock_id'], 'd': data['trade_date'], 'src': source},
        )
        detail_vals = [
            (
                data['stock_id'], data['trade_date'], source,
                b['broker_id'], b.get('name'),
                int(b['buy']), int(b['sell']), int(b['net']),
                b.get('buy_amount'), b.get('sell_amount'),
                b.get('buy_avg_price'), b.get('sell_avg_price'),
                bool(b.get('is_daytrade')), bool(b.get('is_gov_bank')),
            )
            for b in rows
        ]
        db.execute_many(
            "INSERT INTO broker_flow_detail ("
            " stock_id, trade_date, source, broker_id, broker_name,"
            " buy_shares, sell_shares, net_shares, buy_amount, sell_amount,"
            " buy_avg_price, sell_avg_price, is_daytrade, is_gov_bank"
            ") VALUES %s",
            detail_vals,
        )


def save_top15_rankings(rows, price_volume, market=None, source_url=None):
    """將 fetch_broker_rankings.py 解析出的 Top15 分點排行寫入 PostgreSQL（source='nstock_top15'）。

    rows 格式為 fetch_broker_rankings.parse 回傳列：
    [day, sid, name, side('買超'/'賣超'), rank, code, branch_name, buy_lots, sell_lots, net_lots, buy_avg, sell_avg]
    """
    if not rows:
        raise ValueError('空的 Top15 排行資料')
    day, sid = str(rows[0][0]), str(rows[0][1])
    branches = []
    for r in rows:
        buy_sh, sell_sh, net_sh = int(r[7]) * 1000, int(r[8]) * 1000, int(r[9]) * 1000
        b_avg = float(r[10]) if r[10] else None
        s_avg = float(r[11]) if r[11] else None
        branches.append({
            'broker_id': str(r[5]),
            'name': str(r[6]),
            'buy': buy_sh,
            'sell': sell_sh,
            'net': net_sh,
            'buy_amount': round(buy_sh * b_avg, 2) if (buy_sh and b_avg) else 0.0,
            'sell_amount': round(sell_sh * s_avg, 2) if (sell_sh and s_avg) else 0.0,
            'buy_avg_price': b_avg if buy_sh else None,
            'sell_avg_price': s_avg if sell_sh else None,
        })
    vol = int(price_volume or 0)
    tag_stats = broker_tags.summarize_tags(branches, vol)
    positives = [b for b in branches if b['net'] > 0]
    negatives = [b for b in branches if b['net'] < 0]
    top_buy = sum(b['net'] for b in positives)
    top_sell = -sum(b['net'] for b in negatives)
    net = top_buy - top_sell
    digest = hashlib.sha256(json.dumps(rows, default=str).encode('utf-8')).hexdigest()
    now = datetime.now(timezone.utc).isoformat()
    data = {
        'stock_id': sid, 'trade_date': day, 'source': 'nstock_top15', 'market': market,
        'signal': 'top15_only',
        'buy_volume': vol, 'sell_volume': vol,
        'branch_count': len(branches), 'buy_branches': len(positives), 'sell_branches': len(negatives),
        'branch_diff': None,
        'top15_buy_net_shares': top_buy, 'top15_sell_net_shares': top_sell, 'top15_net_shares': net,
        'top_buyers': positives[:5], 'top_sellers': negatives[:5],
        'volume_coverage_pct': None,
        'concentration_pct': round(net / vol * 100, 4) if vol > 0 else None,
        'source_url': source_url or f'https://www.nstock.tw/{sid}?status=9',
        'observed_at': now, 'digest': digest,
        **tag_stats,
    }
    persist_to_pg(data, branches, source='nstock_top15')
    return data


def save(text, sid, day, market, price_volume, directory=ROOT, *, persist_pg=None):
    data = parse_csv(text, sid, day)
    volume = float(price_volume or 0)
    if volume <= 0 or not .95 <= data['buy_volume'] / volume <= 1.05:
        raise ValueError('分點總股數與當日行情成交股數差異超過5%，請核對日期／股票／交易範圍')
    digest = hashlib.sha256(text.encode('utf8')).hexdigest()
    branches = data.pop('branches', [])
    data.update(
        source='official_csv',
        source_url=SOURCES[market],
        market=market,
        digest=digest,
        observed_at=datetime.now(timezone.utc).isoformat(),
        volume_coverage_pct=round(data['buy_volume'] / volume * 100, 2),
        concentration_pct=round(data['top15_net_shares'] / data['buy_volume'] * 100, 4),
    )
    directory = Path(directory)
    use_pg = (directory.resolve() == ROOT.resolve() and bool(db.DATABASE_URL)) if persist_pg is None else bool(persist_pg)

    directory.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(directory / 'imports.sqlite3')) as conn, conn:
        conn.execute('CREATE TABLE IF NOT EXISTS imports(stock_id TEXT,trade_date TEXT,digest TEXT,observed_at TEXT,payload TEXT,PRIMARY KEY(stock_id,trade_date,digest))')
        previous = conn.execute('SELECT payload FROM imports WHERE stock_id=? AND trade_date=? AND digest=?', (sid, str(day), digest)).fetchone()
        if previous:
            reused = {**json.loads(previous[0]), 'reused': True}
            if use_pg:
                # 確保舊 SQLite 資料也同步補進 PostgreSQL
                persist_to_pg({**data, 'observed_at': reused.get('observed_at', data['observed_at'])}, branches, source='official_csv')
            return reused
        (directory / f'{sid}-{day}-{digest}.csv').write_text(text, encoding='utf8')
        conn.execute('INSERT INTO imports VALUES(?,?,?,?,?)', (sid, str(day), digest, data['observed_at'], json.dumps(data, ensure_ascii=False)))

    if use_pg:
        persist_to_pg(data, branches, source='official_csv')
    return data


def _resolve_market(market_str):
    s = str(market_str or '')
    if '上櫃' in s:
        return 'tpex'
    if '上市' in s:
        return 'twse'
    return None


def import_auto(raw_bytes: bytes, filename: str = '', *, explicit_stock: str | None = None,
                explicit_date: str | None = None, directory=ROOT, persist_pg=None):
    """免手填自動辨識匯入：自動判斷編碼、股票代號、上市/上櫃與交易日期後驗證入庫。"""
    text = decode_csv_bytes(raw_bytes)
    hints = extract_hints(text, filename)
    sid = (explicit_stock or hints['stock_id'] or '').strip().upper()
    if not re.fullmatch(r'\d{4,6}[A-Z]?', sid):
        raise ValueError(f'無法從檔名或內容辨識股票代號（檔名：{filename or "未命名"}）')

    stock_rows = db.query("SELECT stock_id, market FROM stock WHERE stock_id=%(s)s", {'s': sid})
    if not stock_rows:
        raise ValueError(f'股票代號 {sid} 不在系統主檔中')
    market = _resolve_market(stock_rows[0]['market'])
    if not market:
        raise ValueError(f'{sid} 市場別（{stock_rows[0]["market"]}）不支援')

    # 先解析表格取得全表總股數與價位區間，供無日期標頭的 TWSE CSV 自動對帳配對日期
    _, buy_vol, _, min_p, max_p = _parse_table_rows(text)

    day_str = None
    price_vol = None
    if explicit_date:
        day_str = str(date.fromisoformat(str(explicit_date)))
    elif hints['trade_date']:
        day_str = hints['trade_date'].isoformat()

    if day_str:
        px = db.query(
            "SELECT trade_date, volume FROM price_daily WHERE stock_id=%(s)s AND trade_date=%(d)s",
            {'s': sid, 'd': day_str},
        )
        if not px:
            raise WaitingForPriceError(f'{sid} 在 {day_str} 尚無行情資料，保留待 nightly 更新行情後再匯入')
        price_vol = px[0]['volume']
    else:
        # TWSE 原始 CSV 經常不含日期 → 以近 7 個交易日的成交量（±5%）與高低價區間自動比對唯一日期
        recent = db.query(
            "SELECT trade_date, volume, low, high FROM price_daily "
            "WHERE stock_id=%(s)s AND volume > 0 ORDER BY trade_date DESC LIMIT 7",
            {'s': sid},
        )
        if not recent:
            raise WaitingForPriceError(f'{sid} 查無近期行情，無法自動配對交易日')
        matched = []
        for r in recent:
            v = float(r['volume'] or 0)
            if v <= 0 or not (0.95 <= buy_vol / v <= 1.05):
                continue
            lo = float(r['low']) if r['low'] is not None else None
            hi = float(r['high']) if r['high'] is not None else None
            if lo is not None and hi is not None and min_p is not None and max_p is not None:
                if min_p < lo - 0.05 or max_p > hi + 0.05:
                    continue
            matched.append(r)
        if len(matched) == 1:
            day_str = matched[0]['trade_date'].isoformat()
            price_vol = matched[0]['volume']
        elif len(matched) == 0:
            latest_d = recent[0]['trade_date'].isoformat()
            raise WaitingForPriceError(
                f'{sid} 分點總股數 {buy_vol:,} 與近 7 日行情（最新 {latest_d}）皆不符，'
                f'若為今日盤後剛下載請等行情更新後再掃描'
            )
        else:
            days = '、'.join(r['trade_date'].isoformat() for r in matched)
            raise ValueError(f'{sid} 檔名與內容未含日期，且量價同時符合多個交易日（{days}），請改檔名為 {sid}_YYYYMMDD.csv')

    return save(text, sid, day_str, market, price_vol, directory=directory, persist_pg=persist_pg)


def import_csv(text, sid, day, market):
    """手動匯入一檔：先用股票主檔和當日行情核對市場別與成交量。"""
    rows = repository.daily_volume(sid, day)
    if not rows:
        raise ServiceError(422, '找不到該股票／日期行情，無法核對檔案')
    if _resolve_market(rows[0]['market']) != market:
        raise ServiceError(422, '指定市場與股票主檔不符')
    try:
        return save(text, sid, str(day), market, rows[0]['volume'])
    except ValueError as exc:
        raise ServiceError(422, str(exc)) from exc


def import_files(files, trade_date):
    """一次匯入多檔，逐檔自動辨識；其中一檔失敗不影響其他檔。"""
    results = []
    imported = reused = waiting = failed = 0
    explicit_day = str(trade_date) if trade_date else None
    for item in files:
        try:
            data = import_auto(
                item.content.encode('utf-8'),
                item.filename,
                explicit_date=explicit_day,
            )
            is_reused = bool(data.get('reused'))
            if is_reused:
                reused += 1
            else:
                imported += 1
            results.append({
                'file': item.filename,
                'status': 'reused' if is_reused else 'imported',
                'stock_id': data['stock_id'],
                'trade_date': data['trade_date'],
                'signal': data['signal'],
                'branch_count': data['branch_count'],
                'top15_net_lots': round(data['top15_net_shares'] / 1000, 2),
                'branch_diff': data['branch_diff'],
                'daytrade_buy_pct': data.get('daytrade_buy_pct', 0.0),
                'gov_bank_net_lots': round((data.get('gov_bank_net_shares') or 0) / 1000, 2),
                'message': '已有相同檔案（已同步）' if is_reused else '已匯入 DB',
            })
        except WaitingForPriceError as exc:
            waiting += 1
            results.append({'file': item.filename, 'status': 'waiting_price', 'message': str(exc)})
        except Exception as exc:
            failed += 1
            results.append({'file': item.filename, 'status': 'failed', 'message': str(exc)})
    return {
        'total': len(files),
        'imported': imported,
        'reused': reused,
        'waiting_price': waiting,
        'failed': failed,
        'results': results,
    }


def get_inbox_dir(inbox_dir=None) -> Path:
    return Path(inbox_dir or config.BROKER_INBOX_DIR)


def list_pending_inbox(inbox_dir=None):
    folder = get_inbox_dir(inbox_dir)
    if not folder.exists() or not folder.is_dir():
        return {'inbox_dir': str(folder), 'exists': False, 'files': []}
    files = sorted(p.name for p in folder.iterdir() if p.is_file() and p.suffix.lower() == '.csv')
    return {'inbox_dir': str(folder), 'exists': True, 'files': files}


def scan_inbox(inbox_dir=None, *, directory=ROOT, persist_pg=None):
    """掃描收件資料夾內所有 CSV，自動辨識匯入 DB，成功檔案自動搬移至 archived/YYYY-MM-DD/。"""
    folder = get_inbox_dir(inbox_dir)
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ValueError(f'無法建立或存取收件資料夾 {folder}：{exc}') from exc

    csv_files = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == '.csv')
    results = []
    imported = reused = waiting = failed = 0

    for path in csv_files:
        try:
            raw = path.read_bytes()
            if len(raw) > 8_000_000:
                raise ValueError('檔案超過 8MB 上限')
            data = import_auto(raw, path.name, directory=directory, persist_pg=persist_pg)
            is_reused = bool(data.get('reused'))
            if is_reused:
                reused += 1
            else:
                imported += 1
            # 歸檔至 archived/YYYY-MM-DD/
            arch_dir = folder / 'archived' / data['trade_date']
            arch_dir.mkdir(parents=True, exist_ok=True)
            short_digest = (data.get('digest') or hashlib.sha256(raw).hexdigest())[:8]
            dest = arch_dir / f"{data['stock_id']}_{short_digest}.csv"
            if dest.exists():
                path.unlink()
            else:
                shutil.move(str(path), str(dest))
            results.append({
                'file': path.name,
                'status': 'reused' if is_reused else 'imported',
                'stock_id': data['stock_id'],
                'trade_date': data['trade_date'],
                'signal': data['signal'],
                'branch_count': data['branch_count'],
                'top15_net_lots': round(data['top15_net_shares'] / 1000, 2),
                'branch_diff': data['branch_diff'],
                'daytrade_buy_pct': data.get('daytrade_buy_pct', 0.0),
                'gov_bank_net_lots': round((data.get('gov_bank_net_shares') or 0) / 1000, 2),
                'archived_to': str(dest),
                'message': '已有相同檔案（已同步並歸檔）' if is_reused else '已匯入 DB 並歸檔',
            })
        except WaitingForPriceError as exc:
            waiting += 1
            results.append({'file': path.name, 'status': 'waiting_price', 'message': str(exc)})
        except Exception as exc:
            failed += 1
            results.append({'file': path.name, 'status': 'failed', 'message': str(exc)})

    return {
        'inbox_dir': str(folder),
        'total': len(csv_files),
        'imported': imported,
        'reused': reused,
        'waiting_price': waiting,
        'failed': failed,
        'results': results,
    }


def _pg_latest(ids, as_of):
    if not ids or not db.DATABASE_URL:
        return {}
    try:
        exists = db.query("SELECT to_regclass('public.broker_flow_summary') AS t")[0]['t'] is not None
        if not exists:
            return {}
        rows = db.query(
            "SELECT DISTINCT ON (stock_id) stock_id, source, payload "
            "FROM broker_flow_summary "
            "WHERE trade_date <= %(d)s AND stock_id = ANY(%(ids)s) "
            "ORDER BY stock_id, trade_date DESC, "
            "  CASE WHEN source = 'official_csv' THEN 0 ELSE 1 END, observed_at DESC",
            {'d': str(as_of), 'ids': list(ids)},
        )
        out = {}
        for r in rows:
            p = dict(r['payload'] or {})
            p.setdefault('source', r['source'])
            out[r['stock_id']] = p
        return out
    except Exception:
        return {}


def recent_summaries(limit=100):
    """回傳 PostgreSQL（優先）＋ 本機 SQLite 近期分點彙總紀錄。"""
    merged = {}
    if db.DATABASE_URL:
        try:
            exists = db.query("SELECT to_regclass('public.broker_flow_summary') AS t")[0]['t'] is not None
            if exists:
                rows = db.query(
                    "SELECT stock_id, trade_date, source, payload FROM broker_flow_summary "
                    "ORDER BY trade_date DESC, observed_at DESC LIMIT %(n)s",
                    {'n': int(limit)},
                )
                for r in rows:
                    p = dict(r['payload'] or {})
                    p.setdefault('source', r['source'])
                    merged[(r['stock_id'], str(r['trade_date']), r['source'])] = p
        except Exception:
            pass
    path = ROOT / 'imports.sqlite3'
    if path.exists():
        with closing(sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro', uri=True)) as conn:
            for sid, day, raw in conn.execute(
                'SELECT stock_id, trade_date, payload FROM imports ORDER BY trade_date DESC, observed_at DESC LIMIT ?',
                (int(limit),),
            ).fetchall():
                p = json.loads(raw)
                p.setdefault('source', 'official_csv')
                merged.setdefault((sid, day, p['source']), p)
    return sorted(merged.values(), key=lambda r: (r.get('trade_date', ''), r.get('observed_at', '')), reverse=True)[:limit]


def status():
    day = stocks.latest_price_date()
    items = recent_summaries(100)
    inbox = list_pending_inbox()
    day_s = str(day)
    official_today = sum(r.get('trade_date') == day_s and r.get('source', 'official_csv') == 'official_csv' for r in items)
    top15_today = sum(r.get('trade_date') == day_s and r.get('source') == 'nstock_top15' for r in items)
    return {
        'as_of': day,
        'current_count': official_today,
        'top15_count': top15_today,
        'inbox': inbox,
        'items': items,
    }


def refresh_rankings(sids, limit, force):
    """抓取當日 Top15 分點排行並寫入 PostgreSQL；沒有指定股票時，抓決策候選股和自選股。"""
    import fetch_broker_rankings as rankings

    day = stocks.latest_price_date()
    sids = sids or repository.ranking_candidates(day, limit)
    if not sids:
        raise ServiceError(422, '找不到當日決策候選股或自選股，請先完成盤後決策掃描')
    return rankings.fetch_and_persist(sids, save_db=True, skip_existing=not force, sleep_sec=1.2)


def latest(ids, as_of, directory=ROOT):
    if not ids:
        return {}
    directory = Path(directory)
    out = {}
    if directory.resolve() == ROOT.resolve():
        out.update(_pg_latest(ids, as_of))
    path = directory / 'imports.sqlite3'
    if path.exists():
        with closing(sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro', uri=True)) as conn:
            rows = conn.execute(
                'SELECT stock_id,payload FROM imports WHERE trade_date<=? AND stock_id IN ('
                + ','.join('?' for _ in ids) + ') ORDER BY trade_date,observed_at',
                (str(as_of), *ids),
            ).fetchall()
        for sid, raw in rows:
            p = json.loads(raw)
            p.setdefault('source', 'official_csv')
            existing = out.get(sid)
            if not existing or p['trade_date'] > existing['trade_date'] or (
                p['trade_date'] == existing['trade_date'] and existing.get('source') != 'official_csv'
            ):
                out[sid] = p
    return out


def attach_scan(scan):
    data = latest([r['stock_id'] for r in scan.get('items', [])], scan.get('as_of'))
    return {
        **scan,
        'items': [{**r, 'broker_flow': data.get(r['stock_id']), 'broker_as_of': scan.get('as_of')} for r in scan.get('items', [])],
    }


def check(item, code, as_of):
    data = item.get('broker_flow') or {}
    if not data or data.get('trade_date') != str(as_of) or data.get('source', 'official_csv') != 'official_csv':
        return {'passed': False, 'reason': '沒有與行情日一致的完整分點資料；請匯入官方CSV'}
    passed = data['signal'] == 'accumulation' if code == 'broker_accumulation' else data['signal'] != 'distribution'
    return {
        'passed': passed,
        'reason': (
            f"{data['trade_date']} Top15差額 {data['top15_net_shares']/1000:+.2f} 張，"
            f"家數差 {data['branch_diff']:+d}；完整 {data['branch_count']} 分點，人工匯入"
        ),
    }
