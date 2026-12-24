"""第二十三階段：S1 帳戶同時持有幾檔、每月最多買幾檔。

用法：python book_slots.py run 樣本 份 總份 | show　樣本為 台股old、台股new、美股、日本、英國、歐陸、香港、澳洲、加拿大
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
SLOT=sys.argv[1:];sys.argv=['book_mix.py','_']
from book_mix import *
NAMES9=['台股old','台股new','美股','日本','英國','歐陸','香港','澳洲','加拿大'];GRID=[(n,m) for n in (10,20,40) for m in (3,5,10,None)]
def sample(nm):
    """面板與每個月底的名單，不能買的月份為空。"""
    if nm[:2]=='台股':p=pool(nm[2:]);lo,hi=('2010-12','2099') if nm=='台股new' else ('2000-12','2011')
    elif nm=='美股':p=pool('us');lo,hi='1984-12','2099'
    else:p=Panel(f'x{NAMES9.index(nm)-3}');p.allow=~crash(p.index);p.buy=can_buy(p.dates,p.index);p.lo,p.hi,p.name='1990','2099',nm;lo,hi='1990','2099'
    C=calm_at(p,month_ends(p),60);return p,{t:(v if p.buy[t] else []) for t,v in C.items() if lo<=p.dates[t]<hi}
def worst12(nav,k=245):return (nav[k:]/nav[:-k]-1).min()*100 if len(nav)>k else np.nan
if __name__=='__main__':
    table();t0=time.time()
    if SLOT[0]=='run':
        nm,a,b=SLOT[1],int(SLOT[2]),int(SLOT[3]);p,use=sample(nm);rows=[]
        for n,m in GRID[a::b]:
            for t in sorted(use)[:12:3]:nav,T,O,u,_=together(p,use,t,p.n-1,slots=n,most=m);y=(pd.Timestamp(p.dates[-1])-pd.Timestamp(p.dates[t])).days/365.25;r,q=quality(nav,y);rows.append(dict(樣本=nm,檔數=n,每月上限=m or 99,起始=p.dates[t][:7],年化=r,最大回撤=q,最差一年=worst12(nav),平均投入=u.mean()*100,已結束=len(T),勝率=(T.r>0).mean()*100,每筆=T.r.mean()*100))
        pd.DataFrame(rows).to_pickle(cache/f'book_slots_{NAMES9.index(nm)}_{a}.pkl');print(nm,a,round(time.time()-t0),'秒')
    if SLOT[0]=='show':
        t=pd.concat([pd.read_pickle(f) for f in sorted(cache.glob('book_slots_*_*.pkl'))],ignore_index=True);t.to_csv(OUT/'s1_slots.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=t.groupby(['樣本','檔數','每月上限'])[['年化','最大回撤','最差一年','平均投入','勝率','每筆']].mean();g['比']=g.年化/g.最大回撤.abs();K=[(n,m or 99) for n,m in GRID];f=lambda c:g[c].unstack(0)[NAMES9].reindex(K)
        for c in ('年化','最大回撤','比','最差一年'):x=f(c);x['挑選三段']=x[NAMES9[:3]].mean(axis=1);x['新市場六個']=x[NAMES9[3:]].mean(axis=1);print('\n'+c);print(x.round(2 if c=='比' else 1).to_string())
        r,a=f('比'),f('年化');dev,new=NAMES9[:3],NAMES9[3:];b=(20,99);ok=[k for k in K if a.loc[k,dev].mean()>=a.loc[b,dev].mean()-1];best=max(ok,key=lambda k:r.loc[k,dev].mean());win=int((r.loc[best,new]>r.loc[b,new]).sum());print('\n挑選期合格',ok,'→ 選',best,'｜新市場比值較高',win,'/ 6','｜年化差',round(a.loc[best,new].mean()-a.loc[b,new].mean(),2),'｜通過',win>=4 and a.loc[best,new].mean()>=a.loc[b,new].mean()-1);h=pd.concat([f('平均投入').mean(axis=1).rename('平均投入'),f('勝率').mean(axis=1).rename('勝率'),f('每筆').mean(axis=1).rename('每筆')],axis=1);print(h.round(1).to_string());s=t.groupby(['樣本','檔數','每月上限']).年化.agg(lambda v:v.max()-v.min()).unstack(0)[NAMES9].reindex(K);print('四個起始月年化的最大差距，九個樣本平均');print(s.mean(axis=1).round(1).to_string())
    if SLOT[0]=='index':
        # 同樣四個起始月，一直持有當地指數。台股 2011 年起為 0050 含息，DAX 含息，其餘不含息
        t=pd.read_csv(OUT/'s1_slots.csv',encoding='utf-8-sig');t=t[(t.檔數==20)&(t.每月上限==99)];rows=[]
        for nm in NAMES9:
            if nm[:2]=='台股':z=np.load(cache/f'book_{nm[2:]}.npz');d=z['dates'];v=np.cumprod(1+market_returns(nm[2:],d))
            else:z=np.load(cache/('book_us.npz' if nm=='美股' else f'book_x{NAMES9.index(nm)-3}.npz'));d=z['dates'];v=z['index'].astype(float)
            for r in t[t.樣本==nm].itertuples():a=[k for k in range(len(d)) if d[k][:7]==r.起始][-1];y=(pd.Timestamp(d[-1])-pd.Timestamp(d[a])).days/365.25;q,m=quality(v[a:]/v[a],y);rows.append(dict(樣本=nm,起始=r.起始,S1年化=r.年化,S1回撤=r.最大回撤,S1最差一年=r.最差一年,指數年化=q,指數回撤=m,指數最差一年=worst12(v[a:]/v[a]),年數=y))
        x=pd.DataFrame(rows);x.to_csv(OUT/'s1_accounts_world.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(x.groupby('樣本',sort=False).mean(numeric_only=True).round(1).to_string());print(x.groupby('樣本',sort=False).起始.first().to_dict())
