"""匯入免費官方分點CSV，無需API金鑰。使用者須先自行完成官方驗證碼下載。"""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'stockselect/backend'))
from dotenv import load_dotenv
load_dotenv(ROOT/'stockselect/backend/.env')
from app import broker_flow, db


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv',type=Path)
    parser.add_argument('--stock',required=True)
    parser.add_argument('--date',required=True)
    parser.add_argument('--market',required=True,choices=['twse','tpex'])
    args=parser.parse_args()
    raw=args.csv.read_bytes()
    try: text=raw.decode('utf-8-sig')
    except UnicodeDecodeError: text=raw.decode('cp950')
    rows=db.query('SELECT p.volume,s.market FROM price_daily p JOIN stock s USING(stock_id) WHERE stock_id=%(s)s AND trade_date=%(d)s',{'s':args.stock,'d':args.date})
    if not rows or ('上櫃' in str(rows[0]['market'])) != (args.market=='tpex'):
        raise ValueError('找不到股票／日期行情或市場不符')
    data=broker_flow.save(text,args.stock,args.date,args.market,rows[0]['volume'])
    print(f"{args.stock} {args.date}：{data['branch_count']} 分點，Top15差額 {data['top15_net_shares']/1000:+.2f} 張，家數差 {data['branch_diff']:+d}，{data['signal']}")


if __name__=='__main__':
    main()
