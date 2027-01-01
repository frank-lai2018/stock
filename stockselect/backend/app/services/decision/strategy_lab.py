"""研究工作台：本機追加式稽核資料；讀取不執行同步、回測或改寫交易帳。"""
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from urllib.request import Request, urlopen

from ...paths import LOCAL_DIR
from .paper_account import update as paper_update

LOCAL = LOCAL_DIR / 'strategy_lab'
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


def save_journal(trade_id, payload, user_id=None):
    from ... import db
    if user_id is not None:
        trade = db.query(
            'SELECT id,stock_id,action,trade_date,shares,price FROM trade_log WHERE id=%(id)s AND user_id=%(uid)s',
            {'id': trade_id, 'uid': int(user_id)},
        )
    else:
        trade = db.query('SELECT id,stock_id,action,trade_date,shares,price FROM trade_log WHERE id=%(id)s', {'id': trade_id})
    if not trade:
        raise ValueError('交易編號不存在或無權存取')
    if payload.get("planned_stop") is not None and trade[0]["action"] != "buy":
        raise ValueError("停損價請記錄在對應的買進交易")
    raw = {**payload, 'trade': dict(trade[0])}
    if user_id is not None:
        raw['user_id'] = int(user_id)
    with connect(True) as conn:
        conn.execute('INSERT INTO trade_journal(trade_id,created_at,payload) VALUES(?,?,?)',
                     (trade_id, datetime.now(TAIPEI).isoformat(), encode(raw)))
    return {'status': 'saved', 'message': '已追加策略履歷；保留先前版本，不改寫原交易帳。'}


def journals(limit=200, user_id=None, include_legacy=False):
    with connect() as conn:
        if user_id is None:
            rows = conn.execute('SELECT * FROM trade_journal ORDER BY id DESC' + (' LIMIT 200' if limit else '')).fetchall() if conn else []
            return [{**dict(r), 'payload': json.loads(r['payload'])} for r in rows]
        rows = conn.execute('SELECT * FROM trade_journal ORDER BY id DESC').fetchall() if conn else []
    uid = int(user_id)
    out = []
    for r in rows:
        p = json.loads(r['payload'])
        owner = p.get('user_id')
        if owner == uid or (include_legacy and owner is None):
            out.append({**dict(r), 'payload': p})
            if limit and len(out) >= limit:
                break
    return out


def attribution(records, user_id=None):
    if not records:
        return []
    from ... import db
    from ...strategies import ledger
    metadata = {}
    for r in records:
        metadata.setdefault(r['trade_id'], r['payload'])
    grouped = {}
    if user_id is not None:
        txns_rows = db.query(
            'SELECT id,stock_id,action,trade_date,shares,price,fee,tax FROM trade_log WHERE user_id=%(uid)s ORDER BY trade_date,id',
            {'uid': int(user_id)},
        )
    else:
        txns_rows = db.query('SELECT id,stock_id,action,trade_date,shares,price,fee,tax FROM trade_log ORDER BY trade_date,id')
    for t in txns_rows:
        grouped.setdefault(t['stock_id'], []).append(t)
    totals = {}
    for txns in grouped.values():
        for closed in ledger.build(txns)['closed']:
            m = metadata.get(closed['buy_trade_id'], {})
            key = (m.get('strategy', '未標記'), m.get('version', '未知'))
            bucket = totals.setdefault(key, {'strategy': key[0], 'version': key[1], 'matched_lots': 0, 'net_pnl': 0, 'wins': 0})
            bucket['matched_lots'] += 1
            bucket['net_pnl'] += closed['pnl']
            bucket['wins'] += closed['pnl'] > 0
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
    from ... import db
    from . import decision_snapshots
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


def overview(include_private=True, user_id=None, include_legacy_journals=False):
    from ...strategies import decision_center
    from .. import pipeline_health
    from . import paper_account, research_results, research_jobs, walk_forward
    identity = (research_results.fingerprint(), paper_account.VERSION, decision_center.DEFAULT_MODE, decision_center.DEFAULT_GATE)
    with connect() as conn:
        row = conn.execute(
            "SELECT payload,created_at,(json_extract(payload,'$.fingerprint')=? "
            "AND json_extract(payload,'$.paper_version')=? AND json_extract(payload,'$.mode')=? "
            "AND json_extract(payload,'$.gate')=?) AS current FROM paper "
            "ORDER BY COALESCE(current,0) DESC,json_extract(payload,'$.as_of') DESC,id DESC LIMIT 1",
            identity).fetchone() if conn else None
    if include_private:
        records = journals(200, user_id=user_id, include_legacy=include_legacy_journals)
        attr = attribution(journals(None, user_id=user_id, include_legacy=include_legacy_journals), user_id=user_id)
    else:
        records = []
        attr = []
    paper = json.loads(row[0]) if row else None
    expected = pipeline_health.expected_day(datetime.now(TAIPEI)).isoformat()
    paper_status = "unavailable"
    if row:
        paper["saved_at"] = row["created_at"]
        paper_status = "outdated" if not row["current"] else "stale" if paper["as_of"] < expected else "current"
    research = research_jobs.status()
    forward = walk_forward.load_report()
    return {'paper': paper, 'paper_status': paper_status, 'paper_expected_date': expected,
            'research_running': research.get('status') == 'running' or research.get('external_running', False),
            'walk_forward': {k: forward.get(k) for k in ('status', 'message', 'computed_at')},
            'journals': records, 'attribution': attr, 'private_locked': not include_private,
            'evidence': evidence(), 'disposals': evidence(disposal=True),
            'message': '每日決策保存成功後更新連續模擬帳戶。'}
