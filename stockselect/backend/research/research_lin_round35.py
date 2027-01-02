"""Round 35. Read the frozen round 34 signals and evaluate neckline breakouts."""
from pathlib import Path
import numpy as np
import pandas as pd
import research_lin_round34 as r

OUT = Path(__file__).resolve().parents[1]/"research"/"lin_round35"
pf, f = r.r11.pf, r.f
CAPS = {"cap10":.10, "cap20":.20, "cap30":.30}
RULES = ["E2","break","volume","normal","no_burst","ma20","ma60","retest",*CAPS]


def save(df,name):
    df.to_csv(OUT/(name+".csv"),index=False,encoding="utf-8-sig",float_format="%.10f")


def read(name):
    return pd.read_csv(OUT/(name+".csv"),dtype={"stock":str})


def retest(low, close, k, neck, floor):
    for t in range(k+1,min(k+21,len(close))):
        if not np.isfinite([low[t],close[t]]).all():
            return -1,"missing"
        if low[t]<floor or close[t]<.97*neck:
            return -1,"broken"
        if low[t]<=1.03*neck and close[t]>=neck:
            return t,"held"
    return -1, "timeout" if k+20<len(close) else "short"


def volume_group(ratio):
    if not np.isfinite(ratio):
        return "missing"
    return "thin" if ratio<1 else ("normal" if ratio<3 else "burst")


def events(label,b,e):
    eq = f.rg.market_regime_table(b,{},pd.Series(0.,index=b.index)).eq_idx
    ma20,ma60 = eq.rolling(20).mean(),eq.rolling(60).mean()
    periods = [(p,*b.index.searchsorted([pd.Timestamp(a),pd.Timestamp(z)])) for p,a,z in r.PERIODS[label]]
    low,close,vol = b.l.to_numpy(),b.c.to_numpy(),b.vol.to_numpy()
    mark, arrays = b.c.ffill().to_numpy(),f.g.market_arrays(b)
    rows = []
    for row in e.itertuples():
        j,k = row.j,row.trigger_i
        assert b.c.columns[j]==row.stock and str(b.index[row.i].date())==row.day
        # CSV snapshot has 9 decimal places. Recover the original levels from the pivot dates.
        left,right = b.index.get_indexer(pd.to_datetime([row.left,row.right]))
        assert 0<=left<right<row.i
        neck = b.h.iloc[left+1:right,j].max()
        floor = low[right,j]
        np.testing.assert_allclose([neck,floor],[row.neck,row.L2],atol=1e-8,rtol=0)
        assert r.wait_signal(low[:,j],close[:,j],row.i,floor,neck)==(row.wait_status,k)
        if k<0:
            continue
        period,end = next((p,z) for p,a,z in periods if a<=k<z)
        v = vol[k-20:k,j].mean()
        ratio = vol[k,j]/v if v>0 else np.nan
        t,status = retest(low[:,j],close[:,j],k,neck,floor)
        assert np.isfinite([eq.iloc[k],ma20.iloc[k],ma60.iloc[k]]).all()
        above20,above60 = eq.iloc[k]>ma20.iloc[k],eq.iloc[k]>ma60.iloc[k]
        d = dict(period=period,original=row.day,stock=row.stock,j=j,higher=row.higher,neck=neck,
                 k=k,day=str(b.index[k].date()),ratio=ratio,volume=volume_group(ratio),
                 ma20=above20,ma60=above60,market="above60" if above60 else ("only20" if above20 else "below"),
                 retest_i=t,retest_day=str(b.index[t].date()) if t>=0 else None,status=status,
                 mature=k+81<end)
        if d["mature"]:
            now,entered = r.net_at(arrays,mark,k,j,k+82)
            later,bought = r.net_at(arrays,mark,t,j,k+82)
            d.update(direct=now,entered=entered,wait=later,bought=bought,gain=later-now)
            if pd.notna(row.waited):
                np.testing.assert_allclose(row.waited,now,atol=1e-8,rtol=0)
        rows.append(d)
    return pd.DataFrame(rows)


def choose(x,rule):
    col = "retest_i" if rule=="retest" else "k"
    use = x.higher & (x[col]>=0)
    if rule=="E2":
        use = use & False
    elif rule=="volume":
        use = use & x.ratio.ge(1)
    elif rule=="normal":
        use = use & x.volume.eq("normal")
    elif rule=="no_burst":
        use = use & ~x.volume.eq("burst")
    elif rule in ("ma20","ma60"):
        use = use & x[rule]
    elif rule not in ("break","retest",*CAPS):
        raise ValueError(rule)
    return x.loc[use,[col,"j"]].rename(columns={col:"i"}).drop_duplicates()


def capped(t,paths,ranks,t0,T,cap):
    """Limit new E1 money using previous-close liquidation marks of still-open lots."""
    n = len(ranks)
    idx = np.arange(n)
    entry,exit_,stock = (t[k].to_numpy() for k in ("entry","exit","j"))
    bottom = t.engine.eq("E1").to_numpy()
    equity = np.ones((n,T))
    cash = np.ones(n)
    release = np.zeros((n,T+1))
    free = np.zeros((n,T+1),int)
    count = np.zeros(n,int)
    until = np.full((n,stock.max()+1),-1,int)
    marked = np.zeros_like(equity)
    ongoing = np.zeros_like(equity)
    amount = np.zeros_like(ranks,dtype=float)
    groups = t.groupby("entry").indices
    assert t0>0 and entry.min()>=t0 and exit_.max()<T
    for day in range(t0,T):
        cash += release[:,day]
        count -= free[:,day]
        if day in groups:
            ids = groups[day]
            budget = np.maximum(0,cap*equity[:,day-1]-ongoing[:,day-1])
            slot = equity[:,day-1]/10
            order = ids[np.argsort(-ranks[:,ids],axis=1)]
            for k in order.T:
                size = np.minimum(cash,slot)
                size = np.where(bottom[k],np.minimum(size,budget),size)
                ok = (count<10)&(until[idx,stock[k]]<day)&(size>=pf.MIN_FILL*slot)
                who,pick = idx[ok],k[ok]
                amount[who,pick] = size[ok]
                budget[who] -= size[ok]*bottom[pick]
                count[who] += 1
                cash[who] -= size[ok]
                until[who,stock[pick]] = exit_[pick]
                free[who,exit_[pick]+1] += 1
            assert count.max()<=10 and cash.min()>=-1e-10 and budget.min()>=-1e-10
            for k in ids:
                who = np.flatnonzero(amount[:,k])
                end = exit_[k]
                values = amount[who,k,None]*paths[k]
                marked[who,day:end+1] += values
                release[who,end+1] += values[:,-1]
                if bottom[k]:
                    ongoing[who,day:end] += values[:,:-1]
        equity[:,day] = cash+marked[:,day]
    np.testing.assert_allclose(equity[:,-1],1+amount@t.ret.to_numpy(),atol=1e-9,rtol=0)
    return equity,amount>0,amount


def accounts(key,b,e,x,audit=False):
    bundle = pd.read_pickle(r.r11.CACHE/(key+".pkl"))
    assert b.index.equals(bundle["dates"])
    core,paths = r.r11.get_variant_data(bundle,"T_trail15")
    base = r.candidates(e)[["i","j"]].drop_duplicates().sort_values(["i","j"])
    c = pd.concat([base,choose(x,"retest").sort_values(["i","j"])]).drop_duplicates()
    aux,legs = pf.trade_paths(c.assign(engine="E1",prio=0),f.g.market_arrays(b),b.c.ffill().to_numpy())
    t = pd.concat([core,aux],ignore_index=True)
    keys = pd.MultiIndex.from_frame(aux[["i","j"]])
    a = np.stack([np.random.default_rng(q).random(bundle["len_c9"])[core.r9_idx.to_numpy()] for q in range(r.N)])
    # Keep round 34 RNG positions by appending new candidates after all original events.
    z = np.stack([np.random.default_rng([34,q]).random(len(aux)) for q in range(r.N)])
    scores = np.hstack([2+core.prio.to_numpy()+a,z])
    output = []
    variants = RULES if not audit else ["E2","break","retest","cap10","cap20","cap30","ma20","ma60",
                                       "break_old","retest_old","break_no2355","retest_no2355",
                                       "break_no3715","retest_no3715"]
    for rule in variants:
        name,_,omission = rule.partition("_") if audit else (rule,"","")
        subset = x
        if omission:
            recent = x.higher & (x.day>="2026-01-01")
            assert set(x.loc[recent,"stock"])=={"2355","3715"}
            if omission!="old":
                recent &= x.stock.eq(omission[2:])
            subset = x[~recent]
        kept = keys.isin(pd.MultiIndex.from_frame(choose(subset,name)))
        ix = np.flatnonzero(np.r_[np.ones(len(core),bool),kept])
        sub = t.iloc[ix].reset_index(drop=True)
        leg = paths+[legs[i] for i in np.flatnonzero(kept)]
        eq,fills,_ = capped(sub,leg,scores[:,ix],bundle["t0"],len(b),CAPS.get(rule,np.inf))
        bought = fills[:,:len(core)]
        if rule=="E2":
            baseline = bought
        spans = list(pf.SEGMENTS)
        if audit:
            spans.append(("2017-25",key,"2017-01-01","2026-01-01"))
        for seg,acc,a0,z0 in spans:
            if key!=acc:
                continue
            lo,hi = b.index.searchsorted([pd.Timestamp(a0),pd.Timestamp(z0)])
            active = sub.entry.between(lo,hi-1).to_numpy()
            extra = (fills[:,len(core):] & active[len(core):]).sum(axis=1)
            lost = (baseline & ~bought & active[:len(core)]).sum(axis=1)
            stats = pd.DataFrame([pf.seg_metrics(y,b.index,a0,z0) for y in eq])
            if audit:
                path = eq[:,lo-1:hi]
                draw = path/np.maximum.accumulate(path,axis=1)-1
                trough = draw.argmin(axis=1)
                stats["trough"] = b.index[lo-1+trough]
                stats["peak"] = b.index[lo-1+np.array([y[:d+1].argmax() for y,d in zip(path,trough)])]
            output.append(stats.assign(segment=seg,variant=rule,seed=np.arange(r.N),e1=extra,
                                       e2=bought[:,active[:len(core)]].sum(axis=1),displaced=lost))
    return pd.concat(output,ignore_index=True)


def verify(data):
    ref = r.read("seeds")
    cols = ["total","cagr","mdd","vol","sharpe","e1","e2","displaced"]
    for rule,old in [("E2","E2"),("break","higher_wait")]:
        def select(t,v):
            return t[t.variant==v].set_index(["segment","seed"])[cols].sort_index()
        a,b = select(data,rule),select(ref,old)
        assert len(a)==800 and a.index.equals(b.index)
        np.testing.assert_allclose(a,b,atol=1e-8,rtol=0)
        print("reproduced",old,len(a),flush=True)


def run():
    OUT.mkdir(exist_ok=True)
    raw = r.read("events")
    parts,books = [],[]
    for key,label,*_ in pf.ACCOUNTS:
        b,_ = f.data.load(label)
        e = raw[raw.period.isin([p for p,*_ in r.PERIODS[label]])]
        x = events(label,b,e)
        parts.append(x)
        print(label,len(x),flush=True)
        books.append(accounts(key,b,e,x))
    data = pd.concat(books,ignore_index=True)
    verify(data)
    save(pd.concat(parts,ignore_index=True),"events")
    save(data,"seeds")


if __name__=="__main__":
    run()
