"""第九十二階段：賠錢的到第 120 日就賣，賺錢的用 K 棒決定抱多久；以及「抱滿 N 日」的正式檢查。規則見 goal80/protocol.md 的亥之九十二。

用法：python tw_layer3.py show　需要先跑 tw_layer2.py run
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
sys.argv=['x.py','_']
from tw_layer2 import *
OUT=Path(__file__).resolve().parent/'goal80';DAY=np.arange(N)[None];END=119
SIG={'週K空頭':'週','週收盤破上週低':'週破低','月K空頭':'月','月K強空頭':'月強'};PRE={'x':'到期前不賣','y':'到期前賺 10% 又有訊號先賣'}
def early(x,F,k,y):return (DAY<END)&(x>=.10)&F[k] if y=='y' else np.zeros_like(x,bool)
def stay(k,y):return lambda x,F:early(x,F,k,y)|(DAY==END)&(x<=0)|(DAY>=END)&F[k]          # 到期時有賺就續抱，看到訊號才賣
def fixed(k,y,more):return lambda x,F:early(x,F,k,y)|(DAY==END)&(x<=0)|(DAY==END+more)      # 對照：有賺的固定多抱 more 日
def full(n):return lambda x,F:np.broadcast_to(DAY==n-1,x.shape)
def fakes(s,i,rng):
    """同樣頻率的隨機訊號，頻率依同一批籃子計算。月 K 強空頭包含在任何月 K 空頭裡。"""
    F={}
    for end,keys in (('週末',['週']),('週末',['週破低']),('月末',['月','月強'])):
        u=rng.random((len(i),N));e=s.F[end][i]
        for k in keys:F[k]=(u<s.F[k][i].sum()/e.sum())&e
    return F
if __name__=='__main__':
    table();t0=time.time();s=Deck();h=s.h;A=s.pick('電子',TW);U=s.pick('電子','上櫃');GA=[s.pick('電子',nm) for nm in TW];seg=h.月份.iloc[A].map(ERAS4).to_numpy();pick_=(h.月份.iloc[A]>='2001').to_numpy()&(h.月份.iloc[A]<'2016').to_numpy();rng=np.random.default_rng(92);FA,FU=([fakes(s,i,rng) for _ in range(100)] for i in (A,U));R=[]
    acc=lambda G,f:np.mean([s.account(i,*s.leave(i,f)) for i in G],0);base={'原本':acc(GA,full(120)),'上櫃':acc([U],full(120))}
    def line(lab,f,**k):
        r,d=s.leave(A,f);u,v=s.leave(U,f);o=dict(做法=lab,**k,**stat2(r,d,s.size[A],seg));q=stat2(u,v,s.size[U]);o.update({'上櫃'+a:q[a] for a in ('勝率','平均','賠均','最差','日中位','平均日','每240日')})
        for g,G in (('原本',GA),('上櫃',[U])):o[g+'年化'],o[g+'回撤']=acc(G,f);w=same_dd(s,G,f,base[g][1]);o[g+'投入'],o[g+'同回撤年化']=w[0]*100,w[1]
        return o
    R+=[line('抱滿120日',full(120)),line('S1電短',RULE['S1電短'])]
    for k,c in SIG.items():
        for y in PRE:
            f=stay(c,y);o=line(k,f,到期前=y);r,d=s.leave(A,f);e=np.where(d>0,d,s.size[A]);m=pick_&(e>121);more=int(round((e[m]-121).mean()));g=fixed(c,y,more);o['多抱日']=more
            for a,i,X in (('',A,FA),('上櫃',U,FU)):p,_=s.leave(i,g);o[a+'固定勝率'],o[a+'固定平均']=(p>0).mean()*100,p.mean()*100;q=[s.leave(i,f,F)[0] for F in X];o[a+'假勝率'],o[a+'假平均']=np.mean([(x>0).mean()*100 for x in q]),np.mean([x.mean()*100 for x in q]);o[a+'贏過假']=np.mean([x.mean()*100<o[a+'平均'] for x in q])*100
            o['續抱籃']=int((e>121).sum());R.append(o)
    z=pd.DataFrame(R);z.to_csv(OUT/'tw_layer3.csv',index=False,encoding='utf-8-sig',float_format='%.2f');C=['做法','到期前'];print('原本樣本',len(A),'籃，上櫃',len(U),'籃');print(z[C+['勝率','平均','賠均','最差','日中位','平均日','每240日',*[e+a for e in E4_ for a in ('勝率','平均')],'原本年化','原本回撤','原本同回撤年化']].round(1).to_string(index=False));print();print(z[C+['上櫃勝率','上櫃平均','上櫃賠均','上櫃最差','上櫃平均日','上櫃年化','上櫃回撤','上櫃同回撤年化']].round(1).to_string(index=False));v=z.iloc[2:];print('\n和固定多抱、假訊號比');print(v[C+['續抱籃','多抱日','勝率','平均','固定勝率','固定平均','假勝率','假平均','贏過假','上櫃勝率','上櫃平均','上櫃固定勝率','上櫃固定平均','上櫃假勝率','上櫃假平均','上櫃贏過假']].round(1).to_string(index=False))
    b=z.iloc[0];one=(v.勝率>=70)&(v.平均>=10)&(v[[e+'勝率' for e in E4_]]>=60).all(axis=1);two=(v.上櫃勝率>=70)&(v.上櫃平均>=10);three=np.logical_and.reduce([(v[a+'平均']>=v[a+'固定平均']+1)&(v[a+'勝率']>=v[a+'固定勝率']-1)&(v[a+'平均']>=v[a+'假平均']+.5) for a in ('','上櫃')]);four=(v.原本同回撤年化>=b.原本年化)&(v.上櫃同回撤年化>=b.上櫃年化);print('\n標準');print(v[C].assign(一=one,二=two,三=three,四=four,全部=one&two&three&four).to_string(index=False))
    # 抱滿 N 日
    Q=[]
    for n_ in (60,80,100,120,140,160,180,200,240):o=line(f'{n_}日',full(n_));o['組']='天數';Q.append(o)
    for lab,L,sm in (('第21至40名','第21至40名',TW),*((x,x,TW) for x in (*CUTS,*LATE)),('只用上市','只用上市',TW),('只用上櫃 2011 年以後','只用上櫃','台股new'),('隨機電子','隨機',TW)):i=s.pick(L,sm);r,d=s.leave(i,full(120));g=h.月份.iloc[i].map(ERAS4).to_numpy();Q.append(dict(做法=lab,組='變化',**stat2(r,d,s.size[i],g)))
    r,d=s.leave(A,full(120),fee=2);Q.append(dict(做法='成本加倍',組='變化',**stat2(r,d,s.size[A],seg)));q=pd.DataFrame(Q);q.to_csv(OUT/'tw_layer3_hold.csv',index=False,encoding='utf-8-sig',float_format='%.2f');a,c=q[q.組=='天數'],q[q.組=='變化'];print('\n抱滿 N 日');print(a[['做法','勝率','平均','賠均','最差',*[e+x for e in E4_ for x in ('勝率','平均')],'原本年化','原本回撤','上櫃勝率','上櫃平均','上櫃最差','上櫃年化','上櫃回撤']].round(1).to_string(index=False));print(c[['做法','籃','勝率','平均','賠均','最差',*[e+x for e in E4_ for x in ('勝率','平均')]]].round(1).to_string(index=False));m=a[a.做法.isin(['100日','120日','140日','160日','180日'])];print('標準七：11 種變化',int(((c.勝率>=70)&(c.平均>=10)).sum()),'/',len(c),'｜天數',bool(((m.勝率>=65)&(m.平均>=8)&(m.上櫃勝率>=65)&(m.上櫃平均>=8)).all()),'｜秒',round(time.time()-t0))
