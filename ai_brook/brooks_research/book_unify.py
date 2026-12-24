"""第二十階段：一次買足，停利時程與停損一起看。

用法：python book_unify.py run old | run new | run us | show | account old | account new | accshow | check
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
WHAT=sys.argv[1:];sys.argv=['book_press.py','_']
from book_press import *
S_=lambda *v:np.concatenate([np.full(n,x,'float32') for x,n in v])
SPEED={'快':S_((.30,120),(.20,120),(.15,120),(.10,600)),'中':S_((.30,120),(.25,120),(.20,240),(.15,480)),'慢':S_((.30,240),(.27,240),(.23,240),(.20,240))};STOPS={'30%':.30,'40%':.40,'50%':.50,'不停損':9.}
def pool(tag):return one('us') if tag=='us' else tw(tag)
def full(p,i,t,g,S):
    v=[]
    for a in range(0,len(i),1500):w=slice(a,a+1500);v.append(play(p.paths(i[w],t[w],960),*windows(p,t[w],960),None,(g,g),0,None,S=S))
    return [np.concatenate(z) for z in zip(*v)]
if __name__=='__main__':
    table();t0=time.time();what=WHAT[0]
    if what=='run':
        p=pool(WHAT[1]);i,t=trades(p,960);acc={}
        for a in range(0,len(i),1500):
            w=slice(a,a+1500);M=p.paths(i[w],t[w],960);W=windows(p,t[w],960)
            for k,g in SPEED.items():
                for s,S in STOPS.items():acc.setdefault((k,s),[]).append(play(M,*W,None,(g,g),0,None,S=S))
        out=[]
        for (k,s),v in acc.items():r,d,_,_,h=(np.concatenate(z) for z in zip(*v));out.append(pd.DataFrame(dict(時程=k,停損=s,r=r,days=d,how=h,e=label(p,t),市場=p.name,date=p.dates[t])))
        pd.concat(out,ignore_index=True).to_pickle(cache/f'book_unify_{WHAT[1]}.pkl');print(WHAT[1],len(i),round(time.time()-t0),'秒')
    if what=='show':
        E=['2001–10','2011–15','2016–19','2020 起','美 85–94','美 95–02','美 03–09','美 10–16','美 17–24'];z=pd.concat([pd.read_pickle(cache/f'book_unify_{k}.pkl') for k in ('old','new','us')],ignore_index=True);o=[];F={}
        for (k,s),x in z.groupby(['時程','停損'],sort=False):
            g=x.groupby('e').r.agg(w=lambda v:(v>0).mean()*100,m=lambda v:v.mean()*100);F[(k,s)]=g;r=dict(時程=k,停損=s,**{e:f'{g.w[e]:.1f}/{g.m[e]:+.1f}' for e in E})
            for m,v in x.groupby('市場'):l=v.r[v.r<=0];r[m]=f'{(v.r>0).mean()*100:.1f}/{v.r.mean()*100:+.1f}'
            v=x[x.市場=='台股'];r.update(虧損平均=round(v.r[v.r<=0].mean()*100,1),最差=round(v.r.min()*100,1),天數=round(v.days.mean()),每250日=round(v.r.mean()*100/v.days.mean()*250,1),停損比例=round((v.how==2).mean()*100,1),最低勝率=round(g.w.min(),1),最低每筆=round(g.m.min(),1));o.append(r)
        t=pd.DataFrame(o);t.to_csv(OUT/'unify.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False));dev=['2011–15','2016–19'];ok=[(STOPS[s],-F[(k,s)].m[dev].mean(),k,s) for k,s in F if s!='不停損' and (F[(k,s)].w[dev]>=90).all()];ok.sort();print('挑選期合格',[(k,s,round(-m,1)) for _,m,k,s in ok])
        if ok:k,s=ok[0][2:];g=F[(k,s)];v=[e for e in E if e not in dev];y=z[(z.時程==k)&(z.停損==s)];print('被選中',k,s,'｜驗證',{e:(round(g.w[e],1),round(g.m[e],1)) for e in v},'｜每段通過',bool(((g.w[v]>=85)&(g.m[v]>=12)).all()),'｜合計',{m:round((q.r>0).mean()*100,1) for m,q in y.groupby('市場')})
    if what=='account':
        p=pool(WHAT[1]);tag=p.tag;rank=ranking(p,'2010-12' if tag=='new' else '2000-12','2099' if tag=='new' else '2011');use={t:(v[:50] if p.buy[t] else []) for t,v in rank.items()};rows=[]
        for k,s in [(k,s) for k in SPEED for s in STOPS]:
            for t in sorted(rank)[:12:3]:S=STOPS[s];nav,T,O,u=simulate(p,use,t,p.n-1,0,0,S if S<1 else 0,SPEED[k],960,slots=20,weekly='week' if S<1 else False);rows.append(dict(期間=tag,時程=k,停損=s,起始=p.dates[t][:7],**line(nav,T,O,u,p.dates)))
        pd.DataFrame(rows).to_pickle(cache/f'book_unify_acc_{tag}.pkl');print(tag,round(time.time()-t0),'秒')
    if what=='accshow':t=pd.concat([pd.read_pickle(cache/f'book_unify_acc_{k}.pkl') for k in ('old','new')]);t.to_csv(OUT/'unify_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.groupby(['期間','時程','停損'],sort=False)[['年化','最大回撤','已結束','勝率','每筆','虧損平均','最差','天數','平均投入']].mean().round(1).to_string())
    G1,ST=SPEED['中'],.40;say=lambda r:f"{len(r)} 筆 {(np.asarray(r)>0).mean()*100:.1f}%/{np.asarray(r).mean()*100:+.1f}%"
    if what=='check':
        # 建議設定（中時程、停損 40%、一次買足）的完整檢查，依 tag 分開執行
        tag=WHAT[1];p=pool(tag);i,t=trades(p,960);r,d,_,_,h=full(p,i,t,G1,ST);e=label(p,t);rng=np.random.default_rng(11);out=dict(tag=tag);I=[];Q=[]
        for x in [x for x in month_ends(p) if x>=249 and x+961<p.n and p.lo<=p.dates[x]<p.hi and p.buy[x]]:
            ok=np.flatnonzero(p.ok[:,x]&p.can[:,x+1])
            if len(ok)>=20:c=rng.choice(ok,min(30,len(ok)),replace=False);I.append(c);Q+=[x]*len(c)
        a=np.concatenate(I);b=np.array(Q);g=p.entry(a,b,960);a,b=a[g],b[g];q=full(p,a,b,G1,ST)[0];f=label(p,b);R=pd.DataFrame(dict(池='隨機',r=q,e=f))
        C=calm_at(p,month_ends(p),50);T=[x for x in C if p.lo<=p.dates[x]<p.hi and x+961<p.n and p.buy[x]];i5=np.concatenate([C[x] for x in T]);t5=np.repeat(T,[len(C[x]) for x in T]);n5=np.concatenate([np.arange(len(C[x])) for x in T]);g=p.entry(i5,t5,960);v=full(p,i5[g],t5[g],G1,ST)[0];N=pd.DataFrame(dict(池=pd.cut(n5[g],[-1,4,9,19,29,49],labels=['1–5','6–10','11–20','21–30','31–50']).astype(str),r=v,e=label(p,t5[g])));O=[]
        for k in (5,10,15):Z=[x+k for x in month_ends(p) if x+k+961<p.n and p.lo<=p.dates[x]<p.hi and p.buy[x+k]];C=calm_at(p,Z,10);i6=np.concatenate(list(C.values()));t6=np.repeat(list(C),[len(x) for x in C.values()]);g=p.entry(i6,t6,960);O.append(pd.DataFrame(dict(池=f'延後 {k} 日',r=full(p,i6[g],t6[g],G1,ST)[0],e=label(p,t6[g]))))
        z=pd.concat([pd.DataFrame(dict(池='建議設定',r=r,e=e)),R,N,*O]);z['市場']=p.name;z.to_pickle(cache/f'book_unify_check_{tag}.pkl');x=pd.DataFrame(dict(i=i,t=t,r=r,d=d,h=h,e=e,date=p.dates[t]))
        if tag!='us':
            prev=np.full_like(p.last,np.nan);prev[:,1:]=p.last[:,:-1];lim=np.where(p.dates>='2015-06-01',.095,.065);dead=((p.h==p.l)&(p.o/prev-1<=-lim[None]))|~np.isfinite(p.c);s=r.copy();n=0
            for j in np.flatnonzero(h==2):
                k=t[j]+d[j]
                if dead[i[j],k]:w=np.flatnonzero(~dead[i[j],k:]);y=k+(w[0] if len(w) else 0);s[j]=(1+r[j]+.006)*(p.o[i[j],y]/p.o[i[j],k])-1.006;n+=1
            print(tag,'鎖死跌停延後',n,'平均',round(r.mean()*100,2),'→',round(s.mean()*100,2),'最差',round(r.min()*100,1),'→',round(s.min()*100,1));live=np.isfinite(p.c);end=np.where(live.any(1),p.n-1-live[:,::-1].argmax(1),0);x['days']=np.minimum(d,np.maximum(end[i]-t,1));x['gone']=i>=p.k0;x['code']=p.codes[i].astype(str);x['buy_']=p.dates[t+1];x['sell']=p.dates[t+x.days.to_numpy()]
            from book_clean import clean
            u=one(tag);iu,tu=trades(u,960);a0=full(u,iu,tu,G1,ST)[0];c=clean(Panel(tag));c.allow=u.allow;b0=full(c,iu,tu,G1,ST)[0];eu=label(u,tu);print(tag,'只含存活公司，修正錯誤股價前後',' ｜ '.join(f'{k} {say(a0[eu==k])} → {say(b0[eu==k])}' for k in dict.fromkeys(eu)))
        x.to_pickle(cache/f'book_unify_trades_{tag}.pkl');print(tag,say(r),'碰到停利',round((h==1).mean()*100,1),'停損',round((h==2).mean()*100,1),'期滿',round((h==3).mean()*100,1),'賺9以上',round((r>=.09).mean()*100,1),'虧損平均',round(r[r<=0].mean()*100,1),'天數',round(d.mean()),'中位',round(np.median(d)),round(time.time()-t0),'秒')
    if what=='recent':
        p=one('old');r=np.full_like(p.last,np.nan);r[:,1:]=p.last[:,1:]/p.last[:,:-1]-1;I=[];Q=[]
        for t in month_ends(p)[5:12]:
            i=np.flatnonzero((np.isfinite(p.c[:,t-99:t+1]).sum(axis=1)>=95)&(p.amount[:,t]>=2e7)&(np.nanmax(np.abs(r[:,t-59:t+1]),axis=1)<=.105)&p.can[:,t+1]);s=pd.Series(-np.nanstd(r[i][:,t-59:t+1],axis=1)).rank(pct=True)+pd.Series(p.last[i,t]/np.nanmax(p.last[i][:,max(0,t-249):t+1],axis=1)).rank(pct=True);o=i[np.argsort(-s.to_numpy(),kind='stable')[:10]];I+=list(o);Q+=[t]*len(o)
        print('2000 年 6 至 12 月',say(full(p,np.array(I),np.array(Q),G1,ST)[0]));p=tw('new');C=calm_at(p,month_ends(p),10);rows=[]
        for t in sorted(C):
            if p.dates[t]<'2023' or not p.buy[t]:continue
            i=np.array(C[t]);n=min(960,p.n-1-t);i=i[np.isfinite(p.o[i,t+1])];x=play(p.paths(i,np.full(len(i),t),n),np.repeat(p.allow[None,t+1:t+1+n],len(i),0),np.repeat(week_end(p.dates)[None,t+1:t+1+n],len(i),0),None,(G1,G1),0,None,S=ST);rows+=[(p.dates[t][:4],p.dates[t],str(p.codes[k]),a,b,{1:'停利',2:'停損',3:'未結束'}[int(c)]) for k,a,b,c in zip(i,x[0],x[1],x[4])]
        y=pd.DataFrame(rows,columns=['年','signal','code','r','d','狀態']);y.to_csv(OUT/'unify_recent.csv',index=False,encoding='utf-8-sig',float_format='%.4f');print(pd.concat([y,y[y.年<'2025'].assign(年='2023–24')]).groupby('年').apply(lambda v:pd.Series(dict(筆數=len(v),停利=(v.狀態=='停利').sum(),停損=(v.狀態=='停損').sum(),未結束=(v.狀態=='未結束').sum(),未結束平均=v.r[v.狀態=='未結束'].mean()*100,目前勝率=(v.r>0).mean()*100,目前平均=v.r.mean()*100,最差=v.r.min()*100)),include_groups=False).round(1).to_string())
    if what=='checkshow':
        z=pd.concat([pd.read_pickle(cache/f'book_unify_check_{k}.pkl') for k in ('old','new','us')],ignore_index=True);E=['2001–10','2011–15','2016–19','2020 起','美 85–94','美 95–02','美 03–09','美 10–16','美 17–24'];o=[]
        for k,x in z.groupby('池',sort=False):g=x.groupby('e').r;o.append(dict(項目=k,**{e:f'{(g.get_group(e)>0).mean()*100:.0f}/{g.get_group(e).mean()*100:+.1f}' for e in E},**{m:f'{(v.r>0).mean()*100:.1f}/{v.r.mean()*100:+.1f}' for m,v in x.groupby('市場')}))
        t=pd.DataFrame(o);t.to_csv(OUT/'unify_check.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False));rng=np.random.default_rng(5)
        for m,ks in (('台股',('old','new')),('美股',('us',))):
            x=pd.concat([pd.read_pickle(cache/f'book_unify_trades_{k}.pkl') for k in ks]);y=x.groupby(x.date.str[:4]).r.agg(n='size',w=lambda v:(v>0).sum(),s='sum');q=rng.integers(0,len(y),(5000,len(y)));n,w,s=(y[c].to_numpy(float)[q].sum(1) for c in ('n','w','s'));g=(y.w/y.n*100).round(0);print(m,'以進場年份重抽，勝率九成範圍',(np.quantile(w/n,[.05,.95])*100).round(1),'每筆',(np.quantile(s/n,[.05,.95])*100).round(1),'｜逐年',' '.join(f'{a[2:]}:{b:.0f}' for a,b in g.items()),'｜低於 80%',g[g<80].to_dict())
        from book_delisted import names as gone_names
        nm=pd.read_csv(cache/'long_members.csv');nm={**{k:v[1] for k,v in gone_names().items()},**dict(zip(nm.stock_id.astype(str),nm['name']))};x=pd.concat([pd.read_pickle(cache/f'book_unify_trades_{k}.pkl') for k in ('old','new')]);x.assign(name=x.code.map(nm),net_pct=(x.r*100).round(2),reason=[{1:'停利',2:'停損',3:'期滿'}[a] if not (b and a==3 and c<960) else '下市' for a,b,c in zip(x.h,x.gone,x.days)]).rename(columns={'code':'stock_id','date':'signal','buy_':'buy','days':'sessions'})[['stock_id','name','signal','buy','sell','sessions','net_pct','reason']].to_csv(OUT/'s1_trades.csv',index=False,encoding='utf-8-sig')
