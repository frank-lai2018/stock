"""Round 78, the reading step: which stocks can be heard in every stream.
The recogniser writes what it hears with whatever characters sound alike, so names and text are both turned into sounds without tones, and sounds that are easily mixed up count as the same:
zh/z, ch/c, sh/s; an ending in ng or n; l/n, f/h at the start. A name has to fit as a whole.
Input: the text of research_lin_round77_hear.py, on this computer only. Output: research/lin_round78/heard.csv, one line per stream and stock.
Run:  python -X utf8 research_lin_round78_names.py <folder with pypinyin>"""
from collections import defaultdict
from pathlib import Path
import json
import re
import sys

import pandas as pd

HERE = Path(__file__).resolve().parents[1]
OUT, SAID = HERE / "research" / "lin_round78", HERE / ".local" / "lin_said"
TAIL = re.compile(r"(-?KY|投控|控股|科技|\*)+$")
HAN = re.compile(r"[一-鿿]+")


def plain(sound):
    """One way of writing for sounds that are easily mixed up."""
    s = re.sub(r"^(z|c|s)h", r"\1", sound)
    s = re.sub(r"^n(?=[aeiouv])", "l", s)
    s = re.sub(r"^f", "h", s)
    return re.sub(r"ng$", "n", s)


def sounds(text):
    """The sounds of a run of Chinese characters."""
    from pypinyin import lazy_pinyin
    return [plain(s) for s in lazy_pinyin(text)]


def book(info):
    """Sounds of a name -> the stocks that sound like that; only names of two characters or more, all Chinese."""
    out = defaultdict(set)
    for code, name in info:
        n = TAIL.sub("", name.strip())
        if len(n) >= 2 and HAN.fullmatch(n):
            out[tuple(sounds(n))].add(code)
    return out


def hits(text, names, longest):
    """Codes heard in a piece of text and how often. Where names overlap, the longer one counts."""
    n = defaultdict(int)
    for run in HAN.findall(text):
        s, i = sounds(run), 0
        while i < len(s):
            size = next((k for k in range(min(longest, len(s) - i), 1, -1) if tuple(s[i:i + k]) in names), 0)
            for code in names.get(tuple(s[i:i + size]), ()):
                n[code] += 1
            i += size or 1
    return n


def heard(streams, names):
    rows, longest = [], max(map(len, names))
    for video, day in streams:
        f = SAID / f"{video}.json"
        if not f.exists():
            continue
        total, first = defaultdict(int), {}
        for t, text in json.loads(f.read_text(encoding="utf8")):
            for code, k in hits(text, names, longest).items():
                total[code] += k
                first.setdefault(code, t)
        rows += [dict(video=video, day=day, stock=c, times=k, first=first[c]) for c, k in sorted(total.items())]
    return pd.DataFrame(rows)


if __name__ == "__main__":
    sys.path.insert(0, sys.argv[1])
    info = pd.read_csv(HERE / ".local" / "lin_round74" / "stocks.csv", dtype=str)
    info["stock_id"] = info.stock_id.str.strip()
    known = info[info.name.notna() & info.industry.notna()]
    s = pd.read_csv(HERE / "research" / "lin_round49" / "streams.csv", encoding="utf-8-sig").sort_values(["day", "video"])
    names = book(zip(known.stock_id, known.name))
    x = heard(list(zip(s.video, s.day)), names)
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([dict(stock=c, sounds=" ".join(k), alike=len(v)) for k, v in names.items() for c in sorted(v)]).sort_values("stock").to_csv(OUT / "names.csv", index=False, encoding="utf-8-sig")
    x.to_csv(OUT / "heard.csv", index=False, encoding="utf-8-sig")
    print(x.video.nunique(), "streams,", len(x), "lines")
