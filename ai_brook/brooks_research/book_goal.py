"""第十三階段：目標至少等於風險。沒有加碼與加碼後用不同的停利目標。

用法：python book_goal.py test | run old | run new | run us（可同時執行）| show
"""
import sys,time
from book_robust import *
G0=(.15,.20,.25,.30,.35,.40,.50);G1=(.15,.20,.25,.30);LS=(480,720,960);HOLDS=[(a,b,L) for L in LS for a in G0 for b in G1]
def legs(M,allow,last,R=.15,K=2,S=.30):
    """加碼日與停損日，和停利目標無關，因此只算一次。週最後交易日收盤低於停損價，下一個有交易的日子開盤賣。"""
    h,l,o,c=M;N,L=c.shape;far=L+9;day=np.arange(L)[None];first=lambda m:np.where(m.any(1),m.argmax(1),far);live=np.isfinite(l);ka=first((l<=(1-R)*(1+EPS))&allow);kc=first(live&(c<=(1-S)*(1+EPS))&last);nx=np.where(kc<far,kc+1,far);after=np.where(day>=nx[:,None],np.where(live,day,far),far).min(axis=1);kx=np.where(kc<far,np.where(after<far,after,L-1),far);ka=np.where(ka>=kx,far,ka);m=np.minimum(ka,L-1);p2=np.where(ka<far,np.minimum(o[np.arange(N),m],1-R),1.);return ka,kx,np.where(ka<far,(1+K)/(1+K/p2),1.)
def settle(M,ka,kx,avg,g0,g1,K=2):
    """g0 為沒有加碼時相對首筆買價的目標，g1 為加碼後相對平均成本的目標。加碼當天不停利。"""
    h,l,o,c=M;N,L=c.shape;far=L+9;r=np.arange(N);day=np.arange(L)[None];first=lambda m:np.where(m.any(1),m.argmax(1),far);goal=np.where(day>ka[:,None],avg[:,None]*(1+g1),1+g0);kt=first((h>=goal*(1-EPS))&(day!=ka[:,None]));won=(kt<kx)&(kt<far);lost=~won&(kx<far);j=np.where(won,kt,np.where(lost,kx,L-1));px=c[r,j].copy();a=goal[r,j];px=np.where(won,np.where(j==ka+1,np.maximum(a,o[r,j]),a),px);px=np.where(lost&np.isfinite(o[r,j]),o[r,j],px);got=ka<=j;return COST(px/np.where(got,avg,1.)),j+1,np.where(got,1+K,1),np.where(won,1,np.where(lost,2,3))
def windows(p,t,L):
    va=np.lib.stride_tricks.sliding_window_view(np.r_[p.allow,np.ones(L,bool)],L);vw=np.lib.stride_tricks.sliding_window_view(np.r_[week_end(p.dates),np.zeros(L,bool)],L);return va[t+1],vw[t+1]
def trades(p,L,k=10,free=False):
    """每月底前 k 檔，符合 B80 大盤條件且有完整 L 日資料。free 為真時不看大盤條件。"""
    R=calm_at(p,month_ends(p),k);T=[t for t in R if p.lo<=p.dates[t]<p.hi and t+L+1<p.n and (free or p.buy[t])];i=np.concatenate([R[t] for t in T]);t=np.repeat(T,[len(R[q]) for q in T]);g=p.entry(i,t,L);return i[g],t[g]
def one(tag):return next(p for p in panels() if p.tag==tag)
if __name__=='__main__':
    table();t0=time.time()
    if sys.argv[1]=='test':
        p=one('old');i,t=trades(p,480);w=np.random.default_rng(3).choice(len(i),400,replace=False);i,t=i[w],t[w];M=p.paths(i,t,480);al,we=windows(p,t,480);q=legs(M,al,we);a=settle(M,*q,.20,.20);b=plan_stop(M,al,we,.15,2,.30,GOALS['20%'],'week');print('與 plan_stop 相同',bool(np.allclose(a[0],b[0],atol=1e-6)&(a[1]==b[1]).all()&(a[2]==b[2]).all()))
        def slow(h,l,o,c,al,we,g0,g1):
            e=1e-7;avg=1.;add=None;due=False;g=g0
            for j in range(len(c)):
                live=np.isfinite(l[j])
                if live and due:return COST(o[j]/avg),j+1
                if live and add is None and al[j] and l[j]<=.85*(1+e):x=min(o[j],.85);avg=3/(1+2/x);add=j;g=g1
                if live and add!=j and h[j]>=avg*(1+g)*(1-e):x=avg*(1+g);return COST((max(x,o[j]) if add is not None and add==j-1 else x)/avg),j+1
                due|=bool(live and c[j]<=.70*(1+e) and we[j])
            return COST(c[-1]/avg),len(c)
        for g0,g1 in ((.3,.2),(.5,.15),(.25,.3)):
            a=settle(M,*q,g0,g1);x=[slow(*(v[k].astype(float) for v in M),al[k],we[k],g0,g1) for k in range(len(i))];print(g0,g1,'逐日比對',len(i),'不同',sum(abs(u-v)>2e-4 or d!=y for (u,d),v,y in zip(x,a[0],a[1])))
    if sys.argv[1]=='run':
        p=one(sys.argv[2]);out=[]
        for L in LS:
            i,t=trades(p,L);acc={}
            for k in range(0,len(i),1500):
                w=slice(k,k+1500);M=p.paths(i[w],t[w],L);q=legs(M,*windows(p,t[w],L))
                for a in G0:
                    for b in G1:acc.setdefault((a,b),[]).append(settle(M,*q,a,b))
            for (a,b),v in acc.items():x=pd.DataFrame(dict(zip(('r','days','units','how'),(np.concatenate(z) for z in zip(*v)))));x['g0']=a;x['g1']=b;x['L']=L;x['e']=label(p,t);x['date']=p.dates[t];x['i']=i;x['市場']=p.name;out.append(x)
        pd.concat(out,ignore_index=True).to_pickle(cache/f'book_goal_{p.tag}.pkl');print(p.tag,round(time.time()-t0),'秒')
    if sys.argv[1]=='show':
        E=['2001–10','2011–15','2016–19','2020 起','2023–24','美 85–94','美 95–02','美 03–09','美 10–16','美 17–24'];z=pd.concat([pd.read_pickle(cache/f'book_goal_{k}.pkl') for k in ('old','new','us')],ignore_index=True);key=['g0','g1','L'];z['w']=z.r>0;z['big']=z.r>=.09
        g=z.groupby([*key,'e']).agg(n=('r','size'),w=('w','mean'),m=('r','mean')).unstack();m=z.groupby([*key,'市場']).agg(n=('r','size'),w=('w','mean'),m=('r','mean'),d=('days','mean'),worst=('r','min'),big=('big','mean')).unstack();dev=['2011–15','2016–19'];f=lambda k:f"未加碼 +{k[0]*100:.0f}%、加碼後 +{k[1]*100:.0f}%、{k[2]} 日"
        def line(k):
            r=g.loc[k];s=m.loc[k];return dict(設定=f(k),**{e:(f"{r[('w',e)]*100:.0f}/{r[('m',e)]*100:+.1f}" if r[('n',e)]>=60 else '—') for e in E},**{b:f"{s[('w',b)]*100:.1f}/{s[('m',b)]*100:+.1f}" for b in ('台股','美股')},台股天數=round(s[('d','台股')]),台股每年=round(s[('m','台股')]*100/s[('d','台股')]*250,1),美股每年=round(s[('m','美股')]*100/s[('d','美股')]*250,1),台股賺9以上=round(s[('big','台股')]*100,1))
        ok=(g['w'][dev]>=.8).all(axis=1);rank=g['m'][dev].mean(axis=1)[ok].sort_values(ascending=False);print('挑選期兩段勝率都達 80%',int(ok.sum()),'/',len(ok));best=rank.index[0];print('被選中',f(best));base=(.2,.2,480);main=(.3,.2,480);show=[base,main,(.3,.2,720),(.3,.2,960),best,*[k for k in rank.index[1:6]]];print(pd.DataFrame([line(k) for k in dict.fromkeys(show)]).to_string(index=False))
        def passed(k):
            r=g.loc[k];have=[e for e in E if r[('n',e)]>=60];return all(r[('w',e)]>=.8 for e in have) and all(m.loc[k][('m',b)]-m.loc[(.2,.2,k[2])][('m',b)]>=.02 for b in ('台股','美股'))
        print('達到驗證標準的組合',[f(k) for k in g.index if passed(k)]);t=pd.DataFrame([dict(**line(k),達標=passed(k)) for k in g.index]);t.to_csv(OUT/'b80_goal.csv',index=False,encoding='utf-8-sig')
        for L in LS:
            print(f'\n最長 {L} 日，十段中最低勝率／台股每筆／美股每筆');q={}
            for a in G0:q[f'未加碼 +{a*100:.0f}%']={f'加碼後 +{b*100:.0f}%':f"{min(g.loc[(a,b,L)][('w',e)] for e in E if g.loc[(a,b,L)][('n',e)]>=60)*100:.0f}/{m.loc[(a,b,L)][('m','台股')]*100:.1f}/{m.loc[(a,b,L)][('m','美股')]*100:.1f}" for b in G1}
            print(pd.DataFrame(q).T.to_string())
    MAIN=[(.2,.2,480),(.3,.2,480),(.5,.2,480),(.5,.3,960)]
    if sys.argv[1]=='control':
        # 同一天從合格股票隨機抽 30 檔，規則完全相同
        p=one(sys.argv[2]);rng=np.random.default_rng(11);out=[]
        for L in (480,960):
            T=[t for t in month_ends(p) if t>=249 and t+L+1<p.n and p.lo<=p.dates[t]<p.hi and p.buy[t]];I=[];Q=[]
            for t in T:
                ok=np.flatnonzero(p.ok[:,t]&p.can[:,t+1])
                if len(ok)>=20:x=rng.choice(ok,min(30,len(ok)),replace=False);I.append(x);Q+=[t]*len(x)
            i=np.concatenate(I);t=np.array(Q);g=p.entry(i,t,L);i,t=i[g],t[g];acc={}
            for k in range(0,len(i),1500):
                w=slice(k,k+1500);M=p.paths(i[w],t[w],L);q=legs(M,*windows(p,t[w],L))
                for a,b,l in MAIN:
                    if l==L:acc.setdefault((a,b,l),[]).append(settle(M,*q,a,b))
            for (a,b,l),v in acc.items():x=pd.DataFrame(dict(zip(('r','days','units','how'),(np.concatenate(z) for z in zip(*v)))));x['g0']=a;x['g1']=b;x['L']=l;x['e']=label(p,t);x['市場']=p.name;out.append(x)
        pd.concat(out,ignore_index=True).to_pickle(cache/f'book_goal_random_{p.tag}.pkl');print(p.tag,round(time.time()-t0),'秒')
    if sys.argv[1]=='index':
        # 同樣的大盤條件與買賣規則，標的換成大盤。大盤只有收盤價、不含息，0050 含息
        from goal_h2_etf import etf
        from book_us import crash
        s=pd.read_csv(cache/'index_1997.csv');v=s.close.to_numpy(float);tw=pd.Series(can_buy(s.trade_date.to_numpy(str),s.close),index=s.trade_date);lev=pd.Series(~crash(v),index=s.trade_date);q=etf('0050');u=Panel('us');U=np.asarray(u.index,float);rows=[]
        for nm,days,(o,h,l,c),buy,al in (('台股加權，不含息',s.trade_date.to_numpy(str),(np.r_[np.nan,v[:-1]],v,v,v),tw.to_numpy(bool),lev.to_numpy(bool)),('0050 含息',q.d.to_numpy(str),tuple(q[k].to_numpy(float) for k in 'ohlc'),tw.reindex(q.d).ffill().fillna(True).to_numpy(bool),lev.reindex(q.d).ffill().fillna(True).to_numpy(bool)),('標普 500，不含息',u.dates,(np.r_[np.nan,U[:-1]],U,U,U),can_buy(u.dates,U),~crash(U))):
            n=len(days);m=pd.Series(days).str[:7];we=week_end(days)
            for a,b,L in MAIN:
                for t in np.flatnonzero(m.ne(m.shift(-1))):
                    if t+L+1>=n or not buy[t] or t<249:continue
                    w=slice(t+1,t+L+1);e=c[t] if '不含息' in nm else o[t+1];M=tuple(x[None,w].astype('float32')/e for x in (h,l,o,c));z=legs(M,al[None,w],we[None,w]);r,d,k,how=settle(M,*z,a,b);rows.append(dict(標的=nm,g0=a,g1=b,L=L,date=days[t],r=r[0],days=d[0],units=k[0],how=how[0]))
        t=pd.DataFrame(rows);t.to_csv(OUT/'b80_goal_index.csv',index=False,encoding='utf-8-sig',float_format='%.4f');print(t.groupby(['標的','g0','g1','L']).agg(月份=('r','size'),勝率=('r',lambda v:(v>0).mean()*100),每筆=('r',lambda v:v.mean()*100),最差=('r',lambda v:v.min()*100),天數=('days','mean')).round(1).to_string())
    if sys.argv[1]=='account':
        # 20 個名額，每檔 5% 預算，四個起始月。part 用來分開平行執行
        tag,part=sys.argv[2],int(sys.argv[3]);p=one(tag);rank=ranking(p,'2010-12' if tag=='new' else '2000-12','2099' if tag=='new' else '2011');use={t:(v[:50] if p.buy[t] else []) for t,v in rank.items()};A=[(.2,.2,480,20),(.3,.2,480,20),(.5,.2,480,20),(.5,.3,960,20),(.5,.3,960,40),(.3,.2,480,40)];rows=[]
        for a,b,L,n in A[part::3]:
            for t in sorted(rank)[:12:3]:
                nav,T,O,u=simulate(p,use,t,p.n-1,.15,2,.30,np.full(L,b),L,slots=n,weekly='week',g0=np.full(L,a));rows.append(dict(期間=tag,g0=a,g1=b,L=L,名額=n,起始=p.dates[t][:7],**line(nav,T,O,u,p.dates)))
        pd.DataFrame(rows).to_pickle(cache/f'book_goal_acc_{tag}_{part}.pkl');print(tag,part,round(time.time()-t0),'秒')
    if sys.argv[1]=='accshow':
        t=pd.concat([pd.read_pickle(f) for f in sorted(cache.glob('book_goal_acc_*_*.pkl'))]);t.to_csv(OUT/'b80_goal_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(t.groupby(['期間','名額','L','g0','g1'])[['年化','最大回撤','已結束','勝率','每筆','虧損平均','最差','天數','未平倉','平均投入']].mean().round(1).to_string());print(t[t.期間.isin(['new','old'])].pivot_table(index=['期間','名額','L','g0','g1'],columns='起始',values='年化').round(1).to_string())
    HIGH=(.5,.3,960);MID=(.3,.2,480);BASE=(.2,.2,480);NAME={BASE:'高勝率版 +20%',MID:'建議版 +30%',HIGH:'高報酬版 +50%'}
    def play_(p,i,t,k):
        a,b,L=k;v=[]
        for s in range(0,len(i),1500):w=slice(s,s+1500);M=p.paths(i[w],t[w],L);v.append(settle(M,*legs(M,*windows(p,t[w],L)),a,b))
        return pd.DataFrame(dict(zip(('r','days','units','how'),(np.concatenate(z) for z in zip(*v)))))
    say=lambda x:f"{len(x)} 筆 {(x.r>0).mean()*100:.1f}%/{x.r.mean()*100:+.1f}%" if len(x) else '—'
    if sys.argv[1]=='clean':
        # 相同選股，用修正假漲跌前後的股價各算一次
        from book_clean import clean
        tag=sys.argv[2];a=one(tag);b=clean(Panel(tag));b.allow,b.buy=a.allow,a.buy
        for k in (BASE,MID,HIGH):
            i,t=trades(a,k[2]);x,y=play_(a,i,t,k),play_(b,i,t,k);e=label(a,t);print(tag,NAME[k],'結果改變',int((np.abs(x.r-y.r)>1e-4).sum()),'｜',' ｜ '.join(f"{q} 前 {say(x[e==q])}，後 {say(y[e==q])}" for q in dict.fromkeys(e)))
    if sys.argv[1]=='y2000':
        # 2000 年泡沫頂點，6 至 12 月底進場。股價從 2000-01-04 開始，最高收盤改用 100 至 250 日
        p=one('old');r=np.full_like(p.last,np.nan);r[:,1:]=p.last[:,1:]/p.last[:,:-1]-1;I=[];Q=[]
        for t in month_ends(p)[5:12]:
            i=np.flatnonzero((np.isfinite(p.c[:,t-99:t+1]).sum(axis=1)>=95)&(p.amount[:,t]>=2e7)&(np.nanmax(np.abs(r[:,t-59:t+1]),axis=1)<=.105)&p.can[:,t+1]);s=pd.Series(-np.nanstd(r[i][:,t-59:t+1],axis=1)).rank(pct=True)+pd.Series(p.last[i,t]/np.nanmax(p.last[i][:,max(0,t-249):t+1],axis=1)).rank(pct=True);o=i[np.argsort(-s.to_numpy(),kind='stable')[:10]];I+=list(o);Q+=[t]*len(o)
        i,t=np.array(I),np.array(Q);print('大盤條件允許買進',{p.dates[k][:7]:bool(p.buy[k]) for k in sorted(set(Q))})
        for k in (BASE,MID,HIGH):x=play_(p,i,t,k);print(NAME[k],say(x),'最差',round(x.r.min()*100,1),'逐月勝率',{p.dates[q][:7]:round((x.r[t==q]>0).mean()*100) for q in sorted(set(Q))})
    if sys.argv[1]=='years':
        z=pd.concat([pd.read_pickle(cache/f'book_goal_{k}.pkl') for k in ('old','new','us')],ignore_index=True);o=[]
        for k in (BASE,MID,HIGH):
            x=z[(z.g0==k[0])&(z.g1==k[1])&(z.L==k[2])];g=x.groupby(['市場',x.date.str[:4]]).r.agg(筆數='size',勝率=lambda v:(v>0).mean()*100,每筆平均=lambda v:v.mean()*100).reset_index().rename(columns={'date':'年'});g['版本']=NAME[k];o.append(g)
            for m,v in g.groupby('市場'):print(NAME[k],m,'逐年勝率',' '.join(f'{a[2:]}:{b:.0f}' for a,b in zip(v.年,v.勝率)),'｜低於 80%',v[v.勝率<80][['年','筆數','勝率','每筆平均']].round(0).values.tolist())
        pd.concat(o).to_csv(OUT/'b80_goal_by_year.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
    if sys.argv[1]=='recent':
        # 2023 年起進場、期限還沒走完的交易，未結束者以最後收盤計算
        p=one('new');R=calm_at(p,month_ends(p),10);rows=[]
        for k in (BASE,MID,HIGH):
            a,b,L=k
            for t in sorted(R):
                if not ('2023'<=p.dates[t]) or not p.buy[t]:continue
                i=np.array(R[t]);n=min(L,p.n-1-t);i=i[np.isfinite(p.o[i,t+1])];M=p.paths(i,np.full(len(i),t),n);al,we=p.allow[None,t+1:t+1+n],week_end(p.dates)[None,t+1:t+1+n];q=legs(M,np.repeat(al,len(i),0),np.repeat(we,len(i),0));r,d,u,h=settle(M,*q,a,b);rows+=[dict(版本=NAME[k],進場=p.dates[t][:4],signal=p.dates[t],code=str(p.codes[j]),r=x,days=y,units=v,狀態={1:'停利',2:'停損',3:'期滿' if n==L else '未結束'}[int(w)]) for j,x,y,v,w in zip(i,r,d,u,h)]
        z=pd.DataFrame(rows);z.to_csv(OUT/'b80_goal_recent.csv',index=False,encoding='utf-8-sig',float_format='%.4f');print(z.groupby(['版本','進場']).apply(lambda v:pd.Series(dict(筆數=len(v),停利=(v.狀態=='停利').sum(),停損=(v.狀態=='停損').sum(),期滿=(v.狀態=='期滿').sum(),未結束=(v.狀態=='未結束').sum(),已結束勝率=(v.r[v.狀態!='未結束']>0).mean()*100,已結束平均=v.r[v.狀態!='未結束'].mean()*100,未結束平均=v.r[v.狀態=='未結束'].mean()*100,未結束賺錢=(v.r[v.狀態=='未結束']>0).mean()*100,目前全部勝率=(v.r>0).mean()*100,目前全部平均=v.r.mean()*100)),include_groups=False).round(1).to_string())
    if sys.argv[1]=='agree':
        # 帳戶裡的每一筆交易，和逐筆函式重算比對
        p=one(sys.argv[2]);tag=p.tag;rank=ranking(p,'2010-12' if tag=='new' else '2000-12','2099' if tag=='new' else '2011');use={t:(v[:50] if p.buy[t] else []) for t,v in rank.items()}
        for k in (MID,HIGH):a,b,L=k;_,T,_,_=simulate(p,use,min(rank),p.n-1,.15,2,.30,np.full(L,b),L,slots=20,weekly='week',g0=np.full(L,a));T=T[(T.t+L+1<p.n)&~T.skip];x=play_(p,T.i.to_numpy(),T.t.to_numpy(),k);bad=(np.abs(x.r.to_numpy()-T.r.to_numpy())>1e-4)|(x.days.to_numpy()!=T.days.to_numpy())|(x.units.to_numpy()!=T.units.to_numpy());print(tag,NAME[k],'比對',len(T),'筆，不同',int(bad.sum()))
    if sys.argv[1]=='boot':
        # 同一年進場的交易會一起漲跌，因此以進場年份為單位重抽 5,000 次
        z=pd.concat([pd.read_pickle(cache/f'book_goal_{k}.pkl') for k in ('old','new','us')],ignore_index=True);rng=np.random.default_rng(5);o=[]
        for k in (BASE,MID,HIGH):
            x=z[(z.g0==k[0])&(z.g1==k[1])&(z.L==k[2])]
            for m,v in x.groupby('市場'):
                g=v.groupby(v.date.str[:4]).r.agg(n='size',w=lambda q:(q>0).sum(),s='sum');q=rng.integers(0,len(g),(5000,len(g)));n,w,s=(g[c].to_numpy(float)[q].sum(1) for c in ('n','w','s'));o.append(dict(版本=NAME[k],市場=m,筆數=len(v),進場年份=len(g),勝率=(v.r>0).mean()*100,勝率低=np.quantile(w/n,.05)*100,勝率高=np.quantile(w/n,.95)*100,每筆=v.r.mean()*100,每筆低=np.quantile(s/n,.05)*100,每筆高=np.quantile(s/n,.95)*100,低於八成機率=(w/n<.8).mean()*100))
        t=pd.DataFrame(o);print(t.round(1).to_string(index=False));t.to_csv(OUT/'b80_goal_boot.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
    if sys.argv[1]=='ledger':
        # 每月前 10 檔的逐筆明細，並用資料庫原始價格另外寫的逐日程式抽樣重算
        from goal_snapshot import pull
        from goal_steps import dips
        names=pd.read_csv(cache/'long_members.csv');names=dict(zip(names.stock_id.astype(str),names['name']))
        for k,f in ((MID,'b80_mid_trades.csv'),(HIGH,'b80_high_trades.csv')):
            a,b,L=k;out=[]
            for tag in ('old','new'):
                p=one(tag);i,t=trades(p,L);x=play_(p,i,t,k);c=p.codes[i].astype(str);out.append(pd.DataFrame(dict(stock_id=c,name=[names.get(v,'') for v in c],signal=p.dates[t],buy=p.dates[t+1],sell=p.dates[t+x.days.to_numpy()],sessions=x.days,units=x.units,net_pct=(x.r*100).round(2),reason=x.how.map({1:'停利',2:'停損',3:'期滿'}))))
                if tag=='new':
                    w=np.random.default_rng(8).choice(len(i),120,replace=False);ids=sorted(set(c[w]));q=pull("select stock_id,trade_date::text d,open::float8 o,high::float8 h,low::float8 l,close::float8 c,adj_factor::float8 f from price_daily where stock_id in ("+','.join(f"'{v}'" for v in ids)+") and close>0 and open>0 and trade_date>='2011-01-01' order by 1,2");q['stock_id']=q.stock_id.astype(str);bad=0;worst=0
                    for j in w:
                        y=q[q.stock_id==c[j]].set_index('d');days=p.dates[t[j]+1:t[j]+L+1];z=(y[['o','h','l','c']].mul(y.f,axis=0)).reindex(days);e=z.o.iloc[0];al=dips(days)>0;we=week_end(np.concatenate([days,['2099-01-01']]))[:-1];avg=1.;add=None;due=False;g=a;last=1.;got=None
                        for n,(u,h_,l_,c_) in enumerate(z.to_numpy()/e):
                            live=np.isfinite(c_)
                            if live:
                                last=c_
                                if due:got=(u/avg,n+1);break
                                if add is None and al[n] and l_<=.85*(1+1e-6):v=min(u,.85);avg=3/(1+2/v);add=n;g=b
                                if add!=n and h_>=avg*(1+g)*(1-1e-6):v=avg*(1+g);got=((max(v,u) if add is not None and add==n-1 else v)/avg,n+1);break
                                due|=we[n] and c_<=.70*(1+1e-6)
                        r=COST((got or (last/avg,L))[0]);gap=abs(r-x.r.iloc[j]);worst=max(worst,gap);bad+=(gap>.002)|((got or (0,L))[1]!=x.days.iloc[j])
                    print(NAME[k],'用資料庫重算',len(w),'筆，不同',int(bad),'最大差距',round(worst*100,3),'個百分點')
            pd.concat(out).to_csv(OUT/f,index=False,encoding='utf-8-sig')
    if sys.argv[1]=='locked':
        # 停損當天整天鎖在跌停（最高＝最低，且比前一日收盤低 6.5% 或 9.5% 以上）就賣不掉，延到第一個沒有鎖死的交易日開盤
        rows=[]
        for tag in ('old','new'):
            p=one(tag);prev=np.full_like(p.last,np.nan);prev[:,1:]=p.last[:,:-1];lim=np.where(p.dates>='2015-06-01',.095,.065);dead=(p.h==p.l)&(p.o/prev-1<=-lim[None]);dead|=~np.isfinite(p.c)
            for k in (BASE,MID,HIGH):
                i,t=trades(p,k[2]);x=play_(p,i,t,k);r=x.r.to_numpy().copy();d=t+x.days.to_numpy();s=np.flatnonzero(x.how==2);moved=0
                for j in s:
                    a=i[j];q=d[j]
                    if not dead[a,q]:continue
                    e=p.o[a,t[j]+1];w=np.flatnonzero(~dead[a,q:]);z=q+(w[0] if len(w) else 0);r[j]=(1+x.r[j]+.006)*(p.o[a,z]/p.o[a,q])-1.006;moved+=1
                rows.append(pd.DataFrame(dict(版本=NAME[k],r0=x.r,r=r,stop=x.how==2,moved=np.isin(np.arange(len(x)),s)&(r!=x.r.to_numpy()),e=label(p,t),code=p.codes[i].astype(str),date=p.dates[t])))
        z=pd.concat(rows,ignore_index=True)
        for (n,e),v in [*z.groupby(['版本','e'],sort=False),*[((n,'合計'),v) for n,v in z.groupby('版本',sort=False)]]:print(n,e,'筆數',len(v),'停損',int(v.stop.sum()),'賣不掉而延後',int(v.moved.sum()),f'｜原本 {(v.r0>0).mean()*100:.1f}%/{v.r0.mean()*100:+.2f}%，延後 {(v.r>0).mean()*100:.1f}%/{v.r.mean()*100:+.2f}%','最差',round(v.r0.min()*100,1),'→',round(v.r.min()*100,1))
        w=z[z.moved].sort_values('r');print(w[w.版本=='建議版 +30%' if (z.版本=='建議版 +30%').any() else w.版本==NAME[MID]].drop(columns=['stop','moved']).head(12).to_string(index=False))
