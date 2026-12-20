"""EPS sign sensitivity. Use a fixed two-quarter lag and stop at September 2026."""
import pandas as pd

from research_lin_barek import OUT, CACHE
from research_lin_barek_pullback import compare, paired


def profit(t, eps):
    # Q3 2016 maps to Q1 2017 entries. Unknown quarters stay missing.
    quarter = pd.to_datetime(t.day).dt.to_period("Q")
    start = pd.Period('2017Q1').ordinal
    return pd.Series([int(flags[i]) if 0 <= i < len(flags) and flags[i] in '01' else None
                      for s,q in zip(t.stock,quarter)
                      for flags,i in [(eps.get(s,''),q.ordinal-start)]], index=t.index)


def run():
    eps = pd.read_csv(OUT/'lin_barek_eps.csv',dtype=str).set_index('stock')['flags'].to_dict()
    p = pd.read_csv(OUT/'lin_barek_pull_trades.csv',dtype={'stock':str})
    w = pd.read_csv(CACHE/'trades.csv',dtype={'stock':str})
    w = w[w.model=='growth']
    comparisons = []
    paired_days = []
    for name,t in [('weekly',w),('pull',p)]:
        t = t[t.day<'2026-10-01'].copy()
        t['match'] = profit(t,eps)
        comparisons.append(compare(t).assign(setup=name))
        paired_days.append(paired(t).assign(setup=name))
    out = pd.concat(comparisons)
    print(out[out.period.isin(['early','recent'])].round(3).to_string(index=False))
    print(pd.concat(paired_days).round(3).to_string(index=False))
    out.to_csv(OUT/'lin_barek_profit.csv',index=False,float_format='%.5f')
    pd.concat(paired_days).to_csv(OUT/'lin_barek_profit_paired.csv',index=False,float_format='%.5f')


if __name__=='__main__':
    run()
