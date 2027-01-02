"""Round 127. Drawing receives only a chart. Price labels are used for scoring afterwards."""
import argparse
import csv
import json
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import median

OUT = Path(__file__).resolve().parents[1] / 'research/lin_round127'
OLD = OUT.parent / 'lin_round49'
CACHE = OUT.parents[1] / '.local'
METHODS = ('line', 'high', 'close', 'wick', 'no_penalty', 'middle', 'oracle')


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def save(name, rows):
    with (OUT / (name + '.csv')).open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def prices(stocks):
    raw = defaultdict(dict)
    paths = ['lin_round49/prices_before.csv', 'lin_round38/prices.csv', 'lin_round74/prices.csv']
    for n, path in enumerate(paths):
        with (CACHE / path).open(encoding='utf-8-sig', newline='') as f:
            it = csv.reader(f)
            cols = next(it)
            idx = [cols.index(k) for k in ('open', 'high', 'low', 'close', 'adj_close')]
            assert cols[:2] == ['stock_id', 'trade_date']
            for r in it:
                if r[0] not in stocks or (n == 2 and r[1] != '2026-12-24'):
                    continue
                bar = tuple(float(r[i]) for i in idx)
                if min(bar) > 0:
                    raw[r[0]][r[1]] = bar
    return raw


def chart(data, upto, period, adjusted=False, legacy=False):
    days = sorted(d for d in data if d <= upto and (not legacy or d <= '2026-12-23'))
    if not days or (not legacy and days[-1] != upto):
        return []
    scale = data[days[-1]][4] / data[days[-1]][3]
    bars = []
    previous = None
    for d in days:
        o, h, l, c, ac = data[d]
        if adjusted:
            o, h, l, c = [x * (ac/c/scale) for x in (o, h, l, c)]
        week = date.fromisoformat(d).isocalendar()[:2]
        if period == 'week' and previous == week:
            _, o, hi, lo, _ = bars.pop()
            h, l = max(h, hi), min(l, lo)
        bars.append((d, o, h, l, c))
        previous = week
    return bars[-(250 if period == 'day' else 104):]


def pivots(bars, radius, legacy=False):
    for i in range(radius, len(bars) - (0 if legacy else radius)):
        group = bars[i-radius:i+radius+1]
        _, o, h, l, c = bars[i]
        if h == max(b[2] for b in group):
            yield i, 'H', h, max(o, c)
        if l == min(b[3] for b in group):
            yield i, 'L', l, min(o, c)


def contacts(window, price):
    touches = crosses = 0
    last = -1
    for j, (_, o, h, l, c) in enumerate(window):
        if min(o, c) < price*.995 and max(o, c) > price*1.005:
            crosses += 1
        elif l <= price*1.005 and h >= price*.995:
            touches += int(last < 0 or last < j-1)
            last = j
    return touches, crosses, last


def draw(bars, period):
    """Return five controls and the chosen line before looking at the answer."""
    if not bars:
        return dict.fromkeys(METHODS[:-1]), {}
    turns = list(pivots(bars, 5 if period == 'day' else 2))
    window = bars[-(60 if period == 'day' else 26):]
    close = bars[-1][4]
    wicks = {p[2] for p in turns}
    stats = {p: contacts(window, p) for p in wicks | {x[3] for x in turns}}

    def best(pool, penalize=True):
        def key(p):
            t, x, last = stats[p]
            return t - x * penalize, last, -abs(p-close), -p
        return max(pool, key=key, default=None)

    lows = [i for i, kind, *_ in turns if kind == 'L']
    high = next((p[2] for p in reversed(turns) if p[1] == 'H'), None)
    inner = bars[lows[-2]+1:lows[-1]] if len(lows) >= 2 else []
    return dict(line=best(stats), high=high, close=close, wick=best(wicks),
                no_penalty=best(stats, False), middle=max((b[2] for b in inner), default=None)), stats


def error(p, target):
    return round(abs(p/target-1)*100, 9) if p is not None else None


def hit(p, target):
    return p is not None and error(p, target) <= 1


def evaluate(r, part, bars, old):
    period = r['chart']
    choices, stats = draw(bars, period)
    target = float(r['level'])
    choices['oracle'] = min(stats, key=lambda p: (abs(p-target), p), default=None)
    prior = min((p[2] for p in pivots(old, 5, True)), key=lambda p: abs(p/target-1), default=None)
    out = {**r, 'part': part, 'n': len(bars), 'candidates': len(stats),
           'legacy': prior, 'legacy_hit': int(hit(prior, target)), **choices}
    for method, price in choices.items():
        out[method+'_err'] = error(price, target)
        out[method+'_hit'] = int(hit(price, target))
    out['result'] = ('缺資料' if not bars else '命中' if out['line_hit'] else
                     '選錯' if out['oracle_hit'] else '候選無此價')
    window = bars[-(60 if period == 'day' else 26):]
    for name, price in [('actual', target), ('up', target*1.05), ('down', target*.95),
                        ('chosen', choices['line'])]:
        t, x, _ = contacts(window, price) if price and bars else (None, None, None)
        out.update({name+'_touch': t, name+'_cross': x})
    return out


def groups(rows):
    return {'全部': rows, '日': [r for r in rows if r['chart'] == 'day'],
            '週': [r for r in rows if r['chart'] == 'week'],
            '舊44': [r for r in rows if r['part'] == '驗證用'],
            '明示W': [r for r in rows if 'W' in r['note']],
            '排除疑義兩圖': [r for r in rows if '543' not in r['note'] and '圖名' not in r['note']]}


def run():
    labels = read(OLD / 'necklines.csv')
    checked = read(OLD / 'necklines_checked.csv')
    raw = prices({r['stock'] for r in labels})
    rows, charts = [], []
    for r, check in zip(labels, checked, strict=True):
        assert all(r[k] == check[k] for k in ['stock', 'upto', 'shown'])
        assert float(r['level']) == float(check['level'])
        data = raw[r['stock']]
        bars = chart(data, r['upto'], r['chart'], bool(int(r['adjusted'])))
        old = chart(data, r['upto'], 'day', bool(int(r['adjusted'])), legacy=True)
        result = evaluate(r, check['part'], bars, old)
        assert result['legacy_hit'] == int(check['hit'] == 'True'), r
        rows.append(result)
        charts.append(bars)
    save('lines', rows)
    report = []
    for group, subset in groups(rows).items():
        for m in METHODS:
            errs = [r[m+'_err'] for r in subset if r[m] is not None]
            report.append(dict(group=group, method=m, n=len(subset), drawn=len(errs),
                               hits=sum(r[m+'_hit'] for r in subset),
                               median_error_pct=round(median(errs), 3) if errs else None))
    save('summary', report)
    from research_lin_round127_view import render
    render(rows, charts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--predict', nargs=4, metavar=('STOCK', 'UPTO', 'PERIOD', 'ADJ'))
    args = parser.parse_args()
    if args.predict:
        stock, upto, period, adj = args.predict
        if period not in ('day', 'week') or adj not in ('0', '1'):
            parser.error('period = day/week, adj = 0/1')
        data = prices({stock})[stock]
        print(json.dumps(draw(chart(data, upto, period, adj == '1'), period)[0]))
    else:
        run()
