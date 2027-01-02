"""第 137 輪。舊壓力線最近再擋住股價，就重新算有效。"""
import research_lin_round136 as r136
from research_lin_round136 import prior, r132, r134

OUT = prior.OUT.parent/'lin_round137'
METHODS = ('react','react_recent','revive','high','live_major','consensus','sys_res')


def history(bars, i, r, width):
    """一個波峰之後的反應與站上。回傳反應位置、失效位置和是否有效。"""
    p,n = bars[i][2],len(bars)
    seen,broken = [i],None
    for t in range(i+1,n):
        if t>i+1 and broken is None and min(bars[t-1][4],bars[t][4])>1.01*p:
            broken = t
        after = [b[4] for b in bars[t+1:t+1+r]]
        if (t>=i+r and t-seen[-1]>=r and .99*p<=bars[t][2]<=1.01*p and bars[t][4]<=p and after and min(after)<=.97*p):
            seen.append(t)
            broken = None
    live = n-1-seen[-1]<=width and (broken is None or n-1-broken<r)
    return seen,broken,live


def draw(bars, period):
    if not bars:
        return dict(react=None,react_recent=None,revive=None,peaks=0,live_count=0),[],[]
    r,width = r136.SIZES[period]
    peaks = []
    for i,k,p,_ in prior.pivots(bars,r):
        if k=='H':
            seen,broken,live = history(bars,i,r,width)
            old = r134.describe(bars,i,r,width)
            peaks.append(dict(date=bars[i][0],price=p,reactions=len(seen),last=bars[seen[-1]][0],broken=bars[broken][0] if broken is not None else '',
                              live=int(live),old_live=old['live'],strength=old['strength']))
    live = [x for x in peaks if x['live']]
    pick = lambda key: max(live,key=key,default=dict(price=None))['price']
    return dict(react=pick(lambda x:(x['reactions'],x['last'],x['price'])),react_recent=pick(lambda x:(x['last'],x['reactions'],x['price'])),
                revive=pick(lambda x:(x['strength'],x['date'])),peaks=len(peaks),live_count=len(live)),sorted({x['price'] for x in live}),peaks


def predict(raw, meta):
    bars = r132.charts(raw,meta)[meta['chart']]
    pred,pool,_ = draw(bars,meta['chart'])
    old,_ = r134.predict(raw,meta)
    return dict(n=len(bars),end=bars[-1][0] if bars else '',**pred,high=old['high'],live_major=old['live_major'],consensus=old['consensus'],
                sys_res=r136.system(bars,meta['chart'])['sys_res']),pool


def groups(rows):
    b = [x for x in rows if x['purpose']=='底部壓力']
    return {'底部壓力':b,'底部日圖':[x for x in b if x['chart']=='day'],'底部週圖':[x for x in b if x['chart']=='week'],'底部每檔首次':r136.first(b),
            '底部主法與共識皆出線':[x for x in b if x['react'] is not None and x['consensus'] is not None],
            '支撐（參考）':[x for x in rows if x['purpose']!='底部壓力']}


def kept():
    """35 張底部圖：合適的前高在兩種有效定義下各留下幾張。"""
    cases = prior.read(prior.OUT/'verified_cases.csv')
    raw = r134.load_prices({x['stock'] for x in cases})
    for x in cases:
        if x['purpose']=='底部壓力':
            _,_,peaks = draw(r132.charts(raw[x['stock']],{k:x[k] for k in r134.INPUTS})[x['chart']],x['chart'])
            good = [p for p in peaks if prior.hit(p['price'],float(x['verified_level']))]
            yield dict(case=x['case'],stock=x['stock'],chart=x['chart'],level=x['verified_level'],peaks=len(peaks),good=len(good),
                       old_live=sum(p['old_live'] for p in good),new_live=sum(p['live'] for p in good),
                       detail=' / '.join(f"{p['price']:g} {p['date']} 反應{p['reactions']} 最近{p['last']} 站上{p['broken'] or '無'}" for p in good))


if __name__=='__main__':
    r136.main(OUT,predict,METHODS,groups,'react')
    r136.save(OUT,'kept',list(kept()))
