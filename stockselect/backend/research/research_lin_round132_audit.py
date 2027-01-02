"""第 132 輪獨立核對。從日行情匯出檔重建，未匯入選線程式。"""
import csv
import random
from collections import defaultdict
from statistics import median

import research_lin_round129_audit as prev
from research_lin_round129_audit import check, compare

OUT = prev.OUT.parent/'lin_round132'
METHODS = 'source day week month pure consensus'.split()


from datetime import datetime
from itertools import groupby


def frames(records, v):
    until = v['verified_upto']
    data = dict(day=[],week=[],month=[])
    if until not in records or v['time_status']=='無法核實':
        return data
    ref = records[until]
    daily = []
    for d,r in sorted(records.items()):
        if d>until:
            break
        factor = (r[-1]/r[3])/(ref[-1]/ref[3]) if int(v['verified_adjusted']) else 1
        daily.append((d,*(x*factor for x in r[:4])))
    screen = None
    if v['screen_open']:
        screen = (until,*(float(v['screen_'+f]) for f in ('open','high','low','close')))
    if v['chart']=='day' and screen:
        daily[-1] = screen

    def pack(items,fmt):
        for _,g in groupby(items,lambda x: datetime.strptime(x[0],'%Y-%m-%d').strftime(fmt)):
            d,o,h,l,c = zip(*g)
            yield d[-1],o[0],max(h),min(l),c[-1]

    data['week'] = list(pack(daily,'%G-%V'))[-104:]
    if v['chart']=='week':
        if screen:
            data['week'][-1] = screen
        if '盤中' in v['time_status']:
            daily.pop()
    data['day'] = daily[-250:]
    data['month'] = list(pack(daily,'%Y-%m'))[-60:]
    return data


def rebuild(series, source, target):
    vals = {}
    for name,bars in series.items():
        vals[name] = prev.rebuild(bars,name!='day',target)['mixed']
    order = list(dict.fromkeys([source,'week','day','month']))
    winner = None
    best = (1,0)
    for name in order:
        p = vals[name]
        if not p:
            continue
        errors = [round(abs(x/p-1)*100,9) for x in vals.values() if x]
        near = sorted(e for e in errors if e<=1)
        rank = (len(near),-round(sum(near)/len(near),9))
        if rank>best:
            best,winner = rank,name
    value = vals.get(winner)
    vals.update(source=vals[source],pure=value,consensus=value if winner else vals[source],
                votes=best[0] if winner else 0,chosen=winner or '')
    for name,bars in series.items():
        vals[name+'_n'] = len(bars)
        vals[name+'_end'] = bars[-1][0] if bars else ''
    return vals


def run():
    cases = check.read(check.OUT/'verified_cases.csv')
    rows = check.read(OUT/'lines.csv')
    baseline = [r for r in check.read(prev.OUT/'lines.csv') if r['regime']=='screen']
    raw = prev.archive({v['stock'] for v in cases})
    groups = defaultdict(list)
    rng = random.Random(132)
    assert len(rows)==63
    for v,row,old in zip(cases,rows,baseline,strict=True):
        end = v['verified_upto']
        series = frames(raw[v['stock']],v)
        label = float(v['verified_level'])
        pred = rebuild(series,v['chart'],label)
        assert pred==rebuild(series,v['chart'],rng.uniform(.01,50000))
        assert row['case']==old['case'] and row['source']==old['mixed']
        assert row[v['chart']+'_n']==old['n']
        assert all(b[0]<=end for bars in series.values() for b in bars)
        exp = {k:v[k] for k in ('case','purpose','stock','chart')}
        exp.update(level=v['verified_level'],upto=end,
                   status='缺資料' if end and not series['week'] else v['time_status'],**pred)
        for m in METHODS:
            err = round(abs(pred[m]/label-1)*100,9) if pred[m] else None
            exp[m+'_err'] = err
            exp[m+'_hit'] = int(err is not None and err<=1)
        compare(row,exp)
        groups['全部'].append(exp)
        groups[v['purpose']].append(exp)
        if v['chart']!='week' or '盤中' not in v['time_status']:
            groups['排除盤中週圖'].append(exp)
        if pred['pure']:
            groups['至少兩票'].append(exp)
            if v['purpose']=='底部壓力':
                groups['底部至少兩票'].append(exp)
    keys = {(g,m) for g in ('全部','底部壓力','頭部支撐','突破回測支撐','至少兩票','底部至少兩票','排除盤中週圖') for m in METHODS}
    summary = check.read(OUT/'summary.csv')
    for s in summary:
        g,m = s['group'],s['method']
        keys.remove((g,m))
        sub = groups[g]
        errors = [x[m+'_err'] for x in sub if x[m+'_err'] is not None]
        hits = {x['case'] for x in sub if x[m+'_hit']}
        base = {x['case'] for x in sub if x['source_hit']}
        compare(s,dict(group=g,method=m,sample='舊圖探索',total=len(sub),drawn=len(errors),
                       hits=len(hits),gained=len(hits-base),lost=len(base-hits),
                       median_pct=round(median(errors),3) if errors else None))
    assert not keys
    with (OUT/'audit.csv').open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f,lineterminator='\n').writerows([['核對','項數','差異'],
            ['逐圖欄位',len(rows)*len(rows[0]),0],['摘要欄位',len(summary)*len(summary[0]),0],
            ['前輪原圖選價及棒數',126,0],['隨機標價重算',63,0]])


if __name__=='__main__':
    run()
