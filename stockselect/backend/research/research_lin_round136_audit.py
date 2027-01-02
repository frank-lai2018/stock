"""第 136、137 輪獨立核對。不匯入兩輪的選線程式，從行情重建轉折、投票、反應和摘要。"""
import sys as _sys; from pathlib import Path as _Path; [_sys.path.insert(0, _p) for _p in (str(_Path(__file__).resolve().parents[1]), str(_Path(__file__).resolve().parent)) if _p not in _sys.path]
from collections import defaultdict
from itertools import groupby
from statistics import median
import csv
import random

import research_lin_round132_audit as frames132
import research_lin_round134_audit as raw134
from research_lin_round132_audit import check

ROOT = check.OUT.parent
off = lambda a,b: round(abs(a/b-1)*100,9)


def extremes(bars, r, side):
    at,sign = (2,1) if side=='H' else (3,-1)
    for i in range(r,len(bars)-r):
        if all(sign*bars[i][at]>=sign*bars[j][at] for j in range(i-r,i+r+1)):
            yield i


def agree(votes, last):
    options = []
    for p in sorted({x for _,x in votes}):
        near = {}
        for k,x in votes:
            if off(x,p)<=1:
                near[k] = min(near.get(k,9),off(x,p))
        if len(near)>=2:
            options.append(((len(near),max(near),-round(sum(near.values())/len(near),9),-abs(p-last),-p),p))
    return max(options)[1] if options else None


def lows136(bars, weekly):
    if not bars:
        return {},[]
    r,w = (2,26) if weekly else (5,60)
    n,last = len(bars),bars[-1][4]
    ends = list(extremes(bars,r,'L'))
    tail = range(max(0,n-2*r),n)
    dip = max(j for j in tail if bars[j][3]==min(bars[t][3] for t in tail))
    recent = {j for j in ends if j>=n-w}|{dip}
    tops = [i for i in extremes(bars,r,'H') if any(bars[t-1][4]>1.01*bars[i][2] and bars[t][4]>1.01*bars[i][2] for t in range(i+2,n))]
    marks = [((j,1),x) for j in recent for x in (bars[j][3],min(bars[j][1],bars[j][4]))]
    marks += [((i,0),x) for i in tops for x in (bars[i][2],max(bars[i][1],bars[i][4]))]
    marks = [(k,x) for k,x in marks if x<=1.01*last]
    pool = sorted({x for _,x in marks})
    only = agree([(k,x) for k,x in marks if k[1]],last)
    joint = agree(marks,last)
    flips = [bars[i][2] for i in tops if bars[i][2]<=1.01*last]
    return dict(low=bars[ends[-1]][3] if ends else None,pull=bars[dip][3],flip=max(flips) if flips else None,
                lows=bars[dip][3] if only is None else only,support=pool[-1] if joint is None and pool else joint),pool


def tested137(bars, weekly):
    if not bars:
        return dict(react=None,react_recent=None,revive=None),[]
    r,w = (2,26) if weekly else (5,60)
    n,alive = len(bars),[]
    for i in extremes(bars,r,'H'):
        p = bars[i][2]
        marks,lost = [i],None
        for t in range(i+1,n):
            if lost is None and t-1>i and bars[t][4]>1.01*p and bars[t-1][4]>1.01*p:
                lost = t
            turned = t<n-1 and any(b[4]<=.97*p for b in bars[t+1:t+r+1])
            if t-i>=r and t-marks[-1]>=r and off(bars[t][2],p)<=1.0000000001 and bars[t][4]<=p and turned:
                marks.append(t)
                lost = None
        if n-1-marks[-1]<=w and not (lost is not None and n-1-lost>=r):
            left,right = (min(b[3] for b in part) for part in (bars[max(0,i-2*r):i],bars[i+1:i+1+2*r]))
            alive.append((len(marks),bars[marks[-1]][0],p,round((p-max(left,right))/p*100,9),bars[i][0]))
    top = lambda key: max(alive,key=key)[2] if alive else None
    return dict(react=top(lambda x:x[:3]),react_recent=top(lambda x:(x[1],x[0],x[2])),revive=top(lambda x:(x[3],x[4]))),sorted({x[2] for x in alive})


def system(bars, weekly):
    """照 app/services/stock.py 的說明另寫一次。"""
    bars = bars[-(104 if weekly else 130):]
    out = dict(sys_neck=None,sys_near=None,sys_res=None)
    if len(bars)<20:
        return out
    last = bars[-1][4]
    def merge(vals):
        group = []
        for v in sorted(vals):
            if group and abs(v-sum(group[-1])/len(group[-1]))<=.02*(sum(group[-1])/len(group[-1])):
                group[-1].append(v)
            else:
                group.append([v])
        return [(round(sum(g)/len(g),2),len(g)) for g in group]
    above = [x for x in merge(bars[i][2] for i in extremes(bars,3,'H')) if x[0]>last*1.005]
    below = [x for x in merge(bars[i][3] for i in extremes(bars,3,'L')) if x[0]<last*.995]
    if above:
        out['sys_res'] = min(above,key=lambda x:(-x[1],x[0]))[0]
    if below:
        neck,near = min(below,key=lambda x:(-x[1],-x[0]))[0],max(below)[0]
        out |= dict(sys_neck=neck,sys_near=near if abs(near-neck)>.02*neck else neck)
    return out


def luck(chances, hits, rounds=200000):
    rng = random.Random(136)
    return sum(sum(rng.random()<p for p in chances if p)>=hits for _ in range(rounds))/rounds


def run():
    cases = check.read(check.OUT/'verified_cases.csv')
    raw = raw134.archive({v['stock'] for v in cases})
    old = check.read(ROOT/'lin_round134/lines.csv')
    for name,methods,main,parts in (
            ('lin_round136','low pull flip lows support consensus sys_neck sys_near'.split(),'support',('支撐全部','突破回測支撐','頭部支撐')),
            ('lin_round137','react react_recent revive high live_major consensus sys_res'.split(),'react',('底部壓力','底部每檔首次'))):
        lines,checked,wrong = check.read(ROOT/name/'lines.csv'),0,0
        rows = []
        for v,line,o in zip(cases,lines,old,strict=True):
            bars = frames132.frames(raw[v['stock']],v)[v['chart']]
            weekly = v['chart']=='week'
            want,pool = (lows136 if main=='support' else tested137)(bars,weekly)
            want = {**dict.fromkeys(methods),**want,**{k:float(o[k]) if o[k] else None for k in ('high','live_major','consensus') if k in methods},
                    **{k:x for k,x in system(bars,weekly).items() if k in methods}}
            level = float(v['verified_level'])
            row = dict(case=v['case'],purpose=v['purpose'],stock=v['stock'],key=(v['shown'],v['video'],int(v['second']),int(v['case'])))
            for m in methods:
                e = None if want[m] is None else off(want[m],level)
                row[m] = e
                checked += 3
                wrong += (line[m]!='')!=(e is not None) or (e is not None and abs(float(line[m])-want[m])>1e-9)
                wrong += (line[m+'_err']!='')!=(e is not None) or (e is not None and abs(float(line[m+'_err'])-e)>1e-6)
                wrong += int(line[m+'_hit'])!=int(e is not None and e<=1)
            row['chance'] = sum(off(p,level)<=1 for p in pool)/len(pool) if pool else 0
            checked += 1
            wrong += abs(row['chance']-float(line['chance']))>1e-8
            rows.append(row)
        sets = {p:[x for x in rows if x['purpose']==p] for p in ('底部壓力','突破回測支撐','頭部支撐')}
        sets['支撐全部'] = [x for x in rows if x['purpose']!='底部壓力']
        sets['底部每檔首次'] = [next(g) for _,g in groupby(sorted(sets['底部壓力'],key=lambda x:(x['stock'],x['key'])),key=lambda x:x['stock'])]
        gap = 0
        for s in check.read(ROOT/name/'summary.csv'):
            if s['group'] in parts:
                errs = [x[s['method']] for x in sets[s['group']] if x[s['method']] is not None]
                hits = sum(e<=1 for e in errs)
                checked += 4
                wrong += (int(s['total']),int(s['drawn']),int(s['hits']))!=(len(sets[s['group']]),len(errs),hits)
                wrong += abs(float(s['median_pct'])-round(median(errs),3))>1e-9
                if s['method']==main:
                    gap = max(gap,abs(float(s['random_chance'])-luck([x['chance'] for x in sets[s['group']]],hits)))
        with (ROOT/name/'audit.csv').open('w',encoding='utf-8-sig',newline='') as f:
            csv.writer(f,lineterminator='\n').writerows([('item','value'),('核對欄數',checked),('不同',int(wrong)),('隨機機會與二十萬次模擬最大差',round(gap,5))])
        print(name,checked,int(wrong),round(gap,5))


if __name__=='__main__':
    run()
