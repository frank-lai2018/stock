"""第二階段：書中的強勢特徵是否愈多愈好。A 為週線突破 12 項，B 為每月趨勢強度 12 項，每項一分。

用法：python book_strength.py run old | run new | show
"""
import sys,time
from book_lib import *
A_NAMES=['大實體','影線短','收在最高附近','爆量三倍','遠離突破價5%','連三週收紅','低點不破前收','開高','微缺口','三年新高','先前買壓較大','突破前均線向上']
B_NAMES=['高低點墊高','六成收紅','實體少重疊','實體占比高','沒有特大棒','在均線上且不過遠','20週不碰均線','最大回檔小','沒連兩週在均線下','近4週創新高','長黑都被收復','穩定上升']
def weekly(p):
    O,H,L,C,end=frame(p,'W');live=np.isfinite(C);start=np.r_[0,end[:-1]+1];V=np.add.reduceat(p.value,start,axis=1);C=pd.DataFrame(C.T).ffill().to_numpy('float32').T;O,H,L=(np.where(live,x,C) for x in (O,H,L))
    Cp=lag(C);A=roll(np.maximum(H-L,np.maximum(np.abs(H-Cp),np.abs(L-Cp))),20,'mean',15);return O,H,L,C,V,ema(C),A,live,end
def breakouts(p):
    """週收盤首次站上 52 週最高價，附 12 項特徵。"""
    O,H,L,C,V,E,A,live,end=weekly(p);hh=lag(roll(H,52,'max'));far=lag(roll(H,156,'max',104));Cp=lag(C);body=C-O;rng=np.maximum(H-L,1e-9);tol=C*1e-6;any3=lambda x:roll(x.astype('float32'),3,'max')>0
    brk=live&(C>hh);fresh=brk&~(np.nan_to_num(lag(roll(brk.astype('float32'),4,'max',1)))>0);up=roll(np.maximum(body,0),20,'sum');dn=roll(np.maximum(-body,0),20,'sum')
    f=[body>=lag(A)-tol,body>=rng*2/3-tol,H-C<=.1*rng+tol,V>=3*lag(roll(V,20,'mean')),C>=hh*1.05-tol,roll((body>0).astype('float32'),3,'sum')==3,any3(L>=Cp*.995),any3(O>=Cp*1.005),L>=lag(H,2)-tol,C>far,lag(up)>=1.5*lag(dn),lag(E)>lag(E,11)]
    i,b=np.nonzero(fresh);t=end[b];g=t+1<p.n;i,b,t=i[g],b[g],t[g];g=p.ok[i,t]&p.can[i,t+1];i,b,t=i[g],b[g],t[g];d=pd.DataFrame(dict(i=i,t=t,**{k:x[i,b] for k,x in zip(A_NAMES,f)}));d['score']=d[A_NAMES].sum(axis=1);return d.sort_values(['t','i']).reset_index(drop=True)
def monthly(p):
    """每月最後交易日的趨勢強度，全部合格股票。只用已完成的週線。"""
    O,H,L,C,V,E,A,live,end=weekly(p);W=26;body=np.abs(C-O);rng=np.maximum(H-L,1e-9);hi,lo=np.maximum(O,C),np.minimum(O,C);over=np.maximum(np.minimum(hi,lag(hi))-np.maximum(lo,lag(lo)),0);S=lambda x:roll(np.nan_to_num(x),W,'sum')
    run=np.zeros(C.shape,'int16');k=np.zeros(p.S,int)
    for b in range(C.shape[1]):k=np.where(np.isfinite(E[:,b])&(L[:,b]>E[:,b]),k+1,0);run[:,b]=k
    low2=(C<E)&(lag(C)<lag(E));new=(H>=lag(roll(H,52,'max'))).astype('float32');ret=(H-L)/C
    r=[None]*12;r[0]=(roll(H,13,'max')>lag(roll(H,13,'max'),13))&(roll(L,13,'min')>lag(roll(L,13,'min'),13));r[1]=S((C>O).astype('float32'))>=.6*W;r[2]=-S(over)/np.maximum(S(body),1e-9);r[3]=S(body)/S(rng);r[4]=-roll(ret,W,'max')/roll(ret,W,'median');r[5]=(C>E)&(C-E<=3*A);r[6]=run>=20;r[8]=roll(low2.astype('float32'),W,'sum')==0;r[9]=roll(new,4,'max')>0
    m=pd.Series(p.dates).str[:7];last=np.flatnonzero(m.ne(m.shift(-1)));out=[];x=np.arange(W)-12.5;xx=(x**2).sum();cl=pd.DataFrame(p.last.T).pct_change(fill_method=None).to_numpy('float32').T
    for t in last:
        b=np.searchsorted(end,t,'right')-1
        if b<80 or t+1>=p.n:continue
        i=np.flatnonzero(p.ok[:,t]&p.can[:,t+1])
        if len(i)<60:continue
        w=C[i][:,b-W+1:b+1];dd=(1-w/np.maximum.accumulate(w,axis=1)).max(axis=1);y=np.log(w);y=y-y.mean(axis=1,keepdims=True);slope=(y*x).sum(axis=1)/xx;r2=np.where(slope>0,(slope**2*xx)/np.maximum((y**2).sum(axis=1),1e-12),-1)
        j=np.arange(b-W+1,b+1);bad=(O[i][:,j]-C[i][:,j])>=A[i][:,j-1];fixed=np.zeros(bad.shape,bool)
        for z in range(1,6):q=np.minimum(j+z,b);fixed|=(j+z<=b)[None]&(C[i][:,q]>H[i][:,j])
        rank=lambda v:pd.Series(v).rank(pct=True).to_numpy()>2/3;col=lambda q:r[q][i,b]
        f=[col(0),col(1),rank(col(2)),rank(col(3)),rank(col(4)),col(5),col(6),rank(-dd),col(8),col(9),~(bad&~fixed).any(axis=1),rank(r2)&(slope>0)]
        g=pd.DataFrame(dict(i=i,t=t,**dict(zip(B_NAMES,f))));g['score']=g[B_NAMES].sum(axis=1);g['dd']=dd
        c=p.last[i][:,t-249:t+1] if t>=249 else p.last[i][:,:t+1];g['calm']=pd.Series(-np.nanstd(cl[i][:,t-59:t+1],axis=1)).rank(pct=True).to_numpy()+pd.Series(p.last[i,t]/np.nanmax(c,axis=1)).rank(pct=True).to_numpy();out.append(g)   # H2 的選股分數，供比較
    return pd.concat(out,ignore_index=True)
def run(tag):
    p=Panel(tag);lo,hi=('2001','2011') if tag=='old' else ('2011','2099')
    for name,d in (('A',breakouts(p)),('B',monthly(p))):
        d['date']=p.dates[d.t];d=d[(d.date>=lo)&(d.date<hi)&(d.t+481<p.n)].reset_index(drop=True);d['era']=era(d.date.to_numpy(str));d=pd.concat([d,outcomes(p,d.i,d.t)],axis=1)
        if name=='A':
            c=controls(p,d.t);z=outcomes(p,c.ravel(),np.repeat(d.t.to_numpy(),3));
            for k in z:d['c_'+k]=(z[k]>0 if k=='h2r' else z[k]).to_numpy(float).reshape(-1,3).mean(axis=1)
        d.to_pickle(cache/f'book_strength_{name}_{tag}.pkl');print(tag,name,len(d),'筆',round(time.time()-t0),'秒',flush=True)
if __name__=='__main__':
    table();t0=time.time()
    if sys.argv[1]=='run':run(sys.argv[2])
    if sys.argv[1]=='show':
        A,B=(pd.concat([pd.read_pickle(cache/f'book_strength_{x}_{k}.pkl') for k in ('old','new')],ignore_index=True) for x in 'AB');pct=lambda v:v.mean()*100
        def groups(d,cuts):
            """依分數分成低、中、高三組，各約三分之一。"""
            d=d.assign(組=np.select([d.score<=cuts[0],d.score<=cuts[1]],['低','中'],'高'));g=d.groupby(['era','組']).agg(筆數=('w20','size'),先漲20=('w20',pct),均值=('r20',pct),H2勝率=('h2r',lambda v:(v.dropna()>0).mean()*100),H2均值=('h2r',pct)).unstack();return g
        for nm,d,F in (('A 突破強度',A,A_NAMES),('B 趨勢強度',B,B_NAMES)):
            cuts=[int(d.score.quantile(q)) for q in (1/3,2/3)];cuts[1]=max(cuts[1],cuts[0]+1);print(f'\n【{nm}】分數分布',d.score.value_counts().sort_index().to_dict(),'分組：≤',cuts[0],'／≤',cuts[1],'／以上');g=groups(d,cuts);print(g[['筆數','先漲20','均值','H2勝率','H2均值']].reindex(ERAS).round(1).to_string());h=g['先漲20'].reindex(ERAS);print('高減低',(h['高']-h['低']).round(1).to_dict(),'平均',round((h['高']-h['低']).mean(),1))
            o=[]
            for k in F:
                r=dict(特徵=k,比例=d[k].mean()*100)
                for e in ERAS:x=d[d.era==e];r[e]=(x[x[k]].w20.mean()-x[~x[k]].w20.mean())*100;y=x[x.h2r.notna()];r['H2 '+e]=((y[y[k]].h2r>0).mean()-(y[~y[k]].h2r>0).mean())*100
                o.append(r)
            q=pd.DataFrame(o);q['平均']=q[list(ERAS)].mean(axis=1);q['H2平均']=q[['H2 '+e for e in ERAS]].mean(axis=1);print('每項特徵：有減沒有，先漲20%的機率差，與 H2 出場勝率差');print(q.sort_values('平均',ascending=False).round(1).to_string(index=False));q.to_csv(OUT/f'book_strength_{nm[0]}.csv',index=False,encoding='utf-8-sig',float_format='%.2f')
        print('\n突破事件 vs 同日隨機');print(A.groupby('era').agg(n=('w20','size'),先漲20=('w20',pct),隨機=('c_w20',pct),均值=('r20',pct),隨機均值=('c_r20',pct)).reindex(ERAS).round(1).to_string());hi=A[A.score>=A.score.quantile(2/3)];print('高分突破 vs 隨機',{e:(round(pct(x.w20),1),round(pct(x.c_w20),1),len(x)) for e,x in hi.groupby('era')})
        pick=lambda by,asc:B.sort_values(['t',*by],ascending=[True,*asc],kind='stable').groupby('t').head(10);T=pick(['score','dd'],[False,True]);H=pick(['calm'],[False]);print('\n每月前 10 檔：B 分數 vs H2 選股 vs 全部合格')
        o=[]
        for nm,x in (('B 前10',T),('H2 前10',H),('全部合格',B)):
            for e in ERAS:y=x[x.era==e];z=y.h2r.dropna();o.append(dict(選法=nm,時期=e,筆數=len(y),先漲20=pct(y.w20),均值20=pct(y.r20),H2筆數=len(z),H2勝率=(z>0).mean()*100,H2均值=pct(z),天數=y.h2d.mean()))
        print(pd.DataFrame(o).pivot(index='時期',columns='選法',values=['H2筆數','先漲20','均值20','H2勝率','H2均值','天數']).reindex(ERAS).round(1).to_string());print('重疊檔數比例',round(len(T.merge(H,on=['i','t']))/len(T)*100,1))
