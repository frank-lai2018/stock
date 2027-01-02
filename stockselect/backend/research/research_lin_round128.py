"""Round 128. Verify visible chart timestamps and neckline roles, fixing Round 127 drawing rules."""
import argparse
import csv
import json
import os
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import median

for _k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ.setdefault(_k, '1')

OUT = Path(__file__).resolve().parents[1] / 'research/lin_round128'
OLD49 = OUT.parent / 'lin_round49'
OLD127 = OUT.parent / 'lin_round127'
CACHE = OUT.parents[1] / '.local'
METHODS = ('line', 'high', 'close', 'wick', 'no_penalty', 'middle', 'oracle')
PURPOSES = ('底部壓力', '突破回測支撐', '頭部支撐')


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def save(name, rows):
    OUT.mkdir(parents=True, exist_ok=True)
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


def chart(data, upto, period, adjusted=False):
    if not upto:
        return []
    days = sorted(d for d in data if d <= upto)
    if not days or days[-1] != upto:
        return []
    scale = data[days[-1]][4] / data[days[-1]][3]
    bars = []
    previous = None
    for d in days:
        o, h, l, c, ac = data[d]
        if adjusted:
            o, h, l, c = [x * (ac / c / scale) for x in (o, h, l, c)]
        week = date.fromisoformat(d).isocalendar()[:2]
        if period == 'week' and previous == week:
            _, o, hi, lo, _ = bars.pop()
            h, l = max(h, hi), min(l, lo)
        bars.append((d, o, h, l, c))
        previous = week
    return bars[-(250 if period == 'day' else 104):]


def with_screen_last(bars, vrow):
    if not bars or not vrow['screen_open']:
        return bars
    d = bars[-1][0]
    so, sh, sl, sc = (float(vrow[k]) for k in ('screen_open', 'screen_high', 'screen_low', 'screen_close'))
    return [*bars[:-1], (d, so, sh, sl, sc)]


def pivots(bars, radius):
    for i in range(radius, len(bars) - radius):
        group = bars[i - radius:i + radius + 1]
        _, o, h, l, c = bars[i]
        if h == max(b[2] for b in group):
            yield i, 'H', h, max(o, c)
        if l == min(b[3] for b in group):
            yield i, 'L', l, min(o, c)


def contacts(window, price):
    touches = crosses = 0
    last = -1
    for j, (_, o, h, l, c) in enumerate(window):
        if min(o, c) < price * .995 and max(o, c) > price * 1.005:
            crosses += 1
        elif l <= price * 1.005 and h >= price * .995:
            touches += int(last < 0 or last < j - 1)
            last = j
    return touches, crosses, last


def draw(bars, period):
    """Fixed Round 127 drawing logic. Never receives target price or purpose label."""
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
            return t - x * penalize, last, -abs(p - close), -p
        return max(pool, key=key, default=None)

    lows = [i for i, kind, *_ in turns if kind == 'L']
    high = next((p[2] for p in reversed(turns) if p[1] == 'H'), None)
    inner = bars[lows[-2] + 1:lows[-1]] if len(lows) >= 2 else []
    return dict(
        line=best(stats),
        high=high,
        close=close,
        wick=best(wicks),
        no_penalty=best(stats, False),
        middle=max((b[2] for b in inner), default=None),
    ), stats


def error(p, target):
    return round(abs(p / target - 1) * 100, 9) if p is not None else None


def hit(p, target):
    return p is not None and error(p, target) <= 1


def score_bars(bars, period, target, missing_tag='缺資料'):
    choices, stats = draw(bars, period)
    choices['oracle'] = min(stats, key=lambda p: (abs(p - target), p), default=None)
    turns = list(pivots(bars, 5 if period == 'day' else 2)) if bars else []
    near_h = int(any(hit(w, target) or hit(e, target) for _, k, w, e in turns if k == 'H'))
    near_l = int(any(hit(w, target) or hit(e, target) for _, k, w, e in turns if k == 'L'))
    out = {'n': len(bars), 'candidates': len(stats), 'near_H': near_h, 'near_L': near_l, **choices}
    for m, price in choices.items():
        out[m + '_err'] = error(price, target)
        out[m + '_hit'] = int(hit(price, target))
    out['result'] = (
        missing_tag if not bars else
        '命中' if out['line_hit'] else
        '選錯' if out['oracle_hit'] else
        '候選無此價'
    )
    window = bars[-(60 if period == 'day' else 26):]
    for name, price in [('actual', target), ('chosen', choices['line'])]:
        t, x, _ = contacts(window, price) if price and bars else (None, None, None)
        out[name + '_touch'] = t
        out[name + '_cross'] = x
    return out


def groups(rows):
    return {
        '全部': rows,
        '日': [r for r in rows if r['chart'] == 'day'],
        '週': [r for r in rows if r['chart'] == 'week'],
        '舊44': [r for r in rows if r['part'] == '驗證用'],
        '底部壓力': [r for r in rows if r['purpose'] == '底部壓力'],
        '突破回測支撐': [r for r in rows if r['purpose'] == '突破回測支撐'],
        '頭部支撐': [r for r in rows if r['purpose'] == '頭部支撐'],
        '排除疑義': [r for r in rows if r['time_status'] != '無法核實' and r['screen_header_date'] != '裁切' and '543' not in r['note']],
    }


def summarize_regime(regime, rows):
    report = []
    for group, subset in groups(rows).items():
        for m in METHODS:
            errs = [r[m + '_err'] for r in subset if r[m] is not None]
            report.append(dict(
                regime=regime,
                group=group,
                method=m,
                n=len(subset),
                drawn=len(errs),
                hits=sum(r[m + '_hit'] for r in subset),
                median_error_pct=round(median(errs), 3) if errs else None,
            ))
    return report


def run():
    labels = read(OLD49 / 'necklines.csv')
    checked = read(OLD49 / 'necklines_checked.csv')
    verified = read(OUT / 'verified_cases.csv')
    r127_rows = read(OLD127 / 'lines.csv')
    raw = prices({r['stock'] for r in labels})

    rows, charts = [], []
    orig_rows, time_only_rows, screen_rows = [], [], []
    changes = []

    for idx, (lab, chk, ver, old127) in enumerate(zip(labels, checked, verified, r127_rows, strict=True), 1):
        assert int(ver['case']) == idx
        assert all(lab[k] == ver[k] for k in ('stock', 'chart', 'shown', 'video', 'second'))
        assert lab['upto'] == ver['orig_upto'] and lab['adjusted'] == ver['orig_adjusted']
        assert float(lab['level']) == float(ver['orig_level'])
        assert ver['purpose'] in PURPOSES

        data = raw[lab['stock']]
        period = lab['chart']

        # 1. Original Round 127 regime (must match Round 127 saved lines.csv 100%)
        o_bars = chart(data, ver['orig_upto'], period, ver['orig_adjusted'] == '1')
        o_eval = score_bars(o_bars, period, float(ver['orig_level']), '缺資料')
        for m in METHODS:
            saved_val = float(old127[m]) if old127[m] else None
            assert o_eval[m] == saved_val, (idx, m, o_eval[m], saved_val)
            assert o_eval[m + '_hit'] == int(old127[m + '_hit']), (idx, m)

        # 2. Verified Round 128 primary regime
        missing_tag = '無法核實' if ver['time_status'] == '無法核實' else '缺資料'
        v_bars = chart(data, ver['verified_upto'], period, ver['verified_adjusted'] == '1')
        v_target = float(ver['verified_level'])
        v_eval = score_bars(v_bars, period, v_target, missing_tag)

        # 3. Sensitivity: time_only (keep orig_level & orig_adjusted)
        t_bars = chart(data, ver['verified_upto'], period, ver['orig_adjusted'] == '1')
        t_eval = score_bars(t_bars, period, float(ver['orig_level']), missing_tag)

        # 4. Sensitivity: screen_bar (substitute screenshot header OHLC on last bar)
        s_bars = with_screen_last(v_bars, ver)
        s_eval = score_bars(s_bars, period, v_target, missing_tag)

        base_meta = dict(
            case=idx,
            stock=lab['stock'],
            chart=period,
            orig_upto=ver['orig_upto'],
            upto=ver['verified_upto'],
            orig_level=ver['orig_level'],
            level=ver['verified_level'],
            orig_adjusted=ver['orig_adjusted'],
            adjusted=ver['verified_adjusted'],
            time_status=ver['time_status'],
            purpose=ver['purpose'],
            part=chk['part'],
            shown=lab['shown'],
            video=lab['video'],
            second=lab['second'],
            note=lab['note'],
            screen_header_date=ver['screen_header_date'],
            screen_close=ver['screen_close'],
            evidence=ver['evidence'],
        )

        row = {
            **base_meta,
            **v_eval,
            'orig_n': o_eval['n'],
            'orig_close': o_eval['close'],
            'orig_line': o_eval['line'],
            'orig_line_hit': o_eval['line_hit'],
            'orig_high': o_eval['high'],
            'orig_high_hit': o_eval['high_hit'],
            'orig_middle': o_eval['middle'],
            'orig_middle_hit': o_eval['middle_hit'],
            'orig_oracle': o_eval['oracle'],
            'orig_oracle_hit': o_eval['oracle_hit'],
            'changed_input': int(ver['orig_upto'] != ver['verified_upto'] or ver['orig_adjusted'] != ver['verified_adjusted']),
            'changed_line': int(o_eval['line'] != v_eval['line']),
            'changed_hit': v_eval['line_hit'] - o_eval['line_hit'],
        }
        rows.append(row)
        charts.append(v_bars)

        orig_rows.append({**base_meta, **o_eval})
        time_only_rows.append({**base_meta, **t_eval})
        screen_rows.append({**base_meta, **s_eval})

        if row['changed_input']:
            changes.append(dict(
                case=idx,
                stock=lab['stock'],
                chart=period,
                purpose=ver['purpose'],
                time_status=ver['time_status'],
                orig_upto=ver['orig_upto'],
                verified_upto=ver['verified_upto'],
                orig_level=ver['orig_level'],
                verified_level=ver['verified_level'],
                orig_close=o_eval['close'],
                verified_close=v_eval['close'],
                screen_close=ver['screen_close'],
                orig_line=o_eval['line'],
                verified_line=v_eval['line'],
                orig_line_hit=o_eval['line_hit'],
                verified_line_hit=v_eval['line_hit'],
                orig_high=o_eval['high'],
                verified_high=v_eval['high'],
                orig_high_hit=o_eval['high_hit'],
                verified_high_hit=v_eval['high_hit'],
                orig_oracle_hit=o_eval['oracle_hit'],
                verified_oracle_hit=v_eval['oracle_hit'],
                evidence=ver['evidence'],
            ))

    save('lines', rows)
    save('changes', changes)
    summary = (
        summarize_regime('verified', rows)
        + summarize_regime('orig', orig_rows)
        + summarize_regime('time_only', time_only_rows)
        + summarize_regime('screen_bar', screen_rows)
    )
    save('summary', summary)
    from research_lin_round128_view import render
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
