"""第九十階段：兩種 K 棒出場規則固定不變，拿到沒用過的股票檢驗。規則見 goal80/protocol.md 的亥之九十。

用法：python tw_layer2.py run 台股90|台股old|台股new|上櫃 | show　上櫃要先跑 tw_otc.py build
"""
import json,sys
CHK=sys.argv[1:];sys.argv=['x.py','_']
from tw_layer import *
OUT=Path(__file__).resolve().parent/'goal80';SAM=[*TW,'上櫃'];KEY=['週','週黑','週跌','週破低','月','月強','月連二','月強勢','月破五低','週末','月末'];DAY120=np.arange(N)[None]==119
LATE={'晚5日':5,'晚10日':10,'晚15日':15};CUTS={'前10檔':slice(0,10),'單數名次':slice(0,20,2),'雙數名次':slice(1,20,2)}
RULE={'甲':lambda x,F:(x>=.05)&F['週']|F['月強'],'乙':lambda x,F:(x>=.10)&F['週']|F['月'],'S1電短':lambda x,F:(x>=.10)|DAY120,'抱滿120日':lambda x,F:DAY120|(x>9)}
VARY={'甲':{'門檻 3%':lambda x,F:(x>=.03)&F['週']|F['月強'],'門檻 8%':lambda x,F:(x>=.08)&F['週']|F['月強'],'強空頭只用連二':lambda x,F:(x>=.05)&F['週']|F['月連二'],'強空頭只用強勢':lambda x,F:(x>=.05)&F['週']|F['月強勢']},
 '乙':{'門檻 8%':lambda x,F:(x>=.08)&F['週']|F['月'],'門檻 12%':lambda x,F:(x>=.12)&F['週']|F['月'],'改看週 K 收黑':lambda x,F:(x>=.10)&F['週黑']|F['月'],'改看週收盤破上週低':lambda x,F:(x>=.10)&F['週破低']|F['月']}}
TAKE2={'九種空頭 K':'週','週 K 收黑':'週黑','收盤低於上週收盤':'週跌','收盤低於上週最低':'週破低'};CUT2={'月 K 強空頭':lambda x,F:F['月強'],'月收盤跌破前五個月低點':lambda x,F:F['月破五低'],'月底淨虧 15%':lambda x,F:F['月末']&(x<=-.15)}
def marks(q):
    """整籃週 K 與月 K 的空頭訊號，以及不看形狀的簡單訊號。最後一根可能還沒走完，不用。"""
    F={}
    for k in 'WM':
        (_,(v,_)),end=both(q,k);O,H,L,C,_=frame(q,k);put=lambda m:(lambda y:(y.__setitem__((slice(None),end[:-1]),m[:,:-1]),y)[1])(np.zeros((q.S,q.n),bool));any_=np.logical_or.reduce(list(v.values()));edge=np.zeros((q.S,q.n),bool);edge[:,end]=True
        if k=='W':F.update({'週':put(any_),'週黑':put(C<O),'週跌':put(C<lag(C)),'週破低':put(C<lag(L)),'週末':edge})
        else:F.update({'月':put(any_),'月強':put(v['強勢']|v['連二']),'月連二':put(v['連二']),'月強勢':put(v['強勢']),'月破五低':put(C<lag(roll(L,5,'min'))),'月末':edge})
    return F
def order(p,q,t):
    """S1 排名：近 60 日波動低，加上離一年高點近。"""
    w=p.last[q][:,t-60:t+1];vol=np.nanstd(w[:,1:]/w[:,:-1]-1,axis=1);near=p.last[q,t]/np.nanmax(p.last[q][:,t-249:t+1],axis=1);s=pd.Series(-vol).rank(pct=True).to_numpy()+pd.Series(near).rank(pct=True).to_numpy();return q[np.argsort(-s,kind='stable')]
def run14(nm):
    otc=nm=='上櫃'
    if otc:p=Panel('otc');p.dates=p.dates.astype(str);p.S,p.n=p.c.shape;p.ok[np.nanmax(p.last,1)/np.nanmin(p.last,1)>1e5]=False;p.use=(p.dates>='2001-12')&(p.dates<'2011');z=pd.read_pickle(cache/'bar_state_0.pkl')
    else:p=panel(nm);z=pd.read_pickle(cache/f'bar_state_{S20.index(nm)}.pkl')
    n=p.n;e=np.isin(groups(p.codes),['半導體','其他電子']);mo=np.array([d[:7] for d in p.dates]);me={mo[t]:t for t in range(n)};good=set(z['good']);live=np.isfinite(p.c)&np.isfinite(p.o)&np.isfinite(p.h)&np.isfinite(p.l);f=[np.where(live,x,p.last) for x in (p.o,p.h,p.l)]+[p.last]
    m_=pd.read_csv(cache/'long_members.csv',dtype={'stock_id':str}).set_index('stock_id').market;twse={r[2] for r in json.loads((cache/'delisted/_twse.json').read_text(encoding='utf-8'))};mk=np.array([m_.get(str(c)) or ('上市' if str(c) in twse else '上櫃') for c in p.codes]);rng=np.random.default_rng(90);head=[];rows=[]
    def add(lab,m,t,i,s=None):
        s=t if s is None else s;i=i[p.can[i,s+1]]
        if len(i)>=5:head.append((lab,m,t,s,len(i)));rows.append((i,s))
    for m,t in me.items():
        if not p.use[t] or t<250 or t+241>=n or m==mo[-1]:continue
        a=np.flatnonzero(p.ok[:,t]&p.can[:,t+1]);q=a[e[a]]
        if len(q)>=20:
            i=order(p,q,t);k=20 if len(q)>=40 else 10;top_=i[:k];add('電子',m,t,top_);[add(l,m,t,top_[c]) for l,c in CUTS.items()];[add(l,m,t,top_,t+d) for l,d in LATE.items()]
            if len(q)>=80:add('第21至40名',m,t,i[20:40])
            for r in range(10):add(f'隨機{r}',m,t,rng.choice(q,k,replace=False))
        if otc:continue
        for l,g in (('只用上市',e&(mk=='上市')),('只用上櫃',e&(mk=='上櫃')),('非電子',~e)):
            q=a[g[a]]
            if len(q)>=20:add(l,m,t,order(p,q,t)[:20 if len(q)>=40 else 10])
    R=len(rows);A={k:np.full((R,N),np.nan,'float32') for k in 'OB'};F={k:np.zeros((R,N),bool) for k in KEY};size=np.zeros(R,int)
    for c in range(0,R,250):   # 分批合成，避免記憶體不足
        q=series(p,f,rows[c:c+250]);X=marks(q)
        for b in range(q.S):
            a=rows[c+b][1]+1;L=min(N,n-a);size[c+b]=L;A['O'][c+b,:L]=q.o[b,a:a+L];A['B'][c+b,:L]=q.c[b,a:a+L]
            for k in KEY:F[k][c+b,:L]=X[k][b,a:a+L]
    h=pd.DataFrame(head,columns=['名單','月份','月底','決定日','檔數']);h['允許']=h.月份.isin(good);h['樣本']=nm;h['資料']=size;last=int(np.flatnonzero(p.dates<'2001')[-1]) if nm=='台股90' else n-1
    starts=sorted(h[h.名單=='電子'].月底)[:12:3] if otc else [t for m,t in me.items() if t>=250 and p.use[t] or m in z['ends'] and t>=250][:12:3];pd.to_pickle(dict(h=h,A=A,F=F,dates=p.dates,last=last,starts=starts),cache/f'tw_layer2_{SAM.index(nm)}.pkl');return R
# ---------- 結果 ----------
class Deck:
    def __init__(s):
        Z=[pd.read_pickle(cache/f'tw_layer2_{k}.pkl') for k in range(4)];s.h=pd.concat([z['h'] for z in Z],ignore_index=True);s.B,s.O=(np.concatenate([z['A'][k] for z in Z]) for k in 'BO');s.F={k:np.concatenate([z['F'][k] for z in Z]) for k in KEY};s.size=s.h.資料.to_numpy();s.meta={nm:(z['dates'],z['last'],z['starts']) for nm,z in zip(SAM,Z)}
    def pick(s,lab,sample=None,gate=True):
        h=s.h;q=h.名單.str.startswith('隨機') if lab=='隨機' else h.名單==lab
        if sample is not None:q&=h.樣本.isin([sample] if isinstance(sample,str) else sample)
        if gate is not None:q&=h.允許==gate
        return np.flatnonzero(q)
    def leave(s,i,rule,F=None,fee=1):
        """i 為籃子編號。回傳每籃淨報酬、第幾日賣（0 為資料結束還沒賣）。"""
        extra=(fee-1)*.008;B=s.B[i].astype(float);x=COST(B)-extra;F=F or {k:s.F[k][i] for k in KEY};z=s.size[i];m=np.minimum(z,MAX);c=rule(x,F)&(np.arange(N)[None]<m[:,None]);has=c.any(1);k=c.argmax(1);ok=has&(k+1<z);r=np.arange(len(i));px=np.where(ok,s.O[i,np.minimum(k+1,N-1)].astype(float),B[r,m-1]);return COST(px)-extra,np.where(ok,k+2,np.where(z>=MAX,MAX,0))
    def fake(s,i,rng):
        """同樣頻率的隨機空頭訊號，頻率依同一批籃子計算。"""
        F={};
        for end,keys in (('週末',['週']),('月末',['月','月強'])):
            u=rng.random((len(i),N));e=s.F[end][i]
            for k in keys:F[k]=(u<s.F[k][i].sum()/e.sum())&e
        return F
    def account(s,i,r,d,w=1.):
        """一次一籃，每籃投入淨值的 w，四個起始月平均的年化與最大回撤。i 必須同一個樣本、同一種名單。"""
        h=s.h.iloc[i];dates,last,starts=s.meta[h.樣本.iloc[0]];t,q=h.月底.to_numpy(),h.決定日.to_numpy();o=[];seq=np.lexsort((t,q));net=[COST(s.B[b,:min(s.size[b],MAX)].astype(float)) for b in i]
        for a0 in starts:
            nav=np.ones(last-a0+1);cash=1.;free=a0
            for b in seq:
                if t[b]<free or q[b]+1>last:continue
                a=q[b]+1-a0;D=d[b]
                if D and q[b]+D<=last:nav[a:a+D-1]=cash*(1+w*net[b][:D-1]);cash*=1+w*r[b];free=q[b]+D;nav[free-a0:]=cash
                else:v=min(len(net[b]),last-q[b]);nav[a:a+v]=cash*(1+w*net[b][:v]);nav[a+v:]=nav[a+v-1];break
            o.append(quality(nav,(pd.Timestamp(dates[last])-pd.Timestamp(dates[a0])).days/365.25))
        return np.mean(o,0)
def stat2(r,d,size,seg=None):
    e=np.where(d>0,d,size);o=dict(籃=len(r),勝率=(r>0).mean()*100,平均=r.mean()*100,賠均=r[r<=0].mean()*100 if (r<=0).any() else np.nan,最差=r.min()*100,日中位=float(np.median(e)),平均日=e.mean(),每240日=r.sum()/e.sum()*24000)
    if seg is not None:o.update({f'{k}{a}':v for k in pd.unique(seg) for a,v in (('勝率',(r[seg==k]>0).mean()*100),('平均',r[seg==k].mean()*100))})
    return o
def same_dd(s,groups_,rule,target):
    """把每籃投入比例縮小到平均最大回撤等於 target，不加槓桿。回傳 比例、年化、回撤。"""
    P=[(i,*s.leave(i,rule)) for i in groups_];f=lambda w:np.mean([s.account(i,r,d,w) for i,r,d in P],0);lo,hi=0.,1.
    if f(1.)[1]>=target:return (1.,*f(1.))
    for _ in range(12):
        w=(lo+hi)/2
        if f(w)[1]<target:hi=w
        else:lo=w
    return (lo,*f(lo))
if __name__=='__main__':
    if not CHK:sys.exit(__doc__)
    table();t0=time.time()
    if CHK[0]=='run':
        for nm in CHK[1:]:print(nm,run14(nm),round(time.time()-t0),'秒',flush=True)
    if CHK[0]=='show':
        s=Deck();h=s.h;R=[];seg=lambda i:h.月份.iloc[i].map(ERAS4).to_numpy();yr=lambda i:np.select([h.月份.iloc[i]<'2005',h.月份.iloc[i]<'2008'],['2002–2004','2005–2007'],'2008–2010');P3=lambda lab:[s.pick(lab,nm) for nm in TW]
        # 一、沒看過的上櫃電子
        u=s.pick('電子','上櫃');v=s.pick('隨機','上櫃');rng=np.random.default_rng(90);print('沒看過的上櫃電子，允許的月份',len(u),h.月份.iloc[u].min(),h.月份.iloc[u].max())
        for k,f in RULE.items():
            r,d=s.leave(u,f);o=dict(組='沒看過',名單='上櫃電子 2002–2010',規則=k,**stat2(r,d,s.size[u],yr(u)));o['年化'],o['回撤']=s.account(u,r,d);x,y=s.leave(v,f);o['隨機籃勝率'],o['隨機籃平均']=(x>0).mean()*100,x.mean()*100
            if k in '甲乙':X=[s.leave(u,f,s.fake(u,rng))[0] for _ in range(100)];m=np.array([x.mean()*100 for x in X]);o['假勝率'],o['假平均'],o['贏過假訊號']=np.mean([(x>0).mean()*100 for x in X]),m.mean(),(m<o['平均']).mean()*100
            R.append(o)
        z=pd.DataFrame(R);print(z.drop(columns=['組','名單']).round(1).T.to_string(header=False))
        # 二、其他名單　三、換設定　五、替代訊號
        for k in RULE:
            for lab,L,sm in (('原本 20 檔','電子',TW),('第 21 至 40 名','第21至40名',TW),('只用上市','只用上市',TW),('只用上櫃 2011 年以後','只用上櫃','台股new'),('只用上櫃 1993–2000','只用上櫃','台股90'),('隨機電子','隨機',TW),('非電子','非電子',TW)):
                i=s.pick(L,sm)
                if len(i):r,d=s.leave(i,RULE[k]);R.append(dict(組='名單',名單=lab,規則=k,**stat2(r,d,s.size[i],seg(i))))
        for k in '甲乙':
            for lab,f in VARY[k].items():i=s.pick('電子',TW);r,d=s.leave(i,f);R.append(dict(組='設定',名單=lab,規則=k,**stat2(r,d,s.size[i],seg(i))))
            for lab in [*LATE,*CUTS]:i=s.pick(lab,TW);r,d=s.leave(i,RULE[k]);R.append(dict(組='設定',名單=lab,規則=k,**stat2(r,d,s.size[i],seg(i))))
            i=s.pick('電子',TW);r,d=s.leave(i,RULE[k],fee=2);R.append(dict(組='設定',名單='成本加倍',規則=k,**stat2(r,d,s.size[i],seg(i))))
        for a,w in TAKE2.items():
            for b,g in CUT2.items():
                f=lambda x,F,w=w,g=g:(x>=.05)&F[w]|g(x,F);i=s.pick('電子',TW);r,d=s.leave(i,f);o=dict(組='替代',名單=a,規則=b,**stat2(r,d,s.size[i],seg(i)));A=[s.account(j,*s.leave(j,f)) for j in P3('電子')];o['年化'],o['回撤']=np.mean(A,0);r,d=s.leave(u,f);o['上櫃勝率'],o['上櫃平均']=(r>0).mean()*100,r.mean()*100;R.append(o)
        z=pd.DataFrame(R);C=['名單','規則','籃','勝率','平均','賠均','最差','日中位','每240日',*[k+a for k in E4_ for a in ('勝率','平均')]]
        for g in ('名單','設定'):print('\n'+g);print(z[z.組==g][C].round(1).to_string(index=False))
        print('\n替代訊號，淨賺 5% 以後獲利了結');print(z[z.組=='替代'][['名單','規則','勝率','平均','賠均','日中位','每240日',*[k+'平均' for k in E4_],'年化','回撤','上櫃勝率','上櫃平均']].round(1).to_string(index=False))
        # 同樣的回撤
        Q=[]
        for lab,G in (('三段樣本',P3('電子')),('沒看過的上櫃',[u])):
            b=np.mean([s.account(i,*s.leave(i,RULE['S1電短'])) for i in G],0)
            for k,f in RULE.items():a=np.mean([s.account(i,*s.leave(i,f)) for i in G],0);w=same_dd(s,G,f,b[1]);Q.append(dict(樣本=lab,規則=k,年化=a[0],回撤=a[1],投入比例=w[0]*100,同回撤年化=w[1],同回撤=w[2]))
        Q=pd.DataFrame(Q);print('\n把回撤調成和 S1電短 相同');print(Q.round(1).to_string(index=False))
        # 大盤不允許的月份
        st=pd.read_csv(OUT/'tw_main_state.csv',encoding='utf-8-sig').drop_duplicates('月份').set_index('月份').狀態;W=[]
        for k,f in RULE.items():
            i=s.pick('電子',TW,False);i=i[~h.月份.iloc[i].duplicated().to_numpy()];r,d=s.leave(i,f);g=h.月份.iloc[i].map(st).to_numpy(str);W+=[dict(狀態=a,規則=k,**stat2(r[g==a],d[g==a],s.size[i][g==a])) for a in pd.unique(g)]
        W=pd.DataFrame(W);print('\n大盤不允許的月份');print(W.sort_values(['狀態','規則']).round(1).to_string(index=False))
        z.to_csv(OUT/'tw_layer2.csv',index=False,encoding='utf-8-sig',float_format='%.2f');Q.to_csv(OUT/'tw_layer2_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');W.to_csv(OUT/'tw_layer2_state.csv',index=False,encoding='utf-8-sig',float_format='%.2f');e=h.iloc[u][['月份','檔數']].copy()
        for k,f in RULE.items():e[k],e[k+'日']=s.leave(u,f)
        e.to_csv(OUT/'tw_layer2_otc.csv',index=False,encoding='utf-8-sig',float_format='%.4f');print('秒',round(time.time()-t0))
        # 標準
        for k in '甲乙':
            a=z[(z.組=='沒看過')&(z.規則==k)].iloc[0];n_=z[(z.組=='名單')&(z.規則==k)&z.名單.isin(['第 21 至 40 名','只用上櫃 2011 年以後','隨機電子'])];v_=z[(z.組=='設定')&(z.規則==k)];q=Q[Q.規則==k].set_index('樣本');b=Q[Q.規則=='S1電短'].set_index('樣本');late=((v_[[x+'勝率' for x in E4_[1:]]]>=70).all(axis=1)).sum();one=a.勝率>=70 and a.平均>=10;two=bool(((n_.勝率>=70)&(n_.平均>=10)).all());three=bool(((v_.勝率>=70)&(v_.平均>=10)).all() and late>=9);four=a.平均-a.假平均>=.5;five=bool((q.同回撤年化>=b.年化+1).all());print(f'{k}　(一) {one}　(二) {two}　(三) {three}（{int(((v_.勝率>=70)&(v_.平均>=10)).sum())}/{len(v_)}，各段 {late}）　(四) K 棒有用 {four}　(五) {five}　列為觀察選項 {bool(one and two and three and five)}')
