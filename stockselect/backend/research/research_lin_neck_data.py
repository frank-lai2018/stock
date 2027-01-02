"""Build an offline cache (bars, sales, and institutional/margin chips) from local snapshots."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research_lin_ai import TECH_INDUSTRIES
import research_lin_growth as g

ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT.parent.parent
if str(STARTER) not in sys.path:      # 專案根目錄的 stock_paths、update_chips
    sys.path.insert(0, str(STARTER))
import stock_paths

OUT = ROOT / "research" / "lin_neck"
CACHE = g.DATA / "neck"
CSV_ROOT = Path(stock_paths.DATA_DIR)
FUND_DIR = Path(stock_paths.FUNDAMENTALS_DIR)
CHIPS_DIR = Path(stock_paths.CHIPS_DIR)
INDEX_DIR = Path(stock_paths.INDEX_DIR)
STOCK_XLSX = STARTER / "台股股票代碼NEW.xlsx"


def prepare_bars(sources=None, cache=CACHE, sector_dir=None):
    """sources: [(label, 資料夾)]；預設為研究快照的 old／new，前瞻追蹤另傳獨立資料夾與快取。"""
    sources = sources or [("old", g.DATA / "early"), ("new", g.DATA)]
    cache.mkdir(exist_ok=True, parents=True)
    OUT.mkdir(exist_ok=True, parents=True)
    industry = g.read_csv(sector_dir or g.DATA, "sector").set_index("stock_id").industry
    tech = industry[industry.isin(TECH_INDUSTRIES)]
    for label, folder in sources:
        bar = g.read_csv(folder, "bars", ["trade_date"])
        bar = bar.loc[bar.stock_id.isin(tech.index)]
        bar.columns = ["day", "stock", "o", "h", "l", "c", "amt", "vol"]
        b = bar.pivot(index="day", columns="stock").sort_index()
        del bar
        a, r = g.growth_table(g.read_csv(folder, "sales", ["revenue_month", "available_date"]))
        m = [g.sales_month(d) for d in b.index]
        ids = b.c.columns
        stats = [x.reindex(index=m, columns=ids).values for x in [a, r]]
        print(label, b.index.min(), b.index.max(), len(ids), flush=True)
        b.to_pickle(cache / (label + ".pkl"))
        np.savez(cache / (label + ".npz"), y=stats[0], y3=stats[1], sector=tech.loc[ids].to_numpy(str))


def stock_names():
    if not STOCK_XLSX.exists():
        return {}
    df = pd.read_excel(STOCK_XLSX, dtype=str).fillna("")
    return dict(zip(df["股票代碼"].str.strip(), df["中文名稱"].str.strip()))


def prepare_chips(fdir=FUND_DIR, cdir=CHIPS_DIR, cache=CACHE, labels=("old", "new"), since=None):
    """從資料根目錄的 Fundamentals 與 Chips 建立 2012-2026 外資、投信、融資對齊矩陣。

    since（YYYY-MM-DD）只讀該日以後的每日籌碼資料夾，供前瞻追蹤的短期快取使用。
    """
    cache.mkdir(exist_ok=True, parents=True)
    import update_chips as uc

    frames = {label: pd.read_pickle(cache / (label + ".pkl")) for label in labels}
    ids = sorted(set().union(*(set(f.c.columns) for f in frames.values())))
    inst_rows, marg_rows = [], []
    for sid in ids:
        p_i = fdir / sid / f"{sid}_institutional.csv"
        if p_i.exists():
            df = pd.read_csv(p_i, usecols=["date", "Foreign_Investor_net", "Investment_Trust_net"])
            df["stock"] = sid
            inst_rows.append(df)
        p_m = fdir / sid / f"{sid}_margin.csv"
        if p_m.exists():
            df = pd.read_csv(p_m, usecols=["date", "MarginPurchaseTodayBalance"])
            df["stock"] = sid
            marg_rows.append(df)

    c_inst, c_marg = [], []
    id_set = set(ids)
    if cdir.exists():
        for d_folder in sorted(cdir.iterdir()):
            if not d_folder.is_dir():
                continue
            d = d_folder.name
            if since and d < since:
                continue
            p1 = d_folder / "TWSE_T86.csv"
            if p1.exists():
                for r in uc.parse_inst_twse(p1.read_bytes(), d):
                    if r[0] in id_set:
                        c_inst.append((d, r[0], r[2], r[4]))
            p2 = d_folder / "TPEX_inst.json"
            if p2.exists():
                raw = json.loads(p2.read_bytes().decode("utf-8", "ignore"))
                for r in uc.parse_inst_tpex(uc.tpex_data(raw), d):
                    if r[0] in id_set:
                        c_inst.append((d, r[0], r[2], r[4]))
            p3 = d_folder / "TWSE_MI_MARGN.csv"
            if p3.exists():
                for r in uc.parse_margin_twse(p3.read_bytes(), d):
                    if r[0] in id_set:
                        c_marg.append((d, r[0], r[2]))
            p4 = d_folder / "TPEX_margin.json"
            if p4.exists():
                raw = json.loads(p4.read_bytes().decode("utf-8", "ignore"))
                for r in uc.parse_margin_tpex(uc.tpex_data(raw), d):
                    if r[0] in id_set:
                        c_marg.append((d, r[0], r[2]))

    df_inst = pd.concat(
        [*inst_rows, pd.DataFrame(c_inst, columns=["date", "stock", "Foreign_Investor_net", "Investment_Trust_net"])],
        ignore_index=True,
    ).drop_duplicates(["date", "stock"], keep="last")
    df_marg = pd.concat(
        [*marg_rows, pd.DataFrame(c_marg, columns=["date", "stock", "MarginPurchaseTodayBalance"])],
        ignore_index=True,
    ).drop_duplicates(["date", "stock"], keep="last")
    df_inst["date"] = pd.to_datetime(df_inst["date"])
    df_marg["date"] = pd.to_datetime(df_marg["date"])

    piv_f = df_inst.pivot(index="date", columns="stock", values="Foreign_Investor_net")
    piv_t = df_inst.pivot(index="date", columns="stock", values="Investment_Trust_net")
    piv_m = df_marg.pivot(index="date", columns="stock", values="MarginPurchaseTodayBalance")
    names = stock_names()

    for label, b in frames.items():
        dates, cols = b.c.index, b.c.columns
        f_net = piv_f.reindex(index=dates, columns=cols).to_numpy(float)
        t_net = piv_t.reindex(index=dates, columns=cols).to_numpy(float)
        m_bal = piv_m.reindex(index=dates, columns=cols).to_numpy(float)
        nm = np.array([names.get(s, s) for s in cols], dtype=str)
        np.savez_compressed(cache / (label + "_chips.npz"),
                            f_net=f_net, t_net=t_net, m_bal=m_bal, name=nm)
        print(label, "chips saved:", f_net.shape,
              "f_valid:", int(np.isfinite(f_net).sum()),
              "m_valid:", int(np.isfinite(m_bal).sum()), flush=True)


def prepare():
    prepare_bars()
    prepare_chips()


def load(label, cache=CACHE):
    b = pd.read_pickle(cache / (label + ".pkl"))
    with np.load(cache / (label + ".npz")) as f:
        out = dict(f)
    cp = cache / (label + "_chips.npz")
    if cp.exists():
        with np.load(cp) as f:
            out.update(dict(f))
    return b, out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--chips", action="store_true", help="只重建法人與融資快取")
    args = ap.parse_args()
    if args.chips:
        prepare_chips()
    else:
        prepare()
