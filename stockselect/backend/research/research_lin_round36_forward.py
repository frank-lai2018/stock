"""Where the logged E1 forward signals stand against their necklines. Reads the nightly cache, never writes to it."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import research_lin_round36 as s

ASOF = pd.Timestamp("2026-12-22")


def snapshot(root):
    log = pd.read_csv(root/"research"/"lin_forward"/"forward_log.csv",dtype={"stock":str},parse_dates=["signal_day"])
    log = log[log.genuine.astype(str).eq("True") & log.engine.eq("E1") & log.signal_day.le(ASOF)]
    ref = pd.read_csv(s.OUT.parent/"lin_round34"/"snapshot.csv",dtype={"stock":str},parse_dates=["day","left","right"])
    x = log.merge(ref[["day","stock","left","right","higher"]],left_on=["signal_day","stock"],right_on=["day","stock"],
                  how="outer",validate="1:1",indicator=True)
    assert x._merge.eq("both").all()
    b,_ = s.f.data.load("new",cache=root/".local"/"lin_forward"/"neck")
    b = b.loc[:ASOF]
    assert b.index[-1]==ASOF
    low,close,high = b.l.to_numpy(),b.c.to_numpy(),b.h.to_numpy()
    rows = []
    for row in x.itertuples():
        j = b.c.columns.get_loc(row.stock)
        i,left,right = (b.index.get_loc(d) for d in (row.signal_day,row.left,row.right))
        neck,floor = high[left+1:right,j].max(),low[right,j]
        # The log keeps two decimals and later dividends can rescale adjusted prices.
        assert abs(neck/row.neck-1)<.005
        state,k = s.r.wait_signal(low[:,j],close[:,j],i,floor,neck)
        if k>=0:
            t,state,_ = s.resolve(low[:,j],close[:,j],k,neck,floor)
            state = {"short":"away" if (close[k:,j]>s.BAND*neck).any() else "near","held":"pullback"}.get(state,state)
        else:
            t,state = -1,{"short":"waiting"}.get(state,state)
        rows.append(dict(signal=row.signal_day,stock=row.stock,name=row.name,action=row.action,higher=row.higher,
                         state=state,breakout=b.index[k] if k>=0 else pd.NaT,pullback=b.index[t] if t>=0 else pd.NaT,
                         neck=neck,close=close[-1,j],to_neck=100*(close[-1,j]/neck-1),asof=ASOF))
    return pd.DataFrame(rows)


if __name__=="__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--forward-root",type=Path,required=True,help="backend folder holding the nightly cache")
    y = snapshot(ap.parse_args().forward_root)
    s.save(y,"forward")
    print(y.groupby(["higher","state"]).size())
    print(y[y.breakout.notna()].drop(columns=["asof"]).round(2).to_string(index=False))
