"""Round 49, the reading step: find the messages to members (扣訊單) on the slides of 強哥's streams.
What it lists was checked by eye, slide by slide, and written into research/lin_round49/slips.csv and necklines.csv;
the study itself (research_lin_round49.py) reads only those two files and never needs this one.

Needs ffmpeg and an environment of its own: pip install rapidocr==3.10.0 opencv-python-headless onnxruntime
(or onnxruntime-directml for the graphics card: the same text, five times as fast). One folder holds everything:
  yt-dlp -f 397/135/396/134 -o "video/%(id)s.%(ext)s" <address>     480p, picture only
  python -X utf8 research_lin_round49_slips.py read     <folder> <video file>
  python -X utf8 research_lin_round49_slips.py messages <folder> 2026-03-01 2026-03-31
  python -X utf8 research_lin_round49_slips.py traces   <folder> 2026-03-01 2026-03-31     small messages the reader spoiled
  python -X utf8 research_lin_round49_slips.py labels   <folder> 2026-03-01 2026-03-31
  python -X utf8 research_lin_round49_slips.py sheet    <folder> look.jpg <slide> <slide> ..."""
from pathlib import Path
import argparse
import csv
import difflib
import json
import re
import subprocess
import threading

RESEARCH = Path(__file__).resolve().parents[1]/"research"
TITLES, STREAMS = RESEARCH/"lin_round38"/"titles.csv", RESEARCH/"lin_round49"/"streams.csv"      # streams.csv: video, day; also those after round 38
W, H, PART = 854, 480, (slice(6,366),slice(212,852))                        # the part of the picture that shows the slides
SAME, AGAIN, LIGHT = 7.0, 4.0, .035                                         # same slide in a row, seen before, too dark for a message
HEAD = re.compile(r"林[柏伯拍怕相粕桕][锦錦綿绵绢棉焙馆館鹅鋪铺鎬镐锅][^\w]{0,3}[\(（]?([特尊親亲視祝股全法胶载栽])")
SAY = re.compile(r"新[會会舍舎]員|市[價价].{0,2}[買买]|低接|[獲获]利出|[調调][節结節结][了部]|加碼單|基本持股|大跌[買买]|拉回[買买]|昨[天日].{0,3}[買买]|[買买]進")
TRACE = re.compile(r"^.{0,2}林.{1,2}[\(（\[]|林[柏伯拍怕相粕桕].{1,2}[\)）\]]|\d{4}.{1,8}市[^場场値佔占]|[^上超]市[價价供值便调使偵慎].{0,3}[買买黄貿页育建翼速進]|\d{4}.{0,6}(加[碼码]|持[股段])")
ACT = re.compile(r"[買买]|低接|加[碼码]|[獲获]利|出清|出一半|[調调][節结]|[佈布]局|建立|停[損损]|[賣卖]出|[掛挂]")
MARK = re.compile(r"^\(?\d{1,2}\s?/\s?\d{1,2}\)?(日|[（(]|$|[^\d.]{1,8}$)|昨天|昨日|今天|[週周][一二三四五]|[上下]午\s?\d")
OTHER = re.compile(r"股市管|證券投資|課程|服務人員|投資人")
LINE = re.compile(r"[頸颈頚頭须項顶][線线綫]\s*[:：]?\s*(\d{1,5}(?:\.\d+)?)")


# ---------- one stream ----------

def frames(video):
    """Key frames only, and their times once all have been read."""
    p = subprocess.Popen(["ffmpeg","-nostdin","-v","info","-skip_frame","nokey","-i",str(video),"-vf",f"scale={W}:{H},showinfo",
                          "-fps_mode","passthrough","-pix_fmt","bgr24","-f","rawvideo","-"],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    times = []
    t = threading.Thread(target=lambda: times.extend(float(x.split(b"pts_time:")[1].split()[0]) for x in p.stderr if b"pts_time:" in x))
    t.start()
    import numpy as np
    pictures = []
    while len(raw:=p.stdout.read(W*H*3))==W*H*3:
        pictures.append(np.frombuffer(raw,np.uint8).reshape(H,W,3)[PART].copy())
    t.join()
    p.wait()
    return pictures,times


def small(img, size=(96,54)):
    import cv2
    return cv2.resize(cv2.cvtColor(img,cv2.COLOR_BGR2GRAY),size,interpolation=cv2.INTER_AREA).astype("int16")


def read(folder, video):
    """Every different slide of a stream without the moving pointer, and the text on it."""
    import cv2
    import numpy as np
    import onnxruntime
    from rapidocr import RapidOCR
    ocr = RapidOCR(params={"Global.log_level":"error","EngineConfig.onnxruntime.intra_op_num_threads":2,
                           "EngineConfig.onnxruntime.use_dml":"DmlExecutionProvider" in onnxruntime.get_available_providers()})
    (folder/"slides").mkdir(exist_ok=True)
    (folder/"text").mkdir(exist_ok=True)
    pictures,times = frames(video)
    runs,last = [],None
    for n,img in enumerate(pictures):
        s = small(img)
        if last is not None and np.abs(s-last).mean()<SAME:
            runs[-1][1].append(img)
        else:
            runs.append((n,[img]))
        last = s
    out,seen = [],[]
    for first,same in runs:
        img = np.median(np.stack(same[:9]),axis=0).astype(np.uint8) if len(same)>2 else same[-1]       # the pointer moves, the slide does not
        s = small(img)
        if (s>200).mean()<LIGHT or any(np.abs(s-g).mean()<AGAIN for g in seen):
            continue
        seen.append(s)
        name = f"{video.stem}_{int(times[first]):04d}"
        cv2.imwrite(str(folder/"slides"/(name+".jpg")),img,[cv2.IMWRITE_JPEG_QUALITY,92])
        r = ocr(cv2.resize(img,None,fx=1.8,fy=1.8,interpolation=cv2.INTER_CUBIC))
        lines = [dict(text=t,box=[int(v/1.8) for v in (*b.min(axis=0),*b.max(axis=0))]) for t,b in zip(r.txts or (),r.boxes if r.boxes is not None else ())]
        out.append(dict(slide=name,lines=lines))
    (folder/"text"/(video.stem+".json")).write_text(json.dumps(out,ensure_ascii=False),encoding="utf8")
    return out


# ---------- all streams read so far ----------

def table(path):
    with open(path,encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def days():
    out = {}
    for r in table(TITLES):
        y,m,d = re.search(r"(20\d\d)/(\d{1,2})/(\d{1,2})",r["title"]).groups()
        out[r["video"]] = f"{y}-{int(m):02d}-{int(d):02d}"
    if STREAMS.exists():
        out |= {r["video"]:r["day"] for r in table(STREAMS)}
    return out


def slides(folder, first, last):
    day = days()
    for f in (folder/"text").glob("*.json"):
        if first<=day.get(f.stem,"9999")<=last:
            for s in json.loads(f.read_text(encoding="utf8")):
                yield day.get(f.stem,"9999"),s.get("slide") or s["file"][:-4],s["lines"]


def bubbles(lines):
    """(class of member, words) of every message on a slide: the heading and the lines right below it."""
    head = [k for k,l in enumerate(lines) if HEAD.search(l["text"])]
    out,used = [],set(head)
    for h in head:
        x,_,_,bottom = lines[h]["box"]
        words = lines[h]["text"].split("]")[-1]
        for top,k in sorted((l["box"][1],k) for k,l in enumerate(lines) if k not in head and abs(l["box"][0]-x)<22 and bottom-6<=l["box"][1]<=bottom+150):
            if top-bottom>22:
                break
            words += lines[k]["text"]
            used.add(k)
            bottom = lines[k]["box"][3]
        out.append((HEAD.search(lines[h]["text"])[1],words))
    rest = [l["text"] for k,l in enumerate(lines) if k not in used and SAY.search(l["text"]) and not OTHER.search(l["text"])]
    return out+([("?"," / ".join(rest))] if rest else [])


def messages(folder, first, last):
    """Each different message once: the first stream that showed it, how many slides did, and the dates written around it.
    Everything under his heading is listed, because the reader sometimes loses the very words that say to buy."""
    seen = []
    rows = sorted((d,n,g,w,[l["text"] for l in lines if MARK.search(l["text"]) and len(l["text"])<16]) for d,n,lines in slides(folder,first,last) for g,w in bubbles(lines))
    for d,n,g,w,marks in rows:
        k,code = re.sub(r"\W","",w),re.findall(r"\d{4}",w)[:1]
        old = next((e for e in seen if code==e["code"] and (e["group"]==g or "?" in (g,e["group"])) and difflib.SequenceMatcher(None,e["key"],k).ratio()>.8),None)
        if old:
            old["times"] += 1
        else:
            seen.append(dict(key=k,code=code,group=g,day=d,slide=n,words=w,marks=marks,times=1))
    return [e for e in seen if e["group"]!="?" or ACT.search(e["words"])]


def traces(folder, first, last):
    """Slides that messages() passes over although something of one is left: a spoiled heading, or spoiled words to buy.
    A small message laid over a chart often reads like this; several purchases were found only here."""
    out = []
    for d,n,lines in sorted(slides(folder,first,last),key=lambda x: x[:2]):
        words = [l["text"] for l in lines]
        left = [t for t in words if TRACE.search(t)]
        if left and not any(HEAD.search(t) or SAY.search(t) for t in words):
            out.append((d,n," / ".join(left)))
    return out


def labels(folder, first, last):
    """The first slide of every neckline level."""
    seen = {}
    for d,n,lines in sorted(slides(folder,first,last),key=lambda x: x[:2]):
        for l in lines:
            for level in LINE.findall(l["text"]):
                seen.setdefault(float(level),(d,n,l["text"]))
    return seen


def sheet(folder, out, names):
    import cv2
    import numpy as np
    page = np.full((-(-len(names)//2)*380,1292,3),255,np.uint8)
    for k,n in enumerate(names):
        y,x = k//2*380,k%2*646
        page[y+20:y+380,x:x+640] = cv2.imread(str(folder/"slides"/(n+".jpg")))
        cv2.putText(page,n,(x+4,y+15),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,0,180),1,cv2.LINE_AA)
    cv2.imwrite(str(out),page)


if __name__=="__main__":
    ap = argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what",choices=["read","messages","traces","labels","sheet"])
    ap.add_argument("folder",type=Path)
    ap.add_argument("rest",nargs="+")
    a = ap.parse_args()
    if a.what=="read":
        print(len(read(a.folder,Path(a.rest[0]))),"slides")
    elif a.what=="messages":
        for e in messages(a.folder,*a.rest):
            print(e["day"],e["slide"],e["group"],f"x{e['times']}",e["words"][:130],"|"," ".join(e["marks"][:6]))
    elif a.what=="traces":
        for d,n,w in traces(a.folder,*a.rest):
            print(d,n,w[:160])
    elif a.what=="labels":
        for level,(d,n,w) in sorted(labels(a.folder,*a.rest).items(),key=lambda x: x[1]):
            print(d,n,level,w)
    else:
        sheet(a.folder,a.rest[0],a.rest[1:])
