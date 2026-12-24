"""第二十九階段：1993–2000 年上半年的台股，先前從沒用過。規則見 goal80/protocol.md 的亥之二十九。

用法：python book_nineties.py index     抓證交所 1990 至 2004 年的加權指數，約 15 分鐘，可中斷續抓
      python book_nineties.py build     整理成面板
      python book_nineties.py run | show | exits | account | e1 | c1
"""
import json,sys,time,urllib.request
from pathlib import Path
import numpy as np,pandas as pd
if len(sys.argv)<2:sys.exit(__doc__)
NINE=sys.argv[1:];root=Path(__file__).resolve().parent;cache=root/'cache';BOX=cache/'twse_index'
def index(first='1990-01-01',last='2004-12-01'):
    """每月一個檔案，只送出查詢月份。"""
    BOX.mkdir(parents=True,exist_ok=True);todo=[m.strftime('%Y%m') for m in pd.date_range(first,last,freq='MS')];fail=0
    for m in todo:
        f=BOX/f'{m}.json'
        if f.exists():continue
        try:
            r=urllib.request.Request(f'https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date={m}01&response=json',headers={'User-Agent':'Mozilla/5.0'});x=json.loads(urllib.request.urlopen(r,timeout=40).read())
            if x.get('stat')!='OK' or not x.get('data'):raise RuntimeError(str(x.get('stat'))[:60])
            f.write_text(json.dumps(x,ensure_ascii=False),encoding='utf-8');fail=0
        except Exception as e:
            fail+=1;print(m,type(e).__name__,str(e)[:80],flush=True)
            if fail>=5:print('連續失敗，停止');break
            time.sleep(60)
        time.sleep(4)
    rows=[]
    for f in sorted(BOX.glob('[0-9]*.json')):
        for r in json.loads(f.read_text(encoding='utf-8'))['data']:y,m,d=(int(v) for v in r[0].strip().split('/'));rows.append((f'{y+1911}-{m:02d}-{d:02d}',float(r[4].replace(',','')),float(r[5].replace(',','').replace('+','') or 0)))
    d=pd.DataFrame(rows,columns=['trade_date','close','change']).drop_duplicates('trade_date').sort_values('trade_date');d.to_csv(cache/'index_1990.csv',index=False);print('月份',len(list(BOX.glob('[0-9]*.json'))),'/',len(todo),'交易日',len(d),d.trade_date.iloc[0],d.trade_date.iloc[-1])
def ready(start='1990'):
    """1992–2004 年的面板，加上大盤條件。start 為 20 個月 EMA 開始計算的年份。"""
    w=pd.read_csv(cache/'index_1990.csv').set_index('trade_date').close;s=w[w.index>=start];p=Panel('n90');p.index=w.reindex(p.dates).to_numpy(float);p.allow=~crash(p.index);p.buy=pd.Series(can_buy(s.index.to_numpy(str),s),index=s.index).reindex(p.dates).fillna(True).to_numpy(bool);p.lo,p.hi,p.name='1993','2000-06','台股 1990 年代';return p
E90=['1993–95','1996–97','1998–2000/5'];era90=lambda d:np.select([d<'1996',d<'1998'],E90[:2],E90[2]);pair=lambda r:f'{(np.asarray(r)>0).mean()*100:.1f}/{np.asarray(r).mean()*100:+.1f}'
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8');what=NINE[0]
    if what=='index':index();sys.exit()
    sys.argv=['book_unify.py','_']
    from book_unify import *
    from book_us import crash
    table();t0=time.time();g=SPEED['中']
    if what=='build':
        # 1994-09-05 至 09-12 個股缺 7 個交易日：行事曆拿掉這幾天，並接回缺口前後的實際變動，跌逾 15% 視為除權不計
        # 1992-06-01 與 1993-12-20 至 12-31 的漲跌欄整批是 0：改用收盤和前一日收盤計算，變動超過 7.5% 視為除權不計
        import book_history as H
        raw_read=H.read;A,B='1994-09-03','1994-09-13';LOST={'1992-06-01'}|{f'1993-12-{d}' for d in range(20,32)}
        def fixed(f):
            x=raw_read(f)
            if x is None or x.index[0]>B:return x
            p=None;q={}
            for v in sorted(json.loads(f.read_text(encoding='utf-8')),key=lambda v:v['date']):
                if min(v['close'],v['open'],v['max'],v['min'],v['Trading_Volume'])<=0:continue
                d=v['date']
                if d==B and p and p['date']==A:k=(v['close']-v['spread'])/p['close'];q[d]=k if k>.85 else 1.
                if d in LOST and p and v['spread']==0:k=v['close']/p['close'];q[d]=k if abs(k-1)<=.075 else 1.
                if d>B:break
                p=v
            for d,k in q.items():x.loc[x.index>=d,['o','h','l','c']]*=k
            return x
        H.read=fixed;F=sorted(H.LISTED.glob('[1-9]*.json'));seen=set(H.calendar('1992','2005',k=80));d=pd.read_csv(cache/'index_1990.csv').trade_date;d=d[(d>='1992')&(d<'2005')];print('個股缺少的交易日',sorted(set(d)-seen),'指數缺少的交易日',sorted(seen-set(d)));H.panel(F,d[d.isin(seen)].to_numpy(str),'n90')
    if what=='run':
        p=ready();out=[];rng=np.random.default_rng(11);C=calm_at(p,month_ends(p),50);frame_=lambda q,i,t,r,d,h,**k:pd.DataFrame(dict(池=q,r=r,days=d,how=h,date=p.dates[t],code=p.codes[i].astype(str),**k))
        for nm,free in (('S1',False),('S1，不看大盤',True)):i,t=trades(p,960,free=free);r,d,_,_,h=full(p,i,t,g,.40);out.append(frame_(nm,i,t,r,d,h))
        I=[];Q=[]
        for x in [x for x in month_ends(p) if x>=249 and x+961<p.n and p.buy[x] and p.lo<=p.dates[x]<p.hi]:
            ok=np.flatnonzero(p.ok[:,x]&p.can[:,x+1])
            if len(ok)>=20:c=rng.choice(ok,min(30,len(ok)),replace=False);I.append(c);Q+=[x]*len(c)
        a=np.concatenate(I);b=np.array(Q);w=p.entry(a,b,960);a,b=a[w],b[w];r,d,_,_,h=full(p,a,b,g,.40);out.append(frame_('隨機',a,b,r,d,h));T=sorted(set(Q));rows=[];we=week_end(p.dates)
        for x in T:e=p.index[x];s=slice(x+1,x+961);v=p.index[s]/e;M=tuple(z[None].astype('float32') for z in (v,v,np.r_[1.,v[:-1]],v));r,d,_,_,h=play(M,p.allow[None,s],we[None,s],None,(g,g),0,None,S=.40);rows.append(dict(池='加權指數',r=r[0],days=d[0],how=h[0],date=p.dates[x],code=''))
        out.append(pd.DataFrame(rows));i5=np.concatenate([C[x] for x in T]);t5=np.repeat(T,[len(C[x]) for x in T]);n5=np.concatenate([np.arange(len(C[x])) for x in T]);q=p.entry(i5,t5,960);r,d,_,_,h=full(p,i5[q],t5[q],g,.40);out.append(frame_('名次',i5[q],t5[q],r,d,h,名次=n5[q]))
        q=ready('1991');i,t=trades(q,960);r,d,_,_,h=full(q,i,t,g,.40);out.append(frame_('S1，EMA 由 1991 年起算',i,t,r,d,h));z=pd.concat(out,ignore_index=True);z['e']=era90(z.date.to_numpy(str));z.to_pickle(cache/'book_nineties.pkl')
        s=pd.Series(p.buy[month_ends(p)],index=[p.dates[x][:7] for x in month_ends(p)]);s=s[(s.index>='1993')&(s.index<'2000-06')];print('月底',len(s),'可買',int(s.sum()),'不能買的月份',' '.join(s.index[~s]));print('合格檔數',{p.dates[x][:7]:int(p.ok[:,x].sum()) for x in T[::6]});print(z.groupby('池',sort=False).size().to_dict(),round(time.time()-t0),'秒')
    if what=='show':
        z=pd.read_pickle(cache/'book_nineties.pkl');o=[]
        for q,x in z[z.池!='名次'].groupby('池',sort=False):l=x.r[x.r<=0];o.append(dict(池=q,筆數=len(x),月份=x.date.nunique(),勝率=(x.r>0).mean()*100,每筆=x.r.mean()*100,**{e:pair(x[x.e==e].r) if (x.e==e).any() else '—' for e in E90},賺9以上=(x.r>=.09).mean()*100,虧損平均=l.mean()*100,最差=x.r.min()*100,天數=x.days.mean(),停損=(x.how==2).mean()*100))
        t=pd.DataFrame(o);t.to_csv(OUT/'nineties.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(1).to_string(index=False));v=t.set_index('池');a=v.loc['S1'];print('(甲)',a.勝率>=80 and a.每筆>=10,'(乙) 勝率高於隨機',a.勝率>v.勝率['隨機'],'(丙) 大盤條件有幫助',a.勝率>v.勝率['S1，不看大盤']);x=z[z.池=='名次'];print('名次',{str(k):pair(y.r) for k,y in x.groupby(pd.cut(x.名次,[-1,4,9,19,29,49],labels=['1–5','6–10','11–20','21–30','31–50']))})
        import csv
        nm={r['stock_id']:r['name'] for r in csv.DictReader(open(cache/'long_members.csv',encoding='utf-8-sig'))};D=np.load(cache/'book_n90.npz')['dates'];x=z[z.池=='S1'];k=np.searchsorted(D,x.date.to_numpy(str));pd.DataFrame(dict(stock_id=x.code,name=x.code.map(nm),signal=x.date,buy=D[k+1],sell=D[k+x.days.to_numpy(int)],sessions=x.days,net_pct=(x.r*100).round(2),reason=x.how.map({1:'停利',2:'停損',3:'期滿'}))).to_csv(OUT/'nineties_trades.csv',index=False,encoding='utf-8-sig')
        for q in ('S1','隨機','S1，不看大盤'):x=z[z.池==q];print(q,'逐年',' '.join(f'{k}:{pair(y.r)}({y.date.nunique()}月)' for k,y in x.groupby(x.date.str[:4])))
        x=z[z.池=='S1'];print('每月',' '.join(f'{k[2:7]}:{(y.r>0).mean()*100:.0f}' for k,y in x.groupby('date')))
    if what=='exits':
        p=ready();i,t=trades(p,960);M=p.paths(i,t,960);W=windows(p,t,960);rows=[]
        for k,q in SPEED.items():
            for s,S in STOPS.items():r=play(M,*W,None,(q,q),0,None,S=S)[0];rows.append(dict(時程=k,停損=s,勝率=(r>0).mean()*100,每筆=r.mean()*100,虧損平均=r[r<=0].mean()*100,最差=r.min()*100,**{e:pair(r[era90(p.dates[t])==e]) for e in E90}))
        x=pd.DataFrame(rows);x.to_csv(OUT/'nineties_exits.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(x.round(1).to_string(index=False))
    if what=='account':
        from book_mix import together,quality
        p=ready();C=calm_at(p,month_ends(p),60);use={t:(v if p.buy[t] else []) for t,v in C.items() if '1993'<=p.dates[t]};rows=[]
        for lab,end in (('至 2000 年底',int(np.flatnonzero(p.dates<'2001')[-1])),('至 2004 年底',p.n-1)):
            for t in sorted(use)[:12:3]:
                nav,T,O,u,_=together(p,use,t,end);y=(pd.Timestamp(p.dates[end])-pd.Timestamp(p.dates[t])).days/365.25;r,q=quality(nav,y);v=p.index[t:end+1]/p.index[t];a,b=quality(v,y);rows.append(dict(期間=lab,起始=p.dates[t][:7],年化=r,最大回撤=q,指數年化=a,指數回撤=b,平均投入=u.mean()*100,已結束=len(T),勝率=(T.r>0).mean()*100,每筆=T.r.mean()*100))
        x=pd.DataFrame(rows);x.to_csv(OUT/'nineties_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(x.round(1).to_string(index=False));print(x.groupby('期間',sort=False).mean(numeric_only=True).round(1).to_string())
    if what=='e1':
        # 1990 至 2004 年用官方指數（含週六），之後接既有指數。1990 年 1、2 月是歷史新高，因此一年高點可由 1990 年 1 月算起
        from goal_steps import play as one_step,CURVES,LIMIT
        s=pd.read_csv(cache/'index_1990.csv').set_index('trade_date').close;w=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;s=pd.concat([s,w[w.index>s.index[-1]]]);v=s.to_numpy(float);d=s.index.to_numpy(str);dd=(1-s/s.rolling(250,min_periods=1).max()).to_numpy();ma=s.rolling(60).mean().to_numpy();no=np.zeros(len(v)+1,bool);on=ok=False
        for k in range(len(v)):
            if not on and dd[k]>=.25:on,ok=True,False
            elif on and dd[k]<=.05:on=False
            if on and not ok and v[k]>ma[k]:ok=True
            no[k+1]=on and not ok
        m=pd.Series(d).str[:7];ends=[int(t) for t in m.index[m.ne(m.shift(-1))]];o=[]
        for t in ends:
            if t+LIMIT>=len(v):break
            q=v[t+1:t+LIMIT+1][None]/v[t];r,n,u,_=one_step(q,q,np.c_[1.,q[:,:-1]],q,CURVES['乙'],np.where(no[t+1:t+LIMIT+1],0.,.15));o.append(dict(date=d[t],r=r[0],d=n[0],u=u[0],low=q[0,:n[0]].min()-1))
        o=pd.DataFrame(o);o.to_csv(OUT/'nineties_e1.csv',index=False,encoding='utf-8-sig',float_format='%.4f');P=[('1990-01 至 1990-10','1990','1990-11'),('1990-11 至 1997-06','1990-11','1997-07'),('1997-07 至 2000-05','1997-07','2000-06'),('2000-06 至 2000-12','2000-06','2001'),('2001–2010','2001','2011'),('2011–2016','2011','2017'),('2017–2022','2017','2099'),('沒看過的 1990-01 至 1997-06','1990','1997-07'),('全部','1990','2099')];rows=[]
        for nm,lo,hi in P:x=o[(o.date>=lo)&(o.date<hi)];rows.append(dict(進場=nm,次數=len(x),勝率=(x.r>0).mean()*100,每筆=x.r.mean()*100,最差=x.r.min()*100,天數=x.d.mean(),途中跌逾30=(x.low<=-.3).mean()*100,途中最深=x.low.min()*100))
        t=pd.DataFrame(rows);t.to_csv(OUT/'nineties_e1_eras.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(1).to_string(index=False));print('虧損的月份',' '.join(f'{a[:7]}:{b*100:.0f}' for a,b in zip(o.date[o.r<=0],o.r[o.r<=0])))
        def chain(first,last,share=.5):
            """一次一筆，一半資金買進、跌 15% 補另一半，賣出後下一個月底再買。"""
            z=int(np.flatnonzero(d<last)[-1]);t=next(k for k in ends if d[k]>=first);start=t;nav=np.ones(z+1);cash=1.;T=[]
            while t is not None and t<z:
                L=min(LIMIT,z-t);q=v[t+1:t+L+1]/v[t];x=np.where(no[t+1:t+L+1],0.,.15);op=np.r_[1.,q[:-1]];r,n,u,won=one_step(q[None],q[None],op[None],q[None],CURVES['乙'],x);n,u,r=int(n[0]),int(u[0]),float(r[0]);a=cash*share;hit=np.flatnonzero(q<=np.where(x>0,1-x,-np.inf)*(1+1e-7));k=int(hit[0]) if u==2 else L+9;avg=2/(1+1/min(op[k],.85)) if u==2 else 1.
                for j in range(n):nav[t+1+j]=cash+(a*COST(q[j]) if j<k else 2*a*COST(q[j]/avg))
                cash+=a*u*r;nav[t+n]=cash;T.append((d[t],d[t+n],n,u,r,bool(won[0])))
                if not won[0] and L<LIMIT:break
                nx=next((e for e in ends if e>=t+n),None)
                if nx is None or nx>=z:nav[t+n:]=cash;break
                nav[t+n:nx+1]=cash;t=nx
            y=(pd.Timestamp(d[z])-pd.Timestamp(d[start])).days/365.25;n=nav[start:];h=v[start:z+1]/v[start];q=lambda x:(round((x[-1]**(1/y)-1)*100,1),round((x/np.maximum.accumulate(x)-1).min()*100,1));return q(n),q(h),pd.DataFrame(T,columns=['訊號','賣出','日數','份','報酬','達標'])
        for a,b in (('1990-01','2001'),('1990-11','2001'),('1993-01','2001'),('1990-01','2027'),('2001-01','2027')):x,y,T=chain(a,b);print(f'一次一筆 {a} 至 {b} 前：E1 年化 {x[0]}、回撤 {x[1]}｜一直持有 {y[0]}、{y[1]}｜',len(T),'筆，獲利',int((T.報酬>0).sum()),'最差',round(T.報酬.min()*100,1))
    if what=='c1':
        from book_second import events
        p=ready();w=pd.read_csv(cache/'index_1990.csv').set_index('trade_date').close;d=w.index.to_numpy(str);rows=[];G=np.full(720,.30)
        for k,sig in events(w):
            print('觸發',d[k],round(w.iloc[k]),'｜第一次站上 60 日線',d[sig[1]] if sig[1] is not None else None,'｜站回月均線',d[sig[4]] if sig[4] is not None else None)
            for nm,x in (('乙',sig[1]),('戊',sig[4])):
                if x is None or not '1992-12'<=d[x]<'2000-12':continue
                t=int(np.searchsorted(p.dates,d[x]))
                if t+721>=p.n:continue
                ok=np.flatnonzero(p.ok[:,t]&p.can[:,t+1])
                for lab,i in (('成交額',ok[np.argsort(-p.amount[ok,t])[:20]]),('S1 名單',calm_at(p,[t],20)[t]),('全部合格',ok)):q=np.full(len(i),t);r=play(p.paths(i,q,720),np.repeat(p.allow[None,t+1:t+721],len(i),0),np.repeat(week_end(p.dates)[None,t+1:t+721],len(i),0),None,(G,G),0,None,S=9.)[0];rows.append(dict(觸發=d[k],時機=nm,進場=d[x],選股=lab,檔數=len(i),勝率=(r>0).mean()*100,每筆=r.mean()*100,最差=r.min()*100))
        x=pd.DataFrame(rows);x.to_csv(OUT/'nineties_c1.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(x.round(1).to_string(index=False))
    print(round(time.time()-t0),'秒')
