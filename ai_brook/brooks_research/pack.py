from pathlib import Path
import numpy as np
import pandas as pd
root=Path(__file__).resolve().parent/'cache'
idx=pd.read_csv(root/'index.csv')
dates=idx.trade_date.tolist()
assert dates==sorted(set(dates))
assert idx.close.min()>0
codes=pd.read_csv(root/'daily.csv',usecols=['stock_id']).stock_id.unique()
assert (np.diff(codes)>0).all()
out=np.lib.format.open_memmap(root/'bars.npy',mode='w+',shape=(len(codes),7,len(idx)),dtype='float64')
out[:]=np.nan
rows=bad=0
for d in pd.read_csv(root/'daily.csv',chunksize=150000):
    rows+=len(d)
    a=d[['open','high','low','close','volume','amount','adj_factor']].to_numpy()
    good=np.isfinite(a).all(axis=1)&(a>0).all(axis=1)&(a[:,1]>=a[:,[0,3]].max(axis=1))&(a[:,2]<=a[:,[0,3]].min(axis=1))
    col=pd.Index(dates).get_indexer(d.trade_date)
    good &= col>=0
    bad+=(~good).sum()
    out[codes.searchsorted(d.stock_id.to_numpy()[good]),:,col[good]]=a[good]
out.flush()
np.save(root/'codes.npy',codes)
(root/'base.npy').unlink(missing_ok=True)
c=out[:,3]*out[:,6]
with np.errstate(invalid='ignore'):
    jump=np.abs(c[:,1:]/c[:,:-1]-1)>.105
print('rows,removed,codes,jumps',rows,bad,len(codes),jump.sum())
for yr in range(2014,2027):
    i=np.array([d.startswith(str(yr)) for d in dates])
    print(yr,i.sum(),np.isfinite(c[:,i]).sum(),int((out[:,5,i]>20000000).sum()),jump[:,i[1:]].sum(),np.nanmedian(out[:,5,i]))
print('gaps > 7 calendar days',[(dates[i],dates[i+1]) for i in np.where(np.diff(np.array(dates,dtype='datetime64[D]')).astype(int)>7)[0]])
