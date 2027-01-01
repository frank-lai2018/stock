"""第 131 輪獨立核對。從日行情匯出檔重建，未匯入選線程式。"""
import csv
import random
from collections import defaultdict
from statistics import median

import research_lin_round129_audit as prev
from research_lin_round129_audit import check, compare

OUT = prev.OUT.parent/'lin_round131'
METHODS = 'high mixed rise fall pure trend'.split()


def rebuild(bars, weekly, label):
    old = prev.rebuild(bars, weekly, label)
    k, width = (2,26) if weekly else (5,60)
    size = len(bars)
    result = dict(high=old['high'], mixed=old['mixed'])
    candidates = set()
    valid = {}
    for name, column, sign in [('rise',3,1), ('fall',2,-1)]:
        series = [sign*b[column] for b in bars]
        ids = [i for i in range(max(size-width,k),size-k)
               if series[i]==min(series[i-k:i+k+1])]
        if name=='fall':
            for i in ids:
                candidates.update((bars[i][2],max(bars[i][1],bars[i][4])))
        result[name+'_anchors'] = ''
        pairs = [(i,ids[-1]) for i in ids if ids[-1]-i > k]
        if not pairs:
            continue
        a,b = pairs[-1]
        x,y = series[a],series[b]
        if y<=x:
            continue
        bound = .99 if sign==1 else 1.01
        if any(sign*bars[j][-1] < bound*(x*(b-j)+y*(j-a))/(b-a) for j in range(a+1,b)):
            continue
        valid[name] = (a,b,sign*x,sign*y)
        result[name+'_anchors'] = bars[a][0]+'|'+bars[b][0]

    choices = defaultdict(list)
    for p in candidates:
        offsets = {}
        gap = abs(p-old['mixed'])
        for name,(a,b,x,y) in valid.items():
            pos = round((p-x)*(b-a)/(y-x)+a,9)
            offset = round(pos-(size-1),9)
            if pos > b and -k <= offset <= k:
                offsets[name] = offset
                choices[name].append((abs(offset),gap,p))
        if offsets:
            choices['all'].append((-len(offsets),min(map(abs,offsets.values())),gap,p,offsets))
    for name in ('rise','fall'):
        result[name] = sorted(choices[name])[0][-1] if choices[name] else old['mixed']
    best, offsets = min(choices['all'])[-2:] if choices['all'] else (None,{})
    result.update(pure=best,trend=best if best is not None else old['mixed'],
                  rise_offset=offsets.get('rise'),fall_offset=offsets.get('fall'))
    return result


def run():
    cases = check.read(check.OUT/'verified_cases.csv')
    rows = check.read(OUT/'lines.csv')
    baseline = [r for r in check.read(prev.OUT/'lines.csv') if r['regime']=='screen']
    raw = prev.archive({v['stock'] for v in cases})
    groups = defaultdict(list)
    rng = random.Random(131)
    assert len(rows)==63
    for v,row,old in zip(cases,rows,baseline,strict=True):
        weekly = v['chart']=='week'
        end = v['verified_upto']
        bars = check.candles(raw[v['stock']],end,weekly,int(v['verified_adjusted']))
        if v['time_status']=='無法核實':
            bars = []
        if bars and v['screen_open']:
            bars[-1] = (bars[-1][0],*(float(v['screen_'+s]) for s in ('open','high','low','close')))
        label = float(v['verified_level'])
        pred = rebuild(bars,weekly,label)
        assert pred == rebuild(bars,weekly,rng.uniform(.01,50000))
        assert all(row[k]==old[k] for k in ('case','high','mixed','n'))
        exp = {k:v[k] for k in ('case','purpose','stock','chart')}
        exp.update(n=len(bars),level=v['verified_level'],upto=end,
                   status='缺資料' if end and not bars else v['time_status'],**pred)
        for m in METHODS:
            err = round(abs(pred[m]/label-1)*100,9) if pred[m] else None
            exp[m+'_err'] = err
            exp[m+'_hit'] = int(err is not None and err<=1)
        compare(row,exp)
        groups['全部'].append(exp)
        groups[v['purpose']].append(exp)
        if pred['pure']:
            groups['有交會'].append(exp)
            if v['purpose']=='底部壓力':
                groups['底部有交會'].append(exp)
    keys = {(g,m) for g in ('全部','底部壓力','頭部支撐','突破回測支撐','有交會','底部有交會') for m in METHODS}
    summary = check.read(OUT/'summary.csv')
    for s in summary:
        g,m = s['group'],s['method']
        keys.remove((g,m))
        sub = groups[g]
        errors = [x[m+'_err'] for x in sub if x[m+'_err'] is not None]
        hits = {x['case'] for x in sub if x[m+'_hit']}
        base = {x['case'] for x in sub if x['mixed_hit']}
        compare(s,dict(group=g,method=m,sample='舊圖探索',total=len(sub),drawn=len(errors),
                       hits=len(hits),gained=len(hits-base),lost=len(base-hits),
                       median_pct=round(median(errors),3) if errors else None))
    assert not keys
    with (OUT/'audit.csv').open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f,lineterminator='\n').writerows([['核對','項數','差異'],
            ['逐圖欄位',len(rows)*len(rows[0]),0],['摘要欄位',len(summary)*len(summary[0]),0],
            ['前輪兩種基準',126,0],['隨機標價重算',63,0]])


if __name__=='__main__':
    run()
