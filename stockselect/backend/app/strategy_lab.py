"""研究工作台：本機追加式稽核資料；讀取不執行同步、回測或改寫交易帳。"""
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from urllib.request import Request, urlopen

LOCAL = Path(__file__).resolve().parents[1] / '.local' / 'strategy_lab'
TAIPEI = timezone(timedelta(hours=8))
SOURCES = {
    'twse_disposal': 'https://openapi.twse.com.tw/v1/announcement/punish',
    'tpex_disposal': 'https://www.tpex.org.tw/openapi/v1/tpex_disposal_information',
    'twse_revenue': 'https://openapi.twse.com.tw/v1/opendata/t187ap05_L',
    'tpex_revenue': 'https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O',
    'twse_financial': 'https://openapi.twse.com.tw/v1/opendata/t187ap06_L_ci',
    'tpex_financial': 'https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap06_O_ci',
}


def encode(value):
    return json.dumps(value, ensure_ascii=False, default=str, sort_keys=True, allow_nan=False)


@contextmanager
def connect(write=False, directory=None):
    folder = Path(directory or LOCAL)
    path = folder / 'audit.sqlite3'
    if not write and not path.exists():
        yield None
        return
    if write:
        folder.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path if write else path.resolve().as_uri()+'?mode=ro', uri=not write, timeout=20)
    conn.row_factory = sqlite3.Row
    try:
        if write:
            conn.executescript('CREATE TABLE IF NOT EXISTS evidence (id INTEGER PRIMARY KEY, source TEXT, stock_id TEXT, '
                'observed_at TEXT, published_at TEXT, digest TEXT, payload TEXT, UNIQUE(source,stock_id,digest));'
                'CREATE TABLE IF NOT EXISTS trade_journal (id INTEGER PRIMARY KEY, trade_id INTEGER, created_at TEXT, payload TEXT);'
                'CREATE TABLE IF NOT EXISTS paper (id INTEGER PRIMARY KEY, created_at TEXT, digest TEXT UNIQUE, payload TEXT);')
        yield conn
        if write:
            conn.commit()
    finally:
        conn.close()


def archive(source, sid, payload, published_at=None, directory=None):
    raw = encode(payload)
    with connect(True, directory) as conn:
        return conn.execute('INSERT OR IGNORE INTO evidence(source,stock_id,observed_at,published_at,digest,payload) VALUES(?,?,?,?,?,?)',
            (source, sid, datetime.now(TAIPEI).isoformat(), published_at, hashlib.sha256(raw.encode()).hexdigest(), raw)).rowcount


def sync_sources():
    results = []
    for name, url in SOURCES.items():
        try:
            with urlopen(Request(url, headers={'User-Agent': 'stockselect-research/1.0'}), timeout=20) as response:
                rows = json.load(response)
            if not isinstance(rows, list) or not rows:
                raise ValueError('empty feed')
            added = 0
            # 一次交易寫入整個來源，重跑相同版本不重複。
            with connect(True) as conn:
                for row in rows:
                    sid = next((str(row[k]).strip() for k in row if k.lower()=='code' or any(s in k.lower() for s in ('公司代號','證券代號','證券代碼','securitiescompanycode','securitiescode','stockcode'))), '')
                    if not re.fullmatch(r'[A-Za-z0-9]{4,8}', sid):
                        continue
                    raw = encode(row)
                    added += conn.execute('INSERT OR IGNORE INTO evidence(source,stock_id,observed_at,published_at,digest,payload) VALUES(?,?,?,?,?,?)',
                        (url,sid,datetime.now(TAIPEI).isoformat(),None,hashlib.sha256(raw.encode()).hexdigest(),raw)).rowcount
            results.append({'source':name,'status':'ready','received':len(rows),'added':added})
        except Exception as exc:
            results.append({'source':name,'status':'failed','error':type(exc).__name__})
    return {'sources':results,'note':'observed_at 是本系統首次觀測時間；出表日不冒充實際公告時間。未取得的來源維持未知。'}


def evidence(sid=None, disposal=False):
    clauses=[]
    params=[]
    if sid:
        clauses.append('stock_id=?'); params.append(sid)
    if disposal:
        clauses.append("(source LIKE '%punish' OR source LIKE '%disposal_information')")
    with connect() as conn:
        rows = conn.execute('SELECT * FROM evidence '+('WHERE '+' AND '.join(clauses)+' ' if clauses else '')+'ORDER BY id DESC LIMIT 200', params).fetchall() if conn else []
    return [{**dict(r),'payload':json.loads(r['payload'])} for r in rows]


def save_journal(trade_id, payload):
    from . import db
    trade = db.query('SELECT id,stock_id,action,trade_date,shares,price FROM trade_log WHERE id=%(id)s', {'id':trade_id})
    if not trade:
        raise ValueError('交易編號不存在')
    raw = {**payload,'trade':dict(trade[0])}
    with connect(True) as conn:
        conn.execute('INSERT INTO trade_journal(trade_id,created_at,payload) VALUES(?,?,?)',
                     (trade_id,datetime.now(TAIPEI).isoformat(),encode(raw)))
    return {'status':'saved','message':'已追加策略履歷；保留先前版本，不改寫原交易帳。'}


def journals(limit=200):
    with connect() as conn:
        rows=conn.execute('SELECT * FROM trade_journal ORDER BY id DESC'+(' LIMIT 200' if limit else '')).fetchall() if conn else []
    return [{**dict(r),'payload':json.loads(r['payload'])} for r in rows]


def attribution(records):
    if not records:
        return []
    from . import db, ledger
    metadata={}
    for r in records:
        metadata.setdefault(r['trade_id'],r['payload'])
    grouped={}
    for t in db.query('SELECT id,stock_id,action,trade_date,shares,price,fee,tax FROM trade_log ORDER BY trade_date,id'):
        grouped.setdefault(t['stock_id'],[]).append(t)
    totals={}
    for txns in grouped.values():
        for closed in ledger.build(txns)['closed']:
            m=metadata.get(closed['buy_trade_id'],{})
            key=(m.get('strategy','未標記'),m.get('version','未知'))
            bucket=totals.setdefault(key,{'strategy':key[0],'version':key[1],'matched_lots':0,'net_pnl':0,'wins':0})
            bucket['matched_lots']+=1
            bucket['net_pnl']+=closed['pnl']
            bucket['wins']+=closed['pnl']>0
    return list(totals.values())


def restrictions(items, observed):
    """只使用掃描日以前實際觀測的官方版本；缺資料顯示未知，不當作未處置。"""
    cutoff=str(observed)
    records=evidence(disposal=True)
    for item in items:
        found=[]
        for r in records:
            if r['stock_id']!=item['stock_id'] or 'dispo' not in r['source'] and 'punish' not in r['source'] or r['observed_at'][:10]>cutoff:
                continue
            period=r['payload'].get('DispositionPeriod','')
            dates=re.findall(r'(\d{3,4})[/-]?(\d{2})[/-]?(\d{2})',period)
            if len(dates)>=2:
                converted=[f'{int(y)+1911 if len(y)==3 else int(y):04d}-{m}-{d}' for y,m,d in dates[:2]]
                if converted[0]<=cutoff<=converted[1]:
                    found.append({'period':period,'source':r['source'],'details':r['payload'].get('Detail') or r['payload'].get('DisposalCondition')})
        item['trading_restrictions']={'status':'disposal' if found else 'unknown','records':found,
            'label':'處置期間，請核對撮合及預收款限制' if found else '交易限制尚未完整核對'}
    return items


def diagnose(sid, observed):
    from . import db, decision_snapshots
    if not decision_snapshots.exists():
        return {'status':'unavailable','message':'尚無保存的歷史掃描；不能以今日資料冒充歷史。'}
    rows=db.query('SELECT fingerprint,scan,created_at FROM decision_scan_snapshot WHERE observed_date=%(d)s ORDER BY created_at DESC',{'d':observed})
    found=[]
    for row in rows:
        item=next((x for x in row['scan'].get('items',[]) if x['stock_id']==sid),None)
        if item:
            found.append({'fingerprint':row['fingerprint'],'created_at':row['created_at'],'stock':item})
    captures=db.query("SELECT mode,gate,capture_version,response FROM decision_capture WHERE observed_date=%(d)s AND account_kind='model'",{'d':observed})
    decisions=[]
    for row in captures:
        item=next((x for x in row['response'].get('items',[]) if x['stock_id']==sid),None)
        if item:
            decisions.append({'mode':row['mode'],'gate':row['gate'],'version':row['capture_version'],
                'selected':item.get('selected'),'reason':item.get('selection_reason'),'state':item.get('state'),
                'checks':(item.get('lin_bojin') or {}).get('checks',[])})
    return {'status':'ready' if found else 'unavailable','stock_id':sid,'date':observed,'scans':found,'decisions':decisions,
        'evidence':evidence(sid),'message':'僅回放保存的當日資料；未出現在快照可能因母體、流動性、資料缺漏或未觸發型態，不能推定單一原因。'}


def paper_update(mode='trend_hold',gate='lin_bojin'):
    from . import db, decision_snapshots, execution, portfolio_sim, research_results, strategy_policy
    if not decision_snapshots.exists():
        raise ValueError('尚無每日決策快照')
    prefix=research_results.fingerprint()+'/'+strategy_policy.VERSION+'/%'
    captures=db.query("SELECT observed_date,response,created_at FROM decision_capture WHERE account_kind='model' "
        "AND mode=%(m)s AND gate=%(g)s AND capture_version LIKE %(v)s "
        "AND observed_date>=%(s)s AND created_at<((observed_date+1)+time '09:00') AT TIME ZONE 'Asia/Taipei' ORDER BY observed_date,created_at",
        {'m':mode,'g':gate,'v':prefix,'s':strategy_policy.FORWARD_FROM})
    if not captures:
        raise ValueError('目前版本尚無即時保存的前向快照；歷史補建資料不混入前向帳戶')
    by_date={r['observed_date']:r['response']['items'] for r in captures}
    start=min(by_date)
    latest=db.query('SELECT max(trade_date) AS d FROM price_daily')[0]['d']
    dates=[r['trade_date'] for r in db.query("SELECT trade_date FROM market_index WHERE index_id='TWSE' AND trade_date BETWEEN %(s)s AND %(e)s ORDER BY trade_date",{'s':start,'e':latest})]
    ids=sorted({x['stock_id'] for items in by_date.values() for x in items}|{'0050'})
    bars={sid:[] for sid in ids}
    for r in db.query('SELECT stock_id,trade_date,adj_open AS open,adj_high AS high,adj_low AS low,adj_close AS close,'
        'open AS raw_open,high AS raw_high,low AS raw_low,close AS raw_close,volume,amount FROM price_daily '
        'WHERE stock_id=ANY(%(ids)s) AND trade_date BETWEEN %(s)s AND %(e)s ORDER BY stock_id,trade_date',{'ids':ids,'s':start-timedelta(days=180),'e':latest}):
        bars[r['stock_id']].append(dict(r))
    markets={r['observed_date']:r['response'].get('market') for r in captures}
    result=portfolio_sim.run(dates,by_date,bars,markets,mode,gate,lot_size=1)
    benchmark=[b for b in bars['0050'] if b['trade_date']>start]
    baseline=float(benchmark[0]['open'])*1.001 if benchmark else None
    result.update(mode=mode,gate=gate,start=start,as_of=latest,initial_capital=1000000,
        fingerprint=research_results.fingerprint(),signal_days=len(by_date),
        benchmark=[{'date':b['trade_date'],'equity':1000000/(1+.001425)*float(b['close'])/baseline} for b in benchmark] if baseline else [],
        limitations=['依已保存訊號逐日延續現金與持股；缺少快照的日期不補造訊號。','股利採還原價再投資口徑；非券商現金帳。','0050採下一交易日開盤、0.1%滑價與0.1425%買進手續費；持續持有估值，不預扣未發生的賣出費稅。','版本更新後建立獨立帳戶，先前結果保留。'])
    raw=encode(result)
    with connect(True) as conn:
        conn.execute('INSERT OR IGNORE INTO paper(created_at,digest,payload) VALUES(?,?,?)',
            (datetime.now(TAIPEI).isoformat(),hashlib.sha256(raw.encode()).hexdigest(),raw))
    return result


def overview():
    from . import research_results, research_jobs, walk_forward
    with connect() as conn:
        row=conn.execute('SELECT payload FROM paper ORDER BY id DESC LIMIT 1').fetchone() if conn else None
    records=journals()
    paper=json.loads(row[0]) if row else None
    research=research_jobs.status()
    forward=walk_forward.load_report()
    return {'paper':paper,'paper_status':'current' if paper and paper['fingerprint']==research_results.fingerprint() else 'outdated' if paper else 'unavailable',
            'research_running':research.get('status')=='running' or research.get('external_running',False),
            'walk_forward':{k:forward.get(k) for k in ('status','message','computed_at')},
            'journals':records,'attribution':attribution(journals(None)),'evidence':evidence(),'disposals':evidence(disposal=True),
            'message':'研究工具均由按鈕手動執行；週日 Windows 排程不變。'}
