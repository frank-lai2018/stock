"""每日 Top15 淨額的長倉 FIFO 試算。只保存市場資料，不寫策略快照。

歷史取自 CMoney 圖表，但它常晚一、兩個交易日才公布。之後的日期改用 nStock 前 15 大分點合計，
兩邊定義相同（2026-12-18、12-21 核對 48 檔，張數全部一致）。nStock 只提供最新一日，所以每晚都要存。
"""
from collections import deque
from contextlib import closing
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import re
import sqlite3
from urllib.request import urlopen

from . import db

PATH = Path(__file__).resolve().parents[1] / '.local/main_cost.sqlite3'
SOURCE = 'https://www.cmoney.tw/forum/stock/{}?s=main-force'
LABELS = {
    'main_cost_near': '接近主力成本（收盤距離 ±5% 內）',
    'main_cost_above': '收盤站上主力成本',
    'main_cost_cross': '今日向上突破主力成本',
    'main_cost_rising': '主力成本高於 5 個交易日前',
}
MIN_DAYS = 20
TAIPEI = timezone(timedelta(hours=8))


def parse_chart(body, sid):
    """讀公開圖表，僅接受數值或參數引用，絕不執行網站腳本。核對畫面明細。"""
    if not re.search(r'<title>[^<]*\(' + re.escape(sid) + r'\)主力進出', body):
        raise ValueError('股票代號或來源頁面不符')
    script = body.partition('window.__NUXT__=')[2].partition('</script>')[0].strip()
    header = re.match(r'\(function\(([\w$,]+)\)', script)
    if not header or not script.endswith('));'):
        raise ValueError('找不到主力圖表')
    args = script[:-3].rpartition('}(')[2]
    values = re.findall(r'"(?:[^"\\]|\\.)*"|[^,"]+', args)
    if ','.join(values) != args:
        raise ValueError('圖表參數格式異常')
    refs = dict(zip(header[1].split(','), values, strict=True))
    series = script.partition('netBuySells:[')[2].partition(']')[0]
    triples = re.findall(r'\{timestamp:([^,]+),price:([^,]+),num:([^}]+)\}', series)
    if not 10 <= len(triples) <= 500 or len(triples) != series.count('timestamp'):
        raise ValueError('主力圖表缺漏')
    result = {}
    for triple in triples:
        ts, price, net = [refs.get(v, v) for v in triple]
        if price == 'NaN' and net == '0':
            continue  # 無行情日，後續按交易日曆斷開
        if not (re.fullmatch(r'\d{13}', ts) and re.fullmatch(r'\d*\.?\d+', price)
                and re.fullmatch(r'-?\d+', net)):
            raise ValueError('主力資料欄位異常')
        day = datetime.fromtimestamp(int(ts) / 1000, TAIPEI).date().isoformat()
        if result and day <= next(reversed(result)):
            raise ValueError('主力資料日期重複或順序異常')
        result[day] = [float(price), int(net)]
    tables = re.findall(r'<table\b.*?</table>', body, re.S)
    table = next((t for t in tables if '家數差' in t and '買賣超' in t), '')
    rows = re.findall(r'<tr\b[^>]*>(.*?)</tr>', table, re.S)
    detail = [[re.sub('<[^>]+>', '', v).strip().replace(',', '')
               for v in re.findall('<td[^>]*>(.*?)</td>', row, re.S)] for row in rows if '<td' in row]
    if len(detail) < 10 or len(result) < 10:
        raise ValueError('缺少十日交叉核對表')
    for row, day in zip(detail[:10], reversed(result)):
        if (len(row) < 3 or row[0].replace('/', '-') != day
                or [float(row[1]), int(row[2])] != result[day]):
            raise ValueError('圖表與十日明細不符')
    return result


def fifo(days):
    """每筆為日期、原始收盤、淨張數、成交均價、是否重新起算。缺日、股數變動不跨段。"""
    lots = deque()
    qty = age = 0
    amount = Decimal(0)
    points = []
    for day, close, net, price, reset in days:
        if reset:
            lots.clear()
            qty = age = 0
            amount = Decimal(0)
        age += 1
        if net > 0:
            lots.append([net, price])
            qty += net
            amount += price * net
        remaining = max(-net, 0)
        while remaining and lots:
            take = min(remaining, lots[0][0])
            lots[0][0] -= take
            qty -= take
            amount -= lots[0][1] * take
            remaining -= take
            if not lots[0][0]:
                lots.popleft()
        cost = float((amount / qty).quantize(Decimal('0.000001'), rounding=ROUND_HALF_UP)) if qty else None
        points.append(dict(date=day, close=close, net=net, days=age, cost=cost, lots=qty,
                           excess_sell=remaining))
    return points


def short_reason(point):
    """連續日數不足的原因。來源尚未公布的缺日，之後會自動補上，不必重新累積。"""
    if point.get('missing'):
        return f"來源尚缺 {'、'.join(point['missing'])}，補上後自動接續"
    return f"連續資料 {point['days']}/{MIN_DAYS} 日"


def summarize(points):
    last = points[-1]
    data = dict(last, start=points[-last['days']]['date'])
    if last['days'] < MIN_DAYS:
        data.update(cost=None, reason=short_reason(last))
    elif not last['cost']:
        data['reason'] = '模擬部位已歸零'
    else:
        data['gap_pct'] = round((last['close'] / last['cost'] - 1) * 100, 4)
        # 需連續有估值，不能把空倉後首次建倉視為突破或成本上升。
        for n in (1, 5):
            if last['days'] >= MIN_DAYS + n and all(x['cost'] for x in points[-n-1:]):
                data[f'prev{n}'] = points[-n-1]['cost']
                if n == 1:
                    data['prev_close'] = points[-2]['close']
    return data


def read(ids=None, history=False, path=PATH):
    if not path.exists() or ids == []:
        return {}
    column = 'points' if history else 'summary'
    sql = f'SELECT sid,{column} FROM estimates'
    if ids is not None:
        sql += ' WHERE sid IN (' + ','.join('?' for _ in ids) + ')'
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='estimates'").fetchone():
            return {}
        return {sid: json.loads(raw) for sid, raw in conn.execute(sql, ids or [])}


def write(sid, points, path=PATH, *, tracked=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    summary = summarize(points)
    summary.update(observed_at=datetime.now(timezone.utc).isoformat(), source=SOURCE.format(sid))
    with closing(sqlite3.connect(path, timeout=10)) as conn, conn:
        conn.execute('CREATE TABLE IF NOT EXISTS estimates(sid TEXT PRIMARY KEY,day TEXT,summary TEXT,points TEXT)')
        conn.execute('BEGIN IMMEDIATE')
        old = conn.execute('SELECT summary FROM estimates WHERE sid=?', (sid,)).fetchone()
        summary['tracked'] = tracked or bool(old and json.loads(old[0]).get('tracked'))
        conn.execute('INSERT INTO estimates VALUES(?,?,?,?) ON CONFLICT(sid) DO UPDATE SET '
                     'day=excluded.day,summary=excluded.summary,points=excluded.points '
                     'WHERE excluded.day>=estimates.day',
                     (sid, summary['date'], json.dumps(summary), json.dumps(points)))
    return summary


def reconcile(series, bars, actions):
    days = []
    reset = True
    for bar in bars:
        day = str(bar['trade_date'])
        if day not in series or not bar['volume'] or not bar['close']:
            reset = True
            continue
        close, net = series[day]
        if abs(float(bar['close']) - close) > .005 or close <= 0:
            raise ValueError(f'{day} 行情收盤價不符')
        # 只有建倉才使用成交均價。買超日價格不可信時不填假價，從下一交易日重建。
        avg = Decimal(0)
        if net > 0:
            avg = Decimal(bar['amount'] or 0) / Decimal(bar['volume'])
            if not (avg > 0 and bar['low'] and bar['high']
                    and float(bar['low']) - .01 <= float(avg) <= float(bar['high']) + .01):
                reset = True
                continue
        days.append((day, close, net, avg, reset or day in actions))
        reset = False
    if not days or days[-1][0] != max(series):
        raise ValueError('最新行情不完整')
    return fifo(days)


def saved_net(sid, start, end):
    """broker_rankings 已存的同一份合計。可省去重複連線，也能補前幾日。"""
    if not db.query("SELECT to_regclass('public.broker_flow_summary') AS t")[0]['t']:
        return {}
    return {str(r['trade_date']): r['net'] // 1000 for r in db.query("""
        SELECT trade_date, top15_net_shares AS net FROM broker_flow_summary WHERE stock_id=%(id)s
        AND source='nstock_top15' AND trade_date BETWEEN %(start)s AND %(end)s""",
        {'id': sid, 'start': start, 'end': end})}


def latest_net(sid, day, close):
    import fetch_broker_rankings as rankings  # 專案根目錄，config 已加入匯入路徑
    with urlopen(rankings.URL.format(sid), timeout=15) as resp:
        return rankings.net_lots(resp.read(2_000_000).decode('utf8'), sid, day, close)


def update(sid, day, path=PATH, *, tracked=False):
    """前一交易日已有資料時只抓當日；否則先向 CMoney 補歷史。兩邊都沒有的日期記在 missing，下次再補。"""
    if not re.fullmatch(r'[0-9]{4,6}[A-Z]?', sid):
        raise ValueError('代號格式異常')
    day = str(day)
    past = read([sid], history=True, path=path).get(sid, [])
    series = {p['date']: [p['close'], p['net']] for p in past}
    published = str(db.query('SELECT max(trade_date) AS d FROM market_index WHERE trade_date<%(day)s',
                             {'day': day})[0]['d'])
    if not past or past[-1]['date'] != published or past[-1].get('missing'):
        with urlopen(SOURCE.format(sid), timeout=15) as resp:
            fresh = parse_chart(resp.read(3_000_000).decode('utf8'), sid)
        published = max(fresh)
        series = {d: v for d, v in series.items() if not min(fresh) <= d <= published}
        series.update((d, v) for d, v in fresh.items() if d <= day)
    params = {'id': sid, 'start': min(series), 'end': day}
    bars = db.query("""
        SELECT d.trade_date, p.close, p.high, p.low, p.amount, p.volume
        FROM (SELECT DISTINCT trade_date FROM market_index WHERE trade_date BETWEEN %(start)s AND %(end)s) d
        LEFT JOIN price_daily p ON p.stock_id=%(id)s AND p.trade_date=d.trade_date ORDER BY d.trade_date
    """, params)
    if not bars or str(bars[-1]['trade_date']) != day or not bars[-1]['close']:
        raise ValueError('最新行情不完整')
    absent = {str(b['trade_date']): b for b in bars
              if b['volume'] and b['close'] and str(b['trade_date']) > published and str(b['trade_date']) not in series}
    saved = saved_net(sid, min(absent), day) if absent else {}
    missing = []
    for d, bar in absent.items():
        if d not in saved and d != day:
            missing.append(d)
            continue
        net = saved[d] if d in saved else latest_net(sid, bar['trade_date'], bar['close'])
        series[d] = [float(bar['close']), net]
    actions = db.query("""SELECT action_date FROM corp_action WHERE stock_id=%(id)s
        AND action_date BETWEEN %(start)s AND %(end)s AND share_ratio IS DISTINCT FROM 1""", params)
    points = reconcile(series, bars, {str(a['action_date']) for a in actions})
    if missing:
        points[-1]['missing'] = missing
    return write(sid, points, path, tracked=tracked)


def add_to_chart(sid, rows):
    """使用每根日／週／月 K 最後交易日的估值。還原 K 線按同日收盤比率換算。"""
    if not rows:
        return rows
    points = read([sid], history=True).get(sid, [])
    by_day = {p['date']: p for p in points}
    reason = '尚未取得主力資料'
    for row in rows:
        day = str(row.pop('last_day', row['trade_date']))
        raw = row.pop('raw_price')
        point = by_day.get(day)
        row['main_cost'] = None
        if not point:
            reason = f"主力資料僅至 {points[-1]['date']}" if points else '尚未取得主力資料'
        elif not raw or not row['close'] or abs(float(raw) - point['close']) > .005:
            reason = '收盤價不符，請更新主力資料'
        elif point['days'] < MIN_DAYS:
            reason = short_reason(point)
        elif not point['cost']:
            reason = '模擬部位已歸零'
        else:
            row['main_cost'] = round(point['cost'] * float(row['close']) / float(raw), 6)
            reason = None
    rows[-1]['cost_info'] = {'date': day, 'days': point['days'] if point else None,
                            'reason': reason, 'source': SOURCE.format(sid)}
    return rows


def attach_scan(scan):
    items = scan.get('items', [])
    estimates = read([r['stock_id'] for r in items])
    out = []
    for item in items:
        data = estimates.get(item['stock_id'])
        if not data:
            data = {'reason': '尚未取得主力資料'}
        elif data['date'] != str(scan.get('as_of')):
            data = {'reason': f"主力資料僅至 {data['date']}，與行情日不符"}
        elif abs(float(item.get('raw_close') or 0) - data['close']) > .005:
            data = {'reason': '收盤價不符，請更新主力資料'}
        out.append({**item, 'main_cost': data})
    return {**scan, 'items': out}


def check(data, code):
    if not data or not data.get('cost'):
        return {'passed': False, 'reason': (data or {}).get('reason') or '缺主力成本資料'}
    cost, close = data['cost'], data['close']
    reason = f"估計成本 {cost:.2f} 元，收盤乖離 {data['gap_pct']:+.2f}%"
    if code == 'main_cost_near':
        ok = abs(close - cost) <= cost * .05 + 1e-9
    elif code == 'main_cost_above':
        ok = close > cost
    elif code == 'main_cost_cross':
        ok = bool(data.get('prev1') and data['prev_close'] <= data['prev1'] and close > cost)
        reason += f"，前日成本 {data['prev1']:.2f}" if data.get('prev1') else '，前日無估值'
    else:
        ok = bool(data.get('prev5') and cost > data['prev5'])
        reason += f"，5 日前成本 {data['prev5']:.2f}" if data.get('prev5') else '，缺連續 6 日估值'
    return {'passed': ok, 'reason': reason}
