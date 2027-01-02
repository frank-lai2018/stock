"""第 136 輪。支撐型頸線：低點、剛形成的低點、被突破的前高一起投票。"""
import sys as _sys; from pathlib import Path as _Path; [_sys.path.insert(0, _p) for _p in (str(_Path(__file__).resolve().parents[1]), str(_Path(__file__).resolve().parent)) if _p not in _sys.path]
import csv
from statistics import median
from types import SimpleNamespace

import research_lin_round132 as r132
import research_lin_round134 as r134
from research_lin_round134 import prior

OUT = prior.OUT.parent/'lin_round136'
METHODS = ('low','pull','flip','lows','support','consensus','sys_neck','sys_near')
SIZES = dict(day=(5,60),week=(2,26))
SYSTEM_BARS = dict(day=130,week=104)     # 前端 PriceChart.vue 的 LVBARS


def system(bars, period):
    """系統個股圖現在畫的線，直接跑正式程式，只把讀資料庫換成這些 K 棒。"""
    from app.services import stock
    rows = [dict(h=b[2],l=b[3],c=b[4]) for b in bars]
    keep = stock.repository
    stock.repository = SimpleNamespace(level_bars=lambda s,unit,n: rows[-n:])
    try:
        got = {x['type']:x['price'] for x in stock.levels('',SYSTEM_BARS[period],'D' if period=='day' else 'W')}
    finally:
        stock.repository = keep
    return dict(sys_neck=got.get('neckline'),sys_near=got.get('support',got.get('neckline')),sys_res=got.get('resistance'))


def vote(turns, close):
    """每個轉折一票，找 1% 內至少兩個轉折同意的價位。"""
    best = None
    for p in {x for pair in turns.values() for x in pair}:
        diffs = {i:min(prior.error(x,p) for x in pair) for i,pair in turns.items()}
        same = [i for i,d in diffs.items() if d<=1]
        if len(same)>1:
            rank = (-len(same),-max(same),round(sum(diffs[i] for i in same)/len(same),9),abs(p-close),p)
            best = min(best or rank,rank)
    return best[-1] if best else None


def draw(bars, period):
    if not bars:
        return dict.fromkeys(('low','pull','flip','lows','support')),[]
    r,width = SIZES[period]
    n,close = len(bars),bars[-1][4]
    turns = list(prior.pivots(bars,r))
    lows = {i:(p,b) for i,k,p,b in turns if k=='L'}
    at = min(range(max(0,n-2*r),n),key=lambda i:(bars[i][3],-i))
    near = {i:x for i,x in lows.items() if i>=n-width}
    near[at] = (bars[at][3],min(bars[at][1],bars[at][4]))
    over = {i:(p,b) for i,k,p,b in turns if k=='H' and r134.describe(bars,i,r,width)['held']}
    fits = lambda group: {i:y for i,x in group.items() if (y:=tuple(p for p in x if p<=close*1.01))}
    both = {('L',i):x for i,x in fits(near).items()}|{('H',i):x for i,x in fits(over).items()}
    # 轉折的先後只看位置，同一根同時是高低點時各算一票
    order = {k:j for j,k in enumerate(sorted(both,key=lambda k:(k[1],k[0])))}
    both = {order[k]:x for k,x in both.items()}
    pool = sorted({p for x in both.values() for p in x})
    pull = bars[at][3]
    lows_line = vote(fits(near),close)
    line = vote(both,close)
    return dict(low=lows[max(lows)][0] if lows else None,pull=pull,
                flip=max((x[0] for x in over.values() if x[0]<=close*1.01),default=None),
                lows=pull if lows_line is None else lows_line,
                support=max(pool,default=None) if line is None else line),pool


def predict(raw, meta):
    frames = r132.charts(raw,meta)
    bars = frames[meta['chart']]
    pred,pool = draw(bars,meta['chart'])
    got = system(bars,meta['chart'])
    return dict(n=len(bars),end=bars[-1][0] if bars else '',**pred,consensus=r132.draw(frames,meta['chart'])['consensus'],
                sys_neck=got['sys_neck'],sys_near=got['sys_near'],pool=len(pool)),pool


def tail(chances, hits):
    """每張各自隨機挑一個候選時，至少中這麼多張的機會。"""
    dist = [1.]
    for p in chances:
        dist = [a*(1-p)+b*p for a,b in zip([*dist,0],[0,*dist])]
    return sum(dist[hits:])


def score(pred, pool, level, methods=METHODS):
    row = {}
    for m in methods:
        row[m+'_err'] = prior.error(pred[m],level)
        row[m+'_hit'] = int(prior.hit(pred[m],level))
    good = sum(prior.hit(p,level) for p in pool)
    return row|dict(pool_good=good,chance=round(good/len(pool),9) if pool else 0.)


def first(rows):
    seen = {}
    for x in sorted(rows,key=lambda x:(x['shown'],x['video'],int(x['second']),int(x['case']))):
        seen.setdefault(x['stock'],x)
    return list(seen.values())


def groups(rows):
    s = [x for x in rows if x['purpose']!='底部壓力']
    return {'支撐全部':s,**{p:[x for x in s if x['purpose']==p] for p in prior.PURPOSES[1:]},
            '支撐日圖':[x for x in s if x['chart']=='day'],'支撐週圖':[x for x in s if x['chart']=='week'],'支撐每檔首次':first(s),
            '底部壓力（參考）':[x for x in rows if x['purpose']=='底部壓力']}


def summarize(rows, parts, methods, main):
    for g,part in parts(rows).items():
        for m in methods:
            e = [x[m+'_err'] for x in part if x[m+'_err'] is not None]
            hits = sum(x[m+'_hit'] for x in part)
            row = dict(group=g,method=m,total=len(part),drawn=len(e),hits=hits,median_pct=round(median(e),3) if e else None,
                       random_hits='',random_chance='',any_good='')
            if m==main:
                row |= dict(random_hits=round(sum(x['chance'] for x in part),3),random_chance=round(tail([x['chance'] for x in part],hits),6),
                            any_good=sum(x['pool_good']>0 for x in part))
            yield row


def save(out, name, rows):
    with (out/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w = csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def extra():
    """第 135 輪的圖，只另外列出。"""
    import research_lin_round135 as r135
    raw = r135.load()
    for v in prior.read(r135.OUT/'cases.csv'):
        yield v,raw[v['stock']],dict(chart=v['chart'],verified_upto=v['upto'],verified_adjusted='0',time_status='同日盤中' if v['intraday']=='1' else '',
                                     **{k:v[k] for k in ('screen_open','screen_high','screen_low','screen_close')})


def main(out, predict, methods, parts, name):
    cases = prior.read(prior.OUT/'verified_cases.csv')
    raw = r134.load_prices({x['stock'] for x in cases})
    made = [predict(raw[x['stock']],{k:x[k] for k in r134.INPUTS}) for x in cases]
    later = [(v,predict(*args)) for v,*args in extra()]
    rows = [dict(**{k:x[k] for k in ('case','stock','chart','purpose','shown','video','second')},level=x['verified_level'],**pred,
                 **score(pred,pool,float(x['verified_level']),methods)) for x,(pred,pool) in zip(cases,made,strict=True)]
    save(out,'lines',rows)
    save(out,'summary',list(summarize(rows,parts,methods,name)))
    save(out,'round135',[dict(**{k:v[k] for k in ('case','stock','name','chart','purpose','level')},**pred,**score(pred,pool,float(v['level']),methods)) for v,(pred,pool) in later])


if __name__=='__main__':
    main(OUT,predict,METHODS,groups,'support')
