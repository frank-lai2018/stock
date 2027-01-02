"""第 131 輪。只用已確認轉折預測趨勢線與水平頸線交會。"""
import csv
from statistics import median

import research_lin_round129 as prev
from research_lin_round129 import prior

OUT = prev.OUT.parent / 'lin_round131'
METHODS = ('high', 'mixed', 'rise', 'fall', 'pure', 'trend')


def trend(bars, points, radius, rising):
    if len(points) < 2:
        return None
    j, y = points[-1]
    for i, x in reversed(points[:-1]):
        if j-i <= radius:
            continue
        slope = (y-x)/(j-i)
        if (slope <= 0 if rising else slope >= 0):
            return None
        for k in range(i+1, j):
            level = x + (k-i)*slope
            if (bars[k][4] < .99*level if rising else bars[k][4] > 1.01*level):
                return None
        return i, j, x, slope
    return None


def crossing(line, p, last, radius):
    if line is None:
        return None
    i, j, x, slope = line
    at = round(i + (p-x)/slope, 9)
    if at > j and abs(at-last) <= radius:
        return round(at-last, 9)
    return None


def draw(bars, period):
    base = prev.draw(bars, period)
    radius, span = (5, 60) if period == 'day' else (2, 26)
    turns = [t for t in prior.pivots(bars, radius) if t[0] >= len(bars)-span]
    levels = {p for _, kind, h, b in turns if kind == 'H' for p in (h, b)}
    pred = dict(high=base['high'], mixed=base['mixed'])
    hits = {}
    for name, kind in [('rise','L'), ('fall','H')]:
        pts = [(i, x) for i, side, x, _ in turns if side == kind]
        line = trend(bars, pts, radius, kind == 'L')
        pred[name+'_anchors'] = '|'.join(bars[t][0] for t in line[:2]) if line else ''
        hits[name] = {}
        for p in levels:
            offset = crossing(line, p, len(bars)-1, radius)
            if offset is not None:
                hits[name][p] = offset

    def select(names):
        def rank(p):
            dist = [abs(hits[n][p]) for n in names if p in hits[n]]
            return -len(dist), min(dist), abs(p-base['mixed']), p
        return min(set().union(*(hits[n] for n in names)), key=rank, default=None)

    for name in hits:
        pred[name] = select([name]) or base['mixed']
    p = select(hits)
    pred.update(pure=p, trend=p or base['mixed'], rise_offset=hits['rise'].get(p),
                fall_offset=hits['fall'].get(p))
    return pred


def summarize(rows):
    groups = {'全部': rows, **{k:[r for r in rows if r['purpose']==k] for k in prior.PURPOSES}}
    groups['有交會'] = [r for r in rows if r['pure'] is not None]
    groups['底部有交會'] = [r for r in groups['有交會'] if r['purpose']=='底部壓力']
    for group, part in groups.items():
        for m in METHODS:
            err = [r[m+'_err'] for r in part if r[m] is not None]
            delta = [r[m+'_hit']-r['mixed_hit'] for r in part]
            yield dict(sample='舊圖探索', group=group, method=m, total=len(part), drawn=len(err),
                       hits=sum(r[m+'_hit'] for r in part), gained=delta.count(1), lost=delta.count(-1),
                       median_pct=round(median(err),3) if err else None)


def run():
    cases = prior.read(prior.OUT/'verified_cases.csv')
    raw = prior.prices({v['stock'] for v in cases})
    predictions = []
    for v in cases:
        bars = prior.chart(raw[v['stock']], v['verified_upto'], v['chart'], v['verified_adjusted']=='1')
        bars = [] if v['time_status']=='無法核實' else prior.with_screen_last(bars,v)
        predictions.append((v, len(bars), draw(bars, v['chart'])))
    rows = []
    for v, size, pred in predictions:
        label = float(v['verified_level'])
        row = dict(case=v['case'], stock=v['stock'], chart=v['chart'], upto=v['verified_upto'],
                   purpose=v['purpose'], level=v['verified_level'], n=size, **pred,
                   status=v['time_status'] if size or not v['verified_upto'] else '缺資料')
        for m in METHODS:
            row[m+'_err'] = prior.error(pred[m], label)
            row[m+'_hit'] = int(prior.hit(pred[m], label))
        rows.append(row)
    for name, data in [('lines', rows), ('summary', list(summarize(rows)))]:
        with (OUT/(name+'.csv')).open('w', encoding='utf-8-sig', newline='') as f:
            w = csv.DictWriter(f, fieldnames=data[0], lineterminator='\n')
            w.writeheader()
            w.writerows(data)


if __name__ == '__main__':
    run()
