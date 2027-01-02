"""固定舊圖預測，用首次出現及股票等權口徑檢查重複個股影響。"""
import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1] / 'research'
OUT = ROOT/'lin_blind_baseline'
METHODS = ('consensus','mixed','high')


def load(n, name='lines', screen=False):
    with (ROOT/f'lin_round{n}'/f'{name}.csv').open(encoding='utf-8-sig',newline='') as f:
        rows = [r for r in csv.DictReader(f) if not screen or r['regime']=='screen']
    result = {int(x['case']):x for x in rows}
    if len(rows)!=63 or set(result)!=set(range(1,64)):
        raise ValueError(f'第 {n} 輪圖號或筆數不符')
    return result


def write(name, rows):
    with (OUT/f'{name}.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w = csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def order(r):
    return r['shown'],r['video'],int(r['second']),int(r['case'])


def rebuild():
    verified = load(128,'verified_cases')
    baselines = load(129,screen=True)
    votes = load(132)
    frozen = load(133)
    for i,v in verified.items():
        before,after,last = baselines[i],votes[i],frozen[i]
        for x in (before,after,last):
            assert all(v[k]==x[k] for k in ('stock','chart','purpose')),i
            assert x['upto']==v['verified_upto'] and float(x['level'])==float(v['verified_level']),i
        assert v['shown']==last['shown'] and before['mixed']==after['source']
        assert after['consensus']==last['price']
        row = {key:v[key] for key in ('case','stock','shown','video','second','purpose','chart')}
        row['level'] = v['verified_level']
        for m in METHODS:
            record = after if m=='consensus' else before
            p = record[m]
            err = round(abs(float(p)/float(row['level'])-1)*100,9) if p else None
            hit = int(err is not None and err<=1)
            assert err==(float(record[m+'_err']) if p else None) and hit==int(record[m+'_hit']), (i,m)
            if m=='consensus':
                assert hit==int(last['hit'])
            row.update({m:p,m+'_err':err,m+'_hit':hit})
        yield row


def split(rows):
    stocks = defaultdict(list)
    first,rest = [],[]
    for r in sorted(rows,key=order):
        group = stocks[r['stock']]
        (rest if group else first).append(r)
        group.append(r)
    assert [r['case'] for r in first]==[min(g,key=order)['case'] for g in stocks.values()]
    assert len(first)+len(rest)==len(rows)
    return first,rest


def summary(group, sample, rows):
    for method in METHODS:
        by_stock = defaultdict(list)
        for r in rows:
            by_stock[r['stock']].append(r[method+'_hit'])
        errors = [r[method+'_err'] for r in rows if r[method+'_err'] is not None]
        hits = sum(r[method+'_hit'] for r in rows)
        yield dict(group=group,sample=sample,method=method,n=len(rows),stocks=len(by_stock),
                   drawn=len(errors),hits=hits,pct=round(100*hits/len(rows),3) if rows else None,
                   equal_pct=round(100*mean(mean(g) for g in by_stock.values()),3) if rows else None,
                   median_error=round(median(errors),3) if errors else None)


def run():
    rows = sorted(rebuild(),key=order)
    report = []
    first_all,_ = split(rows)
    for group,part in [('全部',rows),('底部壓力',[r for r in rows if r['purpose']=='底部壓力'])]:
        first,rest = split(part)
        for r in part:
            r['first' if group=='全部' else 'first_bottom'] = int(r in first)
        for label,sample in [('逐圖',part),('首次',first),('重複',rest),('首次前30',first[:30])]:
            report.extend(summary(group,label,sample))
    report.extend(summary('底部壓力','全體先去重',[r for r in first_all if r['purpose']=='底部壓力']))
    videos = defaultdict(set)
    for r in rows:
        videos[r['stock'],r['shown']].add(r['video'])
    for r in rows:
        r.setdefault('first_bottom',None)
        r['same_date_multiple_videos'] = int(len(videos[r['stock'],r['shown']])>1)
    write('cases',rows)
    write('summary',report)
    print('已核對 63 張、189 筆預測。跨影片同股同日張數',sum(r['same_date_multiple_videos'] for r in rows))


if __name__=='__main__':
    run()
