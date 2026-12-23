"""第十七階段：C1 的停利遞減與加碼，8 次大跌，含後來下市的公司。

用法：python book_c1_fade.py
"""
import sys
from book_c1_gone import *
from book_us import crash
T3=lambda *v:np.repeat(v,240).astype(float)
PLANS={'固定 30%':T3(.3,.3,.3),'固定 50%':T3(.5,.5,.5),'30→25→20':T3(.30,.25,.20),'40→30→20':T3(.40,.30,.20),'50→35→20':T3(.50,.35,.20),'50→40→30':T3(.50,.40,.30)};AFTER=T3(.20,.17,.13)
def walk(M,days,g,allow=None,R=.15,after=AFTER):
    """逐日走。days 為每欄對應第幾個交易日（2009 年前段每五日取樣）。加碼當天不停利，目標調低當天若開盤已超過則以開盤價賣。"""
    h,l,o,c=M;N,L=c.shape;px=np.full(N,np.nan);out=np.full(N,L-1);avg=np.ones(N);two=np.zeros(N,bool);live=np.ones(N,bool)
    for j in range(L):
        d=days[j]-1;prev=days[j-1]-1 if j else d;add=live&~two&(l[:,j]<=1-R+1e-9) if allow is not None and allow[j] else np.zeros(N,bool);b=np.where(add,np.minimum(o[:,j],1-R),1.);goal=np.where(two,avg*(1+after[d]),1+g[d]);hit=live&~add&(h[:,j]>=goal-1e-9);cut=(np.where(two,after[d]<after[prev],g[d]<g[prev]));px=np.where(hit,np.where(cut&np.isfinite(o[:,j]),np.maximum(goal,o[:,j]),goal),px);out=np.where(hit,j,out);avg=np.where(add,2/(1+1/b),avg);two|=add;live&=~hit
    last=c[:,-1];px=np.where(live,last,px);return COST(px/avg),np.asarray(days)[out],np.where(two,2,1)
def baskets():
    """8 次大跌各 20 檔的價格路徑，含後來下市的公司。回傳 (訊號日, 路徑, 天數, 是否可加碼)。"""
    s=pd.read_csv(cache/'index_1997.csv');d=s.trade_date.tolist();ok_=~crash(s.close.to_numpy(float));al=lambda day,days:ok_[np.minimum(d.index(day)+np.asarray(days),len(d)-1)]
    for day,cd,am,M,G in early():
        full=tuple(np.vstack([M[k]]+[r['M'][k][None] for r in G]) for k in range(4));k=np.argsort(-np.r_[am,[r['amount'] for r in G]])[:20];q=np.arange(1,CAP+1);yield day,tuple(m[k] for m in full),q,al(day,q)
    g8.ex=pull("select stock_id::int stock_id,action_date::text action_date,prev_close/ref_price f from corp_action where kind='div' and action_date between '2008-07-01' and '2010-01-04' and stock_id ~ '^[1-9][0-9]{3}$' and prev_close>0 and ref_price>0");day='2009-01-05';x,C,days,_,_=g8.rebuild(day,CAP);C=pd.DataFrame(C).ffill(axis=1).to_numpy();q=(x.amount.rank(pct=True)+x.pbr.where(x.pbr>0).rank(pct=True,ascending=False).fillna(0)).to_numpy();k=np.argsort(-q,kind='stable')[:20];yield day,(C[k],)*4,np.asarray(days),al(day,days)
    for day in DAYS:
        t=int(np.searchsorted(dates,day));H=min(CAP,n-1-t);x=factors(t);e,u=fill(x.i.to_numpy(),t);x=x[u>0].reset_index(drop=True);M=matrix(x.i.to_numpy(),t,H);v=book_value(day);G=gone_paths(day,H);g=pd.DataFrame([{k:r[k] for k in ('stock_id','amount')} for r in G]);g['pbr']=g.stock_id.astype(str).map(v).where(lambda z:z>0);A=pd.concat([x[['stock_id','amount','pbr']],g],ignore_index=True);k=np.argsort(-(A.amount.rank(pct=True)+A.pbr.rank(pct=True,ascending=False).fillna(0)).to_numpy(),kind='stable')[:20];full=tuple(np.vstack([M[a]]+[r['M'][a][None] for r in G]) for a in range(4));q=np.arange(1,H+1);yield day,tuple(m[k] for m in full),q,al(day,q)
if __name__=='__main__':
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',230);rows=[]
    for day,M,days,al in baskets():
        assert len(M[3])==20
        for nm,g in PLANS.items():
            for add in (0,1):
                r,j,u=walk(M,days,g,al if add else None)
                if nm in('固定 30%','固定 50%') and not add:a=apply(M,'limit',g[0])[0];assert np.allclose(a,r,atol=1e-9),(day,nm)
                rows.append(dict(訊號日=day,停利=nm,加碼=add,勝率=(r>0).mean()*100,每筆=r.mean()*100,最差=r.min()*100,天數=j.mean(),資金加權=(r*u).sum()/u.sum()*100,加碼比例=(u>1).mean()*100,虧損平均=r[r<=0].mean()*100 if (r<=0).any() else np.nan))
    z=pd.DataFrame(rows).sort_values(['停利','加碼','訊號日']);z.to_csv(OUT/'c1_fade.csv',index=False,encoding='utf-8-sig',float_format='%.2f');z['段']=np.where(z.訊號日<'2013','前四次','後四次');g=z.groupby(['停利','加碼','段'])[['勝率','每筆']].mean().unstack();a=z.groupby(['停利','加碼'])[['勝率','每筆','天數','資金加權','加碼比例']].mean();a['最差']=z.groupby(['停利','加碼']).最差.min();a['最低一次勝率']=z.groupby(['停利','加碼']).勝率.min();t=pd.concat([g.set_axis([f'{b}{c}' for c,b in g.columns],axis=1),a],axis=1).reindex([(k,b) for b in (0,1) for k in PLANS]);print(t.round(1).to_string());b=t.loc[('固定 30%',0)];ok=t[t.前四次勝率>=b.前四次勝率-1e-9];best=ok.前四次每筆.idxmax();v=t.loc[best];print('挑選期合格',list(ok.index));print('被選中',best,'｜後四次勝率差',round(v.後四次勝率-b.後四次勝率,1),'每筆差',round(v.後四次每筆-b.後四次每筆,1));print(z.assign(格=[f'{x:.0f}/{y:+.1f}' for x,y in zip(z.勝率,z.每筆)]).pivot(index='訊號日',columns=['加碼','停利'],values='格')[[(b_,k) for b_ in (0,1) for k in PLANS]].T.to_string())
