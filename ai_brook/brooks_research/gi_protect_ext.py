"""Supplementary checks: looser overlays beyond the grid edge, with or without the +80% limit.

Run after gi_protect.py. These settings were added after seeing the 160-rule grid, so they
only test whether its conclusion survives at the boundary. They are not candidates.
"""
from gi_protect import *
from gi_protect_checks import verify

PLUS=[0,40,50,60]
TR=[(0,0),*product([40,50,60],[15,20,25,30])]
BE=[0,30,40,50]
def label(cap,t,w,p,b):return f'C{cap}_'+name(t,w,p,b)

def run():
    d=signals()
    # Single mechanisms only. The two rows without any overlay are the published baselines.
    plan=[(cap,t,w,b) for cap in (80,0) for t,w in TR for b in BE if not (t and b)]
    rows=[];paths=0
    for cap,t,w,b in plan:
        for p,g in exits(d,t,w,b,cap=cap,parts=PLUS if not (t or b) else [0]):
            if not cap:assert not (g.reason=='target').any()
            for ph,po,a,start,end in split(g):
                if po!='expanded':continue
                x=select(a,2,10)
                stats,_,_=describe(x,start,end)
                if ph=='continuous':
                    for r in x.itertuples():verify(r,t,w,p,b,cap);paths+=1
                rows.append(dict(phase=ph,rule=label(cap,t,w,p,b),cap=cap,trail=t,draw=w,partial=p,be=b,**stats,
                    trailing_n=(x.reason=='trailing').sum(),be_n=(x.reason=='breakeven').sum(),half_n=(x.halfday>=0).sum(),
                    over1=(x.ret>.01).mean()*100))
    s=pd.DataFrame(rows)
    assert not s.duplicated(['phase','rule']).any()
    # Both uncapped and capped baselines must reproduce the earlier study.
    old=pd.concat([pd.read_csv(root/'gi_exits/summary.csv').query("pool=='expanded' and tp==80 and sl==12"),
                   pd.read_csv(root/'gi_exits/local.csv').query('tp==0')])
    for cap in (80,0):
        a=s.query("cap==@cap and trail==0 and partial==0 and be==0").set_index('phase').sort_index()
        q=old.query('tp==@cap').set_index('phase').sort_index()
        for k in ['n','wins','win','mean','median','profit_ntd','mdd','worst']:
            assert np.allclose(a[k],q[k]),(cap,k)
    # Shared settings must match the main grid.
    grid=pd.read_csv(OUT/'summary.csv').query("pool=='expanded'").set_index(['phase','rule'])
    same=0
    for r in s[s.cap==80].itertuples():
        tag=name(r.trail,r.draw,r.partial,r.be)
        if (r.phase,tag) in grid.index:
            q=grid.loc[(r.phase,tag)]
            assert np.isclose(q['mean'],r.mean) and q.profit_ntd==r.profit_ntd and np.isclose(q.mdd,r.mdd)
            same+=1
    s.to_csv(OUT/'boundary.csv',index=False,encoding='utf-8-sig')
    print(s.rule.nunique(),'rules',paths,'paths verified',same,'rows matched to grid')
    print(s.query("phase=='continuous'").sort_values(['cap','profit_ntd'],ascending=False)[['rule','n','win','mean','median','over1','profit_ntd','mdd','worst','target_n','trailing_n','be_n','half_n']].round(2).to_string(index=False))
if __name__=='__main__':run()
