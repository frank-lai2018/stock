"""Yahoo adjusted closes against the exchange's own daily tables, 2008 to 2011, on every cached date.

Usage: python goal_yahoo_check.py
"""
import json
from goal_steps import *
from goal_data import cache,OUT
from goal_snapshot import pull
def table(f):
    for t in json.loads(f.read_text(encoding='utf-8')).get('tables') or []:
        k=t.get('fields') or []
        if t.get('data') and '證券代號' in k and '收盤價' in k:
            a,b=k.index('證券代號'),k.index('收盤價');o={}
            for r in t['data']:
                v=str(r[b]).replace(',','')
                if r[a].strip().isdigit() and len(r[a].strip())==4:
                    try:o[int(r[a])]=float(v)
                    except ValueError:pass
            return o
if __name__=='__main__':
    import goal_h1_bear as y
    names,A,C,_,_=y.build();at={d:k for k,d in enumerate(y.cal)};row={int(k):j for j,k in enumerate(names)};T={}
    for f in sorted((cache/'exchange').glob('twse_price_*.json')):
        d=f.stem[-8:];d=f'{d[:4]}-{d[4:6]}-{d[6:]}'
        if d in at and d<'2014':
            t=table(f)
            if t:T[d]=t
    days=sorted(T);ids=','.join(f"'{int(k)}'" for k in names);x=pull(f"select stock_id::int s,action_date::text d from corp_action where stock_id in ({ids}) and action_date between '2008-01-01' and '2013-12-31'");ex={}
    for s,d in x.itertuples(index=False):ex.setdefault(s,[]).append(d)
    o=[]
    for a,b in zip(days,days[1:]):
        if (pd.Timestamp(b)-pd.Timestamp(a)).days>15:continue
        for s,j in row.items():
            p,q,u,v=T[a].get(s),T[b].get(s),A['close'][j,at[a]],A['close'][j,at[b]]
            if p and q and np.isfinite(u) and np.isfinite(v):o.append(dict(s=s,a=a,b=b,twse=q/p-1,yahoo=float(v/u-1),div=any(a<d<=b for d in ex.get(s,()))))
    q=pd.DataFrame(o);g=(q.twse-q.yahoo).abs();w=q[~q['div']];h=g[~q['div']];print('收盤表',len(days),'張',days[0],days[-1],'，比對',len(q),'組，股票',q.s.nunique());print('沒有除權息的',len(w),'組：差 0.1 個百分點內',round((h<=.001).mean()*100,2),'%，0.5 內',round((h<=.005).mean()*100,2),'%，超過 2',round((h>.02).mean()*100,3),'%');print('有除權息的',int(q['div'].sum()),'組，已還原所以不同是正常的');bad=w[h>.02].assign(差=h[h>.02]*100);print('差異較大的股票數',bad.s.nunique());print(bad.nlargest(8,'差').round(3).to_string(index=False))
