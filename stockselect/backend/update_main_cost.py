"""盤後更新當天決策候選、自選股與手動追蹤的主力成本。"""
import argparse
from datetime import date
import os
import re
import sys
import time
from urllib.error import HTTPError


def targets(db, day):
    scan = db.query("""SELECT scan FROM decision_scan_snapshot
        WHERE observed_date=%(day)s AND min_amt=20000000 ORDER BY created_at DESC LIMIT 1""", {'day': day})
    if not scan:
        raise ValueError('缺少當日決策掃描，請先更新快照')
    ids = [r['stock_id'] for r in scan[0]['scan']['items']]
    if db.query("SELECT to_regclass('public.watchlist_item') AS t")[0]['t']:
        ids.extend(r['stock_id'] for r in db.query('SELECT DISTINCT stock_id FROM watchlist_item'))
    return ids


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--date', type=date.fromisoformat)
    parser.add_argument('--dsn', default='')
    parser.add_argument('--stocks', nargs='+', help='指定單次更新代號')
    parser.add_argument('--force', action='store_true', help='重抓當日已更新的股票')
    args = parser.parse_args()
    if args.dsn:
        os.environ['DATABASE_URL'] = args.dsn
    from app import db, main_cost
    from app.notification_calendar import closed_reason
    latest = db.query('SELECT max(trade_date) AS d FROM price_daily')[0]['d']
    day = args.date or latest
    if day != latest:
        if day > latest and closed_reason(day):
            print(f'{day} 休市，略過成本更新')
            return 0
        raise ValueError('行情日與要求的日期不符，略過更新')
    cache = main_cost.read()
    ids = args.stocks or targets(db, day) + [sid for sid, row in cache.items() if row.get('tracked')]
    valid = {r['stock_id'] for r in db.query("""SELECT stock_id FROM stock JOIN price_daily USING(stock_id)
        WHERE trade_date=%(d)s AND volume>0 AND security_type='stock' AND stock_id=ANY(%(ids)s)""",
        {'d': day, 'ids': ids})}
    todo = [sid for sid in dict.fromkeys(ids) if sid in valid and re.fullmatch(r'[0-9]{4,6}[A-Z]?', sid)
            and (args.force or cache.get(sid, {}).get('date') != str(day) or cache[sid].get('missing'))]
    print(f'{day} 主力成本：符合更新範圍 {len(valid)} 檔，需抓取 {len(todo)} 檔', flush=True)
    if args.stocks and set(ids) - valid:
        print('無可用行情：', sorted(set(ids) - valid))
    done = failures = waiting = 0
    stopped = False
    for i, sid in enumerate(todo):
        if i:
            time.sleep(1.5)
        try:
            row = main_cost.update(sid, day, tracked=bool(args.stocks))
            done += 1
            failures = 0
            waiting += bool(row.get('missing'))
            print(f"{sid} {row['days']} 日，{row.get('reason') or row['cost']}", flush=True)
        except (OSError, ValueError, ArithmeticError) as exc:
            failures += 1
            print(f'{sid} 未更新：{exc}', flush=True)
            if (isinstance(exc, HTTPError) and exc.code in (401, 403, 429)) or failures >= 5:
                print('來源拒絕請求或連續失敗，停止本輪，保留既有資料')
                stopped = True
                break
    lost = len(todo) - done
    print(f'主力成本更新 {done}/{len(todo)} 檔，當日既有 {len(valid)-len(todo)} 檔')
    if waiting:
        print(f'其中 {waiting} 檔缺前幾個交易日，當日數字已存，來源公布後下次自動補上')
    if args.stocks:
        return int(bool(lost or set(ids) - valid))
    # 每個交易日約有零到兩檔因均價或收盤價核對不過而略過，不算工作失敗。提早停止或超過 5% 才是來源有問題。
    return int(stopped or lost > len(valid) * .05)


if __name__ == '__main__':
    sys.exit(main())
