"""Freeze the watchlists and both rankings derived from Round 74 after close."""
import csv
import json
from datetime import datetime, time
from pathlib import Path

import numpy as np
import pandas as pd

import research_lin_forward as fw
import research_lin_neck_data as nd
from ... import db
from . import lin_familiar_watchlist as fam, lin_new_watchlist as nw, lin_predictions as ledger, lin_streams


def original(panel, folder, *, history_at_close=None, eligible=None, full=False):
    """Round 74 features on the last session only. No fitting on new outcomes."""
    ids, days = panel["ids"], panel["days"]
    day = days[-1]
    data = db.query("""
        SELECT p.stock_id, p.trade_date, p.high, p.low, i.foreign_net
        FROM price_daily p LEFT JOIN inst_trades i USING (stock_id,trade_date)
        WHERE p.trade_date BETWEEN %(start)s AND %(end)s
    """, {"start": days[-5].date(), "end": day.date()})
    extra = pd.DataFrame(data)
    extra["trade_date"] = pd.to_datetime(extra.trade_date)
    extra["stock_id"] = extra.stock_id.str.strip()
    def matrix(field):
        return extra.pivot(index="trade_date", columns="stock_id", values=field).reindex(
            index=days[-5:], columns=ids).astype(float)
    foreign = matrix("foreign_net")
    if not foreign.iloc[-1].notna().any():
        raise ValueError("當日外資買賣超尚未更新")
    low, high = matrix("low").iloc[-1].to_numpy(), matrix("high").iloc[-2].to_numpy()
    sales = pd.read_csv(folder / "sales.csv", dtype={"stock_id": str}, parse_dates=["available_date"])
    sales = sales[sales.available_date <= day].sort_values(["stock_id", "revenue_month"])
    prev = sales.groupby("stock_id").revenue.transform(lambda s: s.shift().rolling(23).max())
    sales["rev_high"] = np.where(prev.notna(), sales.revenue > prev, np.nan)
    revenue = (sales.dropna(subset=["rev_high"]).sort_values("available_date", kind="stable")
               .drop_duplicates("stock_id", keep="last").set_index("stock_id").rev_high.reindex(ids))
    counts, _, ever, disclosed, _ = history_at_close or fam._familiar_history(day)
    named = np.array([counts.get(s, 0) for s in ids])
    c = panel["c"][-61:]
    last = nw._ffill_2d(panel["c"])[-61:]
    vol = panel["vol"][-21:]
    flow = np.nansum(vol[-5:], axis=0)
    prior_vol = pd.DataFrame(vol[:-1]).mean().where(np.isfinite(vol[:-1]).sum(axis=0) >= 15)
    amount = np.nan_to_num(panel["amt"][-20:]).mean(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        change = last[1:] / last[:-1] - 1
        r5 = last[-1] / last[-6] - 1
        ready = (np.isfinite(c[-1]) & (np.isfinite(c[-60:]).sum(axis=0) >= nw.SEEN_BARS)
                 & (amount >= nw.FLOOR) & np.isfinite(change).all(axis=0))
        features = dict(
            amount=amount, bias=last[-1] / last[-20:].mean(axis=0) - 1,
            foreign5=foreign.sum(min_count=4).to_numpy() / np.where(flow > 0, flow, np.nan),
            r1=change[-1], rev_high=revenue.to_numpy(), volume=vol[-1] / prior_vol.to_numpy(),
            r20=last[-1] / last[-21] - 1,
            top60=last[-1] / pd.DataFrame(panel["h"][-60:]).max().to_numpy() - 1,
            gap=np.where(np.isfinite(high) & np.isfinite(low), low > high, np.nan),
            r5=r5, done=c[-1] > pd.DataFrame(c[:-1]).max().to_numpy(),
            named20=named, ever=np.isin(ids, list(ever)), slip=np.isin(ids, list(disclosed)),
            peers5=np.full(len(ids), np.nan), peers_named=np.zeros(len(ids)))
    for industry in np.unique(panel["sectors"]):
        if not industry:
            continue
        ix = np.flatnonzero(panel["sectors"] == industry)
        valid = ready[ix] & np.isfinite(r5[ix])
        values = np.where(valid, r5[ix], 0)
        n = valid.sum() - valid
        features["peers5"][ix] = np.where(n > 0, (values.sum() - values) / np.maximum(n, 1), np.nan)
        seen = named[ix] > 0
        features["peers_named"][ix] = seen.sum() - seen
    with (ledger.ROOT / "research/lin_round74/weights.csv").open(encoding="utf-8-sig") as f:
        w = next(r for r in csv.DictReader(f) if r["way"] == "no_chips" and r["month"] == "2026-12")
    scores = sum(float(w[k]) * nw._places_1d(v, ready)[0] for k, v in features.items())
    if eligible is not None:
        eligible.update(ids[ready].tolist())
    order = np.flatnonzero(ready)
    order = order[np.argsort(-scores[order], kind="stable")]
    if not full:
        order = order[:20]
    return [dict(stock=str(ids[i]), name=str(panel["names"][i])) for i in order]


QUOTA = {"recent": 12, "older": 4, "fresh": 4}


def allocate(ranked, recent, titled):
    """Round 103: reserve within each group, fill shortages, then preserve global order."""
    seats = QUOTA.copy()
    selected, rest = [], []
    for rank, row in enumerate(ranked, 1):
        stock = row["stock"]
        group = "recent" if stock in recent else "older" if stock in titled else "fresh"
        item = dict(row, original=rank, group=group)
        if seats[group]:
            seats[group] -= 1
            selected.append(item)
        else:
            rest.append(item)
        if len(selected) == 20:
            break
    return sorted(selected + rest[:20-len(selected)], key=lambda r: r["original"])


def watch(day, folder=None):
    """Prefer the first immutable snapshot. A rebuild never writes to the ledger."""
    if ledger.DB.exists():
        with ledger.connect() as con:
            row = con.execute("""SELECT genuine, payload, warning FROM snapshots
                                  JOIN snapshot_context USING(day) WHERE day=?""", (day,)).fetchone()
        if row:
            stored = json.loads(row["payload"]).get("quota")
            if stored:
                return dict(day=day, rows=stored, source="genuine" if row["genuine"] else "late",
                            warning=row["warning"])
    if day < "2026-12-24":
        raise ValueError("12＋4＋4 自 2026-12-24 提供試算，較早日期不套用後來的權重")
    folder = Path(folder or fw.FWD)
    bars, sectors = folder / "bars.csv", folder / "sector.csv"
    panel = nw._load_full_market(str(bars), str(sectors), nw._stamp([bars, sectors]), nw._stamp([nd.STOCK_XLSX]))
    dt = pd.Timestamp(day)
    if dt not in panel["days"]:
        raise ValueError("查詢日沒有行情")
    end = panel["days"].get_loc(dt) + 1
    panel = {k: v[:end] if k in ("days", "h", "l", "c", "amt", "vol") else v for k,v in panel.items()}
    history = fam._familiar_history(dt)
    ranked = original(panel, folder, history_at_close=history, full=True)
    return dict(day=day, rows=allocate(ranked, history[0], history[2]), source="preview", warning="")


def daily(expected=None, folder=None, sync=True):
    folder = Path(folder or fw.FWD)
    bars, sectors = folder / "bars.csv", folder / "sector.csv"
    panel = nw._load_full_market(str(bars), str(sectors), nw._stamp([bars, sectors]), nw._stamp([nd.STOCK_XLSX]))
    days = panel["days"].strftime("%Y-%m-%d").tolist()
    day = days[-1]
    if expected and day != expected:
        raise ValueError("行情日與對帳日不一致")
    with ledger.connect() as con:
        if con.execute("SELECT 1 FROM snapshots WHERE day=?", (day,)).fetchone():
            print(f"買進預測 {day} 已封存，維持原排名")
            return
    warning = ""
    if sync:
        try:
            lin_streams.sync()
        except Exception as exc:
            warning = f"直播同步失敗，使用本機標題（{type(exc).__name__}）"
            print(warning, flush=True)
    else:
        warning = "使用本機標題"
    b, s = nd.load("new", cache=folder / "neck")
    if b.c.index[-1] != panel["days"][-1]:
        raise ValueError("籌碼快取與股價日期不一致")
    # All rankers and the ledger share a single reading of the title and slip history.
    history = fam._familiar_history(pd.Timestamp(day))
    pools = {key: set() for key in ledger.METHODS}
    groups = {}
    for key, scan in (("pocket", fam.scan_familiar_stocks), ("leader", nw.scan_new_stocks)):
        result = scan(pd.Timestamp(day), folder, fallback_b=b, fallback_s=s,
                      history_at_close=history, eligible=pools[key])
        rows = next(m["rows"] for m in result["methods"] if m["id"] == key)
        groups[key] = [dict(stock=r["stock"], name=r["name"]) for r in rows[:20]]
    ranked = original(panel, folder, history_at_close=history, eligible=pools["no_chips"], full=True)
    groups["no_chips"] = ranked[:20]
    context = dict(titled=sorted(history[2]), recent=sorted(history[0]), disclosed=sorted(history[3]),
                   quota=allocate(ranked, history[0], history[2]),
                   pools={key: sorted(pool) for key, pool in pools.items()})
    now = datetime.now(fw.TZ)
    genuine = (now >= datetime.combine(pd.Timestamp(day).date(), time(13, 30), tzinfo=fw.TZ)
               and fw.is_genuine(day, day, now))
    ledger.freeze(days, groups, now, genuine, warning, context=context)
    print(f"買進預測 {day} 三榜及 12＋4＋4 封存完成，前瞻={genuine}", flush=True)


if __name__ == "__main__":
    daily()
