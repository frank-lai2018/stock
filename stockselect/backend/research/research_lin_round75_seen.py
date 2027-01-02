"""Round 75, the reading step: which stocks were on the screen of every stream.
Input: the text that research_lin_round49_slips.py read from the slides of all 296 streams (one json per stream, in a folder outside the repository).
Output: research/lin_round75/seen.csv, one line per stream and stock. The study itself reads only that file.
A stock counts when its name stands on a line of its own (a label of a chart, a row of a list) or together with its code; a name inside a sentence does not.
Run:  python -X utf8 research_lin_round75_seen.py <folder>"""
from collections import defaultdict
from pathlib import Path
import csv
import json
import re
import sys

import pandas as pd

HERE = Path(__file__).resolve().parents[1]
OUT = HERE / "research" / "lin_round75"
# what the reader makes of the characters in names of stocks: simplified forms and look-alikes
SAME = str.maketrans("华联电亚国欣兴创发晶气东鸿宝亿锋钢贸丰达维齐龙泰业荣营汉应钜绿环颖飞仪讯声远连运顺强铜农广庆与来为万产纬矽强创术临丽协扬宏华卫赢诠", "華聯電亞國欣興創發晶氣東鴻寶億鋒鋼貿豐達維齊龍泰業榮營漢應鉅綠環穎飛儀訊聲遠連運順強銅農廣慶與來為萬產緯矽強創術臨麗協揚宏華衛贏詮")
PLAIN = re.compile(r"[\s\-－—_*＊·．.,，、:：;；!！?？|()（）\[\]【】《》<>〈〉「」『』\"'“”#＃/\\+＋%％]+")


def tidy(text):
    return PLAIN.sub("", text.translate(SAME)).upper()


def book(info):
    """Tidy name -> code; the KY of foreign companies is left out."""
    return {re.sub(r"KY$", "", tidy(re.sub(r"[-*].*$", "", n))): s for s, n in info if isinstance(n, str)}


def on_line(text, names, codes):
    """Codes of the stocks a line of a slide is about."""
    t = tidy(text)
    alone = re.sub(r"\d+", "", t)
    alone = re.sub(r"KY$|^KY", "", alone)
    if len(alone) >= 2 and alone in names:
        return {names[alone]}
    found = set()
    for code in re.findall(r"(?<!\d)\d{4}(?!\d)", t):
        name = codes.get(code)
        if name and len(name) >= 2 and name in t:
            found.add(code)
    return found


def seen(folder, info, streams):
    names = book(info)
    codes = {s: n for n, s in names.items()}
    rows = []
    for v, day in streams:
        slides, first = defaultdict(set), {}
        for k in json.loads((folder / "text" / f"{v}.json").read_text(encoding="utf8")):
            for line in k["lines"]:
                for s in on_line(line["text"], names, codes):
                    slides[s].add(k["file"])
                    first[s] = min(first.get(s, 1e9), k["start"])
        rows += [dict(video=v, day=day, stock=s, slides=len(x), first=round(first[s]), slide=min(x)) for s, x in sorted(slides.items())]
    return pd.DataFrame(rows)


if __name__ == "__main__":
    info = pd.read_csv(HERE / ".local" / "lin_round74" / "stocks.csv", dtype=str)
    with open(HERE / "research" / "lin_round49" / "streams.csv", encoding="utf-8-sig", newline="") as f:
        streams = [(r["video"], r["day"]) for r in csv.DictReader(f)]
    OUT.mkdir(parents=True, exist_ok=True)
    x = seen(Path(sys.argv[1]), list(zip(info.stock_id.str.strip(), info.name)), streams)
    x.to_csv(OUT / "seen.csv", index=False, encoding="utf-8-sig")
    print(len(x), "lines,", x.groupby("video").size().describe().round(1).to_dict())
