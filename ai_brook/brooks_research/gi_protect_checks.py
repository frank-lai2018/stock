"""Independent price path checks, capacity controls and trade ledgers."""
from gi_protect import *
from math import isfinite, floor, ceil
import unittest

def example(rows,params=(30,15,30,20)):
    a=np.full((1,7,len(rows)+1),100.)
    a[:,6]=1
    a[0,:4,1:]=np.asarray(rows).T
    d=pd.DataFrame(dict(i=[0],entry=[1],ok=[True]))
    t,w,p,b=params
    return dict(exits(d,t,w,b,a))[p].iloc[0]

class Checks(unittest.TestCase):
    def test_trail_next_day(self):
        a=example([(100,140,98,125),(123,128,110,112)])
        self.assertEqual((a.halfday,a.exit,a.reason,a.final),(1,2,'trailing',119))
        self.assertAlmostEqual(a.ret,1.245*.999/1.001-1-.006)
    def test_be_cost(self):
        a=example([(100,120,91,112),(103,105,98,99)])
        self.assertEqual((a.exit,a.reason,a.final),(2,'breakeven',101))
        self.assertTrue(0<a.ret<.01)
    def test_gap(self):
        a=example([(100,122,91,112),(91,94,88,93)])
        self.assertEqual((a.reason,a.final),('breakeven',91))
        self.assertLess(a.ret,0)
    def test_low_first(self):
        a=example([(100,140,87,103)])
        self.assertEqual((a.halfday,a.final),(-1,88))
    def test_gap_half_before_stop(self):
        a=example([(100,110,97,109),(135,139,80,87)])
        self.assertEqual((a.halfday,a.halfprice,a.final),(2,130,88))
    def test_two_limits(self):
        a=example([(100,182,96,181)])
        self.assertEqual((a.halfprice,a.final),(130,180))
    def test_locked(self):
        a=example([(100,105,90,96),(86,86,86,86),(82,84,80,81)])
        self.assertEqual((a.exit,a.reason,a.final),(3,'deferred',82))
    def test_expiry(self):
        a=example([(100,103,98,102)]*121)
        self.assertEqual((a.exit,a.final,a.reason),(120,102,'time'))
    def test_tightest(self):
        a=example([(100,120,98,117),(115,118,99,101)],(20,20,0,10))
        self.assertEqual((a.final,a.reason),(101,'breakeven'))

def verify(r,t,w,p,b,cap=80):
    def px(x,up=False):
        u=next((u for k,u in [(10,.01),(50,.05),(100,.1),(500,.5),(1000,1)] if x<k),5)
        return round((ceil(x/u-1e-8) if up else floor(x/u+1e-8))*u,2)
    # Plain lists are much faster here. The window is fixed, so it never depends on the result under test.
    lead=r.entry-1
    o,h,l,c,_,_,f=bars[r.i,:,lead:lead+500].tolist()
    cost=peak=o[1]*f[1]
    pending=False;half=None
    for j in range(1,len(o)):
        due=j-1>=119
        if not isfinite(o[j]):
            pending|=due
            continue
        sl=px(cost*.88/f[j])
        if b and peak>=cost*(1+.01*b):sl=max(sl,px(cost*1.006*1.001/.999/f[j],True))
        if t and peak>=cost*(1+.01*t):sl=max(sl,px(peak*(1-w*.01)/f[j]))
        if l[j]==h[j] and o[j]<=.905*(c[j-1]*f[j-1]/f[j]):
            pending|=l[j]<=sl or due
            peak=max(peak,h[j]*f[j])
            continue
        if pending:final=o[j];break
        partial=px(cost*(1+p*.01)/f[j],True)
        target=px(cost*(1+.01*cap)/f[j],True) if cap else float('inf')
        for kind,value in [('open',o[j]),('low',l[j]),('high',h[j])]:
            if kind=='low':
                if value<=sl:final=min(sl,o[j]);break
            else:
                if p and half is None and value>=partial:
                    half=partial*f[j]
                    assert r.halfday==j+lead and abs(r.halfprice-half)<1e-7
                if value>=target:final=target;break
        else:
            if due:final=c[j];break
            peak=max(peak,h[j]*f[j])
            continue
        break
    assert (half is None)==(r.halfday<0)
    net=((final*f[j]+half)/2 if half is not None else final*f[j])/cost*.999/1.001-1-.006
    assert j+lead==r.exit and abs(net-r.ret)<1e-8,(r.id,net,r.ret,j+lead,r.exit)

def audit():
    s=pd.read_csv(OUT/'summary.csv')
    main=s.query("pool=='expanded' and phase=='continuous'")
    best=main.sort_values(['profit_ntd','rule'],ascending=[False,True]).drop_duplicates('family')
    calm=main.sort_values(['mdd','rule'],ascending=[False,True]).rule.iloc[0]
    pick=main[main.standard|main.early_pick|main.rule.isin([*best.rule,calm])]
    d=signals()
    trades=[];caprows=[];curves=[];n=0
    for (t,w,b),sub in pick.groupby(['trail','draw','be']):
        for p,g in exits(d,t,w,b):
            if p not in sub.partial.values:continue
            tag=name(t,w,p,b);seen=set()
            for phase,pool,a,start,end in split(g):
                if pool!='expanded':continue
                ids=dict(phase=phase,pool=pool,rule=tag)
                for cap in (1,2,3):
                    x=select(a,cap,10)
                    stats,cash,nav=describe(x,start,end)
                    caprows.append(dict(**ids,cap=cap,**stats,over1=100*(x.ret>.01).mean()))
                    if cap!=2:continue
                    q=s.query("phase==@phase and pool==@pool and rule==@tag").iloc[0]
                    assert all(np.isclose(q[k],v,equal_nan=True) for k,v in stats.items())
                    assert (x.entry==x.t+1).all() and (x.exit>=x.entry).all()
                    assert (x.close>x.trust_cost).all() and (x.sector20>0).all() and (x.pctile>=.70).all()
                    assert x.groupby('entry').size().max()<=2 and (x.groupby('stock_id').exit.shift().fillna(0)<x.entry).all()
                    for r in x.itertuples():
                        if r.id in seen:continue
                        verify(r,t,w,p,b);seen.add(r.id);n+=1
                    curves.append(pd.DataFrame(dict(**ids,date=dates[start:end],nav_ntd=nav*1e6)))
                    z=x.assign(**ids,entry_date=dates[x.entry],exit_date=dates[x.exit],entry_price=bars[x.i,0,x.entry],
                        half_date=np.where(x.halfday>=0,dates[x.halfday],''),half_price=x.halfprice/bars[x.i,6,x.halfday],
                        exit_price=x.final/bars[x.i,6,x.exit],net_pct=x.ret*100,hold=x.exit-x.entry+1,
                        allocation_ntd=cash,pnl_ntd=cash*x.ret)
                    assert abs(z.pnl_ntd.sum()-q.profit_ntd)<=.51
                    trades.append(z[KEY+['stock_id','name','industry','signal_date','close','trust_cost','entry_date','entry_price','half_date','half_price','exit_date','exit_price','reason','hold','net_pct','allocation_ntd','pnl_ntd']])
    log=pd.concat(trades,ignore_index=True)
    log['year']=log.signal_date.str[:4]
    yearly=log.groupby(KEY+['year']).agg(n=('net_pct','size'),win=('net_pct',lambda v:100*(v>0).mean()),mean=('net_pct','mean'),pnl_ntd=('pnl_ntd','sum')).reset_index()
    for title,df in [('trades',log),('yearly',yearly),('curves',pd.concat(curves)),('capacity',pd.DataFrame(caprows))]:
        df.to_csv(OUT/(title+'.csv'),index=False,encoding='utf-8-sig',float_format='%.8f')
    print(len(pick),'rules',n,'paths',len(log),'trades')
if __name__=='__main__':
    unittest.main(exit=False)
    audit()
