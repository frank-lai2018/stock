"""Outside crashes, does any filter or pair of filters reach 80% wins and +50% per trade?"""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
import numpy as np,pandas as pd
from itertools import combinations
from goal_data import cache,OUT,dates
from goal_lib import RULES
p=pd.read_pickle(cache/'goal_panel.pkl');p=p[p.drawdown<.20].reset_index(drop=True)
flag={}
for r,(k,s) in RULES.items():
    q=(p[k]*s).groupby(p.t).rank(pct=True);flag[r]=(q>.8).to_numpy()
early=(p.date<'2019').to_numpy();rows=[]
for H in (240,360,480):
    y=p[f'r{H}'].to_numpy();good=np.isfinite(y)
    for s in [(r,) for r in RULES]+list(combinations(RULES,2))+[('全體',)]:
        m=good.copy()
        if s!=('全體',):
            for r in s:m&=flag[r]
        row=dict(H=H,rule='＋'.join(s))
        for tag,w in [('dev',early),('test',~early)]:
            v=y[m&w];months=p.t.to_numpy()[m&w]
            row.update({tag+'_n':len(v),tag+'_months':len(np.unique(months)),tag+'_win':(v>0).mean()*100 if len(v) else np.nan,tag+'_mean':v.mean()*100 if len(v) else np.nan})
        rows.append(row)
z=pd.DataFrame(rows);z.to_csv(OUT/'normal_scan.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
big=z[(z.dev_n>=200)&(z.test_n>=200)]
pd.set_option('display.width',220);pd.set_option('display.unicode.east_asian_width',True)
print('組合數',len(z),'樣本足夠',len(big))
for tag in ('dev','test'):print(tag,'勝率>=80且均值>=50:',int(((big[tag+'_win']>=80)&(big[tag+'_mean']>=50)).sum()),'最高勝率',round(big[tag+'_win'].max(),1),'最高均值',round(big[tag+'_mean'].max(),1))
print('兩段都勝率>=60且均值>=30:',int(((big.dev_win>=60)&(big.test_win>=60)&(big.dev_mean>=30)&(big.test_mean>=30)).sum()))
for H in (240,480):
    q=big[big.H==H]
    print(f'\n持有 {H} 日，2011–2018 勝率最高 8 組，之後的表現');print(q.sort_values('dev_win',ascending=False).head(8).round(1).to_string(index=False))
    print(f'持有 {H} 日，2011–2018 均值最高 5 組');print(q.sort_values('dev_mean',ascending=False).head(5).round(1).to_string(index=False))
print(z[z.rule=='全體'].round(1).to_string(index=False))
