"""第十四階段：B80 的停利隨持有時間遞減。

用法：python book_fade.py test | run old | run new | run us（可同時執行）| show
"""
import sys,time
from book_goal import *
STEP=lambda a,b,L=960:np.repeat(np.linspace(a,b,4),L//4).astype('float32')
OPEN=[(a,b) for a in (.30,.40,.50) for b in (.10,.15,.20,.30)];ADDED=[(.20,.20),(.20,.10),(.30,.20),(.30,.10)]
def settle_curve(M,ka,kx,avg,g0,g1,K=2):
    """g0、g1 為逐日的停利曲線。目標調低當天若開盤已超過，以開盤價賣出。"""
    h,l,o,c=M;N,L=c.shape;far=L+9;r=np.arange(N);day=np.arange(L)[None];first=lambda m:np.where(m.any(1),m.argmax(1),far);goal=np.where(day>ka[:,None],avg[:,None]*(1+g1[None,:L]),1+g0[None,:L]);kt=first((h>=goal*(1-EPS))&(day!=ka[:,None]));won=(kt<kx)&(kt<far);lost=~won&(kx<far);j=np.where(won,kt,np.where(lost,kx,L-1));drop0,drop1=(np.r_[False,g[1:L]<g[:L-1]] for g in (g0,g1));jump=(j==ka+1)|np.where(j>ka,drop1[j],drop0[j]);px=c[r,j].copy();a=goal[r,j];px=np.where(won,np.where(jump,np.maximum(a,o[r,j]),a),px);px=np.where(lost&np.isfinite(o[r,j]),o[r,j],px);got=ka<=j;return COST(px/np.where(got,avg,1.)),j+1,np.where(got,1+K,1),np.where(won,1,np.where(lost,2,3))
if __name__=='__main__':
    table();t0=time.time()
    if sys.argv[1]=='test':
        p=one('old');i,t=trades(p,960);w=np.random.default_rng(4).choice(len(i),300,replace=False);i,t=i[w],t[w];M=p.paths(i,t,960);al,we=windows(p,t,960);q=legs(M,al,we);a=settle_curve(M,*q,np.full(960,.5,'float32'),np.full(960,.3,'float32'));b=settle(M,*q,.5,.3);print('固定目標與 settle 相同',all((np.abs(x-y)<1e-6).all() for x,y in zip(a,b)))
        def slow(h,l,o,c,al,we,g0,g1):
            e=1e-7;avg=1.;add=None;due=False;L=len(c)
            for j in range(L):
                live=np.isfinite(l[j])
                if live and due:return COST(o[j]/avg),j+1
                if live and add is None and al[j] and l[j]<=.85*(1+e):x=min(o[j],.85);avg=3/(1+2/x);add=j
                g=g1 if add is not None else g0
                if live and add!=j and h[j]>=avg*(1+g[j])*(1-e):x=avg*(1+g[j]);return COST((max(x,o[j]) if (add is not None and add==j-1) or (j and g[j]<g[j-1]) else x)/avg),j+1
                due|=bool(live and c[j]<=.70*(1+e) and we[j])
            return COST(c[-1]/avg),L
        for a,b,c,d in ((.5,.2,.2,.1),(.4,.1,.3,.1),(.3,.15,.3,.2)):
            g0,g1=STEP(a,b),STEP(c,d);y=settle_curve(M,*q,g0,g1);x=[slow(*(v[k].astype(float) for v in M),al[k],we[k],g0,g1) for k in range(len(i))];print(a,b,c,d,'逐日比對',len(i),'不同',sum(abs(u-v)>2e-4 or n!=m for (u,n),v,m in zip(x,y[0],y[1])))
    if sys.argv[1]=='run':
        p=one(sys.argv[2]);out=[];i,t=trades(p,960);acc={}
        for k in range(0,len(i),1500):
            w=slice(k,k+1500);M=p.paths(i[w],t[w],960);q=legs(M,*windows(p,t[w],960))
            for a,b in OPEN:
                for c,d in ADDED:acc.setdefault((a,b,c,d),[]).append(settle_curve(M,*q,STEP(a,b),STEP(c,d)))
            m=tuple(v[:,:480] for v in M);al,we=windows(p,t[w],480);acc.setdefault('建議版',[]).append(settle(m,*legs(m,al,we),.3,.2))
        for key,v in acc.items():x=pd.DataFrame(dict(zip(('r','days','units','how'),(np.concatenate(z) for z in zip(*v)))));x['k']=str(key);x['e']=label(p,t);x['date']=p.dates[t];x['市場']=p.name;out.append(x)
        pd.concat(out,ignore_index=True).to_pickle(cache/f'book_fade_{p.tag}.pkl');print(p.tag,len(i),round(time.time()-t0),'秒')
    if sys.argv[1]=='show':
        E=['2001–10','2011–15','2016–19','2020 起','美 85–94','美 95–02','美 03–09','美 10–16','美 17–24'];z=pd.concat([pd.read_pickle(cache/f'book_fade_{k}.pkl') for k in ('old','new','us')],ignore_index=True);z['w']=z.r>0;z['big']=z.r>=.09;g=z.groupby(['k','e'])[['w','r']].mean().unstack()*100;m=z.groupby(['k','市場']).agg(w=('w','mean'),r=('r','mean'),big=('big','mean'),d=('days','mean'),worst=('r','min')).unstack();base='建議版';dev=['2011–15','2016–19'];ver=[e for e in E if e not in dev]
        ok=pd.Series({k:all(g.loc[k][('r',e)]>=g.loc[base][('r',e)]-1e-9 for e in dev) for k in g.index if k!=base});rank=pd.Series({k:g.loc[k]['w'][dev].mean() for k in ok.index[ok]}).sort_values(ascending=False);print('挑選期每筆平均不低於建議版的組數',int(ok.sum()),'/',len(ok));best=rank.index[0]
        def line(k):
            r=g.loc[k];s=m.loc[k];return dict(時程=k,**{e:f"{r[('w',e)]:.1f}/{r[('r',e)]:+.1f}" for e in E},**{b:f"{s[('w',b)]*100:.1f}/{s[('r',b)]*100:+.1f}" for b in ('台股','美股')},天數=round(s[('d','台股')]),台股每年=round(s[('r','台股')]*100/s[('d','台股')]*250,1),賺9以上=round(s[('big','台股')]*100,1),最差=round(s[('worst','台股')]*100,1),驗證勝段=sum(r[('w',e)]>g.loc[base][('w',e)] for e in ver))
        def good(k):s,b=m.loc[k],m.loc[base];return line(k)['驗證勝段']>=6 and all(s[('w',x)]-b[('w',x)]>=.02 and s[('r',x)]>=b[('r',x)] for x in ('台股','美股'))
        print('被選中',best);print(pd.DataFrame([line(k) for k in [base,*rank.index[:8]]]).to_string(index=False));print('通過驗證標準',[k for k in ok.index if good(k)]);pd.DataFrame([dict(**line(k),挑選期合格=bool(ok.get(k,False)),通過驗證=k!=base and good(k)) for k in g.index]).to_csv(OUT/'b80_fade.csv',index=False,encoding='utf-8-sig')
    EASY=(np.repeat([.30,.27,.23,.20],240).astype('float32'),np.repeat([.20,.17,.13,.10],240).astype('float32'));EXACT=(STEP(.3,.2),STEP(.2,.1));what=sys.argv[1]
    def go(p,i,t,G,L=960):
        v=[]
        for s in range(0,len(i),1500):w=slice(s,s+1500);M=p.paths(i[w],t[w],L);v.append(settle_curve(M,*legs(M,*windows(p,t[w],L)),*G))
        return pd.DataFrame(dict(zip(('r','days','units','how'),(np.concatenate(z) for z in zip(*v)))))
    say=lambda x:f"{len(x)} 筆 {(x.r>0).mean()*100:.1f}%/{x.r.mean()*100:+.1f}%" if len(x) else '—'
    if what=='more':
        # 好記的整數時程、隨機挑股、修正錯誤股價、鎖死跌停
        p=one(sys.argv[2]);i,t=trades(p,960);e=label(p,t);x=go(p,i,t,EASY);y=go(p,i,t,EXACT);print(p.tag,'等差時程',say(y),'｜整數時程',say(x),'｜',' ｜ '.join(f'{q} {say(x[e==q])}' for q in dict.fromkeys(e)));l=x.r[x.r<=0];print(p.tag,'碰到停利',round((x.how==1).mean()*100,1),'停損',round((x.how==2).mean()*100,1),'期滿',round((x.how==3).mean()*100,1),'賺9以上',round((x.r>=.09).mean()*100,1),'虧損平均',round(l.mean()*100,1),'最差',round(x.r.min()*100,1),'天數',round(x.days.mean()),'中位天數',round(x.days.median()),'資金加權',round((x.r*x.units).sum()/x.units.sum()*100,1),'加碼',round((x.units>1).mean()*100));x.assign(e=e,date=p.dates[t],i=i,t=t,市場=p.name).to_pickle(cache/f'book_fade_easy_{p.tag}.pkl')
        rng=np.random.default_rng(11);I=[];Q=[]
        for d in [d for d in month_ends(p) if d>=249 and d+961<p.n and p.lo<=p.dates[d]<p.hi and p.buy[d]]:
            ok=np.flatnonzero(p.ok[:,d]&p.can[:,d+1])
            if len(ok)>=20:c=rng.choice(ok,min(30,len(ok)),replace=False);I.append(c);Q+=[d]*len(c)
        a=np.concatenate(I);b=np.array(Q);g=p.entry(a,b,960);a,b=a[g],b[g];r=go(p,a,b,EASY);f=label(p,b);r.assign(e=f,市場=p.name).to_pickle(cache/f'book_fade_random_{p.tag}.pkl');print(p.tag,'隨機',say(r),'｜',' ｜ '.join(f'{q} {say(r[f==q])}' for q in dict.fromkeys(f)))
        if p.tag!='us':
            from book_clean import clean
            prev=np.full_like(p.last,np.nan);prev[:,1:]=p.last[:,:-1];lim=np.where(p.dates>='2015-06-01',.095,.065);dead=((p.h==p.l)&(p.o/prev-1<=-lim[None]))|~np.isfinite(p.c);r=x.r.to_numpy().copy();n=0
            for j in np.flatnonzero(x.how==2):
                q=t[j]+x.days[j]
                if dead[i[j],q]:w=np.flatnonzero(~dead[i[j],q:]);z=q+(w[0] if len(w) else 0);r[j]=(1+x.r[j]+.006)*(p.o[i[j],z]/p.o[i[j],q])-1.006;n+=1
            print(p.tag,'鎖死跌停而延後',n,'平均',round(x.r.mean()*100,2),'→',round(r.mean()*100,2),'最差',round(x.r.min()*100,1),'→',round(r.min()*100,1));c=clean(Panel(p.tag));c.allow=p.allow;y=go(c,i,t,EASY);print(p.tag,'修正錯誤股價',' ｜ '.join(f'{q} {say(y[e==q])}' for q in dict.fromkeys(e)))
    if what=='y2000':
        p=one('old');r=np.full_like(p.last,np.nan);r[:,1:]=p.last[:,1:]/p.last[:,:-1]-1;I=[];Q=[]
        for t in month_ends(p)[5:12]:
            i=np.flatnonzero((np.isfinite(p.c[:,t-99:t+1]).sum(axis=1)>=95)&(p.amount[:,t]>=2e7)&(np.nanmax(np.abs(r[:,t-59:t+1]),axis=1)<=.105)&p.can[:,t+1]);s=pd.Series(-np.nanstd(r[i][:,t-59:t+1],axis=1)).rank(pct=True)+pd.Series(p.last[i,t]/np.nanmax(p.last[i][:,max(0,t-249):t+1],axis=1)).rank(pct=True);o=i[np.argsort(-s.to_numpy(),kind='stable')[:10]];I+=list(o);Q+=[t]*len(o)
        x=go(p,np.array(I),np.array(Q),EASY);print('2000 年 6 至 12 月',say(x),'最差',round(x.r.min()*100,1))
    if what=='ledger':
        # 建議版逐筆明細，並用資料庫原始價格另外寫的逐日程式抽樣重算
        from goal_snapshot import pull
        from goal_steps import dips
        names=pd.read_csv(cache/'long_members.csv');names=dict(zip(names.stock_id.astype(str),names['name']));out=[];g0,g1=EASY
        for tag in ('old','new'):
            p=one(tag);i,t=trades(p,960);x=go(p,i,t,EASY);c=p.codes[i].astype(str);out.append(pd.DataFrame(dict(stock_id=c,name=[names.get(v,'') for v in c],signal=p.dates[t],buy=p.dates[t+1],sell=p.dates[t+x.days.to_numpy()],sessions=x.days,units=x.units,net_pct=(x.r*100).round(2),reason=x.how.map({1:'停利',2:'停損',3:'期滿'}))))
        pd.concat(out).to_csv(OUT/'b80_fade_trades.csv',index=False,encoding='utf-8-sig');w=np.random.default_rng(9).choice(len(i),150,replace=False);ids=sorted(set(c[w]));q=pull("select stock_id,trade_date::text d,open::float8 o,high::float8 h,low::float8 l,close::float8 c,adj_factor::float8 f from price_daily where stock_id in ("+','.join(f"'{v}'" for v in ids)+") and close>0 and open>0 and trade_date>='2011-01-01' order by 1,2");q['stock_id']=q.stock_id.astype(str);bad=0;worst=0
        for j in w:
            y=q[q.stock_id==c[j]].set_index('d');days=p.dates[t[j]+1:t[j]+961];z=(y[['o','h','l','c']].mul(y.f,axis=0)).reindex(days);e=z.o.iloc[0];al=dips(days)>0;we=week_end(np.concatenate([days,['2099-01-01']]))[:-1];avg=1.;add=None;due=False;last=1.;got=None
            for n,(u,h_,l_,c_) in enumerate(z.to_numpy()/e):
                if not np.isfinite(c_):continue
                last=c_
                if due:got=(u/avg,n+1);break
                if add is None and al[n] and l_<=.85*(1+1e-6):v=min(u,.85);avg=3/(1+2/v);add=n
                g=g1 if add is not None else g0
                if add!=n and h_>=avg*(1+g[n])*(1-1e-6):v=avg*(1+g[n]);got=((max(v,u) if (add is not None and add==n-1) or (n and g[n]<g[n-1]) else v)/avg,n+1);break
                due|=bool(we[n] and c_<=.70*(1+1e-6))
            r=COST((got or (last/avg,960))[0]);gap=abs(r-x.r.iloc[j]);worst=max(worst,gap);bad+=(gap>.002)|((got or (0,960))[1]!=x.days.iloc[j])
        print('用資料庫重算',len(w),'筆，不同',int(bad),'最大差距',round(worst*100,3),'個百分點')
    if what=='sum':
        R=pd.concat([pd.read_pickle(cache/f'book_fade_random_{k}.pkl') for k in ('old','new','us')],ignore_index=True)
        # 建議版的逐期、逐年與以年份重抽的範圍，並和同一批進場的固定 +20% 版比較
        z=pd.concat([pd.read_pickle(cache/f'book_fade_easy_{k}.pkl') for k in ('old','new','us')],ignore_index=True);E=['2001–10','2011–15','2016–19','2020 起','台股','美 85–94','美 95–02','美 03–09','美 10–16','美 17–24','美股'];o=[]
        for e in E:v=z[(z.e==e)|(z.市場==e)];l=v.r[v.r<=0];o.append(dict(時期=e,筆數=len(v),勝率=(v.r>0).mean()*100,每筆平均=v.r.mean()*100,碰到停利=(v.how==1).mean()*100,停損=(v.how==2).mean()*100,期滿=(v.how==3).mean()*100,賺9以上=(v.r>=.09).mean()*100,虧損平均=l.mean()*100,最差=v.r.min()*100,平均天數=v.days.mean(),中位天數=v.days.median(),資金加權=(v.r*v.units).sum()/v.units.sum()*100,**(lambda y:dict(隨機勝率=(y.r>0).mean()*100,隨機平均=y.r.mean()*100))(R[(R.e==e)|(R.市場==e)])))
        t=pd.DataFrame(o);print(t.round(1).to_string(index=False));t.to_csv(OUT/'b80_fade_eras.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=z.groupby(['市場',z.date.str[:4]]).r.agg(筆數='size',勝率=lambda v:(v>0).mean()*100,每筆平均=lambda v:v.mean()*100).reset_index().rename(columns={'date':'年'});g.to_csv(OUT/'b80_fade_by_year.csv',index=False,encoding='utf-8-sig',float_format='%.2f');rng=np.random.default_rng(5)
        for m,v in g.groupby('市場'):print(m,'逐年勝率',' '.join(f'{a[2:]}:{b:.0f}' for a,b in zip(v.年,v.勝率)),'｜低於 80%',v[v.勝率<80][['年','筆數','勝率','每筆平均']].round(0).values.tolist())
        for m,x in z.groupby('市場'):
            y=x.groupby(x.date.str[:4]).r.agg(n='size',w=lambda q:(q>0).sum(),s='sum');q=rng.integers(0,len(y),(5000,len(y)));n,w,s=(y[c].to_numpy(float)[q].sum(1) for c in ('n','w','s'));print(m,'以進場年份重抽，勝率九成範圍',np.quantile(w/n,[.05,.95]).round(3)*100,'每筆',(np.quantile(s/n,[.05,.95])*100).round(1))
    def full(tag):
        """含已下市公司的面板，附上 B80 需要的大盤條件。"""
        from book_history import with_gone
        p=with_gone(tag);w=pd.read_csv(cache/'index_1997.csv');p.allow=crash_levels(p)>0;p.buy=pd.Series(can_buy(w.trade_date.to_numpy(str),w.close),index=w.trade_date.to_numpy(str)).reindex(p.dates).fillna(True).to_numpy(bool);p.name='台股';p.lo,p.hi=('2001','2011') if tag=='old' else ('2011','2099');return p
    if what=='final':
        # 含下市公司的正式數字：B80 四種停利、寬停損與 H2
        from book_b80 import apply,WIDE
        from book_delisted import names as gone_names
        flat=lambda v,L:np.full(L,v,'float32');K={'建議版':(EASY,960),'高報酬版':((flat(.5,960),flat(.3,960)),960),'固定 +30%':((flat(.3,480),flat(.2,480)),480),'固定 +20%':((flat(.2,480),flat(.2,480)),480)};tag=sys.argv[2];p=full(tag);out=[];nm=pd.read_csv(cache/'long_members.csv');nm=dict(zip(nm.stock_id.astype(str),nm['name']));nm={**{k:v[1] for k,v in gone_names().items()},**nm};code=p.codes.astype(str)
        for v,(G,L) in K.items():i,t=trades(p,L);x=go(p,i,t,G,L);out.append(x.assign(做法=v,i=i,t=t))
        i,t=trades(p,960,free=True)
        for v,k in (('寬停損',WIDE),('H2',dict(R=.15,K=1,S=0,goal='遞減30→10',L=960))):out.append(apply(p,i,t,**k).assign(做法=v,i=i,t=t,how=0))
        z=pd.concat(out,ignore_index=True);z['date']=p.dates[z.t];z['e']=label(p,z.t.to_numpy());z['code']=code[z.i];z['gone']=z.i>=p.k0;z['L']=z.做法.map({**{a:b[1] for a,b in K.items()},'寬停損':960,'H2':960});live=np.isfinite(p.c);end=np.where(live.any(1),p.n-1-live[:,::-1].argmax(1),0);z['days']=np.minimum(z.days,np.maximum(end[z.i]-z.t,1));z['buy']=p.dates[z.t+1];z['sell']=p.dates[z.t+z.days];z['name']=[nm.get(c,'') for c in z.code];z.to_pickle(cache/f'book_fade_full_{tag}.pkl');print(tag,len(z),round(time.time()-t0),'秒')
    if what=='finalshow':
        z=pd.concat([pd.read_pickle(cache/f'book_fade_full_{k}.pkl') for k in ('old','new')],ignore_index=True);E=['2001–10','2011–15','2016–19','2020 起','2023–24','合計'];o=[]
        for v in ('建議版','高報酬版','固定 +30%','固定 +20%','寬停損','H2'):
            for e in E:
                x=z[(z.做法==v)&((z.e==e)|(e=='合計'))]
                if len(x):l=x.r[x.r<=0];o.append(dict(做法=v,時期=e,筆數=len(x),勝率=(x.r>0).mean()*100,每筆平均=x.r.mean()*100,賺9以上=(x.r>=.09).mean()*100,虧損平均=l.mean()*100,最差=x.r.min()*100,平均天數=x.days.mean(),資金加權=(x.r*x.units).sum()/x.units.sum()*100,下市公司=int(x.gone.sum())))
        t=pd.DataFrame(o);t.to_csv(OUT/'b80_tw_full.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.round(1).to_string(index=False))
        for v,f in (('建議版','b80_fade_trades.csv'),('高報酬版','b80_high_trades.csv')):x=z[z.做法==v].sort_values(['t','i']);x.assign(net_pct=(x.r*100).round(2),reason=[{1:'停利',2:'停損',3:'期滿'}[h] if not (g and h==3 and d<960) else '下市' for h,g,d in zip(x.how,x.gone,x.days)]).rename(columns={'code':'stock_id','date':'signal','days':'sessions'})[['stock_id','name','signal','buy','sell','sessions','units','net_pct','reason']].to_csv(OUT/f,index=False,encoding='utf-8-sig')
        for v in ('建議版','高報酬版'):
            x=z[z.做法==v];g=x.groupby(x.date.str[:4]).r.agg(筆數='size',勝率=lambda q:(q>0).mean()*100,每筆平均=lambda q:q.mean()*100);print(v,'逐年勝率',' '.join(f'{a[2:]}:{b:.0f}' for a,b in g.勝率.items()),'｜低於 80%',g[g.勝率<80].round(0).reset_index().values.tolist());y=x[x.gone];print(v,'下市公司',len(y),'筆，勝率',round((y.r>0).mean()*100,1),'平均',round(y.r.mean()*100,1),'最差',y.sort_values('r')[['code','name','date','r']].head(4).values.tolist())
    flat=lambda v,L=960:np.full(L,v,'float32');TWO={'建議版':EASY,'高報酬版':(flat(.5),flat(.3))}
    if what=='recent':
        # 2023 年起進場，走到資料最後一天為止，未結束者以最後收盤計算
        p=full('new');R=calm_at(p,month_ends(p),10);rows=[];last=np.where(np.isfinite(p.c).any(1),p.n-1-np.isfinite(p.c)[:,::-1].argmax(1),0)
        for t in sorted(R):
            if p.dates[t]<'2023' or not p.buy[t]:continue
            i=np.array(R[t]);n=min(960,p.n-1-t);i=i[np.isfinite(p.o[i,t+1])];M=p.paths(i,np.full(len(i),t),n);al,we=p.allow[None,t+1:t+1+n],week_end(p.dates)[None,t+1:t+1+n];q=legs(M,np.repeat(al,len(i),0),np.repeat(we,len(i),0))
            for v,G in TWO.items():
                r,d,u,h=settle_curve(M,*q,*G);rows+=[dict(版本=v,進場=p.dates[t][:4],signal=p.dates[t],code=str(p.codes[a]),r=x,days=y,units=w,狀態='下市' if z==3 and a>=p.k0 and last[a]<p.n-20 else {1:'停利',2:'停損',3:'未結束'}[int(z)]) for a,x,y,w,z in zip(i,r,d,u,h)]
        z=pd.DataFrame(rows);z.to_csv(OUT/'b80_fade_recent.csv',index=False,encoding='utf-8-sig',float_format='%.4f');z['年']=z.進場;y=pd.concat([z,z[z.進場<'2025'].assign(年='2023–24')]);print(y.groupby(['版本','年']).apply(lambda v:pd.Series(dict(筆數=len(v),停利=(v.狀態=='停利').sum(),停損=(v.狀態=='停損').sum(),下市=(v.狀態=='下市').sum(),未結束=(v.狀態=='未結束').sum(),未結束平均=v.r[v.狀態=='未結束'].mean()*100,目前勝率=(v.r>0).mean()*100,目前平均=v.r.mean()*100,最差=v.r.min()*100)),include_groups=False).round(1).to_string())
    if what=='finalrandom':
        # 含下市公司的隨機對照，同一天 30 檔
        p=full(sys.argv[2]);rng=np.random.default_rng(11);I=[];Q=[];out=[]
        for d in [d for d in month_ends(p) if d>=249 and d+961<p.n and p.lo<=p.dates[d]<p.hi and p.buy[d]]:
            ok=np.flatnonzero(p.ok[:,d]&p.can[:,d+1])
            if len(ok)>=20:c=rng.choice(ok,min(30,len(ok)),replace=False);I.append(c);Q+=[d]*len(c)
        a=np.concatenate(I);b=np.array(Q);g=p.entry(a,b,960);a,b=a[g],b[g]
        for v,G in TWO.items():out.append(go(p,a,b,G).assign(做法=v,e=label(p,b)))
        pd.concat(out).to_pickle(cache/f'book_fade_fullrandom_{p.tag}.pkl')
    if what=='randomshow':
        z=pd.concat([pd.read_pickle(cache/f'book_fade_fullrandom_{k}.pkl') for k in ('old','new')]);z=pd.concat([z,z.assign(e='合計')]);t=z.groupby(['做法','e']).r.agg(筆數='size',勝率=lambda v:(v>0).mean()*100,每筆平均=lambda v:v.mean()*100).reset_index();print(t.round(1).to_string(index=False));t.to_csv(OUT/'b80_tw_random.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
    if what=='account':
        # 含下市公司的 20 檔帳戶，四個起始月。加碼的錢全額保留
        p=full(sys.argv[2]);tag=p.tag;rank=ranking(p,'2010-12' if tag=='new' else '2000-12','2099' if tag=='new' else '2011');use={t:(v[:50] if p.buy[t] else []) for t,v in rank.items()};rows=[]
        for v,G in TWO.items():
            for t in sorted(rank)[:12:3]:
                nav,T,O,u=simulate(p,use,t,p.n-1,.15,2,.30,G[1],960,slots=20,weekly='week',g0=G[0]);rows.append(dict(期間=tag,做法=v,起始=p.dates[t][:7],**line(nav,T,O,u,p.dates)))
                if t==min(rank):q=T[(T.t+961<p.n)&~T.skip];x=go(p,q.i.to_numpy(),q.t.to_numpy(),G);print(tag,v,'帳戶與逐筆函式比對',len(q),'筆，不同',int(((np.abs(x.r.to_numpy()-q.r.to_numpy())>1e-4)|(x.days.to_numpy()!=q.days.to_numpy())).sum()))
        t=pd.DataFrame(rows);t.to_csv(OUT/f'b80_fade_account_{tag}.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.groupby('做法',sort=False)[['年化','最大回撤','已結束','勝率','每筆','最差','天數','未平倉','平均投入']].mean().round(1).to_string())
