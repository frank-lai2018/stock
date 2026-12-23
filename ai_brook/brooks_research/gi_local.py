"""Exploratory checks around the main candidate and a run without a profit cap."""
from gi_grid import *
from b_checks import check_path

def run():
    d=signals()
    rows=[]
    for tp,sl in [*product([75,80,85],[11,12,13]),(0,12)]:
        # A finite unreachable limit preserves the existing rounding and gap code.
        g=replay(d,tp or 1000000,sl)
        if tp==0:
            assert not (g.reason=='target').any()
        for phase,pool,a,start,end in split(g):
            if pool!='expanded':continue
            x=select(a,2,10)
            if phase=='continuous':
                for r in x.itertuples():check_path('grid',r)
            stats,_,_=describe(x,start,end)
            rows.append(dict(phase=phase,pool=pool,tp=tp,sl=sl,**stats))
    s=pd.DataFrame(rows)
    summary=pd.read_csv(out/'summary.csv')
    ref0=summary.query("pool=='expanded' and tp==80 and sl==12")
    for k in ['n','win','mean','profit_ntd','mdd']:
        assert np.allclose(ref0[k],s.query("tp==80 and sl==12")[k])
    s.to_csv(out/'local.csv',index=False,encoding='utf-8-sig')
    print(s.query("phase=='continuous' or tp==0")[['phase','tp','sl','n','win','mean','profit_ntd','mdd','target_n']].round(3).to_string(index=False))
if __name__=='__main__':run()
