"""12/17 直播匿名圖研究。只讀行情，不匯入決策中心。"""
import sys as _sys; from pathlib import Path as _Path; [_sys.path.insert(0, _p) for _p in (str(_Path(__file__).resolve().parents[1]), str(_Path(__file__).resolve().parent)) if _p not in _sys.path]
from datetime import date, timedelta
from io import StringIO

import numpy as np
import pandas as pd

from app import db

# 25:10 畫面原始 640×360，從左至右每根實體的開、收盤 y 座標。
BODY = [
    (241,252),(261,253),(250,242),(238,217),(213,200),(193,203),(201,228),
    (223,231),(234,249),(240,201),(188,167),(169,155),(156,129),(136,154),
    (146,157),(162,158),(155,124),(115,91),(89,45),(45,57),(74,56),(34,90),
    (109,161),(161,148),(153,214),(221,191),(183,129),(139,174),(177,153),
]


def prices(start, end, raw=False):
    prefix = "" if raw else "adj_"
    buf = StringIO()
    with db._cursor() as cur:
        sql = cur.mogrify(f"""
            SELECT trade_date,stock_id,{prefix}open,{prefix}high,{prefix}low,{prefix}close,amount
            FROM price_daily JOIN stock USING(stock_id)
            WHERE security_type='stock' AND trade_date BETWEEN %s AND %s
              AND {prefix}open>0 AND {prefix}low>0 AND {prefix}close>0 AND {prefix}high>0
        """, (start, end))
        cur.copy_expert("COPY (" + sql.decode("utf8") + ") TO STDOUT WITH CSV", buf)
    buf.seek(0)
    frame = pd.read_csv(buf, names=["day","id","o","h","l","c","amt"],
                        parse_dates=["day"], dtype={"id": str})
    return frame.pivot(index="day", columns="id").sort_index()


def match():
    bars = prices(date(2026, 4, 1), date(2026, 12, 17), raw=True)
    ids = bars.o.columns[bars.o.columns.str.fullmatch(r"6\d{3}")]
    target = -np.array(BODY).ravel()
    for label, op, cl in [
        ("日", bars.o, bars.c),
        ("週", bars.o.resample("W-SUN").first(), bars.c.resample("W-SUN").last()),
    ]:
        pairs = np.stack([x[ids].tail(len(BODY)).values for x in [op, cl]], axis=1)
        values = pd.DataFrame(pairs.reshape(len(target), -1), columns=ids).dropna(axis=1)
        scores = values.corrwith(pd.Series(target)).dropna().sort_values(ascending=False)
        print(label, len(scores), scores.head(3).round(6).to_dict())


def thursdays(bars, year, *, forward=True):
    o, h, l, c = bars.o, bars.h, bars.l, bars.c
    liquid = bars.amt.rolling(20).mean() >= 20_000_000
    # 僅用之前已完成的週線，本週只取週一到當日。
    wo = o.resample("W-SUN").first()
    wc = c.resample("W-SUN").last()
    wl = l.resample("W-SUN").min()
    result = []
    for i, d in enumerate(o.index):
        if d.year != year or d.weekday() != 3 or (forward and i+6 >= len(o)):
            continue
        week = d + timedelta(days=3)
        if week not in wo.index or wo.index.get_loc(week) < 3:
            continue
        k = wo.index.get_loc(week)
        start = d - timedelta(days=3)
        opening = o.loc[start:d].bfill().iloc[0]
        low = l.loc[start:d].min()
        high = h.loc[start:d].max()
        close = c.iloc[i]
        base = (liquid.iloc[i] & (wc.iloc[k-2] >= wo.iloc[k-2]*1.08)
                & (wc.iloc[k-1] < wo.iloc[k-1]) & (wc.iloc[k-1] < wc.iloc[k-2])
                & (low > wl.iloc[k-3]) & (close > opening)
                & (close >= wo.iloc[k-2]) & (close < wc.iloc[k-2]))
        shadow = (opening-low) >= (high-low)*.40
        # 事件研究，固定下一交易日開盤至第六日開盤，不推定可成交。
        returns = (o.iloc[i+6]/o.iloc[i+1]-1)*100 if forward else None
        for sid in base.index[base]:
            result.append((d, sid, bool(shadow[sid]), returns[sid] if forward else None))
    return result


def check_example():
    bars = prices(date(2026, 11, 1), date(2026, 12, 17))
    sample = {sid: shadow for day, sid, shadow, _ in thursdays(bars, 2026, forward=False)
              if day.date() == date(2026, 12, 17)}
    print("12/17 符合結構", len(sample), "其中長下影", sum(sample.values()),
          "聯茂是否符合長下影組", sample.get("6213"))


def study():
    rows = []
    for year in range(2017, 2027):
        bars = prices(date(year-1, 11, 1), min(date(year+1, 1, 31), date(2026, 12, 11)))
        rows.extend(thursdays(bars, year))
    events = pd.DataFrame(rows, columns=["day","stock","shadow","ret"])
    print("缺價", events.ret.isna().sum())
    valid = events.dropna()
    for label, sample in (("全期", valid), ("2017–2021", valid[valid.day.dt.year <= 2021]),
                          ("2022–2026", valid[valid.day.dt.year >= 2022])):
        print(label)
        print(sample.groupby("shadow").ret.agg(["count","mean","median",lambda r: (r>0).mean()]))
        paired = sample.groupby(["day","shadow"]).ret.mean().unstack().dropna()
        print("同日兩組皆有", len(paired), "等權平均差", (paired[True]-paired[False]).mean())


if __name__ == "__main__":
    match()
    check_example()
    study()
