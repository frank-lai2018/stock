"""第 135 輪核對。不匯入任何選線程式，從行情重畫三張日、週圖並重算命中。"""
from collections import Counter
from datetime import date
from pathlib import Path
import csv
import sqlite3
import subprocess
import json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'research/lin_round135'
LEDGER = Path(subprocess.run(['git','rev-parse','--path-format=absolute','--git-common-dir'],cwd=OUT,capture_output=True,text=True,encoding='utf-8',check=True).stdout.strip()).parent/'stockselect/backend/.local/lin_predictions.sqlite3'    # 主 checkout 的帳本


def table(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def group(days, key):
    out = {}
    for d,o,h,l,c in days:
        k = key(d)
        out[k] = (d,out[k][1],max(out[k][2],h),min(out[k][3],l),c) if k in out else (d,o,h,l,c)
    return list(out.values())


def peaks(bars, r):
    return [(i,b[2],max(b[1],b[4])) for i,b in enumerate(bars) if r<=i<len(bars)-r and b[2]>=max(x[2] for x in bars[i-r:i+r+1])]


def off(a, b):
    return round(abs(a/b-1)*100,9)


def mixed(bars, r, width):
    """跨波峰的共同價位；沒有兩個峰同意時用最近前高。"""
    every = peaks(bars,r)
    if not every:
        return None
    near = []
    for p in every:
        if p[0]>=len(bars)-width:
            if near and p[0]-near[-1][0]<=r and p[1]==near[-1][1]:
                near.pop()
            near.append(p)
    ranked = []
    for price in {x for p in near for x in p[1:]}:
        gap = {p[0]:min(off(p[1],price),off(p[2],price)) for p in near}
        same = [i for i in gap if gap[i]<=1]
        if len(same)>1:
            ranked.append((-len(same),-max(same),round(sum(gap[i] for i in same)/len(same),9),abs(bars[-1][4]-price),price))
    return min(ranked)[-1] if ranked else every[-1][1]


def consensus(p, own):
    order = [own,*(k for k in ('week','day','month') if k!=own)]
    ranked = []
    for k in order:
        if p[k] is not None:
            same = [off(q,p[k]) for q in p.values() if q is not None and off(q,p[k])<=1]
            if len(same)>1:
                ranked.append((-len(same),round(sum(same)/len(same),9),order.index(k),p[k]))
    return min(ranked)[-1] if ranked else p[own]


def run():
    raw = {}
    for r in table(ROOT/'.local/lin_round135/prices.csv'):
        if all(r[k] and float(r[k])>0 for k in ('open','high','low','close','adj')):
            raw.setdefault(r['stock'],[]).append((r['day'],*(float(r[k]) for k in ('open','high','low','close'))))
    checks = Counter()
    for v,line in zip(table(OUT/'cases.csv'),table(OUT/'lines.csv'),strict=True):
        days = [b for b in raw[v['stock']] if b[0]<=v['upto']]
        screen = tuple(float(v['screen_'+k]) for k in ('open','high','low','close'))
        week = lambda d: date.fromisoformat(d).isocalendar()[:2]
        if v['chart']=='day':
            days[-1] = (days[-1][0],*screen)
        weeks = group(days,week)[-104:]
        if v['chart']=='week':
            checks['週圖頭與行情不同'] += weeks[-1][1:]!=screen
            weeks[-1] = (weeks[-1][0],*screen)
        months = group(days,lambda d:d[:7])[-60:]
        days = days[-250:]
        p = dict(day=mixed(days,5,60),week=mixed(weeks,2,26),month=mixed(months,2,26))
        own = days if v['chart']=='day' else weeks
        want = dict(source=p[v['chart']],consensus=consensus(p,v['chart']),high=peaks(own,5 if v['chart']=='day' else 2)[-1][1])
        for m,x in want.items():
            checks['核對欄數'] += 3
            checks['不同'] += (float(line[m])!=x)+(float(line[m+'_err'])!=off(x,float(v['level'])))+(int(line[m+'_hit'])!=(off(x,float(v['level']))<=1))
        checks['核對欄數'] += 1
        e = off(float(line['live_major']),float(v['level'])) if line['live_major'] else None
        checks['不同'] += int(line['live_major_hit'])!=(e is not None and e<=1)
    con = sqlite3.connect(f'file:{LEDGER.as_posix()}?mode=ro',uri=True)
    now = [(d,k,str(i),x['stock']) for d,r in con.execute('SELECT day,ranks FROM snapshots ORDER BY day') for k,g in json.loads(r).items() for i,x in enumerate(g,1)]
    con.close()
    kept = [(r['day'],r['list'],r['rank'],r['stock']) for r in table(OUT/'lists.csv') if r['list']!='quota']
    checks['名單列數'],checks['名單不同'] = len(kept),len(set(now)^set(kept))
    with (OUT/'audit.csv').open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f,lineterminator='\n').writerows([('item','count'),*((k,int(n)) for k,n in checks.items())])
    print(dict(checks))


if __name__=='__main__':
    run()
