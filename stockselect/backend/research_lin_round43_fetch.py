"""Round 43 data: archives that still contain companies delisted later. See research/lin_round43/design.md.

Everything goes to .local/lin_round43 (research only). The database is never written.
Steps: revenue | parse | plan | prices
The .xls parser needs xlrd 2.0.1:  pip install --no-deps --target <folder> xlrd==2.0.1
and then PYTHONPATH=<folder> for the step "parse" only.
"""
import argparse
import io
import json
import re
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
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


def archive():
    """One row per company and month: the official industry label and revenue as published at the time.
    Innovation-board companies are left out: ordinary investors could not buy them, and the database has no prices for them."""
    from research_lin_ai import TECH_INDUSTRIES
    x = pd.read_pickle(CACHE / "archive.pkl")
    x["industry"] = x.industry.str.replace("類$", "", regex=True).str.replace("周邊", "週邊")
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


def plan():
    """What has to be fetched. Counts only, no returns."""
    import research_lin_growth as g
    x = archive()
    tech = set(x[x.tech & (x.month >= FIRST)].stock)
    industry = g.read_csv(g.DATA, "sector").set_index("stock_id").industry
    from research_lin_ai import TECH_INDUSTRIES
    ours = set(industry.index[industry.isin(TECH_INDUSTRIES)])
    have, missing = set(), []
    for folder in (g.DATA / "early", g.DATA):
        bar = g.read_csv(folder, "bars", ["trade_date"])
        have |= set(bar.stock_id)
        bar = bar[bar.stock_id.isin(tech | ours)]
        missing += gaps(bar.pivot(index="trade_date", columns="stock_id", values="adj_close").sort_index())
    rows = [(s, "", "absent") for s in sorted(tech - have)]
    rows += [(*k, "gap") for k in sorted(set(missing))]
    d = pd.DataFrame(rows, columns=["stock", "month", "why"])
    d.to_csv(CACHE / "plan.csv", index=False)
    print(d.groupby("why").agg(rows=("stock", "size"), stocks=("stock", "nunique")).to_string(), flush=True)


def fetch_prices():
    FM.mkdir(parents=True, exist_ok=True)
    d = pd.read_csv(CACHE / "plan.csv", dtype=str)
    absent, gap = [sorted(d[d.why == k].stock.unique()) for k in ("absent", "gap")]
    jobs = [("TaiwanStockPrice", s) for s in absent]
    jobs += [("TaiwanStockInstitutionalInvestorsBuySell", s) for s in absent]
    jobs += [("TaiwanStockPrice", s) for s in gap]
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


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    STEPS = {"revenue": fetch_revenue, "parse": parse, "plan": plan, "prices": fetch_prices}
    p.add_argument("step", choices=list(STEPS))
    STEPS[p.parse_args().step]()
