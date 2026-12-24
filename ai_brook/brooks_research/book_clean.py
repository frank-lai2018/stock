"""修正還原股價中的假漲跌。台股有漲跌幅限制，超過限制的還原報酬必為資料錯誤或減資未還原。

用法：python book_clean.py count | effect
"""
import sys
from book_lib import *
def limits(p):return np.where(p.dates>='2015-06-01',.11,.08).astype('float32')   # 法定 10% 與 7%，加上跳動單位的寬限
def faults(p,settle=10):
    """超過漲跌幅限制的 (股票, 交易日)。上市前 10 個交易日沒有限制，不計。"""
    live=np.isfinite(p.c);prev=np.full_like(p.last,np.nan);prev[:,1:]=p.last[:,:-1];r=p.c/prev-1;first=np.where(live.any(1),live.argmax(1),p.n);age=np.cumsum(live,axis=1);gap=np.ones(live.shape,'float32')
    if p.tag=='old':   # Yahoo 有整天缺資料，面板已移除那些日子。用交易所完整日曆算實際隔了幾個交易日，再放寬幾倍
        full=pd.read_csv(cache/'index_1997.csv').trade_date.to_numpy(str);at=np.searchsorted(full,p.dates);seen=np.maximum.accumulate(np.where(live,at[None],-1),axis=1);gap[:,1:]=np.clip(at[None,1:]-seen[:,:-1],1,15)
    return live&(age>settle)&(np.abs(r)>(1+limits(p)[None])**gap-1),r
def raw_return(p):
    """未還原收盤的報酬。只有資料庫面板有原始價。"""
    if p.tag!='new':return None
    from goal_data import raw
    c=pd.DataFrame(np.asarray(raw[:,3]).T).ffill().to_numpy('float32').T;q=np.full_like(c,np.nan);q[:,1:]=c[:,1:]/c[:,:-1]-1;return q
def clean(p):
    """原地修正。原始報酬在限制內就採用原始報酬，否則當天視為 0%。之後的價格一起平移。"""
    bad,r=faults(p);q=raw_return(p);lim=limits(p)[None];want=np.where(np.isfinite(q)&(np.abs(q)<=lim),q,0) if q is not None else np.zeros_like(r);k=np.where(bad,(1+want)/(1+r),1.).astype(float);k=np.cumprod(k,axis=1).astype('float32')
    for n in ('o','h','l','c','last'):setattr(p,n,(getattr(p,n)*k).astype('float32'))
    p.L=None;p.fixed=bad;return p
if __name__=='__main__':
    table()
    if sys.argv[1]=='count':
        for tag in ('new','old'):
            p=Panel(tag);b,r=faults(p);i,t=np.nonzero(b);d=pd.DataFrame(dict(code=p.codes[i].astype(str),date=p.dates[t],r=r[i,t]*100));q=raw_return(p);print(tag,'假漲跌',len(d),'日',d.code.nunique(),'檔，下跌',int((d.r<0).sum()),'上漲',int((d.r>0).sum()));print('  逐年',d.groupby(d.date.str[:4]).size().to_dict())
            if q is not None:v=q[i,t];print('  原始報酬在限制內',int((np.abs(v)<=limits(p)[t]).sum()),'，超出（多為減資或分割）',int((np.abs(v)>limits(p)[t]).sum()))
            c=clean(p);b2,_=faults(c);print('  修正後剩下',int(b2.sum()))
    if sys.argv[1]=='effect':
        # 相同的選股，用修正前後的股價各算一次
        from book_b80 import apply,RULE,WIDE,brief,picks
        H2=dict(R=.15,K=1,S=0,goal='遞減30→10',L=960);rows=[]
        for tag,lo,hi in (('old','2001','2011'),('new','2011','2099')):
            a=Panel(tag);b=clean(Panel(tag))
            for nm,k in (('緊停損',RULE),('寬停損',WIDE),('H2',H2)):
                d=picks(a,lo,hi,k['L']);x=apply(a,d.i,d.t,**k);y=apply(b,d.i,d.t,**k);hit=np.array([b.fixed[i,t+1:t+1+int(n)].any() for i,t,n in zip(d.i,d.t,np.maximum(x.days,y.days))]);diff=np.abs(x.r-y.r)>1e-4;u,v=brief(x),brief(y);rows.append(dict(資料=tag,做法=nm,筆數=len(d),持有期含假漲跌=int(hit.sum()),結果改變=int(diff.sum()),**{f'{n} {m}':z[n] for n in ('勝率','每筆平均','虧損平均','最差') for m,z in (('前',u),('後',v))}))
                for j in np.flatnonzero(diff)[:4]:print(tag,nm,a.codes[d.i[j]],d.date[j],'前',round(float(x.r[j])*100,1),'後',round(float(y.r[j])*100,1))
        t=pd.DataFrame(rows);print(t.round(2).to_string(index=False));t.to_csv(OUT/'clean_effect.csv',index=False,encoding='utf-8-sig',float_format='%.3f')
