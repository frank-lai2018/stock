"""第 130 輪，由原始離線行情獨立核對結構選線。"""
import csv
import random
from collections import defaultdict
from statistics import median

import research_lin_round129_audit as prev
from research_lin_round129_audit import check, compare

OUT = prev.OUT.parent/'lin_round130'
METHODS = ['high','mixed','pure','structure']


def rebuild(bars, weekly, target):
    old = prev.rebuild(bars,weekly,target)
    size = len(bars)
    k = 2 if weekly else 5
    lows = [x[3] for x in bars]
    highs = [x[2] for x in bars]
    start = max(k,size-(52 if weekly else 120))
    pivots = [i for i in range(start,size-k) if min(lows[i-k:i+k+1])==lows[i]]
    floor = min((lows[i] for i in pivots),default=0)
    points = [i for i,j in zip(pivots,pivots[1:]+[size])
              if round(lows[i]/floor,10)<=1.15 and (j-i>k or lows[i]!=lows[j])]
    # 從左到右刪掉第一對不合格谷中較高的谷，重新檢查所有相鄰谷。
    while True:
        for a,b in zip(points,points[1:]):
            bounce = max(highs[a+1:b],default=0)/max(lows[a],lows[b])
            if b-a<2*k or round(bounce,10)<1.05:
                points.remove(a if lows[a]>=lows[b] else b)
                break
        else:
            break
    ans = dict(high=old['high'],mixed=old['mixed'],structure=old['high'],pure=None,
               shape='未分類',left='',right='',recovered=None,
               troughs='|'.join(bars[i][0] for i in points))
    if not points:
        return ans
    a,b = points[0],points[-1]
    peak,left = max((highs[i],i) for i in range(max(0,a-3*k),a))
    if a==b:
        band = sorted(lows[a-k:a+k+1])
        if round(band[k]/lows[a],10)>1.05 or round(peak/lows[a],10)<1.1:
            return ans
        if round(max(highs[b+1:])/lows[a],10)<1.1:
            return ans
        tag = '圓弧／U底'
    else:
        peak = max(highs[a+1:b])
        tag = '多重／不規則底'
        if len(points)==2:
            ratio = round(lows[b]/lows[a],10)
            if ratio>1.05:
                tag = 'N字底'
            elif ratio>=.95:
                tag = 'W底'
    reached = [d for d,_,_,_,c in bars[b+1:] if c>=peak]
    ans.update(shape=tag,pure=peak,structure=peak,left=bars[left][0],
               right=(reached+[bars[-1][0]])[0],recovered=int(bool(reached)))
    return ans


def run():
    cases = check.read(check.OUT/'verified_cases.csv')
    rows = check.read(OUT/'lines.csv')
    baseline = [r for r in check.read(prev.OUT/'lines.csv') if r['regime']=='screen']
    raw = prev.archive({x['stock'] for x in cases})
    groups = defaultdict(list)
    randomizer = random.Random(130)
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
        assert pred==rebuild(bars,weekly,randomizer.uniform(1,9999))
        assert all(row[k]==old[k] for k in ('case','high','mixed','n'))
        exp = {k:v[k] for k in ('case','purpose','stock','chart')}
        exp.update(n=len(bars),level=v['verified_level'],upto=end,
                   status='缺資料' if end and not bars else v['time_status'],**pred)
        for m in METHODS:
            err = round(abs(pred[m]/label-1)*100,9) if pred[m] else None
            exp[m+'_err'] = err
            exp[m+'_hit'] = int(err is not None and err<=1)
        compare(row,exp)
        for g in ('全部',v['purpose'],pred['shape'],v['purpose']+'_'+pred['shape']):
            groups[g].append(exp)
    expected = ['全部','底部壓力','頭部支撐','突破回測支撐']
    for tag in ('圓弧／U底','W底','N字底','多重／不規則底','未分類'):
        expected.extend([tag,'底部壓力_'+tag])
    keys = {(g,m) for g in expected for m in METHODS}
    summary = check.read(OUT/'summary.csv')
    for s in summary:
        g,m = s['group'],s['method']
        keys.remove((g,m))
        sub = groups[g]
        errors = [x[m+'_err'] for x in sub if x[m+'_err'] is not None]
        hits = {x['case'] for x in sub if x[m+'_hit']}
        high = {x['case'] for x in sub if x['high_hit']}
        compare(s,dict(group=g,method=m,sample='舊圖探索',total=len(sub),drawn=len(errors),
                       hits=len(hits),gained=len(hits-high),lost=len(high-hits),
                       median_pct=round(median(errors),3) if errors else None))
    assert not keys
    with (OUT/'audit.csv').open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f,lineterminator='\n').writerows([['核對','項數','差異'],
            ['逐圖欄位',len(rows)*len(rows[0]),0],['摘要欄位',len(summary)*len(summary[0]),0],
            ['前輪兩種基準',126,0],['隨機標價重算',63,0]])


if __name__=='__main__':
    run()
