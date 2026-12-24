"""第二十六階段：C1 拿到美股與六個新市場，四種進場時機。

用法：python book_c1_world.py run 市場 | show
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
WORLD=sys.argv[1:];sys.argv=['book_slots.py','_']
from book_slots import *
from book_second import events
from book_abroad import MARKET
SEVEN=['美股','日本','英國','歐陸','香港','澳洲','加拿大'];WAY=['甲 觸發就買','乙 第一次站上60日線','丙 第二次站上','丁','戊 站回月均線']
def sell(M,a):
    """漲到 1+a 就賣，否則最後一天收盤賣。開盤已超過仍以目標價計算，和台股 C1 相同。"""
    h,l,o,c=M;hit=h>=1+a-1e-7;j=np.where(hit.any(1),hit.argmax(1),c.shape[1]-1);return COST(np.where(hit.any(1),1+a,c[np.arange(len(c)),j])),j+1
if __name__=='__main__':
    table()
    if WORLD[0]=='run':
        nm=WORLD[1];p,_=sample(nm);least,floor=(5e6,5) if nm=='美股' else MARKET[nm][1:];s=pd.Series(p.index.astype(float),index=p.dates);live=np.isfinite(p.c);R=np.where(p.amount>0,p.amount,0);full_year=roll(live.astype('float32'),250,'sum')>=245;rows=[]
        z=np.load(cache/('book_us.npz' if nm=='美股' else f'book_x{NAMES9.index(nm)-3}.npz'))
        for T,S in events(s):
            for way,sig in zip(WAY,S):
                if way=='丁' or sig is None or sig+721>=p.n:continue
                t=int(sig);ok=np.flatnonzero(full_year[:,t]&(R[:,t]>=least)&p.can[:,t+1]&live[:,t])
                if len(ok)<40:continue
                top=ok[np.argsort(-R[ok,t],kind='stable')[:20]];q=p.index[t+1:t+721]/p.index[t]
                for a,lab in ((.3,'漲30%'),(.5,'漲50%')):
                    x,dx=sell(p.paths(top,np.full(20,t),720),a);y,_=sell(p.paths(ok,np.full(len(ok),t),720),a);h=np.flatnonzero(q>=1+a);u=COST(1+a) if len(h) else COST(q[-1]);rows.append(dict(市場=nm,觸發=p.dates[T],進場=way,訊號=p.dates[t],賣出=lab,合格=len(ok),勝率=(x>0).mean()*100,每筆=x.mean()*100,最差=x.min()*100,天數=dx.mean(),全部勝率=(y>0).mean()*100,全部每筆=y.mean()*100,指數=u*100))
        pd.DataFrame(rows).to_pickle(cache/f'book_c1_world_{SEVEN.index(nm)}.pkl');print(nm,'事件',len({r['觸發'] for r in rows}),len(rows))
    if WORLD[0]=='show':
        z=pd.concat([pd.read_pickle(cache/f'book_c1_world_{k}.pkl') for k in range(7)],ignore_index=True);z.to_csv(OUT/'c1_world.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print('有完整資料的事件',z[z.進場==WAY[1]].groupby('市場').觸發.nunique().to_dict())
        for lab in ('漲30%','漲50%'):
            x=z[z.賣出==lab];g=x.groupby('進場').agg(事件=('觸發','size'),勝率=('勝率','mean'),每筆=('每筆','mean'),達八成的事件=('勝率',lambda v:(v>=80).mean()*100),最差=('最差','min'),天數=('天數','mean'),全部勝率=('全部勝率','mean'),全部每筆=('全部每筆','mean'),指數勝率=('指數',lambda v:(v>0).mean()*100),指數每筆=('指數','mean'));print('\n'+lab+'，各次事件平均');print(g.round(1).to_string());k=x.pivot_table(index=['市場','觸發'],columns='進場',values=['勝率','每筆']).dropna();print('四種訊號都有的事件',len(k));print(k.mean().unstack(0).round(1).to_string())
        x=z[(z.賣出=='漲30%')].assign(格=lambda v:[f'{a:.0f}/{b:+.1f}' for a,b in zip(v.勝率,v.每筆)]);print();print(x.pivot(index=['市場','觸發'],columns='進場',values='格').to_string())
    if WORLD[0]=='pick':
        # 三種選股在同一批事件的比較。台股用含下市公司的面板，成交額＋淨值比沿用已公布的 C1 名單（只有乙）
        nm=WORLD[1];tw_=nm[:2]=='台股';p,_=sample(nm)
        if tw_:ix=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close;s=ix;least,floor=2e7,0;at=lambda k:int(np.searchsorted(p.dates,s.index[k]))
        else:s=pd.Series(p.index.astype(float),index=p.dates);least,floor=(5e6,5) if nm=='美股' else MARKET[nm][1:];at=int
        live=np.isfinite(p.c);R=p.amount;full_year=roll(live.astype('float32'),250,'sum')>=245;ret=np.full_like(p.last,np.nan);ret[:,1:]=p.last[:,1:]/p.last[:,:-1]-1;G=(SPEED['中'],SPEED['中']);rows=[];pub={}
        if tw_:
            from book_mix import c1_orders
            pub=c1_orders(p)
        for T,S in events(s):
            for way,sig in zip(WAY,S):
                if way[0] not in '乙戊' or sig is None:continue
                if tw_ and not (p.dates[0]<=s.index[sig]<=p.dates[-1]):continue
                t=at(sig)
                if t+60>=p.n or (not tw_ and t+721>=p.n) or t<130:continue
                if tw_ and (nm=='台股old')!=(p.dates[t]<'2010-06'):continue
                enough=full_year[:,t] if t>=250 else live[:,max(0,t-249):t+1].mean(axis=1)>=.95;ok=np.flatnonzero(enough&(R[:,t]>=least)&p.can[:,t+1]&live[:,t])
                if len(ok)<40:continue
                e=pd.Series(-np.nanstd(ret[ok][:,t-59:t+1],axis=1)).rank(pct=True).to_numpy()+pd.Series(p.last[ok,t]/np.nanmax(p.last[ok][:,max(0,t-249):t+1],axis=1)).rank(pct=True).to_numpy();Q={'成交額':ok[np.argsort(-R[ok,t],kind='stable')[:20]],'S1 排名':ok[np.argsort(-e,kind='stable')[:20]],'全部合格':ok}
                if t in pub and way[0]=='乙':Q['成交額＋低淨值比']=np.array(pub[t])
                L=min(720,p.n-1-t);L9=min(960,p.n-1-t);al,we=p.allow[None,t+1:t+1+L9],week_end(p.dates)[None,t+1:t+1+L9]
                for q,k in Q.items():
                    k=k[p.can[k,t+1]];M=p.paths(k,np.full(len(k),t),L);M9=p.paths(k,np.full(len(k),t),L9)
                    for lab,x in (('漲30%',sell(M,.3)[0]),('漲50%',sell(M,.5)[0]),('S1 出場',play(M9,np.repeat(al,len(k),0),np.repeat(we,len(k),0),None,G,0,None,S=.40)[0])):rows.append(dict(市場='台股' if tw_ else nm,觸發=s.index[T],進場=way,訊號=p.dates[t],選股=q,賣出=lab,檔數=len(k),勝率=(x>0).mean()*100,每筆=x.mean()*100,最差=x.min()*100))
        pd.DataFrame(rows).to_pickle(cache/f'book_c1_pick_{NAMES9.index(nm)}.pkl');print(nm,len(rows))
    if WORLD[0]=='pickshow':
        z=pd.concat([pd.read_pickle(cache/f'book_c1_pick_{k}.pkl') for k in range(9)],ignore_index=True);z.to_csv(OUT/'c1_picks.csv',index=False,encoding='utf-8-sig',float_format='%.2f');z['區']=np.where(z.市場=='台股','台股','七個市場');f=lambda v:pd.Series(dict(事件=len(v),勝率=v.勝率.mean(),每筆=v.每筆.mean(),虧損事件=(v.每筆<0).sum(),最差事件=v.每筆.min(),達八成=(v.勝率>=80).mean()*100))
        for a in ('七個市場','台股'):print('\n'+a);print(z[z.區==a].groupby(['賣出','進場','選股']).apply(f,include_groups=False).round(1).to_string())
        print('\n全部事件');print(z.groupby(['賣出','進場','選股']).apply(f,include_groups=False).round(1).to_string())
