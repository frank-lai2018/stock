"""第四十一階段：S1 帳戶同一產業最多幾檔。規則見 goal80/protocol.md 的亥之四十一。原名 book_sector.py，後來被第七十三階段的同名程式蓋掉，由 git 歷史救回並改名。

用法：python book_samesector.py run 台股old|台股new|美股 | show
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
SEC=sys.argv[1:];sys.argv=['book_slots.py','_']
from book_slots import *
CAPS=[None,3,4,6];G41,S41=SPEED['中'],.40
def groups_of(nm,codes):
    """每檔股票的產業。查不到的各自獨立。"""
    if nm=='美股':m=pd.read_csv(cache/'us/_members.csv');d=dict(zip(m.symbol.str.replace('.','-',regex=False),m.sector))
    else:
        import csv
        from goal_snapshot import pull
        d={r['stock_id']:r['industry'] for r in csv.DictReader(open(cache/'long_members.csv',encoding='utf-8-sig'))};q=pull("select stock_id,industry from stock where security_type='stock' and industry is not null",dtype=str);d.update(dict(zip(q.stock_id,q.industry)))
    return np.array([d.get(str(c)) or f'獨立{k}' for k,c in enumerate(codes)])
def capped(p,use,start,end,ind,cap,slots=20):
    """S1 帳戶，同一產業的持股加上待買不超過 cap 檔。cap 為 None 時與 together 相同。"""
    cash=1.;pos={};due=[];n=end-start+1;nav=np.ones(n);we=week_end(p.dates);T=0;top=[];worth=lambda q,x:q['a']*(x/q['e']*.999/1.001-.006)
    for d in range(start,end+1):
        free=cash;eq=nav[d-start-1] if d>start else 1.
        for i in due:
            if i in pos or not p.can[i,d] or sum(q['b'] for q in pos.values())+eq/slots>eq*1.0001 or eq/slots>free*1.0001:continue
            free-=eq/slots;cash-=eq/slots;pos[i]=dict(u=d,e=float(p.o[i,d]),a=eq/slots,b=eq/slots,sell=False)
        due=[]
        for i,q in list(pos.items()):
            j=d-q['u'];px=None;live=np.isfinite(p.c[i,d])
            if live:
                o,h=float(p.o[i,d]),float(p.h[i,d]);goal=q['e']*(1+G41[j])
                if q['sell']:px=o
                elif h>=goal*(1-EPS):px=max(goal,o) if j and G41[j]<G41[j-1] else goal
            if px is None and j>=len(G41)-1:px=float(p.last[i,d])
            if px is None and live and we[d] and float(p.c[i,d])<=q['e']*(1-S41)*(1+EPS):q['sell']=True
            if px is not None:cash+=worth(q,px);T+=1;del pos[i]
        nav[d-start]=cash+sum(worth(q,float(p.last[i,d])) for i,q in pos.items())
        if d<end and d in use:
            room=slots-len(pos);cnt={}
            for i in pos:cnt[ind[i]]=cnt.get(ind[i],0)+1
            for i in use[d]:
                i=int(i)
                if room<=0:break
                if i in pos or cap and cnt.get(ind[i],0)>=cap:continue
                due.append(i);cnt[ind[i]]=cnt.get(ind[i],0)+1;room-=1
            if cnt:top.append(max(cnt.values()))
    return nav,T,np.mean(top),max(top)
if __name__=='__main__':
    table();t0=time.time()
    if SEC[0]=='run':
        nm=SEC[1];p,use=sample(nm);ind=groups_of(nm,p.codes);rows=[]
        for cap in CAPS:
            for t in sorted(use)[:12:3]:nav,T,a,b=capped(p,use,t,p.n-1,ind,cap);y=(pd.Timestamp(p.dates[-1])-pd.Timestamp(p.dates[t])).days/365.25;r,q=quality(nav,y);rows.append(dict(樣本=nm,上限=cap or 99,起始=p.dates[t][:7],年化=r,最大回撤=q,最差一年=worst12(nav),交易數=T,同產業平均最多=a,同產業最多=b))
        pd.DataFrame(rows).to_pickle(cache/f'book_sector_{nm}.pkl');print(nm,round(time.time()-t0),'秒')
    if SEC[0]=='show':
        t=pd.concat([pd.read_pickle(cache/f'book_sector_{k}.pkl') for k in ('台股old','台股new','美股')]);t.to_csv(OUT/'samesector.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=t.groupby(['樣本','上限'],sort=False)[['年化','最大回撤','最差一年','交易數','同產業平均最多','同產業最多']].mean();print(g.round(2).to_string());b=g.xs(99,level='上限')
        for c in (3,4,6):x=g.xs(c,level='上限');a,q=(x.年化-b.年化),(x.最大回撤-b.最大回撤);print('上限',c,'年化差',a.round(2).to_dict(),'回撤差',q.round(2).to_dict(),'通過',bool((q>=0).all() and q.mean()>=2 and (a>=-.5).all()))
