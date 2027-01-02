"""另由原始行情重算第 133 輪，僅使用前輪獨立核對程式。"""
import csv
from collections import defaultdict
from statistics import median, mean
import random

import research_lin_round129_audit as raw
import research_lin_round132_audit as prev
from research_lin_round132_audit import check, compare

OUT = prev.OUT.parent/'lin_round133'


def market(stocks):
    dates = set()
    archive = defaultdict(dict)
    with (check.ROOT/'.local/lin_round74/prices.csv').open(encoding='utf-8-sig') as f:
        reader = csv.reader(f)
        cols = next(reader)
        for row in reader:
            dates.add(row[1])
            if row[0] in stocks:
                px = {k:float(row[cols.index(k)]) for k in ('close','adj_close','adj_low')}
                if all(x>0 for x in px.values()):
                    archive[row[0]][row[1]] = px
    return sorted(dates),archive


def classify(days, prices, price, end, anchor):
    answer = dict(base='',available=0,already=None,follow=None,reason='',state='',
                  breakout='',failure='',retest='',breakout_pct=None,failure_pct=None,retest_pct=None)
    left = sum(d<=anchor for d in days)-1
    if price is None:
        answer.update(state='無線',reason='未核實或無線')
        return answer
    if left<0 or anchor>days[-1] or days[left] not in prices or end not in prices:
        answer.update(state='資料不足',reason='缺基準行情')
        return answer
    span = days[left:left+21]
    length = next((i for i,d in enumerate(span) if d not in prices),len(span))
    if length<len(span):
        answer['reason'] = '缺日'
    elif length<21:
        answer['reason'] = '資料末端'
    span = span[:length]
    ratio = prices[end]['close']/prices[end]['adj_close']
    c = [prices[d]['adj_close']*ratio for d in span]
    lows = [prices[d]['adj_low']*ratio for d in span]
    above = [x>1.01*price for x in c]
    answer.update(base=span[0],available=length-1,already=int(above[0]))
    moves = [i for i in range(1,min(length,11)) if above[i] and not above[i-1]]
    if not moves:
        answer['state'] = '觀察不足' if length<=10 else '未突破'
        return answer
    t = moves[0]
    window = list(range(t+1,min(t+6,length)))
    answer.update(state='突破',follow=len(window))
    fail = min((i for i in window if c[i]<.99*price),default=length)
    test = min((i for i in window if i<fail and c[i]>=price and lows[i]<=1.01*price),default=length)
    for name,i in [('breakout',t),('failure',fail),('retest',test)]:
        if i<length:
            answer[name] = span[i]
            if i+5<length:
                answer[name+'_pct'] = round(100*(c[i+5]/c[i]-1),6)
    return answer


def run():
    cases = check.read(check.OUT/'verified_cases.csv')
    rows = check.read(OUT/'lines.csv')
    prior = check.read(prev.OUT/'lines.csv')
    symbols = {x['stock'] for x in cases}
    archive = raw.archive(symbols)
    dates,prices = market(symbols)
    rng = random.Random(133)
    assert len(rows)==63
    groups = defaultdict(list)
    for v,row,last in zip(cases,rows,prior,strict=True):
        bars = prev.frames(archive[v['stock']],v)
        label = float(v['verified_level'])
        p = prev.rebuild(bars,v['chart'],label)['consensus']
        assert prev.rebuild(bars,v['chart'],rng.uniform(.5,50000))['consensus']==p
        assert row['price']==last['consensus'] and row['case']==last['case']
        end = v['verified_upto']
        anchor = max(v['shown'],end)
        events = classify(dates,prices[v['stock']],p,end,anchor)
        err = round(abs(p/label-1)*100,9) if p else None
        exp = {k:v[k] for k in ('case','purpose','stock','chart','shown')}
        exp.update(upto=end,start=anchor,status=v['time_status'],level=v['verified_level'],price=p,
                   err=err,hit=int(err is not None and err<=1),**events)
        compare(row,exp)
        groups['全部'].append(exp)
        groups[v['purpose']].append(exp)
    totals = check.read(OUT/'summary.csv')
    pending = {(k,m) for k in groups for m in ('breakout','failure','retest')}
    for s in totals:
        k,m = s['group'],s['event']
        pending.remove((k,m))
        part = groups[k]
        results = [r[m+'_pct'] for r in part if r[m+'_pct'] is not None]
        errors = [r['err'] for r in part if r['err'] is not None]
        compare(s,dict(group=k,event=m,sample='舊圖探索',total=len(part),drawn=len(errors),
                       hits=len([v for v in errors if v<=1]),median_err=round(median(errors),3) if errors else None,
                       events=len([v for v in part if v[m]]),complete=len(results),
                       positive=len([v for v in results if v>0]),mean_pct=round(mean(results),3) if results else None,
                       median_pct=round(median(results),3) if results else None))
    assert not pending
    with (OUT/'audit.csv').open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f,lineterminator='\n').writerows([['核對','項數','差異'],
            ['逐圖欄位',len(rows)*len(rows[0]),0],['摘要欄位',len(totals)*len(totals[0]),0],
            ['前輪固定選價',63,0],['隨機標價重算',63,0]])


if __name__=='__main__':
    run()
