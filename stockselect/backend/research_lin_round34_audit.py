"""Post-hoc robustness and dated snapshot, separate from the design gates."""
import argparse
from pathlib import Path
import pandas as pd
import numpy as np
import research_lin_round34 as s


def omit():
    e = s.read("events")
    b,_ = s.f.data.load("new")
    data = s.accounts(s.FULL,b,e[e.period!="2012-16"],omit_years=True)
    x = data[data.segment==s.FULL].set_index(["variant","seed"]).sort_index()
    ref = s.read("seeds")
    for v in ["E2","higher_wait"]:
        t = ref[(ref.segment==s.FULL)&(ref.variant==v)].sort_values("seed")
        np.testing.assert_allclose(t.cagr, x.loc[v].cagr, rtol=0,atol=1e-8)
    rows = []
    for v,g in x.groupby(level=0):
        z = g.droplevel(0)
        gain = z.cagr-x.loc["E2"].cagr
        rows.append(dict(variant=v,cagr=z.cagr.median(),gain=gain.median(),win=100*(gain>s.EPS).mean(),
                         risk=(z.mdd-x.loc["E2"].mdd).median(),entries=z.e1.median(),
                         change=(z.cagr-x.loc["higher_wait"].cagr).median()))
    return pd.DataFrame(rows)


def snapshot(root):
    x = pd.read_csv(s.OUT.parent/"lin_round33"/"forward_posthoc.csv",dtype={"stock":str})
    b, _ = s.f.data.load("new",cache=root/".local"/"lin_forward"/"neck")
    b = b.loc[:"2026-12-22"]
    assert b.index[-1]==pd.Timestamp("2026-12-22")
    for name, col in [("p1","left"),("p2","right"),("i","day")]:
        x[name] = b.index.get_indexer(pd.to_datetime(x[col]))
    x["j"] = b.c.columns.get_indexer(x.stock)
    assert x[["i","j","p1","p2"]].min().min()>=0
    for name, col in [("L1","p1"),("L2","p2")]:
        x[name] = b.l.to_numpy()[x[col],x.j]
    mt = s.f.rg.market_regime_table(b,{},pd.Series(0.,index=b.index))
    s.flags(mt.eq_idx,x,b)
    assert (x.up == x.action.eq("buy")).all()
    x["change"] = 100*b.c.pct_change(fill_method=None).to_numpy()[x.i,x.j]
    x["asof"] = "2026-12-22"
    x["classification"] = "posthoc"
    return x[["day","stock","name","action","change","left","right","low_p2","raised","red","higher",
              "body","diverge","today","asof","classification"]]


if __name__=="__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--forward-root",type=Path)
    args = ap.parse_args()
    if args.forward_root:
        y = snapshot(args.forward_root)
        print(y.groupby("day")[["red","body","higher","diverge","low_p2"]].sum())
        print(y[y.red][["day","stock","name","change"]])
        s.save(y,"snapshot")
    t = omit()
    print(t.round(3).to_string(index=False))
    s.save(t,"omit_year")
