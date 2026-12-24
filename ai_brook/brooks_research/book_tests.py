"""book_lib 的單元測試。用逐檔逐根的一般迴圈重算，和向量版逐一比對。

執行：python book_tests.py
"""
import unittest
from book_lib import *
P=Panel('new')
PICK=np.random.default_rng(7).choice(np.flatnonzero(P.ok.any(axis=1)),40,replace=False)
class Small(Panel):
    """只取部分股票的面板。"""
    def __init__(s,rows):
        s.tag='new';s.dates,s.codes=P.dates,P.codes[rows]
        for k in ('o','h','l','c','last','ok','can','amount'):setattr(s,k,getattr(P,k)[rows])
        s.S,s.n=s.c.shape
def slow(O,H,L,C,N):
    """單檔、逐根，直接照 protocol 的文字寫。"""
    B=len(C);live=[bool(np.isfinite(v)) for v in C];o,h,l,c=[],[],[],[];last=float('nan')
    for b in range(B):
        if live[b]:o.append(float(O[b]));h.append(float(H[b]));l.append(float(L[b]));c.append(float(C[b]));last=float(C[b])
        else:o.append(last);h.append(last);l.append(last);c.append(last)
    nan=float('nan');E=[nan]*B;A=[nan]*B;num=den=0.;seen=0
    first=next((b for b in range(B) if c[b]==c[b]),B);e=nan
    for b in range(first,B):
        e=c[b] if b==first else e+(c[b]-e)*2/21
        if b-first>=19:E[b]=e
    tr=[nan if b<=first else max(h[b]-l[b],abs(h[b]-c[b-1]),abs(l[b]-c[b-1])) for b in range(B)]
    for b in range(B):
        w=[x for x in tr[max(0,b-19):b+1] if x==x]
        if b>=19 and len(w)>=15:A[b]=sum(w)/len(w)
    def top_of(b,k):
        w=h[max(0,b-k):b];return max(w) if b-k>=0 and len(w)==k and all(x==x for x in w) else nan
    def bot_of(b,k):
        w=l[max(0,b-k):b];return min(w) if b-k>=0 and len(w)==k and all(x==x for x in w) else nan
    out={k:set() for k in NAMES}
    above=lambda b,k:c[b]-l[b]>=k*max(h[b]-l[b],1e-9)-1e-6*c[b]   # 收在當根的 k 以上，剛好相等也算
    ok=lambda b:live[b] and E[b]==E[b]
    turn=lambda b:h[b]>h[b-1] and above(b,.5)
    run=0;gb_left=0;ma_left=0;since=0;peak=None;level=None;bo_left=0;back_ok=False;trap_left=0;bear=nan;last_r=last_s=-99
    for b in range(21,B):
        if not ok(b):
            # 停牌：不能產生訊號，等待的根數照常減少
            gb_left=max(gb_left-1,0);ma_left=max(ma_left-1,0);since+=1
            if peak and bo_left>0:pass
            if bo_left>0:back_ok=back_ok or l[b]<=level*1.02
            bo_left=max(bo_left-1,0);trap_left=max(trap_left-1,0)
            continue
        before=run;run=run+1 if l[b]>E[b] else 0
        if run==20:out['TREND20'].add(b)
        if before>=20 and l[b]<=E[b]:gb_left=5
        if gb_left>0 and turn(b):out['GB20'].add(b);gb_left=0
        else:gb_left=max(gb_left-1,0)
        if ma_left>0 and turn(b):out['MAGB'].add(b);ma_left=0
        else:ma_left=max(ma_left-1,0)
        if h[b]<E[b]:
            if since>=20 and E[b]>E[b-10]:ma_left=5
            since=0
        else:since+=1
        # 新高與回檔
        hi=top_of(b,N)
        if hi==hi and h[b]>=hi:
            four=all(l[j]>l[j-1] and c[j]>c[j-1] for j in range(b-3,b+1)) and sum(c[j]>o[j] for j in range(b-3,b+1))>=3
            peak=dict(top=h[b],base=bot_of(b,N),bar=b,fast=four,low=float('inf'),seg=float('inf'),segbar=0,n=0,armed=False,near=False,lows=[],bars=[],deep=False)
        elif peak:
            q=peak
            if l[b]<q['seg']:q['seg']=l[b];q['segbar']=b
            q['low']=min(q['low'],l[b]);q['near']=q['near'] or l[b]<=E[b]*1.02
            if q['armed'] and h[b]>h[b-1]:
                q['n']+=1;q['lows'].append(q['seg']);q['bars'].append(q['segbar']);q['seg']=float('inf');q['armed']=False
                if above(b,.5):
                    age=b-q['bar'];ret=(q['top']-q['low'])/max(q['top']-q['base'],1e-9);k=q['n'];z=q['lows'];y=q['bars']
                    if k==1 and age<=3 and q['fast']:out['H1'].add(b)
                    if k==2 and age<=20 and q['near'] and E[b]>E[b-5] and ret<.75:out['H2MA'].add(b)
                    if k==3 and age<=30 and z[0]>z[1]>z[2] and E[b]>E[b-20] and ret<.75:out['WEDGE'].add(b)
                    if k==2 and age<=30 and abs(z[1]-z[0])<=.5*A[b] and y[1]-y[0]>=3 and E[b]>E[b-20] and ret<.75:out['DBBF'].add(b)
                    if k>=2 and .55<=ret<=.75 and not q['deep'] and age<=N:out['DEEP'].add(b);q['deep']=True
            elif not h[b]>h[b-1]:q['armed']=True
        # 突破後回測
        hit=False
        if bo_left>0:
            back_ok=back_ok or l[b]<=level*1.02
            if back_ok and c[b]>=level and turn(b):out['BOP'].add(b);hit=True
            bo_left=0 if hit else bo_left-1
        r=top_of(b,20)
        if bo_left==0 and not hit and r==r and c[b]>r and c[b]-o[b]>=.5*A[b-1] and above(b,2/3):level=r;bo_left=8;back_ok=False
        # 箱底
        s=bot_of(b,20);lead=min(l[b-20-N:b-20]) if b-20-N>=0 else nan
        if r==r and s==s and lead==lead and above(b,.5) and r-s<=.5*(r-lead) and l[b]<=s+.15*(r-s) and c[b]>s and b-last_r>10:out['TRB'].add(b);last_r=b
        # 連續長紅
        pk=top_of(b-2,N) if b-2>=0 else nan
        if all(c[j]>o[j] and above(j,2/3) for j in (b,b-1,b-2)) and c[b]>c[b-1]>c[b-2] and c[b]-o[b-2]>=2.5*A[b-3] and pk==pk and c[b]>pk and b-last_s>10:out['SPIKE'].add(b);last_s=b
        # 失敗的空頭反轉
        if trap_left>0 and c[b]>bear:out['TRAP'].add(b);trap_left=0
        else:trap_left=max(trap_left-1,0)
        if peak and b-peak['bar']<=10 and o[b]-c[b]>=A[b-1] and c[b]<E[b]:bear=h[b];trap_left=5
    return out
class Tests(unittest.TestCase):
    def compare(self,kind,rows):
        q=Small(rows);O,H,L,C,end=frame(q,kind);s,_,_,_=detect(O,H,L,C,HIGH[kind]);total=diff=0
        for j in range(len(rows)):
            z=slow(O[j],H[j],L[j],C[j],HIGH[kind])
            for k in NAMES:
                a=set(np.flatnonzero(s[k][j]).tolist());total+=len(a|z[k]);diff+=len(a^z[k])
        self.assertGreater(total,200);self.assertLessEqual(diff/total,.004,f'{kind} {diff}/{total}')   # 只容許 float32 臨界值造成的零星差異
        print(kind,'比對',total,'個訊號，不同',diff)
    def test_daily(self):self.compare('D',PICK[:12])
    def test_weekly(self):self.compare('W',PICK)
    def test_monthly(self):self.compare('M',PICK)
    def test_frames(self):
        """週線與月線和 pandas resample 相同。"""
        q=Small(PICK[:6]);day=pd.to_datetime(q.dates)
        for kind,rule in (('W','W-SUN'),('M','ME')):
            O,H,L,C,end=frame(q,kind)
            for j in range(6):
                f=pd.DataFrame(dict(o=q.o[j],h=q.h[j],l=q.l[j],c=q.c[j]),index=day);g=f.resample(rule).agg(dict(o='first',h='max',l='min',c='last'));g=g[f.c.isna().resample(rule).size()>0]
                for a,b in ((O,'o'),(H,'h'),(L,'l'),(C,'c')):np.testing.assert_allclose(a[j],g[b].to_numpy('float32'),rtol=1e-6)
            self.assertTrue((np.diff(end)>0).all() and end[-1]==q.n-1)
    def test_no_lookahead(self):
        """砍掉未來資料後，之前的訊號不變。"""
        q=Small(PICK[:15]);O,H,L,C,end=frame(q,'W');cut=500;a,_,_,_=detect(O,H,L,C,52);b,_,_,_=detect(O[:,:cut],H[:,:cut],L[:,:cut],C[:,:cut],52)
        for k in NAMES:np.testing.assert_array_equal(a[k][:,:cut],b[k])
    def test_exits(self):
        """三種出場和逐日迴圈相同。"""
        rng=np.random.default_rng(3);i,t=np.nonzero(P.ok[:,300:3000]);t=t+300;k=rng.choice(len(i),400,replace=False);i,t=i[k],t[k];g=P.entry(i,t,960);i,t=i[g],t[g];M=P.paths(i,t,960)
        from goal_steps import CURVES,h2
        x=np.lib.stride_tricks.sliding_window_view(crash_levels(P),960)[t+1];r,d,u,w=h2_exit(M,x,CURVES['乙'])
        for j in range(0,len(i),7):
            a=h2(tuple(v[j:j+1] for v in M),P.dates[t[j]+1:t[j]+961]);self.assertAlmostEqual(float(a[0][0]),float(r[j]),5);self.assertEqual(int(a[1][0]),int(d[j]));self.assertEqual(int(a[2][0]),int(u[j]))
        up=rng.uniform(.05,.4,len(i));dn=rng.uniform(.05,.4,len(i));q=tuple(v[:,:480] for v in M);net,win,day=barrier(q,up,dn);h,l,o,c=q
        for j in range(len(i)):
            for s in range(480):
                if l[j,s]<=(1-dn[j])*(1+EPS):a=(COST(min(o[j,s],1-dn[j])),False,s+1);break
                if h[j,s]>=(1+up[j])*(1-EPS):a=(COST(1+up[j]),True,s+1);break
            else:v=COST(c[j,479]);a=(v,v>0,480)
            self.assertAlmostEqual(a[0],float(net[j]),4);self.assertEqual(a[1],bool(win[j]));self.assertEqual(a[2],int(day[j]))
if __name__=='__main__':unittest.main(verbosity=1)
