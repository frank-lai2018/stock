"""book_plan.plan 的單元測試：逐日迴圈重算，並和 H2 出場比對。

執行：python book_plan_tests.py
"""
import unittest
from book_plan import *
P=Panel('new')
def slow(h,l,o,c,allow,R,K,S,g,fail):
    """一筆交易逐日走。先處理前提失效與開盤跳空，再加碼、停損、停利。"""
    e=1e-7;added=None;avg=1.;money=1.
    for j in range(len(c)):
        if S and np.isfinite(l[j]) and o[j]<=(1-S)*(1+e):return COST(o[j]/avg),j+1,money
        if fail is not None and fail[j]:return COST(o[j]/avg),j+1,money
        if R and added is None and allow[j] and l[j]<=(1-R)*(1+e):
            p=min(o[j],1-R);avg=(1+K)/(1+K/p);money=1+K;added=j
        if S and l[j]<=(1-S)*(1+e):return COST((1-S)/avg),j+1,money
        if added!=j and h[j]>=avg*(1+g[j])*(1-e):
            t=avg*(1+g[j]);dropped=j>0 and (g[j]<g[j-1] or added==j-1);return COST((max(t,o[j]) if dropped else t)/avg),j+1,money
    return COST(c[-1]/avg),len(c),money
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(s):
        rng=np.random.default_rng(5);i,t=np.nonzero(P.ok[:,400:3100]);t=t+400;k=rng.choice(len(i),260,replace=False);i,t=i[k],t[k];g=P.entry(i,t,960);s.i,s.t=i[g],t[g];s.M=P.paths(s.i,s.t,960);s.allow=np.lib.stride_tricks.sliding_window_view(crash_levels(P)>0,960)[s.t+1]
        b=np.lib.stride_tricks.sliding_window_view(broken(P),960,axis=1)[s.i,s.t+1];s.fail=np.c_[np.zeros((len(b),1),bool),b[:,:-1]]
    def test_loop(self):
        n=0
        for R,K,S,gn,L,f in ((.15,2,.30,'20%',960,0),(.10,1,.30,'遞減30→10',480,0),(.20,2,.60,'50%',960,0),(0,0,.20,'20%',480,0),(.15,1,0,'遞減50→10',960,1),(0,0,0,'30%',960,1),(.10,2,.20,'15%',960,0)):
            g=GOALS[gn].astype('float32');M=tuple(v[:,:L] for v in self.M);fl=self.fail[:,:L] if f else None;r,d,u=plan(M,self.allow[:,:L],R,K,S,g,fl)
            for j in range(len(r)):
                a=slow(*(v[j].astype(float) for v in M),self.allow[j,:L],R,K,S,g[:L].astype(float),fl[j] if f else None);self.assertAlmostEqual(a[0],float(r[j]),4,(R,K,S,gn,L,f,j));self.assertEqual(a[1],int(d[j]),(R,K,S,gn,L,f,j));self.assertEqual(a[2],int(u[j]));n+=1
        print('逐日比對',n,'筆')
    def test_h2(self):
        x=np.where(self.allow,.15,0).astype('float32');a=h2_exit(self.M,x,CURVES['乙']);b=plan(self.M,self.allow,.15,1,0,CURVES['乙']);np.testing.assert_allclose(a[0],b[0],atol=1e-5);np.testing.assert_array_equal(a[1],b[1]);np.testing.assert_array_equal(a[2],b[2])
if __name__=='__main__':unittest.main(verbosity=1)
