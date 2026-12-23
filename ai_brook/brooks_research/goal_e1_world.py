"""The unchanged E1 rule on long foreign index histories. Closing prices without dividends.

Usage: python goal_e1_world.py [heat|near]
"""
import json,sys,time,urllib.parse,urllib.request
from goal_steps import *
from goal_data import cache,OUT
MARKETS={'^GSPC':'標普 500','^DJI':'道瓊','^IXIC':'那斯達克','^N225':'日經 225','^HSI':'恆生','^KS11':'韓國綜合','^GDAXI':'德國 DAX','^FTSE':'英國富時 100'}
def closes(k):
    p=cache/f'world_{k[1:]}.json'
    if not p.exists():
        import truststore;truststore.inject_into_ssl();u=f'https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(k)}?period1=-1500000000&period2=1798000000&interval=1d';p.write_bytes(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=40).read());time.sleep(2)
    j=json.loads(p.read_text())['chart']['result'][0];d=(pd.Timestamp('1970-01-01')+pd.to_timedelta(np.array(j['timestamp'],float)+j['meta'].get('gmtoffset',0),unit='s')).strftime('%Y-%m-%d');s=pd.Series(j['indicators']['quote'][0]['close'],index=d,dtype=float).dropna();return s[s>0][lambda v:~v.index.duplicated()]
def blocked(v,level=.25,ma=60,reset=.05):
    """Sessions inside an unconfirmed crash, judged on this index at the previous close."""
    s=pd.Series(v);dd=(1-s/s.rolling(250,min_periods=120).max()).to_numpy();m=s.rolling(ma).mean().to_numpy();on=ok=False;out=np.zeros(len(v)+1,bool)
    for k in range(len(v)):
        if not on and dd[k]>=level:on,ok=True,False
        elif on and dd[k]<=reset:on=False
        if on and not ok and v[k]>m[k]:ok=True
        out[k+1]=on and not ok
    return out[:-1]
def entries(s,nm):
    """One E1 trade per month end with a full holding window, plus how hot the index was."""
    v=s.to_numpy();d=s.index.to_numpy(str);no=blocked(v);dd=(1-s/s.rolling(250,min_periods=120).max()).to_numpy();hot=(s/s.rolling(1200).mean()-1).to_numpy();m=pd.Series(d).str[:7];o=[];on=False;crash=np.zeros(len(v),bool)
    for k in range(len(v)):on=True if dd[k]>=.25 else False if dd[k]<=.05 else on;crash[k]=on
    for t in [int(t) for t in m.index[m.ne(m.shift(-1))] if t>=250 and t+LIMIT<len(v)]:
        w=v[t+1:t+LIMIT+1][None]/v[t];x=np.where(no[t+1:t+LIMIT+1],0.,.15);r,q,u,_=play(w,w,np.c_[1.,w[:,:-1]],w,CURVES['乙'],x);o.append(dict(市場=nm,date=d[t],r=r[0],d=q[0],u=u[0],low=w[0,:q[0]].min(),hot=hot[t]*100,crash=crash[t],wait=bool(no[t+1])))
    return pd.DataFrame(o)
if __name__=='__main__':
    wide();rows=[];keep=[]
    if 'near' in sys.argv:
        # Neighbouring settings on the same month ends. Only months with 1,200 sessions left are used, so limits compare fairly.
        tw=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;g=CURVES['乙'];V={'E1':(g,.15,960)};V.update({f'加碼 {x*100:.0f}%' if x else '不加碼':(g,x,960) for x in (0,.10,.20,.25)});V.update({f'最長 {n} 日':(g,.15,n) for n in (720,1200)});V.update({'停利全部 +5 點':(g+.05,.15,960),'停利全部 −5 點':(g-.05,.15,960)});V.update({f'固定 {x}%':(np.full(1200,x/100),.15,960) for x in (10,15,20,30)});out={k:[] for k in V}
        for nm,s in [(b,closes(a)) for a,b in MARKETS.items()]+[('台股',tw)]:
            v=s.to_numpy();d=s.index.to_numpy(str);no=blocked(v);m=pd.Series(d).str[:7]
            for t in [int(t) for t in m.index[m.ne(m.shift(-1))] if t>=250 and t+1200<len(v)]:
                w=v[t+1:t+1201][None]/v[t];o=np.c_[1.,w[:,:-1]]
                for k,(c,x,n) in V.items():r_,q,u,_=play(w[:,:n],w[:,:n],o[:,:n],w[:,:n],c,np.where(no[t+1:t+n+1],0.,x) if x else 0.);out[k].append((nm,d[t],r_[0],q[0],u[0]))
        rows=[]
        for k,a in out.items():q=pd.DataFrame(a,columns=['市場','date','r','d','u']);p,z=q[q.date<'2000'],q[q.date>='2000'];rows.append(dict(設定=k,次數=len(q),勝率=(q.r>0).mean()*100,均值=q.r.mean()*100,虧損平均=q.r[q.r<=0].mean()*100,最差=q.r.min()*100,天數=q.d.mean(),資金加權=(q.r*q.u).sum()/q.u.sum()*100,**{'2000前勝率':(p.r>0).mean()*100,'2000後勝率':(z.r>0).mean()*100,'最低市場勝率':q.groupby('市場').r.agg(lambda v:(v>0).mean()*100).min()}))
        t=pd.DataFrame(rows);print(t.round(1).to_string(index=False));t.to_csv(OUT/'e1_neighbours.csv',index=False,encoding='utf-8-sig',float_format='%.4f');sys.exit()
    if 'heat' in sys.argv:
        tw=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;q=pd.concat([entries(closes(k),nm) for k,nm in MARKETS.items()]+[entries(tw,'台股')],ignore_index=True);q=q[np.isfinite(q.hot)];C=[-999,0,15,30,45,60,9999];L=['<0','0–15','15–30','30–45','45–60','≥60'];q['組']=pd.cut(q.hot,C,right=False,labels=L);f=lambda v:pd.Series(dict(次數=len(v),市場數=v.市場.nunique(),勝率=(v.r>0).mean()*100,均值=v.r.mean()*100,最差=v.r.min()*100,天數=v.d.mean(),曾跌逾30=(v.low<=.7).mean()*100));q['段']=np.where(q.date<'2000','1928–1999','2000 起')
        t=q.groupby(['段','組'],observed=True).apply(f,include_groups=False);print('依過熱程度');print(t.round(1).to_string());t.to_csv(OUT/'e1_heat.csv',encoding='utf-8-sig',float_format='%.4f')
        for c in (30,45,60):
            for p,v in q.groupby('段'):a,b=v[v.hot>=c],v[v.hot<c];print(p,f'門檻 {c}%：過熱 {len(a)} 次 {a.市場.nunique()} 個市場 {(a.r>0).mean()*100:.1f}% {a.r.mean()*100:+.1f}%｜其他 {len(b)} 次 {(b.r>0).mean()*100:.1f}% {b.r.mean()*100:+.1f}%｜勝率差 {((a.r>0).mean()-(b.r>0).mean())*100:+.1f}')
        g=q[q.crash].groupby('組',observed=True).apply(f,include_groups=False);print('大跌觸發後的月份');print(g.round(1).to_string());g.to_csv(OUT/'e1_heat_crash.csv',encoding='utf-8-sig',float_format='%.4f');g=q[q.wait].groupby('組',observed=True).apply(f,include_groups=False);print('大跌尚未站上 60 日線的月份');print(g.round(1).to_string());h=q[q.hot>=45].copy();h['年']=h.date.str[:4];print('過熱 45% 以上的月份');print(h.groupby(['市場','年']).agg(月數=('r','size'),勝率=('r',lambda v:(v>0).mean()*100),均值=('r',lambda v:v.mean()*100)).round(0).to_string());z=q.pivot_table(index='市場',columns='組',values='r',aggfunc=lambda v:(v>0).mean()*100,observed=True,sort=False);print(z.round(0).to_string());sys.exit()
    for k,nm in MARKETS.items():
        s=closes(k);v=s.to_numpy();d=s.index.to_numpy(str);no=blocked(v);m=pd.Series(d).str[:7];ends=[int(t) for t in m.index[m.ne(m.shift(-1))] if t>=250 and t+LIMIT<len(v)];o=[]
        for t in ends:
            w=v[t+1:t+LIMIT+1][None]/v[t];x=np.where(no[t+1:t+LIMIT+1],0.,.15);r,q,u,_=play(w,w,np.c_[1.,w[:,:-1]],w,CURVES['乙'],x);o.append(dict(date=d[t],r=r[0],d=q[0],u=u[0],low=w[0,:q[0]].min()))
        o=pd.DataFrame(o);o['市場']=nm;keep.append(o);bad=o[o.r<=0];rows.append(dict(市場=nm,起=o.date.iloc[0][:7],迄=o.date.iloc[-1][:7],次數=len(o),勝率=(o.r>0).mean()*100,均值=o.r.mean()*100,虧損平均=bad.r.mean()*100,最差=o.r.min()*100,最差月底=o.date[o.r.idxmin()][:7],天數=o.d.mean(),曾跌逾30=(o.low<=.7).mean()*100))
    q=pd.concat(keep);t=pd.DataFrame(rows);print(t.round(1).to_string(index=False));t.to_csv(OUT/'e1_world.csv',index=False,encoding='utf-8-sig',float_format='%.4f');q['decade']=q.date.str[:3]+'0s';print(q.pivot_table(index='市場',columns='decade',values='r',aggfunc=lambda v:(v>0).mean()*100,sort=False).round(0).to_string());b=q[q.r<=0];print('賠錢的進場年份');print(b.groupby(['市場',b.date.str[:4]],sort=False).r.agg(['size',lambda v:v.mean()*100]).round(0).unstack(0).stack(future_stack=True).dropna().reset_index().groupby('市場',sort=False).apply(lambda v:'、'.join(f"{a}({int(n)}月,{m:.0f}%)" for a,n,m in zip(v.iloc[:,0],v['size'],v.iloc[:,-1])),include_groups=False).to_string())
    print('全部合計',len(q),round((q.r>0).mean()*100,1),round(q.r.mean()*100,1),'1950 年後',round((q[q.date>='1950'].r>0).mean()*100,1),round(q[q.date>='1950'].r.mean()*100,1))
