"""Reproducible offline Lin study. Requires the lin_v2 market snapshot."""
from pathlib import Path
import numpy as np
import pandas as pd

import research_lin_growth as g
from research_lin_ai import TECH_INDUSTRIES

OUT = Path(__file__).resolve().parents[1] / 'research'
CACHE = g.DATA / 'barek'
PRE = [('6173','12-01'),('3529','12-11'),('3661','12-14')]
CASES = [('6173','12-02'), ('7717','12-07'), ('7717','12-09'),
         ('6245','12-14'), ('3529','12-14'), ('3661','12-15'), ('6213','12-17')]


def spindles(b, cutoff=.35):
    span = b.h - b.l
    small = (span > 0) & ((b.c-b.o).abs() <= cutoff*span)
    retreat = b.c.shift(2) < b.c.shift(5)
    pair = small & small.shift(1, fill_value=False) & (b.c <= b.o) & (b.c.shift(1) > b.o.shift(1))
    return retreat & pair, b.l >= b.l.shift(1)


def weekly(b):
    week = b.c.index.to_period('W-SUN')
    prev = b.h.resample('W-SUN').max().rolling(12).max().shift()
    prev.index = prev.index.to_period('W-SUN')
    top = prev.reindex(week)
    top.index = b.c.index
    return top, b.o.groupby(week).transform('first')


def run():
    CACHE.mkdir(exist_ok=True)
    b, industry, (yoy, y3) = g.load()
    tech = industry.index[industry.isin(TECH_INDUSTRIES)]
    b = b.loc[:, b.columns.get_level_values(1).isin(tech)]
    dates, ids = b.c.index, b.c.columns
    print('N stocks',len(ids),dates.min(),dates.max())
    liquid = b.amt.rolling(20).mean() >= 20e6
    top, first = weekly(b)
    breakout = (b.c > top) & (b.c > first) & (b.c > b.c.rolling(50).mean())
    ratio = b.vol / b.vol.shift().rolling(20).mean().replace(0,np.nan)
    arrays = g.market_arrays(b)
    prior_high = b.h.shift().rolling(5).max()
    prior_low = b.l.shift().rolling(60).min()
    pair, held = spindles(b)
    close = b.c
    prior_low1 = b.l.shift()
    hold_close = close >= prior_low1
    confirmed = pair.shift(1,fill_value=False) & hold_close.shift(1,fill_value=False) & (close > b.h.shift().rolling(2).max())
    index = pd.read_csv(OUT/'lin_barek_twse.csv', index_col='day',parse_dates=['day']).close.reindex(dates)
    if index.isna().any():
        print('Exclude incomplete index windows from rebound study:', index[index.isna()].index)
    market_dd = index / index.rolling(20).max() - 1
    stock_dd = close / close.rolling(20).max() - 1
    rebound = (close > b.h.shift(1)) & (close > b.o)
    rebound = rebound & (close <= top) & (close.shift(1) < close.shift(1).rolling(20).max())
    rebound = rebound.mul(market_dd.shift(1) <= -.05,axis=0)
    events = []
    for kind, mask in [('pair',pair),('rebound',rebound),('confirmed',confirmed),('weekly',breakout)]:
        i,j = np.nonzero((liquid & mask).values)
        for x,y in zip(i,j):
            d = dates[x]
            if d.year < 2017 or (kind=='weekly' and d.weekday()!=3):
                continue
            events.append((kind,x,y))
    events.extend(('case',dates.get_loc('2026-'+d),ids.get_loc(s)) for s,d in CASES)
    events.extend(('pre',dates.get_loc('2026-'+d),ids.get_loc(s)) for s,d in PRE)
    rows = []
    months = {d:g.sales_month(d) for d in dates}
    for kind,x,y in events:
        s,d = ids[y],dates[x]
        m = months[d]
        a = yoy.at[m,s] if s in yoy else np.nan
        r = y3.at[m,s] if s in y3 else np.nan
        rows.append((kind,x,y,d,s,industry[s],dates[x-5],m,a,r,a>0 and r>=20,
                     ratio.iat[x,y],held.iat[x,y],pair.iat[x,y],breakout.iat[x,y],
                     hold_close.iat[x,y],close.iat[x,y],top.iat[x,y],prior_high.iat[x,y],prior_low.iat[x,y],
                     market_dd.iat[x-1], stock_dd.iat[x-1,y], market_dd.iat[x], stock_dd.iat[x,y]))
    all_events = pd.DataFrame(rows,columns=(
        'kind i j day stock industry lag5 month yoy yoy3 growth volume_ratio held pair breakout '
        'hold_close close ceiling high5 low60 prior_market_dd prior_stock_dd market_dd stock_dd').split())
    keys = all_events.loc[(all_events.kind.eq('weekly') & all_events.growth) |
                          all_events.kind.isin(['case','pre']),['day','stock','lag5']].drop_duplicates()
    keys.to_csv(CACHE/'keys.csv',index=False)
    print('chip keys',len(keys))
    out = []
    for kind,rule in [('pair','5d'),('rebound','20d'),('confirmed','5d'),('weekly','60d_20_20')]:
        for recent,end in [(False,dates.searchsorted(g.SPLIT)),(True,len(dates))]:
            part = all_events.loc[(all_events.kind==kind) & ((all_events.day>=g.SPLIT)==recent)]
            out.append(g.trade_table(part, arrays, dates, g.EXITS[rule], end))
    out.append(all_events[all_events.kind.isin(['case','pre'])])
    pd.concat(out,ignore_index=True).to_csv(CACHE/'signals.csv',index=False)


if __name__ == '__main__':
    run()
