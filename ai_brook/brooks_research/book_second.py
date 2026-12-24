"""第十六階段：大跌後何時進場。觸發、第一次站上 60 日線、第二次站上、站上月均線，9 個市場的每一次大跌。

用法：python book_second.py
"""
import sys
from book_fade import *
from book_swing import sources
from book_us import crash
WAYS=['甲 觸發就買','乙 第一次站上60日線','丙 第二次訊號','丁 站上20月均線','戊 跌破月均線後站回'];EXITS=['漲30%','漲50%','B80 建議版'];EASY_=(np.repeat([.30,.27,.23,.20],240).astype('float32'),np.repeat([.20,.17,.13,.10],240).astype('float32'))
def events(s,level=.25,reset=.05):
    """每次大跌的觸發日與四種訊號日，只用當天以前的資料。沒有出現為 None。"""
    v=s.to_numpy(float);n=len(v);dd=(1-s/s.rolling(250,min_periods=120).max()).to_numpy();m=s.rolling(60).mean().to_numpy();mo=pd.Series(s.index).str[:7].to_numpy();me=np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False]);e=pd.Series(v[me]).ewm(span=20,adjust=False,min_periods=20).mean().to_numpy();up=me[v[me]>e];ups=set(up.tolist());out=[];on=False
    for k in range(250,n):
        if on and dd[k]<=reset:on=False
        if on or dd[k]<level:continue
        on=True;b=next((x for x in range(k,n) if v[x]>m[x]),None);c=None
        if b is not None:
            f=next((x for x in range(b+1,min(b+121,n)) if v[x]<m[x]),None)
            c=b+120 if f is None else next((x for x in range(f+1,n) if v[x]>m[x]),None)
            if c is not None and c>=n:c=None
        d=next((int(x) for x in up if x>=k),None);low=next((int(x) for x in me if x>=k and x not in ups),None);g=next((int(x) for x in up if low is not None and x>low),None);out.append((k,(k,b,c,d,g)))
    return out
def outcome(v,dates,al,we,sig):
    """訊號隔日收盤買進，回傳三種出場的 (淨報酬, 天數, 是否走完) 與途中最低。"""
    e=v[sig+1];w=v[sig+2:sig+962]/e;N=len(w)
    if N<20:return None
    r=[]
    for a in (.3,.5):
        x=w[:720];h=np.flatnonzero(x>=1+a);r.append((COST(1+a),int(h[0])+1,True) if len(h) else (COST(x[-1]),len(x),len(x)==720))
    M=tuple(z[None].astype('float32') for z in (w,w,np.r_[1.,w[:-1]],w));q=legs(M,al[None,sig+2:sig+2+N],we[None,sig+2:sig+2+N]);a,b,_,how=settle_curve(M,*q,*EASY_);r.append((float(a[0]),int(b[0]),bool(how[0]!=3 or N==960)));return r,float(w[:720].min()-1)
if __name__=='__main__':
    table();rows=[]
    for nm,s in sources().items():
        v=s.to_numpy(float);d=s.index.to_numpy(str);al=np.r_[~crash(v),True];we=week_end(d);hot=(s/s.rolling(1200,min_periods=1000).mean()-1).to_numpy()*100;peak=s.rolling(250,min_periods=120).max().to_numpy()
        for T,S in events(s):
            for way,sig in zip(WAYS,S):
                r=dict(市場=nm,觸發=d[T],過熱=hot[T],進場=way,訊號=d[sig] if sig is not None else '',離觸發=np.nan if sig is None else (v[sig]/v[T]-1)*100)
                if sig is not None and sig+1<len(v):
                    o=outcome(v,d,al,we,sig)
                    if o:
                        for x,(a,b,c) in zip(EXITS,o[0]):r[x]=a*100;r[x+' 天數']=b;r[x+' 完成']=c
                        r['途中最低']=o[1]*100
                rows.append(r)
    z=pd.DataFrame(rows);z.to_csv(OUT/'second_events.csv',index=False,encoding='utf-8-sig',float_format='%.2f');f=lambda q,x:f"{(q[x]>0).mean()*100:.0f}/{q[x].mean():+.1f}({q[x].notna().sum()})"
    print('事件數',z.groupby('市場',sort=False).觸發.nunique().to_dict())
    for lab,w in (('全部 9 個市場',z),('海外 8 個',z[z.市場!='台股加權'])):print('\n'+lab);print(pd.DataFrame([{**{'進場':k},**{x:f(w[w.進場==k].dropna(subset=[x]),x) for x in EXITS},'途中最低平均':round(w[w.進場==k].途中最低.mean(),1),'比觸發價':round(w[w.進場==k].離觸發.mean(),1)} for k in WAYS]).to_string(index=False))
    a,b=(z[z.進場==k].set_index(['市場','觸發']) for k in WAYS[1:3])
    for x in EXITS:g=pd.DataFrame(dict(a=a[x],b=b[x])).dropna().groupby('市場').agg(lambda v:v.mean());print(x,'丙不比乙差的市場',int((g.b>=g.a-1e-9).sum()),'/',len(g))
    c=z[z.進場==WAYS[4]].set_index(['市場','觸發'])
    for x in EXITS:g=pd.DataFrame(dict(a=a[x],b=c[x])).dropna().groupby('市場').mean();print(x,'戊不比乙差的市場',int((g.b>=g.a-1e-9).sum()),'/',len(g))
    both=pd.DataFrame({k[0]:z[z.進場==k].set_index(['市場','觸發'])['漲30%'] for k in WAYS}).dropna();print('四種訊號都出現過的大跌',len(both),{k:f"{(both[k]>0).mean()*100:.0f}/{both[k].mean():+.1f}" for k in both});w=z[z.進場==WAYS[4]].dropna(subset=['漲30%']);print('戊比觸發晚幾個月（中位數）',round(((pd.to_datetime(w.訊號)-pd.to_datetime(w.觸發)).dt.days/30.4).median(),1),'比乙多漲',round((w.離觸發.mean()-z[z.進場==WAYS[1]].離觸發.mean()),1))
    t=z[z.市場=='台股加權'];print('\n台股每次大跌');print(t.pivot(index='觸發',columns='進場',values='訊號').to_string());print(t.pivot(index='觸發',columns='進場',values='漲30%').round(1).to_string())
    z['熱']=pd.cut(z.過熱,[-999,0,20,45,999],labels=['低於0','0–20','20–45','45以上']).astype(str);print('\n依觸發時的過熱程度');print(z.dropna(subset=['漲30%']).groupby(['熱','進場']).apply(lambda q:pd.Series({x:f(q,x) for x in EXITS}),include_groups=False).reindex(['低於0','0–20','20–45','45以上','nan'],level=0).to_string());h=z[(z.過熱>=20)];print('\n觸發時仍高出五年均價 20% 以上的每一次');print(h[['市場','觸發','過熱','進場','訊號',*EXITS,'途中最低']].round(1).to_string(index=False))
    if len(sys.argv)>1 and sys.argv[1]=='stock':
        # 台股個股：C1 選股，在各種訊號日各做一次。2012 年起依成交額與淨值比，之前只有成交額。只含存活公司
        from goal_basket import chosen,CASES,factors,codes,dates
        s=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;d=s.index.to_numpy(str);P={k:one(k) for k in ('old','new')};out=[]
        for T,S in events(s):
            for way,sig in zip(WAYS,S):
                if sig is None or d[sig]<'2000-06':continue
                day=d[sig];p=P['old' if day<'2010-06' else 'new'];t=int(np.searchsorted(p.dates,day))
                if t>=p.n or p.dates[t]!=day or t+30>=p.n:continue
                if p.tag=='old':a=np.where((p.amount[:,t]>=2e7)&p.can[:,t+1],p.amount[:,t],-1);i=np.argsort(-a,kind='stable')[:20]
                else:c=codes[chosen(factors(int(np.searchsorted(dates,day))),CASES['大型低淨值比'],25)].astype(str);at={v:k for k,v in enumerate(p.codes.astype(str))};i=np.array([at[v] for v in c if v in at and p.can[at[v],t+1]][:20])
                L=min(960,p.n-1-t);M=p.paths(i,np.full(len(i),t),L);H=min(720,L);r={}
                for x,a in (('漲30%',.3),('漲50%',.5)):m=tuple(v[:,:H] for v in M);hit=m[0]>=1+a-1e-6;j=np.where(hit.any(1),hit.argmax(1),H-1);px=np.where(hit.any(1),np.where(j>0,np.maximum(1+a,0),1+a),m[3][np.arange(len(i)),j]);r[x]=COST(px);r[x+'天']=j+1
                q=legs(M,np.repeat(p.allow[None,t+1:t+1+L],len(i),0),np.repeat(week_end(p.dates)[None,t+1:t+1+L],len(i),0));r['B80 建議版'],r['B80 建議版天'],_,_=settle_curve(M,*q,*EASY_);out.append(dict(觸發=d[T],進場=way,訊號=day,檔數=len(i),**{x:f"{(r[x]>0).mean()*100:.0f}/{r[x].mean()*100:+.1f}" for x in EXITS},**{x+'_w':(r[x]>0).mean()*100 for x in EXITS},**{x+'_m':r[x].mean()*100 for x in EXITS},**{x+'_d':r[x+'天'].mean() for x in EXITS}))
        t=pd.DataFrame(out);t.to_csv(OUT/'second_stocks.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print('\n台股個股，每次大跌 20 檔')
        for x in EXITS:print('\n'+x);print(t.pivot(index='觸發',columns='進場',values=x).reindex(columns=WAYS).to_string());g=t[t.觸發<'2026'].groupby('進場')[[x+'_w',x+'_m',x+'_d']].mean().reindex(WAYS).round(1);print(g.T.to_string())
