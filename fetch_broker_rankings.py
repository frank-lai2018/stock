"""按代號收集 nStock 最近一日的分點排行，僅供本機核對，與官方完整日報分開。"""
import argparse
import csv
from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError
from urllib.request import urlopen

BACKEND = Path(__file__).resolve().parent / 'stockselect/backend'
OUT = BACKEND / '.local/broker_rankings/nstock'
URL = 'https://www.nstock.tw/{}?status=9'
TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|[a-zA-Z_$][\w$]*')
FIELDS = ['交易日期', '股票代號', '股票名稱', '排行', '名次', '分點代號', '分點名稱',
          '買張', '賣張', '買賣超張數', '買均價', '賣均價', '資料範圍', '來源', '取得時間UTC']


def _page_data(html):
    # Nuxt 頁面共用的字串與數字透過參數引用。只解析 JSON 值，不執行網頁程式。
    script = html.partition('window.__NUXT__=')[2].partition('</script>')[0].strip()
    names = re.match(r'\(function\(([\w$,]+)\)\{return ', script)
    if not names or not script.endswith('));') or '此數據含鉅額交易' not in html:
        raise ValueError('網頁格式或交易範圍改變')
    body, _, args = script[:-3].rpartition('}(')
    values = json.loads('[' + args + ']')
    refs = dict(zip(names[1].split(','), values, strict=True))

    def read(fragment):
        def resolve(match):
            token = match[0]
            if token.startswith('"') or token in ('null', 'false', 'true'):
                return token
            if token not in refs:
                raise ValueError('無法解析頁面欄位')
            return json.dumps(refs[token])
        return json.loads(TOKEN.sub(resolve, fragment))

    price = read(body.partition('price:')[2].partition(',info:')[0])
    pairs, _, meta = body.partition('branchData:')[2].partition(',updatedDate:')
    updated = read(meta.partition(',updatedMsg:')[0])
    totals = re.search(r',top15OB:([^,]+),top15OS:([^,]+),', meta)
    if not totals:
        raise ValueError('缺少前 15 名合計')
    return price, read(pairs), updated, [read(totals[i]) for i in (1, 2)]


def number(value, pattern=r'-?\d+'):
    if not re.fullmatch(pattern, str(value)):
        raise ValueError('張數、名次或價格格式異常')
    return Decimal(str(value))


def label(value):
    if not isinstance(value, str) or not value.strip() or value.lstrip()[0] in '=+-@' or not value.isprintable():
        raise ValueError('名稱格式異常')
    return value


class RankingPending(ValueError):
    """分點尚未公布指定交易日，不屬於網路或解析錯誤。"""


def _checked_page(html, sid, day, close):
    price, pairs, updated, totals = _page_data(html)
    if price['股票代號'] != sid:
        raise ValueError('股票代號不符')
    quote_day = date.fromisoformat(price['最近交易日期'])
    if updated != day.strftime('%m/%d') or not 0 <= (quote_day - day).days <= 7:
        raise RankingPending(f'分點日期 {updated} 或報價日期 {quote_day} 未對齊 {day}')
    # 隔日盤中報價已跳日，分點仍為前日。僅接受分點日期吻合且參考價等於原收盤。
    check_price = price['當盤成交價'] if quote_day == day else price.get('參考價')
    if number(check_price, r'\d+(?:\.\d+)?') != Decimal(str(close)) or not close:
        raise ValueError('與本機收盤價不符')
    return price, pairs, totals


def net_lots(html, sid, day, close):
    """前 15 大買超減賣超的合計張數，供主力成本使用。成交冷清時單邊可能不足 15 家，仍須與頁面合計相符。"""
    try:
        _, pairs, totals = _checked_page(html, sid, day, close)
        sides = [sum(int(number(p[side + '方'][side + '超'])) for p in pairs if p.get(side + '方')) for side in '買賣']
        if not pairs or sides != [number(t) for t in totals]:
            raise ValueError('與頁面前 15 名合計不符')
    except (KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError('網頁格式改變') from exc
    return sum(sides)


def parse(html, sid, day, close):
    """僅接受兩側各 15 筆且能核對本機行情與來源合計的當日排行。"""
    price, pairs, totals = _checked_page(html, sid, day, close)
    if len(pairs) != 15:
        raise ValueError('前 15 名筆數不全')
    rows, seen = [], set()
    for side, sign, total in zip(('買', '賣'), (1, -1), totals):
        subtotal, previous = 0, None
        for rank, pair in enumerate(pairs, 1):
            row = pair[side + '方']
            code = row['分點代號']
            if not re.fullmatch(r'[0-9A-Za-z]{4}', code) or code in seen:
                raise ValueError('分點代號異常或重複')
            seen.add(code)
            buy, sell, net = (int(number(row[k])) for k in ('買張', '賣張', side + '超'))
            if min(buy, sell) < 0 or buy - sell != net or net * sign <= 0:
                raise ValueError('買賣張數與買賣超不符')
            if number(row[side + '超排名']) != rank or (previous is not None and abs(net) > previous):
                raise ValueError('分點排序異常')
            previous = abs(net)
            subtotal += net
            averages = [number(row[k], r'\d+(?:\.\d+)?') for k in ('買均價', '賣均價')]
            if any(qty and not avg for qty, avg in zip((buy, sell), averages)):
                raise ValueError('缺少成交均價')
            rows.append([str(day), sid, label(price['股票名稱']), side + '超', rank, code,
                         label(row['分點名稱']), buy, sell, net, *averages])
        if subtotal != number(total):
            raise ValueError('與頁面前 15 名合計不符')
    return rows


def save(rows, directory=OUT):
    day, sid = rows[0][:2]
    now = datetime.now(timezone.utc).isoformat()
    digest = hashlib.sha256(json.dumps(rows, default=str).encode()).hexdigest()[:16]
    path = directory / day / f'{sid}-{digest}.csv'
    if path.exists():
        return path
    buffer = io.StringIO(newline='')
    writer = csv.writer(buffer)
    writer.writerow(FIELDS)
    for row in rows:
        writer.writerow([*row, '買賣超各前15名，含鉅額，僅整張精度', URL.format(sid), now])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(buffer.getvalue().encode('utf-8-sig'))
    return path


def candidate_stocks(db_mod, day, limit=40):
    """取得當日決策候選股與自選股清單（去重、維持順序）。"""
    ids = []
    scan = db_mod.query(
        "SELECT scan FROM decision_scan_snapshot "
        "WHERE observed_date=%(day)s AND min_amt=20000000 ORDER BY created_at DESC LIMIT 1",
        {'day': day},
    )
    if scan:
        items = scan[0]['scan'].get('items') or []
        # 優先取已達可執行或強哥候選，再補其餘掃描項
        items = sorted(items, key=lambda r: (r.get('rs_rating') or 0), reverse=True)
        ids.extend(r['stock_id'] for r in items)
    if db_mod.query("SELECT to_regclass('public.watchlist_item') AS t")[0]['t']:
        ids.extend(r['stock_id'] for r in db_mod.query('SELECT DISTINCT stock_id FROM watchlist_item'))
    out = [sid for sid in dict.fromkeys(ids) if re.fullmatch(r'[0-9]{4,6}[A-Z]?', str(sid))]
    return out[:max(1, int(limit))] if limit else out


def fetch_and_persist(stocks, *, save_db=True, skip_existing=True, sleep_sec=1.5):
    """抓取指定股票最新交易日 Top15 分點排行，通過收盤核對後存檔並寫入 PostgreSQL。"""
    sys.path.insert(0, str(BACKEND))
    from app import db
    from app.repositories import broker_flow as repository
    from app.services import broker_flow
    latest_row = db.query("SELECT max(trade_date) AS d FROM price_daily")[0]
    day = latest_row['d']
    if not stocks:
        return {'as_of': str(day), 'requested': 0, 'fetched': 0, 'skipped_existing': 0, 'failed': 0, 'items': []}

    existing = set()
    if save_db and skip_existing:
        repository.ensure_tables()
        existing = {
            r['stock_id'] for r in db.query(
                "SELECT stock_id FROM broker_flow_summary WHERE trade_date=%(d)s AND source='nstock_top15' AND stock_id=ANY(%(ids)s)",
                {'d': day, 'ids': stocks},
            )
        }

    todo = [sid for sid in dict.fromkeys(stocks) if sid not in existing]
    prices = db.query(
        """SELECT p.stock_id, p.trade_date, p.close, p.volume, s.market
           FROM price_daily p JOIN stock s USING (stock_id)
           WHERE p.trade_date = %(d)s AND p.stock_id = ANY(%(ids)s)
             AND p.volume > 0 AND s.security_type = 'stock'""",
        {'d': day, 'ids': todo},
    ) if todo else []
    by_id = {r['stock_id']: r for r in prices}

    fetched = failed = 0
    results = []
    for i, sid in enumerate(todo):
        if sid not in by_id:
            continue
        if i and sleep_sec > 0:
            time.sleep(sleep_sec)
        info = by_id[sid]
        market = 'tpex' if '上櫃' in str(info.get('market') or '') else 'twse'
        try:
            with urlopen(URL.format(sid), timeout=15) as response:
                html = response.read(2_000_000).decode('utf8')
            data = parse(html, sid, info['trade_date'], info['close'])
            path = save(data)
            summary = None
            if save_db:
                summary = broker_flow.save_top15_rankings(data, info['volume'], market=market, source_url=URL.format(sid))
            fetched += 1
            results.append({
                'stock_id': sid,
                'status': 'ok',
                'csv': str(path),
                'daytrade_buy_pct': summary.get('daytrade_buy_pct') if summary else None,
                'gov_bank_net_lots': round((summary.get('gov_bank_net_shares') or 0) / 1000, 2) if summary else None,
            })
            print(
                f"{sid} {len(data)} 筆排行"
                + (f"｜隔日沖買超 {summary['daytrade_buy_pct']:.1f}%｜官股 {(summary['gov_bank_net_shares']/1000):+.1f} 張" if summary else ''),
                flush=True,
            )
        except HTTPError as exc:
            failed += 1
            results.append({'stock_id': sid, 'status': 'failed', 'message': f'HTTP {exc.code}'})
            print(f'{sid} HTTP {exc.code}', flush=True)
            if exc.code in (401, 403, 429):
                break
        except (OSError, KeyError, ValueError, TypeError, IndexError) as exc:
            failed += 1
            results.append({'stock_id': sid, 'status': 'failed', 'message': str(exc)})
            print(f'{sid} 未保存：{exc}', flush=True)

    return {
        'as_of': str(day),
        'requested': len(stocks),
        'fetched': fetched,
        'skipped_existing': len(existing),
        'failed': failed,
        'items': results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stocks', nargs='*', help='上市或上櫃股票代號，空格分隔（或使用 --candidates）')
    parser.add_argument('--candidates', action='store_true', help='自動抓取當日決策候選股與自選股')
    parser.add_argument('--limit', type=int, default=40, help='--candidates 最大抓取檔數（預設 40）')
    parser.add_argument('--save-db', action='store_true', help='同步寫入 PostgreSQL broker_flow_summary / detail')
    parser.add_argument('--force', action='store_true', help='重抓今日已存在的 Top15 資料')
    parser.add_argument('--dsn', default='', help='PostgreSQL 連線字串')
    args = parser.parse_args()
    if not args.stocks and not args.candidates:
        parser.error('請提供股票代號或加上 --candidates')

    sys.path.insert(0, str(BACKEND))
    from dotenv import load_dotenv
    load_dotenv(BACKEND / '.env')
    if args.dsn:
        import os
        from app import config, db
        config.DATABASE_URL = db.DATABASE_URL = os.environ['DATABASE_URL'] = args.dsn
    from app import db

    if args.candidates:
        latest_d = db.query("SELECT max(trade_date) AS d FROM price_daily")[0]['d']
        stocks = candidate_stocks(db, latest_d, limit=args.limit)
        print(f'{latest_d} 候選與自選股 Top15 分點：共 {len(stocks)} 檔', flush=True)
        report = fetch_and_persist(stocks, save_db=True, skip_existing=not args.force)
        print(f"完成：新增 {report['fetched']} 檔、既有 {report['skipped_existing']} 檔、失敗 {report['failed']} 檔")
        return 0

    stocks = list(dict.fromkeys(args.stocks))
    if not all(re.fullmatch(r'[0-9]{4,6}[A-Z]?', sid) for sid in stocks):
        parser.error('股票代號格式不符')
    report = fetch_and_persist(stocks, save_db=args.save_db, skip_existing=not args.force)
    print(f"通過核對 {report['fetched']}/{len(stocks)} 檔")
    return int(report['fetched'] + report['skipped_existing'] != len(stocks))


if __name__ == '__main__':
    sys.exit(main())
