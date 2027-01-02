"""第 134 輪獨立核對。從原始行情匯出檔重建，僅沿用既有獨立核對程式。"""
import csv
import random
from collections import defaultdict
from statistics import median

import research_lin_round132_audit as previous
from research_lin_round132_audit import check, compare

OUT = check.OUT.parent/'lin_round134'
METHODS = 'high major recent_live live_major age_major break_major consensus'.split()


def archive(stocks):
    raw = defaultdict(dict)
    ids = {s.encode('ascii') for s in stocks}
    assert all(len(x)==4 for x in ids)
    for name in ('lin_round49/prices_before.csv','lin_round38/prices.csv','lin_round74/prices.csv'):
        with (check.ROOT/'.local'/name).open('rb') as f:
            lines = (b.decode('utf8') for b in f if b[:4] in ids and b[4:5]==b',')
            for r in csv.reader(lines):
                if 'round74' in name and r[1]!='2026-12-24':
                    continue
                px = list(map(float,r[2:6]+[r[9]]))
                if all(p>0 for p in px):
                    raw[r[0]][r[1]] = px
    return raw


def rebuild(bars, weekly):
    radius = 2 if weekly else 5
    horizon = 26 if weekly else 60
    n = len(bars)
    peaks = []
    for j in range(radius,n-radius):
        day,_,price,_,_ = bars[j]
        if any(bars[t][2]>price for t in range(j-radius,j+radius+1)):
            continue
        left = min(row[3] for row in bars[:j][-2*radius:])
        right = min(row[3] for row in bars[j+1:][:2*radius])
        strength = round(min(price-left,price-right)/price*100,9)
        streak = 0
        held = None
        for k,bar in enumerate(bars[j+1:],j+1):
            streak = streak+1 if bar[-1]>price*1.01 else 0
            if streak==2:
                held = k
                break
        age_limit = j < n-horizon-1
        break_limit = held is not None and held<n-radius
        peaks.append(dict(date=day,price=price,age=n-j-1,left_low=left,right_low=right,
                          strength=strength,held='' if held is None else bars[held][0],
                          aged=int(age_limit),broken=int(break_limit),live=int(not (age_limit or break_limit))))
    by_power = sorted(reversed(peaks),key=lambda p:-p['strength'])
    by_time = list(reversed(peaks))
    pred = dict(n=n,peaks=len(peaks),live_count=sum(p['live'] for p in peaks))
    for m in METHODS[:-1]:
        ranking = by_time if m in ('high','recent_live') else by_power
        winner = None
        for p in ranking:
            if m in ('age_major','live_major','recent_live') and p['aged']:
                continue
            if m in ('break_major','live_major','recent_live') and p['broken']:
                continue
            winner = p
            break
        pred[m] = winner['price'] if winner else None
        pred[m+'_date'] = winner['date'] if winner else ''
    return pred,peaks


def evaluate(bars,period,target):
    pred,peaks = rebuild(bars[period],period=='week')
    pred['consensus'] = previous.rebuild(bars,period,target)['consensus']
    metrics = {}
    for m in METHODS:
        err = None if pred[m] is None else round(100*abs(pred[m]/target-1),9)
        metrics[m+'_err'] = err
        metrics[m+'_hit'] = int(err is not None and err<=1)
    hits = [p['live'] for p in peaks if round(100*abs(p['price']/target-1),9)<=1]
    metrics.update(any_peak=int(len(hits)>0),any_live=int(1 in hits))
    return pred,peaks,metrics


def audit_summary(groups):
    summary = check.read(OUT/'summary.csv')
    pending = {(g,m) for g in groups for m in METHODS}
    for row in summary:
        g,m = row['group'],row['method']
        pending.remove((g,m))
        sub = groups[g]
        errors = [x[m+'_err'] for x in sub if x[m+'_err'] is not None]
        wins = sum(x[m+'_hit'] for x in sub)
        delta = [x[m+'_hit']-x['consensus_hit'] for x in sub]
        d2 = [x[m+'_hit']-x['major_hit'] for x in sub]
        compare(row,dict(group=g,method=m,sample='舊圖探索',total=len(sub),drawn=len(errors),
                         hits=wins,pct=round(100*wins/len(sub),3) if sub else None,
                         median_pct=round(median(errors),3) if errors else None,
                         gain=delta.count(1),loss=delta.count(-1),
                         vs_major_gain=d2.count(1),vs_major_loss=d2.count(-1),
                         any_peak=sum(r['any_peak'] for r in sub),any_live=sum(r['any_live'] for r in sub)))
    assert not pending and len(summary)==56
    return len(summary)*len(summary[0])


def run():
    verified = check.read(check.OUT/'verified_cases.csv')
    old = [r for r in check.read(previous.prev.OUT/'lines.csv') if r['regime']=='screen']
    base = check.read(previous.OUT/'lines.csv')
    rows = check.read(OUT/'lines.csv')
    details = check.read(OUT/'peaks.csv')
    assert len(rows)==63
    raw = archive({v['stock'] for v in verified})
    expected_details = []
    rng = random.Random(134)
    groups = {g:[] for g in ('全部','底部壓力','突破回測支撐','頭部支撐','底部日','底部週','底部首次','底部皆出線')}
    for v,row,a,b in zip(verified,rows,old,base,strict=True):
        period = v['chart']
        frames = previous.frames(raw[v['stock']],v)
        assert all(not bars or bars[-1][0]<=v['verified_upto'] for bars in frames.values())
        pred,peaks,scores = evaluate(frames,period,float(v['verified_level']))
        fake = evaluate(frames,period,rng.uniform(.01,99999))
        assert (pred,peaks)==fake[:2]
        assert v['case']==a['case']==b['case']==row['case']
        assert row['high']==a['high'] and row['consensus']==b['consensus']
        exp = {k:v[k] for k in ('case','stock','chart','purpose','shown','video','second')}
        exp.update(level=v['verified_level'],upto=v['verified_upto'],
                   status='缺資料' if v['verified_upto'] and not frames[period] else v['time_status'],
                   **pred,**scores)
        compare(row,exp)
        expected_details.extend(dict(case=v['case'],stock=v['stock'],**p) for p in peaks)
        groups['全部'].append(exp)
        groups[v['purpose']].append(exp)
        if v['purpose']=='底部壓力':
            groups['底部週' if period=='week' else '底部日'].append(exp)
            if pred['live_major'] is not None and pred['consensus'] is not None:
                groups['底部皆出線'].append(exp)
    for actual,want in zip(details,expected_details,strict=True):
        compare(actual,want)
    by_stock = defaultdict(list)
    for r in groups['底部壓力']:
        by_stock[r['stock']].append(r)
    for same in by_stock.values():
        groups['底部首次'].append(min(same,key=lambda r:(r['shown'],r['video'],int(r['second']),int(r['case']))))
    count = audit_summary(groups)
    with (OUT/'audit.csv').open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f,lineterminator='\n').writerows([['核對','項數','差異'],
            ['逐圖欄位',len(rows)*len(rows[0]),0],['逐峰欄位',len(details)*len(details[0]),0],
            ['摘要欄位',count,0],['前輪兩種基準',126,0],['隨機標價重算',63,0]])
    print('獨立核對通過',len(rows),'張圖',len(details),'個波峰')


if __name__=='__main__':
    run()
