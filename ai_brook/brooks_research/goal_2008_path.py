"""Trailing exits through the 2008 bear market, with every company listed at the time.

Prices are exchange closes every fifth session until 2010-01-04, then the database. The same weekly
sampling is applied to later crashes first, to show how far it drifts from the daily calculation.
"""
from goal_2008 import *
from goal_trail_near import matrix,trail
IDX=pd.read_csv(cache/'index_1997.csv').close.to_numpy();SEAM=CAL.index('2010-01-04');k0=int(np.searchsorted(dates,'2010-01-04'))
def exits(C,days):
    """C holds entry-relative closes at sampled sessions. Triggers and fills both use sampled closes."""
    C=pd.DataFrame(C).ffill(axis=1).to_numpy();r=np.arange(len(C));out={}
    before=np.c_[np.full(len(C),-np.inf),np.fmax.accumulate(C,axis=1)[:,:-1]]
    for nm,hit,px in (('trail',(before>=1.5)&(C<=before*.75),None),('+50',C>=1.5,1.5),('+100',C>=2,2.)):
        any_=hit.any(axis=1);j=np.where(any_,hit.argmax(axis=1),C.shape[1]-1);v=C[r,j]
        out[nm]=COST(np.where(any_&(px is not None),px or 0,v)),np.asarray(days)[j]
    out['time']=COST(C[:,-1]),np.full(len(C),days[-1]);return out
def calibrate():
    rows=[]
    for t in [t for t in triggers(.25) if t+720<n]:
        i=np.flatnonzero(ok[:,t]);M=matrix(i,t,720);w=np.arange(4,720,5);a=exits(M[3][:,w],w+1)['trail'][0];b=trail(M,.5,.25)[0]
        rows.append(dict(事件=dates[t],每日=f'{(b>0).mean()*100:.1f}% {b.mean()*100:+.1f}%',每週=f'{(a>0).mean()*100:.1f}% {a.mean()*100:+.1f}%'))
    print('取樣校準');print(pd.DataFrame(rows).to_string(index=False))
def rebuild(day,H=720):
    """Dividend-adjusted closes relative to the entry open, for all stocks liquid on the signal day."""
    t=CAL.index(day);a,v,b=market(day),market(day,'value'),market(CAL[t+1]);lock=(b.high==b.low)&(b.open/a.close.reindex(b.index)-1>=.065)
    x=a[(a.amount>=2e7)&(a.close>=10)].join(v[['pbr']]);x['buy']=b.open.where(~lock).reindex(x.index);x=x.dropna(subset=['buy']);w=[k for k in range(CAL.index('2008-07-02'),SEAM+1,5) if k>t]
    if w[-1]!=SEAM:w.append(SEAM)
    raw_=pd.DataFrame({k:market(CAL[k]).close.reindex(x.index) for k in w if (box/f"twse_price_{CAL[k].replace('-','')}.json").exists()});w=list(raw_.columns)
    f=pd.DataFrame(1.,index=x.index,columns=w);q=ex[(ex.stock_id.isin(x.index))&(ex.action_date>CAL[t+1])&(ex.action_date<=CAL[SEAM])]
    for r in q.itertuples():f.loc[r.stock_id,[k for k in w if CAL[k]>=r.action_date]]*=r.f
    cut=(shares('2010-01-04')/shares(day)).reindex(x.index);n_cut=0
    for s in cut.index[cut<.9]:
        z=raw_.loc[s].ffill();jump=(z/z.shift()).idxmax();f.loc[s,[k for k in w if k>=jump]]*=cut[s];n_cut+=1
    C=raw_.mul(f).div(x.buy,axis=0).ffill(axis=1).to_numpy()
    # After the seam follow the database day by day. Moves beyond the price limit are capital changes, not returns.
    later=np.arange(k0+1,k0+(t+H-SEAM)+1);i=np.minimum(np.searchsorted(codes,x.index),len(codes)-1);known=codes[i]==x.index
    g=daily[i][:,later];g=np.where(np.abs(g)>.105,0,g);g=np.where(np.isfinite(g),g,0);tail=C[:,-1:]*np.cumprod(1+g,axis=1);tail[~known]=np.nan
    grid=[k for k in (CAL.index(day)+h for h in (480,600,720)) if SEAM<k<=t+H]
    for k in grid:
        m=market(CAL[k]);miss=~known
        if m is not None:tail[miss,k-SEAM-1]=(m.close.reindex(x.index)/x.buy*f.iloc[:,-1]).to_numpy()[miss]
    return x,np.c_[C,tail],[k-t for k in w]+[SEAM-t+j for j in range(1,len(later)+1)],n_cut,int((~known).sum())
if __name__=='__main__':
    calibrate();ex=pull("select stock_id::int stock_id,action_date::text action_date,prev_close/ref_price f from corp_action where kind='div' and action_date between '2008-07-01' and '2010-01-04' and stock_id ~ '^[1-9][0-9]{3}$' and prev_close>0 and ref_price>0");rows=[]
    for day,nm in (('2008-07-02','觸發就買'),('2009-01-05','站上60日線')):
        x,C,days,cut,gone=rebuild(day);s=(x.amount.rank(pct=True)+x.pbr.where(x.pbr>0).rank(pct=True,ascending=False).fillna(0)).to_numpy();top=np.argsort(-s,kind='stable')[:20];low=np.nanmin(C,axis=1)
        for k,(r,d) in exits(C,days).items():
            for pool,g in (('全部',np.arange(len(x))),('20檔',top)):v=r[g];rows.append(dict(進場=nm,標的=pool,出場=k,檔數=len(v),勝率=(v>0).mean()*100,均值=v.mean()*100,中位=np.median(v)*100,賺五成=(v>=.485).mean()*100,最差=v.min()*100,天數=d[g].mean()))
        t=CAL.index(day);print(nm,day,'到',CAL[t+720],'指數',round((IDX[t+720]/IDX[t+1]-1)*100,1),'減資',cut,'後來下市',gone,'途中最深帳面 中位數',round((np.median(low)-1)*100,1),'20檔平均',round((np.nanmin(np.nanmean(C[top],axis=0))-1)*100,1))
    z=pd.DataFrame(rows);z.to_csv(OUT/'bear_2008_exits.csv',index=False,encoding='utf-8-sig',float_format='%.4f');pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',200);print(z.round(1).to_string(index=False))
