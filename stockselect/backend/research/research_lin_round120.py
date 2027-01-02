"""Select among rounds 112-118 on the first three quarters, test on the last two, and check leave-one-quarter-out."""
import research_lin_next as nxt
from research_lin_quota import summarize
from research_lin_round110 import CUTOFF, counts, choose, first_only

NAMES = {
    112: "雙組轉強合併",
    113: "標題末兩檔",
    114: "常見股回檔",
    115: "曾熱標老股轉強",
    116: "未標四維百分位",
    117: "未標原分與四維各半",
    118: "保底 8＋3＋3 競爭",
}


def leave_one_quarter_out(data, ref_rows):
    quarters = sorted({x["quarter"] for x in ref_rows})
    out = []
    for q in quarters:
        train_ref = [x for x in ref_rows if x["quarter"] != q]
        train_cand = {n: counts([x for x in rows if x["quarter"] != q], "hit") for n, rows in data.items()}
        pick = choose(train_cand, counts(train_ref, "fixed"))
        chosen_rows = data[pick] if pick else [dict(x, hit=x["fixed"]) for x in ref_rows]
        test = [x for x in chosen_rows if x["quarter"] == q]
        orig = sum(x["original"] for x in test)
        fix = sum(x["fixed"] for x in test)
        hits = sum(x["hit"] for x in test)
        out.append(dict(
            quarter=q,
            n=len(test),
            selected=f"第 {pick} 輪" if pick else "固定觀察榜",
            original=orig,
            fixed=fix,
            hits=hits,
            vs_fixed=hits - fix,
            vs_original=hits - orig,
        ))
    return out


def main():
    data = {}
    disclosed = {(x["day"], x["stock"]): x["known"] for x in nxt.read(nxt.OUT / "lin_round74/events.csv")
                 if x["kind"] == "slip"}
    for n in NAMES:
        rows = nxt.read(nxt.OUT / f"lin_round{n}/events.csv")
        data[n] = [dict(x, **{k: int(x[k]) for k in ("hit", "fixed", "original")}) for x in rows]
        assert len(rows) == 102
    ref_all = data[112]
    for n, rows in data.items():
        assert [(x["day"], x["stock"], x["fixed"], x["original"]) for x in rows] == [
            (x["day"], x["stock"], x["fixed"], x["original"]) for x in ref_all
        ]

    early = {n: [x for x in rows if x["day"] <= CUTOFF] for n, rows in data.items()}
    ref = early[112]
    assert len(ref) == 69 and max(disclosed[x["day"], x["stock"]] for x in ref) <= CUTOFF
    winner = choose({n: counts(rows, "hit") for n, rows in early.items()}, counts(ref, "fixed"))
    chosen = data[winner] if winner else [dict(x, hit=x["fixed"]) for x in ref_all]
    late = [r for r in chosen if r["day"] > CUTOFF]
    assert len(late) == 33
    label = f"第 {winner} 輪" if winner else "固定觀察榜"

    selection = []
    for name, rows, key in [("研究原排名", ref_all, "original"), ("固定 12＋4＋4", ref_all, "fixed")] + [
        (f"{n} {NAMES[n]}", data[n], "hit") for n in NAMES
    ]:
        a, b = ([x for x in rows if (x["day"] <= CUTOFF) == first] for first in (True, False))
        x, y = counts(a, key), counts(b, key)
        selection.append(dict(
            method=name,
            early=sum(x),
            late=sum(y),
            total=sum(x) + sum(y),
            recent=y[0],
            older=y[1],
            fresh=y[2],
            unique_hits=sum(v[key] for v in first_only(b)),
        ))
    nxt.save(120, "selection", selection)

    result, passed = [], True
    for period, g in [("後兩季", late), ("每檔一次", first_only(late))]:
        for key, name in [("fixed", "固定配額"), ("original", "研究原榜")]:
            stats = summarize(g, period, 120, key)
            delta = [i - j for i, j in zip(counts(g, "hit"), counts(g, key))]
            result.append(dict(
                period=period,
                ref=name,
                n=len(g),
                base=stats[key],
                selected=stats["hits"],
                added=stats["added"],
                lost=stats["lost"],
                lo=stats["lo"],
                hi=stats["hi"],
            ))
            if period == "後兩季":
                passed &= min(delta) >= 0 and sum(delta) > 0 and stats["lo"] > 0

    loqo = leave_one_quarter_out(data, ref_all)
    nxt.save(120, "summary", result)
    nxt.save(120, "quarters", loqo)
    nxt.save(120, "events", [dict(x, selected=label) for x in chosen])

    tab = nxt.table(
        ["方法", "前三季", "後兩季", "合計", "後期近期", "後期較早", "後期未標", "後期每檔一次"],
        [list(x.values()) for x in selection],
    )
    detail = nxt.table(
        ["範圍", "比較榜", "筆數", "比較榜命中", "選中方案", "多中", "掉出", "下限", "上限"],
        [list(x.values()) for x in result],
    )
    qtab = nxt.table(
        ["留出季度", "筆數", "其餘四季選出", "研究原榜", "固定配額", "選出方案", "較固定配額", "較原榜"],
        [[x["quarter"], x["n"], x["selected"], x["original"], x["fixed"], x["hits"],
          f"{x['vs_fixed']:+d}", f"{x['vs_original']:+d}"] for x in loqo],
    )
    conclusion = "可另做新樣本檢驗" if passed else "保留固定 12＋4＋4 觀察，不改排序"
    nxt.publish(120, "第 112 至 118 輪用前三季挑方法，後兩季與留一季檢查能過關嗎？", f"""**{conclusion}。** 依前三季 69 筆選出{label}，後兩季命中 {result[0]['selected']}／33 筆，與固定配額同為 {result[0]['base']} 筆（研究原榜 {result[1]['base']} 筆）。後兩季每檔只算第一次，也與固定配額同為 {result[2]['selected']}／{result[2]['n']} 檔。

{tab}

只從第 112 至 118 輪單晚 20 席方案中挑選（第 119 輪五晚聯集不參與單晚選拔）。規則在計算前鎖定：前三季總命中須高於固定 12＋4＋4 且近期、較早、未標三組都不減少，同分依序比未標、較早與輪次較小者。

## 後兩季固定比較

{detail}

上下限為涵蓋率差額（百分點），按買進日整組重抽 5,000 次。預定門檻要求後兩季同時贏過固定配額與研究原榜、三組皆不退步，且兩個差額區間下限都大於零；後兩季相對固定配額零增減，未達改榜門檻。

## 五季輪流留一季敏感度（不模擬真實交易）

{qtab}

輪流留出一季，用其餘四季套用同一挑選規則，再看留出那一季的命中數。多出的 3 筆集中在 2025Q4（+2）與 2026Q2（+1），其餘三季與固定配額完全相同。留出早期季度時會用到較晚季度的紀錄，而且第 112 輪合併的兩個條件本來就是看過這五季後才挑出，因此這項檢查只能觀察增益集中在哪幾季，不能當成無偏的前瞻表現。""")


if __name__ == "__main__":
    main()
