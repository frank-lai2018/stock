"""第二十七階段：長走勢結束後的 10 個月等待，遇到大跌並站回月均線時提前結束。

用法：python book_resume.py run 市場 | show | account 市場 | accshow
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
RES=sys.argv[1:];sys.argv=['book_slots.py','_']
from book_slots import *
from book_second import events
def phases(dates,close,k=20,wait=10):
    """每個交易日的狀態，月線只用已完成的月份：'可買'、'過頭'、'等待'、'提前'（大跌後站回）、'只站回'（沒有大跌）。"""
    s=pd.Series(np.asarray(close,float),index=dates);m=pd.Series(s.index).str[:7].to_numpy();at=np.flatnonzero(np.r_[m[1:]!=m[:-1],False]);c=s.to_numpy()[at];e=pd.Series(c).ewm(span=20,adjust=False,min_periods=20).mean().to_numpy();hit=np.array([a for a,_ in events(s)],int);run=0;gap=999;over=0;low=False;o=[]
    for q,(a,b) in enumerate(zip(c,e)):
        ok=np.isfinite(b)
        if ok and a>b:run+=1;gap=min(gap+1,999)
        else:
            if run>=k:gap=0;over=at[q]
            else:gap=min(gap+1,999)
            run=0
        # 大跌可能在長走勢結束的當月或之前幾天就觸發，因此從結束當月的月初算起
        start=at[q-1]+1 if q else 0
        if gap==0:first=start
        crashed=gap<999 and ((hit>=first)&(hit<=at[q])).any() if gap<wait else False;t0=hit[(hit>=first)&(hit<=at[q])][0] if crashed else None
        if gap==0:low=False
        if crashed and ok and a<=b and at[q]>=t0:low=True
        o.append('過頭' if run>=k else '可買' if gap>=wait else '提前' if crashed and low and run>0 else '只站回' if run>0 else '等待')
    return pd.Series(o,index=at)
def load(nm):
    p,_=sample(nm);ix=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close if nm[:2]=='台股' else pd.Series(p.index.astype(float),index=p.dates);h=phases(ix.index.to_numpy(str),ix);h.index=ix.index[h.index];st=h.reindex(ix.index).ffill().reindex(p.dates).ffill().fillna('可買').to_numpy(str);return p,st
if __name__=='__main__':
    table()
    if RES[0]=='run':
        nm=RES[1];p,st=load(nm);same=((st=='可買')==p.buy).mean();i,t=trades(p,960,free=True);r,d,_,_,h=full(p,i,t,SPEED['中'],.40);out=[pd.DataFrame(dict(池='S1',r=r,狀態=st[t],date=p.dates[t]))];rng=np.random.default_rng(11);I=[];Q=[]
        for x in [x for x in month_ends(p) if x>=249 and x+961<p.n and p.lo<=p.dates[x]<p.hi and st[x] in('提前','只站回')]:
            ok=np.flatnonzero(p.ok[:,x]&p.can[:,x+1])
            if len(ok)>=20:c=rng.choice(ok,min(30,len(ok)),replace=False);I.append(c);Q+=[x]*len(c)
        if I:a=np.concatenate(I);b=np.array(Q);w=p.entry(a,b,960);a,b=a[w],b[w];out.append(pd.DataFrame(dict(池='隨機',r=full(p,a,b,SPEED['中'],.40)[0],狀態=st[b],date=p.dates[b])))
        z=pd.concat(out);z['市場']='台股' if nm[:2]=='台股' else nm;z.to_pickle(cache/f'book_resume_{NAMES9.index(nm)}.pkl');print(nm,'可買與現行規則一致',round(same*100,2),'%','各狀態月份',z[z.池=='S1'].groupby('狀態').date.nunique().to_dict(),'提前的月份',sorted(set(z[(z.狀態=='提前')&(z.池=='S1')].date.str[:7]))[:40])
    if RES[0]=='show':
        z=pd.concat([pd.read_pickle(cache/f'book_resume_{k}.pkl') for k in range(9)],ignore_index=True);f=lambda v:f'{(v>0).mean()*100:.1f}/{v.mean()*100:+.1f}({len(v)//10})' if len(v) else '—';M=['台股','美股','日本','英國','歐陸','香港','澳洲','加拿大'];S=z[z.池=='S1'];print('S1，勝率／每筆（月份數）');t=pd.DataFrame({k:{m:f(S[(S.市場==m)&(S.狀態==k)].r) for m in M}|{'合計':f(S[S.狀態==k].r)} for k in ('可買','提前','只站回','等待','過頭')});print(t.to_string());t.to_csv(OUT/'resume.csv',encoding='utf-8-sig');R=z[z.池=='隨機'];print('隨機，提前',f(R[R.狀態=='提前'].r),'只站回',f(R[R.狀態=='只站回'].r));x=S[S.狀態=='提前'];g=x.groupby('市場').r.agg(lambda v:(v>0).mean()*100);print('提前的市場勝率達八成',int((g>=80).sum()),'/',len(g));y=x.groupby(['市場',x.date.str[:4]]).r.agg(月份=lambda v:len(v)//10,勝率=lambda v:(v>0).mean()*100,每筆=lambda v:v.mean()*100);print(y.round(1).to_string())
