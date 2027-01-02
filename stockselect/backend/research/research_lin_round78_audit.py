"""Independent check of round 78: every sound becomes one letter, names are looked for with one search pattern, runs of streams and gates are counted again in plain loops, and the chance is worked out exactly.
Nothing is imported from the study; only the checking program of round 74, for the purchases, the price tables and the streams.
Run:  python -X utf8 -W ignore research_lin_round78_audit.py <folder with pypinyin>"""
from collections import defaultdict
from pathlib import Path
import bisect
import json
import math
import re
import statistics
import sys

import pandas as pd

import research_lin_round74_audit as a74

HERE = Path(__file__).resolve().parents[1]
OUT, SAID = HERE / "research" / "lin_round78", HERE / ".local" / "lin_said"


def letter(sound, book={}):
    """One letter for every sound; sounds that are easily mixed up share one."""
    for a, b in (("zh", "z"), ("ch", "c"), ("sh", "s")):
        if sound.startswith(a):
            sound = b + sound[2:]
    if sound[0] == "n" and len(sound) > 1 and sound[1] in "aeiouv":
        sound = "l" + sound[1:]
    if sound[0] == "f":
        sound = "h" + sound[1:]
    if sound.endswith("ng"):
        sound = sound[:-1]
    return book.setdefault(sound, chr(0x4E00 + len(book)))


def spelled(text):
    """Letters of a text; whatever is not Chinese breaks it."""
    from pypinyin import lazy_pinyin
    return " ".join("".join(letter(s) for s in lazy_pinyin(run)) for run in re.findall("[一-鿿]+", text))


def listened():
    """(stream, stock) -> how often it can be heard."""
    info, names = pd.read_csv(HERE / ".local" / "lin_round74" / "stocks.csv", dtype=str), defaultdict(set)
    for r in info[info.name.notna() & info.industry.notna()].itertuples():
        n = r.name.strip()
        while (cut := re.sub(r"(-KY|KY|投控|控股|科技|\*)$", "", n)) != n:
            n = cut
        if len(n) > 1 and re.fullmatch("[一-鿿]+", n):
            names[spelled(n)].add(r.stock_id.strip())
    find, n = re.compile("|".join(sorted(names, key=len, reverse=True))), defaultdict(int)
    for f in SAID.glob("*.json"):
        for _, text in json.loads(f.read_text(encoding="utf8")):
            for w in find.findall(spelled(text)):
                for code in names[w]:
                    n[f.stem, code] += 1
    return n, set().union(*names.values())


def by_luck(chances, least):
    """The chance that at least so many happen, one after the other added up exactly."""
    p = [1.0]
    for c in chances:
        p = [a * (1 - c) + b * c for a, b in zip([*p, 0], [0, *p])]
    return sum(p[least:])


def check():
    rows = []
    def same(what, program, own, close=1e-6):
        ok = program == own if isinstance(program, str) else abs(float(program) - float(own)) <= close or (math.isnan(float(program)) and math.isnan(float(own)))
        rows.append(dict(what=what, program=program, audit=own, same=bool(ok)))
    w, (n, known) = a74.raw(), listened()
    x = a74.table(OUT / "heard.csv")
    theirs = {(r.video, r.stock): r.times for r in x.itertuples()}
    same("聽到的場次加檔數", len(theirs), len(n))
    same("次數不同的", 0, sum(n.get(k, 0) != theirs.get(k, 0) for k in {*n, *theirs}))
    streams = sorted(a74.table(HERE / "research" / "lin_round49" / "streams.csv", parse_dates=["day"]).itertuples(), key=lambda r: (r.day, r.video))
    told, on = [r.day for r in streams], defaultdict(set)
    for i, r in enumerate(streams):
        on[i] = {c for v, c in n if v == r.video}
    # the tool: heard when in the title, and when not
    said = [set(c) & set(w["ids"]) for _, c in w["shows"]]
    often = {c for c in known & set(w["ids"]) if sum(c in s for s in said) >= 5}
    yes, no = [c in on[i] for i, s in enumerate(said) for c in s & often], [c in on[i] for i, s in enumerate(said) for c in often - s]
    t = a74.table(OUT / "tool.csv").set_index("what")
    for k, v in (("標題有標", yes), ("同一批股票，標題沒標", no)):
        same(f"{k}，幾次", int(t.cases[k]), len(v))
        same(f"{k}，聽得到", t.heard[k], 100 * statistics.fmean(v))
    # the purchases
    p, groups = a74.table(OUT / "purchases.csv", parse_dates=["day"]).set_index(["day", "stock"]), []
    for r in a74.bought():
        titles = [set(c) for d, c in w["shows"] if d <= w["days"][r["t"]]]
        if any(r["stock"] in c for c in titles[-20:]):
            continue
        i, ever = bisect.bisect_left(told, r["day"]), any(r["stock"] in c for c in titles)
        runs = [any(r["stock"] in on[k] for k in range(a, a + 5)) for a in range(max(0, i - 60), i - 9)]
        usual = 100 * statistics.fmean(runs) if len(runs) >= 10 else math.nan
        before, after = any(r["stock"] in on[k] for k in range(max(0, i - 5), i)), any(r["stock"] in on[k] for k in range(i, min(i + 5, len(told))))
        q, name = p.loc[(r["day"], r["stock"])], f"{r['day'].date()} {r['stock']}"
        same(f"平常 {name}", q.usual, usual)
        same(f"買進前、買進後 {name}", f"{q.before} {q.after} {q.hearable} {q.group}", f"{before} {after} {r['stock'] in known} {'更早標過' if ever else '從沒標過'}")
        if r["stock"] in known and not math.isnan(usual):
            groups.append((ever, usual, before, after))
    same("沒標過的買進", len(p), len(rows) // 2 - 3)
    v, new = a74.table(OUT / "verdict.csv").set_index("gate"), [g for g in groups if not g[0]]
    mean = lambda x, k: statistics.fmean(100 * float(g[k]) if k > 1 else g[k] for g in x)
    luck = by_luck([g[1] / 100 for g in groups], sum(g[2] for g in groups))
    more = mean(new, 2) - mean(new, 1)
    same("買進後聽得到", v.value["工具有用"], mean(groups, 3))
    same("平常", v.other["工具有用"], mean(groups, 1))
    same("買進前聽得到", v.value["買進前真的有先講"], mean(groups, 2))
    same("碰巧的機會", v.other["買進前真的有先講"], 100 * luck, 1.5)
    same("從沒標過，多幾點", v.value["多到能用"], more)
    for k, ok in (("工具有用", mean(groups, 3) >= 50 and mean(groups, 3) - mean(groups, 1) >= 20), ("買進前真的有先講", mean(groups, 2) > mean(groups, 1) and luck < .05), ("多到能用", more >= 20)):
        same(f"過不過：{k}", str(v.passed[k]), str(ok))
    same("防呆：換成別天很少過關", 1, int(a74.table(OUT / "fakes.csv").passed.mean() <= .1))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    sys.path.insert(0, sys.argv[1])
    a = check()
    a.to_csv(OUT / "audit.csv", index=False, encoding="utf-8-sig")
    print(a[~a.same].to_string())
    print(int(a.same.sum()), "of", len(a), "the same")
