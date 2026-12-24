"""第三十九階段：大盤月線連續 20 個月以上沒碰均線後，第一次碰到要不要買。規則見 goal80/protocol.md 的亥之三十九。

用法：python book_touch.py index | stock 樣本 | show　樣本為 book_now 的十個與 book_abroad2 的七個
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
TOUCH=sys.argv[1:];sys.argv=['book_own.py','_']
from book_own import *
from goal_e1_world import MARKETS,closes
def indexes():
    """15 個大盤指數的日收盤。"""
    a=pd.read_csv(cache/'index_1990.csv').set_index('trade_date').close;b=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;o={nm:closes(k) for k,nm in MARKETS.items()};o['台股']=pd.concat([a,b[b.index>a.index[-1]]])
    for nm,box,s in (('澳洲','abroad','_AXJO'),('加拿大','abroad','_GSPTSE'),('印度','abroad2','_BSESN'),('新加坡','abroad2','_STI'),('巴西','abroad2','_BVSP'),('瑞典','abroad2','_OMX')):z=np.load(cache/box/f'{s}.npz');g=z['c']>0;d=z['d'][g].astype(int);o[nm]=pd.Series(z['c'][g].astype(float),index=[f'{x//10000}-{x//100%100:02d}-{x%100:02d}' for x in d]);o[nm]=o[nm][~o[nm].index.duplicated()]
    return o
def touches(s,need=20):
    """(訊號位置, 之前連續幾個月沒碰均線)。均線一律用上個月底的值，盤中就能判斷。"""
    v=s.to_numpy(float);mo=pd.Series(s.index).str[:7].to_numpy();end=np.flatnonzero(np.r_[mo[1:]!=mo[:-1],True]);start=np.r_[0,end[:-1]+1];e=pd.Series(v[end]).ewm(span=20,adjust=False,min_periods=20).mean().to_numpy();run=0;out=[]
    for k in range(1,len(end)):
        E=e[k-1]
        if not np.isfinite(E):continue
        w=v[start[k]:end[k]+1]
        if w.min()>E:run+=1
        else:
            if run>=need:out.append((int(start[k]+np.flatnonzero(w<=E)[0]),run))
            run=0
    return out,run
def leave(v,t,high):
    """訊號隔日收盤買進後的三種出場。資料不足為 NaN。"""
    r=[np.nan]*3;p=v[t+2:]/v[t+1]
    if len(p)>=960:q=p[:960];h=high/v[t+1];k=np.flatnonzero(q>=h);r[0]=COST(h) if len(k) else COST(q[-1])
    if len(p)>=720:q=p[:720];r[1]=COST(1.3) if (q>=1.3).any() else COST(q[-1])
    return r
if __name__=='__main__':
    table();what=TOUCH[0]
    if what=='index':
        rows=[];base=[];g=SPEED['中']
        for nm,s in indexes().items():
            v=s.to_numpy(float);d=s.index.to_numpy(str);we=week_end(d);S,now=touches(s)
            def third(t):
                if t+1+960>=len(v):return np.nan
                q=(v[t+2:t+962]/v[t+1]).astype('float32');M=(q[None],q[None],np.r_[1.,q[:-1]].astype('float32')[None],q[None]);return float(play(M,np.ones((1,960),bool),we[None,t+2:t+962],None,(g,g),0,None,S=.40)[0][0])
            for t,run in S:
                if t+1>=len(v):continue
                hi=v[max(0,t-400):t+1].max();a=leave(v,t,hi);p=v[t+2:t+962]/v[t+1];up=np.flatnonzero(p>=hi/v[t+1]);dn=np.flatnonzero(p<=.8);first='前高' if len(up) and (not len(dn) or up[0]<dn[0]) else '再跌 20%' if len(dn) else '未定';rows.append(dict(市場=nm,訊號=d[t],之前月數=run,距前高=(hi/v[t]-1)*100,回到前高=a[0]*100,漲30=a[1]*100,S1出場=third(t)*100,先到=first,一年內最深=(v[t+2:t+252].min()/v[t+1]-1)*100 if t+252<len(v) else np.nan))
            mo=pd.Series(d).str[:7].to_numpy();E=np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False])
            for t in E:
                if t<400 or t+722>=len(v):continue
                a=leave(v,t,v[max(0,t-400):t+1].max());base.append(dict(市場=nm,漲30=a[1]*100,S1出場=third(t)*100))
            print(nm,d[0],d[-1],'訊號',len(S),'目前連續未碰均線',now,'個月')
        x=pd.DataFrame(rows);b=pd.DataFrame(base).groupby('市場').agg(基準勝率=('漲30',lambda v:(v>0).mean()*100),基準每筆=('漲30','mean'),基準S1勝率=('S1出場',lambda v:(v.dropna()>0).mean()*100),基準S1每筆=('S1出場','mean')).reset_index();x=x.merge(b,on='市場');x.to_csv(OUT/'touch_index.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(x.round(1).to_string(index=False));f=lambda c:(x[c].notna().sum(),round((x[c].dropna()>0).mean()*100,1),round(x[c].mean(),1),round(x[c].min(),1))
        for c in ('回到前高','漲30','S1出場'):print(c,'次數、獲利比例、平均、最差',f(c))
        y=x[x.漲30.notna()];print('同指數基準，依事件加權　漲30',round(y.基準勝率.mean(),1),round(y.基準每筆.mean(),1),'｜S1 出場',round(y.基準S1勝率.mean(),1),round(y.基準S1每筆.mean(),1));print('先到',x.先到.value_counts().to_dict(),'｜距前高中位',round(x.距前高.median(),1))
    if what=='stock':
        nm=TOUCH[1];p,_=panel_of(nm);S=indexes();src={'韓國':'韓國綜合','印度':'印度','東南亞':'新加坡','拉丁美洲':'巴西','北歐':'瑞典','美國中型':'標普 500','美國小型':'標普 500','美股':'標普 500','日本':'日經 225','英國':'英國富時 100','歐陸':'德國 DAX','香港':'恆生','澳洲':'澳洲','加拿大':'加拿大'}.get(nm,'台股');s=S[src];rows=[];G=(SPEED['中'],SPEED['中']);we=week_end(p.dates)
        for t0,run in touches(s)[0]:
            day=s.index[t0];t=int(np.searchsorted(p.dates,day,side='right'))-1
            if t<250 or p.dates[t]<str((pd.Timestamp(day)-pd.Timedelta(days=6)).date()) or t+1>=p.n:continue
            if nm=='台股90' and day>='2000-06' or nm=='台股old' and not '2000-06'<=day<'2011' or nm=='台股new' and day<'2011':continue
            ok=np.flatnonzero(p.ok[:,t]&p.can[:,t+1])
            if len(ok)<20:continue
            i=calm_at(p,[t],20).get(t)
            if i is None:continue
            q=np.full(len(i),t);o=np.full(len(ok),t);r=dict(樣本=nm,訊號=day,之前月數=run,檔數=len(i))
            if t+721<p.n:
                h=np.full(720,.30);z=play(p.paths(i,q,720),np.ones((len(i),720),bool),np.repeat(we[None,t+1:t+721],len(i),0),None,(h,h),0,None,S=9.)[0];y=play(p.paths(ok,o,720),np.ones((len(ok),720),bool),np.repeat(we[None,t+1:t+721],len(ok),0),None,(h,h),0,None,S=9.)[0];r.update(漲30勝率=(z>0).mean()*100,漲30每筆=z.mean()*100,全部勝率=(y>0).mean()*100,全部每筆=y.mean()*100)
            if t+961<p.n:z=full(p,i,q,G[0],.40)[0];r.update(S1勝率=(z>0).mean()*100,S1每筆=z.mean()*100)
            rows.append(r)
        pd.DataFrame(rows).to_pickle(cache/f'book_touch_{(ALL+NEW7).index(nm)}.pkl');print(nm,'事件',len(rows))
    if what=='show':
        x=pd.concat([pd.read_pickle(cache/f'book_touch_{k}.pkl') for k in range(17)],ignore_index=True);x.to_csv(OUT/'touch_stock.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(x.round(1).to_string(index=False))
        for a in ('漲30','S1','全部'):v=x[x[a+'勝率'].notna()];print(a,len(v),'次，事件平均',round(v[a+'勝率'].mean(),1),round(v[a+'每筆'].mean(),1),'平均虧損',int((v[a+'每筆']<0).sum()),'達八成',round((v[a+'勝率']>=80).mean()*100))
