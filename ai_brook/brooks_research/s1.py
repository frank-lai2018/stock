"""S1 與 C1 的操作工具。直接讀資料庫，不需要先更新快取，規則見 goal80/s1.md 與 goal80/book_c1.md。

用法：
    python s1.py                              最近一個交易日的大盤狀態與 S1 名單
    python s1.py 2026-12-31                   指定日期
    python s1.py 2026-12-31 --money 1000000   依總資金列出每檔可買股數（每檔 5%）
    python s1.py 2026-12-31 --save            把月底名單存進 goal80/forward/，存過的月份不會再改
    python s1.py --track                      已存名單目前的結果
    python s1.py --hold                       一次檢查手上全部持股，讀取 positions.csv，欄位為 代號,買進日,策略,買價
正式名單以每月最後一個交易日收盤後為準，其他日期只是預覽。大盤大跌後會提示 C1 第一批與第二批的狀態。
"""
import sys,warnings;warnings.filterwarnings('ignore')
from pathlib import Path
import numpy as np,pandas as pd
from goal_snapshot import pull
from goal_status import series,market,months_above
KEEP=Path(__file__).resolve().parent/'goal80'/'forward';NET=lambda g:g*.999/1.001-1-.006
GOAL=np.repeat([.30,.25,.20,.20,.15,.15,.15,.15],120);STOP=.60
def prices(days):
    """最近一段交易日的還原收盤、原始收盤、成交額與開高低，欄為日期、列為股票。"""
    d=pull(f"select p.stock_id,trade_date::text d,p.open::float8 o,p.high::float8 h,p.low::float8 l,p.close::float8 c,p.amount::float8 v,p.adj_factor::float8 f from price_daily p join stock s using(stock_id) where s.security_type='stock' and s.market in ('上市','上櫃') and p.stock_id ~ '^[0-9]{{4}}$' and trade_date between '{days[0]}' and '{days[-1]}'",dtype={'stock_id':str});a=d[['o','h','l','c','v','f']];d=d[(a>0).all(axis=1)&(d.h>=d[['o','c']].max(axis=1))&(d.l<=d[['o','c']].min(axis=1))];d['a']=d.c*d.f;P={k:d.pivot(index='stock_id',columns='d',values=k).reindex(columns=days) for k in ('a','c','v')};return P
def pick(day,index,k=20):
    """day 收盤後的 S1 名單與 C1 名單。條件與回測相同，只用當天以前的資料。"""
    days=index.index[index.index<=day][-251:].tolist();P=prices(days);A,C,V=P['a'],P['c'],P['v'];last=A.ffill(axis=1);r=(A.iloc[:,1:].to_numpy()/A.iloc[:,:-1].to_numpy()-1);calm=~(np.nan_to_num(np.abs(r[:,-60:]))>.105).any(axis=1);w=A.iloc[:,-250:];ok=(w.notna().sum(axis=1)>=245)&(V.iloc[:,-20:].mean(axis=1,skipna=False)>=2e7)&(C.iloc[:,-1]>=10)&calm;s=A.index[ok];L=last.loc[s];q=(L.iloc[:,1:].to_numpy()/L.iloc[:,:-1].to_numpy()-1)[:,-60:];vol=np.nanstd(q,axis=1);top=L.iloc[:,-1].to_numpy()/np.nanmax(L.iloc[:,-250:].to_numpy(),axis=1);amt=V.loc[s].iloc[:,-20:].mean(axis=1).to_numpy()
    n=pull("select stock_id,name from stock where security_type='stock'",dtype=str).drop_duplicates('stock_id').set_index('stock_id').name;b=pull(f"select stock_id,trade_date::text d,pbr::float8 pbr from valuation_daily where trade_date between '{days[-25]}' and '{days[-1]}' and pbr is not null order by 2",dtype={'stock_id':str}).groupby('stock_id').pbr.last();x=pd.DataFrame(dict(代號=s,名稱=n.reindex(s).to_numpy(),收盤=C.loc[s].iloc[:,-1].to_numpy(),距高點=(top-1)*100,日波動=vol*100,成交額億=amt/1e8,淨值比=b.reindex(s).to_numpy()));e=pd.Series(-vol).rank(pct=True)+pd.Series(top).rank(pct=True);S=x.iloc[np.argsort(-e.to_numpy(),kind='stable')[:k]].reset_index(drop=True);p=x.淨值比.where(x.淨值比>0);c=pd.Series(amt).rank(pct=True)+(-p).rank(pct=True).fillna(0);return S,x.iloc[np.argsort(-c.to_numpy(),kind='stable')[:20]].reset_index(drop=True),len(x)
def months_end(day):
    """是否為該月最後一個平日。遇到假日由 --save 時的下一個交易日確認。"""
    d=pd.Timestamp(day);return (d+pd.offsets.BDay(1)).month!=d.month
def verdict(index,day):
    """(S1 能不能買, 原因, 大跌觸發日, 站上 60 日線的日子)。月線只在月底確定，非月底以當天代替。"""
    s=index[index.index<=day];w=months_above(s).iloc[-1];run,gap=int(w.run),int(w.gap);m=market(s).iloc[-1];on,ok=(x if isinstance(x,str) else None for x in (m.on,m.ok));why=f'月收盤已連續 {run} 個月在 20 個月均線之上，滿 20 個月不買' if w.run>=20 else f'上次長走勢結束才 {gap} 個月，未滿 10 個月不買' if w.gap<10 else f'月收盤連續 {run} 個月在 20 個月均線之上，可以買';return w.run<20 and w.gap>=10,why,on,ok,s.iloc[-1],w.ema,m.ma
def second_batch(index,day):
    """C1 第二批：觸發大跌後，月收盤先跌破再站回 20 個月均線。回傳 (今天是不是訊號, 說明)，沒有大跌時說明為空。"""
    s=index[index.index<=day];on=market(s).on.iloc[-1]
    if not isinstance(on,str):return False,''
    w=months_above(s);w=w[w.index>=on];up=(w.close>w.ema).to_numpy()
    if up.all():return False,'月收盤還沒跌破 20 個月均線，第二批先不動用'
    if not up[-1]:return False,'月收盤已跌破 20 個月均線，等站回再買第二批'
    now=months_end(day) and len(up)>1 and not up[-2];return now,'月收盤站回 20 個月均線，今天是第二批的訊號' if now else '第二批的訊號已經出現過'
def follow(code,signal,index,goal=GOAL,stop=STOP,until=None,entry=None):
    """從訊號隔日開盤買進，走到現在。回傳 狀態、日期、淨報酬、天數。"""
    cal=[d for d in index.index if d>signal and (until is None or d<=until)]
    if not cal:return '等待買進','',np.nan,0
    q=pull(f"select trade_date::text d,open::float8 o,high::float8 h,low::float8 l,close::float8 c,adj_factor::float8 f from price_daily where stock_id='{code}' and close>0 and trade_date>='{signal}' order by 1").set_index('d')
    if cal[0] not in q.index:return '隔日無法買進','',np.nan,0
    e=(entry or q.o[cal[0]])*q.f[cal[0]];g0=e/(q.c[signal]*q.f[signal])-1 if signal in q.index else 0;z=q.loc[cal[0]]   # entry 為實際買價，沒有就用開盤價
    if entry is None and z.h==z.l and g0>=.095:return '隔日鎖漲停，未買','',np.nan,0
    wk=pd.to_datetime(pd.Series(cal)).dt.isocalendar();wk=(wk.year*100+wk.week).tolist();due=False;last=1.
    for n,d in enumerate(cal[:len(goal)]):
        if d not in q.index:continue
        v=q.loc[d];o,h,c=(v[k]*v.f/e for k in 'ohc')
        if due:return '停損',d,NET(o),n+1
        g=1+goal[n]
        if h>=g*(1-1e-7):return '停利',d,NET(max(g,o) if n and goal[n]<goal[n-1] else g),n+1
        last=c;end=n+1<len(cal) and wk[n]!=wk[n+1] or n+1==len(cal) and pd.Timestamp(d).weekday()==4;due=bool(stop and end and c<=stop*(1+1e-7))
    return ('期滿',cal[len(goal)-1],NET(last),len(goal)) if len(cal)>=len(goal) else ('下個交易日開盤停損' if due else '持有中',cal[-1],NET(last),len(cal))
def hold(path,index):
    """檢查手上的部位：今天的停利價、停損價與該做的事。策略可填 S1 或 C1，空白視為 S1。買價空白時用買進日開盤價。"""
    z=pd.read_csv(path,dtype=str,encoding='utf-8-sig').rename(columns=lambda c:c.strip());z=z[z.代號.notna()];n=pull("select stock_id,name from stock",dtype=str).drop_duplicates('stock_id').set_index('stock_id').name;rows=[]
    for r in z.to_dict('records'):
        code,day,plan=r['代號'].strip(),str(pd.Timestamp(r['買進日']).date()),(str(r.get('策略') or 'S1').strip().upper() if str(r.get('策略'))!='nan' else 'S1');assert code.isalnum()
        goal,stop=(np.full(720,.30),0) if plan=='C1' else (GOAL,STOP);cal=[d for d in index.index if d>=day];q=pull(f"select trade_date::text d,open::float8 o,close::float8 c,adj_factor::float8 f from price_daily where stock_id='{code}' and close>0 and trade_date>='{day}' order by 1").set_index('d');o=dict(代號=code,名稱=n.get(code,''),策略=plan,買進日=day)
        if not cal or cal[0] not in q.index:rows.append({**o,'該做的事':'買進日沒有成交價，請確認日期'});continue
        prior=[d for d in index.index if d<cal[0]][-1];given=r.get('買價');given=None if given is None or str(given)=='nan' else float(given);f0,f1=q.f[cal[0]],q.f.iloc[-1];e=(given or q.o[cal[0]])*f0/f1;state,when,net,days=follow(code,prior,index,goal,stop,entry=given);k=len(cal);now=q.c.iloc[-1];step=next((x for x in range(min(k,len(goal)-1),len(goal)) if goal[x]<goal[x-1]),None) if plan!='C1' else None
        act={'停利':f'已於 {when} 碰到停利價，應已賣出','停損':f'已於 {when} 開盤停損，應已賣出','下個交易日開盤停損':'**下個交易日開盤賣出（停損）**','期滿':f'已於 {when} 到期，應已賣出'}.get(state,'續抱，掛停利單');nx=min(k,len(goal)-1);rows.append({**o,'第幾日':k,'買價':round(e,2),'現價':round(now,2),'漲跌%':round((now/e-1)*100,1),'明天停利價':round(e*(1+goal[nx]),2),'停損價':round(e*stop,2) if stop else None,'下次調降':f'再 {step-k+1} 日，降為 +{goal[step]*100:.0f}%' if step else '','該做的事':act})
    print(f'資料到 {index.index[-1]}　買價已換算成目前股價（除權息後）。停損只看每週最後一個交易日的收盤');print(pd.DataFrame(rows).fillna('').to_string(index=False))
def main(a):
    index=series(None);money=float(a[a.index('--money')+1]) if '--money' in a else None;day=next((x for x in a if len(x)==10 and x[4]=='-'),index.index[-1]);pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',200)
    if '--hold' in a:
        f=KEEP.parents[1]/'positions.csv'
        if not f.exists():sys.exit(f'請先建立 {f}，第一列為 代號,買進日,策略,買價，例如 2412,2026-11-02,S1,130.5。這個檔案不會進 git')
        return hold(f,index)
    if '--track' in a:
        for f in sorted(KEEP.glob('*_signals.csv')):
            z=pd.read_csv(f,encoding='utf-8-sig',dtype={'stock_id':str});g,s=(GOAL,STOP) if f.name[:2]=='s1' else (np.full(720,.30),0);tag={'s1':'S1','c1':'C1 第一批','c1b':'C1 第二批'}[f.name.split('_')[0]];r=[follow(c,d,index,g,s) for c,d in zip(z.stock_id,z.signal)];z[['狀態','日期','淨報酬','天數']]=r;z['淨報酬']=(z.淨報酬.astype(float)*100).round(1);z.to_csv(KEEP/f.name.replace('signals','status'),index=False,encoding='utf-8-sig');print(f'\n{tag}　資料到 {index.index[-1]}');print(z.groupby(['signal','allowed']).apply(lambda v:pd.Series(dict(檔數=len(v),停利=(v.狀態=='停利').sum(),停損=(v.狀態=='停損').sum(),持有中=v.狀態.isin(['持有中','下個交易日開盤停損']).sum(),目前賺錢=(v.淨報酬>0).sum(),平均=v.淨報酬.mean())),include_groups=False).round(1).to_string())
        return
    index=index[index.index<=day];day=index.index[-1];allow,why,on,ok,close,ema,ma=verdict(index,day);S,C,n=pick(day,index);print(f'資料日 {day}　加權指數 {close:,.0f}　20 個月均線 {ema:,.0f}　60 日線 {ma:,.0f}');end=months_end(day);print('S1 新部位：'+('可以買。' if allow else '不要買。')+why+('' if end else '（今天不是月底，以今天的收盤代替）'));print('大跌狀態：'+('沒有觸發' if on is None else f'{on} 觸發，'+(f'{ok} 站上 60 日線' if ok else '還沒站上 60 日線')));print(f'\nS1 名單，{n} 檔合格股票中的前 20 名。隔日開盤買，每檔資金 5%');t=S.copy();t['停損價約']=t.收盤*STOP;t['半年內停利約']=t.收盤*1.30
    if money:t['可買股數']=(money*.05/t.收盤).astype(int)
    print(t.drop(columns='淨值比').round(2).to_string(index=False));print('實際以買進價計算：停損 60%（只看每週最後交易日收盤），停利半年內 +30%、一年內 +25%、兩年內 +20%、之後 +15%，最長 960 個交易日。')
    two,note=second_batch(index,day)
    if note:print('C1 第二批：'+note+('。隔日開盤用最多三成淨值平分買上面的 S1 名單，或直接買 0050，漲 30% 賣，最長 720 個交易日' if two else ''))
    if ok==day:print('\n**今天是 C1 第一批的訊號。** 這一批在其他市場常失敗，可做可不做，最多用三成淨值。隔日開盤平分買下列 20 檔，漲 30% 賣，最長 720 個交易日');print(C.round(2).to_string(index=False))
    if '--save' in a:
        KEEP.mkdir(exist_ok=True);later=series(None);later=later[later.index>day];done=len(later)>0 and later.index[0][:7]!=day[:7] or len(later)==0 and pd.Timestamp(day)+pd.offsets.BDay(1)>pd.Timestamp(day)+pd.offsets.MonthEnd(0)
        for nm,x,good,flag in (('s1',S,done,allow),('c1',C,ok==day,True),('c1b',S,two and done,True)):
            f=KEEP/f'{nm}_signals.csv';old=pd.read_csv(f,encoding='utf-8-sig',dtype=str) if f.exists() else None
            if not good:print(f'{nm.upper()}：{day} 不是訊號日，沒有存檔') if nm=='s1' else None;continue
            if old is not None and (old.signal==day).any():print(f'{nm.upper()}：{day} 已經存過，不再更改');continue
            z=pd.DataFrame(dict(signal=day,allowed='是' if flag else '否',reason=why if nm=='s1' else f'{on} 觸發大跌，{day} '+('站上 60 日線' if nm=='c1' else '月收盤站回 20 個月均線'),rank=np.arange(1,len(x)+1),stock_id=x.代號,name=x.名稱,close=x.收盤.round(2),recorded=pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')));pd.concat([old,z.astype(str)] if old is not None else [z.astype(str)]).to_csv(f,index=False,encoding='utf-8-sig');print(f'{nm.upper()}：已存 {len(z)} 檔到 {f.name}')
if __name__=='__main__':
    if any(x in ('-h','--help') for x in sys.argv):sys.exit(__doc__)
    main(sys.argv[1:])
