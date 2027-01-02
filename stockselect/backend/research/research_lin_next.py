"""Follow-up research using frozen historical evening scores only."""
import csv
from pathlib import Path
from types import SimpleNamespace
from datetime import date
import numpy as np
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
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
             "windows":"連續樣本","selection":"跨期比較","signals":"訊號來源","precision":"每席命中","power":"所需筆數",
             "features":"轉強特徵","cohort":"每檔首次結果","disclosures":"獲利說法與來源","opportunities":"候選檔次","omit":"逐月或逐股排除"}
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

def compare(n, m, title, rule, details, flag=None, score=None):
    """Compare one locked method with the same dated universe and monthly scores."""
    if flag is not None:
        assert flag.dtype==bool and flag.shape==m.score.shape
        score = m.score+.5*flag
    assert np.array_equal(np.isfinite(score),np.isfinite(m.score))
    place = ranks(score)
    data = [dict(**x,rank=int(place[x["t"],x["j"]]),base=int(x["old"]<=20),
                 hit=int(place[x["t"],x["j"]]<=20),
                 fired=int(flag[x["t"],x["j"]]) if flag is not None else "") for x in m.orders]
    save(n,"events",data)
    day = []
    for t in m.times:
        today = place[t]<=20
        assert today.sum()==20
        top = np.flatnonzero(today)
        group = top[np.argsort(place[t,top])]
        day.append(dict(evening=m.dates[t],day=m.dates[t+1],stocks=" ".join(m.ids[group]),
                        changes=int((today&(m.rank[t]>20)).sum()),new=int((today&(m.ever[t]==0)).sum()),
                        turnover=int((today&(place[t-1]>20)).sum()) if t>m.times[0] else "",
                        fired=int((flag[t]&np.isfinite(m.score[t])).sum()) if flag is not None else ""))
    save(n,"daily",day)

    def metrics(label,rows):
        deltas = {}
        for x in rows:
            deltas.setdefault(x["day"],[0,0])
            deltas[x["day"]][0] += x["hit"]-x["base"]
            deltas[x["day"]][1] += 1
        v = np.array(list(deltas.values()))
        sample = v[np.random.default_rng(n).integers(len(v),size=(5000,len(v)))].sum(axis=1)
        lo,hi = np.percentile(sample[:,0]/sample[:,1]*100,[2.5,97.5])
        return dict(group=label,total=len(rows),before=sum(x["base"] for x in rows),after=sum(x["hit"] for x in rows),
                    gain=sum(x["hit"]>x["base"] for x in rows),loss=sum(x["hit"]<x["base"] for x in rows),
                    lo=round(lo,2),hi=round(hi,2))

    a = [metrics(k,[x for x in data if f(x)]) for k,f in GROUPS.items()]
    b = [metrics(q,[x for x in data if x["quarter"]==q]) for q in sorted({x["quarter"] for x in data})]
    save(n,"summary",a)
    save(n,"quarters",b)
    rows = [[x["group"],x["total"],x["before"],x["after"],x["gain"],x["loss"],f'{x["lo"]:+.1f} 至 {x["hi"]:+.1f}'] for x in a+b]
    tab = table(["範圍","樣本","原榜","調整後","多中","掉出","差額區間（百分點）"],rows)
    turnover = np.mean([d["turnover"] for d in day[1:]])
    changes = np.mean([d["changes"] for d in day])
    action = ""
    if flag is not None:
        missed = [x for x in data if not x["base"]]
        action = (f"每日平均有 {np.mean([d['fired'] for d in day]):.1f} 檔候選符合，符合者加 0.5 分。"
                  f"原本漏掉的 {len(missed)} 筆有 {sum(x['fired'] for x in missed)} 筆符合，其中 {a[0]['gain']} 筆擠進前 20。"
                  "未觸發與缺資料都維持原分，不能將缺資料解讀成訊號不存在。")
    publish(n,title,f"""**固定 20 席，整體由 48 筆變為 {a[0]['after']} 筆，從沒標過的由 5 筆變為 {a[1]['after']} 筆。** 相較原榜，每晚平均換掉 {changes:.2f} 檔。調整後每天平均有 {turnover:.2f} 檔新進榜。

{tab}

## 做法

{rule}

{action}

## 限制

{details}

各月沿用第 74 輪原分數和候選池，資料只取到買進前一交易日晚。每組按買進日整日重抽 5,000 次，列命中率差的 95% 區間。同一股票可能跨日重複。差額為零的區間只代表樣本沒有淨變動，不證明效果為零。正式榜單不變。""")