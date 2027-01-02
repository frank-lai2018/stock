"""Isolate the effect of changing AI lists. Keep historical signals and sell paths identical."""
import subprocess
import research_lin_ai as ai
import research_lin_round53 as fixed
from research_lin_checkpoint import CACHE, export, publish, pd, np

VERSIONS = {"十月名單":"b0c2312","十二月名單":"5ba8ce8"}
N = 1000


def version(key):
    folder = CACHE/key
    folder.mkdir(exist_ok=True)
    for path in ["theme_defs.py","us_stock/us_tw_theme_snapshot.json"]:
        (folder/path.split("/")[-1]).write_bytes(subprocess.check_output(["git","show",key+":"+path]))
    full,seeds,_ = ai.load_l3_themes(folder/"us_tw_theme_snapshot.json",folder/"theme_defs.py")
    return tuple(set.union(*(m[k] for k in ai.AI_HARDWARE_9)) for m in (full,seeds))


def annual(key):
    z = pd.read_pickle(fixed.b43.CACHE/f"{key}.pkl")
    amount = z["data"]["amt"]
    rows = []
    for year in sorted(set(z["days"][z["t0"]:].year)):
        t = z["days"].searchsorted(pd.Timestamp(year,1,1))
        assert t>=120
        value = amount.iloc[t-120:t].fillna(0).mean().values
        ids = fixed.r47.best(value,z["then"][t-1] & (value>0),200)
        rows.extend(dict(year=year,stock=z["ids"][j],last=z["days"][t-1]) for j in ids)
    return pd.DataFrame(rows)


def results(key, versions):
    pool = annual(key)
    m = fixed.r44.load(key)
    raw = m.t.copy()
    old,seed = versions["十月名單"]
    assert raw.stock.isin(old).equals(raw.core)
    assert (raw.stock.isin(seed)==raw.seeded).all()
    allowed = pd.MultiIndex.from_arrays([raw.day.dt.year,raw.stock]).isin(pd.MultiIndex.from_frame(pool[["year","stock"]]))
    rows = []
    for label in [*versions,"十月同順位","十二月同順位","年初成交額","全部電子"]:
        if label in versions or "同順位" in label:
            ids,priority = versions[label.replace("同順位","名單")]
            keep = raw.stock.isin(ids)
            first = raw.stock.isin(priority).astype(int) if label in versions else 0
        else:
            keep = allowed if label=="年初成交額" else True
            first = 0
        m.t = raw.assign(core=keep,seeded=first)
        s,legs = fixed.r44.run(m,"now",m.sell,"E2")
        u = fixed.r44.ranks(s,N)
        d = fixed.b43.measure(m,s,legs,u)[0]
        rows.append(d.assign(model=label))
    m.t = raw
    return pd.concat(rows),pool,raw


def main():
    versions = {k:version(v) for k,v in VERSIONS.items()}
    a,b = [x[0] for x in versions.values()]
    export(87,"members",pd.DataFrame([dict(stock=s,october=s in a,december=s in b,
        old_priority=s in versions["十月名單"][1],new_priority=s in versions["十二月名單"][1]) for s in sorted(a|b)]))
    with fixed.world(fixed.SKIP):
        parts = [results(key,versions) for key in fixed.LABEL]
        reference = fixed.r44.read("accounts").query("rule=='E2' and setting=='main' and way=='now'").set_index("segment")
    data = pd.concat([x[0] for x in parts])
    export(87,"annual",pd.concat([x[1] for x in parts]))
    sample = pd.concat([x[2] for x in parts])
    late = sample[sample.day>="2026-10-04"]
    export(87,"dated",late[["day","stock","core","seeded"]])
    summary = data.groupby(["model","segment"])[["cagr","mdd","entries","exposure"]].median()
    for seg,row in reference.iterrows():
        assert abs(summary.loc[("十月名單",seg),"cagr"]-row.cagr)<1e-6
    export(87,"summary",summary.reset_index())
    wide = data.pivot(index=["segment","seed"],columns="model",values="cagr")
    export(87,"paired",wide.reset_index())
    table = []
    for label in ["十月名單","十二月名單","十月同順位","十二月同順位","年初成交額","全部電子"]:
        x = summary.loc[label]
        z = x.loc["2017-26"]
        cells = "|".join(f"{x.loc[k,'cagr']:.1f}%" for k in ["2012-16","2017-23","2024-26","2017-26"])
        table.append(f"|{label}|{cells}|{z.mdd:.1f}%|{z.exposure:.1f}%|")
    delta = wide.loc["2017-26","十二月名單"]-wide.loc["2017-26","十月名單"]
    publish(87,"正式策略換了一份 AI 名單，回測差多少？",f"""**九大硬體題材從 {len(a)} 檔變成 {len(b)} 檔，保留 {len(a&b)}、移除 {len(a-b)}、新增 {len(b-a)}。** 2017–26 年相同排序配對，換版後年化差中位數 {delta.median():+.2f} 個百分點。兩版都不能當作當年已知的名單。

|範圍與順位|2012–16|2017–23|2024–26|2017–26|最大回檔|平均曝險|
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(table)}

前四欄是扣成本後年化報酬，末兩欄採 2017–26。同期 0050 含息年化 {reference.loc['2017-26','etf']:.1f}%。固定參數，1,000 組同順位買進順序取中位數，不同於總整理變動參數的試驗。

## 版本與資料邊界

- 舊版取自 b0c2312 的 10 月 3 日題材快照，新版取自 5ba8ce8 的 12 月 26 日快照。用現行九題材載入邏輯，舊版逐筆比對第 53 輪修正後的候選與順位，四段年化重算一致。前瞻程式每次讀現有檔案，舊回測的 200 檔不能代表新版。
- 同順位取消核心優先，以隔離名單變化。年初成交額只用上年底電子股資格與此前 120 個交易日均額取前 200 名，另列全部電子股，兩者都不使用 AI 標籤。沿用 E2 突破、營收、資金限制、停損停利及大盤出場。
- 倉庫沒有 2012–25 逐年 AI 名單。第 53 輪快照中最後訊號為 {sample.day.max():%Y-%m-%d}。第一份完整快照出現後只有 {late.day.nunique()} 個訊號日、{int(late.core.sum())} 筆舊名單候選。不能用這小段推估多年績效，也不能把換版差額解釋為全部事後偏差。

本輪只記錄版本，未改動正式程式或封存。後續應連同訊號保留當時成分與優先順位。""")


if __name__=="__main__":
    main()