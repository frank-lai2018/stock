"""Round 58 data: gross and operating margins of every quarter since 2010. See research/lin_round58/design.md.

Everything goes to .local/lin_round58 (research only). The database is only read, never written.
Downloaded pages are untrusted, so this program stands alone and is run in isolated mode:
    python -I -X utf8 research_lin_round58_fetch.py mops       official tables of the whole market, one page per quarter, market and table
    python -I -X utf8 research_lin_round58_fetch.py finmind    electronics companies that have left the exchange
    python -I -X utf8 research_lin_round58_fetch.py parse      both, as plain tables
The step `database` needs DATABASE_URL and saves the project's own table of quarterly figures:
    python -X utf8 research_lin_round58_fetch.py database
"""
import argparse
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from html import unescape
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[1]
CACHE = HERE / ".local" / "lin_round58"
PAGES, FM = CACHE / "mops", CACHE / "finmind"
SITE = "https://mopsov.twse.com.tw/mops/web/ajax_{table}"
API = "https://api.finmindtrade.com/api/v4/data"
AGENT = {"User-Agent": "Mozilla/5.0"}
MARKETS = dict(sii="listed", otc="over the counter")
TABLES = {                                                            # what each official table holds, and for which years (ROC calendar)
    "t51sb13": range(99, 102),                                        # consolidated income statements before 2013
    "t51sb08": range(99, 102),                                        # the same of the company alone
    "t163sb06": range(102, 116),                                      # margins since 2013, the year so far
}
LAST = (115, 3)                                                       # third quarter of 2026
WANTED = ("Revenue", "GrossProfit", "OperatingIncome")


def jobs():
    return [(table, market, year, season) for table, years in TABLES.items() for year in years for season in range(1, 5) for market in MARKETS if (year, season) <= LAST]


def page(table, market, year, season):
    return PAGES / f"{table}_{market}_{year}_{season}.html"


def rows_of(text):
    """Cells of every table row, as plain text."""
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", text, re.S | re.I):
        yield [re.sub(r"\s+", "", unescape(re.sub(r"<[^>]+>", "", c))) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S | re.I)]


def companies(text):
    return sum(bool(c) and re.fullmatch(r"\d{4}", c[0]) is not None for c in rows_of(text))


def fetch_mops(pause=4.0):
    PAGES.mkdir(parents=True, exist_ok=True)
    todo = [j for j in jobs() if not page(*j).exists()]
    for n, (table, market, year, season) in enumerate(todo, 1):
        form = dict(encodeURIComponent=1, step=1, firstin=1, off=1, isQuery="Y", TYPEK=market, year=year, season=f"{season:02d}")
        for attempt in range(6):
            try:
                with urllib.request.urlopen(urllib.request.Request(SITE.format(table=table), urllib.parse.urlencode(form).encode(), AGENT), timeout=90) as reply:
                    text = reply.read().decode("utf-8", "replace")
            except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
                text = str(error)
            found = companies(text)
            if found >= 300:
                page(table, market, year, season).write_text(text, "utf-8")
                break
            print("again later:", table, market, year, season, found, re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))[:120], flush=True)
            time.sleep(60 * (attempt + 1))
        else:
            raise RuntimeError((table, market, year, season))
        print(n, len(todo), table, market, year, season, found, flush=True)
        time.sleep(pause)


def missing():
    """Electronics companies of round 43 that are not listed any more; the official tables leave them out."""
    out = set()
    for key in ("2012-16", "2017-26"):
        d = pd.read_pickle(HERE / ".local" / "lin_round43" / f"{key}.pkl")
        out |= {str(s) for s, o in zip(d["ids"], d["origin"]) if o == "absent"}
    return sorted(out)


def fetch_finmind(pause=2.5):
    FM.mkdir(parents=True, exist_ok=True)
    todo = [s for s in missing() if not (FM / f"{s}.json").exists()]
    for n, stock in enumerate(todo, 1):
        url = f"{API}?dataset=TaiwanStockFinancialStatements&data_id={stock}&start_date=2010-01-01&end_date=2026-12-18"
        for _ in range(12):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as reply:
                    body = json.loads(reply.read())
                break
            except urllib.error.HTTPError as error:
                if error.code not in (402, 429):
                    raise
                print("quota reached, waiting ten minutes", flush=True)
                time.sleep(600)
            except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
                print("again later:", stock, error, flush=True)
                time.sleep(30)
        else:
            raise RuntimeError(stock)
        assert body.get("status") == 200, (stock, body.get("msg"))
        (FM / f"{stock}.json").write_text(json.dumps(body["data"], ensure_ascii=False), "utf-8")
        print(n, len(todo), stock, len(body["data"]), flush=True)
        time.sleep(pause)


def number(text):
    try:
        return float(str(text).replace(",", ""))
    except ValueError:
        return float("nan")


def parse_page(text, table):
    """(stock, revenue, gross profit, operating income) in thousands, or (stock, revenue in millions, gross margin, operating margin) for the later table; the year so far.
    Banks, insurers and brokers have tables of their own without a gross profit; their figures stay unknown, but it is known that there is a report."""
    at, width, out = None, 0, []
    want = ("營業收入", "毛利率(%)", "營業利益率(%)") if table == "t163sb06" else ("營業收入", "營業毛利(毛損)", "營業淨利(淨損)")
    for c in rows_of(text):
        if c and c[0] == "公司代號":
            at, width = [next((k for k, n in enumerate(c) if n.startswith(w)), None) for w in want], len(c)
        elif c and at and re.fullmatch(r"\d{4}", c[0]) and len(c) == width:
            out.append((c[0], *(number(c[k]) if None not in at else float("nan") for k in at)))
    return out


def parse():
    rows = []
    for table, market, year, season in jobs():
        got = parse_page(page(table, market, year, season).read_text("utf-8"), table)
        assert len(got) >= 300, (table, market, year, season, len(got))
        rows += [(table, market, year + 1911, season, *r) for r in got]
    x = pd.DataFrame(rows, columns=["table", "market", "year", "season", "stock", "revenue", "gross", "operating"])
    x.to_pickle(CACHE / "official.pkl")
    print(x.groupby("table").agg(rows=("stock", "size"), stocks=("stock", "nunique")).to_string(), flush=True)
    rows = []
    for stock in missing():
        for r in json.loads((FM / f"{stock}.json").read_text("utf-8")):
            if r["type"] in WANTED:
                rows.append((stock, r["date"], r["type"], float(r["value"])))
    y = pd.DataFrame(rows, columns=["stock", "quarter", "what", "value"]).drop_duplicates(["stock", "quarter", "what"], keep="last").pivot(index=["stock", "quarter"], columns="what", values="value").reset_index()
    y.columns.name = None
    y.to_pickle(CACHE / "delisted.pkl")
    print("delisted:", y.stock.nunique(), "of", len(missing()), "companies,", len(y), "quarters", flush=True)


def database():
    import os

    import psycopg2
    c = psycopg2.connect(os.environ["DATABASE_URL"])
    c.set_session(readonly=True)
    with c, c.cursor() as q:
        q.execute("SELECT stock_id, period_date, revenue, gross_profit, operating_income FROM fundamentals_quarterly ORDER BY 1, 2")
        rows = q.fetchall()
    c.close()
    x = pd.DataFrame(rows, columns=["stock", "quarter", "revenue", "gross", "operating"])
    x["quarter"] = pd.to_datetime(x.quarter)
    for c in ("revenue", "gross", "operating"):
        x[c] = pd.to_numeric(x[c]).astype(float)
    CACHE.mkdir(exist_ok=True)
    x.to_pickle(CACHE / "database.pkl")
    print(len(x), "rows", x.stock.nunique(), "stocks", x.quarter.min().date(), x.quarter.max().date(), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["mops", "finmind", "parse", "database"])
    dict(mops=fetch_mops, finmind=fetch_finmind, parse=parse, database=database)[p.parse_args().stage]()
