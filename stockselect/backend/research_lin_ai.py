"""Offline Lin AI & non-traditional universe study. Reuses research_lin_growth rules; no live signals."""
import argparse
import importlib.util
import json
from pathlib import Path

import pandas as pd

import research_lin_growth as g

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT_PATH = ROOT / "us_stock" / "us_tw_theme_snapshot.json"
THEME_DEFS_PATH = ROOT / "theme_defs.py"

# Official TWSE/TPEx electronic & digital industries (excludes traditional industries, financials, biotech)
TECH_INDUSTRIES = frozenset({
    "半導體業",
    "電子零組件業",
    "電腦及週邊設備業",
    "光電業",
    "通信網路業",
    "其他電子業",
    "資訊服務業",
    "數位雲端",
    "電子通路業",
})

FIN_BIO_INDUSTRIES = frozenset({"金融保險業", "生技醫療業"})

# Core AI compute/hardware infrastructure L3 themes
AI_HARDWARE_9 = (
    "ai_server",
    "server_parts",
    "asic_ip",
    "tsmc",
    "chip_test",
    "cooling",
    "cpo",
    "ai_power",
    "pcb",
)

# All 12 L3 themes explicitly named or scoped to AI (adds GPU workstation, Edge AI, AI software/cloud)
AI_DIRECT_12 = AI_HARDWARE_9 + (
    "gpu_workstation",
    "edge_ai",
    "ai_software",
)

# Broad 16 AI & advanced semiconductor supply chain themes (adds HBM/memory, PCB materials, FOPLP, semi materials)
AI_BROAD_16 = AI_DIRECT_12 + (
    "memory",
    "pcb_material",
    "foplp",
    "semi_material",
)

# Ex-ante 36 stocks publicly named in Taiwan brokerage/media AI server supply chain reports by July 2023
# (prior to the 2024-01-01 validation split; excludes themes popularized later in 2024-2026 such as BBU/glass-fiber)
AI_2023_EX_ANTE = frozenset({
    "2330", "3711", "2449",                                          # Foundry / CoWoS packaging & testing
    "3661", "3443", "3035",                                          # ASIC / IP
    "6669", "2382", "3231", "2376", "2377", "2356", "2317", "2357",  # AI Server ODM & brand
    "2308", "2301",                                                  # Server power
    "3017", "3324", "3653", "2421",                                  # Server cooling
    "2059", "8210", "3693", "5274", "3533",                          # Rail / chassis / BMC / socket
    "2368", "2383", "6274", "6213", "3037", "8046", "3189",          # High-layer PCB / CCL / ABF
    "6515", "6510", "6223",                                          # Probe card / test socket
    "2345",                                                          # High-speed data center switch
})


def _load_theme_defs(defs_path=THEME_DEFS_PATH):
    spec = importlib.util.spec_from_file_location("_lin_theme_defs", defs_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.THEMES


def load_l3_themes(snapshot_path=SNAPSHOT_PATH, defs_path=THEME_DEFS_PATH):
    """Return (full_members, seed_members, theme_names) matching active L3 stock_theme rows."""
    snap = json.loads(Path(snapshot_path).read_text(encoding="utf-8"))
    defs = _load_theme_defs(defs_path)
    full_members, seed_members, names = {}, {}, {}

    for code, info in snap.get("themes", {}).items():
        names[code] = info["name"]
        full_members[code] = {str(m["id"]) for m in info.get("tw", [])}
        seed_members[code] = {
            str(m["id"]) for m in info.get("tw", []) if m.get("role") in ("核心", "受惠")
        }

    for item in defs:
        code = item["code"]
        names.setdefault(code, item["name"])
        core_beneficiary = {str(sid) for sid, role in item["seeds"] if role in ("核心", "受惠")}
        all_seeds = {str(sid) for sid, _ in item["seeds"]}
        if code not in full_members:
            full_members[code] = all_seeds
            seed_members[code] = core_beneficiary
        else:
            seed_members[code] |= core_beneficiary

    return full_members, seed_members, names


def build_universes(industry_series, full_members, seed_members):
    """Construct benchmark, traditional-excluded, AI-scoped, and mutually exclusive buckets."""
    all_stocks = set(industry_series.index.astype(str))
    tech_stocks = set(industry_series[industry_series.isin(TECH_INDUSTRIES)].index.astype(str))
    fin_bio_stocks = set(industry_series[industry_series.isin(FIN_BIO_INDUSTRIES)].index.astype(str))
    trad_stocks = all_stocks - tech_stocks - fin_bio_stocks

    def union_codes(mapping, codes):
        return set().union(*(mapping.get(c, set()) for c in codes))

    ai12_all = union_codes(full_members, AI_DIRECT_12) & all_stocks
    ai12_tech = ai12_all & tech_stocks
    ai12_seed_tech = (union_codes(seed_members, AI_DIRECT_12) & tech_stocks)

    ai_hw9_tech = (union_codes(full_members, AI_HARDWARE_9) & tech_stocks)
    ai_hw9_seed_tech = (union_codes(seed_members, AI_HARDWARE_9) & tech_stocks)

    ai16_all = union_codes(full_members, AI_BROAD_16) & all_stocks
    ai16_tech = ai16_all & tech_stocks
    ai16_seed_tech = (union_codes(seed_members, AI_BROAD_16) & tech_stocks)

    ex_ante_2023 = set(AI_2023_EX_ANTE) & tech_stocks

    return {
        "all": all_stocks,
        "ex_trad_inc_fin_bio": tech_stocks | fin_bio_stocks,
        "tech_only": tech_stocks,
        "ai16_tech": ai16_tech,
        "ai12_all": ai12_all,
        "ai12_tech": ai12_tech,
        "ai_hw9_tech": ai_hw9_tech,
        "ai12_seed_tech": ai12_seed_tech,
        "ai_hw9_seed_tech": ai_hw9_seed_tech,
        "ai16_seed_tech": ai16_seed_tech,
        "ai_2023_ex_ante": ex_ante_2023,
        # Mutually exclusive decomposition of all_stocks (with ai12_tech):
        "bucket_non_ai12_tech": tech_stocks - ai12_tech,
        "bucket_non_ai16_tech": tech_stocks - ai16_tech,
        "bucket_traditional": trad_stocks,
        "bucket_fin_bio": fin_bio_stocks,
    }


def evaluate_pool(table, pool, cfg, mode="sales", include_yearly=False):
    """Filter pre-simulated trade table by stock pool BEFORE independent de-duplication.

    Note: sector_ret and rank_pct remain computed on the full market so official sector
    rankings are not distorted by shrinking peer counts inside narrow theme universes.
    """
    sub = table if pool is None else table[table.stock.isin(pool)]
    selected = g.independent(g.screen(sub, cfg, mode))
    summary = g.stats(selected)
    summary["pool_size"] = None if pool is None else len(pool)
    completed = selected.dropna(subset=["net"])
    summary["quarter_ci"] = g.quarter_interval(selected)
    summary["daily_equal_mean"] = (
        round(float(completed.groupby("day").net.mean().mean()), 3) if len(completed) else None
    )
    if include_yearly:
        summary["yearly"] = g.annual(selected)
    return summary, selected


def evaluate_period(bars, industry, growth, universes, start_year, start_day=None, end_day=None):
    dates = bars.index
    arrays = g.market_arrays(bars)
    events = g.signals(bars, industry, growth, start_year=start_year)
    if start_day is not None:
        events = events[events.day >= start_day]
    if end_day is not None:
        events = events[events.day < end_day]
        end_idx = dates.searchsorted(end_day)
    else:
        end_idx = len(dates)

    period_out = {}
    for rule_key, cfg in (("locked_12_15", g.LOCKED), ("symmetric_20_20", g.SYMMETRIC)):
        tt = g.trade_table(events, arrays, dates, g.EXITS[cfg[3]], end_idx)
        modes_out = {}
        for mode in ("weekly", "sales", "both"):
            pools_out = {}
            for uname, pool in universes.items():
                pools_out[uname], _ = evaluate_pool(
                    tt, None if uname == "all" else pool, cfg, mode=mode, include_yearly=True
                )
            modes_out[mode] = pools_out
        # Also record weekly retest + sales/both for key pools
        retest_cfg = ("retest", *cfg[1:])
        retest_out = {}
        for uname in ("all", "tech_only", "ai12_tech", "ai_hw9_tech", "ai12_seed_tech"):
            pool = None if uname == "all" else universes[uname]
            retest_out[uname], _ = evaluate_pool(tt, pool, retest_cfg, mode="both", include_yearly=False)
        modes_out["retest_both"] = retest_out
        period_out[rule_key] = modes_out
    return period_out, events, arrays, dates


def liquidity_control(bars, events_val, arrays, dates, universes, threshold=100_000_000):
    amt20 = bars.amt.rolling(20).mean()
    hi_events = events_val[[amt20.iat[r.i, r.j] >= threshold for r in events_val.itertuples()]]
    tt_hi = g.trade_table(hi_events, arrays, dates, g.EXITS[g.SYMMETRIC[3]], len(dates))
    out = {}
    for label, pool in (
        ("tech_only_100m", universes["tech_only"]),
        ("non_ai16_tech_100m", universes["bucket_non_ai16_tech"]),
        ("ai_hw9_tech_100m", universes["ai_hw9_tech"]),
    ):
        out[label], _ = evaluate_pool(tt_hi, pool, g.SYMMETRIC, mode="sales", include_yearly=True)
    return out


def per_theme_breakdown(events_val, arrays, dates, full_members, seed_members, names, tech_stocks):
    tt20 = g.trade_table(events_val, arrays, dates, g.EXITS[g.SYMMETRIC[3]], len(dates))
    rows = []
    for code in AI_BROAD_16 + ("power_grid", "robot", "passive", "power_semi", "leo_sat", "ev_tesla", "defense", "steel", "machine_tools"):
        if code not in full_members:
            continue
        members_all = full_members[code]
        members_tech = members_all & tech_stocks
        stat_all, _ = evaluate_pool(tt20, members_all, g.SYMMETRIC, mode="sales", include_yearly=False)
        stat_tech, _ = evaluate_pool(tt20, members_tech, g.SYMMETRIC, mode="sales", include_yearly=False)
        stat_seed, _ = evaluate_pool(tt20, seed_members[code] & tech_stocks, g.SYMMETRIC, mode="sales", include_yearly=False)
        rows.append({
            "code": code,
            "name": names.get(code, code),
            "members_all": len(members_all),
            "members_tech": len(members_tech),
            "seeds_tech": len(seed_members[code] & tech_stocks),
            "sales_20_20_all": stat_all,
            "sales_20_20_tech": stat_tech,
            "sales_20_20_seed_tech": stat_seed,
        })
    return rows


def run_study(data_dir=g.DATA, out_dir=Path("research")):
    full_members, seed_members, theme_names = load_l3_themes()
    bars, industry, growth = g.load(data_dir)
    universes = build_universes(industry, full_members, seed_members)

    val_report, events_all, arrays, dates = evaluate_period(
        bars, industry, growth, universes, start_year=2017, start_day=g.SPLIT
    )
    train_report, _, _, _ = evaluate_period(
        bars, industry, growth, universes, start_year=2017, end_day=g.SPLIT
    )

    early_dir = Path(data_dir) / "early"
    early_report = None
    if all((early_dir / f"{k}.csv").is_file() for k in g.QUERIES):
        ebars, eind, egrowth = g.load(early_dir)
        e_univ = build_universes(eind, full_members, seed_members)
        early_report, _, _, _ = evaluate_period(ebars, eind, egrowth, e_univ, start_year=2012)

    events_val = events_all[events_all.day >= g.SPLIT]
    liq_ctrl = liquidity_control(bars, events_val, arrays, dates, universes)
    themes_table = per_theme_breakdown(
        events_val, arrays, dates, full_members, seed_members, theme_names, universes["tech_only"]
    )

    # Export recent 20/20 trade ledger for AI_12_tech (breakout + sales) with matched AI theme codes
    tt20_val = g.trade_table(events_val, arrays, dates, g.EXITS[g.SYMMETRIC[3]], len(dates))
    _, ai12_trades = evaluate_pool(tt20_val, universes["ai12_tech"], g.SYMMETRIC, mode="sales", include_yearly=True)
    stock_to_ai_themes = {}
    for code in AI_DIRECT_12:
        for sid in full_members.get(code, ()):
            stock_to_ai_themes.setdefault(sid, []).append(code)
    export_df = ai12_trades.drop(columns=["i", "j", "exit_i"]).copy()
    export_df["ai_themes"] = [",".join(sorted(stock_to_ai_themes.get(s, ()))) for s in export_df.stock]
    export_df["in_ai_hw9"] = export_df.stock.isin(universes["ai_hw9_tech"])
    export_df["is_seed"] = export_df.stock.isin(universes["ai12_seed_tech"])

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    export_df.to_csv(
        out_dir / "lin_ai_20_recent.csv",
        index=False,
        encoding="utf-8-sig",
        float_format="%.6f",
        date_format="%Y-%m-%d",
    )

    payload = {
        "as_of": str(dates[-1].date()),
        "split": str(g.SPLIT.date()),
        "universe_counts": {k: len(v) for k, v in universes.items()},
        "recent_2024_2026": val_report,
        "train_2017_2023": train_report,
        "early_2012_2016": early_report,
        "liquidity_control_100m": liq_ctrl,
        "per_theme_2024_2026": themes_table,
    }
    (out_dir / "lin_ai_v1.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=g.DATA)
    parser.add_argument("--out", type=Path, default=Path("research"))
    args = parser.parse_args()
    res = run_study(args.data, args.out)
    s_all = res["recent_2024_2026"]["symmetric_20_20"]["sales"]["all"]
    s_tech = res["recent_2024_2026"]["symmetric_20_20"]["sales"]["tech_only"]
    s_ai12 = res["recent_2024_2026"]["symmetric_20_20"]["sales"]["ai12_tech"]
    s_hw9 = res["recent_2024_2026"]["symmetric_20_20"]["sales"]["ai_hw9_tech"]
    print(json.dumps({
        "all_sales_20_20": s_all,
        "tech_only_sales_20_20": s_tech,
        "ai12_tech_sales_20_20": s_ai12,
        "ai_hw9_tech_sales_20_20": s_hw9,
    }, ensure_ascii=False))
