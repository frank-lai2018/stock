"""Point-in-time factors and forward returns for the goal study."""
from goal_data import *

NAMES=['trust_net','foreign_net','margin_balance','per','pbr','dividend_yield']
extra=np.load(cache/'long_extra.npy',mmap_mode='r')
n=len(dates)
P=prices();ok=eligible(P)
close=pd.DataFrame(P['close'].T).ffill(limit=10).to_numpy().T
daily=np.full_like(close,np.nan);daily[:,1:]=close[:,1:]/close[:,:-1]-1

def quarters():
    q=pd.read_pickle(cache/'long_quarter.pkl').sort_values(['stock_id','period_date']);g=q.groupby('stock_id')
    for k in ['eps','net_income','revenue','operating_income','gross_profit']:
        q[k+'4']=g[k].rolling(4).sum().reset_index(level=0,drop=True)
    g=q.groupby('stock_id')
    q['eps_prior']=g.eps4.shift(4)
    q['roe']=q.net_income4/q.total_equity
    q['debt']=q.total_liabilities/q.total_assets
    q['margin']=q.gross_profit4/q.revenue4
    q['margin_up']=q.margin-g.margin.shift(4)
    q['eps_up']=np.where((q.eps4>0)&q.eps_prior.notna(),(q.eps4-q.eps_prior)/q.eps_prior.abs().clip(lower=.5),np.nan)
    return q[['stock_id','available_date','eps4','roe','debt','margin','margin_up','eps_up']].dropna(subset=['available_date']).sort_values(['stock_id','available_date'])
def revenues():
    r=pd.read_pickle(cache/'long_revenue.pkl').sort_values(['stock_id','revenue_month'])
    r=r[r.revenue>0];month=pd.to_datetime(r.revenue_month);r['m']=month.dt.year*12+month.dt.month
    w=r.pivot(index='m',columns='stock_id',values='revenue').reindex(range(r.m.min(),r.m.max()+1))
    s=w.rolling(3).sum();a=pd.DataFrame(dict(yoy=(w/w.shift(12)-1).stack(),yoy3=(s/s.shift(12)-1).stack(),accel=(s/s.shift(12)-s.shift(3)/s.shift(15)).stack())).reset_index()
    return r[['stock_id','m','available_date']].merge(a,on=['m','stock_id']).dropna(subset=['available_date']).sort_values(['stock_id','available_date'])
Q,R=quarters(),revenues()

def last(frame,day):
    return frame[frame.available_date<=day].groupby('stock_id').tail(1).set_index('stock_id').reindex(codes)

def factors(t,rows=None):
    """Everything is known at the close of session t."""
    i=np.flatnonzero(ok[:,t]) if rows is None else rows
    c=close[i];now=c[:,t];w=slice(t-249,t+1);amt=np.nanmean(raw[i,4,t-19:t+1],axis=1)
    f=dict(i=i,stock_id=codes[i],amount=amt,ret20=now/c[:,t-20]-1,ret60=now/c[:,t-60]-1,ret120=now/c[:,t-120]-1,ret250=now/c[:,t-249]-1,
        depth=1-now/np.nanmax(c[:,w],axis=1),above_low=now/np.nanmin(c[:,w],axis=1)-1,vol=np.nanstd(daily[i,t-59:t+1],axis=1),ma240=now/np.nanmean(c[:,t-239:t+1],axis=1)-1,
        tech=tech[i],expanded=expanded[i])
    e=np.asarray(extra[i,:,t-24:t+1]);price=np.asarray(raw[i,3,t])
    for k,nm in enumerate(['trust','foreign']):f[nm]=np.nansum(e[:,k,-20:],axis=1)*price/(amt*20)
    m=pd.DataFrame(e[:,2].T).ffill().to_numpy();f['margin_cut']=-(m[-1]/np.where(m[4]>0,m[4],np.nan)-1)
    for k,nm in [(3,'per'),(4,'pbr'),(5,'yield')]:f[nm]=pd.DataFrame(e[:,k].T).ffill().to_numpy()[-1]
    x=pd.DataFrame(f)
    x['per']=x.per.where(x.per>0);x['pbr']=x.pbr.where(x.pbr>0)
    for frame,cols in [(Q,['eps4','roe','debt','margin','margin_up','eps_up']),(R,['yoy','yoy3','accel'])]:
        z=last(frame,dates[t]);x[cols]=z[cols].to_numpy()[i]
    return x

def fill(i,t,wait=5):
    """First open that could really be bought after session t. A stock locked at limit-up all day waits."""
    i=np.asarray(i);price=np.full(len(i),np.nan);when=np.full(len(i),-1)
    for u in range(t+1,min(t+1+wait,n)):
        o=P['open'][i,u];gap=o/close[i,u-1]-1;limit=.095 if dates[u]>='2015-06-01' else .065
        locked=(P['high'][i,u]==P['low'][i,u])&(gap>=limit)
        good=(when<0)&np.isfinite(o)&~locked&(np.abs(gap)<.5)
        price[good]=o[good];when[good]=u
    return price,when
def forward(i,t,H):
    """Net return from the first possible open to the close of session t+H. Unfilled entries are missing."""
    return COST(close[i,min(t+H,n-1)]/fill(i,t)[0])

def triggers(level,reset=.05,start=250):
    out=[];armed=True
    for t in range(start,n):
        if armed and drawdown[t]>=level:out.append(t);armed=False
        elif not armed and drawdown[t]<=reset:armed=True
    return out
# Direction +1 means larger is wanted.
RULES={'成交額大':('amount',1),'近120日強':('ret120',1),'近120日弱':('ret120',-1),'近250日強':('ret250',1),'近250日弱':('ret250',-1),'離高點跌幅大':('depth',1),'離高點跌幅小':('depth',-1),
 '波動低':('vol',-1),'波動高':('vol',1),'股價淨值比低':('pbr',-1),'本益比低':('per',-1),'殖利率高':('yield',1),'ROE高':('roe',1),'EPS成長':('eps_up',1),'負債比低':('debt',-1),
 '毛利率提升':('margin_up',1),'三月營收年增高':('yoy3',1),'營收加速':('accel',1),'投信買超':('trust',1),'外資買超':('foreign',1),'融資減少':('margin_cut',1)}
def top(x,rule,share=.2):
    k,s=RULES[rule];v=x[k]*s
    return v>=v.quantile(1-share)
