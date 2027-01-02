"""第 133 輪。先固定選線，再觀察公開後行情。"""
import csv
from bisect import bisect_right
from collections import defaultdict
from statistics import median, mean

import research_lin_round132 as prev
from research_lin_round132 import prior

OUT = prev.OUT.parent/'lin_round133'
EVENTS = ('breakout','retest','failure')


def outcomes(stocks):
    dates = set()
    raw = defaultdict(dict)
    with (prior.CACHE/'lin_round74/prices.csv').open(encoding='utf-8-sig',newline='') as f:
        it = csv.reader(f)
        cols = next(it)
        assert [cols[i] for i in (5,8,9)]==['close','adj_low','adj_close']
        for r in it:
            dates.add(r[1])
            if r[0] in stocks:
                values = tuple(float(r[i]) for i in (5,8,9))
                if min(values)>0:
                    raw[r[0]][r[1]] = values
    return sorted(dates),raw


def observe(data, days, upto, start, p):
    out = dict(base='',already=None,available=0,reason='',state='',follow=None)
    for name in EVENTS:
        out[name] = ''
        out[name+'_pct'] = None
    i = bisect_right(days,start)-1
    if not p:
        out.update(state='無線',reason='未核實或無線')
    elif not days or i<0 or start>days[-1] or upto not in data or days[i] not in data:
        out.update(state='資料不足',reason='缺基準行情')
    if out['state']:
        return out
    scale = data[upto][0]/data[upto][2]
    path = []
    for d in days[i:i+21]:
        if d not in data:
            out['reason'] = '缺日'
            break
        _,low,close = data[d]
        path.append((d,low*scale,close*scale))
    n = len(path)-1
    if n<20 and not out['reason']:
        out['reason'] = '資料末端'
    threshold = p*1.01
    out.update(base=path[0][0],already=int(path[0][2]>threshold),available=n)
    b = next((j for j in range(1,min(n,10)+1) if path[j-1][2]<=threshold<path[j][2]),None)
    if b is None:
        out['state'] = '未突破' if n>=10 else '觀察不足'
        return out
    out.update(state='突破',follow=min(n-b,5))
    found = {'breakout':b}
    for j in range(b+1,min(n,b+5)+1):
        _,low,close = path[j]
        if close<p*.99:
            found['failure'] = j
            break
        if low<=threshold and close>=p:
            found.setdefault('retest',j)
    for name,j in found.items():
        out[name] = path[j][0]
        if j+5<=n:
            out[name+'_pct'] = round((path[j+5][2]/path[j][2]-1)*100,6)
    return out


def summarize(rows):
    for g in ('全部',*prior.PURPOSES):
        part = [r for r in rows if g=='全部' or r['purpose']==g]
        errs = [r['err'] for r in part if r['err'] is not None]
        for name in EVENTS:
            changes = [r[name+'_pct'] for r in part if r[name+'_pct'] is not None]
            yield dict(sample='舊圖探索',group=g,total=len(part),drawn=len(errs),
                       hits=sum(r['hit'] for r in part),median_err=round(median(errs),3) if errs else None,
                       event=name,events=sum(bool(r[name]) for r in part),complete=len(changes),
                       positive=sum(x>0 for x in changes),mean_pct=round(mean(changes),3) if changes else None,
                       median_pct=round(median(changes),3) if changes else None)


def run():
    cases = prior.read(prior.OUT/'verified_cases.csv')
    stocks = {v['stock'] for v in cases}
    raw = prior.prices(stocks)
    frozen = [prev.draw(prev.charts(raw[v['stock']],v),v['chart'])['consensus'] for v in cases]
    days,data = outcomes(stocks)
    rows = []
    for v,p in zip(cases,frozen,strict=True):
        upto = v['verified_upto']
        start = max(upto,v['shown'])
        label = float(v['verified_level'])
        events = observe(data[v['stock']],days,upto,start,p)
        rows.append(dict(case=v['case'],stock=v['stock'],chart=v['chart'],purpose=v['purpose'],
                         upto=upto,shown=v['shown'],start=start,status=v['time_status'],price=p,
                         level=v['verified_level'],err=prior.error(p,label),hit=int(prior.hit(p,label)),**events))
    for name,data in [('lines',rows),('summary',list(summarize(rows)))]:
        with (OUT/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
            w = csv.DictWriter(f,fieldnames=data[0],lineterminator='\n')
            w.writeheader()
            w.writerows(data)


if __name__=='__main__':
    run()
