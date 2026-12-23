"""第三十四階段：C1 第二批（大跌後月線站回均線，買 S1 名單）用第二批新市場檢驗。規則見 goal80/protocol.md 的亥之三十四。

用法：python book_c1_new.py run 市場 | show | account 市場 | accshow
市場為 韓國、印度、東南亞、拉丁美洲、北歐、美國中型、美國小型
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
FRESH=sys.argv[1:];sys.argv=['book_c1_world.py','_']
from book_c1_world import *
sys.argv=['book_abroad2.py','_']
from book_abroad2 import NEW7,FLOOR,own_calendar
from book_now import months
def load(mk):
    """面板、從指數有資料的第一天起的指數、每檔是否交易滿一年、成交額下限。"""
    p=Panel(f'y{NEW7.index(mk)}');first=int(np.argmax(np.isfinite(p.index)));p.index=pd.Series(p.index).ffill().to_numpy();p.allow=np.ones(p.n,bool);tail=[s.rsplit('.',1)[1] if '.' in s else '' for s in p.codes.astype(str)];full,amt=own_calendar(np.isfinite(p.c),p.value,tail);least=np.array([FLOOR[x][0] for x in tail]);return p,first,full,amt,least
def lists(p,t,full,amt,least):
    """t 日收盤後的三種名單。合格股票不到 40 檔時為 None。"""
    ok=np.flatnonzero(full[:,t]&(amt[:,t]>=least)&p.can[:,t+1]&np.isfinite(p.c[:,t]))
    if len(ok)<40:return None
    r=p.last[ok][:,t-59:t+1]/p.last[ok][:,t-60:t]-1;e=pd.Series(-np.nanstd(r,axis=1)).rank(pct=True).to_numpy()+pd.Series(p.last[ok,t]/np.nanmax(p.last[ok][:,max(0,t-249):t+1],axis=1)).rank(pct=True).to_numpy();return {'S1 名單':ok[np.argsort(-e,kind='stable')[:20]],'成交額':ok[np.argsort(-amt[ok,t],kind='stable')[:20]],'全部合格':ok}
def signals_of(p,first):
    """每次大跌的 (觸發日, 乙, 戊)，位置為面板的日期。"""
    s=pd.Series(p.index[first:].astype(float),index=p.dates[first:]);return [(T+first,S[1]+first if S[1] is not None else None,S[4]+first if S[4] is not None else None) for T,S in events(s)]
if __name__=='__main__':
    table();what=FRESH[0]
    if what=='run':
        mk=FRESH[1];p,first,full,amt,least=load(mk);rows=[]
        for T,b,e in signals_of(p,first):
            for way,t in (('乙',b),('戊',e)):
                if t is None:rows.append(dict(市場=mk,觸發=p.dates[T],時機=way,進場='',選股='沒有訊號'));continue
                if t+721>=p.n:rows.append(dict(市場=mk,觸發=p.dates[T],時機=way,進場=p.dates[t],選股='資料未滿 720 日'));continue
                Q=lists(p,t,full,amt,least)
                if Q is None:rows.append(dict(市場=mk,觸發=p.dates[T],時機=way,進場=p.dates[t],選股='合格不到 40 檔'));continue
                q=p.index[t+1:t+721]/p.index[t];hit=(q>=1.3).any();u=COST(1.3) if hit else COST(q[-1])
                for nm,i in Q.items():x,d=sell(p.paths(i,np.full(len(i),t),720),.3);rows.append(dict(市場=mk,觸發=p.dates[T],時機=way,進場=p.dates[t],選股=nm,檔數=len(i),勝率=(x>0).mean()*100,每筆=x.mean()*100,最差=x.min()*100,天數=d.mean(),指數=u*100))
        pd.DataFrame(rows).to_pickle(cache/f'book_c1_new_{NEW7.index(mk)}.pkl');print(mk,'大跌',len({r['觸發'] for r in rows}),'次')
    if what=='show':
        z=pd.concat([pd.read_pickle(cache/f'book_c1_new_{k}.pkl') for k in range(7)],ignore_index=True);z.to_csv(OUT/'c1_new.csv',index=False,encoding='utf-8-sig',float_format='%.2f');x=z[z.勝率.notna()];f=lambda v:pd.Series(dict(事件=len(v),勝率=v.勝率.mean(),每筆=v.每筆.mean(),虧損事件=(v.每筆<0).sum(),達八成=(v.勝率>=80).mean()*100,最差事件=v.每筆.min(),指數勝率=(v.指數>0).mean()*100,指數每筆=v.指數.mean()));print('七個市場');print(x.groupby(['時機','選股']).apply(f,include_groups=False).round(1).to_string());print('\n不含美國');print(x[~x.市場.str.startswith('美國')].groupby(['時機','選股']).apply(f,include_groups=False).round(1).to_string());y=x.assign(格=[f'{a:.0f}/{b:+.1f}' for a,b in zip(x.勝率,x.每筆)]);print(y[y.選股!='全部合格'].pivot(index=['市場','觸發'],columns=['時機','選股'],values='格').to_string());print(z[z.勝率.isna()][['市場','觸發','時機','進場','選股']].to_string(index=False));g=x[(x.時機=='戊')&(x.選股=='S1 名單')];print('標準　勝率 80',g.勝率.mean()>=80,'每筆 15',g.每筆.mean()>=15,'虧損事件不超過四分之一',(g.每筆<0).mean()<=.25)
    if what=='account':
        mk=FRESH[1];p,first,full,amt,least=load(mk);st=months(p.dates[first:].astype(str),p.index[first:]);st.index=st.index.str[:7];C=calm_at(p,month_ends(p),60);use={}
        for t,v in C.items():
            if t<first+250:continue
            x=st.loc[p.dates[t][:7]];use[t]=v if x.run<20 and x.gap>=10 and not (x.ago<10 and x.prev>=15) else []
        extra={}
        for T,b,e in signals_of(p,first):
            if e is not None and e+1<p.n:
                Q=lists(p,e,full,amt,least)
                if Q is not None:extra[e]=[int(k) for k in Q['S1 名單']]
        rows=[]
        for t in sorted(use)[:12:3]:
            y=(pd.Timestamp(p.dates[-1])-pd.Timestamp(p.dates[t])).days/365.25;a,b=(quality(together(p,use,t,p.n-1,x,.3)[0],y) for x in (None,extra));rows.append(dict(市場=mk,起始=p.dates[t][:7],S1年化=a[0],S1回撤=a[1],加第二批年化=b[0],加第二批回撤=b[1],訊號數=sum(k>=t for k in extra)))
        pd.DataFrame(rows).to_pickle(cache/f'book_c1_new_acc_{NEW7.index(mk)}.pkl');print(mk,'訊號',[p.dates[k] for k in extra])
    if what=='accshow':
        t=pd.concat([pd.read_pickle(cache/f'book_c1_new_acc_{k}.pkl') for k in range(7)]);t.to_csv(OUT/'c1_new_account.csv',index=False,encoding='utf-8-sig',float_format='%.2f');g=t.groupby('市場',sort=False).mean(numeric_only=True);print(g.round(2).to_string());print(g.mean().round(2).to_dict());print('年化不低於 S1',int((g.加第二批年化>=g.S1年化-1e-9).sum()),'/ 7','平均回撤變化',round((g.加第二批回撤-g.S1回撤).mean(),2))
    if what=='all':
        # 所有樣本的戊合併，同一市場同一進場日只算一次，並和同時買當地指數比較。都是漲 30% 賣、最長 720 日
        a=pd.read_csv(OUT/'c1_picks.csv',encoding='utf-8-sig');a=a[(a.進場.str[0]=='戊')&(a.選股=='S1 排名')&(a.賣出=='漲30%')].rename(columns={'訊號':'日'})[['市場','觸發','日','勝率','每筆','最差']];b=pd.read_csv(OUT/'nineties_c1.csv',encoding='utf-8-sig');b=b[(b.時機=='戊')&(b.選股=='S1 名單')].rename(columns={'進場':'日'}).assign(市場='台股')[['市場','觸發','日','勝率','每筆','最差']];c=pd.read_csv(OUT/'c1_new.csv',encoding='utf-8-sig');c=c[(c.時機=='戊')&(c.選股=='S1 名單')].rename(columns={'進場':'日'})[['市場','觸發','日','勝率','每筆','最差']]
        z=pd.concat([a.assign(批='台股與舊七個市場'),b.assign(批='台股 1990 年代'),c.assign(批='新七個市場')],ignore_index=True).sort_values(['市場','日','觸發'],ascending=[True,True,False]).drop_duplicates(['市場','日'])   # 同一個進場日取最近的一次大跌
        n9=pd.read_csv(cache/'index_1990.csv').set_index('trade_date').close;w=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;tw=pd.concat([n9,w[w.index>n9.index[-1]]]);U=[];lag=[]
        for r in z.itertuples():
            if r.市場=='台股':s=tw
            elif r.市場 in NEW7:q=np.load(cache/f'book_y{NEW7.index(r.市場)}.npz');s=pd.Series(q['index'].astype(float),index=q['dates'].astype(str)).ffill()
            else:q=np.load(cache/('book_us.npz' if r.市場=='美股' else f'book_x{NAMES9.index(r.市場)-3}.npz'));s=pd.Series(q['index'].astype(float),index=q['dates'].astype(str))
            k=int(np.searchsorted(s.index,r.日,side='right'))-1;q=s.to_numpy(float)[k+1:k+721]/s.iloc[k];U.append((COST(1.3) if (q>=1.3).any() else COST(q[-1]))*100);lag.append((pd.Period(r.日[:7],'M')-pd.Period(r.觸發[:7],'M')).n)
        z['指數']=U;z['等幾個月']=lag;z['區']=np.where(z.市場=='台股','台股',np.where(z.市場.isin(NEW7),'新七個市場','舊七個市場'));z.sort_values(['區','市場','日']).drop(columns='批').to_csv(OUT/'c1_second_all.csv',index=False,encoding='utf-8-sig',float_format='%.2f');f=lambda v:pd.Series(dict(進場=len(v),S1勝率=v.勝率.mean(),S1每筆=v.每筆.mean(),S1平均虧損=(v.每筆<0).sum(),S1達八成=(v.勝率>=80).mean()*100,指數獲利=(v.指數>0).mean()*100,指數每筆=v.指數.mean(),指數虧損次數=(v.指數<=0).sum(),等待中位=v.等幾個月.median(),等待最長=v.等幾個月.max()));print(pd.concat([z.groupby('區').apply(f,include_groups=False),z.assign(區='全部').groupby('區').apply(f,include_groups=False)]).round(1).to_string());print(z[(z.每筆<5)|(z.指數<=0)][['市場','觸發','日','勝率','每筆','指數']].round(1).to_string(index=False));print('指數較好的次數',int((z.指數>z.每筆).sum()),'/',len(z),'｜未走完 720 日的',z[z.日>'2023-12'][['市場','日']].to_numpy().tolist())
