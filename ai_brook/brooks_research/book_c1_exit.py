"""第四十階段：C1 第二批的八種賣法。規則見 goal80/protocol.md 的亥之四十。

用法：python book_c1_exit.py run 組 | show　組為 台股、舊1、舊2、美股、新1、新2、新3
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
SELL=sys.argv[1:];sys.argv=['book_c1_new.py','_']
from book_c1_new import *
flat=lambda x,n:np.full(n,x,'float32');NO=9.
WAYS8=[('漲 20%',flat(.2,720),NO),('漲 30%，現行',flat(.3,720),NO),('漲 40%',flat(.4,720),NO),('漲 50%',flat(.5,720),NO),('漲 50%，960 日',flat(.5,960),NO),('S1 整套，有停損',SPEED['中'],.40),('S1 停利，不停損',SPEED['中'],NO),('漲 30%，停損 40%',flat(.3,720),.40)]
GROUP={'台股':['台股'],'舊1':['日本','英國','歐陸'],'舊2':['香港','澳洲','加拿大'],'美股':['美股'],'新1':['韓國','印度','東南亞'],'新2':['拉丁美洲','北歐'],'新3':['美國中型','美國小型']}
def ranked(p,t,ok):
    r=p.last[ok][:,t-59:t+1]/p.last[ok][:,t-60:t]-1;e=pd.Series(-np.nanstd(r,axis=1)).rank(pct=True).to_numpy()+pd.Series(p.last[ok,t]/np.nanmax(p.last[ok][:,max(0,t-249):t+1],axis=1)).rank(pct=True).to_numpy();return ok[np.argsort(-e,kind='stable')[:20]]
def sold(M,al,we,g,S):
    L=min(len(g),M[3].shape[1]);r,d,_,_,h=play(tuple(m[:,:L] for m in M),al[:,:L],we[:,:L],None,(g[:L],g[:L]),0,None,S=S);return r,d,h
if __name__=='__main__':
    table();t0=time.time()
    if SELL[0]=='run':
        z=pd.read_csv(OUT/'c1_second_all.csv',encoding='utf-8-sig');z=z[z.市場.isin(GROUP[SELL[1]])];rows=[];P={};n9=pd.read_csv(cache/'index_1990.csv').set_index('trade_date').close;w=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;tw=pd.concat([n9,w[w.index>n9.index[-1]]])
        for e in z.itertuples():
            nm=e.市場;key=nm if nm!='台股' else 'n90' if e.日<'2001' else 'old' if e.日<'2010-06' else 'new'
            if key not in P:
                if nm=='台股':p=Panel('n90') if key=='n90' else pool(key);P[key]=(p,None,None,None)
                elif nm in NEW7:p,_,full,amt,least=load(nm);P[key]=(p,full,amt,least)
                else:p,_=sample(nm);P[key]=(p,None,None,None)
            p,full,amt,least=P[key];t=int(np.searchsorted(p.dates,e.日,side='right'))-1;live=np.isfinite(p.c)
            if nm in NEW7:i=lists(p,t,full,amt,least)['S1 名單']
            elif key=='n90':i=calm_at(p,[t],20)[t]
            else:
                lo=2e7 if nm=='台股' else 5e6 if nm=='美股' else MARKET[nm][1];a=max(0,t-249);enough=(live[:,a:t+1].sum(1)>=245) if t>=250 else live[:,a:t+1].mean(1)>=.95;ok=np.flatnonzero(enough&(p.amount[:,t]>=lo)&p.can[:,t+1]&live[:,t]);i=ranked(p,t,ok)
            L=min(960,p.n-1-t);M=p.paths(i,np.full(len(i),t),L);we=np.repeat(week_end(p.dates)[None,t+1:t+1+L],len(i),0);al=np.ones_like(we);s=tw if nm=='台股' else pd.Series(p.index.astype(float),index=p.dates).ffill();k=int(np.searchsorted(s.index,e.日,side='right'))-1;q=(s.to_numpy(float)[k+1:k+961]/s.iloc[k]).astype('float32');I=(q[None],q[None],np.r_[1.,q[:-1]].astype('float32')[None],q[None]);wi=week_end(s.index.to_numpy(str))[None,k+1:k+1+len(q)]
            for lab,g,S in WAYS8:r,d,h=sold(M,al,we,g,S);a,b,c=sold(I,np.ones_like(wi),wi,g,S);rows.append(dict(市場=nm,日=e.日,賣法=lab,勝率=(r>0).mean()*100,每筆=r.mean()*100,最差=r.min()*100,天數=d.mean(),停損=(h==2).mean()*100,指數=a[0]*100,指數天數=b[0],完整=L>=len(g),公布勝率=e.勝率,公布每筆=e.每筆,公布指數=e.指數))
        pd.DataFrame(rows).to_pickle(cache/f'book_c1_exit_{list(GROUP).index(SELL[1])}.pkl');x=pd.DataFrame(rows);x=x[x.賣法=='漲 30%，現行'];print(SELL[1],len(x),'次　與公布不同　S1',int((((x.每筆-x.公布每筆).abs()>.06)|((x.勝率-x.公布勝率).abs()>.06)).sum()),'大盤',int(((x.指數-x.公布指數).abs()>.06).sum()),round(time.time()-t0),'秒')
    if SELL[0]=='show':
        x=pd.concat([pd.read_pickle(cache/f'book_c1_exit_{k}.pkl') for k in range(7)],ignore_index=True);x['組']=np.where(x.市場.isin(NEW7),'驗證','挑選');x.drop(columns=['公布勝率','公布每筆','公布指數']).to_csv(OUT/'c1_exit.csv',index=False,encoding='utf-8-sig',float_format='%.2f');N=[a for a,_,_ in WAYS8];f=lambda v:pd.Series(dict(進場=len(v),勝率=v.勝率.mean(),每筆=v.每筆.mean(),平均虧損=(v.每筆<0).sum(),最差事件=v.每筆.min(),單檔最差=v.最差.min(),天數=v.天數.mean(),停損比例=v.停損.mean(),大盤獲利=(v.指數>0).mean()*100,大盤平均=v.指數.mean(),大盤最差=v.指數.min(),大盤天數=v.指數天數.mean(),未完整=(~v.完整).sum()))
        for g in ('挑選','驗證'):print('\n'+g);print(x[x.組==g].groupby('賣法').apply(f,include_groups=False).reindex(N).round(1).to_string())
        print('\n全部');a=x.groupby('賣法').apply(f,include_groups=False).reindex(N);print(a.round(1).to_string());a.reset_index().to_csv(OUT/'c1_exit_summary.csv',index=False,encoding='utf-8-sig',float_format='%.2f');d=x[x.組=='挑選'].groupby('賣法').apply(f,include_groups=False).reindex(N);v=x[x.組=='驗證'].groupby('賣法').apply(f,include_groups=False).reindex(N);b='漲 30%，現行';c=d[d.勝率>=80].每筆.idxmax();e=d[d.大盤獲利>=90].大盤平均.idxmax();print('S1 名單選中',c,'通過',bool(c!=b and v.勝率[c]>=80 and v.每筆[c]>=v.每筆[b]+2),'｜大盤選中',e,'通過',bool(e!=b and v.大盤獲利[e]>=90 and v.大盤平均[e]>=v.大盤平均[b]+2))
