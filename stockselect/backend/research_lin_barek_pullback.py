"""Case-driven daily pullback study. Freeze entries before assigning chip groups."""
import numpy as np
import pandas as pd
from research_lin_barek import OUT, CACHE, g, TECH_INDUSTRIES, PRE


def pool(b, growth, index):
    close = b.c
    lag_months = [g.sales_month(d) for d in close.index]
    a,r = (x.reindex(index=lag_months,columns=close.columns).set_axis(close.index) for x in growth)
    valid = (a > 0) & (r >= 20) & (b.amt.rolling(20).mean() >= 20e6)
    quiet = (b.vol > 0) & (b.vol < b.vol.shift(1).rolling(20).mean())
    drop = index <= .95*index.rolling(20).max()
    return (valid & quiet & (close < close.rolling(20).max())).mul(drop,axis=0)


def events():
    b, industry, growth = g.load()
    tech = industry.index[industry.isin(TECH_INDUSTRIES)]
    b = b.loc[:, b.columns.get_level_values(1).isin(tech)]
    dates = b.c.index
    index = pd.read_csv(OUT/'lin_barek_twse.csv', index_col='day',parse_dates=['day']).close.reindex(dates)
    signal = pool(b, growth, index)
    case_rows = []
    for stock,day in PRE:
        print(stock,day,signal.at['2026-'+day,stock],signal.loc['2026-'+day].sum())
        d = pd.Timestamp('2026-'+day)
        picks = signal.loc[d]
        case_rows.extend((d,s,dates[dates.get_loc(d)-5]) for s in picks.index[picks])
    pd.DataFrame(case_rows,columns=['day','stock','lag5']).to_csv(CACHE/'case_keys.csv',index=False)
    arrays = g.market_arrays(b)
    rows = []
    for recent, end in [(False,dates.searchsorted(g.SPLIT)), (True,len(dates))]:
        mask = signal.mul((dates.year>=2017) & ((dates>=g.SPLIT)==recent),axis=0)
        i,j = np.nonzero(mask.to_numpy())
        t = pd.DataFrame(dict(i=i,j=j,day=dates[i],stock=signal.columns[j],lag5=dates[i-5]))
        table = g.trade_table(t,arrays,dates,g.EXITS['20d'],end)
        rows.append(g.independent(table).dropna(subset=['net']))
    trades = pd.concat(rows,ignore_index=True)
    print('observations',len(trades))
    trades.to_csv(CACHE/'pullback.csv',index=False)
    trades[['day','stock','lag5']].to_csv(CACHE/'pull_keys.csv',index=False)



def compare(data):
    rows = []
    for period, z in [('early',data[data.day<'2024']),('recent',data[data.day>='2024']),
                      *data.groupby(data.day.str[:4])]:
        for label, t in [('all',z), ('yes',z[z.match.eq(1)]), ('no',z[z.match.eq(0)])]:
            r = t.net
            rows.append([period,label,len(r),t.day.nunique(),t.stock.nunique(),(r>0).sum(),
                         (r>0).mean()*100,r.mean(),r.median(),r.min(),t.groupby('day').net.mean().mean()])
    return pd.DataFrame(rows,columns='period group n dates stocks wins win_pct mean median worst equal_day'.split())


def paired(data):
    # Equal weight for days with both groups represented. Resample calendar quarters.
    rng = np.random.default_rng(2330)
    rows = []
    for period, z in [('early',data[data.day<'2024']),('recent',data[data.day>='2024'])]:
        by_date = z.groupby(['day','match']).net.mean().unstack().dropna()
        diff = by_date[1]-by_date[0]
        blocks = diff.groupby(pd.to_datetime(diff.index).to_period('Q')).agg(['sum','size'])
        draws = rng.integers(len(blocks),size=(10000,len(blocks)))
        sims = blocks['sum'].values[draws].sum(axis=1)/blocks['size'].values[draws].sum(axis=1)
        rows.append([period,len(diff),len(blocks),diff.mean(),*np.quantile(sims,[.025,.975])])
    return pd.DataFrame(rows,columns='period paired_dates quarters delta lower upper'.split())


def report():
    trades = pd.read_csv(CACHE/'pullback.csv',dtype={'stock':str})
    chips = pd.read_csv(OUT/'lin_barek_pull_chips.csv',dtype=str)
    t = trades.merge(chips,on=['day','stock','lag5'],how='left',validate='one_to_one',indicator=True)
    assert t._merge.eq('both').all()
    valid = t.margin_down.isin(['0','1']) & t.foreign_buy.isin(['0','1'])
    t['match'] = (t.margin_down.eq('1') & t.foreign_buy.eq('1')).astype(int).where(valid)
    print('missing',t[~valid].groupby(t.day.str[:4]).size())
    stats = compare(t)
    delta = paired(t)
    print(stats.round(3).to_string(index=False))
    print(delta.round(3).to_string(index=False))
    stats.to_csv(OUT/'lin_barek_pull_summary.csv',index=False,float_format='%.5f')
    delta.to_csv(OUT/'lin_barek_paired.csv',index=False,float_format='%.5f')
    t.drop(columns=['i','j','exit_i','_merge']).to_csv(OUT/'lin_barek_pull_trades.csv',index=False,float_format='%.6f')


if __name__=='__main__':
    events()
    report()
