"""官方免費借券賣出及個股當沖資料。--start/--end 回補；預設最近行情日。

借券餘額、當沖成交量皆為股。當沖T+2可能修訂，每晚重抓最近三個交易日。
原始回應依取得時間保存，本表為最新版本，只供當下研究，禁止冒充歷史可得資料。
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import sys
import urllib.request

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'stockselect' / 'backend'))
from app import db
from app.services.free_chip_filters import SCHEMA


def parse(payload, day, kind):
    if payload.get('date') != day.replace('-', ''):
        raise ValueError('來源日期不符，拒絕寫入')
    rows = []
    for table in payload.get('tables', []) or [payload]:
        fields = table.get('fields') or []
        if kind == 'short' and len(fields) == 15 and '借券' not in table.get('title', '') and '信用額度' not in table.get('title', ''):
            continue
        if kind == 'short' and len(fields) == 15 and fields[0] in ('代號', '股票代號'):
            index = 12
        elif kind == 'daytrade' and '當日沖銷交易成交股數' in fields and fields[0] in ('證券代號', '股票代號'):
            index = fields.index('當日沖銷交易成交股數')
        else:
            continue
        for row in table.get('data', []):
            code = str(row[0]).strip()
            raw = str(row[index]).replace(',', '').strip()
            if raw.isdigit():
                rows.append((code, int(raw)))
    if not rows:
        raise ValueError(f'{kind} 未取得有效資料')
    return rows


def fetch(day, market, kind, raw_root):
    ymd, slash = day.replace('-', ''), day.replace('-', '/')
    if market == 'twse':
        path = 'marginTrading/TWT93U' if kind == 'short' else 'dayTrading/TWTB4U'
        url = f'https://www.twse.com.tw/rwd/zh/{path}?date={ymd}&response=json&selectType=All'
    else:
        path = 'margin/sbl' if kind == 'short' else 'intraday/stat'
        url = f'https://www.tpex.org.tw/www/zh-tw/{path}?date={slash}&type=Daily&response=json'
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=40) as response:
        payload = json.load(response)
    rows = parse(payload, day, kind)
    observed = datetime.now(timezone.utc)
    dest = raw_root / day
    dest.mkdir(parents=True, exist_ok=True)
    (dest / f'{market}-{kind}-{observed.strftime("%Y%m%dT%H%M%S%f")}.json').write_text(
        json.dumps({'url': url, 'observed_at': observed.isoformat(), 'payload': payload}, ensure_ascii=False), encoding='utf8')
    return day, kind, observed, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dsn')
    parser.add_argument('--start')
    parser.add_argument('--end')
    parser.add_argument('--raw-root', default=str(ROOT / 'stockselect/backend/.local/market_activity'))
    args = parser.parse_args()
    if args.dsn:
        from app import config
        config.DATABASE_URL = db.DATABASE_URL = args.dsn
    db.execute(SCHEMA)
    if args.start:
        days = db.query('SELECT DISTINCT trade_date FROM market_index WHERE trade_date BETWEEN %(s)s AND %(e)s ORDER BY trade_date',
                        {'s': args.start, 'e': args.end or date.today()})
    else:
        days = db.query('SELECT DISTINCT trade_date FROM market_index WHERE trade_date<=%(e)s ORDER BY trade_date DESC LIMIT 3',
                        {'e': args.end or date.today()})
    ids = {r['stock_id'] for r in db.query('SELECT stock_id FROM stock')}
    failures = []
    total = 0
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {pool.submit(fetch, str(d['trade_date']), market, kind, Path(args.raw_root)):
                   (str(d['trade_date']), market, kind) for d in days for market in ('twse', 'tpex') for kind in ('short', 'daytrade')}
        for future in as_completed(futures):
            try:
                day, kind, observed, rows = future.result()
                column, seen = ('short_balance_shares', 'short_observed_at') if kind == 'short' else ('daytrade_volume_shares', 'daytrade_observed_at')
                values = [(sid, day, value, observed) for sid, value in rows if sid in ids]
                total += db.execute_many(f'INSERT INTO stock_market_activity(stock_id,trade_date,{column},{seen}) VALUES %s '
                    f'ON CONFLICT(stock_id,trade_date) DO UPDATE SET {column}=excluded.{column},{seen}=excluded.{seen}', values)
            except Exception as exc:
                failures.append(f'{futures[future]} {type(exc).__name__}: {exc}')
    print(f'借券／當沖更新 {total} 筆，失敗 {len(failures)} 項')
    for failure in failures:
        print(failure)
    return int(bool(failures))


if __name__ == '__main__':
    raise SystemExit(main())
