"""Fetch the full market on each crash entry and every 60 sessions after it. Cached and restartable."""
from goal_exchange import fetch
import pandas as pd,sys
s=pd.read_csv('cache/index_1997.csv');d=s.trade_date.tolist()
ENTRY={'2008-07-02':'immediate','2009-01-05':'confirm','2011-11-23':'immediate','2015-08-24':'immediate','2020-03-19':'immediate','2022-09-26':'immediate','2025-04-09':'immediate'}
def plan(day):
    t=d.index(day);out=[(d[t],'price'),(d[t],'value'),(d[t+1],'price')]
    return out+[(d[min(t+h,len(d)-2)],'price') for h in range(60,481,60)]
if __name__=='__main__':
    jobs=[]
    if 'long' in sys.argv:
        # Later checkpoints for holding periods up to 960 sessions.
        jobs=sorted({(d[d.index(day)+h],'price') for day in ENTRY for h in (600,720,840,960) if d.index(day)+h<len(d)-1})
    elif '2008' in sys.argv:
        # Every fifth session from the 2008 trigger until the database starts, to follow trailing exits.
        a,b=d.index('2008-07-02'),d.index('2010-01-04');jobs=[(d[k],'price') for k in range(a,b+5,5)]
    else:
        for day in ENTRY:jobs+=[j for j in plan(day) if j not in jobs]
    print(len(jobs),'requests per exchange',flush=True)
    a,b=fetch(jobs)
    print('missing',[j for j,x in zip(jobs,a) if not x],[j for j,x in zip(jobs,b) if not x])
