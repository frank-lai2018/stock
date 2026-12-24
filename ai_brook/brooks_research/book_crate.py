"""第五十至五十二階段：整籃版在不允許的月份、整籃的目標、三種策略放同一個帳戶。規則見 goal80/protocol.md 的亥之五十至五十二。

用法：python book_crate.py save 樣本 | state | goal | mix　樣本為 book_now 的十個與 book_abroad2 的七個
save 把每個月底 S1 前 20 檔的整籃走勢存進 cache，其餘指令只讀這些檔案
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
CR=sys.argv[1:];sys.argv=['book_lots.py','_']
from book_lots import *
SIX=ALL+NEW7;box=lambda nm:cache/f'book_crate_{SIX.index(nm)}.pkl'
def load_(nm):return pd.read_pickle(box(nm))
W_=lambda v:(np.asarray(v,float)>0).mean()*100 if len(v) else np.nan
T_=lambda v:f'{W_(v):.1f}/{np.mean(v)*100:+.1f}' if len(v) else '—'
if __name__=='__main__':
    table();t0=time.time()
    if CR[0]=='save':
        nm=CR[1];p,we,A,good,last=setup(nm);ix=index_of(nm,p)
        if nm[:2]=='台股' or nm=='美股':d,v=sample_(nm)[1:]
        else:f=int(np.argmax(np.isfinite(p.index)));d,v=(p.dates[f:],pd.Series(p.index).ffill().to_numpy(float)[f:]) if nm in NEW7 else sample_(nm)[1:]
        st=months(np.asarray(d).astype(str),v);st.index=st.index.str[:7];K={};R=[]
        for t in sorted(A):
            if t+3>=p.n:continue
            i=A[t];i=i[p.can[i,t+1]];L=min(962,p.n-1-t);o,c=(np.asarray(x) for x in p.paths(i,np.full(len(i),t),L)[2:]);K[t]=(c.mean(0).astype('float64'),o.mean(0).astype('float64'));x=st.loc[p.dates[t][:7]];R.append((t,p.dates[t],int(x.run),int(x.gap15),t in good))
        pd.to_pickle(dict(樣本=nm,dates=p.dates,we=we,last=last,ix=np.asarray(ix,float),K=K,m=pd.DataFrame(R,columns=['t','date','run','gap','good'])),box(nm));print(nm,'月底',len(K),'允許',len(good),round(time.time()-t0),'秒')
    if CR[0]=='state':
        # 亥之五十
        R=[]
        for nm in SIX:
            z=load_(nm);we=z['we'];n=len(z['dates'])
            for r in z['m'].itertuples():
                if r.t+961>=n:continue
                B,O=z['K'][r.t];x,d,h=leave(B,O,we[r.t+1:r.t+1+len(B)]);q=z['ix'][r.t+1:r.t+1+len(B)]/z['ix'][r.t];y,_,_=leave(q,q,we[r.t+1:r.t+1+len(B)]);R.append(dict(樣本=nm,月份=r.date[:7],連續=r.run,結束後=r.gap,允許=r.good,整籃=COST(x),日=d,因=h,深=B[:d].min()-1,指數=COST(y) if np.isfinite(y) else np.nan))
        z=pd.DataFrame(R);g=np.select([z.允許,z.連續>=40,z.連續>=30,z.連續>=20,z.結束後<=4,z.結束後<=9],['允許','走過頭 40 以上','走過頭 30–39','走過頭 20–29','結束後 0–4 個月','結束後 5–9 個月'],'其他');z['組']=g;z['批']=np.where(z.樣本.isin(ALL),'挑選','驗證');z.to_csv(OUT/'crate_state.csv',index=False,encoding='utf-8-sig',float_format='%.4f');rows=[]
        for k in ['允許','走過頭 20–29','走過頭 30–39','走過頭 40 以上','結束後 0–4 個月','結束後 5–9 個月','其他']:
            x=z[z.組==k];a,b=x[x.批=='挑選'].整籃,x[x.批=='驗證'].整籃;ok=len(a)>=50 and len(b)>=50 and min(W_(a),W_(b))>=85 and min(a.mean(),b.mean())>=.10;rows.append(dict(組=k,籃數=len(x),全部=T_(x.整籃),挑選=f'{T_(a)} ({len(a)})',驗證=f'{T_(b)} ({len(b)})',台股=T_(x[x.樣本.str[:2]=='台股'].整籃)+f" ({int((x.樣本.str[:2]=='台股').sum())})",指數=T_(x.指數.dropna()),最差=round(x.整籃.min()*100,1) if len(x) else None,深中位=round(x.深.median()*100,1) if len(x) else None,通過=ok))
        t=pd.DataFrame(rows);t.to_csv(OUT/'crate_state_summary.csv',index=False,encoding='utf-8-sig');print(t.to_string(index=False));x=z[~z.允許];print('不允許合計',len(x),T_(x.整籃),'挑選',T_(x[x.批=='挑選'].整籃),'驗證',T_(x[x.批=='驗證'].整籃));print('台股 不允許的每個月',' '.join(f"{a.月份}:{a.整籃*100:+.0f}" for a in z[(z.樣本.str[:2]=='台股')&~z.允許].itertuples()));y=x.groupby(['組',x.月份.str[:4]]).整籃.agg([len,W_]).round(0).astype(int);print('不允許的進場年份',{k:' '.join(f'{b}:{int(v.iloc[1])}%({int(v.iloc[0])})' for (_,b),v in g_.iterrows()) for k,g_ in y.groupby(level=0)})
    if CR[0]=='goal':
        # 亥之五十一
        F={'漲 11%':np.full(960,.11),'漲 15%':np.full(960,.15),'漲 20%':np.full(960,.20),'漲 30%':np.full(960,.30),'漲 50%':np.full(960,.50),'現行 30→15%':G44};R=[];A_=[]
        for nm in SIX:
            z=load_(nm);we=z['we'];n=len(z['dates']);E=sorted(z['K']);good=set(z['m'].t[z['m'].good]);last=z['last'];starts=[t for t in E if t<last][:12:3]
            for lab,g in F.items():
                sale={}
                for t in E:
                    if t not in good:continue
                    B,O=z['K'][t];x,d,h=leave(B,O,we[t+1:t+1+len(B)],g,.40);sale[t]=(x,d,h)
                    if t+961<n:R.append(dict(樣本=nm,月份=z['dates'][t][:7],目標=lab,r=COST(x),日=d,因=h,深=B[:d].min()-1))
                for s in starts:
                    N=last-s+1;nav=np.ones(N);cash=1.;t=next((e for e in E if e>=s and e in good and e+1<=last),None);k=0
                    while t is not None:
                        B,O=z['K'][t];m=min(len(B),last-t);x,d,h=leave(B[:m],O[:m],we[t+1:t+1+m],g,.40);q=d-1 if h<3 else m if h==4 else d;nav[t+1-s:t+1-s+q]=cash*(B[:q]*.999/1.001-.006)
                        if h==4:nav[t+1-s+q:]=nav[t-s+q];break
                        cash*=x*.999/1.001-.006;k+=1;e0=t+d;nav[e0-s:]=cash;t=next((e for e in E if e>=e0 and e in good and e+1<=last),None)
                    y=(pd.Timestamp(z['dates'][last])-pd.Timestamp(z['dates'][s])).days/365.25;A_.append(dict(樣本=nm,目標=lab,起始=z['dates'][s][:7],**dict(zip(('年化','回撤'),quality(nav,y))),籃數=k,年數=y))
        r=pd.DataFrame(R);a=pd.DataFrame(A_);a.to_csv(OUT/'crate_goal_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');rows=[]
        for g,names in (('挑選',ALL),('驗證',NEW7),('全部',SIX)):
            for lab in F:x=r[r.樣本.isin(names)&(r.目標==lab)];q=a[a.樣本.isin(names)&(a.目標==lab)].groupby('樣本')[['年化','回撤','籃數','年數']].mean();rows.append(dict(組=g,目標=lab,籃=len(x),獲利=W_(x.r),平均=x.r.mean()*100,最差=x.r.min()*100,天數=x.日.mean(),達標=(x.因==1).mean()*100,年化=q.年化.mean(),回撤=q.回撤.mean(),比=q.年化.mean()/abs(q.回撤.mean()),每年籃數=(q.籃數/q.年數).mean()))
        t=pd.DataFrame(rows);t.to_csv(OUT/'crate_goal.csv',index=False,encoding='utf-8-sig',float_format='%.3f');print(t.round(2).to_string(index=False));d=t[(t.組=='挑選')&(t.獲利>=90)&(t.平均>=10)].sort_values('比').目標.iloc[-1];v=t[t.組=='驗證'].set_index('目標');b='現行 30→15%';print('選中',d,'驗證',v.loc[d,['獲利','平均','比']].round(3).to_dict(),'現行比',round(v.比[b],3),'通過',bool(v.獲利[d]>=90 and v.平均[d]>=10 and v.比[d]>=v.比[b]-1e-9 and d!=b));q=a.groupby(['樣本','目標'],sort=False)[['年化','回撤']].mean().unstack()[['年化','回撤']];print(q.round(1).loc[SIX].to_string());x=r[r.樣本.str[:2]=='台股'];print('台股',x.groupby('目標',sort=False).agg(籃=('r','size'),結果=('r',T_),天=('日','mean')).round(0).to_string())
    if CR[0]=='mix':
        # 亥之五十二
        from book_us import crash
        from goal_steps import play as one_step,CURVES,LIMIT
        net=lambda q:q*.999/1.001-.006;C1P=[e for k in range(7) for e in pd.read_pickle(cache/f'book_c1_paths_{k}.pkl')]
        def two(z,s,last,good,sig,a1,a2):
            """S1 籃占淨值 a1、C1 籃占 a2 的帳戶。同一時間各最多一籃。"""
            N=last-s+1;cash=np.ones(N);hold=np.zeros(N);busy={'S1':-1,'C1':-1};n=0
            for e in sorted(set(z['K'])|set(sig)):
                if e<s or e+1>last:continue
                for kind,share,P in (('S1',a1,z['K'].get(e) if e in good else None),('C1',a2,sig.get(e))):
                    if P is None or share<=0 or busy[kind]>e:continue
                    B,O=P;m=min(len(B),last-e);x,d,h=leave(B[:m],O[:m],z['we'][e+1:e+1+m]);amt=min(share*(cash[e-s]+hold[e-s]),cash[e-s])
                    if amt<=1e-6:continue
                    f=e+d if h<4 else last+1;cash[e+1-s:]-=amt;k=min(f,last+1)-e-1;hold[e+1-s:e+1-s+k]+=amt*net(B[:k]);busy[kind]=f;n+=1
                    if h<4:cash[f-s:]+=amt*net(x)
            return cash+hold,(hold/(cash+hold)).mean(),n
        def e1_nav(z,s,last,no,ends):
            """E1 一次一筆，先一半、跌 15% 再一半。以當地指數收盤計算。"""
            v=pd.Series(z['ix']).ffill().to_numpy();N=last-s+1;nav=np.ones(N);C=1.;t=next((e for e in ends if e>=s),None);n=0;used=np.zeros(N)
            while t is not None and t+2<=last:
                L=min(LIMIT,last-t);q=v[t+1:t+1+L]/v[t];r,d,u,won=one_step(q[None],q[None],np.r_[1.,q[:-1]][None],q[None],CURVES['乙'],np.where(no[t+1:t+1+L],0.,.15));d,u=int(d[0]),int(u[0]);j=np.arange(L);w=(q<=.85*(1+EPS))&~no[t+1:t+1+L];k=int(w.argmax()) if w.any() and u==2 else L+9;p2=min(q[k-1] if k else 1.,.85) if k<L else 1.;path=.5*net(q)+np.where(j>=k,.5*net(q/p2),.5);nav[t+1-s:t+1-s+d]=C*path[:d];used[t+1-s:t+1-s+d]=np.where(j[:d]>=k,1.,.5);n+=1
                if not won[0] and L<LIMIT:break
                C*=u/2*(1+float(r[0]))+(1-u/2);nav[t+d-s:]=C;t=next((e for e in ends if e>=t+d),None)
            return nav,used.mean(),n
        R=[]
        for nm in SIX:
            z=load_(nm);last=z['last'];E=sorted(z['K']);good=set(z['m'].t[z['m'].good]);D=np.asarray(z['dates']).astype(str);mk='台股' if nm[:2]=='台股' else nm;sig={}
            for e in C1P:
                if e['市場']==mk and D[0]<=e['日']<=D[-1]:
                    t=int(np.searchsorted(D,e['日'],side='right'))-1
                    if E[0]<=t:sig[t]=(e['B'],e['O'])
            if nm[:2]=='台股':w=pd.read_csv(cache/('index_1990.csv' if nm=='台股90' else 'index_1997.csv'));no=pd.Series(crash(w.close.to_numpy(float)),index=w.trade_date.astype(str)).reindex(D).ffill().fillna(False).to_numpy(bool)
            else:f=int(np.argmax(np.isfinite(z['ix'])));no=np.r_[np.zeros(f,bool),crash(pd.Series(z['ix'][f:]).ffill().to_numpy())]
            mo=pd.Series(D).str[:7].to_numpy();ends=[int(k) for k in np.flatnonzero(np.r_[mo[1:]!=mo[:-1],False])]
            for s in [t for t in E if t<last][:12:3]:
                y=(pd.Timestamp(D[last])-pd.Timestamp(D[s])).days/365.25;a,ua,na=two(z,s,last,good,sig,1.,0);e,ue,ne=e1_nav(z,s,last,no,ends);ix=pd.Series(z['ix']).ffill().to_numpy()[s:last+1];W={'甲 S1 籃 100%':(a,ua,na),'乙 S1 籃 50%':two(z,s,last,good,sig,.5,0),'丙 S1 籃 100%＋C1 最多 30%':two(z,s,last,good,sig,1.,.3),'丁 S1 籃 70%＋C1 籃 30%':two(z,s,last,good,sig,.7,.3),'戊 S1 籃 50%＋E1 50%':((a+e)/2,(ua+ue)/2,na+ne),'庚 只做 E1':(e,ue,ne),'一直持有指數':(ix/ix[0],1.,1)};b,ub,nb=two(z,s,last,good,sig,.625,.375);W['己 S1 籃 50%＋C1 籃 30%＋E1 20%']=(.8*b+.2*e,.8*ub+.2*ue,nb+ne)
                for lab,(nav,use,n) in W.items():R.append(dict(樣本=nm,做法=lab,起始=D[s][:7],**dict(zip(('年化','回撤'),quality(nav,y))),投入=use*100,筆數=n))
        a=pd.DataFrame(R);b=pd.read_csv(OUT/'gate.csv',encoding='utf-8-sig');b=b[b.條件=='乙 現行 20'];a=pd.concat([pd.DataFrame(dict(樣本=b.樣本,做法='S1 各自管理，現行',起始=b.起始,年化=b.年化,回撤=b.最大回撤,投入=b.投入,筆數=b.交易數)),a],ignore_index=True);a.to_csv(OUT/'crate_mix.csv',index=False,encoding='utf-8-sig',float_format='%.2f');N=list(dict.fromkeys(a.做法));g=a.groupby(['樣本','做法'],sort=False)[['年化','回撤','投入']].mean();out=[]
        for k,names in (('挑選',ALL),('驗證',NEW7),('全部',SIX)):x=g.loc[names].groupby('做法',sort=False).mean().reindex(N);x['比']=x.年化/x.回撤.abs();b=x.loc['S1 各自管理，現行'];x['通過']=(x.年化>=b.年化)&(x.回撤>=b.回撤-1);print('\n'+k);print(x.round(2).to_string());out.append(x.reset_index().assign(組=k))
        pd.concat(out).to_csv(OUT/'crate_mix_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f');u=g.unstack();print('\n年化');print(u['年化'][N].round(1).reindex(SIX).to_string());print('\n回撤');print(u['回撤'][N].round(1).reindex(SIX).to_string())
