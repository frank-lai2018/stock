"""第八十六階段：台股分族群的月選整籃。規則見 goal80/protocol.md 的亥之八十六。

用法：python tw_basket.py run 台股90|台股old|台股new | show
"""
import sys
TWB=sys.argv[1:];sys.argv=['x.py','_']
from book_bar5 import *
from tw_group import *
OUT=Path(__file__).resolve().parent/'goal80';TW=['台股90','台股old','台股new'];POOL={'全部':GROUP,'電子':['半導體','其他電子'],'半導體':['半導體'],'傳產':['傳產'],'非電子':['傳產','金融','生技']};PICK={'甲':'平穩＋近高點（S1）','乙':'只看近高點','丙':'半年最強＋近高點'}
LONG={'現行':None,'10%':.10,'15%':.15};SHORT=[(x,N) for N in (60,120) for x in (.05,.08,.10,.15)];EXIT=[*LONG,*[f'{x*100:.0f}%／{N}日' for x,N in SHORT]]
SEG={'台股90':[('驗證一 1993–2000','1993','2001','2001')],'台股old':[('挑選 2001–2010','2000-12','2011','2099')],'台股new':[('挑選 2011–2015','2010-12','2016','2016'),('驗證二 2016 以後','2015-12','2099','2099')]}
def lists(p,g,t):
    """月底 t 每個範圍、每種選法的名單。"""
    a=np.flatnonzero(p.ok[:,t]&p.can[:,t+1]);c=p.last[a][:,t-249:t+1];r=np.full((len(a),60),np.nan,'float32');w=p.last[a][:,t-60:t+1];r=w[:,1:]/w[:,:-1]-1;vol=np.nanstd(r,axis=1);near=c[:,-1]/np.nanmax(c,axis=1);r6=c[:,-1]/c[:,-127]-1;o={}
    for k,G in POOL.items():
        q=np.flatnonzero(np.isin(g[a],G))
        if len(q)<20:continue
        N=20 if len(q)>=40 else 10;rk=lambda v:pd.Series(v[q]).rank(pct=True).to_numpy();s={'甲':rk(-vol)+rk(near),'乙':near[q],'丙':rk(r6)+rk(near)}
        for m,v in s.items():o[k,m]=a[q[np.argsort(-v,kind='stable')[:N]]]
    return o
def out(B,O,k):
    """回傳 每天淨值倍數、賣出倍數、第幾天賣（0 為還沒賣）。"""
    g=np.resize(G44,len(B));g[MAX:]=9;c=COST(B)
    if k in LONG:return leave5(B,O,B>=(1+g)*(1-EPS) if LONG[k] is None else c>=LONG[k])
    x,N=SHORT[EXIT.index(k)-len(LONG)];h=np.flatnonzero(c[:N]>=x);d=int(h[0])+1 if len(h) else N
    return (1+c[:d],1+COST(O[d]),d+1) if d<len(O) else (1+c,1+c[-1],0)
def run9(nm):
    p=panel(nm);n=p.n;g=groups(p.codes);z=pd.read_pickle(cache/f'bar_state_{S20.index(nm)}.pkl');mo=np.array([d[:7] for d in p.dates]);me={mo[t]:t for t in range(n)};good=set(z['good']);f=[np.where(np.isfinite(p.o)&np.isfinite(p.c),p.o,p.last),p.last];X={};R=[];C=[]
    for m,t in me.items():
        if not p.use[t] or t<250 or t+3>=n or mo[t]==mo[-1]:continue
        for key,i in lists(p,g,t).items():
            O,B=(x.mean(0) for x in path(p,f,i,t));r=dict(樣本=nm,月份=m,範圍=key[0],選法=key[1],允許=m in good,檔數=len(i))
            for k in EXIT:
                v=out(B,O,k);X.setdefault((*key,k),{})[t]=v;full=t+961<n if k in LONG else v[2]>0
                if full:r[k]=v[1]-1;r[k+'日']=v[2]
            r['深']=B[:max(v[2],1)].min()-1;R.append(r)
    A=[]
    for lab,lo,hi,stop in SEG[nm]:
        ends=[t for m,t in me.items() if lo<=m and t>=250];last=int(np.flatnonzero(p.dates<stop)[-1])
        for s in ends[:12:3]:
            for (pool,pick,k),D in X.items():
                for gate in (0,1):
                    nav=np.ones(last-s+1);cash=1.;free=s;cnt=0
                    for t in sorted(D):
                        if t<free or t<s or t+1>last or gate and mo[t] not in good:continue
                        v,w,d=D[t];a=t+1-s;cnt+=1
                        if d and t+d<=last:nav[a:a+d-1]=cash*v[:d-1];cash*=w;free=t+d;nav[free-s:]=cash
                        else:q=min(len(v),last-t);nav[a:a+q]=cash*v[:q];nav[a+q:]=nav[a+q-1];break
                    y=(pd.Timestamp(p.dates[last])-pd.Timestamp(p.dates[s])).days/365.25;a,b=quality(nav,y);A.append(dict(段=lab,起始=mo[s],範圍=pool,選法=pick,出場=k,大盤=gate,年化=a,回撤=b,籃數=cnt))
    pd.to_pickle((pd.DataFrame(R),pd.DataFrame(A)),cache/f'tw_basket_{TW.index(nm)}.pkl');return len(R)
if __name__=='__main__':
    if not TWB:sys.exit(__doc__)
    table();t0=time.time()
    if TWB[0]=='run':
        for nm in TWB[1:]:print(nm,run9(nm),round(time.time()-t0),'秒',flush=True)
    if TWB[0]=='show':
        Z=[pd.read_pickle(cache/f'tw_basket_{k}.pkl') for k in range(3)];z=pd.concat([a for a,_ in Z],ignore_index=True);a=pd.concat([b for _,b in Z],ignore_index=True);z['期']=np.where(z.月份<'2001','驗證一',np.where(z.月份<'2016','挑選','驗證二'));a['期']=a.段.str.split(' ').str[0];z.to_csv(OUT/'tw_basket.csv',index=False,encoding='utf-8-sig',float_format='%.4f');T=['挑選','驗證一','驗證二'];R=[]
        for gate in (1,0):
            x=z[z.允許] if gate else z;h=a[a.大盤==gate].groupby(['期','範圍','選法','出場','段'])[['年化','回撤','籃數']].mean().groupby(level=[0,1,2,3]).mean()
            for e in T:
                for pool in POOL:
                    for m in PICK:
                        q=x[(x.期==e)&(x.範圍==pool)&(x.選法==m)]
                        for k in EXIT:
                            v=q[k].dropna() if k in q else pd.Series(dtype=float)
                            if len(v):R.append(dict(大盤=gate,期=e,範圍=pool,選法=m,出場=k,籃=len(v),勝率=(v>0).mean()*100,平均=v.mean()*100,最差=v.min()*100,日中位=q[k+'日'].median(),**(h.loc[(e,pool,m,k)].to_dict() if (e,pool,m,k) in h.index else {})))
        t=pd.DataFrame(R);t.to_csv(OUT/'tw_basket_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f');K=['範圍','選法','出場'];P=t[t.大盤==1].pivot(index=K,columns='期');b={e:P.xs('現行',level='出場').loc[('全部','甲')] for e in T}
        s1=lambda c,e:P[c][e][('全部','甲','現行')];L=P.index.get_level_values('出場').isin(list(LONG));ok=L&(P['勝率']['挑選']>=s1('勝率','挑選'))&(P['平均']['挑選']>=s1('平均','挑選'))&(P['年化']['挑選']>=s1('年化','挑選')+1)&(P['回撤']['挑選']>=s1('回撤','挑選')-3);v=np.logical_and.reduce([(P['勝率'][e]>=s1('勝率',e)-2)&(P['平均'][e]>=s1('平均',e))&(P['年化'][e]>=s1('年化',e)) for e in T[1:]]);print('標準一，挑選通過',P.index[ok].tolist(),'兩段驗證也通過',P.index[ok&v].tolist())
        for gate in (1,0):Q=t[t.大盤==gate].pivot(index=K,columns='期');S=~Q.index.get_level_values('出場').isin(list(LONG));c=S&(Q['勝率']['挑選']>=80)&(Q['平均']['挑選']>=5);print('標準二，大盤條件' if gate else '標準二，不看大盤','挑選通過',Q.index[c].tolist(),'驗證也通過',Q.index[c&(Q['勝率']['驗證一']>=80)&(Q['平均']['驗證一']>=5)&(Q['勝率']['驗證二']>=80)&(Q['平均']['驗證二']>=5)].tolist())
        for gate in (1,0):
            for k in ('現行','10%','15%'):q=t[(t.大盤==gate)&(t.出場==k)].copy();q['格']=[f'{w:.1f}/{m:+.1f} {d:.0f}日 帳{y:.1f}/{b_:.0f} ({n})' for w,m,d,y,b_,n in zip(q.勝率,q.平均,q.日中位,q.年化,q.回撤,q.籃)];print('\n大盤允許' if gate else '\n不看大盤','出場',k,'：勝率/平均 持有中位 帳戶年化/回撤（籃數）');print(q.pivot(index=['範圍','選法'],columns='期',values='格')[T].reindex([(a_,b_) for a_ in POOL for b_ in PICK]).to_string())
        q=t[t.出場.str.contains('120日')&(t.大盤==1)].copy();q['格']=[f'{w:.0f}/{m:+.1f}' for w,m in zip(q.勝率,q.平均)];print('\n短期 120 日，大盤允許');print(q.pivot(index=['範圍','選法'],columns=['出場','期'],values='格').reindex([(a_,b_) for a_ in POOL for b_ in PICK]).to_string())
