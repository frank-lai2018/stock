"""第 132 輪。日、週、月各自選價，再檢查跨週期共識。"""
import csv
from datetime import date
from statistics import median

import research_lin_round129 as prev
from research_lin_round129 import prior

OUT = prev.OUT.parent/'lin_round132'
PERIODS = ('day','week','month')
METHODS = ('source', *PERIODS, 'pure','consensus')


def aggregate(days, period):
    groups = {}
    for d,o,h,l,c in days:
        key = date.fromisoformat(d).isocalendar()[:2] if period=='week' else d[:7]
        if key in groups:
            _,o,high,low,_ = groups[key]
            h,l = max(high,h),min(low,l)
        groups[key] = (d,o,h,l,c)
    return list(groups.values())[-(104 if period=='week' else 60):]


def charts(raw, v):
    end = v['verified_upto']
    if not end or end not in raw or v['time_status']=='無法核實':
        return {p:[] for p in PERIODS}
    scale = raw[end][4]/raw[end][3]
    days = []
    for d in sorted(t for t in raw if t<=end):
        o,h,l,c,ac = raw[d]
        factor = ac/c/scale if v['verified_adjusted']=='1' else 1
        days.append((d,o*factor,h*factor,l*factor,c*factor))
    if v['chart']=='day':
        days = prior.with_screen_last(days,v)
    weeks = aggregate(days,'week')
    if v['chart']=='week':
        weeks = prior.with_screen_last(weeks,v)
        if '盤中' in v['time_status']:
            days = days[:-1]
    return dict(day=days[-250:],week=weeks,month=aggregate(days,'month'))


def vote(values, source):
    priority = [source,'week','day','month']
    choices = []
    for name,p in values.items():
        if p is None:
            continue
        diffs = [prior.error(q,p) for q in values.values() if q is not None]
        valid = [x for x in diffs if x<=1]
        if len(valid)>=2:
            choices.append((-len(valid),round(sum(valid)/len(valid),9),priority.index(name),name))
    if not choices:
        return None,0,''
    n,_,_,name = min(choices)
    return values[name],-n,name


def draw(series, source):
    values = {p:prev.draw(series[p], 'day' if p=='day' else 'week')['mixed'] for p in PERIODS}
    pure,n,chosen = vote(values,source)
    return dict(**values,source=values[source],pure=pure,consensus=pure or values[source],
                votes=n,chosen=chosen)


def summarize(rows):
    groups = {'全部':rows,**{k:[x for x in rows if x['purpose']==k] for k in prior.PURPOSES}}
    groups['至少兩票'] = [x for x in rows if x['votes']]
    groups['底部至少兩票'] = [x for x in groups['至少兩票'] if x['purpose']=='底部壓力']
    groups['排除盤中週圖'] = [x for x in rows if not (x['chart']=='week' and '盤中' in x['status'])]
    for name,part in groups.items():
        for m in METHODS:
            errors = [x[m+'_err'] for x in part if x[m] is not None]
            delta = [x[m+'_hit']-x['source_hit'] for x in part]
            yield dict(sample='舊圖探索',group=name,method=m,total=len(part),drawn=len(errors),
                       hits=sum(x[m+'_hit'] for x in part),gained=delta.count(1),lost=delta.count(-1),
                       median_pct=round(median(errors),3) if errors else None)


def run():
    cases = prior.read(prior.OUT/'verified_cases.csv')
    raw = prior.prices({v['stock'] for v in cases})
    predictions = []
    for v in cases:
        series = charts(raw[v['stock']],v)
        pred = draw(series,v['chart'])
        for name,bars in series.items():
            pred[name+'_n'] = len(bars)
            pred[name+'_end'] = bars[-1][0] if bars else ''
        predictions.append((v,pred))
    rows = []
    for v,pred in predictions:
        label = float(v['verified_level'])
        status = v['time_status'] if pred['week_n'] or not v['verified_upto'] else '缺資料'
        row = dict(case=v['case'],stock=v['stock'],chart=v['chart'],upto=v['verified_upto'],
                   purpose=v['purpose'],level=v['verified_level'],status=status,**pred)
        for m in METHODS:
            row[m+'_err'] = prior.error(pred[m],label)
            row[m+'_hit'] = int(prior.hit(pred[m],label))
        rows.append(row)
    for name,data in [('lines',rows),('summary',list(summarize(rows)))]:
        with (OUT/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
            w = csv.DictWriter(f,fieldnames=data[0],lineterminator='\n')
            w.writeheader()
            w.writerows(data)


if __name__=='__main__':
    run()
