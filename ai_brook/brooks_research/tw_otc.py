"""2001–2010 年上櫃電子股的面板，含 2004 年以後下市的公司。先前的研究在這段期間只用過上市股票。規則見 goal80/protocol.md 的亥之九十。

用法：python tw_otc.py build | count　股價來自 book_delisted.py 先前的下載，不會連網
"""
import json,sys
OTC=sys.argv[1:];sys.argv=['x.py','_']
from book_history import *
from book_delisted import names
from tw_group import groups
ELECTRONIC=('半導體','其他電子')
def files():
    m=pd.read_csv(cache/'long_members.csv',dtype={'stock_id':str});now=set(m.stock_id);otc=set(m[m.market=='上櫃'].stock_id);twse={r[2] for r in json.loads((GONE/'_twse.json').read_text(encoding='utf-8'))};gone={s:d for s,(d,_) in names().items() if s not in now and s not in twse and (GONE/f'{s}.json').exists()};F=[f for f in sorted(LISTED.glob('[1-9]*.json')) if f.stem in otc]+[GONE/f'{s}.json' for s in sorted(gone)]
    return [f for f,g in zip(F,groups([f.stem for f in F])) if g in ELECTRONIC],gone
if __name__=='__main__':
    if not OTC:sys.exit(__doc__)
    if OTC[0]=='build':F,gone=files();days=pd.read_csv(cache/'index_1997.csv').trade_date;days=days[(days>='2000-01-04')&(days<='2013-12-31')].to_numpy(str);panel(F,days,'otc',gone)
    if OTC[0]=='count':   # 只看檔數，不看績效
        p=Panel('otc');mo=np.array([d[:7] for d in p.dates.astype(str)]);good=set(pd.read_pickle(cache/'bar_state_0.pkl')['good']);end=np.flatnonzero(np.r_[mo[1:]!=mo[:-1],True]);k={mo[t]:int((p.ok[:,t]&p.can[:,min(t+1,p.n-1)]).sum()) for t in end if t>=250 and mo[t]<'2011'};print({m:v for m,v in k.items() if m[5:] in ('06','12')});g=[m for m in k if m in good];print('大盤允許的月份',len(g),'其中合格 20 檔以上',sum(k[m]>=20 for m in g),'40 檔以上',sum(k[m]>=40 for m in g),'第一個月',next((m for m in g if k[m]>=20),None));gap=np.isfinite(p.c).sum(0);print('有成交檔數最少的 5 天',sorted(zip(gap[250:].tolist(),p.dates[250:].astype(str).tolist()))[:5])
