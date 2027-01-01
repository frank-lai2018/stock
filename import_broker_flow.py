"""匯入免費官方分點CSV（單檔指定或一鍵掃描收件資料夾），無需API金鑰。

用法：
  # 一鍵掃描收件資料夾（預設讀 BROKER_INBOX_DIR，沒設定就是 <資料根目錄>\\BrokerInbox）
  python import_broker_flow.py --scan-inbox
  python import_broker_flow.py --scan-inbox --inbox-dir "D:\\BrokerInbox" --dsn "postgresql://..."

  # 單檔手動指定（保留相容）
  python import_broker_flow.py 2330.csv --stock 2330 --date 2026-12-18 --market twse
"""
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'stockselect/backend'))
from dotenv import load_dotenv
load_dotenv(ROOT / 'stockselect/backend/.env')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', nargs='?', type=Path)
    parser.add_argument('--scan-inbox', action='store_true', help='掃描收件資料夾內所有官方CSV自動辨識入庫並歸檔')
    parser.add_argument('--inbox-dir', default='', help='自訂收件資料夾（預設讀 BROKER_INBOX_DIR）')
    parser.add_argument('--dsn', default='', help='PostgreSQL 連線字串')
    parser.add_argument('--stock')
    parser.add_argument('--date')
    parser.add_argument('--market', choices=['twse', 'tpex'])
    args = parser.parse_args()

    from app import config, db
    from app.services import broker_flow
    if args.dsn:
        config.DATABASE_URL = db.DATABASE_URL = os.environ['DATABASE_URL'] = args.dsn

    if args.scan_inbox:
        report = broker_flow.scan_inbox(args.inbox_dir or None)
        print(
            f"=== 分點收件夾掃描 ({report['inbox_dir']})｜共 {report['total']} 檔："
            f"入庫 {report['imported']}、重複同步 {report['reused']}、待行情 {report['waiting_price']}、失敗 {report['failed']} ==="
        )
        for item in report['results']:
            prefix = f"{item.get('stock_id', '')} {item.get('trade_date', '')}".strip()
            print(f"  [{item['status']}] {item['file']} {prefix} → {item['message']}")
        return int(report['failed'] > 0)

    if not args.csv:
        parser.error('請指定 CSV 檔案路徑或加上 --scan-inbox')

    raw = args.csv.read_bytes()
    if args.stock and args.date and args.market:
        text = broker_flow.decode_csv_bytes(raw)
        rows = db.query(
            'SELECT p.volume,s.market FROM price_daily p JOIN stock s USING(stock_id) WHERE stock_id=%(s)s AND trade_date=%(d)s',
            {'s': args.stock, 'd': args.date},
        )
        if not rows or ('上櫃' in str(rows[0]['market'])) != (args.market == 'tpex'):
            raise ValueError('找不到股票／日期行情或市場不符')
        data = broker_flow.save(text, args.stock, args.date, args.market, rows[0]['volume'])
    else:
        data = broker_flow.import_auto(raw, args.csv.name, explicit_stock=args.stock, explicit_date=args.date)
    print(
        f"{data['stock_id']} {data['trade_date']}：{data['branch_count']} 分點，"
        f"Top15差額 {data['top15_net_shares']/1000:+.2f} 張，家數差 {data['branch_diff']:+d}，"
        f"隔日沖買超 {data.get('daytrade_buy_pct', 0):.1f}%，{data['signal']}"
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
