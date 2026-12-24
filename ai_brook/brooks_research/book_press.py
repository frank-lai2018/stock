"""第十八階段：B80 首筆比例與漲上去時補滿。

用法：python book_press.py test | run old | run new | run us（可同時執行）| show | account old 0
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
ARGS=sys.argv[1:];sys.argv=['book_fade.py','_']   # 只借用函式，不執行 book_fade 的指令
from book_fade import *
def tw(tag):
    """含已下市公司的台股面板。"""
    from book_history import with_gone
    p=with_gone(tag);w=pd.read_csv(cache/'index_1997.csv');p.allow=crash_levels(p)>0;p.buy=pd.Series(can_buy(w.trade_date.to_numpy(str),w.close),index=w.trade_date.to_numpy(str)).reindex(p.dates).fillna(True).to_numpy(bool);p.name='台股';p.lo,p.hi=('2001','2011') if tag=='old' else ('2011','2099');return p
CUT=lambda *v:np.repeat(v,240).astype('float32');GOAL2={'建議版':(CUT(.30,.27,.23,.20),CUT(.20,.17,.13,.10)),'高報酬版':(CUT(.5,.5,.5,.5),CUT(.3,.3,.3,.3))}
WAYS=[('現行 1/3，不補滿',2,None),('1/2，不補滿',1,None),('一次買足，不加碼',0,None)]+[(f'{n}，漲 {u*100:.0f}% 補滿',k,u) for n,k in (('1/3',2),('1/2',1)) for u in (.03,.05,.10)]
def play(M,al,we,free,G,K,u,R=.15,S=.30):
    """free 為當天開盤是否買得到。補滿價為首筆買價的 1+u，補滿後停利與停損仍以首筆買價計算。回傳 淨報酬、天數、投入占預算比例、是否補滿。"""
    h,l,o,c=M;N,L=c.shape;far=L+9;r=np.arange(N);day=np.arange(L)[None];first=lambda m:np.where(m.any(1),m.argmax(1),far);ka,kx,avg=legs(M,al if K else np.zeros_like(al),we,R,K,S);g0,g1=G;kp=np.full(N,far);pp=np.ones(N)
    if u is not None:kp=first((h>=(1+u)*(1-EPS))&free);kp=np.where((kp<ka)&(kp<kx),kp,far);j=np.minimum(kp,L-1);pp=np.where(kp<far,np.maximum(o[r,j],1+u),1.);ka=np.where(kp<far,far,ka);avg=np.where(kp<far,1.,avg)
    a,d,_,how=settle_curve(M,ka,kx,avg,g0,g1,K);full=(kp<d-1)   # 補滿當天就停利的不算補滿
    cost=np.where(full,(1+K)/(1+K/pp),1.);px=(a+1.006)*1.001/.999;a=COST(px/cost);return a,d,np.where(full|(ka<=d-1),1.,1/(1+K)),full,how
def run(tag):
    p=one('us') if tag=='us' else tw(tag);i,t=trades(p,960);cw=np.lib.stride_tricks.sliding_window_view(p.can,960,axis=1);acc={}
    for s in range(0,len(i),1500):
        w=slice(s,s+1500);M=p.paths(i[w],t[w],960);al,we=windows(p,t[w],960);free=cw[i[w],t[w]+1]
        for gn,G in GOAL2.items():
            for nm,K,u in WAYS:acc.setdefault((gn,nm),[]).append(play(M,al,we,free,G,K,u))
    out=[]
    for (gn,nm),v in acc.items():x=pd.DataFrame(dict(zip(('r','days','used','full','how'),(np.concatenate(z) for z in zip(*v)))));x['停利']=gn;x['做法']=nm;x['e']=label(p,t);x['市場']=p.name;x['date']=p.dates[t];out.append(x)
    pd.concat(out,ignore_index=True).to_pickle(cache/f'book_press_{tag}.pkl');print(tag,len(i),'筆',round(time.time()-t0),'秒')
if __name__=='__main__':
    table();t0=time.time();what=ARGS[0]
    if what=='test':
        p=one('old');i,t=trades(p,960);w=np.random.default_rng(6).choice(len(i),300,replace=False);i,t=i[w],t[w];M=p.paths(i,t,960);al,we=windows(p,t,960);free=np.stack([p.can[a,b+1:b+961] for a,b in zip(i,t)])
        # 另寫的逐日版本：每天依序處理停損、加碼、停利、補滿
        def day_by_day(h,l,o,c,al,we,free,G,K,u):
            e=1e-7;first=1.;rest=0.;rp=1.;state='等';added=-9;due=False
            for j in range(len(c)):
                live=np.isfinite(l[j]);avg=(first+rest)/(first+rest/rp)
                if live and due:return COST(o[j]/avg),j+1,(first+rest)/(1+K)
                if live and state=='等' and K and al[j] and l[j]<=.85*(1+e):rest=K;rp=min(o[j],.85);state='加碼';added=j
                else:
                    g=G[1] if state=='加碼' else G[0];base=avg if state=='加碼' else 1.;goal=base*(1+g[j])
                    if live and h[j]>=goal*(1-e):x=max(goal,o[j]) if (j and g[j]<g[j-1]) or added==j-1 else goal;return COST(x/avg),j+1,(first+rest)/(1+K)
                    if live and state=='等' and u is not None and free[j] and h[j]>=(1+u)*(1-e):rest=K;rp=max(o[j],1+u);state='補滿'
                due|=bool(live and c[j]<=.70*(1+e) and we[j])
            avg=(first+rest)/(first+rest/rp);return COST(c[-1]/avg),len(c),(first+rest)/(1+K)
        for nm,K,u in WAYS:
            for gn,G in GOAL2.items():a=play(M,al,we,free,G,K,u);x=[day_by_day(*(v[k].astype(float) for v in M),al[k],we[k],free[k],G,K,u) for k in range(len(i))];bad=[k for k,(q,y,z) in enumerate(x) if abs(q-a[0][k])>3e-4 or y!=a[1][k] or abs(z-a[2][k])>1e-6];print(gn,nm,'比對',len(i),'不同',len(bad),[(round(x[k][0],3),round(float(a[0][k]),3),x[k][1],int(a[1][k])) for k in bad[:2]])
    if what=='run':run(ARGS[1])
    if what=='show':
        E=['2001–10','2011–15','2016–19','2020 起','美 85–94','美 95–02','美 03–09','美 10–16','美 17–24'];z=pd.concat([pd.read_pickle(cache/f'book_press_{k}.pkl') for k in ('old','new','us')],ignore_index=True);z['w']=z.r>0;z['b']=z.r*z.used;g=z.groupby(['停利','做法','e'])[['w','r','b','days']].mean().unstack();m=z.groupby(['停利','做法','市場']).agg(w=('w','mean'),r=('r','mean'),b=('b','mean'),d=('days','mean'),u=('used','mean'),f=('full','mean'),worst=('r','min')).unstack();o=[]
        for gn in GOAL2:
            for nm,_,_ in WAYS:
                k=(gn,nm);a,b=g.loc[k],m.loc[k];o.append(dict(停利=gn,做法=nm,**{e:f"{a[('w',e)]*100:.0f}/{a[('r',e)]*100:+.1f}" for e in E},**{f'{x}':f"{b[('w',x)]*100:.1f}/{b[('r',x)]*100:+.1f}" for x in ('台股','美股')},**{f'{x}預算':round(b[('b',x)]*100,1) for x in ('台股','美股')},**{f'{x}每250日':round(b[('b',x)]*100/b[('d',x)]*250,1) for x in ('台股','美股')},天數=round(b[('d','台股')]),動用=round(b[('u','台股')]*100),補滿=round(b[('f','台股')]*100),最差=round(b[('worst','台股')]*100,1),最低=min(a[('w',e)] for e in E)*100))
        t=pd.DataFrame(o);t.to_csv(OUT/'b80_press.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
        for gn in GOAL2:print('\n'+gn);print(t[t.停利==gn].drop(columns='停利').round(1).to_string(index=False))
        dev=['2011–15','2016–19'];ver=[e for e in E if e not in dev]
        for gn in GOAL2:
            now=(gn,WAYS[0][0]);ok={}
            for nm,_,_ in WAYS[1:]:
                k=(gn,nm)
                if all(g.loc[k][('w',e)]>=g.loc[now][('w',e)]-.02 for e in dev):ok[nm]=np.mean([g.loc[k][('b',e)]/g.loc[k][('days',e)]*250 for e in dev])*100
            if not ok:print(gn,'挑選期沒有合格的');continue
            best=max(ok,key=ok.get);k=(gn,best);seg=[(e,round(g.loc[k][('w',e)]*100,1),round(g.loc[now][('w',e)]*100,1)) for e in ver];tests=dict(各段八成=all(a>=80 or (gn=='高報酬版' and e=='2001–10' and a>=b-2) for e,a,b in seg),勝率=all(m.loc[k][('w',x)]>=m.loc[now][('w',x)]-.02 for x in ('台股','美股')),每筆十趴=all(m.loc[k][('r',x)]>=.10 for x in ('台股','美股')),預算兩倍=all(m.loc[k][('b',x)]>=2*m.loc[now][('b',x)] for x in ('台股','美股')));print('\n'+gn,'挑選期合格',{a:round(b,1) for a,b in ok.items()},'→ 選',best,'｜驗證各段（新、舊）',seg,'｜',tests)
    THREE=[('現行 1/3，跌 15% 加碼',.15,2),('1/2，跌 15% 加碼',.15,1),('一次買足',0,0)]
    if what=='account':
        # 含下市公司的 20 檔帳戶，每檔 5%，四個起始月
        tag,gn=ARGS[1],('建議版','高報酬版')[int(ARGS[2])];p=tw(tag);G=GOAL2[gn];rank=ranking(p,'2010-12' if tag=='new' else '2000-12','2099' if tag=='new' else '2011');use={t:(v[:50] if p.buy[t] else []) for t,v in rank.items()};rows=[]
        for nm,R,K in THREE:
            for t in sorted(rank)[:12:3]:
                nav,T,O,u=simulate(p,use,t,p.n-1,R,K,.30,G[1],960,slots=20,weekly='week',g0=G[0]);rows.append(dict(期間=tag,停利=gn,做法=nm,起始=p.dates[t][:7],**line(nav,T,O,u,p.dates)))
                if t==min(rank) and nm=='一次買足':pd.Series(nav,index=p.dates[t:p.n]).to_pickle(cache/f'book_press_nav_{tag}_{ARGS[2]}.pkl');q=T[T.t+961<p.n];M=[play(p.paths(q.i.to_numpy()[a:a+1500],q.t.to_numpy()[a:a+1500],960),*windows(p,q.t.to_numpy()[a:a+1500],960),None,G,0,None) for a in range(0,len(q),1500)];r=np.concatenate([x[0] for x in M]);y=np.concatenate([x[1] for x in M]);print(tag,gn,'帳戶與逐筆比對',len(q),'不同',int(((np.abs(r-q.r.to_numpy())>1e-4)|(y!=q.days.to_numpy())).sum()))
        pd.DataFrame(rows).to_pickle(cache/f'book_press_acc_{tag}_{ARGS[2]}.pkl')
    if what=='accshow':
        t=pd.concat([pd.read_pickle(cache/f'book_press_acc_{a}_{b}.pkl') for a in ('old','new') for b in (0,1)]);t.to_csv(OUT/'b80_press_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.groupby(['期間','停利','做法'],sort=False)[['年化','最大回撤','已結束','勝率','每筆','最差','天數','未平倉','平均投入']].mean().round(1).to_string())
    if what=='stops':
        # 一次買足版的停損寬度，另加同日隨機 30 檔
        tag=ARGS[1];p=one('us') if tag=='us' else tw(tag);i,t=trades(p,960);rng=np.random.default_rng(11);I=[];Q=[];out=[]
        for d in [d for d in month_ends(p) if d>=249 and d+961<p.n and p.lo<=p.dates[d]<p.hi and p.buy[d]]:
            ok=np.flatnonzero(p.ok[:,d]&p.can[:,d+1])
            if len(ok)>=20:c=rng.choice(ok,min(30,len(ok)),replace=False);I.append(c);Q+=[d]*len(c)
        a=np.concatenate(I);b=np.array(Q);g=p.entry(a,b,960);a,b=a[g],b[g]
        for nm,ii,tt,SS in (('H2 選股',i,t,(.20,.25,.30,.35,.40,.50,9.)),('隨機',a,b,(.30,))):
            acc={}
            for s in range(0,len(ii),1500):
                w=slice(s,s+1500);M=p.paths(ii[w],tt[w],960);al,we=windows(p,tt[w],960)
                for S in SS:
                    for gn,G in GOAL2.items():acc.setdefault((S,gn),[]).append(play(M,al,we,None,G,0,None,S=S))
            for (S,gn),v in acc.items():x=pd.DataFrame(dict(zip(('r','days','used','full','how'),(np.concatenate(z) for z in zip(*v)))));x['停損']='不停損' if S>1 else f'{S*100:.0f}%';x['停利']=gn;x['池']=nm;x['e']=label(p,tt);x['市場']=p.name;out.append(x)
        pd.concat(out).to_pickle(cache/f'book_press_stops_{tag}.pkl');print(tag,round(time.time()-t0),'秒')
    if what=='stopshow':
        E=['2001–10','2011–15','2016–19','2020 起','美 85–94','美 95–02','美 03–09','美 10–16','美 17–24'];z=pd.concat([pd.read_pickle(cache/f'book_press_stops_{k}.pkl') for k in ('old','new','us')],ignore_index=True);o=[]
        for (gn,q,s),x in z.groupby(['停利','池','停損'],sort=False):o.append(dict(停利=gn,池=q,停損=s,**{e:f"{(x[x.e==e].r>0).mean()*100:.0f}/{x[x.e==e].r.mean()*100:+.0f}" for e in E},**{m:f"{(v.r>0).mean()*100:.1f}/{v.r.mean()*100:+.1f}" for m,v in x.groupby('市場')},**{m+'最差':round(v.r.min()*100,1) for m,v in x.groupby('市場')},虧損平均=round(x.r[(x.r<=0)&(x.市場=='台股')].mean()*100,1)))
        t=pd.DataFrame(o);t.to_csv(OUT/'b80_full_stops.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False))
    if what=='check':
        # 一次買足版：錯誤股價、鎖死跌停、2000 年、最近進場、逐年與重抽
        G=GOAL2['建議版'];say=lambda r:f"{len(r)} 筆 {(np.asarray(r)>0).mean()*100:.1f}%/{np.asarray(r).mean()*100:+.1f}%";full_=lambda p,i,t:[np.concatenate(z) for z in zip(*[play(p.paths(i[a:a+1500],t[a:a+1500],960),*windows(p,t[a:a+1500],960),None,G,0,None) for a in range(0,len(i),1500)])];keep=[]
        for tag in ('old','new'):
            from book_clean import clean
            q=one(tag);i,t=trades(q,960);a=full_(q,i,t);c=clean(Panel(tag));c.allow=q.allow;b=full_(c,i,t);e=label(q,t);print(tag,'只含存活公司，修正錯誤股價前後',' ｜ '.join(f'{k} {say(a[0][e==k])} → {say(b[0][e==k])}' for k in dict.fromkeys(e)))
            p=tw(tag);i,t=trades(p,960);r,d,_,_,how=full_(p,i,t);prev=np.full_like(p.last,np.nan);prev[:,1:]=p.last[:,:-1];lim=np.where(p.dates>='2015-06-01',.095,.065);dead=((p.h==p.l)&(p.o/prev-1<=-lim[None]))|~np.isfinite(p.c);s=r.copy();n=0
            for j in np.flatnonzero(how==2):
                k=t[j]+d[j]
                if dead[i[j],k]:w=np.flatnonzero(~dead[i[j],k:]);z=k+(w[0] if len(w) else 0);s[j]=(1+r[j]+.006)*(p.o[i[j],z]/p.o[i[j],k])-1.006;n+=1
            live=np.isfinite(p.c);end=np.where(live.any(1),p.n-1-live[:,::-1].argmax(1),0);d=np.minimum(d,np.maximum(end[i]-t,1));print(tag,'鎖死跌停延後',n,'筆，平均',round(r.mean()*100,2),'→',round(s.mean()*100,2),'最差',round(r.min()*100,1),'→',round(s.min()*100,1));keep.append(pd.DataFrame(dict(stock_id=p.codes[i].astype(str),signal=p.dates[t],buy=p.dates[t+1],sell=p.dates[t+d],sessions=d,r=r,how=how,gone=i>=p.k0,e=label(p,t))))
        z=pd.concat(keep,ignore_index=True);l=z.r[z.r<=0];print('台股合計',say(z.r),'賺9以上',round((z.r>=.09).mean()*100,1),'虧損平均',round(l.mean()*100,1),'平均持有',round(z.sessions.mean()),'停利',round((z.how==1).mean()*100,1),'停損',round((z.how==2).mean()*100,1));g=z.groupby(z.signal.str[:4]).r.agg(筆數='size',勝率=lambda v:(v>0).mean()*100,每筆=lambda v:v.mean()*100);print('逐年勝率',' '.join(f'{a[2:]}:{b:.0f}' for a,b in g.勝率.items()),'｜低於 80%',g[g.勝率<80].round(0).reset_index().values.tolist());y=z.groupby(z.signal.str[:4]).r.agg(n='size',w=lambda v:(v>0).sum(),s='sum');rng=np.random.default_rng(5);q=rng.integers(0,len(y),(5000,len(y)));n,w,s=(y[c].to_numpy(float)[q].sum(1) for c in ('n','w','s'));print('以進場年份重抽，勝率九成範圍',(np.quantile(w/n,[.05,.95])*100).round(1),'每筆',(np.quantile(s/n,[.05,.95])*100).round(1))
        from book_delisted import names as gone_names
        nm=pd.read_csv(cache/'long_members.csv');nm={**{k:v[1] for k,v in gone_names().items()},**dict(zip(nm.stock_id.astype(str),nm['name']))};z.assign(name=z.stock_id.map(nm),net_pct=(z.r*100).round(2),reason=[{1:'停利',2:'停損',3:'期滿'}[h] if not (g_ and h==3 and d<960) else '下市' for h,g_,d in zip(z.how,z.gone,z.sessions)])[['stock_id','name','signal','buy','sell','sessions','net_pct','reason']].to_csv(OUT/'b80_full_trades.csv',index=False,encoding='utf-8-sig')
        p=one('old');r=np.full_like(p.last,np.nan);r[:,1:]=p.last[:,1:]/p.last[:,:-1]-1;I=[];Q=[]
        for t in month_ends(p)[5:12]:
            i=np.flatnonzero((np.isfinite(p.c[:,t-99:t+1]).sum(axis=1)>=95)&(p.amount[:,t]>=2e7)&(np.nanmax(np.abs(r[:,t-59:t+1]),axis=1)<=.105)&p.can[:,t+1]);s=pd.Series(-np.nanstd(r[i][:,t-59:t+1],axis=1)).rank(pct=True)+pd.Series(p.last[i,t]/np.nanmax(p.last[i][:,max(0,t-249):t+1],axis=1)).rank(pct=True);o=i[np.argsort(-s.to_numpy(),kind='stable')[:10]];I+=list(o);Q+=[t]*len(o)
        print('2000 年 6 至 12 月',say(full_(p,np.array(I),np.array(Q))[0]))
        p=tw('new');R=calm_at(p,month_ends(p),10);rows=[]
        for t in sorted(R):
            if p.dates[t]<'2023' or not p.buy[t]:continue
            i=np.array(R[t]);n=min(960,p.n-1-t);i=i[np.isfinite(p.o[i,t+1])];M=p.paths(i,np.full(len(i),t),n);x=play(M,np.repeat(p.allow[None,t+1:t+1+n],len(i),0),np.repeat(week_end(p.dates)[None,t+1:t+1+n],len(i),0),None,G,0,None);rows+=[(p.dates[t][:4],a,b,{1:'停利',2:'停損',3:'未結束'}[int(c)]) for a,b,c in zip(x[0],x[1],x[4])]
        y=pd.DataFrame(rows,columns=['年','r','d','狀態']);print(pd.concat([y,y[y.年<'2025'].assign(年='2023–24')]).groupby('年').apply(lambda v:pd.Series(dict(筆數=len(v),停利=(v.狀態=='停利').sum(),停損=(v.狀態=='停損').sum(),未結束=(v.狀態=='未結束').sum(),未結束平均=v.r[v.狀態=='未結束'].mean()*100,目前勝率=(v.r>0).mean()*100,目前平均=v.r.mean()*100)),include_groups=False).round(1).to_string())
