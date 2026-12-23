"""Shared arrays for the goal study. Axis 0 = stock, axis 1 = session. Prices are dividend adjusted."""
from pathlib import Path
import numpy as np,pandas as pd
root=Path(__file__).resolve().parent
cache=root/'cache'
OUT=root/'goal80';OUT.mkdir(exist_ok=True)
raw=np.load(cache/'long.npy',mmap_mode='r')
dates=np.load(cache/'long_dates.npy',allow_pickle=True).astype(str)
codes=np.load(cache/'long_codes.npy')
index=pd.read_csv(cache/'long_index.csv').close.to_numpy()
members=pd.read_csv(cache/'long_members.csv')
TECH={'半導體業','電子零組件業','電腦及週邊設備業','光電業','通信網路業','其他電子業','資訊服務業','數位雲端','電子通路業'}
tech=members.industry.isin(TECH).to_numpy()
expanded=tech|members.industry.isin(['金融保險業','生技醫療業']).to_numpy()
COST=lambda gross:gross*.999/1.001-1-.006
def roll(x,n,k='mean',least=None):return getattr(pd.DataFrame(x.T).rolling(n,min_periods=least or n),k)().to_numpy().T
def prices():
    f=np.asarray(raw[:,5]);return {k:np.asarray(raw[:,j])*f for j,k in enumerate(['open','high','low','close'])}
def eligible(P,amount=2e7,floor=10):
    """Known at the close: a year of history, traded today, liquid and not a penny stock."""
    c=P['close'];r=np.abs(c[:,1:]/c[:,:-1]-1)
    calm=roll(np.pad((r>.105).astype('float32'),((0,0),(1,0))),60,'max')<1
    return (roll(np.isfinite(c).astype('float32'),250,'sum')>=245)&(roll(np.asarray(raw[:,4]),20)>=amount)&(np.asarray(raw[:,3])>=floor)&calm
drawdown=1-index/pd.Series(index).rolling(250,min_periods=120).max().to_numpy()
