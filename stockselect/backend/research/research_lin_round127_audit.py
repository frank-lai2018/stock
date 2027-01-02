"""Independent calculation from the price exports, without importing the drawing engine."""
import csv
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'research/lin_round127'


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def candles(records, until, weekly, adjusted):
    if until not in records:
        return []
    table = defaultdict(list)
    for d, b in sorted(records.items()):
        if d > until:
            break
        k = datetime.strptime(d, '%Y-%m-%d').strftime('%G-%V') if weekly else d
        price = records[until]
        factor = (b[-1]/b[3]) / (price[-1]/price[3]) if adjusted else 1
        table[k].append((d, *(v*factor for v in b[:4])))
    bars = [(w[-1][0], w[0][1], max(z[2] for z in w), min(z[3] for z in w), w[-1][4])
            for w in table.values()]
    return bars[-(104 if weekly else 250):]


def independent(bars, weekly, label):
    radius = 2 if weekly else 5
    upper, lower, points, tips = [], [], set(), set()
    for index, (d, o, h, l, c) in enumerate(bars):
        if not radius <= index < len(bars)-radius:
            continue
        neighbors = [bars[index+j] for j in range(-radius, radius+1) if j]
        if all(t[2] <= h for t in neighbors):
            upper.append(h)
            points.update([max(o, c), h])
            tips.add(h)
        if all(t[3] >= l for t in neighbors):
            lower.append(index)
            points.update([min(o, c), l])
            tips.add(l)
    def count(p):
        # Track segment starts with a three-state encoding.
        states = ''
        for _, o, h, l, c in bars[-(26 if weekly else 60):]:
            a, b = sorted([o, c])
            states += ('-' if h < .995*p or l > 1.005*p else
                       'X' if a < .995*p and b > 1.005*p else 'T')
        return (sum(b == 'T' and a != 'T' for a, b in zip('-'+states, states)),
                states.count('X'), states.rfind('T'))
    def rank(ps, penalty):
        ranking = []
        for p in ps:
            n, x, j = count(p)
            ranking.append((penalty*x-n, -j, abs(bars[-1][4]-p), p))
        return sorted(ranking)[0][-1] if ranking else None
    peak = [z[2] for z in bars[lower[-2]+1:lower[-1]]] if len(lower) > 1 else []
    out = dict(line=rank(points, 1), high=upper[-1] if upper else None,
               close=bars[-1][-1] if bars else None, wick=rank(tips, 1),
               no_penalty=rank(points, 0), middle=max(peak, default=None),
               oracle=min(points, key=lambda p: (abs(p-label), p), default=None))
    for key, val in list(out.items()):
        out[key+'_hit'] = int(val is not None and abs(val-label) <= label*.01+1e-10)
    for key, p in [('actual', label), ('up', label*1.05), ('down', label*.95), ('chosen', out['line'])]:
        t, x, _ = count(p) if bars and p else (None, None, None)
        out[key+'_touch'], out[key+'_cross'] = t, x
    out['n'], out['candidates'] = len(bars), len(points)
    return out


def run():
    labels = read(OUT.parent/'lin_round49/necklines.csv')
    saved = read(OUT/'lines.csv')
    archive = defaultdict(dict)
    symbols = {r['stock'] for r in labels}
    for f in ('lin_round49/prices_before.csv', 'lin_round38/prices.csv', 'lin_round74/prices.csv'):
        with (ROOT/'.local'/f).open(encoding='utf-8-sig', newline='') as stream:
            for b in csv.reader(stream):
                if b[0] in symbols and ('74/' not in f or b[1] == '2026-12-24'):
                    values = list(map(float, b[2:6]+[b[9]]))
                    if all(x > 0 for x in values):
                        archive[b[0]][b[1]] = values
    html = (OUT/'practice.html').read_text(encoding='utf8')
    chartbook = json.loads(html.split('const data=')[1].split(';\nconst $')[0])
    results = []
    for label, row, card in zip(labels, saved, chartbook, strict=True):
        assert all(row[k] == v for k, v in label.items())
        weekly = row['chart'] == 'week'
        b = candles(archive[row['stock']], row['upto'], weekly, int(row['adjusted']))
        assert [list(bar) for bar in b] == card['bars']
        cmp = independent(b, weekly, float(row['level']))
        for key, expected in cmp.items():
            actual = float(row[key]) if row[key] else None
            assert expected == actual, (row['stock'], key, expected, actual)
        entry = dict(stock=row['stock'], upto=row['upto'], bars=len(b), fields=len(cmp),
                     differences=0, alternative_date='', alternative_line='', alternative_hit='')
        if not b and row['stock'] in ('3105', '3443') and row['upto'] == '2026-10-23':
            alt = candles(archive[row['stock']], '2026-10-22', True, False)
            print(row['stock'], alt[-1])
            other = independent(alt, True, float(row['level']))
            entry.update(alternative_date='2026-10-22', alternative_line=other['line'],
                         alternative_hit=other['line_hit'])
        results.append(entry)
    with (OUT/'audit.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=results[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(results)
    print('rows', len(results), 'fields', sum(r['fields'] for r in results),
          'bars', sum(r['bars'] for r in results), 'differences 0')


if __name__ == '__main__':
    run()
