"""第七十八階段：K 棒進出放進有限資金的帳戶。規則見 goal80/protocol.md 的亥之七十八。

用法：python book_bar3.py run 樣本… | show
"""
import sys
ACC=sys.argv[1:];sys.argv=['x.py','_']
from book_bar2 import *
from book_mix import quality
OUT=Path(__file__).resolve().parent/'goal80'
WAY={'甲':('D','D','X4','日線進，賺 10% 後日線空頭出'),'乙':('D','D','X3','日線進，有賺且日線空頭出'),'丙':('W','W','X4','週線進，賺 10% 後週線空頭出'),'丁':('D','M','X3','日線進，有賺且月線空頭出'),'戊':('M','M','X1','月線進，月線空頭就出'),'己':('D','D','X1','日線進，日線空頭就出'),'庚':(None,'D','X4','有空位就買，賺 10% 後日線空頭出'),'辛':('D','D','X0','日線進，漲 15% 就賣')}
def simulate(p,C,E,s,last,slots):
    """依時間處理每個可以買的訊號。C 為 [(t, 名次, 股票)]，E 為 (股票, t) 的出場日與倍數。回傳淨值與每筆結果。"""
    n=last-s+1;cash=np.ones(n);hold=np.zeros(n);held={};done=[];pos=np.zeros(n);old=np.zeros(n);day=-1;spent=0.
    for t,_,i in C:
        if t<s or t+1>last:continue
        for j in [j for j,x in held.items() if x<=t]:del held[j]
        if i in held or len(held)>=slots:continue
        if t!=day:day,spent=t,0.   # 同一天買好幾檔時，現金要扣掉前面已經買的；當天賣出的錢隔天才能用
        x,px=E[i,t];amt=min((cash[t-s]+hold[t-s])/slots,cash[t-s]-spent)
        if amt<=1e-6:continue
        spent+=amt
        e=t+1;z=min(x,last+1);v=amt*(1+COST(p.last[i,e:z].astype(float)/float(p.o[i,e])));cash[e-s:]-=amt;hold[e-s:z-s]+=v;pos[e-s:z-s]+=1;old[min(e+480,z)-s:z-s]+=1;held[i]=x
        if x<=last:cash[x-s:]+=amt*(1+COST(px));done.append((COST(px),x-e))
        else:done.append((v[-1]/amt-1,last-e))
    assert cash.min()>-1e-9;return cash+hold,hold/(cash+hold),np.array(done).reshape(-1,2),pos,old
def run3(nm):
    s=Book(nm);p=s.p;n=p.n;z=pd.read_pickle(cache/f'bar_state_{S20.index(nm)}.pkl');mo=np.array([d[:7] for d in p.dates]);me={mo[t]:t for t in range(n)};last=int(np.flatnonzero(p.dates<'2001')[-1]) if nm=='台股90' else n-1
    know=np.empty(n,object);cur=None
    for t in range(n):cur=mo[t] if me[mo[t]]==t else cur;know[t]=cur
    rank=np.full(p.c.shape,99,'int16')
    for t in range(n):
        if know[t] in z['S1']:v=z['S1'][know[t]];rank[v,t]=np.arange(len(v))
    can=np.zeros(p.c.shape,bool);can[:,:-1]=p.ok[:,:-1]&p.can[:,1:];F={};R=[];starts=[me[m] for m in z['ends'] if m in me and me[m]<last][:12:3];put=lambda m,end:(lambda y:(y.__setitem__((slice(None),end),m),y)[1])(np.zeros((p.S,n),bool))
    for k in 'DWM':
        ((b,_),(a,_)),end=both(p,k);bear,flip=put(np.logical_or.reduce(list(a.values())),end),put(a['連二'],end);F[k]=put(np.logical_or.reduce(list(b.values())),end),(bear,s.ahead(bear)),(flip,s.ahead(flip))
    for w,(f,g,rule,_) in WAY.items():
        ent=(s.list if f is None else F[f][0]&s.list)&can;i,t=np.nonzero(ent);x,px,_=s.exits(i,t,rule,F[g][1],F[g][2],np.zeros(len(i)));E={(int(a),int(b)):(int(c),float(d)) for a,b,c,d in zip(i,t,x,px)}
        for gate in (0,1):
            q=s.allow[t] if gate else np.ones(len(t),bool);C=sorted(zip(t[q].tolist(),rank[i[q],t[q]].tolist(),i[q].tolist()))
            for slots in (10,20):
                for b in starts:
                    nav,use,done,pos,old=simulate(p,C,E,b,last,slots);y=(pd.Timestamp(p.dates[last])-pd.Timestamp(p.dates[b])).days/365.25;a,d=quality(nav,y);R.append(dict(樣本=nm,做法=w,大盤=gate,位置=slots,起始=p.dates[b][:7],年化=a,回撤=d,筆數=len(done),勝率=(done[:,0]>0).mean()*100 if len(done) else np.nan,平均=done[:,0].mean()*100 if len(done) else np.nan,日數=done[:,1].mean() if len(done) else np.nan,投入=use.mean()*100,超過480日=old.sum()/max(pos.sum(),1)*100))
    pd.DataFrame(R).to_pickle(cache/f'bar_account_{S20.index(nm)}.pkl')
if __name__=='__main__':
    if not ACC:sys.exit(__doc__)
    table();t0=time.time()
    if ACC[0]=='run':
        for nm in ACC[1:]:run3(nm);print(nm,round(time.time()-t0),'秒',flush=True)
    if ACC[0]=='show':
        z=pd.concat([pd.read_pickle(cache/f'bar_account_{k}.pkl') for k in range(20)],ignore_index=True);z.to_csv(OUT/'bar_account_each.csv',index=False,encoding='utf-8-sig',float_format='%.2f');b=pd.concat([pd.read_pickle(cache/f'book_pick_{k}.pkl')[1] for k in range(20)],ignore_index=True);b=b[b.做法=='甲'].groupby('樣本')[['年化','回撤']].mean();G=[('挑選',OLD),('台股',['台股90','台股old','台股new']),('驗證一',VAL[:7]),('驗證二',VAL[7:])];C=['年化','回撤','勝率','平均','日數','投入','超過480日','筆數'];m=z.groupby(['大盤','位置','做法','樣本'],sort=False)[C].mean();R=[]
        for lab,S in G:
            q=m[m.index.get_level_values('樣本').isin(S)].groupby(level=[0,1,2],sort=False).mean().reset_index();q['組']=lab;q['S1年化'],q['S1回撤']=b.loc[S].mean();R.append(q)
        a=pd.concat(R,ignore_index=True);a['名稱']=[WAY[k][3] for k in a.做法];a.to_csv(OUT/'bar_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');P=a.pivot(index=['大盤','位置','做法'],columns='組');win=lambda l:(P['年化'][l]>=P['S1年化'][l])&(P['回撤'][l]>=P['S1回撤'][l]-3);ok=win('挑選')&(P['勝率']['挑選']>=80)&(P['平均']['挑選']>=10)&(P['年化']['台股']>=P['S1年化']['台股']);print('S1 整籃',{l:f'{b.loc[S].年化.mean():.1f}/{b.loc[S].回撤.mean():.1f}' for l,S in G});print('挑選通過',P.index[ok].tolist(),'驗證也通過',P.index[ok&win('驗證一')&win('驗證二')].tolist())
        for gate in (0,1):
            for slots in (10,20):x=a[(a.大盤==gate)&(a.位置==slots)].copy();x['格']=[f'{u:.1f}/{v:.1f}' for u,v in zip(x.年化,x.回撤)];y=x.pivot(index='做法',columns='組',values='格')[[l for l,_ in G]];d=x[x.組=='挑選'].set_index('做法')[['勝率','平均','日數','投入','超過480日','筆數']].round(1);print('\n大盤條件' if gate else '\n不看大盤',slots,'個位置，年化／最大回撤');print(y.join(d).assign(名稱=[WAY[k][3] for k in y.index]).to_string())
