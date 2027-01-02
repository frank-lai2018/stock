"""第 129 輪獨立核對。只沿用前輪獨立行情重建及基準核對。"""
import csv
import random
from collections import defaultdict
from statistics import median

import research_lin_round128_audit as check

OUT = check.OUT.parent / 'lin_round129'
METHODS = 'line high body tips edges mixed'.split()


def archive(symbols):
    raw = defaultdict(dict)
    for name in ('lin_round49/prices_before.csv','lin_round38/prices.csv','lin_round74/prices.csv'):
        with (check.ROOT / '.local' / name).open(encoding='utf-8-sig', newline='') as f:
            for r in csv.reader(f):
                if r[0] in symbols and ('74/' not in name or r[1]=='2026-12-24'):
                    values = [float(r[i]) for i in (2,3,4,5,9)]
                    if min(values) > 0:
                        raw[r[0]][r[1]] = values
    return raw


def rebuild(bars, weekly, label):
    old = check.independent(bars, weekly, label)
    k = 2 if weekly else 5
    start = len(bars) - (26 if weekly else 60)
    highs = [j for j in range(k,len(bars)-k)
             if all(bars[j][2] >= bars[i][2] for i in range(j-k,j+k+1))]
    retained = [i for i,j in zip(highs,highs[1:]+[len(bars)])
                if i >= start and (j-i > k or bars[i][2] != bars[j][2])]

    def body(i):
        return max(bars[i][1], bars[i][4])

    values = dict(line=old['line'], high=old['high'], body=body(highs[-1]) if highs else None)
    for mode in ('tips','edges','mixed'):
        pairs = []
        for i in retained:
            if mode != 'edges':
                pairs.append((i,bars[i][2]))
            if mode != 'tips':
                pairs.append((i,body(i)))
        choices = []
        for _, center in pairs:
            members = {}
            for j,x in pairs:
                distance = round(abs(x / center - 1)*100,9)
                if distance <= 1:
                    members[j] = min(distance,members.get(j,2))
            count = len(members)
            if count > 1:
                choices.append((count,max(members),-round(sum(members.values())/count,9),
                                -abs(center-bars[-1][-1]),-center,tuple(sorted(members))))
        if choices:
            *_, neg, indices = max(choices)
            values[mode] = -neg
        else:
            indices = ()
            values[mode] = values['body'] if mode == 'edges' else old['high']
        values[mode+'_n'] = len(indices)
        if mode == 'mixed':
            values['dates'] = '|'.join(bars[j][0] for j in indices)
    return values


def compare(actual, expected):
    if actual.keys() != expected.keys():
        raise ValueError(actual.keys() ^ expected.keys())
    for key, value in expected.items():
        if actual[key] != ('' if value is None else str(value)):
            raise ValueError((actual.get('case'), key, actual[key], value))


def run():
    cases = check.read(check.OUT / 'verified_cases.csv')
    baseline = check.read(check.OUT / 'lines.csv')
    rows = check.read(OUT / 'lines.csv')
    raw = archive({v['stock'] for v in cases})
    assert len(rows) == 126 and len(cases) == len(baseline) == 63
    rng = random.Random(129)
    groups = defaultdict(list)
    for i, row in enumerate(rows):
        v = cases[i//2]
        weekly = v['chart']=='week'
        end = v['verified_upto']
        bars = check.candles(raw[v['stock']], end, weekly, int(v['verified_adjusted']))
        if v['time_status']=='無法核實':
            bars = []
        regime = ('screen','end')[i%2]
        if regime=='screen' and bars and v['screen_open']:
            bars[-1] = (bars[-1][0], *(float(v['screen_'+s]) for s in ('open','high','low','close')))
        target = float(v['verified_level'])
        pred = rebuild(bars, weekly, target)
        assert pred == rebuild(bars, weekly, rng.uniform(.1,10000))
        if regime=='end':
            for m in ('line','high'):
                assert baseline[i//2][m] == (str(pred[m]) if pred[m] is not None else '')
        exp = {k:v[k] for k in ('case','stock','purpose','chart')}
        exp.update(regime=regime, n=len(bars), upto=end, level=v['verified_level'],
                   status='缺資料' if not bars and end else v['time_status'],
                   cropped=int(v['screen_header_date']=='裁切'), **pred)
        for m in METHODS:
            err = None if pred[m] is None else round(100*abs(pred[m]/target-1),9)
            exp[m+'_err'] = err
            exp[m+'_hit'] = int(err is not None and err<=1)
        compare(row,exp)
        names = ['全部',v['purpose']]
        if not exp['cropped']:
            names.append('排除裁切')
        if exp['mixed_n']:
            names.append('有群聚')
            if v['purpose']=='底部壓力':
                names.append('底部有群聚')
        for name in names:
            groups[regime,name].append(exp)

    summaries = check.read(OUT / 'summary.csv')
    pending = {(r,g,m) for r in ('screen','end') for m in METHODS
               for g in ('全部','底部壓力','頭部支撐','突破回測支撐','排除裁切','有群聚','底部有群聚')}
    for actual in summaries:
        r,g,m = (actual[k] for k in ('regime','group','method'))
        pending.remove((r,g,m))
        sub = groups[r,g]
        hits = {v['case'] for v in sub if v[m+'_hit']}
        old = {v['case'] for v in sub if v['high_hit']}
        errors = [v[m+'_err'] for v in sub if v[m+'_err'] is not None]
        compare(actual,dict(sample='舊圖探索',regime=r,group=g,method=m,total=len(sub),
                            drawn=len(errors),hits=len(hits),gained=len(hits-old),lost=len(old-hits),
                            median_pct=round(median(errors),3) if errors else None))
    assert not pending
    with (OUT / 'audit.csv').open('w', encoding='utf-8-sig', newline='') as f:
        csv.writer(f,lineterminator='\n').writerows([
            ['核對','項數','差異'],['逐圖欄位',len(rows)*len(rows[0]),0],
            ['摘要欄位',len(summaries)*len(summaries[0]),0],
            ['第128輪日終基準',126,0],['隨機標價重算',len(rows),0]])


if __name__ == '__main__':
    run()
