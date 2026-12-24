"""第九階段：停損怎麼執行。盤中、日收盤、連兩日、週收盤，以及大跌未確認時暫停。

用法：python book_stop.py test | run tw | run us | show
"""
import sys,time
from book_account import *
from book_scaleout import groups
MODES={'基準 盤中':'touch','甲 日收盤':'close','乙 連兩日收盤':'two','丙 週收盤':'week','丁 大跌未確認時暫停':'calm','戊 週收盤＋暫停':'weekcalm'}
def week_end(dates):
    """是否為該週最後一個交易日。"""
    d=pd.to_datetime(dates).isocalendar();k=(d.year*100+d.week).to_numpy();return np.r_[k[1:]!=k[:-1],True]
def plan_stop(M,allow,last,R,K,S,g,mode):
    """allow 為 (筆, 日) 大盤可加碼，last 為 (筆, 日) 是否為週最後交易日。收盤類的停損在隔一交易日開盤賣出。"""
    h,l,o,c=M;N,L=c.shape;g=g[:L].astype('float32');r=np.arange(N);far=L+9;day=np.arange(L)[None];first=lambda m:np.where(m.any(1),m.argmax(1),far);live=np.isfinite(l);low=l<=(1-S)*(1+EPS);under=live&(c<=(1-S)*(1+EPS));ka=first((l<=(1-R)*(1+EPS))&allow)
    if mode in ('touch','calm'):
        ks=first(low&allow if mode=='calm' else low);same=(ka==ks)&(ka<far);ka=np.where((ka>ks)|(same&(o[r,np.minimum(ka,L-1)]<=1-S)),far,ka);kx=ks
    else:
        q=under
        if mode=='two':prev=np.c_[np.zeros(N,bool),under[:,:-1]];q=under&prev
        if mode in ('week','weekcalm'):q=under&last
        if mode=='weekcalm':q=q&allow
        kc=first(q);nx=np.where(kc<far,kc+1,far);tradable=np.where(live,day,far)   # 停牌就等到下一個有交易的日子
        after=np.where(day>=nx[:,None],tradable,far).min(axis=1);kx=np.where(kc<far,np.where(after<far,after,L-1),far);ka=np.where(ka>=kx,far,ka)
    m=np.minimum(ka,L-1);p2=np.where(ka<far,np.minimum(o[r,m],1-R),1.);avg=np.where(ka<far,(1+K)/(1+K/p2),1.);goal=np.where(day>ka[:,None],avg[:,None],1.)*(1+g[None]);kt=first((h>=goal*(1-EPS))&(day!=ka[:,None]));won=(kt<kx)&(kt<far);lost=~won&(kx<far);j=np.where(won,kt,np.where(lost,kx,L-1));jump=j==ka+1;px=c[r,j].copy();a=goal[r,j];px=np.where(won,np.where(jump,np.maximum(a,o[r,j]),a),px);px=np.where(lost,np.minimum(o[r,j],1-S) if mode in ('touch','calm') else np.where(np.isfinite(o[r,j])&(kx<far),o[r,j],px),px);units=np.where(ka<=j,1+K,1);base=np.where(ka<=j,avg,1.);return COST(px/base),j+1,units
def run(what):
    rows=[]
    for p,i,t,e in groups(what):
        va=np.lib.stride_tricks.sliding_window_view(np.r_[p.allow,np.ones(480,bool)],480);vw=np.lib.stride_tricks.sliding_window_view(np.r_[week_end(p.dates),np.zeros(480,bool)],480);g=p.entry(i,t,480);I,T,E=i[g],t[g],e[g];acc={}
        for k in range(0,len(I),3000):
            w=slice(k,k+3000);M=p.paths(I[w],T[w],480)
            for nm,q in MODES.items():acc.setdefault(nm,[]).append(plan_stop(M,va[T[w]+1],vw[T[w]+1],.15,2,.30,GOALS['20%'],q))
        for nm,v in acc.items():z=pd.DataFrame(dict(zip(('r','days','units'),(np.concatenate(x) for x in zip(*v)))));z['e']=E;z['做法']=nm;z['y']=pd.Series(p.dates[T]).str[:4].to_numpy();rows.append(z)
    pd.concat(rows,ignore_index=True).to_pickle(cache/f'book_stop_{what}.pkl');print(what,round(time.time()-t0),'秒')
if __name__=='__main__':
    table();t0=time.time()
    if sys.argv[1]=='run':run(sys.argv[2])
    if sys.argv[1]=='test':
        def slow(h,l,o,c,al,we,mode,R=.15,K=2,S=.3,T=.2):
            e=1e-7;avg=1.;add=None;run=0;due=False
            for j in range(len(c)):
                live=np.isfinite(l[j])
                if live and due:return COST(o[j]/avg),j+1
                active=al[j] if mode=='calm' else True
                if mode in ('touch','calm') and live and active and o[j]<=(1-S)*(1+e):return COST(o[j]/avg),j+1
                if live and add is None and al[j] and l[j]<=(1-R)*(1+e):q=min(o[j],1-R);avg=(1+K)/(1+K/q);add=j
                if mode in ('touch','calm') and live and active and l[j]<=(1-S)*(1+e):return COST((1-S)/avg),j+1
                if live and add!=j and h[j]>=avg*(1+T)*(1-e):x=avg*(1+T);return COST((max(x,o[j]) if add is not None and add==j-1 else x)/avg),j+1
                bad=live and c[j]<=(1-S)*(1+e);run=run+1 if bad else 0
                if mode=='close':due|=bad
                if mode=='two':due|=run>=2
                if mode=='week':due|=bad and we[j]
                if mode=='weekcalm':due|=bad and we[j] and al[j]
            return COST(c[-1]/avg),len(c)
        p,i,t,e=groups('tw')[0];g=np.flatnonzero(p.entry(i,t,480));g=np.random.default_rng(2).choice(g,500,replace=False);M=p.paths(i[g],t[g],480);al=np.lib.stride_tricks.sliding_window_view(np.r_[p.allow,np.ones(480,bool)],480)[t[g]+1];we=np.lib.stride_tricks.sliding_window_view(np.r_[week_end(p.dates),np.zeros(480,bool)],480)[t[g]+1]
        for nm,q in MODES.items():
            r,d,u=plan_stop(M,al,we,.15,2,.30,GOALS['20%'],q);x=[slow(*(v[j].astype(float) for v in M),al[j],we[j],q) for j in range(len(g))];bad=[j for j,(a,b) in enumerate(x) if abs(a-r[j])>2e-4 or b!=d[j]];print(nm,'比對',len(g),'不同',len(bad),[(round(x[j][0],3),round(float(r[j]),3),x[j][1],int(d[j])) for j in bad[:3]])
        r0=plan(M,al,.15,2,.30,GOALS['20%'][:480])[0];print('基準與 plan 相同',bool(np.allclose(r0,plan_stop(M,al,we,.15,2,.30,GOALS['20%'],'touch')[0],atol=1e-6)))
    if sys.argv[1]=='show':
        z=pd.concat([pd.read_pickle(cache/f'book_stop_{k}.pkl') for k in ('tw','us')],ignore_index=True);E=['2001–10','2011–15','2016–19','2020 起','2023–24','美 85–94','美 95–02','美 03–09','美 10–16','美 17–24'];g=z.groupby(['做法','e']).r;w=(g.agg(lambda v:(v>0).mean())*100).unstack()[E];m=(g.mean()*100).unstack()[E];t=pd.DataFrame({e:[f'{a:.1f}/{b:+.1f}' for a,b in zip(w[e],m[e])] for e in E},index=w.index).reindex(MODES);print(t.to_string());o=[]
        for nm in MODES:
            for who,x in (('台股',z[(z.做法==nm)&~z.e.str.startswith('美')]),('美股',z[(z.做法==nm)&z.e.str.startswith('美')])):o.append(dict(做法=nm,市場=who,**brief(x)))
        o=pd.DataFrame(o);print(o.round(1).to_string(index=False));o.to_csv(OUT/'book_stop.csv',index=False,encoding='utf-8-sig',float_format='%.2f');b=MODES and list(MODES)[0];val=[e for e in E if e not in ('2011–15','2016–19')]
        for nm in list(MODES)[1:]:print(nm,'挑選期合格',bool((w.loc[nm,['2011–15','2016–19']]>=w.loc[b,['2011–15','2016–19']]).all() and (m.loc[nm,['2011–15','2016–19']]>=m.loc[b,['2011–15','2016–19']]).all()),'｜驗證八段較高',int((w.loc[nm,val]>w.loc[b,val]).sum()),'｜合計勝率差',round(((z[z.做法==nm].r>0).mean()-(z[z.做法==b].r>0).mean())*100,1),'均值差',round((z[z.做法==nm].r.mean()-z[z.做法==b].r.mean())*100,1))
        y=z[z.y.isin(['1987','1998','2000','2001','2007','2008','2011','2019'])];print((y.assign(k=np.where(y.e.str.startswith('美'),'美 ','台 ')+y.y).groupby(['k','做法']).r.agg(lambda v:(v>0).mean()*100).unstack()[list(MODES)]).round(0).to_string())
    if sys.argv[1]=='tail':
        # 大賠的筆數與發生時間，並用帳戶比較
        z=pd.concat([pd.read_pickle(cache/f'book_stop_{k}.pkl').assign(市場=n) for k,n in (('tw','台股'),('us','美股'))]);o=[]
        for (n,m),x in z.groupby(['市場','做法']):
            if m in ('基準 盤中','丙 週收盤','戊 週收盤＋暫停'):o.append(dict(市場=n,做法=m,**{f'賠逾{k}%':int((x.r<-k/100).sum()) for k in (30,35,40,45,50,60)},大賠年份=x[x.r<-.45].groupby('y').size().to_dict()))
        print(pd.DataFrame(o).to_string(index=False))
    if sys.argv[1]=='account':
        rows=[]
        for tg,lo,hi in (('new','2010-12','2099'),('old','2000-12','2011')):
            p=Panel(tg);rank=ranking(p,lo,hi);ends=sorted(rank)[:12:3]
            for nm,wk in (('B80 盤中停損',False),('B80 週收盤','week'),('B80 週收盤＋暫停','weekcalm')):
                for t in ends:
                    nav,T,O,used=simulate(p,rank,t,p.n-1,.15,2,.30,GOALS['20%'],480,weekly=wk)
                    if t==ends[0]:
                        A=np.lib.stride_tricks.sliding_window_view(np.r_[crash_levels(p)>0,np.ones(480,bool)],480);W=np.lib.stride_tricks.sliding_window_view(np.r_[week_end(p.dates),np.zeros(480,bool)],480);q=T[(T.t+481<p.n)&~T.skip];i,k=q.i.to_numpy(int),q.t.to_numpy(int);x=plan_stop(p.paths(i,k,480),A[k+1],W[k+1],.15,2,.30,GOALS['20%'],wk or 'touch');print(tg,nm,'帳戶與逐筆函式比對',len(q),'不同',int(((np.abs(x[0]-q.r.to_numpy())>1e-4)|(x[1]!=q.days.to_numpy())).sum()))
                    rows.append(dict(期間=tg,做法=nm,起始=p.dates[t][:7],**line(nav,T,O,used,p.dates)))
        t=pd.DataFrame(rows);t.to_csv(OUT/'book_stop_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.drop(columns=['未平倉','平均投入']).round(1).to_string(index=False))
    if sys.argv[1]=='final':
        # 採用版（週收盤停損）的逐年、逐期與 2000 年下半年
        z=pd.concat([pd.read_pickle(cache/f'book_stop_{k}.pkl').assign(市場=n) for k,n in (('tw','台股'),('us','美股'))]);z=z[z.做法=='丙 週收盤'];rows=[dict(市場=m,時期=e,**brief(x)) for (m,e),x in z.groupby(['市場','e'])]+[dict(市場=m,時期='合計',**brief(x)) for m,x in z.groupby('市場')];print(pd.DataFrame(rows).round(1).to_string(index=False));y=pd.concat([pd.DataFrame([dict(市場=m,年=k,**brief(x)) for k,x in v.groupby('y')]) for m,v in z.groupby('市場')]);y.to_csv(OUT/'b80_by_year.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
        for m,v in y.groupby('市場'):print(m,'逐年勝率',' '.join(f'{a[2:]}:{b:.0f}' for a,b in zip(v.年,v.勝率)))
        x=z[z.市場=='台股'];print('台股淨賺 9% 至 50% 的比例：全部',round(((x.r>=.09)&(x.r<=.5)).mean()*100,1),'獲利者',round(((x.r>=.09)&(x.r<=.5))[x.r>0].mean()*100,1));p=Panel('old');r=np.full_like(p.last,np.nan);r[:,1:]=p.last[:,1:]/p.last[:,:-1]-1;m=pd.Series(p.dates).str[:7];q=[]
        for t in np.flatnonzero(m.ne(m.shift(-1)))[5:12]:
            i=np.flatnonzero((np.isfinite(p.c[:,t-99:t+1]).sum(axis=1)>=95)&(p.amount[:,t]>=2e7)&(np.nanmax(np.abs(r[:,t-59:t+1]),axis=1)<=.105)&p.can[:,t+1]);s=pd.Series(-np.nanstd(r[i][:,t-59:t+1],axis=1)).rank(pct=True)+pd.Series(p.last[i,t]/np.nanmax(p.last[i][:,max(0,t-249):t+1],axis=1)).rank(pct=True);q+=[(j,t) for j in i[np.argsort(-s.to_numpy(),kind='stable')[:10]]]
        i,t=np.array(q).T;A=np.lib.stride_tricks.sliding_window_view(np.r_[crash_levels(p)>0,np.ones(480,bool)],480)[t+1];W=np.lib.stride_tricks.sliding_window_view(np.r_[week_end(p.dates),np.zeros(480,bool)],480)[t+1];print('2000 年下半年',{k:round(float(v),1) for k,v in brief(pd.DataFrame(dict(zip(('r','days','units'),plan_stop(p.paths(i,t,480),A,W,.15,2,.30,GOALS['20%'],'week'))))).items()})
