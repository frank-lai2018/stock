"""第 135 輪。沒看過的直播：先封存名單與頸線預測，再對照畫面。
python research/research_lin_round135.py prices   （經 .local/with_db.py，只讀）
python research/research_lin_round135.py seal     （看畫面前）
python research/research_lin_round135.py score    （讀 cases.csv 後）"""
import sys as _sys; from pathlib import Path as _Path; [_sys.path.insert(0, _p) for _p in (str(_Path(__file__).resolve().parents[1]), str(_Path(__file__).resolve().parent)) if _p not in _sys.path]
import csv
import json
import sqlite3
import subprocess
import sys

import research_lin_round128 as r128
import research_lin_round132 as r132
import research_lin_round134 as r134

OUT = r128.OUT.parent/'lin_round135'
CACHE = r128.CACHE/'lin_round135'
LEDGER = _Path(subprocess.run(['git','rev-parse','--path-format=absolute','--git-common-dir'],cwd=OUT,capture_output=True,text=True,encoding='utf-8',check=True).stdout.strip()).parent/'stockselect/backend/.local/lin_predictions.sqlite3'    # 主 checkout 的帳本
METHODS = ('consensus','source','high','live_major')
ENDS = ('2026-12-30','2026-12-31')


def ledger():
    con = sqlite3.connect(f'file:{LEDGER.as_posix()}?mode=ro',uri=True)
    days = [r[0] for r in con.execute('SELECT day FROM sessions ORDER BY day')]
    snaps = {d:dict(genuine=g,recorded=t,ranks={k:[x['stock'] for x in v] for k,v in json.loads(r).items()})
             for d,t,g,r in con.execute('SELECT day,recorded,genuine,ranks FROM snapshots')}
    for d,p in con.execute('SELECT day,payload FROM snapshot_context'):
        p = json.loads(p)
        snaps[d] |= dict(titled=sorted(p['titled']),pools=p['pools'])
        snaps[d]['ranks']['quota'] = [x['stock'] for x in p.get('quota',[])]
    con.close()
    return days,snaps


def universe():
    _,snaps = ledger()
    found = {s for x in snaps.values() for s in [*x.get('titled',[]),*(c for g in x['ranks'].values() for c in g)]}
    for name in ('slips.csv','necklines.csv'):
        found |= {r['stock'] for r in r128.read(r128.OLD49/name)}
    return sorted(s for s in found if s.isdigit() and len(s)==4)


def prices():
    from app import db
    rows = db.query("""SELECT stock_id,trade_date,open::float8,high::float8,low::float8,close::float8,adj_close::float8
                       FROM price_daily WHERE stock_id=ANY(%(s)s) AND trade_date>='2021-06-01' ORDER BY 1,2""",{'s':universe()})
    CACHE.mkdir(parents=True,exist_ok=True)
    with (CACHE/'prices.csv').open('w',encoding='utf-8',newline='') as f:
        w = csv.writer(f)
        w.writerow(['stock','day','open','high','low','close','adj'])
        w.writerows([r[k] for k in ('stock_id','trade_date','open','high','low','close','adj_close')] for r in rows)
    print(len(rows),'rows',max(str(r['trade_date']) for r in rows))


def load():
    raw = {}
    with (CACHE/'prices.csv').open(encoding='utf-8',newline='') as f:
        for r in csv.DictReader(f):
            if all(r[k] and float(r[k])>0 for k in ('open','high','low','close','adj')):
                raw.setdefault(r['stock'],{})[r['day']] = tuple(float(r[k]) for k in ('open','high','low','close','adj'))
    return raw


def predict(raw, stock, chart, end, adjusted, screen=None, intraday=False):
    """不接收標價。screen 是圖頭四價。"""
    v = dict(stock=stock,chart=chart,verified_upto=end,verified_adjusted=str(int(adjusted)),
             time_status='同日盤中' if intraday else '',**dict(zip(('screen_open','screen_high','screen_low','screen_close'),screen or ['']*4)))
    raw = {stock:raw.get(stock,{})}
    got,_ = r134.predict(raw[stock],v)
    got['source'] = r132.draw(r132.charts(raw[stock],v),chart)['source']
    return {k:got[k] for k in ('n','consensus','source','high','live_major')}


def write(name, rows):
    OUT.mkdir(parents=True,exist_ok=True)
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        w = csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def seal():
    raw = load()
    write('sealed.csv',[dict(stock=s,chart=c,upto=e,adjusted=a,**predict(raw,s,c,e,a))
                        for s in sorted(raw) for c in ('day','week') for e in ENDS for a in (0,1)])
    days,snaps = ledger()
    write('lists.csv',[dict(day=d,recorded=x['recorded'],genuine=x['genuine'],list=k,rank=i,stock=s)
                       for d,x in sorted(snaps.items()) for k,g in x['ranks'].items() for i,s in enumerate(g,1)])


def score():
    """先算完全部預測，再讀標價。"""
    raw,cases = load(),r128.read(OUT/'cases.csv')
    got = []
    for v in cases:
        screen = [v[k] for k in ('screen_open','screen_high','screen_low','screen_close')]
        got.append((v,predict(raw,v['stock'],v['chart'],v['upto'],False,screen,v['intraday']=='1'),
                    predict(raw,v['stock'],v['chart'],v['upto'],False)))
    rows = []
    for v,pred,end in got:
        level = float(v['level'])
        row = {k:v[k] for k in ('case','stock','name','chart','upto','purpose','counted','level')}
        for m in METHODS:
            row |= {m:pred[m],m+'_err':r128.error(pred[m],level),m+'_hit':int(r128.hit(pred[m],level)),m+'_close':end[m]}
        rows.append(row)
    write('lines.csv',rows)


if __name__=='__main__':
    globals()[sys.argv[1]]()
