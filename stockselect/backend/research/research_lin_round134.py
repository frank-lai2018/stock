"""第 134 輪：只用截圖時已能確認的波峰重畫壓力線。"""
import csv
from collections import defaultdict
from statistics import median

import research_lin_round132 as prev
from research_lin_round132 import prior

OUT = prior.OUT.parent/'lin_round134'
METHODS = ('high', 'major', 'recent_live', 'live_major', 'age_major', 'break_major', 'consensus')
INPUTS = ('verified_upto', 'verified_adjusted', 'time_status', 'chart',
          'screen_open', 'screen_high', 'screen_low', 'screen_close')


def load_prices(symbols):
    """只解析目標股票。與第 128 輪相同的檔案順序及末日補價。"""
    wanted = {s.encode() for s in symbols}
    result = defaultdict(dict)
    paths = ('lin_round49/prices_before.csv','lin_round38/prices.csv','lin_round74/prices.csv')
    for j, filename in enumerate(paths):
        with (prior.CACHE/filename).open('rb') as stream:
            cols = next(stream).decode('utf-8-sig').strip().split(',')
            keys = [cols.index(x) for x in ('open','high','low','close','adj_close')]
            for line in stream:
                if line.partition(b',')[0] not in wanted:
                    continue
                row = line.split(b',')
                if j==2 and row[1]!=b'2026-12-24':
                    continue
                price = tuple(float(row[k]) for k in keys)
                if min(price)>0:
                    result[row[0].decode()][row[1].decode()] = price
    return result


def describe(bars, i, radius, expiry):
    price = bars[i][2]
    left = min(x[3] for x in bars[max(0,i-2*radius):i])
    right = min(x[3] for x in bars[i+1:i+1+2*radius])
    strength = round((price-max(left,right))/price*100,9)
    # 嚴格大於 101%，不把峰當根計入。
    held = next((j for j in range(i+2,len(bars))
                 if min(bars[j-1][4],bars[j][4]) > 1.01*price), None)
    age = len(bars)-1-i
    old = age>expiry
    broken = held is not None and len(bars)-1-held>=radius
    return dict(date=bars[i][0],price=price,age=age,left_low=left,right_low=right,
                strength=strength,held=bars[held][0] if held is not None else '',
                aged=int(old),broken=int(broken),live=int(not old and not broken))


def draw(bars, period):
    radius,expiry = (5,60) if period=='day' else (2,26)
    peaks = [describe(bars,i,radius,expiry) for i,k,_,_ in prior.pivots(bars,radius) if k=='H']
    live = [p for p in peaks if p['live']]

    def strongest(pool):
        return max(pool,key=lambda p:(p['strength'],p['date']),default=None)

    winners = dict(high=peaks[-1] if peaks else None, major=strongest(peaks),
                   recent_live=live[-1] if live else None, live_major=strongest(live),
                   age_major=strongest(p for p in peaks if not p['aged']),
                   break_major=strongest(p for p in peaks if not p['broken']))
    pred = dict(n=len(bars),peaks=len(peaks),live_count=len(live))
    for method,win in winners.items():
        pred[method] = win['price'] if win else None
        pred[method+'_date'] = win['date'] if win else ''
    return pred,peaks


def predict(raw, meta):
    frames = prev.charts(raw,meta)
    period = meta['chart']
    pred,peaks = draw(frames[period],period)
    pred['consensus'] = prev.draw(frames,period)['consensus']
    return pred,peaks


def score(pred, peaks, level):
    scores = {}
    for method in METHODS:
        scores[method+'_err'] = prior.error(pred[method],level)
        scores[method+'_hit'] = int(prior.hit(pred[method],level))
    covered = [p for p in peaks if prior.hit(p['price'],level)]
    scores.update(any_peak=int(bool(covered)),any_live=int(any(p['live'] for p in covered)))
    return scores


def groups(rows):
    bottom = [x for x in rows if x['purpose']=='底部壓力']
    first = {}
    for x in sorted(bottom,key=lambda r:(r['shown'],r['video'],int(r['second']),int(r['case']))):
        first.setdefault(x['stock'],x)
    return {'全部':rows,**{p:[r for r in rows if r['purpose']==p] for p in prior.PURPOSES},
            '底部日':[x for x in bottom if x['chart']=='day'],
            '底部週':[x for x in bottom if x['chart']=='week'],
            '底部首次':list(first.values()),
            '底部皆出線':[x for x in bottom if x['live_major'] is not None and x['consensus'] is not None]}


def summarize(rows):
    for group,part in groups(rows).items():
        for m in METHODS:
            err = [x[m+'_err'] for x in part if x[m+'_err'] is not None]
            hits = {x['case'] for x in part if x[m+'_hit']}
            base = {x['case'] for x in part if x['consensus_hit']}
            major = {x['case'] for x in part if x['major_hit']}
            yield dict(sample='舊圖探索',group=group,method=m,total=len(part),drawn=len(err),hits=len(hits),
                       pct=round(100*len(hits)/len(part),3) if part else None,
                       median_pct=round(median(err),3) if err else None,
                       gain=len(hits-base),loss=len(base-hits),
                       vs_major_gain=len(hits-major),vs_major_loss=len(major-hits),
                       any_peak=sum(x['any_peak'] for x in part),any_live=sum(x['any_live'] for x in part))


def save(name,rows):
    with (OUT/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w = csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def run():
    cases = prior.read(prior.OUT/'verified_cases.csv')
    raw = load_prices({x['stock'] for x in cases})
    predictions = [predict(raw[x['stock']],{k:x[k] for k in INPUTS}) for x in cases]
    rows,details = [],[]
    for x,(pred,peaks) in zip(cases,predictions,strict=True):
        meta = {k:x[k] for k in ('case','stock','chart','purpose','shown','video','second')}
        cols = score(pred,peaks,float(x['verified_level']))
        status = '缺資料' if not pred['n'] and x['verified_upto'] else x['time_status']
        rows.append(dict(**meta,upto=x['verified_upto'],status=status,level=x['verified_level'],**pred,**cols))
        details.extend(dict(case=x['case'],stock=x['stock'],**p) for p in peaks)
    save('lines',rows)
    save('peaks',details)
    save('summary',list(summarize(rows)))


if __name__=='__main__':
    run()
