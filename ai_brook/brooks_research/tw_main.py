"""第八十七階段：S1 只買電子，或跟著主流族群走。規則見 goal80/protocol.md 的亥之八十七。

用法：python tw_main.py run 台股90|台股old|台股new | show
"""
import sys
MAI=sys.argv[1:];sys.argv=['x.py','_']
from tw_basket import *
OUT=Path(__file__).resolve().parent/'goal80';WHO={'甲':'全部，現行 S1','乙':'只選電子','丙':'主流族群（120 日）','丙60':'主流族群（60 日）','丙250':'主流族群（250 日）','丁電子':'隨機電子','丁全部':'隨機全部'};LEAVE={'現行':None,'10%':(.10,MAX),'10%／120日':(.10,120),'10%／60日':(.10,60)};E4_=['1993–2000','2001–2010','2011–2015','2016 以後'];ERAS4=lambda m:E4_[0] if m<'2001' else E4_[1] if m<'2011' else E4_[2] if m<'2016' else E4_[3]
def leave9(B,O,k):
    if LEAVE[k] is None:g=np.resize(G44,len(B));g[MAX:]=9;return leave5(B,O,B>=(1+g)*(1-EPS))
    x,N=LEAVE[k]
    if N==MAX:return leave5(B,O,COST(B)>=x)
    c=COST(B);h=np.flatnonzero(c[:N]>=x);d=int(h[0])+1 if len(h) else N;return (1+c[:d],1+COST(O[d]),d+1) if d<len(O) else (1+c,1+c[-1],0)
def strength(p,a,e,t):
    """電子與非電子近 60、120、250 日漲幅平均的差距，正數代表電子較強。"""
    c=p.last[a];return {w:float(np.nanmean((c[:,t]/c[:,t-w]-1)[e])-np.nanmean((c[:,t]/c[:,t-w]-1)[~e])) if e.any() and (~e).any() else np.nan for w in (60,120,250)}
def names(p,g,t):
    """月底 t 的四種名單。電子不到 20 檔時沒有 (乙)，(丙) 改從非電子選。"""
    a=np.flatnonzero(p.ok[:,t]&p.can[:,t+1]) if t+1<p.n else np.flatnonzero(p.ok[:,t]);w=p.last[a][:,t-60:t+1];vol=np.nanstd(w[:,1:]/w[:,:-1]-1,axis=1);near=p.last[a,t]/np.nanmax(p.last[a][:,t-249:t+1],axis=1);e=np.isin(g[a],['半導體','其他電子']);S=strength(p,a,e,t)
    def top(m):
        q=np.flatnonzero(m)
        if len(q)<20:return None
        s=pd.Series(-vol[q]).rank(pct=True).to_numpy()+pd.Series(near[q]).rank(pct=True).to_numpy();return a[q[np.argsort(-s,kind='stable')[:20 if len(q)>=40 else 10]]]
    o={'甲':top(np.ones(len(a),bool)),'乙':top(e)}
    for w,k in ((120,'丙'),(60,'丙60'),(250,'丙250')):o[k]=o['乙'] if S[w]>0 and o['乙'] is not None else top(~e)
    return o,a,e,S
def run10(nm):
    p=panel(nm);n=p.n;g=groups(p.codes);z=pd.read_pickle(cache/f'bar_state_{S20.index(nm)}.pkl');mo=np.array([d[:7] for d in p.dates]);me={mo[t]:t for t in range(n)};good=set(z['good']);f=[np.where(np.isfinite(p.o)&np.isfinite(p.c),p.o,p.last),p.last];X={};R=[];rng=np.random.default_rng(87)
    for m,t in me.items():
        if not p.use[t] or t<250 or t+3>=n or m==mo[-1]:continue
        o,a,e,S=names(p,g,t);use={k:v for k,v in o.items() if v is not None};k2=len(o['乙']) if o['乙'] is not None else 0
        for r in range(10):
            use[f'丁全部{r}']=rng.choice(a,min(20,len(a)),replace=False)
            if k2:use[f'丁電子{r}']=rng.choice(a[e],k2,replace=False)
        for who,i in use.items():
            O,B=(x.mean(0) for x in path(p,f,i,t))
            for k in LEAVE:
                v=leave9(B,O,k)
                if len(who)<=4 and not who.startswith('丁'):X.setdefault((who,k),{})[t]=v
                full=t+961<n if LEAVE[k] is None or LEAVE[k][1]==MAX else v[2]>0
                if full:R.append(dict(樣本=nm,月份=m,名單=who[:3] if who.startswith('丁') else who,出場=k,允許=m in good,有電子=k2>0,選電子=S[120]>0 and k2>0,強弱=S[120],r=v[1]-1,日=v[2],深=float(v[0].min()-1)))
    A=[];last=int(np.flatnonzero(p.dates<'2001')[-1]) if nm=='台股90' else n-1
    for s in [t for m,t in me.items() if t>=250 and p.use[t] or m in z['ends'] and t>=250][:12:3]:
        for (who,k),D in X.items():
            nav=np.ones(last-s+1);cash=1.;free=s;cnt=0
            for t in sorted(D):
                if t<free or t<s or t+1>last or mo[t] not in good:continue
                v,w,d=D[t];a=t+1-s;cnt+=1
                if d and t+d<=last:nav[a:a+d-1]=cash*v[:d-1];cash*=w;free=t+d;nav[free-s:]=cash
                else:q=min(len(v),last-t);nav[a:a+q]=cash*v[:q];nav[a+q:]=nav[a+q-1];break
            y=(pd.Timestamp(p.dates[last])-pd.Timestamp(p.dates[s])).days/365.25;a,b=quality(nav,y);A.append(dict(樣本=nm,起始=mo[s],名單=who,出場=k,年化=a,回撤=b,籃數=cnt,年數=y))
    pd.to_pickle((pd.DataFrame(R),pd.DataFrame(A)),cache/f'tw_main_{TW.index(nm)}.pkl');return len(R)
if __name__=='__main__':
    if not MAI:sys.exit(__doc__)
    table();t0=time.time()
    if MAI[0]=='run':
        for nm in MAI[1:]:print(nm,run10(nm),round(time.time()-t0),'秒',flush=True)
    if MAI[0]=='show':
        Z=[pd.read_pickle(cache/f'tw_main_{k}.pkl') for k in range(3)];z=pd.concat([a for a,_ in Z],ignore_index=True);a=pd.concat([b for _,b in Z],ignore_index=True);z['段']=z.月份.map(ERAS4);z.to_csv(OUT/'tw_main.csv',index=False,encoding='utf-8-sig',float_format='%.4f');a.to_csv(OUT/'tw_main_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');N=['甲','乙','丙','丙60','丙250','丁電子','丁全部'];F=lambda q:f'{(q.r>0).mean()*100:.1f}/{q.r.mean()*100:+.1f}' if len(q) else '—';R=[]
        for gate,G in (('允許',z.允許),('不允許',~z.允許),('全部',z.允許|True)):
            for same,H in (('同月份',z.有電子),('全部月份',z.有電子|True)):
                for k in LEAVE:
                    x=z[G&H&(z.出場==k)]
                    for e in [*E4_,'合計']:
                        for w in N:
                            q=x[(x.名單==w)&((x.段==e)|(e=='合計'))]
                            if len(q):R.append(dict(大盤=gate,月份=same,出場=k,段=e,名單=w,籃=q.月份.nunique() if w[0]=='丁' else len(q),勝率=(q.r>0).mean()*100,平均=q.r.mean()*100,最差=q.r.min()*100,日中位=q.日.median(),深中位=q.深.median()*100))
        t=pd.DataFrame(R);t.to_csv(OUT/'tw_main_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
        for gate,same in (('允許','同月份'),('允許','全部月份'),('不允許','同月份')):
            for k in LEAVE:q=t[(t.大盤==gate)&(t.月份==same)&(t.出場==k)].copy();q['格']=[f'{w:.1f}/{m:+.1f} ({n})' for w,m,n in zip(q.勝率,q.平均,q.籃)];print('\n大盤'+gate,same,'出場',k);b=q[q.段=='合計'].set_index('名單')[['最差','日中位','深中位']].round(1);print(q.pivot(index='名單',columns='段',values='格').reindex(N)[[e for e in [*E4_,'合計'] if e in set(q.段)]].join(b).assign(名稱=[WHO[n] for n in N]).to_string())
        g=a.groupby(['出場','名單','樣本'])[['年化','回撤']].mean();print('\n帳戶，允許的月份，年化/回撤')
        for k in LEAVE:x=g.loc[k];d=pd.DataFrame({s:[f"{x.loc[(w,s),'年化']:.1f}/{x.loc[(w,s),'回撤']:.0f}" if (w,s) in x.index else '—' for w in N[:5]] for s in TW},index=N[:5]);d['平均']=[f"{x.loc[w].年化.mean():.1f}/{x.loc[w].回撤.mean():.0f}" for w in N[:5]];print(k);print(d.to_string())
