"""Break down Lin study results. No changes to production screens."""
import numpy as np
import pandas as pd

from research_lin_barek import OUT, CACHE, g, TECH_INDUSTRIES


def attach(t, chips):
    names = ['day', 'stock', 'lag5']
    joined = t.merge(chips, how='left', on=names, validate='many_to_one', indicator=True)
    need = (joined.kind.eq('weekly') & joined.growth) | joined.kind.isin(['case','pre'])
    if not joined.loc[need, '_merge'].eq('both').all():
        raise ValueError('Snapshot missing candidate chip data')
    if not joined.industry.isin(TECH_INDUSTRIES).all():
        raise ValueError('Unexpected industry')
    return joined.drop(columns='_merge')


def summarize(frame):
    rows = []
    executed = []
    for recent in [False, True]:
        t = frame.loc[(frame.day >= '2024-01-01') == recent].sort_values('day', kind='stable')
        w = t[(t.kind=='weekly') & t.growth]
        p = t[t.kind=='pair']
        vol = w.volume_ratio.ge(1.5)
        margin = w.margin_flat_or_down.eq('1')
        both = w.trust_buy.eq('1') & w.foreign_buy.eq('1')
        foreign_margin = w.foreign_buy.eq('1') & w.margin_down.eq('1')
        rebound = t[t.kind=='rebound']
        valid = rebound.prior_stock_dd < 0
        less = rebound.prior_stock_dd > rebound.prior_market_dd
        groups = {
            'rebound_less':rebound[valid & less], 'rebound_more':rebound[valid & ~less],
            'foreign':w[w.foreign_buy.eq('1')], 'margin_down':w[w.margin_down.eq('1')],
            'foreign_margin':w[foreign_margin],
            'pair_all':p, 'pair_held':p[p.held], 'pair_broken':p[~p.held],
            'pair_reclaimed':p[~p.held & p.hold_close], 'pair_below':p[~p.hold_close],
            'third_day':t[t.kind=='confirmed'],
            'break':t[t.kind=='weekly'], 'growth':w, 'volume':w[vol],
            'flat_margin':w[margin], 'both_buy':w[both],
            'both_buy_margin':w[both & margin], 'all_filters':w[vol & both & margin],
        }
        for label, data in groups.items():
            trades = g.independent(data).dropna(subset=['net'])
            executed.append(trades.assign(model=label))
            for period, sample in [('recent' if recent else 'early', trades),
                                   *trades.groupby(trades.day.str[:4])]:
                r = sample.net
                rows.append([label,period,len(r),sample.day.nunique(),sample.stock.nunique(),
                             (r>0).sum(),(r>0).mean()*100,r.mean(),r.median(),r.min(),
                             sample.groupby('day').net.mean().mean()])
    return pd.DataFrame(rows, columns='model period n dates stocks wins win_pct mean median worst equal_day'.split()), pd.concat(executed)


def main():
    frame = pd.read_csv(CACHE/'signals.csv',dtype={'stock':str})
    chips = pd.read_csv(OUT/'lin_barek_chips.csv',dtype=str)
    t = attach(frame, chips)
    t[t.kind.isin(['case','pre'])].drop(columns=['i','j','reason','exit_i','net','entry','exit','buy_adj']).to_csv(
        OUT/'lin_barek_cases.csv',index=False, float_format='%.4f',encoding='utf-8-sig')
    stats, trades = summarize(t)
    stats.to_csv(OUT/'lin_barek_summary.csv',index=False,float_format='%.5f')
    trades.to_csv(CACHE/'trades.csv',index=False)
    print(stats[stats.period.isin(['early','recent'])].round(3).to_string(index=False))
    print(stats[(stats.model.isin(['foreign_margin','rebound_less','rebound_more'])) & stats.period.isin(['2024','2025','2026'])].round(3).to_string(index=False))


if __name__ == '__main__':
    main()
