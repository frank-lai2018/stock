"""Independent audit for Round 128 from raw price CSVs without importing research_lin_round128."""
import csv
import json
import os
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median

for _k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ.setdefault(_k, '1')

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'research/lin_round128'
METHODS = ('line', 'high', 'close', 'wick', 'no_penalty', 'middle', 'oracle')


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def candles(records, until, weekly, adjusted):
    if not until or until not in records:
        return []
    table = defaultdict(list)
    price = records[until]
    for d, b in sorted(records.items()):
        if d > until:
            break
        k = datetime.strptime(d, '%Y-%m-%d').strftime('%G-%V') if weekly else d
        factor = (b[-1] / b[3]) / (price[-1] / price[3]) if adjusted else 1
        table[k].append((d, *(v * factor for v in b[:4])))
    bars = [
        (w[-1][0], w[0][1], max(z[2] for z in w), min(z[3] for z in w), w[-1][4])
        for w in table.values()
    ]
    return bars[-(104 if weekly else 250):]


def independent(bars, weekly, label):
    if not bars:
        empty = {m: None for m in METHODS}
        for m in METHODS:
            empty[m + '_err'] = None
            empty[m + '_hit'] = 0
        empty.update(n=0, candidates=0, near_H=0, near_L=0,
                     actual_touch=None, actual_cross=None, chosen_touch=None, chosen_cross=None)
        return empty

    radius = 2 if weekly else 5
    upper, lower, points, tips = [], [], set(), set()
    near_h = near_l = 0
    for index, (d, o, h, l, c) in enumerate(bars):
        if not radius <= index < len(bars) - radius:
            continue
        neighbors = [bars[index + j] for j in range(-radius, radius + 1) if j]
        if all(t[2] <= h for t in neighbors):
            upper.append(h)
            top_body = max(o, c)
            points.update([top_body, h])
            tips.add(h)
            if abs(h - label) <= label * .01 + 1e-10 or abs(top_body - label) <= label * .01 + 1e-10:
                near_h = 1
        if all(t[3] >= l for t in neighbors):
            lower.append(index)
            bot_body = min(o, c)
            points.update([bot_body, l])
            tips.add(l)
            if abs(l - label) <= label * .01 + 1e-10 or abs(bot_body - label) <= label * .01 + 1e-10:
                near_l = 1

    def count(p):
        states = ''
        for _, o, h, l, c in bars[-(26 if weekly else 60):]:
            a, b = sorted([o, c])
            states += (
                '-' if h < .995 * p or l > 1.005 * p else
                'X' if a < .995 * p and b > 1.005 * p else 'T'
            )
        return (
            sum(b == 'T' and a != 'T' for a, b in zip('-' + states, states)),
            states.count('X'),
            states.rfind('T'),
        )

    def rank(ps, penalty):
        ranking = []
        for p in ps:
            n, x, j = count(p)
            ranking.append((penalty * x - n, -j, abs(bars[-1][4] - p), p))
        return sorted(ranking)[0][-1] if ranking else None

    peak = [z[2] for z in bars[lower[-2] + 1:lower[-1]]] if len(lower) > 1 else []
    out = dict(
        line=rank(points, 1),
        high=upper[-1] if upper else None,
        close=bars[-1][-1],
        wick=rank(tips, 1),
        no_penalty=rank(points, 0),
        middle=max(peak, default=None),
        oracle=min(points, key=lambda p: (abs(p - label), p), default=None),
    )
    for key, val in list(out.items()):
        out[key + '_err'] = round(abs(val / label - 1) * 100, 9) if val is not None else None
        out[key + '_hit'] = int(val is not None and out[key + '_err'] <= 1)
    for key, p in [('actual', label), ('chosen', out['line'])]:
        t, x, _ = count(p) if p else (None, None, None)
        out[key + '_touch'], out[key + '_cross'] = t, x
    out['n'], out['candidates'] = len(bars), len(points)
    out['near_H'], out['near_L'] = near_h, near_l
    return out


def subset_map(rows):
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


def run():
    labels = read(OUT.parent / 'lin_round49/necklines.csv')
    verified = read(OUT / 'verified_cases.csv')
    saved = read(OUT / 'lines.csv')
    summary = read(OUT / 'summary.csv')

    archive = defaultdict(dict)
    symbols = {r['stock'] for r in labels}
    for f in ('lin_round49/prices_before.csv', 'lin_round38/prices.csv', 'lin_round74/prices.csv'):
        with (ROOT / '.local' / f).open(encoding='utf-8-sig', newline='') as stream:
            for b in csv.reader(stream):
                if b[0] in symbols and ('74/' not in f or b[1] == '2026-12-24'):
                    values = list(map(float, b[2:6] + [b[9]]))
                    if all(x > 0 for x in values):
                        archive[b[0]][b[1]] = values

    html = (OUT / 'practice.html').read_text(encoding='utf-8')
    chartbook = json.loads(html.split('const data=')[1].split(';\nconst $')[0])

    results = []
    rebuilt_regimes = defaultdict(list)

    for idx, (label, ver, row, card) in enumerate(zip(labels, verified, saved, chartbook, strict=True), 1):
        assert int(row['case']) == idx == int(ver['case'])
        weekly = row['chart'] == 'week'
        rec = archive[row['stock']]

        # Verify OHLC invariant against raw archive
        if ver['verified_upto']:
            vb = candles(rec, ver['verified_upto'], weekly, int(ver['verified_adjusted']))
            assert vb, (idx, row['stock'], ver['verified_upto'])
            _, eo, eh, el, ec = vb[-1]
            if ver['screen_open']:
                so, sh, sl, sc = (float(ver[k]) for k in ('screen_open', 'screen_high', 'screen_low', 'screen_close'))
                if ver['time_status'] in ('收盤吻合', '時點退回_收盤吻合'):
                    assert max(abs(so - eo), abs(sh - eh), abs(sl - el), abs(sc - ec)) <= 0.015, idx
                else:
                    assert abs(so - eo) <= 0.015 and sh <= eh + 0.015 and sl >= el - 0.015, idx
        else:
            vb = []

        assert [list(bar) for bar in vb] == card['bars']
        # Confirm draw invariance to arbitrary fake label
        fake_cmp = independent(vb, weekly, 999999.0)
        v_cmp = independent(vb, weekly, float(ver['verified_level']))
        for m in METHODS[:-1]:
            assert fake_cmp[m] == v_cmp[m], (idx, m)

        o_bars = candles(rec, ver['orig_upto'], weekly, int(ver['orig_adjusted']))
        o_cmp = independent(o_bars, weekly, float(ver['orig_level']))

        t_bars = candles(rec, ver['verified_upto'], weekly, int(ver['orig_adjusted']))
        t_cmp = independent(t_bars, weekly, float(ver['orig_level']))

        s_bars = list(vb)
        if s_bars and ver['screen_open']:
            s_bars[-1] = (s_bars[-1][0], *(float(ver[k]) for k in ('screen_open', 'screen_high', 'screen_low', 'screen_close')))
        s_cmp = independent(s_bars, weekly, float(ver['verified_level']))

        checked_fields = 0
        for key, expected in v_cmp.items():
            actual = float(row[key]) if row[key] != '' else None
            if expected is None:
                assert actual is None, (idx, key, actual)
            else:
                assert abs(expected - actual) <= 1e-9, (idx, key, expected, actual)
            checked_fields += 1

        for ok, rk in [
            ('n', 'orig_n'), ('close', 'orig_close'),
            ('line', 'orig_line'), ('line_hit', 'orig_line_hit'),
            ('high', 'orig_high'), ('high_hit', 'orig_high_hit'),
            ('middle', 'orig_middle'), ('middle_hit', 'orig_middle_hit'),
            ('oracle', 'orig_oracle'), ('oracle_hit', 'orig_oracle_hit'),
        ]:
            expected = o_cmp[ok]
            actual = float(row[rk]) if row[rk] != '' else None
            if expected is None:
                assert actual is None, (idx, rk, actual)
            else:
                assert abs(expected - actual) <= 1e-9, (idx, rk, expected, actual)
            checked_fields += 1

        meta = {k: row[k] for k in ('chart', 'part', 'purpose', 'time_status', 'screen_header_date', 'note')}
        rebuilt_regimes['verified'].append({**meta, **v_cmp})
        rebuilt_regimes['orig'].append({**meta, **o_cmp})
        rebuilt_regimes['time_only'].append({**meta, **t_cmp})
        rebuilt_regimes['screen_bar'].append({**meta, **s_cmp})

        entry = dict(
            case=idx,
            stock=row['stock'],
            orig_upto=ver['orig_upto'],
            verified_upto=ver['verified_upto'],
            purpose=ver['purpose'],
            time_status=ver['time_status'],
            bars=len(vb),
            fields=checked_fields,
            differences=0,
            supplementary_date='',
            supplementary_line='',
            supplementary_hit='',
        )
        if ver['time_status'] == '無法核實' and row['stock'] == '4979':
            alt = candles(rec, '2026-08-07', True, False)
            alt_cmp = independent(alt, True, float(ver['verified_level']))
            entry.update(
                supplementary_date='2026-08-07',
                supplementary_line=alt_cmp['line'],
                supplementary_hit=alt_cmp['line_hit'],
            )
        results.append(entry)

    # Independently verify summary.csv
    expected_summary = []
    for reg in ('verified', 'orig', 'time_only', 'screen_bar'):
        for grp, sub in subset_map(rebuilt_regimes[reg]).items():
            for m in METHODS:
                errs = [x[m + '_err'] for x in sub if x[m] is not None]
                expected_summary.append((
                    reg, grp, m, len(sub), len(errs),
                    sum(x[m + '_hit'] for x in sub),
                    round(median(errs), 3) if errs else None,
                ))
    assert len(summary) == len(expected_summary), (len(summary), len(expected_summary))
    for srow, exp in zip(summary, expected_summary, strict=True):
        reg, grp, m, n, drawn, hits, med = exp
        assert (srow['regime'], srow['group'], srow['method']) == (reg, grp, m)
        assert (int(srow['n']), int(srow['drawn']), int(srow['hits'])) == (n, drawn, hits)
        s_med = float(srow['median_error_pct']) if srow['median_error_pct'] != '' else None
        assert s_med == med, (srow, exp)

    with (OUT / 'audit.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=results[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(results)

    print('rows', len(results), 'fields', sum(r['fields'] for r in results),
          'summary_rows', len(summary), 'bars', sum(r['bars'] for r in results), 'differences 0')


if __name__ == '__main__':
    run()
