"""Stock-level test of the 2008 bear market with every company listed at the time.

Raw exchange prices are adjusted with recorded ex-dividend reference prices. Share counts reveal
capital reductions, which would otherwise look like gains.
"""
from goal_survivor import *
from goal_exchange import get
from goal_snapshot import pull
import urllib.parse
CAL=pd.read_csv(cache/'index_1997.csv').trade_date.tolist()
def shares(day):
    j=get('twse_shares_'+day.replace('-',''),f"https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS?date={day.replace('-','')}&selectType=ALLBUT0999&response=json",3.2)
    a=pd.Series({int(r[0]):num(r[j['fields'].index('發行股數')]) for r in j['data'] if re.fullmatch(r'[1-9]\d{3}',str(r[0]).strip())})
    t=table('tpex_price_'+day.replace('-',''));k=next(c for c in t if c.startswith('發行股數'));t=t[t['代號'].astype(str).str.strip().str.fullmatch(r'[1-9]\d{3}')]
    return pd.concat([a,pd.Series(t[k].map(num).to_numpy(),index=t['代號'].astype(int))]).groupby(level=0).first()
if __name__=='__main__':
    ex=pull("select stock_id,action_date,prev_close,ref_price from corp_action where kind='div' and action_date between '2008-07-01' and '2011-03-01' and stock_id ~ '^[1-9][0-9]{3}$' and prev_close>0 and ref_price>0")
    ex['f']=ex.prev_close/ex.ref_price;rows=[]
    for day,nm in [('2008-07-02','觸發就買'),('2009-01-05','站上60日線')]:
        for H in (360,480):
            x=outcomes(day,H,CAL);t=CAL.index(day);d0,d1=CAL[t+1],CAL[t+H]
            q=ex[(ex.action_date>d0)&(ex.action_date<=d1)].groupby('stock_id').f.prod();cut=(shares(d1)/shares(day)).reindex(x.index)
            x['div']=q.reindex(x.index).fillna(1);x['cut']=cut.where(cut<.9,1).fillna(1)
            x['ret']=COST(x['last']/x.buy*x['div']*x['cut']);x=x.dropna(subset=['ret']);x['worst']=np.where(x.gone,-1.006,x.ret)
            s=(x.amount.rank(pct=True)+x.pbr.where(x.pbr>0).rank(pct=True,ascending=False).fillna(0)).sort_values(ascending=False,kind='stable');b=x.loc[s.index[:20]]
            f=lambda v:f'{(v>0).mean()*100:.1f}% {v.mean()*100:+.1f}%'
            rows.append(dict(進場=nm,日期=day,H=H,合格=len(x),消失=int(x.gone.sum()),減資=int((x['cut']<1).sum()),全體=f(x.ret),中位=f'{x.ret.median()*100:+.1f}%',消失算賠光=f(x.worst),二十檔=f(b.ret),指數=f"{(pd.read_csv(cache/'index_1997.csv').close[t+H]/pd.read_csv(cache/'index_1997.csv').close[t]-1)*100:+.1f}%"))
            if H==360:b.assign(event=day)[['event','name','buy','last','pbr','div','cut','ret']].to_csv(OUT/f'basket_{day}.csv',encoding='utf-8-sig')
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',220);z=pd.DataFrame(rows);print(z.to_string(index=False));z.to_csv(OUT/'bear_2008.csv',index=False,encoding='utf-8-sig')
