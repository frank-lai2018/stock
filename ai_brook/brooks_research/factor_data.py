"""Snapshot only the institutional/margin data needed by the prior signal pool."""
from engine import *
from swing import groups
import os
import psycopg2
from dotenv import dotenv_values
TECH={'半導體業','電子零組件業','電腦及週邊設備業','光電業','通信網路業','其他電子業','資訊服務業','數位雲端','電子通路業'}
def candidates():
    d=pd.read_pickle(cache/'signals.pkl')
    d=d[(d.t>=dates.searchsorted('2016'))&(d.t<len(dates)-42)&(d.rule=='TREND')].copy()
    d['id']=d.i*len(dates)+d.t
    return next(g for k,g in groups(d) if k=='pressure_steady').reset_index(drop=True)
def snapshot():
    repo=Path(os.environ.get('STOCK_ROOT') or Path(__file__).resolve().parents[2])
    dsn=os.getenv('DATABASE_URL') or dotenv_values(repo/'stockselect/backend/.env').get('DATABASE_URL') or dotenv_values(repo/'.env')['DATABASE_URL']
    db=psycopg2.connect(dsn,options='-c default_transaction_read_only=on -c statement_timeout=180000',connect_timeout=6)
    db.set_session(readonly=True,isolation_level='REPEATABLE READ')
    cur=db.cursor()
    cur.execute("select stock_id,name,industry from stock where stock_id=any(%s)",(codes.astype(str).tolist(),))
    members=pd.DataFrame(cur.fetchall(),columns=['stock_id','name','industry'])
    assert len(members)==len(codes)
    members.to_csv(cache/'members.csv',index=False)
    g=candidates()
    keys=np.unique((g.id.to_numpy()[:,None]-np.arange(7)).ravel())
    rows=[]
    for j in range(0,len(keys),12000):
        block=keys[j:j+12000]
        s=codes[block//len(dates)].astype(str).tolist()
        t=dates[block%len(dates)].tolist()
        cur.execute("""select k.stock_id,k.trade_date,f.foreign_net,f.trust_net,m.margin_balance
            from unnest(%s::varchar[],%s::date[]) as k(stock_id,trade_date)
            left join inst_trades f using(stock_id,trade_date)
            left join margin_trading m using(stock_id,trade_date)""",(s,t))
        rows.extend(cur.fetchall())
    db.close()
    data=pd.DataFrame(rows,columns=['stock_id','date','foreign','trust','margin'])
    assert len(data)==len(keys) and not data.duplicated(['stock_id','date']).any()
    data.to_csv(cache/'factor_snapshot.csv',index=False)
    print(len(g),len(rows),data.isna().sum(),flush=True)
def build():
    members=pd.read_csv(cache/'members.csv').set_index('stock_id').loc[codes]
    d=pd.read_csv(cache/'factor_snapshot.csv')
    d.index=codes.searchsorted(d.stock_id.to_numpy())*len(dates)+dates.searchsorted(d.date.to_numpy())
    g=candidates()
    for k in ['foreign','trust','margin']:
        a=np.stack([d[k].reindex(g.id-j).to_numpy() for j in range(7)],axis=1)
        for lagday in [0,1]:
            if k=='margin':
                vals=a[:,lagday]-a[:,lagday+5]
            else:
                vals=a[:,lagday:lagday+5].sum(axis=1)
            g[k+str(lagday)]=vals
    i,t=g.i.to_numpy(),g.t.to_numpy()
    g['stock_id']=codes[i]
    g['name']=members.name.to_numpy()[i]
    g['industry']=members.industry.to_numpy()[i]
    g['tech']=g.industry.isin(TECH)
    g['expanded']=g.tech|g.industry.isin(['金融保險業','生技醫療業'])
    sectors={}
    for sector,ind in members.groupby('industry').indices.items():
        p=bars[ind,3,:]*bars[ind,6,:]
        r=p/lag(p,20)-1
        frame=pd.DataFrame(r)
        sectors[sector]=frame.median(axis=0).where(frame.count(axis=0)>=5)
    med=pd.DataFrame(sectors)
    ranks=med.rank(axis=1,method='average',pct=True)
    lookup=med.columns.get_indexer(g.industry)
    for label,frame in [('sector20',med),('pctile',ranks)]:
        g[label]=np.where(lookup>=0,frame.to_numpy()[t,lookup],np.nan)
    g['signal_date']=dates[t]
    g.to_pickle(cache/'factor_features.pkl')
    print('pools',len(members),members.industry.isin(TECH).sum(),members.industry.isin(TECH|{'金融保險業','生技醫療業'}).sum())
    print(g.groupby(g.signal_date.str[:4])[['id','foreign0','trust0','margin0','pctile']].count())
if __name__=='__main__':
    snapshot()
    build()
