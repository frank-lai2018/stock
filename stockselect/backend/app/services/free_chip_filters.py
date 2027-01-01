"""免費籌碼因子，使用與行情完全對齊的交易日，缺值不通過。"""
from datetime import datetime, timezone
from math import isfinite
from .. import db
from . import holder_data

LABELS = {
    'trust_accumulation': '投信積極布局：5日買超占成交量 ≥3%（實驗）',
    'foreign_buying': '外資持續買超：近5日至少3日（實驗）',
    'institution_sync': '法人同步買超：外資、投信5日皆正（實驗）',
    'short_covering': '借券空單減少：近5日餘額下降（實驗）',
    'low_daytrade': '排除高當沖：當日占比 <40%（實驗）',
    'low_margin_growth': '排除融資追價：5日增幅 <10%（實驗）',
    'holders_retail': '大戶增散戶減：近4期千張增、5張以下戶數減（實驗）',
    'effective_volume': '有效量突破：扣當沖量 ≥前20日均量1.5倍（實驗）',
}

SCHEMA = '''CREATE TABLE IF NOT EXISTS stock_market_activity (
 stock_id text NOT NULL, trade_date date NOT NULL,
 short_balance_shares bigint, daytrade_volume_shares bigint,
 short_observed_at timestamptz, daytrade_observed_at timestamptz,
 PRIMARY KEY(stock_id,trade_date))'''


def num(v):
    try:
        f = float(v)
        return f if isfinite(f) else None
    except (TypeError, ValueError):
        return None


def evaluate(code, rows, weeks=None, as_of=None):
    """rows 為由新到舊的市場交易日，不以股票有資料的天數取代。"""
    def result(ok, reason):
        return {'passed': bool(ok), 'reason': reason}
    def missing():
        return result(False, '資料不足或交易日未對齊，暫不通過')
    if not rows:
        return missing()
    if as_of and str(rows[0].get('trade_date')) != str(as_of):
        return missing()
    if code == 'holders_retail':
        w, error = holder_data.window(weeks or [], 4)
        if not w:
            return result(False, error or '集保資料不足')
        age = (holder_data.day(as_of) - holder_data.day(w[-1]['data_date'])).days
        a, b = num(w[0].get('small_holders')), num(w[-1].get('small_holders'))
        x, y = num(w[0].get('big1000_pct')), num(w[-1].get('big1000_pct'))
        if None in (a, b, x, y) or not 0 <= age <= 14:
            return missing()
        return result(y > x and b < a, f'近4期千張比例 {y-x:+.2f} 百分點，5張以下戶數 {b-a:+.0f} 戶')
    if code in ('trust_accumulation', 'foreign_buying', 'institution_sync'):
        if len(rows) < 5:
            return missing()
        w = rows[:5]
        keys = {'trust_accumulation': ['trust_net', 'volume'], 'foreign_buying': ['foreign_net'],
                'institution_sync': ['foreign_net', 'trust_net']}[code]
        if any(num(r.get(k)) is None for r in w for k in keys):
            return missing()
        if code == 'foreign_buying':
            n = sum(num(r['foreign_net']) > 0 for r in w)
            return result(n >= 3, f'近5日外資買超 {n} 日')
        t = sum(num(r['trust_net']) for r in w)
        if code == 'institution_sync':
            f = sum(num(r['foreign_net']) for r in w)
            return result(t > 0 and f > 0, f'5日外資 {f/1000:+.1f} 張、投信 {t/1000:+.1f} 張')
        volume = sum(num(r['volume']) for r in w)
        if volume <= 0:
            return missing()
        pct = t / volume * 100
        return result(pct >= 3, f'5日投信淨買超／5日成交股數 {pct:.2f}%（門檻 ≥3%）')
    if code in ('short_covering', 'low_margin_growth'):
        key = 'short_balance_shares' if code == 'short_covering' else 'margin_balance'
        if len(rows) < 6 or any(num(r.get(key)) is None for r in rows[:6]):
            return missing()
        latest, before = num(rows[0][key]), num(rows[5][key])
        if before <= 0:
            return result(False, '5日前餘額為0，無法判斷降幅／增幅')
        pct = (latest / before - 1) * 100
        return result(pct < (0 if code == 'short_covering' else 10),
                      f'5個交易日餘額變化 {pct:+.2f}%' + ('（需下降）' if code == 'short_covering' else '（需 <10%）'))
    if code in ('low_daytrade', 'effective_volume'):
        n = 1 if code == 'low_daytrade' else 21
        if len(rows) < n:
            return missing()
        values = [(num(r.get('volume')), num(r.get('daytrade_volume_shares'))) for r in rows[:n]]
        if any(v is None or d is None or v <= 0 or not 0 <= d <= v for v, d in values):
            return missing()
        v, d = values[0]
        if code == 'low_daytrade':
            pct = d / v * 100
            return result(pct < 40, f'當沖成交股數／成交股數 {pct:.2f}%（需 <40%）')
        avg = sum(v-d for v, d in values[1:]) / 20
        if avg <= 0:
            return missing()
        ratio = (v-d) / avg
        return result(ratio >= 1.5, f'今日扣當沖成交量／前20日扣當沖均量 {ratio:.2f} 倍（需 ≥1.5）')
    raise ValueError(code)


def attach_scan(scan, codes):
    selected = set(codes) & LABELS.keys()
    if not selected or not scan.get('items'):
        return scan
    ids = [r['stock_id'] for r in scan['items']]
    params = {'ids': ids, 'd': scan['as_of']}
    has_activity = db.query("SELECT to_regclass('public.stock_market_activity') AS t")[0]['t'] is not None
    activity_fields = ',a.short_balance_shares,a.daytrade_volume_shares' if has_activity else \
        ',NULL::bigint AS short_balance_shares,NULL::bigint AS daytrade_volume_shares'
    activity_join = ' LEFT JOIN stock_market_activity a USING(stock_id,trade_date)' if has_activity else ''
    rows = db.query('''WITH days AS (SELECT DISTINCT trade_date FROM market_index
        WHERE trade_date<=%(d)s ORDER BY trade_date DESC LIMIT 21), ids AS
        (SELECT unnest(%(ids)s::text[]) AS stock_id)
        SELECT ids.stock_id,days.trade_date,p.volume,i.foreign_net,i.trust_net,m.margin_balance'''
        + activity_fields + ''' FROM ids CROSS JOIN days LEFT JOIN price_daily p USING(stock_id,trade_date)
        LEFT JOIN inst_trades i USING(stock_id,trade_date)
        LEFT JOIN margin_trading m USING(stock_id,trade_date)''' + activity_join +
        ' ORDER BY ids.stock_id,days.trade_date DESC', params)
    grouped = {}
    for row in rows:
        grouped.setdefault(row['stock_id'], []).append(row)
    known = datetime.now(timezone.utc)
    weeks = holder_data.series(ids, weeks=6, as_of=scan['as_of'], known_at=known) if 'holders_retail' in selected else {}
    return {**scan, 'free_chip_evaluated_at': known.isoformat(), 'items': [
        {**r, 'free_chip_checks': {c: evaluate(c, grouped.get(r['stock_id'], []),
            weeks.get(r['stock_id']), scan['as_of']) for c in selected}} for r in scan['items']]}
