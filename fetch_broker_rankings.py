"""按代號收集 nStock 最近一日的分點排行，僅供本機核對，與官方完整日報分開。"""
import argparse
import csv
from datetime import datetime, timezone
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


def parse(html, sid, day, close):
    """僅接受兩側各 15 筆且能核對本機行情與來源合計的當日排行。"""
    price, pairs, updated, totals = _page_data(html)
    if price['股票代號'] != sid or price['最近交易日期'] != str(day) or updated != day.strftime('%m/%d'):
        raise ValueError('股票、行情日或分點更新日不符')
    if number(price['當盤成交價'], r'\d+(?:\.\d+)?') != Decimal(str(close)) or not close:
        raise ValueError('與本機收盤價不符')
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stocks', nargs='+', help='上市或上櫃股票代號，空格分隔')
    stocks = list(dict.fromkeys(parser.parse_args().stocks))
    if not all(re.fullmatch(r'[0-9]{4,6}[A-Z]?', sid) for sid in stocks):
        parser.error('股票代號格式不符')
    sys.path.insert(0, str(BACKEND))
    from dotenv import load_dotenv
    load_dotenv(BACKEND / '.env')
    from app import db
    prices = db.query("""SELECT stock_id, trade_date, close FROM price_daily
        WHERE trade_date = (SELECT max(trade_date) FROM price_daily)
        AND stock_id = ANY(%(ids)s) AND volume > 0""", {'ids': stocks})
    by_id = {r['stock_id']: r for r in prices}
    success = 0
    for i, sid in enumerate(stocks):
        if sid not in by_id:
            print(f'{sid} 缺最新交易日行情，略過')
            continue
        if i:
            time.sleep(2)
        try:
            with urlopen(URL.format(sid), timeout=15) as response:
                html = response.read(2_000_000).decode('utf8')
            data = parse(html, sid, by_id[sid]['trade_date'], by_id[sid]['close'])
            path = save(data)
            print(f'{sid} {len(data)} 筆排行 {path}')
            success += 1
        except HTTPError as exc:
            print(f'{sid} HTTP {exc.code}')
            if exc.code in (401, 403, 429):
                break
        except (OSError, KeyError, ValueError, TypeError, IndexError) as exc:
            print(f'{sid} 未保存：{exc}')
    print(f'通過核對 {success}/{len(stocks)} 檔')
    return int(success != len(stocks))


if __name__ == '__main__':
    sys.exit(main())
