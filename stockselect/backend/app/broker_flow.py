"""官方完整券商日報匯入與可追溯的分點統計，非投資人身分辨識。"""
import csv
from contextlib import closing
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3

ROOT = Path(__file__).resolve().parents[1] / '.local' / 'broker_flow'
LABELS = {'broker_accumulation': '主力吃貨跡象：Top15差額正、家數差負（實驗）',
          'broker_no_distribution': '避開主力倒貨：排除Top15差額負且家數差正（實驗）'}
SOURCES = {'twse': 'https://bsr.twse.com.tw/bshtm/bsWelcome.aspx',
           'tpex': 'https://www.tpex.org.tw/zh-tw/mainboard/trading/info/brokerBS.html'}


def parse_csv(text, sid, day):
    """TWSE／TPEx CSV 的序、證券商、成交單價、買進股數、賣出股數，可左右併排。"""
    day = date.fromisoformat(str(day))
    if not re.fullmatch(r'\d{4,6}[A-Z]?',sid):
        raise ValueError('股票代號格式不符')
    if day > date.today():
        raise ValueError('資料日期不可在未來')
    for match in re.finditer(r'(?:交易日期|資料日期)[^\d\n]*(\d{7,8})(?!\d)', text):
        stamp=match[1]
        y=int(stamp[:-4]); m=int(stamp[-4:-2]); d=int(stamp[-2:])
        if date(y+1911 if len(stamp)==7 else y,m,d)!=day:
            raise ValueError('檔案日期與指定日期不符')
    # 若檔案包含日期／股票標頭，必須與畫面指定值相符。
    for match in re.finditer(r'(?:交易日期|資料日期)\s*[,：:]\s*["\s]*(\d{3,4})[/-](\d{1,2})[/-](\d{1,2})', text):
        y,m,d = map(int, match.groups())
        if date(y+1911 if y<1911 else y,m,d) != day:
            raise ValueError('檔案日期與指定日期不符')
    for match in re.finditer(r'(?:證券代碼|證券代號|股票代號)\s*[,：:]\s*["\s]*(\d{4,6}[A-Z]?)', text):
        if match[1] != sid:
            raise ValueError('檔案股票代號與指定代號不符')
    offsets = []
    brokers, seen = {}, set()
    for row in csv.reader(io.StringIO(text.lstrip('\ufeff'))):
        cells = [v.strip() for v in row]
        if '證券商' in cells and '買進股數' in cells and '賣出股數' in cells:
            offsets = [i for i in range(len(cells)-4) if cells[i] in ('序','序號')
                       and cells[i+1] == '證券商' and cells[i+3:i+5] == ['買進股數','賣出股數']]
            if not offsets:
                raise ValueError('CSV欄位順序不符，請使用官方完整買賣日報表（股數）')
            continue
        if not offsets:
            continue
        for off in offsets:
            block = cells[off:off+5]
            if not block or not block[0]:
                continue
            if len(block)!=5 or not block[0].isdigit():
                raise ValueError('CSV資料列不完整或格式不符')
            seq, broker, price, buy, sell = block
            if seq in seen:
                raise ValueError('CSV序號重複，拒絕重複加總')
            seen.add(seq)
            try:
                price, buy, sell = (Decimal(v.replace(',','')) for v in (price,buy,sell))
                if not all(v.is_finite() and v >= 0 for v in (price,buy,sell)) or price<=0 \
                        or buy != buy.to_integral_value() or sell != sell.to_integral_value():
                    raise InvalidOperation
            except InvalidOperation:
                raise ValueError('價格／買賣股數無效') from None
            code = re.match(r'^([0-9A-Za-z]{4})',broker)
            if not code:
                raise ValueError('缺少四碼券商分點代號，請匯入官方原始CSV')
            key = code[1]  # 大小寫分點代號不可合併。
            record = brokers.setdefault(key, {'broker_id':key,'name':broker,'buy':0,'sell':0})
            record['buy'] += int(buy)
            record['sell'] += int(sell)
    if not brokers:
        raise ValueError('沒有完整分點資料，排行摘要／截圖無法當作完整日報')
    buy = sum(r['buy'] for r in brokers.values())
    sell = sum(r['sell'] for r in brokers.values())
    if buy <= 0 or buy != sell:
        raise ValueError('全表買進與賣出總股數不相等或為0，可能是不完整檔案')
    for r in brokers.values():
        r['net'] = r['buy']-r['sell']
    positives=sorted((r for r in brokers.values() if r['net']>0),key=lambda r:r['net'],reverse=True)
    negatives=sorted((r for r in brokers.values() if r['net']<0),key=lambda r:r['net'])
    top_buy=sum(r['net'] for r in positives[:15])
    top_sell=-sum(r['net'] for r in negatives[:15])
    net=top_buy-top_sell
    diff=len(positives)-len(negatives)
    signal='accumulation' if net>0 and diff<0 else 'distribution' if net<0 and diff>0 else 'neutral'
    return {'stock_id':sid,'trade_date':str(day),'signal':signal,'buy_volume':buy,'sell_volume':sell,
            'branch_count':len(brokers),'buy_branches':len(positives),'sell_branches':len(negatives),
            'branch_diff':diff,'top15_buy_net_shares':top_buy,'top15_sell_net_shares':top_sell,
            'top15_net_shares':net,'top_buyers':positives[:5],'top_sellers':negatives[:5]}


def save(text, sid, day, market, price_volume, directory=ROOT):
    data=parse_csv(text,sid,day)
    volume=float(price_volume or 0)
    if volume<=0 or not .95 <= data['buy_volume']/volume <= 1.05:
        raise ValueError('分點總股數與當日行情成交股數差異超過5%，請核對日期／股票／交易範圍')
    data.update(source_url=SOURCES[market],market=market,observed_at=datetime.now(timezone.utc).isoformat(),
                volume_coverage_pct=round(data['buy_volume']/volume*100,2),
                concentration_pct=round(data['top15_net_shares']/data['buy_volume']*100,4))
    digest=hashlib.sha256(text.encode('utf8')).hexdigest()
    directory=Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(directory/'imports.sqlite3')) as conn, conn:
        conn.execute('CREATE TABLE IF NOT EXISTS imports(stock_id TEXT,trade_date TEXT,digest TEXT,observed_at TEXT,payload TEXT,PRIMARY KEY(stock_id,trade_date,digest))')
        previous=conn.execute('SELECT payload FROM imports WHERE stock_id=? AND trade_date=? AND digest=?',(sid,str(day),digest)).fetchone()
        if previous:
            return {**json.loads(previous[0]),'reused':True}
        (directory/f'{sid}-{day}-{digest}.csv').write_text(text,encoding='utf8')
        conn.execute('INSERT INTO imports VALUES(?,?,?,?,?)',(sid,str(day),digest,data['observed_at'],json.dumps(data,ensure_ascii=False)))
    return data


def latest(ids, as_of, directory=ROOT):
    path=Path(directory)/'imports.sqlite3'
    if not path.exists() or not ids:
        return {}
    with closing(sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro',uri=True)) as conn:
        rows=conn.execute('SELECT stock_id,payload FROM imports WHERE trade_date<=? AND stock_id IN ('+
            ','.join('?' for _ in ids)+') ORDER BY trade_date,observed_at',(str(as_of),*ids)).fetchall()
    return {sid:json.loads(raw) for sid,raw in rows}


def attach_scan(scan):
    data=latest([r['stock_id'] for r in scan.get('items',[])],scan.get('as_of'))
    return {**scan,'items':[{**r,'broker_flow':data.get(r['stock_id']),'broker_as_of':scan.get('as_of')} for r in scan.get('items',[])]}


def check(item, code, as_of):
    data=item.get('broker_flow') or {}
    if not data or data['trade_date']!=str(as_of):
        return {'passed':False,'reason':'沒有與行情日一致的完整分點資料；請匯入官方CSV'}
    passed=data['signal']=='accumulation' if code=='broker_accumulation' else data['signal']!='distribution'
    return {'passed':passed,'reason':f"{data['trade_date']} Top15差額 {data['top15_net_shares']/1000:+.2f} 張，家數差 {data['branch_diff']:+d}；完整 {data['branch_count']} 分點，人工匯入"}
