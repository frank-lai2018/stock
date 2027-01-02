"""Location matters? Match a top-heavy black candle with other small black candles."""
import numpy as np
import pandas as pd

from research_lin_barek import OUT, CACHE, TECH_INDUSTRIES, g
from research_lin_barek_pullback import paired, compare


def classify(b):
    o,h,l,c = b.o,b.h,b.l,b.c
    span = h-l
    body = o-c
    black = (body>0) & (body <= .35*span)
    wick = ((h-o)>=2*body) & ((c-l)<=.2*span)
    top = h.shift().rolling(60).max()
    bottom = l.shift().rolling(60).min()
    position = (c.shift()-bottom)/(top-bottom).replace(0,np.nan)
    return black,wick,position


def run():
    b,ind,_ = g.load()
    b = b.loc[:, b.columns.get_level_values(1).isin(ind.index[ind.isin(TECH_INDUSTRIES)])]
    dates,ids = b.c.index,b.c.columns
    black,wick,pos = classify(b)
    liquid = b.amt.rolling(20).mean()>=20e6
    arrays = g.market_arrays(b)
    results,diffs = [],[]
    for zone,loc in [('low',pos<=.25),('high',pos>=.75)]:
        events = []
        for recent,end in [(False,dates.searchsorted(g.SPLIT)),(True,len(dates))]:
            mask = (liquid & black & loc).mul((dates.year>=2017) & ((dates>=g.SPLIT)==recent),axis=0)
            i,j = np.nonzero(mask.to_numpy())
            t = pd.DataFrame(dict(i=i,j=j,day=dates[i],stock=ids[j],match=wick.values[i,j].astype(int),
                                  position=pos.values[i,j]))
            sim = g.trade_table(t,arrays,dates,g.EXITS['5d'],end)
            events.append(g.independent(sim).dropna(subset=['net']))
        trades = pd.concat(events,ignore_index=True)
        trades.day = trades.day.dt.strftime('%Y-%m-%d')
        trades.to_csv(CACHE/('wick_'+zone+'.csv'),index=False)
        stats = compare(trades).assign(zone=zone)
        results.append(stats)
        diffs.append(paired(trades).assign(zone=zone))
        print(stats[stats.period.isin(['early','recent'])].round(3).to_string(index=False))
    pd.concat(results).to_csv(OUT/'lin_barek_location.csv',index=False,float_format='%.5f')
    print(pd.concat(diffs))
    pd.concat(diffs).to_csv(OUT/'lin_barek_location_paired.csv',index=False,float_format='%.5f')


if __name__=='__main__':
    run()
