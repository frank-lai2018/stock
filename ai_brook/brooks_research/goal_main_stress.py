"""High-win exit on the pullback entry: 2001-2010 with survivor data, the filters' effect, and today's open trades."""
import warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
import sys
from goal_paths import *
from goal_data import OUT
def show(nm,r,d=None):
    g=np.isfinite(r);r=r[g];l=r[r<=0];print(f"{nm:<26} n={len(r):5d} 勝率 {(r>0).mean()*100:5.1f}% 均值 {r.mean()*100:+5.1f}% 虧損平均 {l.mean()*100 if len(l) else 0:+6.1f}% 最差 {r.min()*100:+6.1f}%"+(f' 天數 {d[g].mean():.0f}' if d is not None else ''))
def early():
    """Trend pullback with the volatility and index rules only. Sector and trust data do not exist before 2010."""
    import goal_h1_bear as y,signals as sg
    names,A,C,ok,F=y.build();a=np.stack([A['open'],A['high'],A['low'],A['close'],np.nan_to_num(A['value'])/np.where(A['close']>0,A['close'],np.nan),A['value'],np.where(np.isfinite(A['close']),1.,np.nan)],axis=1).astype(float)
    a[:,3]=C;sg.panic=np.zeros(y.n,bool)   # sized for the database calendar and unused by this signal
    sets,avg,vol,valid=sg.compute(a);i=pd.Series(y.idx);bull=((i>i.rolling(60).mean())&(i.rolling(20).mean()>i.rolling(20).mean().shift(5))).to_numpy();sig=sets['TREND']&(vol<=.035)&bull[None]
    # The live rule needs 125 clean sessions. Yahoo's raw prices are split adjusted, so the 10 dollar floor is approximate.
    rows=[]
    for t in range(130,y.n-721):
        k=np.flatnonzero(sig[:,t]&np.isfinite(A['open'][:,t+1]))
        if len(k):
            for tp in (.15,.2,.25,.3):
                r,d=y.run(k,t,A,C,tp,0,720);rows.append(pd.DataFrame(dict(tp=round(tp*100),t=t,date=y.cal[t],i=k,amount=avg[k,t],r=r,d=d)))
    z=pd.concat(rows);z=z[z.date<'2011'];z.to_pickle(y.root/'cache/main_early.pkl');print('2000–2010 年拉回訊號，漲停利不停損720日')
    for tp,g in z.groupby('tp'):show(f'漲{tp}%賣 全部訊號',g.r.to_numpy(),g.d.to_numpy())
    q=z[z.tp==20];print(q.assign(y=q.date.str[:4]).groupby('y').r.agg(n='size',勝率=lambda v:(v>0).mean()*100,均值=lambda v:v.mean()*100).round(0).T.to_string())
    from gi_protect_paths import quick
    q=q.sort_values(['t','amount','i'],ascending=[True,False,True]).reset_index(drop=True)
    for N in (10,20):k=quick(range(len(q)),q.i.tolist(),q.t.tolist(),(q.t+q.d).tolist(),[True]*len(q),slots=N);show(f'{N}個名額 每日2檔',q.r.to_numpy()[k],q.d.to_numpy()[k])
def recent():
    import gi_grid as gg
    from goal_lib import dates,codes as lc,n,close,fill
    from factor_run import flags
    d=pd.read_pickle(gg.cache/'exit_B3.pkl');f=pd.read_pickle(gg.cache/'growth_features.pkl');d=d.merge(f[['id','close','trust_cost']],on='id');d=d[d.expanded].copy();gi=flags(d)['G']&(d.close>d.trust_cost);d['gi']=gi;shift=int(np.searchsorted(dates,gg.dates[0]));d['lt']=d.t+shift;d['li']=np.searchsorted(lc,d.stock_id.astype(int))
    p=pd.concat([table(g.li.to_numpy(),t) for t,g in d.groupby('lt')],ignore_index=True);x=d.merge(p.rename(columns={'i':'li','t':'lt'}),on=['li','lt']);r,dd,_=score(x,20,0,720);G=x.gi.to_numpy();print('\n2016 年起進場，漲20%賣，不停損，720日')
    show('全部拉回訊號（無強勢族群、投信）',r,dd);show('加上強勢族群＋投信成本線',np.where(G,r,np.nan),dd);show('只有拉回、不符兩條件',np.where(~G,r,np.nan),dd)
    x['date']=dates[x['lt'].to_numpy()];late=x[x.gi&(x.date>='2024')].copy();H=late.horizon.to_numpy();k=late.tp20.to_numpy();e,_=[],0
    out=[]
    for q in late.itertuples():
        t=q.lt;en,u=fill(np.array([q.li]),t);last=pd.Series(close[q.li,u[0]:]).ffill().to_numpy()
        hit=q.tp20<=min(720,q.horizon);out.append((hit,(1.2 if hit else last[min(720,q.horizon)-1 if q.horizon>=720 else -1]/en[0])*.999/1.001-1.006))
    late['hit'],late['now']=zip(*out);late['half']=late.date.str[:4]+np.where(late.date.str[5:7]<'07','上','下');print('\n2024 年後進場，截至',dates[-1]);print(late.groupby('half').agg(訊號=('hit','size'),已漲20=('hit',lambda v:v.mean()*100),目前勝率=('now',lambda v:(v>0).mean()*100),目前均值=('now',lambda v:v.mean()*100),未達標者均值=('now',lambda v:v[v<.18].mean()*100)).round(1).to_string());show('2024 年後合計（未平倉以現價計）',late.now.to_numpy())
if __name__=='__main__':
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',220);{'early':early,'recent':recent}[sys.argv[1]]()
