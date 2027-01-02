"""Common event panel for the follow-up studies. Rebuild with python research_lin_checkpoint.py."""
from pathlib import Path
from types import SimpleNamespace
import sys
import numpy as np
import pandas as pd
import research_lin_round74 as r

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".local" / "lin_followup"
CACHE.mkdir(exist_ok=True)
sys.path.insert(0, str(ROOT.parents[1]))
from theme_defs import THEMES


def build():
    m = r.world()
    weights = r.read("weights").query("way=='no_chips'")
    score = r.scores(m, weights)["no_chips"]
    np.savez(CACHE / "market.npz", score=score, ids=m.ids.to_numpy(str), days=m.days.values,
             videos=[s.video for s in m.shows], aired=np.array([s.day for s in m.shows], dtype="datetime64[ns]"),
             **{k:m.t[k] for k in ("r5","r20","bias","amount","volume","named20","ever","foreign5")},
             **{k:m.raw[k] for k in ("open","high","low","close","adj_close","adj_high")})
    panel()


def panel():
    with np.load(CACHE / "market.npz") as data:
        m = SimpleNamespace(**dict(data))
    m.days = pd.DatetimeIndex(m.days)
    m.ids = pd.Index(m.ids)
    e = r.read("tests", parse_dates=["day"]).query("way=='no_chips' and kind=='slip'").copy()
    e["t"] = m.days.get_indexer(e.day)-1
    e["j"] = m.ids.get_indexer(e.stock)
    assert len(e)==102 and e.t.min()>=0 and e.j.min()>=0
    assert all(r.position(m.score,x.t,x.j)==x.position for x in e.itertuples())
    m.e = e
    m.groups = {a["code"]:np.flatnonzero(m.ids.isin([s[0] for s in a["seeds"]])) for a in THEMES}
    return m


if __name__=="__main__":
    build()

def export(n, name, frame):
    folder = ROOT / "research" / f"lin_round{n}"
    folder.mkdir(exist_ok=True)
    frame.to_csv(folder / (name+".csv"), index=False, encoding="utf-8-sig", float_format="%.8f")


def publish(n, title, body):
    from markdown_it import MarkdownIt
    dest = ROOT / "research"
    folder = dest / f"lin_round{n}"
    links = " · ".join(f"[{p.stem}]({folder.name}/{p.name})" for p in sorted(folder.glob("*.csv")))
    md = (f"# 第 {n} 輪｜{title}\n\n2026-12-27　強哥研究　｜　歷史資料截至 2026-12-24\n\n"
          + body.strip() + f"\n\n## 核對資料\n\n{links}\n\n"
          + f"在 backend 使用第 74 輪本機快取，先執行 `python research_lin_checkpoint.py` 建立共用資料，再執行 `python research_lin_round{n}.py`。資料需求與重跑方式見 [說明](lin_followup.md)。\n")
    out = dest / f"lin_round{n}_20261227"
    out.with_suffix(".md").write_text(md,encoding="utf8")
    html = MarkdownIt("commonmark", {"html": False}).enable("table").render(md)
    style = """body{margin:4vh auto;padding:0 5%;max-width:860px;color:#223348;line-height:1.85;
    font:17px/1.85 system-ui,sans-serif}h1{font-size:1.7em;border-top:5px solid #007566;padding-top:1em}
    h2,a,strong{color:#006e60}table{border-collapse:collapse;width:100%;display:block;overflow:auto}
    td,th{padding:.45rem .9rem;white-space:nowrap;border-bottom:1px solid #cbd6df}th{background:#e4f3ef}
    code{overflow-wrap:anywhere;background:#eff3f4}p:first-of-type{color:#567}"""
    out.with_suffix(".html").write_text(f'<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title><style>{style}</style><body>{html}</body></html>',encoding="utf8")
    print(body[:650])


def compare(n, m, flag, title, method, notes, timing="前一晚"):
    """Binary signal, NA = unknown. Preserve size and all baseline misses. Resample dates in blocks."""
    rows = []
    for x in m.e.itertuples():
        t,j = x.t,x.j
        v, s = flag[t], m.score[t]
        assert np.isin(v[np.isfinite(v)],[0,1]).all()
        score = s + .5*(v==1)
        rank = r.position(score[None,:],0,j)
        valid = np.flatnonzero(np.isfinite(s)&np.isfinite(v)&(np.arange(len(s))!=j))
        controls = valid[np.argsort(abs(s[valid]-s[j]),kind="stable")[:20]]
        rows.append(dict(day=x.day.date(),stock=x.stock,name=x.name,prior=m.days[t].date(),new=not x.ever,
                         signal=v[j],matched=v[controls].mean() if len(controls)==20 else np.nan,
                         covered=len(valid)+int(np.isfinite(v[j]) and np.isfinite(s[j])),
                         old=x.position,rank=rank,hit=int(rank<=20),base=int(x.position<=20)))
    events = pd.DataFrame(rows)
    export(n,"events",events)
    summary = []
    for label,d in [("全部",events),("從沒標過",events[events.new]),("曾標過",events[~events.new])]:
        a = d.dropna(subset=["signal","matched"])
        by = d.assign(delta=d.hit-d.base).groupby("day").delta.agg(["sum","size"]).values
        sim = by[np.random.default_rng(n).integers(len(by),size=(5000,len(by)))].sum(axis=1)
        lo,hi = np.percentile(100*sim[:,0]/sim[:,1],[2.5,97.5])
        summary.append(dict(group=label,total=len(d),days=len(by),paired=len(a),fired=a.signal.sum(),
                            controls=a.matched.mean(),before=d.base.sum(),after=d.hit.sum(),
                            gain=(d.hit>d.base).sum(),lost=(d.hit<d.base).sum(),lo=lo,hi=hi))
    df = pd.DataFrame(summary)
    export(n,"summary",df)
    q = df.iloc[0]
    table = "|分組|可配對／全部|買進有訊號|對照比例|原榜命中|調整後|新增／掉出|\n|---|---:|---:|---:|---:|---:|---:|\n"
    for a in df.itertuples():
        rate = f"{a.controls:.1%}" if a.paired else "—"
        pct = f"{a.fired/a.paired:.1%}（{int(a.fired)}）" if a.paired else "—"
        table += f"|{a.group}|{a.paired}／{a.total}|{pct}|{rate}|{a.before}|{a.after}|{a.gain}／{a.lost}|\n"
    headline = (f"可配對僅 {q.paired} 筆，資料不足。" if q.paired<20 else
                f"全部淨增 {q.after-q.before:+d} 筆，從沒標過的淨增 {int(df.after.iloc[1]-df.before.iloc[1]):+d} 筆。")
    publish(n,title,f"""**{headline}** 固定每天 20 檔，{timing}的榜單從 {q.before}／{q.total} 變成 {q.after}／{q.total}。

{table}
## 如何比較

{method}

用第 74 輪逐月 no_chips 分數，符合加 0.5 分，未觸發或缺資料維持原分。每筆配對同日原分最接近、資料齊全的其他 20 檔。命中以全部公開買進為分母，含缺資料者。從沒標過是指之前收錄的直播標題未出現。

依 {q.days} 個買進日整日重抽 5,000 次，整體命中率變化的 95% 區間為 {q.lo:+.1f} 至 {q.hi:+.1f} 個百分點。這只反映現有樣本的變化，資料稀少或完全沒有換股時，區間不能用來排除效果。

## 判讀限制

{notes}

公開單可能偏重贏家，重複個股與多輪試驗會放大偶然差異。此處衡量能否猜中公開買進，不衡量投資報酬。維持原榜，待新資料複驗。""")

def snapshot(name, query):
    """Cache small read-only research extracts locally, never store credentials in results."""
    path = CACHE/(name+".csv")
    if not path.exists():
        import os, psycopg2
        with psycopg2.connect(os.environ["DATABASE_URL"], options="-c max_parallel_workers_per_gather=0") as conn:
            conn.set_session(readonly=True)
            with conn.cursor() as cur, path.with_suffix(".tmp").open("wb") as f:
                cur.copy_expert(f"COPY ({query}) TO STDOUT WITH CSV HEADER ENCODING 'UTF8'",f)
        path.with_suffix(".tmp").replace(path)
    return pd.read_csv(path,dtype={"stock_id":str,"code":str,"broker_id":str})


def wide(m, frame, k):
    return frame.pivot(index="trade_date",columns="stock_id",values=k).rename(index=pd.Timestamp).reindex(index=m.days,columns=m.ids)