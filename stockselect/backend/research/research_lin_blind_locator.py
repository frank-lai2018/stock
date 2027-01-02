"""低負載定位直播片段。只保留時間，不儲存逐字稿內容或數字提示。"""
from collections import defaultdict
from pathlib import Path
import csv
import json
import re
import unicodedata

BASE = Path(__file__).resolve().parents[1]
LOCAL = BASE/'.local'
STATE = LOCAL/'lin_minute'
OUT = BASE/'research/lin_blind_locator'
KEYS = {
    '直接':('頸線',),
    '形態':('W底','N字底','雙底','圓弧底','U底','多重底','頭肩底','頭肩頂','雙頂'),
    '位置':('前高','前低','壓力線','支撐線','突破回測','回測支撐')
}
PLANS = {'直接':['直接'],'形態':['形態'],'位置':['位置'],'直接＋形態':['直接','形態'],'聯集':list(KEYS)}
TRANS = str.maketrans('颈线双圆头顶压撑测','頸線雙圓頭頂壓撐測')
VERSION = 1


def tags(text):
    clean = re.sub(r'[^A-Z0-9\u3400-\u9fff]', '', unicodedata.normalize('NFKC',text).upper().translate(TRANS))
    return [k for k,words in KEYS.items() if any(w in clean for w in words)]


def scan(path, check=lambda:None):
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    hits = set()
    n = 0
    rows = data['events'] if path.suffix=='.json3' else data
    if not isinstance(rows,list):
        raise ValueError('來源格式不符')
    for i,row in enumerate(rows):
        if i%50==0:
            check()
        if path.suffix=='.json3':
            text = ''.join(s.get('utf8','') for s in row.get('segs',[]))
            if not text.strip():
                continue
            t = int(row['tStartMs'])//1000
        else:
            t,text = row
            if not text.strip():
                continue
            t = int(float(t))
        if t<0:
            raise ValueError('負秒數')
        n += 1
        hits.update((t,k) for k in tags(text))
    return {'rows':n,'status':'可讀' if n else '無文字','hits':sorted(hits)}


def merge(points):
    result = []
    for t in sorted(set(points)):
        start,end = max(0,t-60),t+60
        if result and result[-1][1]>=start:
            result[-1][1] = end
        else:
            result.append([start,end])
    return result


def videos(records):
    result = defaultdict(lambda:{'hits':set(),'sources':[],'readable':False})
    for name,rec in records.items():
        video = Path(name).name.split('.')[0]
        item = result[video]
        item['sources'].append(name)
        item['hits'].update(tuple(x) for x in rec['hits'])
        item['readable'] |= rec['rows']>0
    return result


def ranges(hits, cats):
    return merge(t for t,k in hits if k in cats)


def review(records, queue, folder):
    """待核實影片即使沒有符合的片段也要列出。"""
    dest = folder/'review.csv'
    pending = {Path(name).name.split('.')[0] for name in queue}
    selected = {name:r for name,r in records.items() if Path(name).name.split('.')[0] in pending}
    items = videos(selected)
    tmp = dest.with_suffix('.tmp')
    with tmp.open('w',encoding='utf-8-sig',newline='') as f:
        writer = csv.writer(f,lineterminator='\n')
        writer.writerow(['影片','狀態','直接提及頸線的秒數','三組聯集區間（秒）'])
        for vid in sorted(pending):
            item = items.get(vid)
            if not re.fullmatch(r'[a-zA-Z0-9_-]{11}',vid):
                writer.writerow(['待查檔名','檢查 pending.json','',''])
                continue
            hits = item['hits'] if item else set()
            direct = '|'.join(str(t) for t,k in sorted(hits) if k=='直接')
            clips = '|'.join(f'{a}-{b}' for a,b in ranges(hits,KEYS))
            status = '待核實' if clips else '未定位，仍須查圖'
            if not item or not item['readable']:
                status = '待查來源'
            if any(name not in records and Path(name).name.split('.')[0]==vid for name in queue):
                status = '待索引或缺檔'
            writer.writerow([vid,status,direct,clips])
    tmp.replace(dest)


def update(files, check, folder=STATE, root=LOCAL, batch=80):
    """每次處理固定上限，遇系統忙碌儲存已完成的檔案，優先處理新檔。"""
    path = folder/'locator.json'
    state = json.loads(path.read_text(encoding='utf8')) if path.exists() else {}
    old = state.get('files',{}) if state.get('version')==VERSION else {}
    records = {key:rec for key,rec in old.items() if files.get(key)==rec['stamp']}
    todo = sorted(files.keys()-records.keys(), key=lambda k:(-files[k][1],k))
    pending = folder/'pending.json'
    output = folder/'review.csv'
    if not todo and len(records)==len(old) and path.exists():
        if pending.exists() and (not output.exists() or output.stat().st_mtime_ns<max(pending.stat().st_mtime_ns,path.stat().st_mtime_ns)):
            review(records,json.loads(pending.read_text(encoding='utf8')),folder)
        return
    done = 0
    try:
        for name in todo[:batch]:
            check()
            source = root/name
            if not re.fullmatch(r'(?:lin_said/[\w-]{11}\.json|lin_caps/[\w-]{11}(?:\.[\w-]+)*\.json3)',name):
                rec = {'status':'待查檔名','rows':0,'hits':[]}
            else:
                try:
                    rec = scan(source,check)
                    stat = source.stat()
                    if files[name]!=[stat.st_size,stat.st_mtime_ns]:
                        continue
                except InterruptedError:
                    raise
                except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
                    rec = {'status':'待查格式','rows':0,'hits':[]}
            records[name] = dict(stamp=files[name],**rec)
            done += 1
    finally:
        if done or len(old)!=len(records) or not path.exists():
            tmp = path.with_suffix('.tmp')
            tmp.write_text(json.dumps(dict(version=VERSION,files=records),ensure_ascii=False),encoding='utf8')
            tmp.replace(path)
    if pending.exists():
        review(records,json.loads(pending.read_text(encoding='utf8')),folder)
    print(f'片段定位新增 {done}，剩餘 {len(files)-len(records)}，待查 {sum(x["status"]!="可讀" for x in records.values())}')


if __name__=='__minute__':
    update(source_files,check_load)
