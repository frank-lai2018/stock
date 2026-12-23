"""第二十五階段：大盤轉壞時，手上的 S1 部位要抱著還是賣掉。

用法：python book_hold.py run 市場（台股old、台股new、美股、日本、英國、歐陸、香港、澳洲、加拿大）| show
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
HOLD=sys.argv[1:];sys.argv=['book_slots.py','_']
from book_slots import *
from book_second import events
def turning(dates,close):
    """三種事件的日期位置：觸發大跌、月收盤跌破 20 個月 EMA、長走勢後第一次跌破。訊號為收盤，隔日開盤賣。"""
    s=pd.Series(np.asarray(close,float),index=dates);m=pd.Series(s.index).str[:7].to_numpy();at=np.flatnonzero(np.r_[m[1:]!=m[:-1],False]);c=s.to_numpy()[at];e=pd.Series(c).ewm(span=20,adjust=False,min_periods=20).mean().to_numpy();below=[];long_=[];run=0
    for k,a,b in zip(at,c,e):
        if not np.isfinite(b):continue
        if a>b:run+=1
        else:
            if run:below.append(k)
            if run>=20:long_.append(k)
            run=0
    return dict(乙=np.array([k for k,_ in events(s)],int),丙=np.array(below,int),丁=np.array(long_,int))
if __name__=='__main__':
    table()
    if HOLD[0]=='run':
        nm=HOLD[1];p,_=sample(nm);i,t=trades(p,960);r,d,_,_,h=full(p,i,t,SPEED['中'],.40);ix=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close.reindex(p.dates).ffill().to_numpy(float) if nm[:2]=='台股' else p.index;E=turning(p.dates,ix);x=pd.DataFrame(dict(市場='台股' if nm[:2]=='台股' else nm,date=p.dates[t],r=r,days=d))
        for k,ev in E.items():
            q=np.searchsorted(ev,t+1,'left');z=np.where(q<len(ev),ev[np.minimum(q,max(len(ev)-1,0))] if len(ev) else p.n+9,p.n+9);op=z+1<t+d;v=r.copy();w=np.flatnonzero(op)
            for j in w:   # 停牌就等到下一個有交易的日子
                a=np.flatnonzero(np.isfinite(p.o[i[j],z[j]+1:z[j]+31]));px=p.o[i[j],z[j]+1+a[0]] if len(a) else p.last[i[j],z[j]+1];v[j]=COST(px/p.o[i[j],t[j]+1])
            x[k]=v;x[k+'持有']=op;x[k+'事件']=[p.dates[c] if o else '' for c,o in zip(np.minimum(z,p.n-1),op)]
        x.to_pickle(cache/f'book_hold_{NAMES9.index(nm)}.pkl');print(nm,len(x),{k:int(x[k+'持有'].sum()) for k in E})
    if HOLD[0]=='show':
        z=pd.concat([pd.read_pickle(cache/f'book_hold_{k}.pkl') for k in range(9)],ignore_index=True);f=lambda v:f'{(v>0).mean()*100:.1f}/{v.mean()*100:+.1f}';rows=[]
        for k in '乙丙丁':
            for m in [*z.市場.unique(),'合計']:x=z[(z.市場==m)|(m=='合計')];a=x[x[k+'持有']];rows.append(dict(做法=k,市場=m,事件數=a.groupby('市場')[k+'事件'].nunique().sum(),當時持有=len(a),抱著=f(a.r),賣掉=f(a[k]),每筆差=(a[k].mean()-a.r.mean())*100,全部抱著=f(x.r),全部賣掉=f(x[k]),全部勝率差=((x[k]>0).mean()-(x.r>0).mean())*100,全部每筆差=(x[k].mean()-x.r.mean())*100))
        t=pd.DataFrame(rows);t.to_csv(OUT/'s1_hold.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(1).to_string(index=False))
        for k in '乙丙丁':x=t[(t.做法==k)&(t.市場!='合計')];print(k,'每筆較高的市場',int((x.全部每筆差>0).sum()),'/ 8','合計勝率差',round(float(t[(t.做法==k)&(t.市場=='合計')].全部勝率差.iloc[0]),1))
        a=z[(z.市場=='台股')&z.乙持有];g=a.groupby('乙事件').agg(持有=('r','size'),抱著勝率=('r',lambda v:(v>0).mean()*100),抱著平均=('r',lambda v:v.mean()*100),賣掉勝率=('乙',lambda v:(v>0).mean()*100),賣掉平均=('乙',lambda v:v.mean()*100));print('\n台股每次觸發大跌時手上的 S1');print(g.round(1).to_string());g.to_csv(OUT/'s1_hold_tw.csv',encoding='utf-8-sig',float_format='%.2f')
