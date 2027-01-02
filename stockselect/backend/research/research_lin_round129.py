"""第 129 輪。跨峰共同壓力，事前單線與事後評分分開。"""
import csv
from statistics import median

import research_lin_round128 as prior

OUT = prior.OUT.parent / 'lin_round129'
METHODS = ('line', 'high', 'body', 'tips', 'edges', 'mixed')


def save(name, rows):
    with (OUT / name).open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def cluster(peaks, mode, last):
    """每峰投一票，回傳選價與支持峰位置。"""
    votes = {}
    for i, h, b in peaks:
        votes[i] = {'tips': (h,), 'edges': (b,), 'mixed': (h, b)}[mode]
    best = None
    for p in {p for pair in votes.values() for p in pair}:
        diffs = {i: min(prior.error(x, p) for x in pair) for i, pair in votes.items()}
        support = [i for i, diff in diffs.items() if diff <= 1]
        n = len(support)
        if n >= 2:
            mean = round(sum(diffs[i] for i in support) / n, 9)
            rank = (-n, -max(support), mean, abs(p-last), p)
            if best is None or rank < best[0]:
                best = rank, p, support
    return best[1:] if best else (None, [])


def draw(bars, period):
    radius, width = (5, 60) if period == 'day' else (2, 26)
    old, _ = prior.draw(bars, period)
    peaks = [(i, h, b) for i, k, h, b in prior.pivots(bars, radius) if k == 'H']
    pred = dict(line=old['line'], high=old['high'], body=peaks[-1][2] if peaks else None)
    recent = []
    for i, h, b in peaks:
        if i < len(bars) - width:
            continue
        if recent and i - recent[-1][0] <= radius and h == recent[-1][1]:
            recent.pop()
        recent.append((i, h, b))
    for mode in METHODS[3:]:
        p, support = cluster(recent, mode, old['close'])
        pred[mode] = p if support else pred['body' if mode == 'edges' else 'high']
        pred[mode + '_n'] = len(support)
        if mode == 'mixed':
            pred['dates'] = '|'.join(bars[i][0] for i in support)
    return pred


def evaluate(pred, target):
    score = {}
    for m in METHODS:
        score[m + '_err'] = prior.error(pred[m], target)
        score[m + '_hit'] = int(prior.hit(pred[m], target))
    return score


def summarize(rows):
    for regime in ('screen', 'end'):
        part = [r for r in rows if r['regime'] == regime]
        groups = {'全部': part, **{k: [r for r in part if r['purpose'] == k] for k in prior.PURPOSES},
                  '排除裁切': [r for r in part if not r['cropped']],
                  '有群聚': [r for r in part if r['mixed_n']],
                  '底部有群聚': [r for r in part if r['mixed_n'] and r['purpose'] == '底部壓力']}
        for group, sub in groups.items():
            for m in METHODS:
                errors = [r[m+'_err'] for r in sub if r[m] is not None]
                delta = [r[m+'_hit'] - r['high_hit'] for r in sub]
                yield dict(sample='舊圖探索', regime=regime, group=group, method=m,
                           total=len(sub), drawn=len(errors), hits=sum(r[m+'_hit'] for r in sub),
                           gained=delta.count(1), lost=delta.count(-1),
                           median_pct=round(median(errors), 3) if errors else None)


def run():
    cases = prior.read(prior.OUT / 'verified_cases.csv')
    data = prior.prices({v['stock'] for v in cases})
    predictions = []
    for v in cases:
        bars = prior.chart(data[v['stock']], v['verified_upto'], v['chart'], v['verified_adjusted']=='1')
        if v['time_status'] == '無法核實':
            bars = []
        for regime, series in [('screen', prior.with_screen_last(bars, v)), ('end', bars)]:
            predictions.append((v, regime, len(series), draw(series, v['chart'])))
    rows = []
    for v, regime, n, pred in predictions:
        score = evaluate(pred, float(v['verified_level']))
        rows.append(dict(case=v['case'], stock=v['stock'], chart=v['chart'], upto=v['verified_upto'],
                         regime=regime, purpose=v['purpose'], cropped=int(v['screen_header_date']=='裁切'),
                         status=v['time_status'] if n or not v['verified_upto'] else '缺資料',
                         n=n, level=v['verified_level'], **pred, **score))
    save('lines.csv', rows)
    save('summary.csv', list(summarize(rows)))


if __name__ == '__main__':
    run()
