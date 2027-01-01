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


def retry_history(cache, active, day):
    """退出候選後兩週內只回補原本缺日，不新增追蹤，不用最新分點回填舊日期。"""
    pending = {}
    for sid, row in cache.items():
        if sid in active or not row.get('missing') or not row.get('requested_day'):
            continue
        requested = date.fromisoformat(row['requested_day'])
        if 0 < (day - requested).days <= 14:
            pending[sid] = requested
    return pending


def import_legacy(path, main_cost, day):
    """唯讀轉入舊淨張數，不信任舊成本，原始檔保留。"""
    from contextlib import closing
    import json
    from pathlib import Path
    import sqlite3

    uri = Path(path).resolve().as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        for sid, summary, points in conn.execute('SELECT sid,summary,points FROM estimates'):
            chart = {p['date']: (p['close'], p['net']) for p in json.loads(points)}
            if chart:
                bars = main_cost.store.price_bars(sid, day, min(chart))
                main_cost.save_chart(sid, chart, bars, source='legacy')
                main_cost.rebuild(sid, day, tracked=bool(json.loads(summary).get('tracked')))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--date', type=date.fromisoformat)
    parser.add_argument('--dsn', default='')
    parser.add_argument('--stocks', nargs='+', help='指定單次更新代號')
    parser.add_argument('--force', action='store_true', help='重抓當日已更新的股票')
    parser.add_argument('--offline', action='store_true', help='僅用 PostgreSQL 已存資料重算')
    parser.add_argument('--import-sqlite', metavar='PATH', help='唯讀轉入舊主力快取後結束')
    args = parser.parse_args()
    if args.dsn:
        os.environ['DATABASE_URL'] = args.dsn
    from app import db
    from app.services import main_cost
    from fetch_broker_rankings import RankingPending
    from app.services.notification_calendar import closed_reason
    latest = db.query('SELECT max(trade_date) AS d FROM price_daily')[0]['d']
    day = args.date or latest
    if day != latest:
        if day > latest and closed_reason(day):
            print(f'{day} 休市，略過成本更新')
            return 0
        raise ValueError('行情日與要求的日期不符，略過更新')
    main_cost.store.ensure()
    if args.import_sqlite:
        import_legacy(args.import_sqlite, main_cost, day)
        return 0
    cache = main_cost.read()
    ids = args.stocks or targets(db, day) + [sid for sid, row in cache.items() if row.get('tracked')]
    valid = {r['stock_id'] for r in db.query("""SELECT stock_id FROM stock JOIN price_daily USING(stock_id)
        WHERE trade_date=%(d)s AND volume>0 AND security_type='stock' AND stock_id=ANY(%(ids)s)""",
        {'d': day, 'ids': ids})}
    todo = [sid for sid in dict.fromkeys(ids) if sid in valid and re.fullmatch(r'[0-9]{4,6}[A-Z]?', sid)
            and (args.offline or args.force or args.stocks or cache.get(sid, {}).get('date') != str(day)
                 or cache[sid].get('missing'))]
    print(f'{day} 主力成本：符合更新範圍 {len(valid)} 檔，需處理 {len(todo)} 檔', flush=True)
    if args.stocks and set(ids) - valid:
        print('無可用行情：', sorted(set(ids) - valid))
    pending = {} if args.stocks else retry_history(cache, valid, day)
    done = failures = waiting = late = healed = history_errors = 0
    stopped = False
    for i, sid in enumerate([*todo, *pending]):
        if i and not args.offline:
            time.sleep(1.5)
        try:
            requested = pending.get(sid, day)
            row = main_cost.update(sid, requested, tracked=bool(args.stocks), offline=args.offline,
                                   force=args.force, history_only=sid in pending)
            for warning in row.get('warnings', []):
                print(f'{sid} {warning}', flush=True)
            if 'history_error' in row:
                print(f"{sid} 歷史未補齊：{row['history_error']}", flush=True)
                history_errors += 1
            failures = 0
            if sid in pending:
                healed += not row.get('missing') and row['date'] == str(requested)
                continue
            if row['date'] != str(day):
                late += 1
                print(f"{sid} 有效資料僅至 {row['date']}，本日未更新", flush=True)
                continue
            done += 1
            waiting += bool(row.get('missing'))
            print(f"{sid} {row['days']} 日，{row.get('reason') or row['cost']}", flush=True)
        except RankingPending as exc:
            late += 1
            failures = 0
            print(f'{sid} 待公布：{exc}', flush=True)
        except (OSError, ValueError, ArithmeticError) as exc:
            failures += 1
            print(f'{sid} 未更新：{exc}', flush=True)
            if not args.offline and ((isinstance(exc, HTTPError) and exc.code in (401, 403, 429)) or failures >= 5):
                print('來源拒絕請求或連續失敗，停止本輪，保留既有資料')
                stopped = True
                break
    lost = len(todo) - done
    print(f'主力成本更新 {done}/{len(todo)} 檔，當日既有 {len(valid)-len(todo)} 檔')
    if waiting:
        print(f'其中 {waiting} 檔缺前幾個交易日，當日數字已存，來源公布後下次自動補上')
    if late:
        print(f'{late} 檔當日尚無有效資料，未計入更新成功')
    if pending:
        print(f'已退出候選清單的歷史缺口補齊 {healed}/{len(pending)} 檔')
    if history_errors:
        print(f'歷史來源連線或解析失敗 {history_errors} 檔')
    if args.stocks:
        return int(bool(lost or history_errors or set(ids) - valid))
    # 每個交易日約有零到兩檔因均價或收盤價核對不過而略過，不算工作失敗。提早停止或超過 5% 才是來源有問題。
    return int(stopped or lost > len(valid) * .05 or history_errors > (len(todo) + len(pending)) * .05)


if __name__ == '__main__':
    sys.exit(main())
