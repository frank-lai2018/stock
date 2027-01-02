"""Old support retest, a mechanical stand-in for the manually drawn level."""
import numpy as np
import pandas as pd

from research_lin_barek import OUT, CACHE, TECH_INDUSTRIES, g, spindles
from research_lin_barek_pullback import paired, compare


def levels(b):
    reference = b.l.shift(21).rolling(100).min()
    test = (b.c.shift(1) < reference) & (b.h >= reference)
    return reference, test, b.c >= reference


def run():
    b, industry, _ = g.load()
    tech = industry.index[industry.isin(TECH_INDUSTRIES)]
    b = b.loc[:, b.columns.get_level_values(1).isin(tech)]
    dates,ids = b.c.index,b.c.columns
    arrays = g.market_arrays(b)
    threshold, touch, reclaimed = levels(b)
    pair, held = spindles(b)
    valid = touch & (b.amt.rolling(20).mean() >= 20e6)
    all_results = []
    pairs = []
    for name, extra in [('all',valid), ('after_pair',valid & (pair & held).shift(1,fill_value=False))]:
        rows = []
        for recent,end in [(False,dates.searchsorted(g.SPLIT)),(True,len(dates))]:
            mask = extra.mul((dates.year>=2017) & ((dates>=g.SPLIT)==recent),axis=0)
            i,j = np.nonzero(mask.to_numpy())
            t = pd.DataFrame(dict(i=i,j=j,day=dates[i],stock=ids[j],
                                  level=threshold.values[i,j],match=reclaimed.values[i,j].astype(int)))
            if len(t):
                table = g.trade_table(t,arrays,dates,g.EXITS['5d'],end)
                rows.append(g.independent(table).dropna(subset=['net']))
        trades = pd.concat(rows,ignore_index=True)
        trades.day = trades.day.dt.strftime('%Y-%m-%d')
        trades.to_csv(CACHE/('level_'+name+'.csv'),index=False)
        stats = compare(trades).assign(setup=name)
        all_results.append(stats)
        if name=='all':
            pairs.append(paired(trades).assign(setup=name))
        print(stats[stats.period.isin(['early','recent'])].round(3).to_string(index=False))
    pd.concat(all_results).to_csv(OUT/'lin_barek_level.csv',index=False,float_format='%.5f')
    print(pairs[0])
    pd.concat(pairs).to_csv(OUT/'lin_barek_level_paired.csv',index=False,float_format='%.5f')


if __name__ == '__main__':
    run()
