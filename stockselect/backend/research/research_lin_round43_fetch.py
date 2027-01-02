"""Round 43 data: archives that still contain companies delisted later. See research/lin_round43/design.md.

Everything goes to .local/lin_round43 (research only). The database is never written.
Steps, in this order: revenue | parse | plan | listed | prices | reductions
The .xls parser needs xlrd 2.0.1:  pip install --no-deps --target <folder> xlrd==2.0.1
and then PYTHONPATH=<folder> for the step "parse" only.
"""
import argparse
import csv
import io
import json
import re
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parents[1]
CACHE = HERE / ".local" / "lin_round43"
RAW = CACHE / "revenue"
FM = CACHE / "finmind"
MONTHS = pd.period_range("2009-12", "2026-11", freq="M")
SITES = {
    "twse": "https://www.twse.com.tw/staticFiles/inspection/inspection/04/003/{ym}_C04003.zip",
    "tpex": "https://www.tpex.org.tw/storage/statistic/sales_revenue/O_{ym}.xls",
    # the TWSE revenue file leaves out foreign-registered companies; the valuation file lists every company with its industry
    "value": "https://www.twse.com.tw/staticFiles/inspection/inspection/04/001/{ym}_C04001.zip",
}
AGENT = {"User-Agent": "Mozilla/5.0"}
INNOVATION = ("6854",)                                 # on the innovation board, printed without the usual suffix
API = "https://api.finmindtrade.com/api/v4/data"
DAILY = {                                              # one stock, one month, straight from the exchange
    "twse": "https://www.twse.com.tw/exchangeReport/STOCK_DAY?response=json&date={ym}01&stockNo={stock}",
    "tpex": "https://www.tpex.org.tw/www/zh-tw/afterTrading/tradingStock?code={stock}&date={ym}&id=&response=json",
}
FIRST, LAST = "2011-06-01", "2026-12-18"      # the span of the two research snapshots


def get(url, tries=4, wait=20):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as reply:
                return reply.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if k == tries - 1:
                raise
            time.sleep(wait * (k + 1))


def good(raw, site):
    return raw[:4] == (b"\xd0\xcf\x11\xe0" if site == "tpex" else b"PK\x03\x04")


def fetch_site(site, pause=1.0):
    done, bad = 0, []
    for month in MONTHS:
        ym = month.strftime("%Y%m")
        path = RAW / f"{site}_{ym}.bin"
        if path.exists() and good(path.read_bytes()[:8], site):
            done += 1
            continue
        raw = get(SITES[site].format(ym=ym))
        if good(raw, site):
            path.write_bytes(raw)
            done += 1
        else:
            bad.append(ym)
        time.sleep(pause)
    return site, done, bad


def fetch_revenue():
    RAW.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(len(SITES)) as pool:
        for row in pool.map(fetch_site, SITES):
            print(*row, flush=True)


def number(v):
    """'NA', blanks and dashes mean the company had not reported."""
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return float("nan")


def tidy(text):
    return re.sub(r"\s+", "", str(text))


CODE = re.compile(r"^\s*(\d{4,6}[A-Z]?)\s+(\S.*)$")
GROUP = re.compile(r"^\s*(\d{2})\s+(\S.*)$")


def rows_of(sheet, first):
    """Rows of one archive sheet. `first` is the column of last month's revenue."""
    out, group = [], None
    for r in range(sheet.nrows):
        v = sheet.row_values(r)
        head = str(v[0])
        code = CODE.match(head)
        if code:
            last, now, ytd, ago = (number(v[first + k]) for k in range(4))
            out.append((code[1], tidy(code[2]), group, now, last, ago, ytd))
            continue
        name = GROUP.match(head)
        if name:
            group = tidy(name[2])
    return out


def names_of(sheet):
    """Company list of the valuation file: a two-digit number starts an industry, a four-digit number is a company. No revenue."""
    out, group = [], None
    for r in range(sheet.nrows):
        v = [*sheet.row_values(r), ""]                                     # note sheets have a single column
        code, text = number(v[0]), tidy(v[1])
        if code != code or not text:
            continue
        if code < 100:
            group = text
        elif 1000 <= code < 10000:
            out.append((str(int(code)), text, group, *[float("nan")] * 4))
    return out


def parse_file(path):
    import xlrd
    site, ym = path.stem.split("_")
    raw = path.read_bytes()
    if site != "tpex":
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            raw = z.read(z.namelist()[0])
    book = xlrd.open_workbook(file_contents=raw, logfile=io.StringIO())
    rows = [row for sheet in book.sheets() for row in (names_of(sheet) if site == "value" else rows_of(sheet, 1 if site == "twse" else 2))]
    x = pd.DataFrame(rows, columns=["stock", "name", "industry", "revenue", "last_month", "last_year", "ytd"])
    x.insert(0, "month", pd.Timestamp(ym + "01"))
    x.insert(1, "market", site)
    return x


def parse():
    with ProcessPoolExecutor(8) as pool:
        frames = list(pool.map(parse_file, sorted(RAW.glob("*.bin")), chunksize=8))
    x = pd.concat(frames, ignore_index=True)
    known = x.market != "value"
    extra = x[~known & ~pd.MultiIndex.from_frame(x[["month", "stock"]]).isin(pd.MultiIndex.from_frame(x.loc[known, ["month", "stock"]]))]
    extra = extra.drop_duplicates()                                       # one month repeats the same list on three sheets
    x = pd.concat([x[known], extra], ignore_index=True)
    x.to_pickle(CACHE / "archive.pkl")
    print(len(frames), "files", len(x), "rows", x.stock.nunique(), "stocks,", len(extra), "rows without revenue", flush=True)


def tidy_label(c):
    return c.str.replace("類$", "", regex=True).str.replace("周邊", "週邊")


def managed():
    """First month in which a company is on the official list only as a managed stock: it has left the exchange by then."""
    x = pd.read_pickle(CACHE / "archive.pkl")
    return x[tidy_label(x.industry) == "管理股票"].groupby("stock").month.min()


def archive():
    """One row per company and month: the official industry label and revenue as published at the time.
    Innovation-board companies are left out: ordinary investors could not buy them, and the database has no prices for them."""
    from research_lin_ai import TECH_INDUSTRIES
    x = pd.read_pickle(CACHE / "archive.pkl")
    x["industry"] = tidy_label(x.industry)
    x = x[(x.industry != "管理股票") & ~x.name.str.contains("-(?:KY)?創") & ~x.stock.isin(INNOVATION)].sort_values(["stock", "month"], kind="stable")
    assert not x.duplicated(["month", "stock"]).any()
    label = x.groupby("stock").industry
    misprint = (x.market == "value") & (x.month == "2021-12-01")          # that one file was printed with other, partly wrong headings
    x["industry"] = x.industry.mask(misprint, label.shift(1).fillna(label.shift(-1))).fillna(x.industry)
    return x.assign(tech=x.industry.isin(TECH_INDUSTRIES)).sort_values(["month", "stock"], kind="stable").reset_index(drop=True)


def gaps(close):
    """(stock, month) without a single price although the stock traded before and after."""
    has = close.notna()
    count = has.groupby(has.index.to_period("M")).sum()
    out = []
    for s in count.columns[count.eq(0).any()]:
        q = count[s]
        on = (q > 0).to_numpy().nonzero()[0]
        if len(on):
            out += [(s, str(k)) for k, v in q.iloc[on[0]:on[-1]].items() if not v]
    return out


def late_start(close, official, least=3):
    """(stock, month) on the official list before the first price of a stock. One or two months are normal: the list runs a little ahead of the listing.
    More means that its early history is missing, mostly from before it moved to the other market."""
    first = {s: str(q.first_valid_index().to_period("M")) for s, q in close.items() if q.notna().any()}
    out = []
    for s, months in official.items():
        early = [m for m in months if m < first.get(s, "9")]
        if len(early) >= least:
            out += [(s, m) for m in early]
    return out


def plan():
    """What has to be fetched. Counts only, no returns."""
    import research_lin_growth as g
    x = archive()
    tech = set(x[x.tech & (x.month >= FIRST)].stock)
    industry = g.read_csv(g.DATA, "sector").set_index("stock_id").industry
    from research_lin_ai import TECH_INDUSTRIES
    ours = set(industry.index[industry.isin(TECH_INDUSTRIES)])
    have, closes = set(), []
    for folder in (g.DATA / "early", g.DATA):
        bar = g.read_csv(folder, "bars", ["trade_date"])
        have |= set(bar.stock_id)
        closes.append(bar[bar.stock_id.isin(tech | ours)].pivot(index="trade_date", columns="stock_id", values="adj_close").sort_index())
    missing, late = [], []
    on = x[x.stock.isin((tech | ours) & have)].assign(ym=x.month.dt.strftime("%Y-%m"))
    for close in closes:
        missing += gaps(close)
        a, z = close.index[[0, -1]].strftime("%Y-%m")
        late += late_start(close, on[on.ym.between(a, z)].groupby("stock").ym.agg(list))
    rows = [(s, "", "absent") for s in sorted(tech - have)]
    rows += [(*k, "gap") for k in sorted(set(missing))]
    rows += [(*k, "late") for k in sorted(set(late))]
    d = pd.DataFrame(rows, columns=["stock", "month", "why"])
    d.to_csv(CACHE / "plan.csv", index=False)
    print(d.groupby("why").agg(rows=("stock", "size"), stocks=("stock", "nunique")).to_string(), flush=True)


def traded(stock, month, market, pause=3.0):
    """Days of one month on which the exchange's own table lists the stock."""
    ym = month.strftime("%Y%m")
    path = CACHE / "listed" / f"{market}_{stock}_{ym}.json"
    if not path.exists():
        date = ym if market == "twse" else month.strftime("%Y%%2F%m%%2F01")
        raw = get(DAILY[market].format(ym=date, stock=stock))
        json.loads(raw)
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(raw)
        time.sleep(pause)
    j = json.loads(path.read_text("utf-8"))
    rows = (j.get("data") if market == "twse" else j["tables"][0]["data"]) or []
    parts = [re.findall(r"\d+", r[0]) for r in rows]
    return sorted(pd.Timestamp(int(y) + 1911, int(m), int(d)) for y, m, d in parts)


def first_day(stock, month, market):
    """First day on the exchange. The monthly files are off by a month or so, and foreign companies can be missing from them for longer."""
    here = traded(stock, month, market)
    if here:
        while month > pd.Timestamp(FIRST) and (q := traded(stock, month - pd.DateOffset(months=1), market)):
            month, here = month - pd.DateOffset(months=1), q
        return here[0]
    for k in range(1, 5):
        if here := traded(stock, month + pd.DateOffset(months=k), market):
            return here[0]
    raise LookupError((stock, month, market))


def fetch_listed():
    """The public price source also holds emerging-market prices from before the listing; this says where to cut."""
    x = archive()
    d = pd.read_csv(CACHE / "plan.csv", dtype=str)
    x = x[x.stock.isin(d[d.why != "gap"].stock)].sort_values("month").groupby("stock").first()
    x = x[x.month >= pd.Timestamp(FIRST) - pd.DateOffset(months=1)]
    rows = []
    for s, q in x.iterrows():
        rows.append((s, first_day(s, q.month, "tpex" if q.market == "tpex" else "twse").date()))
        print(*rows[-1], q.month.date(), q.market, flush=True)
    pd.DataFrame(rows, columns=["stock", "day"]).to_csv(CACHE / "listed.csv", index=False)


def fetch_prices():
    FM.mkdir(parents=True, exist_ok=True)
    d = pd.read_csv(CACHE / "plan.csv", dtype=str)
    absent, gap, late = [sorted(d[d.why == k].stock.unique()) for k in ("absent", "gap", "late")]
    jobs = [("TaiwanStockPrice", s) for s in absent]
    jobs += [("TaiwanStockInstitutionalInvestorsBuySell", s) for s in absent]
    jobs += [("TaiwanStockPrice", s) for s in dict.fromkeys(gap + late)]
    for k, (dataset, s) in enumerate(jobs, 1):
        rows = finmind(dataset, s, FIRST, LAST)
        print(k, len(jobs), dataset[11:20], s, len(rows), flush=True)


def finmind(dataset, stock, start, end, pause=2.0):
    """One stock, one dataset. The free quota is by the hour, so wait instead of hammering."""
    path = FM / f"{dataset}_{stock}_{start}_{end}.json"
    if path.exists():
        return json.loads(path.read_text("utf-8"))
    url = f"{API}?dataset={dataset}&data_id={stock}&start_date={start}&end_date={end}"
    for _ in range(8):
        try:
            body = json.loads(get(url, tries=1))
        except urllib.error.HTTPError as error:
            if error.code not in (402, 429):
                raise
            print("quota reached, waiting ten minutes", flush=True)
            time.sleep(600)
            continue
        assert body.get("status") == 200, (dataset, stock, body.get("msg"))
        path.write_text(json.dumps(body["data"], ensure_ascii=False), "utf-8")
        time.sleep(pause)
        return body["data"]
    raise RuntimeError("still over quota")


# ---------- capital reductions that are in no official table ----------

def decode(raw):
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp950", "replace")                                # older files of the listed market


def raw_rows(stock, months, root):
    """The project's raw daily files: day, close (nan without a trade), printed change, and whether that change compares with the last close."""
    out = []
    for month in months:
        path = root / stock / f"{stock}_{month:%Y%m}.csv"
        head = None
        for row in csv.reader(decode(path.read_bytes()).splitlines()) if path.exists() else ():
            row = [c.strip() for c in row]
            if head is None:
                if any(c.startswith("收盤") for c in row):
                    head = [next(n for n, c in enumerate(row) if c.startswith(k)) for k in ("收盤", "漲跌")]
            elif row and (day := re.match(r"(\d{2,3})/(\d{1,2})/(\d{1,2})", row[0])):
                y, m, d = map(int, day.groups())
                close, change = (number(re.sub("[+X]", "", row[n])) for n in head)
                out.append((pd.Timestamp(y + 1911, m, d), close, change, "X" not in row[head[1]]))
    return pd.DataFrame(out, columns=["day", "close", "change", "plain"]).drop_duplicates("day")


def public_rows(stock):
    d = pd.DataFrame(finmind("TaiwanStockPrice", stock, FIRST, LAST), columns=["date", "close", "spread"])
    return pd.DataFrame(dict(day=pd.to_datetime(d.date), close=d.close.where(d.close > 0), change=d.spread, plain=True)).drop_duplicates("day")


def resumptions(rows, days, known=(), least=5):
    """First trade after `least` sessions or more without a single line in the official table, unless an event is on record.
    That day's close minus its printed change is the official reference price."""
    rows = rows[rows.day.isin(days)].sort_values("day").reset_index(drop=True)
    at = days.get_indexer(rows.day)
    on = np.flatnonzero(rows.close.notna())
    out = []
    for p, q in zip(on[:-1], on[1:]):
        quiet = q - p - 1
        a, b = rows.iloc[p], rows.iloc[q]
        if at[q] - at[p] - 1 - quiet < least or any(a.day < e <= b.day for e in known):
            continue
        out.append(dict(before=a.day, day=b.day, sessions=int(at[q] - at[p]), quiet=int(quiet), last=a.close, close=b.close,
                        reference=round(b.close - b.change, 4) if b.plain else np.nan))
    return out


def shares_cut(shares, before, day):
    """Shares issued before and after the first fall around a suspension; the register can be up to a year late."""
    x = shares[(shares.index >= before - pd.Timedelta(days=75)) & (shares.index <= day + pd.Timedelta(days=400))]
    down = np.flatnonzero(x.to_numpy()[1:] < .98 * x.to_numpy()[:-1])
    return (int(x.iloc[down[0]]), int(x.iloc[down[0] + 1])) if len(down) else (0, 0)


def decide(row, limit=.105):
    """Ratio to apply, 0 for none. Without days of trading in between a new reference price can only be an event;
    with them it needs fewer shares as proof. Where no change was printed, the shares themselves give the ratio."""
    fewer = row["shares_after"] and row["shares_before"] / row["shares_after"]
    ratio, jump = row["reference"] / row["last"], abs(row["close"] / row["last"] - 1) > limit
    if ratio != ratio:
        return fewer if jump and fewer else 0
    if row["reference"] == row["close"] and not (jump or fewer):              # a change of zero often means that none was printed
        return 0
    return ratio if abs(ratio - 1) > .05 and (not row["quiet"] or fewer) else 0


def reductions():
    """The official table starts in 2011 for the listed market and in 2013 for the over-the-counter market. Older reductions were never adjusted."""
    import research_lin_growth as g
    import research_lin_portfolio as pf
    from research_lin_ai import TECH_INDUSTRIES
    root = Path(pf.data.CSV_ROOT)
    corp = pd.read_csv(root / "CorpActions" / "corp_actions.csv", dtype={"stock_id": str}, parse_dates=["date"], encoding="utf-8-sig")
    known = {s: list(d.date) for s, d in corp.groupby("stock_id")}
    d = pd.read_csv(CACHE / "plan.csv", dtype=str)
    absent, gap, late = [set(d[d.why == k].stock) for k in ("absent", "gap", "late")]
    industry = g.read_csv(g.DATA, "sector").set_index("stock_id").industry
    x = archive()
    tech = set(x[x.tech & (x.month >= FIRST)].stock) | set(industry.index[industry.isin(TECH_INDUSTRIES)])
    closes = []
    for folder in (g.DATA / "early", g.DATA):
        bar = g.read_csv(folder, "bars", ["trade_date"])
        closes.append(bar[bar.stock_id.isin(tech - absent)].pivot(index="trade_date", columns="stock_id", values="adj_close").sort_index())
    days = closes[0].index.union(closes[1].index)
    start = pd.concat([c.apply(pd.Series.first_valid_index) for c in closes], axis=1).min(axis=1)      # first price in the database
    today = set(industry.index[industry.isin(TECH_INDUSTRIES)])
    found = {}
    for c in closes:
        for s in c.columns:
            on = np.flatnonzero(c[s].notna())
            for p, q in zip(on[:-1], on[1:]):
                if q - p <= 5:
                    continue
                rows = raw_rows(s, pd.date_range(c.index[p].replace(day=1), c.index[q], freq="MS"), root)
                if s in gap:                                                # a month stored under another name is not a suspension
                    rows = pd.concat([rows, public_rows(s)]).drop_duplicates("day")
                    rows = rows[(rows.day >= c.index[p]) & (rows.day <= c.index[q])]
                for r in resumptions(rows, days, known.get(s, ())):
                    found[s, r["day"]] = r | dict(stock=s, origin="ours" if s in today else "other")
    first, left = pd.read_csv(CACHE / "listed.csv", dtype={"stock": str}, parse_dates=["day"]).set_index("stock").day, managed()
    for s in sorted(absent | late):
        rows = public_rows(s)
        rows = rows[(rows.day >= first.get(s, pd.Timestamp(FIRST))) & (rows.day < left.get(s, pd.Timestamp(LAST) + pd.Timedelta(days=1)))]
        if s in late:
            rows = rows[rows.day <= start[s]]
        for r in resumptions(rows, days, known.get(s, ())):
            found[s, r["day"]] = r | dict(stock=s, origin="absent" if s in absent else "ours" if s in today else "other")
    out = []
    for (s, day), r in sorted(found.items(), key=lambda q: (q[0][1], q[0][0])):
        path = root / "Fundamentals" / s / f"{s}_shareholding.csv"
        cut = (0, 0)
        if path.exists():
            z = pd.read_csv(path, encoding="utf-8-sig", usecols=["date", "NumberOfSharesIssued"], parse_dates=["date"]).dropna().set_index("date").NumberOfSharesIssued
            cut = shares_cut(z[z > 0].sort_index(), r["before"], day)
        r |= dict(shares_before=cut[0], shares_after=cut[1])
        r["ratio"] = round(decide(r), 6)
        moved = abs(r["reference"] / r["last"] - 1) > .05 if r["reference"] == r["reference"] else abs(r["close"] / r["last"] - 1) > .105
        if moved:
            out.append(r | dict(day=day.date(), before=r["before"].date()))
    cols = ["stock", "origin", "before", "day", "sessions", "quiet", "last", "close", "reference", "shares_before", "shares_after", "ratio"]
    out = pd.DataFrame(out)[cols]
    out.to_csv(HERE / "research" / "lin_round43" / "reductions.csv", index=False, encoding="utf-8-sig")
    print(out.to_string(), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    STEPS = {"revenue": fetch_revenue, "parse": parse, "plan": plan, "listed": fetch_listed, "prices": fetch_prices, "reductions": reductions}
    p.add_argument("step", choices=list(STEPS))
    STEPS[p.parse_args().step]()
