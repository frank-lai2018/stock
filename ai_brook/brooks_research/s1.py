"""S1 與 C1 的操作工具。直接讀資料庫，不需要先更新快取，規則見 goal80/s1.md 與 goal80/book_c1.md。

用法：
    python s1.py                              最近一個交易日的大盤狀態與 S1 名單
    python s1.py 2026-12-31                   指定日期
    python s1.py 2026-12-31 --money 1000000   依總資金列出每檔可買股數。整籃用七成資金平分，各自管理每檔 5%
    python s1.py 2026-12-31 --count 10        整籃只買前 10 檔（10 到 20 之間都可以，見 goal80/wait_and_size.md）
    python s1.py 2026-12-31 --save            把月底名單存進 goal80/forward/，存過的月份不會再改
    python s1.py --track                      已存名單目前的結果
    python s1.py --hold                       一次檢查手上全部持股，讀取 positions.csv，欄位為 代號,買進日,策略,買價
                                              策略填 S1、C1，或整籃一起賣的 S1籃、S1籃移動、S1籃40、S1電短、C1籃、C1籃30、C1籃50、G1台籃
正式名單以每月最後一個交易日收盤後為準，其他日期只是預覽。大盤大跌後會提示 C1 第一批與第二批的狀態。
同時列出 G1 台股版：用台股掛牌的海外 ETF，從大盤條件允許的市場買前 3 個，規則見 goal80/g1tw.md。
"""
import sys,warnings;warnings.filterwarnings('ignore')
from pathlib import Path
import numpy as np,pandas as pd
from goal_snapshot import pull
from goal_status import series,market,months_above
KEEP=Path(__file__).resolve().parent/'goal80'/'forward';NET=lambda g:g*.999/1.001-1-.006
GOAL=np.repeat([.30,.25,.20,.20,.15,.15,.15,.15],120);STOP=.60
# 整籃一起賣的規則：(目標, 停損)。同一買進日、同一策略的股票視為一籃，以等額平均計算。整籃不停損（goal80/nostop.md），S1籃40 保留 40% 停損；S1電短為只選電子、淨賺 10% 賣、最多 120 日（goal80/tw_sector.md）
CRATE={'S1籃':(GOAL,0),'S1籃40':(GOAL,STOP),'S1電短':(np.full(120,.10),0),'C1籃':(GOAL,0),'C1籃30':(np.full(720,.30),0),'C1籃50':(np.full(960,.50),0),'G1台籃':(GOAL,0),'S1籃移動':(GOAL,0)}
NET_GOAL={'S1電短'}
ELEC={'半導體業','電子零組件業','電腦及週邊設備業','光電業','通信網路業','其他電子業','資訊服務業','數位雲端','電子通路業'}
GIVE={'S1籃移動':.5}   # 達標後不賣，獲利從最高點回吐這個比例才賣（goal80/trail_scale.md）
WORLD={'台灣':['0050'],'美國':['00646'],'日本':['00661','00657'],'上海':['006207'],'深圳':['00639'],'香港':['00700'],'印度':['00652'],'歐洲':['00709'],'越南':['00885']}
def prices(days):
    """最近一段交易日的還原收盤、原始收盤、成交額與開高低，欄為日期、列為股票。"""
    d=pull(f"select p.stock_id,trade_date::text d,p.open::float8 o,p.high::float8 h,p.low::float8 l,p.close::float8 c,p.amount::float8 v,p.adj_factor::float8 f from price_daily p join stock s using(stock_id) where s.security_type='stock' and s.market in ('上市','上櫃') and p.stock_id ~ '^[0-9]{{4}}$' and trade_date between '{days[0]}' and '{days[-1]}'",dtype={'stock_id':str});a=d[['o','h','l','c','v','f']];d=d[(a>0).all(axis=1)&(d.h>=d[['o','c']].max(axis=1))&(d.l<=d[['o','c']].min(axis=1))];d['a']=d.c*d.f;P={k:d.pivot(index='stock_id',columns='d',values=k).reindex(columns=days) for k in ('a','c','v')};return P
def pick(day,index,k=20,with_elec=False):
    """day 收盤後的 S1 名單與 C1 名單（with_elec=True 時另回傳電子 S1 名單與合格電子檔數）。條件與回測相同，只用當天以前的資料。"""
    days=index.index[index.index<=day][-251:].tolist();P=prices(days);A,C,V=P['a'],P['c'],P['v'];last=A.ffill(axis=1);r=(A.iloc[:,1:].to_numpy()/A.iloc[:,:-1].to_numpy()-1);calm=~(np.nan_to_num(np.abs(r[:,-60:]))>.105).any(axis=1);w=A.iloc[:,-250:];ok=(w.notna().sum(axis=1)>=245)&(V.iloc[:,-20:].mean(axis=1,skipna=False)>=2e7)&(C.iloc[:,-1]>=10)&calm;s=A.index[ok];L=last.loc[s];q=(L.iloc[:,1:].to_numpy()/L.iloc[:,:-1].to_numpy()-1)[:,-60:];vol=np.nanstd(q,axis=1);top=L.iloc[:,-1].to_numpy()/np.nanmax(L.iloc[:,-250:].to_numpy(),axis=1);amt=V.loc[s].iloc[:,-20:].mean(axis=1).to_numpy()
    st=pull("select stock_id,name,industry from stock where security_type='stock'",dtype=str).drop_duplicates('stock_id').set_index('stock_id');n=st.name;b=pull(f"select stock_id,trade_date::text d,pbr::float8 pbr from valuation_daily where trade_date between '{days[-25]}' and '{days[-1]}' and pbr is not null order by 2",dtype={'stock_id':str}).groupby('stock_id').pbr.last();x=pd.DataFrame(dict(代號=s,名稱=n.reindex(s).to_numpy(),收盤=C.loc[s].iloc[:,-1].to_numpy(),距高點=(top-1)*100,日波動=vol*100,成交額億=amt/1e8,淨值比=b.reindex(s).to_numpy()));e=pd.Series(-vol).rank(pct=True)+pd.Series(top).rank(pct=True);S=x.iloc[np.argsort(-e.to_numpy(),kind='stable')[:k]].reset_index(drop=True);p=x.淨值比.where(x.淨值比>0);c=pd.Series(amt).rank(pct=True)+(-p).rank(pct=True).fillna(0);C1=x.iloc[np.argsort(-c.to_numpy(),kind='stable')[:20]].reset_index(drop=True)
    if not with_elec:return S,C1,len(x)
    ie=st.industry.reindex(s).isin(ELEC).to_numpy(bool);ne=int(ie.sum());E=x.iloc[:0].copy()
    if ne>=20:ee=pd.Series(-vol[ie]).rank(pct=True)+pd.Series(top[ie]).rank(pct=True);E=x.iloc[np.flatnonzero(ie)[np.argsort(-ee.to_numpy(),kind='stable')[:min(k,20 if ne>=40 else 10)]]].reset_index(drop=True)
    return S,C1,len(x),E,ne
def closed(day):
    """官方休市表說那天不開市。只查最近的日期，查不到就當作有開市。"""
    if abs((pd.Timestamp.now()-day).days)>10:return False
    root=str(Path(__file__).resolve().parents[2])
    if root not in sys.path:sys.path.append(root)
    try:
        from stockselect.backend.app.services.notification_calendar import closed_reason
        return closed_reason(day.date()) is not None
    except Exception:return False
def months_end(day):
    """是否為該月最後一個交易日。月底剩下的平日都休市時也算。"""
    d=pd.Timestamp(day);n=d+pd.offsets.BDay(1)
    while n.month==d.month and closed(n):n+=pd.offsets.BDay(1)
    return n.month!=d.month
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
def world(day,index):
    """G1 台股版：每個市場用 ETF 自己的還原價看大盤條件。回傳 (狀態表, 名單)。允許的不到 2 個時名單為空。"""
    names="','".join(c for v in WORLD.values() for c in v);q=pull(f"select stock_id,trade_date::text d,(close*adj_factor)::float8 c,close::float8 raw from price_daily where stock_id in ('{names}') and close>0 and trade_date<='{day}' order by 2",dtype={'stock_id':str});P=q.pivot(index='d',columns='stock_id',values='c').reindex(index=[d for d in index.index if d<=day],columns=[c for v in WORLD.values() for c in v]);n=pull(f"select stock_id,name from stock where stock_id in ('{names}')",dtype=str).set_index('stock_id').name;R=[];L={}
    for k,codes in WORLD.items():
        x=P[codes[0]].copy()
        for c in codes[1:]:
            j=x.notna()&P[c].notna()   # 主要的 ETF 上市前或沒有成交時，用同指數的另一檔補
            if j.any():x=x.fillna(P[c]*(x[j].iloc[0]/P[c][j].iloc[0]))
        x=x[x.first_valid_index():].ffill() if x.notna().any() else x.iloc[:0]
        if len(x)<=250 or len(set(x.index.str[:7]))<20 or not (q.stock_id==codes[0]).any():continue
        w=months_above(x).iloc[-1];r=(x.iloc[-61:].to_numpy()[1:]/x.iloc[-61:].to_numpy()[:-1]-1);R.append(dict(市場=k,代號=codes[0],名稱=n.get(codes[0],''),連續月數=int(w.run),長走勢結束後=int(w.gap) if w.gap<900 else '',允許=bool(w.run<20 and w.gap>=10),收盤=float(q[q.stock_id==codes[0]].raw.iloc[-1]),_sd=np.std(r),_top=x.iloc[-1]/x.iloc[-250:].max()))
    T=pd.DataFrame(R,columns=['市場','代號','名稱','連續月數','長走勢結束後','允許','收盤','_sd','_top']);c=T[T.允許.astype(bool)];k=(-c._sd).rank(pct=True)+c._top.rank(pct=True);c=c.iloc[np.argsort(-k.to_numpy(),kind='stable')[:3]] if len(c)>=2 else c.iloc[:0];return T.drop(columns=['_sd','_top']),c.drop(columns=['_sd','_top']).reset_index(drop=True)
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
def crate(codes,first,index,plan,entry=None):
    """整籃從 first 開盤買進走到現在。收盤平均達標或週收盤平均跌破停損，下一個交易日開盤全部賣出。entry 為 {代號: 實際買價}。"""
    goal,stop=CRATE[plan];cal=[d for d in index.index if d>=first];entry=entry or {};C,O,bad,use=[],[],[],[]
    if not cal:return dict(狀態='等待買進')
    names="','".join(codes);q=pull(f"select stock_id,trade_date::text d,open::float8 o,high::float8 h,low::float8 l,close::float8 c,adj_factor::float8 f from price_daily where stock_id in ('{names}') and close>0 and trade_date>='{index.index[index.index<cal[0]][-1]}' order by 2",dtype={'stock_id':str})
    for s in codes:
        v=q[q.stock_id==s].set_index('d')
        if cal[0] not in v.index:bad.append(s);continue
        x=v.loc[cal[0]];b=v[v.index<cal[0]]
        if s not in entry and len(b) and x.h==x.l and x.o*x.f/(b.c.iloc[-1]*b.f.iloc[-1])-1>=.095:bad.append(s);continue   # 鎖漲停買不到
        e=(entry.get(s) or x.o)*x.f;c=(v.c*v.f/e).reindex(cal).ffill();use.append(s);C.append(c);O.append((v.o*v.f/e).reindex(cal).fillna(c))
    if not C:return dict(狀態='買進日沒有成交價，請確認日期')
    B,P=(np.mean([z.to_numpy(float) for z in k],axis=0) for k in (C,O));wk=pd.to_datetime(pd.Series(cal)).dt.isocalendar();wk=(wk.year*100+wk.week).tolist();N=len(goal);out=dict(檔數=len(C),沒買到=bad,買進日=cal[0]);give=GIVE.get(plan);top=0
    for n in range(min(len(cal),N)):
        end=n+1<len(cal) and wk[n]!=wk[n+1] or n+1==len(cal) and pd.Timestamp(cal[n]).weekday()==4;reach=NET(B[n])>=goal[n]-1e-7 if plan in NET_GOAL else B[n]>=(1+goal[n])*(1-1e-7)
        if give:   # 移動停利：第一次達標後記住最高獲利
            top=max(top,B[n]) if top or reach else 0;reach=top>0 and B[n]<=1+(top-1)*(1-give)*(1+1e-7)
        why='停利' if reach else '停損' if stop and end and B[n]<=stop*(1+1e-7) else '期滿' if n==N-1 else None
        if why:
            last=(why=='期滿' and plan not in NET_GOAL) or n+1>=len(cal);out['明細']={k:float(z.iloc[n])-1 for k,z in zip(use,C)};return {**out,'狀態':why if not last or (why=='期滿' and plan not in NET_GOAL) else '下個交易日開盤'+why,'日期':cal[n] if last else cal[n+1],'淨報酬':NET(B[n] if last else P[n+1]),'天數':n+1 if last else n+2,'平均':B[n],'賺錢':int(sum(z.iloc[n]>1.008 for z in C))}
    n=len(cal)-1;out['明細']={k:float(z.iloc[n])-1 for k,z in zip(use,C)};return {**out,'狀態':'持有中','日期':cal[n],'淨報酬':NET(B[n]),'天數':n+1,'平均':B[n],'賺錢':int(sum(z.iloc[n]>1.008 for z in C)),'明天目標':goal[min(n+1,N-1)],'剩幾日':N-n-1,**({'最高':top,'跌到就賣':(top-1)*(1-give)} if give and top else {})}
def hold(path,index):
    """檢查手上的部位：今天的停利價、停損價與該做的事。策略可填 S1 或 C1，空白視為 S1。買價空白時用買進日開盤價。"""
    z=pd.read_csv(path,dtype=str,encoding='utf-8-sig').rename(columns=lambda c:c.strip());z=z[z.代號.notna()];plan_=z.get('策略',pd.Series('',index=z.index)).fillna('').str.strip().str.replace('Ｃ','C').str.replace('Ｓ','S').str.upper();box=z[plan_.isin(CRATE)].assign(策略=plan_);z=z[~plan_.isin(CRATE)];far=int((plan_=='G1籃').sum());z=z[plan_.reindex(z.index)!='G1籃'];odd=sorted(set(plan_)-set(CRATE)-{'','S1','C1','G1籃'})
    if far:print(f'另有 {far} 檔 G1籃 的海外 ETF，請用 python g1.py --hold 檢查')
    if odd:sys.exit(f'看不懂的策略：{odd}。可填 S1、C1、'+'、'.join(CRATE))
    n=pull("select stock_id,name from stock",dtype=str).drop_duplicates('stock_id').set_index('stock_id').name;rows=[]
    for r in z.to_dict('records'):
        code,day,plan=r['代號'].strip(),str(pd.Timestamp(r['買進日']).date()),(str(r.get('策略') or 'S1').strip().upper() if str(r.get('策略'))!='nan' else 'S1');assert code.isalnum()
        goal,stop=(np.full(720,.30),0) if plan=='C1' else (GOAL,STOP);cal=[d for d in index.index if d>=day];q=pull(f"select trade_date::text d,open::float8 o,close::float8 c,adj_factor::float8 f from price_daily where stock_id='{code}' and close>0 and trade_date>='{day}' order by 1").set_index('d');o=dict(代號=code,名稱=n.get(code,''),策略=plan,買進日=day)
        if not cal or cal[0] not in q.index:rows.append({**o,'該做的事':'買進日沒有成交價，請確認日期'});continue
        prior=[d for d in index.index if d<cal[0]][-1];given=r.get('買價');given=None if given is None or str(given)=='nan' else float(given);f0,f1=q.f[cal[0]],q.f.iloc[-1];e=(given or q.o[cal[0]])*f0/f1;state,when,net,days=follow(code,prior,index,goal,stop,entry=given);k=len(cal);now=q.c.iloc[-1];step=next((x for x in range(min(k,len(goal)-1),len(goal)) if goal[x]<goal[x-1]),None) if plan!='C1' else None
        act={'停利':f'已於 {when} 碰到停利價，應已賣出','停損':f'已於 {when} 開盤停損，應已賣出','下個交易日開盤停損':'**下個交易日開盤賣出（停損）**','期滿':f'已於 {when} 到期，應已賣出'}.get(state,'續抱，掛停利單');nx=min(k,len(goal)-1);rows.append({**o,'第幾日':k,'買價':round(e,2),'現價':round(now,2),'漲跌%':round((now/e-1)*100,1),'明天停利價':round(e*(1+goal[nx]),2),'停損價':round(e*stop,2) if stop else None,'下次調降':f'再 {step-k+1} 日，降為 +{goal[step]*100:.0f}%' if step else '','該做的事':act})
    print(f'資料到 {index.index[-1]}　買價已換算成目前股價（除權息後）。停損只看每週最後一個交易日的收盤')
    if rows:print(pd.DataFrame(rows).fillna('').to_string(index=False))
    out=[]
    for (plan,day),g in box.groupby(['策略','買進日'],sort=False):
        codes=[c.strip() for c in g.代號];assert all(c.isalnum() for c in codes);own={c:float(v) for c,v in zip(codes,g.get('買價',pd.Series(index=g.index,dtype=str))) if str(v) not in ('nan','None','')};r=crate(codes,str(pd.Timestamp(day).date()),index,plan,own);act={'持有中':f"續抱。已達標，最高漲 {(r['最高']-1)*100:.1f}%，收盤平均跌到 {r['跌到就賣']*100:+.1f}% 以下就賣" if '最高' in r else '續抱，整籃都不動','停利':f"整籃已於 {r.get('日期')} 開盤停利，應已全部賣出",'停損':f"整籃已於 {r.get('日期')} 開盤停損，應已全部賣出",'期滿':f"已於 {r.get('日期')} 到期，應已全部賣出",'下個交易日開盤停利':'**下個交易日開盤全部賣出（停利）**','下個交易日開盤停損':'**下個交易日開盤全部賣出（停損）**','下個交易日開盤期滿':'**下個交易日開盤全部賣出（期滿）**'}.get(r['狀態'],r['狀態']);stop=CRATE[plan][1]
        out.append({'策略':plan,'買進日':r.get('買進日',day),'檔數':r.get('檔數',len(codes)),'第幾日':r.get('天數',''),'整籃平均%':round((r['平均']-1)*100,1) if '平均' in r else '','賺錢檔數':r.get('賺錢',''),'明天目標%':round(r['明天目標']*100) if '明天目標' in r else '','停損%':round((stop-1)*100) if stop else '','剩幾日':r.get('剩幾日',''),'該做的事':act+('。沒有成交價：'+'、'.join(r['沒買到']) if r.get('沒買到') else '')})
    if out:print('\n整籃一起賣的部位。以等額平均計算，收盤達標才賣，個別股票不單獨停利停損');print(pd.DataFrame(out).to_string(index=False))
def save(day,index):
    """把 day 的名單存進 goal80/forward/。只存已經確定的月底，存過的不再更改。回傳說明文字。"""
    s=index[index.index<=day];allow,why,on,ok,*_=verdict(s,day);S,C,_,E,_=pick(day,s,with_elec=True);two,_=second_batch(s,day);T,G=world(day,s);KEEP.mkdir(exist_ok=True);later=series(None);later=later[later.index>day];done=len(later)>0 and later.index[0][:7]!=day[:7] or len(later)==0 and months_end(day);out=[]
    for nm,x,good,flag in (('s1',S,done,allow),('s1e',E,len(E)>0 and done,allow),('c1',C,ok==day,True),('c1b',S,two and done,True),('g1t',G,len(G)>0 and done,True)):
        f=KEEP/f'{nm}_signals.csv';old=pd.read_csv(f,encoding='utf-8-sig',dtype=str) if f.exists() else None
        if not good:
            if nm=='s1':out.append(f'S1：{day} 不是月底最後一個交易日，沒有存檔')
            continue
        if old is not None and (old.signal==day).any():out.append(f'{nm.upper()}：{day} 已經存過，不再更改');continue
        z=pd.DataFrame(dict(signal=day,allowed='是' if flag else '否',reason=why if nm in ('s1','s1e') else f'允許 {int(T.允許.sum())} 個市場' if nm=='g1t' else f'{on} 觸發大跌，{day} '+('站上 60 日線' if nm=='c1' else '月收盤站回 20 個月均線'),rank=np.arange(1,len(x)+1),stock_id=x.代號,name=x.名稱,close=x.收盤.round(2),recorded=pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')));pd.concat([old,z.astype(str)] if old is not None else [z.astype(str)]).to_csv(f,index=False,encoding='utf-8-sig');out.append(f'{nm.upper()}：已存 {len(z)} 檔到 {f.name}')
    return out
def main(a):
    index=series(None);money=float(a[a.index('--money')+1]) if '--money' in a else None;count=int(a[a.index('--count')+1]) if '--count' in a else 20
    if not 10<=count<=20:sys.exit('--count 要在 10 到 20 之間。少於 10 檔時，最差一籃會賠八成以上')
    day=next((x for x in a if len(x)==10 and x[4]=='-'),index.index[-1]);pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',200)
    if '--hold' in a:
        f=KEEP.parents[1]/'positions.csv'
        if not f.exists():sys.exit(f'請先建立 {f}，第一列為 代號,買進日,策略,買價，例如 2412,2026-11-02,S1,130.5。這個檔案不會進 git')
        return hold(f,index)
    if '--track' in a:
        for f in sorted(KEEP.glob('*_signals.csv')):
            if f.name=='g1_signals.csv':continue   # 海外 ETF 由 g1.py 處理
            key=f.name.split('_')[0];z=pd.read_csv(f,encoding='utf-8-sig',dtype={'stock_id':str});g,s=(np.full(120,1.106*1.001/.999-1),0) if key=='s1e' else (GOAL,STOP) if key in ('s1','g1') else (np.full(720,.30),0);tag={'s1':'S1','s1e':'S1 電子短期','c1':'C1 第一批','c1b':'C1 第二批','g1t':'G1 台股版'}[key];r=[follow(c,d,index,g,s) for c,d in zip(z.stock_id,z.signal)];z[['狀態','日期','淨報酬','天數']]=r;z['淨報酬']=(z.淨報酬.astype(float)*100).round(1);z.to_csv(KEEP/f.name.replace('signals','status'),index=False,encoding='utf-8-sig');print(f'\n{tag}　資料到 {index.index[-1]}');print(z.groupby(['signal','allowed']).apply(lambda v:pd.Series(dict(檔數=len(v),停利=(v.狀態=='停利').sum(),停損=(v.狀態=='停損').sum(),持有中=v.狀態.isin(['持有中','下個交易日開盤停損']).sum(),目前賺錢=(v.淨報酬>0).sum(),平均=v.淨報酬.mean())),include_groups=False).round(1).to_string())
            for plan in {'s1':['S1籃'],'s1e':['S1電短'],'c1':[],'c1b':['C1籃','C1籃30','C1籃50'],'g1t':['G1台籃']}[key]:
                for d,v in z.groupby('signal'):
                    after=[x for x in index.index if x>d]
                    if after:r=crate(v.stock_id.tolist(),after[0],index,plan);print(f"  整籃 {plan}　{d}：{r['狀態']}　{r.get('日期','')}　淨報酬 {r['淨報酬']*100:+.1f}%　第 {r['天數']} 日" if '淨報酬' in r else f"  整籃 {plan}　{d}：{r['狀態']}")
        return
    index=index[index.index<=day];day=index.index[-1];allow,why,on,ok,close,ema,ma=verdict(index,day);S,C,n,E,ne=pick(day,index,with_elec=True);print(f'資料日 {day}　加權指數 {close:,.0f}　20 個月均線 {ema:,.0f}　60 日線 {ma:,.0f}');end=months_end(day);print('S1 新部位：'+('可以買。' if allow else '不要買。')+why+('' if end else '（今天不是月底，以今天的收盤代替）'));print('大跌狀態：'+('沒有觸發' if on is None else f'{on} 觸發，'+(f'{ok} 站上 60 日線' if ok else '還沒站上 60 日線')));print(f'\nS1 名單，{n} 檔合格股票中的前 {count} 名。隔日開盤等額買');t=S.head(count).copy();t['停損價約']=t.收盤*STOP;t['半年內停利約']=t.收盤*1.30
    if money:t['整籃股數']=(money*.7/count/t.收盤).astype(int);t['各自管理股數']=(money*.05/t.收盤).astype(int)
    print(t.drop(columns='淨值比').round(2).to_string(index=False));print(f'整籃一起賣（建議）：最多用七成資金平分買 {count} 檔，平均漲幅半年內 +30%、一年內 +25%、兩年內 +20%、之後 +15% 就隔天開盤全部賣，不停損，最長 960 個交易日，每月看一次就夠。');print('每檔各自管理：最多 20 檔、每檔 5%，用同樣的停利，盤中碰到就賣。每週最後一個交易日收盤低於買價 60% 就停損。上表的停損價與停利價只用在這種做法。')
    if len(E):print(f"\nS1 電子短期名單（觀察選項 S1電短，{ne} 檔合格電子股前 {min(count,len(E))} 名，大盤允許才買，整籃淨賺 10% 隔天賣、最多 120 日）：\n  "+'、'.join(f"{r.代號} {r.名稱}" for r in E.head(count).itertuples()))
    two,note=second_batch(index,day)
    if note:print('C1 第二批：'+note+('。隔日開盤用最多三成淨值平分買上面的 S1 名單 20 檔，當成一籃一起賣：整籃平均達到 S1 的停利（半年內 +30%、一年內 +25%、兩年內 +20%、之後 +15%）就全部賣，不停損，最長 960 個交易日。也可以直接買 0050，用同樣的賣法' if two else ''))
    T,G=world(day,index);print(f'\nG1 台股版：{len(T)} 個市場中允許 {int(T.允許.sum())} 個。'+('隔日開盤等額買 '+'、'.join(f'{a} {b}（{c}）' for a,b,c in zip(G.代號,G.名稱,G.市場))+'，當成一籃，賣法和 S1 籃相同。'+('名單有中國時過去只有 78% 獲利，可以跳過這個月。' if G.市場.isin(['上海','深圳']).any() else '') if len(G) else '不到 2 個，不要買。'));print(T.to_string(index=False))
    if ok==day:print('\n**今天是 C1 第一批的訊號。** 這一批在其他市場常失敗，可做可不做，最多用三成淨值。隔日開盤平分買下列 20 檔，漲 30% 賣，最長 720 個交易日');print(C.round(2).to_string(index=False))
    if '--save' in a:
        for x in save(day,index):print(x)
if __name__=='__main__':
    if any(x in ('-h','--help') for x in sys.argv):sys.exit(__doc__)
    main(sys.argv[1:])
