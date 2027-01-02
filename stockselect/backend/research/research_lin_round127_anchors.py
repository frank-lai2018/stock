"""Post-study explanation only. Locate similar highs and lows on the chart, using the answer."""
import json
from research_lin_round127 import OUT, hit, pivots, save


def run():
    page = (OUT/'practice.html').read_text(encoding='utf8')
    cards = json.loads(page.split('const data=')[1].split(';\nconst $')[0])
    anchors = []
    counts = []
    for num, r in enumerate(cards, 1):
        b = r['bars']
        if not b:
            continue
        candidates = list(pivots(b, 5 if r['chart'] == 'day' else 2))
        label = float(r['level'])
        summary = dict(case=num, stock=r['stock'], upto=r['upto'], level=label)
        kinds = set()
        for i, kind, wick, edge in candidates:
            if not (hit(wick, label) or hit(edge, label)):
                continue
            kinds.add(kind)
            anchors.append(dict(**summary, date=b[i][0], kind=kind, wick=wick, edge=edge,
                                wick_near=int(hit(wick, label)), body_near=int(hit(edge, label)),
                                bars_ago=len(b)-1-i))
        flags = {}
        for kind in ('H', 'L'):
            prices = {v for _, k, w, e in candidates if kind == k for v in (w, e)}
            flags['n_'+kind] = len(prices)
            flags['has_'+kind] = int(kind in kinds)
        counts.append(dict(**summary, **flags))
    save('anchors', anchors)
    save('anchor_counts', counts)
    for k in ('H', 'L'):
        print(k, sum(r['has_'+k] for r in counts), sum(r['n_'+k] for r in counts))
    print('both', sum(r['has_H']*r['has_L'] for r in counts))
    print('wick only', len(set(r['case'] for r in anchors if r['wick_near'])))
    print('edge only', len(set(r['case'] for r in anchors if r['body_near'])))


if __name__ == '__main__':
    run()
