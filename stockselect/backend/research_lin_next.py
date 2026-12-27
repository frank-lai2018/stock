"""Follow-up research using frozen historical evening scores only."""
import csv
from pathlib import Path
from types import SimpleNamespace
from datetime import date
import numpy as np
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parent
OUT = ROOT/"research"
CACHE = ROOT/".local"
GROUPS = {"全部":lambda x: True, "從沒標過":lambda x:x["new"], "曾標過":lambda x:not x["new"]}


def read(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def load(*extra):
    with np.load(CACHE/"lin_followup"/"market.npz") as a:
        m = SimpleNamespace(**{k:a[k] for k in ("ids","days","score","ever",*extra)})
    m.dates = m.days.astype("datetime64[D]").astype(str).tolist()
    m.idx = {k:i for i,k in enumerate(m.ids)}
    m.times = np.flatnonzero(np.isfinite(m.score).any(axis=1))
    m.times = m.times[m.times<len(m.days)-1]
    m.rank = ranks(m.score)
    m.orders = []
    for a in read(OUT/"lin_round74"/"tests.csv"):
        if a["kind"]!="slip" or a["way"]!="no_chips":
            continue
        t,j = m.dates.index(a["day"])-1,m.idx[a["stock"]]
        assert t in m.times and m.rank[t,j]==float(a["position"])
        assert (a["ever"]=="True")==bool(m.ever[t,j])
        m.orders.append(dict(day=a["day"],prior=m.dates[t],stock=a["stock"],name=a["name"],
                             quarter=a["quarter"],new=not bool(m.ever[t,j]),old=int(m.rank[t,j]),t=int(t),j=j))
    assert len(m.orders)==102 and sum(x["new"] for x in m.orders)==33
    assert sum(x["old"]<=20 for x in m.orders)==48
    return m


def ranks(score):
    # Candidates have unique ordinal ranks. Ties keep stock-code order.
    order = np.argsort(-score,axis=1,kind="stable")
    result = np.full(score.shape,9999,dtype=np.int16)
    np.put_along_axis(result,order,np.arange(1,score.shape[1]+1,dtype=np.int16)[None,:],axis=1)
    result[~np.isfinite(score)] = 9999
    return result


def save(n,key,rows):
    folder = OUT/f"lin_round{n}"
    folder.mkdir(exist_ok=True)
    with (folder/f"{key}.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer = csv.DictWriter(f,list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def table(headers, rows):
    return "\n".join("|"+"|".join(map(str,line))+"|" for line in [headers,["---"]*len(headers),*rows])


def publish(n,title,body):
    dest = OUT/f"lin_round{n}_20261227"
    names = {"events":"逐筆核對","summary":"統計","quarters":"逐季結果","daily":"每日名單變動",
             "windows":"連續樣本","selection":"跨期比較","signals":"訊號來源","precision":"每席命中"}
    links = " · ".join(f"[{names.get(p.stem,p.stem)}]({p.parent.name}/{p.name})"
                       for p in sorted((OUT/f"lin_round{n}").glob("*.csv")))
    md = (f"# 第 {n} 輪｜{title}\n\n2026-12-27　強哥研究　·　歷史資料截至 2026-12-24\n\n"+body.strip()
          +f"\n\n## 核對資料\n\n{links} · [研究設計](lin_next.md)\n\n"
          +f"重跑指令 `python research_lin_round{n}.py`。本輪檢查公開買進能否提前列到，未公開交易無從核對，也不能據此推論投資報酬。\n")
    dest.with_suffix(".md").write_text(md,encoding="utf8")
    css = """body{font:17px/1.8 system-ui,sans-serif;color:#213148;max-width:900px;margin:4vh auto;padding:0 5%}
    h1{font-size:1.65em;line-height:1.45;border-top:6px solid #087261;padding-top:1em}
    h2,a,strong{color:#086459}h2{font-size:1.25em;margin-top:1.6em}p:first-of-type{color:#64748b}
    table{display:block;overflow:auto;border-collapse:collapse}td,th{padding:.45em .85em;white-space:nowrap;
    border-bottom:1px solid #cad6e1;text-align:right}th{background:#e0f0eb}td:first-child,th:first-child{text-align:left}
    code{overflow-wrap:anywhere;background:#f1f5f9}"""
    html = MarkdownIt("commonmark",{"html":False}).enable("table").render(md)
    dest.with_suffix(".html").write_text(f'<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title><style>{css}</style><body>{html}</body></html>',encoding="utf8")
    print(body[:435])