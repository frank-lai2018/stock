"""第八十八階段：電子短期籃的穩健度。規則見 goal80/protocol.md 的亥之八十八。

用法：python tw_robust.py run 台股90|台股old|台股new | show
"""
import json,sys
ROB=sys.argv[1:];sys.argv=['x.py','_']
from tw_main import *
OUT=Path(__file__).resolve().parent/'goal80'
# 名稱：(名次, 晚幾天買, 停利, 最多幾日, 成本倍數, 市場)
CASE={'基準':(slice(0,20),0,.10,120,1,None),'第 21 至 40 名':(slice(20,40),0,.10,120,1,None),'前 10 檔':(slice(0,10),0,.10,120,1,None),'單數名次 10 檔':(slice(0,20,2),0,.10,120,1,None),'雙數名次 10 檔':(slice(1,20,2),0,.10,120,1,None),'晚 5 日買':(slice(0,20),5,.10,120,1,None),'晚 10 日買':(slice(0,20),10,.10,120,1,None),'晚 15 日買':(slice(0,20),15,.10,120,1,None),'停利 8%':(slice(0,20),0,.08,120,1,None),'停利 12%':(slice(0,20),0,.12,120,1,None),'停利 15%':(slice(0,20),0,.15,120,1,None),'最多 90 日':(slice(0,20),0,.10,90,1,None),'最多 150 日':(slice(0,20),0,.10,150,1,None),'成本加倍':(slice(0,20),0,.10,120,2,None),'只用上市':(slice(0,20),0,.10,120,1,'上市'),'只用上櫃':(slice(0,20),0,.10,120,1,'上櫃')}
def run12(nm):
    p=panel(nm);n=p.n;g=np.isin(groups(p.codes),['半導體','其他電子']);z=pd.read_pickle(cache/f'bar_state_{S20.index(nm)}.pkl');mo=np.array([d[:7] for d in p.dates]);me={mo[t]:t for t in range(n)};good=set(z['good']);f=[np.where(np.isfinite(p.o)&np.isfinite(p.c),p.o,p.last),p.last];R=[]
    m_=pd.read_csv(cache/'long_members.csv',dtype={'stock_id':str}).set_index('stock_id').market;twse={r[2] for r in json.loads((cache/'delisted/_twse.json').read_text(encoding='utf-8'))};mk=np.array([m_.get(str(c)) or ('上市' if str(c) in twse else '上櫃') for c in p.codes])
    for m,t in me.items():
        if not p.use[t] or t<250 or t+3>=n or m==mo[-1] or (nm=='台股old' and m=='2010-12'):continue
        for k,(rank,late,x,N,fee,market) in CASE.items():
            s=t+late
            if s+N+1>=n:continue
            q=np.flatnonzero(p.ok[:,t]&p.can[:,t+1]&g&((mk==market) if market else True))
            if len(q)<(80 if k.startswith('第 21') else 20):continue
            w=p.last[q][:,t-60:t+1];vol=np.nanstd(w[:,1:]/w[:,:-1]-1,axis=1);near=p.last[q,t]/np.nanmax(p.last[q][:,t-249:t+1],axis=1);r=pd.Series(-vol).rank(pct=True).to_numpy()+pd.Series(near).rank(pct=True).to_numpy();i=q[np.argsort(-r,kind='stable')]
            i=i[:20 if len(q)>=40 else 10][rank] if not k.startswith('第 21') else i[rank];i=i[p.can[i,s+1]]
            if len(i)<5:continue
            O,B=(v.mean(0) for v in path(p,f,i,s,N+3));net=lambda v:COST(v)-(fee-1)*.008;c=net(B);h=np.flatnonzero(c[:N]>=x);d=int(h[0])+1 if len(h) else N
            R.append(dict(樣本=nm,月份=m,做法=k,允許=m in good,r=net(O[d]),日=d+1,深=float(c[:d].min())))
    pd.DataFrame(R).to_pickle(cache/f'tw_robust_{TW.index(nm)}.pkl')
if __name__=='__main__':
    if not ROB:sys.exit(__doc__)
    table();t0=time.time()
    if ROB[0]=='run':
        for nm in ROB[1:]:run12(nm);print(nm,round(time.time()-t0),'秒',flush=True)
    if ROB[0]=='show':
        z=pd.concat([pd.read_pickle(cache/f'tw_robust_{k}.pkl') for k in range(3)],ignore_index=True);z['段']=z.月份.map(ERAS4);z.to_csv(OUT/'tw_robust.csv',index=False,encoding='utf-8-sig',float_format='%.4f');R=[]
        for lab,x in [*((k,z[(z.做法==k)&z.允許]) for k in CASE),('不看大盤',z[z.做法=='基準'])]:
            r=dict(做法=lab,籃=len(x),勝率=(x.r>0).mean()*100,平均=x.r.mean()*100,最差=x.r.min()*100,日中位=x.日.median());[r.update({e:(q>0).mean()*100,e+'平均':q.mean()*100}) for e in E4_ if len(q:=x[x.段==e].r)];R.append(r)
        t=pd.DataFrame(R);t.to_csv(OUT/'tw_robust_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f');v=t[~t.做法.isin(['基準','不看大盤'])];ok=(v.勝率>=80)&(v.平均>=4);late=((v[E4_[1:]]>=70)|v[E4_[1:]].isna()).all(axis=1);swap=v[v.做法.isin(['第 21 至 40 名','單數名次 10 檔','雙數名次 10 檔'])];print(t.round(1).to_string(index=False));print('\n15 種變化達到 80%、+4%：',int(ok.sum()),'；2001 年以後有資料的各段至少 70%：',int(late.sum()),'（只用上櫃無 2001–2010 年資料）；換一批股票三種都達到 78%、+4%：',bool(((swap.勝率>=78)&(swap.平均>=4)).all()),'；穩健：',bool(ok.sum()>=12 and late.all() and ((swap.勝率>=78)&(swap.平均>=4)).all()))
