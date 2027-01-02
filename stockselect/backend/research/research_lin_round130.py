"""第 130 輪，從完整底部區間提取結構頸線。"""
import csv
from statistics import median

import research_lin_round129 as prev
from research_lin_round129 import prior

OUT = prev.OUT.parent / 'lin_round130'
SHAPES = ('W底', 'N字底', '圓弧／U底', '多重／不規則底', '未分類')
METHODS = ('high','mixed','pure','structure')


def major(bars, period):
    r, span = (5,120) if period=='day' else (2,52)
    troughs = []
    for i, kind, low, _ in prior.pivots(bars,r):
        if kind!='L' or i < len(bars)-span:
            continue
        if troughs and i-troughs[-1]<=r and low==bars[troughs[-1]][3]:
            troughs.pop()
        troughs.append(i)
    if not troughs:
        return []
    floor = min(bars[i][3] for i in troughs)
    stack = []
    for i in troughs:
        if round(bars[i][3]/floor,10)>1.15:
            continue
        keep = True
        while stack:
            j = stack[-1]
            higher = max(bars[i][3],bars[j][3])
            if i-j>=2*r and round(max(x[2] for x in bars[j+1:i])/higher,10)>=1.05:
                break
            if bars[j][3]<bars[i][3]:
                keep = False
                break
            stack.pop()
        if keep:
            stack.append(i)
    return stack


def draw(bars, period):
    old = prev.draw(bars,period)
    ids = major(bars,period)
    pred = dict(high=old['high'],mixed=old['mixed'],pure=None,structure=old['high'],
                shape='未分類',troughs='|'.join(bars[i][0] for i in ids),
                left='',right='',recovered=None)
    if not ids:
        return pred
    r = 5 if period=='day' else 2
    a,b = ids[0],ids[-1]
    left = max(range(max(0,a-3*r),a),key=lambda i:(bars[i][2],i),default=None)
    if left is None:
        return pred
    low = bars[a][3]
    if len(ids)==1:
        broad = sum(round(x[3]/low,10)<=1.05 for x in bars[a-r:a+r+1])
        rebound = min(bars[left][2],max(x[2] for x in bars[a+1:]))
        if broad < r+1 or round(rebound/low,10)<1.1:
            return pred
        shape,p = SHAPES[2],bars[left][2]
    else:
        relative = round(bars[b][3]/low,10)
        shape = SHAPES[3] if len(ids)>2 or relative<.95 else SHAPES[int(relative>1.05)]
        p = max(x[2] for x in bars[a+1:b])
    end = next((x[0] for x in bars[b+1:] if x[4]>=p),None)
    pred.update(pure=p,structure=p,shape=shape,left=bars[left][0],
                right=end or bars[-1][0],recovered=int(end is not None))
    return pred


def score(pred, label):
    out = {}
    for key in METHODS:
        out[key+'_err'] = prior.error(pred[key],label)
        out[key+'_hit'] = int(prior.hit(pred[key],label))
    return out


def summarize(rows):
    groups = {'全部':rows,**{k:[x for x in rows if x['purpose']==k] for k in prior.PURPOSES}}
    for name in SHAPES:
        groups[name] = [x for x in rows if x['shape']==name]
        groups['底部壓力_'+name] = [x for x in groups[name] if x['purpose']=='底部壓力']
    for g,part in groups.items():
        for m in METHODS:
            err = [x[m+'_err'] for x in part if x[m] is not None]
            diff = [x[m+'_hit']-x['high_hit'] for x in part]
            yield dict(sample='舊圖探索',group=g,method=m,total=len(part),drawn=len(err),
                       hits=sum(x[m+'_hit'] for x in part),gained=diff.count(1),lost=diff.count(-1),
                       median_pct=round(median(err),3) if err else None)


def run():
    cases = prior.read(prior.OUT / 'verified_cases.csv')
    raw = prior.prices({v['stock'] for v in cases})
    predictions = []
    for v in cases:
        bars = prior.chart(raw[v['stock']],v['verified_upto'],v['chart'],v['verified_adjusted']=='1')
        bars = [] if v['time_status']=='無法核實' else prior.with_screen_last(bars,v)
        predictions.append((v,len(bars),draw(bars,v['chart'])))
    rows = [dict(case=v['case'],stock=v['stock'],chart=v['chart'],upto=v['verified_upto'],
                 status=v['time_status'] if n or not v['verified_upto'] else '缺資料',
                 purpose=v['purpose'],level=v['verified_level'],n=n,**pred,
                 **score(pred,float(v['verified_level']))) for v,n,pred in predictions]
    for name,data in [('lines',rows),('summary',list(summarize(rows)))]:
        with (OUT/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
            w = csv.DictWriter(f,fieldnames=data[0],lineterminator='\n')
            w.writeheader()
            w.writerows(data)


if __name__=='__main__':
    run()
