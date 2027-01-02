"""依照事前規則，核對舊直播片段定位。僅取圖號、影片、秒數、用途。"""
import csv
import json

from research_lin_blind_locator import BASE, STATE, OUT, PLANS, VERSION, videos, ranges


def save(name, rows):
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def evaluate(index, cases):
    summaries,detail = [],[]
    first = {}
    for c in sorted(cases,key=lambda r:(int(r['second']),int(r['case']))):
        first.setdefault(c['video'],c['case'])
    for method,cats in PLANS.items():
        windows = {vid:ranges(val['hits'],cats) for vid,val in index.items()}
        rows = []
        for c in cases:
            vid = c['video']
            src = index.get(vid,{'hits':set(),'readable':False})
            delta = min((abs(t-int(c['second'])) for t,k in src['hits'] if k in cats),default=None)
            hit = int(any(a<=int(c['second'])<=b for a,b in windows.get(vid,[])))
            assert hit==int(delta is not None and delta<=60)
            rows.append(dict(**c,plan=method,readable=int(src['readable']),first=int(first[vid]==c['case']),
                             nearest_sec=delta,found=hit))
        detail.extend(rows)
        groups = {'全部':rows,'各影片首張':[r for r in rows if r['first']]}
        for kind in ('底部壓力','突破回測支撐','頭部支撐'):
            groups[kind] = [r for r in rows if r['purpose']==kind]
        for group,part in groups.items():
            ids = {r['video'] for r in part}
            clips = [pair for v in ids for pair in windows.get(v,[])]
            count = sum(r['found'] for r in part)
            summaries.append(dict(plan=method,group=group,videos=len(ids),cases=len(part),
                                  readable=sum(r['readable'] for r in part),found=count,
                                  pct=round(100*count/len(part),2) if part else None,
                                  videos_found=len({r['video'] for r in part if r['found']}),
                                  clips=len(clips),seconds=sum(b-a for a,b in clips)))
    return summaries,detail


def run():
    state = json.loads((STATE/'locator.json').read_text(encoding='utf8'))
    archived = json.loads((OUT/'sources.json').read_text(encoding='utf8'))
    if state['version']!=VERSION or any(state['files'].get(k,{}).get('stamp')!=v for k,v in archived.items()):
        raise ValueError('索引尚未齊備或舊來源已變更')
    records = {k:state['files'][k] for k in archived}
    index = videos(records)
    with (BASE/'research/lin_round128/verified_cases.csv').open(encoding='utf-8-sig') as f:
        cases = [{k:r[k] for k in ('case','video','second','purpose')} for r in csv.DictReader(f)]
    assert len(cases)==63 and len({c['case'] for c in cases})==63
    summaries,detail = evaluate(index,cases)
    save('summary.csv',summaries)
    save('cases.csv',detail)
    catalog = []
    for name,cats in PLANS.items():
        clips = [ranges(x['hits'],cats) for x in index.values()]
        catalog.append(dict(plan=name,files=len(records),videos=len(index),
                            readable=sum(x['readable'] for x in index.values()),
                            with_clips=sum(bool(x) for x in clips),clips=sum(map(len,clips)),
                            seconds=sum(b-a for group in clips for a,b in group)))
    save('catalog.csv',catalog)
    print('已核對舊圖，資料狀態', {s:sum(x['status']==s for x in records.values()) for s in {r['status'] for r in records.values()}})


if __name__=='__main__':
    run()
