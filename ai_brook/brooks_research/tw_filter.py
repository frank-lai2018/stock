"""第九十三階段：用 K 棒從 S1 名單挑股票，以及用加權指數的 K 棒方向決定買賣電子籃。規則見 goal80/protocol.md 的亥之九十三。

用法：python tw_filter.py run 台股90|台股old|台股new|上櫃 | show
"""
import sys
FIL=sys.argv[1:];sys.argv=['x.py','_']
from tw_stop import *
OUT=Path(__file__).resolve().parent/'goal80';LABEL={'D':'日','W':'週','M':'月'};LISTS=['S1前20',*[f'{v}K{w}' for v in LABEL.values() for w in ('多頭優先','避開空頭')]];WAY=['週任何','週強','月任何','月強'];OFFS={'S1電短':RULE['S1電短'],'抱滿120日':RULE['抱滿120日']}
def index_state():
    """加權指數每個交易日收盤時的方向：最近一次訊號是多頭為 1、空頭為 −1，還沒有訊號為 0。"""
    from book_bar6 import load
    x=load('^TWII');d=x.d.to_numpy(str);q=SimpleNamespace(**{k:x[k].to_numpy('float32')[None] for k in 'ohlc'},dates=d,S=1,n=len(x));o={}
    for f,lab in (('W','週'),('M','月')):
        ((b,_),(a,_)),end=both(q,f);v=np.zeros(len(b['強勢'][0]),int)
        for name_,up,dn in ((lab+'任何',np.logical_or.reduce(list(b.values()))[0],np.logical_or.reduce(list(a.values()))[0]),(lab+'強',(b['強勢']|b['連二'])[0],(a['強勢']|a['連二'])[0])):
            sgn=np.where(up&~dn,1,np.where(dn&~up,-1,0));day=np.zeros(len(d),int);day[end]=sgn;o[name_]=pd.Series(day,index=d).replace(0,np.nan).ffill().fillna(0).astype(int)   # 同一根多空都有就不改變方向
    return pd.DataFrame(o)
def run16(nm):
    q=slim(nm);n=q.n;z=pd.read_pickle(cache/('bar_state_0.pkl' if nm=='上櫃' else f'bar_state_{S20.index(nm)}.pkl'));mo=np.array([d[:7] for d in q.dates]);me={mo[t]:t for t in range(n)};good=set(z['good']);f=[np.where(np.isfinite(q.o)&np.isfinite(q.c),q.o,q.last),q.last];sg={}
    for k in 'DWM':((b,_),(a,_)),end=both(q,k);sg[k]=np.logical_or.reduce(list(b.values())),np.logical_or.reduce(list(a.values())),end
    head=[];A=[];G=[]
    for m,t in me.items():
        if not q.use[t] or t<250 or t+241>=n or m==mo[-1]:continue
        i=np.flatnonzero(q.ok[:,t]&q.can[:,t+1])
        if len(i)<20:continue
        i=order(q,i,t);k=20 if len(i)>=40 else 10;pool=i[:2*k];L={'S1前20':pool[:k]};r120=COST(np.where(np.isfinite(q.o[pool,t+121]),q.o[pool,t+121],q.last[pool,t+121])/q.o[pool,t+1].astype(float))
        for fr,(up,dn,end) in sg.items():
            j=np.searchsorted(end,t,side='right')-1;u,v=up[pool,j],dn[pool,j];lab=LABEL[fr];L[lab+'K多頭優先']=pool[np.argsort(~u,kind='stable')[:k]];L[lab+'K避開空頭']=pool[np.argsort(v,kind='stable')[:k]];both_=u&v
            for g,w in (('多頭',u&~both_),('沒有訊號',~u&~v),('空頭',v&~both_)):
                if w.any():G.append(dict(樣本=nm,月份=m,允許=m in good,週期=lab,組=g,檔數=int(w.sum()),差=(r120[w].mean()-r120.mean())*100,平均=r120[w].mean()*100,勝率=(r120[w]>0).mean()*100,池勝率=(r120>0).mean()*100))
        for lab,i_ in L.items():w=path(q,f,i_,t);o=np.full((2,N),np.nan,'float32');[o.__setitem__((a,slice(0,x.shape[1])),x.mean(0)) for a,x in enumerate(w)];A.append(o);head.append((lab,m,t,t,len(i_),w[0].shape[1],len(set(i_)&set(L['S1前20']))))
    h=pd.DataFrame(head,columns=['名單','月份','月底','決定日','檔數','資料','同檔']);h['允許']=h.月份.isin(good);h['樣本']=nm;last=int(np.flatnonzero(q.dates<'2001')[-1]) if nm=='台股90' else n-1;starts=sorted(h[h.名單=='S1前20'].月底)[:12:3] if nm=='上櫃' else [t for m,t in me.items() if t>=250 and q.use[t] or m in z['ends'] and t>=250][:12:3]
    st=index_state();j=np.searchsorted(st.index.to_numpy(str),q.dates,side='right')-1;S={k:np.where(j>=0,st[k].to_numpy()[np.maximum(j,0)],0) for k in WAY};pd.to_pickle(dict(h=h,A=np.array(A),G=pd.DataFrame(G),dates=q.dates,last=last,starts=starts,S=S),cache/f'tw_filter_{SAM.index(nm)}.pkl');return len(h)
class Deck3(Deck):
    def __init__(s):
        Z=[pd.read_pickle(cache/f'tw_filter_{k}.pkl') for k in range(4)];s.h=pd.concat([z['h'] for z in Z],ignore_index=True);A=np.concatenate([z['A'] for z in Z]);s.O,s.B=A[:,0],A[:,1];s.size=s.h.資料.to_numpy();s.meta={nm:(z['dates'],z['last'],z['starts']) for nm,z in zip(SAM,Z)};s.G=pd.concat([z['G'] for z in Z],ignore_index=True);s.S={nm:z['S'] for nm,z in zip(SAM,Z)};s.F={}
        for k in WAY:   # 月底當天的方向，以及買進後每天收盤的方向
            s.h[k]=[s.S[nm][k][t] for nm,t in zip(s.h.樣本,s.h.月底)];m=np.zeros((len(s.h),N),'int8')
            for b,(nm,t,w) in enumerate(zip(s.h.樣本,s.h.月底,s.size)):m[b,:w]=s.S[nm][k][t+1:t+1+w]
            s.F[k]=m
    def go(s,i,rule):return s.leave(i,rule,F={'空':1})
    def flip(s,i,k):f=s.F[k][i];return s.leave(i,lambda x,F:f==-1,F={'空':1})
if __name__=='__main__':
    if not FIL:sys.exit(__doc__)
    table();t0=time.time()
    if FIL[0]=='run':
        for nm in FIL[1:]:print(nm,run16(nm),round(time.time()-t0),'秒',flush=True)
    if FIL[0]=='show':
        s=Deck3();h=s.h;R=[];seg=lambda i:h.月份.iloc[i].map(ERAS4).to_numpy();W=[('原本',TW),('上櫃','上櫃')]
        for lab in LISTS:
            for k,f in OFFS.items():
                o=dict(名單=lab,出場=k)
                for g,S in W:
                    i=s.pick(lab,S);r,d=s.go(i,f);v=stat2(r,d,s.size[i],seg(i) if g=='原本' else None);o.update({g+a:v[a] for a in ('籃','勝率','平均','賠均','最差')});o[g+'同檔']=h.同檔.iloc[i].mean()/h.檔數.iloc[i].mean()*100
                    if g=='原本':o.update({e:v.get(e+'平均',np.nan) for e in E4_})
                R.append(o)
        z=pd.DataFrame(R);b=z[z.名單=='S1前20'].set_index('出場');z['有用']=[x.名單!='S1前20' and x.原本平均>=b.原本平均[x.出場]+1 and x.原本勝率>=b.原本勝率[x.出場] and x.上櫃平均>=b.上櫃平均[x.出場]+1 and x.上櫃勝率>=b.上櫃勝率[x.出場] and sum(x[e]>b[e][x.出場] for e in E4_)>=3 for _,x in z.iterrows()];z.to_csv(OUT/'tw_filter_pick.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print('甲、從名單挑股票');print(z.round(1).to_string(index=False));print('標準一',z[z.有用][['名單','出場']].to_numpy().tolist())
        g=s.G[s.G.允許].assign(樣=lambda x:np.where(x.樣本=='上櫃','上櫃','原本'),段=lambda x:x.月份.map(ERAS4));y=g.groupby(['樣','週期','組'],sort=False).agg(月數=('差','size'),檔數=('檔數','mean'),差=('差','mean'),t=('差',lambda v:v.mean()/(v.std()/len(v)**.5)),平均=('平均','mean')).reset_index();e=g[g.樣=='原本'].groupby(['週期','組','段']).差.mean().unstack();y=y.merge(e.reset_index().assign(樣='原本'),on=['樣','週期','組'],how='left');y.to_csv(OUT/'tw_filter_groups.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print('\n候選股依 K 棒分組，抱 120 日，和同月候選股平均的差距（百分點）');print(y.round(1).to_string(index=False))
        Q=[];st=pd.read_csv(OUT/'tw_main_state.csv',encoding='utf-8-sig').drop_duplicates('月份').set_index('月份').狀態
        for k in WAY:
            for gate in (True,False):
                for sgn,lab in ((1,'多'),(-1,'空')):
                    for ex in (*OFFS,'翻空就賣'):
                        o=dict(大盤方向看=k,大盤條件='允許' if gate else '不允許',買進時方向=lab,出場=ex)
                        for g_,S in W:
                            i=s.pick('S1前20',S,gate);i=i[(h[k].iloc[i]==sgn).to_numpy()]
                            if not gate:i=i[~h.月份.iloc[i].duplicated().to_numpy()]
                            if len(i)<5 or ex=='翻空就賣' and sgn<0:continue
                            r,d=s.flip(i,k) if ex=='翻空就賣' else s.go(i,OFFS[ex]);v=stat2(r,d,s.size[i],seg(i) if g_=='原本' else None);o.update({g_+a:v[a] for a in ('籃','勝率','平均','賠均','最差','平均日')})
                            if g_=='原本':
                                o.update({e:f"{v[e+'勝率']:.0f}/{v[e+'平均']:+.1f}" for e in E4_ if e+'平均' in v})
                                if not gate:c=h.月份.iloc[i].map(st).to_numpy(str);o.update({a[:3]:f'{(r[c==a]>0).mean()*100:.0f}/{r[c==a].mean()*100:+.1f}（{int((c==a).sum())}）' for a in np.unique(c)});o.update({'過勝':(r[c==a]>0).mean()*100 for a in np.unique(c) if a.startswith('走過頭')});o.update({'修勝':(r[c==a]>0).mean()*100 for a in np.unique(c) if a.startswith('長走勢')})
                        Q.append(o)
        q=pd.DataFrame(Q);q=q[q.原本籃.notna()|q.上櫃籃.notna()];q.to_csv(OUT/'tw_filter_index.csv',index=False,encoding='utf-8-sig',float_format='%.2f');C=['大盤方向看','買進時方向','出場','原本籃','原本勝率','原本平均','原本賠均','原本最差','原本平均日',*E4_,'上櫃籃','上櫃勝率','上櫃平均','上櫃最差'];print('\n乙、大盤允許的月份');print(q[q.大盤條件=='允許'][C].round(1).to_string(index=False));print('\n大盤不允許的月份');print(q[q.大盤條件=='不允許'][['大盤方向看','買進時方向','出場','原本籃','原本勝率','原本平均','原本最差','走過頭','長走勢','上櫃籃','上櫃勝率','上櫃平均']].round(1).to_string(index=False))
        P=q.set_index(['大盤方向看','大盤條件','買進時方向','出場']);two=[k for k in WAY if all(P.loc[(k,'允許','多','S1電短'),g+'勝率']>=P.loc[(k,'允許','空','S1電短'),g+'勝率']+3 and P.loc[(k,'允許','多','S1電短'),g+'平均']>=P.loc[(k,'允許','空','S1電短'),g+'平均']+1 for g in ('原本','上櫃')) if (k,'允許','空','S1電短') in P.index];three=[k for k in WAY if all(P.loc[(k,'允許','多','翻空就賣'),g+'勝率']>=70 and P.loc[(k,'允許','多','翻空就賣'),g+'平均']>=10 for g in ('原本','上櫃'))];four=[k for k in WAY if (lambda x:x.原本籃>=30 and x.原本勝率>=70 and x.原本平均>=4 and x.過勝>=60 and x.修勝>=60)(P.loc[(k,'不允許','多','S1電短')])];print('\n標準二',two,'標準三',three,'標準四',four,round(time.time()-t0),'秒')
