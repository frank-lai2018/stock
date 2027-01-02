"""從原始離線分段重取時間，獨立核對候選範圍、涵蓋率與檢視時間。"""
import csv
import json
import re
import unicodedata
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'research/lin_blind_locator'
CACHE = ROOT/'.local'
LABELS = ['直接','形態','位置']
PATTERNS = [re.compile(x) for x in (
    '[頸颈][線线]',
    'W底|N字底|[雙双]底|[圓圆]弧底|U底|多重底|[頭头]肩底|[頭头]肩[頂顶]|[雙双][頂顶]',
    '前高|前低|[壓压]力[線线]|支[撐撑][線线]|突破回[測测]|回[測测]支[撐撑]')]
PLANS = {'直接':{0},'形態':{1},'位置':{2},'直接＋形態':{0,1},'聯集':{0,1,2}}


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def audit_source(path):
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if path.name.endswith('.json3'):
        pairs = [(e.get('tStartMs',0)//1000, ''.join(p.get('utf8','') for p in e.get('segs',[]))) for e in data['events']]
    else:
        pairs = data
    result = set()
    count = 0
    for start,text in pairs:
        if not text.strip():
            continue
        count += 1
        clean = re.sub('[^A-Z0-9一-鿿㐀-䶿]', '',unicodedata.normalize('NFKC',text).upper())
        for idx,regex in enumerate(PATTERNS):
            if regex.search(clean):
                result.add((int(start),idx))
    return count,result


def intervals(points):
    # 每個新中心只貢獻超出上一段右端的秒數。
    points = sorted(set(points))
    clips = total = 0
    prev = None
    for p in points:
        if prev is None or p-prev>120:
            clips += 1
            total += 60+min(p,60)
        else:
            total += p-prev
        prev = p
    return clips,total


def compare(row, **expected):
    for k,v in expected.items():
        if row[k]!=str(v):
            raise ValueError((k,row[k],v))


def run():
    sources = json.loads((OUT/'sources.json').read_text(encoding='utf8'))
    local = json.loads((CACHE/'lin_minute/locator.json').read_text(encoding='utf8'))['files']
    index = defaultdict(set)
    readable = set()
    for name,stamp in sources.items():
        path = CACHE/name
        assert [path.stat().st_size,path.stat().st_mtime_ns]==stamp
        vid = path.name[:11]
        n,hits = audit_source(path)
        assert local[name]['rows']==n and sorted((s,LABELS[k]) for s,k in hits)==[tuple(r) for r in local[name]['hits']],name
        index[vid] |= hits
        if n:
            readable.add(vid)
    cases = read(ROOT/'research/lin_round128/verified_cases.csv')
    found = read(OUT/'cases.csv')
    summary = read(OUT/'summary.csv')
    catalog = read(OUT/'catalog.csv')
    assert len(cases)==63 and len(found)==315 and len(summary)==25 and len(catalog)==5
    first = {r['video']:r['case'] for r in sorted(cases,key=lambda x:(int(x['second']),int(x['case'])),reverse=True)}
    for plan,kinds in PLANS.items():
        times = {v:{s for s,k in matches if k in kinds} for v,matches in index.items()}
        spans = {v:intervals(points) for v,points in times.items()}
        overall, = [r for r in catalog if r['plan']==plan]
        compare(overall,files=len(sources),videos=len(index),readable=len(readable),
                with_clips=sum(bool(t) for t in times.values()),
                clips=sum(v[0] for v in spans.values()),seconds=sum(v[1] for v in spans.values()))
        groups = defaultdict(list)
        for c in cases:
            vid = c['video']
            sec = int(c['second'])
            got, = [r for r in found if r['plan']==plan and r['case']==c['case']]
            nearest = min((abs(sec-p) for p in times.get(vid,())),default='')
            matched = nearest!='' and nearest<=60
            head = first[vid]==c['case']
            compare(got,video=vid,second=sec,purpose=c['purpose'],first=int(head),
                    readable=int(vid in readable),nearest_sec=nearest,found=int(matched))
            for g in ['全部',c['purpose']]+(['各影片首張'] if head else []):
                groups[g].append((vid,matched))
        for key,part in groups.items():
            row, = [r for r in summary if r['plan']==plan and r['group']==key]
            ids = {v for v,_ in part}
            matched = [v for v,ok in part if ok]
            compare(row,videos=len(ids),cases=len(part),readable=sum(v in readable for v,_ in part),
                    found=len(matched),pct=round(100*len(matched)/len(part),2),videos_found=len(set(matched)),
                    clips=sum(spans.get(v,(0,0))[0] for v in ids),seconds=sum(spans.get(v,(0,0))[1] for v in ids))
    with (OUT/'audit.csv').open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f,lineterminator='\n').writerows([['項目','筆數','差異'],['來源',len(sources),0],
            ['逐圖定位',len(found),0],['分組摘要',len(summary),0],['全庫摘要',len(catalog),0]])
    print('獨立核對通過')


if __name__=='__main__':
    run()
