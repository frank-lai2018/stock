"""每日 Top15 淨額的長倉 FIFO，原始觀測、逐日成本與最新狀態統一保存於 PostgreSQL。"""
from collections import deque
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import re
from urllib.request import urlopen

from .. import db
from ..repositories import main_cost_store as store

read = store.read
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
    chart = {}
    for triple in triples:
        ts, price, net = [refs.get(v, v) for v in triple]
        if not re.fullmatch(r'\d{13}', ts):
            raise ValueError('主力資料欄位異常')
        day = datetime.fromtimestamp(int(ts) / 1000, TAIPEI).date().isoformat()
        if chart and day <= next(reversed(chart)):
            raise ValueError('主力資料日期重複或順序異常')
        if price == 'NaN' and net == '0':
            chart[day] = None  # 保留停牌位置以核對明細，核對後再移除。
        elif re.fullmatch(r'\d*\.?\d+', price) and re.fullmatch(r'-?\d+', net):
            chart[day] = [float(price), int(net)]
        else:
            raise ValueError('主力資料欄位異常')
    result = {day: values for day, values in chart.items() if values is not None}
    tables = re.findall(r'<table\b.*?</table>', body, re.S)
    table = next((t for t in tables if '家數差' in t and '買賣超' in t), '')
    rows = re.findall(r'<tr\b[^>]*>(.*?)</tr>', table, re.S)
    detail = [[re.sub('<[^>]+>', '', v).strip().replace(',', '')
               for v in re.findall('<td[^>]*>(.*?)</td>', row, re.S)] for row in rows if '<td' in row]
    if len(detail) < 10 or len(result) < 10:
        raise ValueError('缺少十日交叉核對表')
    for row, day in zip(detail[:10], reversed(chart)):
        if len(row) < 3 or row[0].replace('/', '-') != day:
            raise ValueError('圖表與十日明細不符')
        values = None if row[1:3] == ['NaN', '0'] else [float(row[1]), int(row[2])]
        if values != chart[day]:
            raise ValueError('圖表與十日明細不符')
    return result


def fifo(days):
    """每筆為日期、原始收盤、淨股數、成交均價、是否重新起算。缺日、股數變動不跨段。"""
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


def reconcile(series, bars, actions, *, allow_partial=False):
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
    if not days or (not allow_partial and days[-1][0] != max(series)):
        raise ValueError('最新行情不完整')
    return fifo(days)


def latest_net(sid, day, close):
    import fetch_broker_rankings as rankings
    with urlopen(rankings.URL.format(sid), timeout=15) as resp:
        return rankings.net_lots(resp.read(2_000_000).decode('utf8'), sid, day, close)


def source_link(sid, source):
    if source == 'nstock_top15':
        import fetch_broker_rankings
        return fetch_broker_rankings.URL.format(sid)
    if source == 'cmoney':
        return SOURCE.format(sid)
    return None


def save_chart(sid, chart, bars, source='cmoney'):
    """逐日核對原始收盤和有量交易日。遇到未來日期或異常價不寫入，不抹掉既有資料。"""
    samples = []
    for b in bars:
        d = str(b['trade_date'])
        if d not in chart or not b['volume'] or not b['close']:
            continue
        price, lots = chart[d]
        if price > 0 and abs(float(b['close']) - price) <= .005:
            samples.append((d, source, lots * 1000, b['close']))
    if not samples:
        raise ValueError('歷史沒有可核對的交易日')
    store.save_observations(sid, samples)
    return len(samples)


def price_bars(sid, day, start=None):
    return db.query("""
        WITH dates AS (SELECT DISTINCT trade_date FROM market_index
            WHERE trade_date<=%(day)s AND (%(start)s::date IS NULL OR trade_date>=%(start)s)
            ORDER BY trade_date DESC LIMIT %(limit)s)
        SELECT d.trade_date,p.close,p.high,p.low,p.amount,p.volume FROM dates d
        LEFT JOIN price_daily p ON p.stock_id=%(id)s AND p.trade_date=d.trade_date
        ORDER BY d.trade_date
    """, {'id': sid, 'day': day, 'start': start, 'limit': 80 if start is None else None})


def rebuild(sid, day, *, tracked=False):
    """只使用 PostgreSQL 內的原始淨額重算，缺日不補零，保留最後有效交易日。"""
    raw = store.observations(sid, day)
    if not raw:
        raise ValueError('尚無可用主力資料')
    bars = price_bars(sid, day, raw[0]['trade_date'])
    by_date = {str(r['trade_date']): r for r in raw}
    series = {}
    missing = []
    for b in bars:
        d = str(b['trade_date'])
        if not b['volume'] or not b['close']:
            continue
        r = by_date.get(d)
        if not r or abs(float(r['raw_close']) - float(b['close'])) > .005:
            missing.append(d)
            continue
        # FIFO 內部全部以股計算，僅對外顯示時換算為張。
        series[d] = (float(r['raw_close']), r['net_shares'])
    if not series:
        raise ValueError('無符合行情的主力交易日')
    actions = db.query("""SELECT action_date FROM corp_action WHERE stock_id=%(id)s
        AND action_date BETWEEN %(start)s AND %(end)s AND share_ratio IS DISTINCT FROM 1""",
        {'id':sid, 'start':min(series), 'end':day})
    points = reconcile(series, bars, {str(a['action_date']) for a in actions}, allow_partial=True)
    invalid = sorted(series.keys() - {p['date'] for p in points})
    for p in points:
        p['source'] = by_date[p['date']]['source']
        for key, shares in (('net','net_shares'),('lots','inventory_shares'),('excess_sell','excess_sell_shares')):
            p[shares] = p[key]
            p[key] /= 1000
    # 公開圖表的回補視窗有限。較久的缺口保留斷點，但不無限重抓。
    if bars:
        missing = [d for d in missing if d >= str(bars[-80:][0]['trade_date'])]
    if missing:
        points[-1]['missing'] = missing
    summary = summarize(points)
    summary.update(source_name=points[-1]['source'], source=source_link(sid,points[-1]['source']),
                   observed_at=datetime.now(timezone.utc).isoformat(), requested_day=str(day))
    if invalid:
        summary['invalid_price_days'] = invalid
    return store.write(sid, points, summary, tracked, MIN_DAYS)


def update(sid, day, *, tracked=False, offline=False, force=False, history_only=False):
    """先保留有效歷史，再獨立補最近一日。來源晚到不偽造當日估值。"""
    if not re.fullmatch(r'[0-9]{4,6}[A-Z]?', sid):
        raise ValueError('代號格式異常')
    import fetch_broker_rankings as rankings
    day = date.fromisoformat(str(day))
    bars = price_bars(sid, day)
    if not bars or bars[-1]['trade_date'] != day or not bars[-1]['close'] or not bars[-1]['volume']:
        raise ValueError('最新行情不完整')
    store.sync_brokers(sid, day)
    known = {r['trade_date']: r for r in store.observations(sid, day)}
    holes = [b for b in bars if b['volume'] and b['close'] and
             (b['trade_date'] not in known or
              abs(float(b['close']) - float(known[b['trade_date']]['raw_close'])) > .005)]
    history_error = None
    warnings = []
    need_today = any(b['trade_date'] == day for b in holes)
    if not offline and (force or history_only or not known or any(b['trade_date'] < day for b in holes)):
        try:
            with urlopen(SOURCE.format(sid), timeout=15) as resp:
                fresh = parse_chart(resp.read(3_000_000).decode('utf8'), sid)
            history = price_bars(sid, day, min(fresh)) if min(fresh) < str(bars[0]['trade_date']) else bars
            save_chart(sid, fresh, history)
            if str(day) in fresh and abs(float(bars[-1]['close']) - fresh[str(day)][0]) <= .005:
                need_today = False
        except (OSError, ValueError, ArithmeticError) as exc:
            if getattr(exc, 'code', None) in (401, 403, 429):
                raise
            history_error = str(exc)
    if not offline and not history_only and need_today:
        try:
            close = bars[-1]['close']
            net = latest_net(sid, day, close)
            store.save_observations(sid, [(day, 'nstock_top15', net * 1000, close)])
        except rankings.RankingPending as exc:
            if not store.observations(sid, day):
                raise
            warnings.append(str(exc))
        except (OSError, ValueError, ArithmeticError):
            # 初次執行也要留下已通過核對的歷史；硬錯誤仍交由批次回報。
            if store.observations(sid, day):
                rebuild(sid, day, tracked=tracked)
            raise
    summary = rebuild(sid, day, tracked=tracked)
    if history_error is not None:
        summary['history_error'] = history_error
    if warnings:
        summary['warnings'] = warnings
    return summary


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
                            'reason': reason, 'source': source_link(sid, (point or {}).get('source'))}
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
