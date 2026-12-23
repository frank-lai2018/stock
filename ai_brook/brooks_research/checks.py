import unittest
from evaluate import *
from screen import screen
class BacktestTests(unittest.TestCase):
    def sim(self,rows):
        a=np.ones((1,7,len(rows)+1))*100
        a[0,6]=1
        for j,row in enumerate(rows):a[0,:4,j+1]=row
        return simulate(np.array([0]),np.array([0]),len(rows)+1,10,10,len(rows),src=a).iloc[0]
    def test_tie(self):
        self.assertEqual(self.sim([[100,112,89,106]]).reason,'stop')
    def test_gap(self):
        z=self.sim([[100,105,99,99],[85,92,81,90]])
        self.assertAlmostEqual(z.ret,.85*.999/1.001-1-.006)
    def test_target_open(self):
        self.assertEqual(self.sim([[100,109,98,108],[113,117,87,91]]).reason,'target')
    def test_deferred(self):
        z=self.sim([[100,101,98,100],[90,90,90,90],[83,85,80,84]])
        self.assertEqual(z.reason,'deferred')
        self.assertAlmostEqual(z.ret,.83*.999/1.001-1-.006)
    def test_locked_entry(self):
        self.assertFalse(self.sim([[110,110,110,110]]).ok)
    def test_timeout(self):
        self.assertEqual(self.sim([[100,101,98,100]]).reason,'time')
    def test_signals_asof(self):
        g,_=universe('test','A')
        for t in sorted(g.t.unique())[::85]:
            expected=codes[g[g.t==t].sort_values(['amount','i'],ascending=[False,True]).i]
            self.assertEqual([r['stock_id'] for r in screen(dates[t])],expected.tolist())
    def test_positions(self):
        d=pd.read_csv(root/'trades.csv')
        for (phase,case),z in d.groupby(['phase','case']):
            self.assertTrue((z.entry==z.t+1).all())
            self.assertTrue(z.ret.notna().all())
            self.assertLessEqual(z.groupby('t').size().max(),3 if case=='C' else 2)
            self.assertTrue((z.exit<dates.searchsorted(PHASES[phase][1])).all())
            for _,w in z.groupby('stock_id'):
                self.assertTrue((w.entry.to_numpy()[1:]>w.exit.to_numpy()[:-1]).all())
            self.assertLessEqual((np.bincount(z.entry,minlength=len(dates))-np.bincount(z.exit+1,minlength=len(dates))).cumsum().max(),10)
    def test_independent_replay(self):
        z=pd.read_csv(root/'trades.csv')
        for a in z[(z.phase=='test') & z.case.isin(['A','A40','A60','A80','B'])].itertuples():
            tp,sl,d=CASES[a.case][1]
            buy=bars[a.i,0,a.entry]*bars[a.i,6,a.entry]
            deferred=False
            for t in range(a.entry,len(dates)):
                o,h,l,c,_,_,f=bars[a.i,:,t]
                ref=bars[a.i,3,t-1]*bars[a.i,6,t-1]
                limit=buy*(1+tp*.01)/f
                stop=buy*(1-sl*.01)/f
                limit=np.ceil(limit/tick(limit)-1e-8)*tick(limit)
                stop=np.floor(stop/tick(stop)+1e-8)*tick(stop)
                due=t-a.entry+1>=d
                if np.isnan(o) or (h==l and o*f<=ref*.905):
                    deferred=deferred or l<=stop or due
                    continue
                if deferred:price=o
                elif o>=limit:price=limit
                elif l<=stop:price=min(o,stop)
                elif h>=limit:price=limit
                elif due:price=c
                else:continue
                self.assertEqual(a.exit,t)
                self.assertAlmostEqual(price*f*.999/(buy*1.001)-1-.006,a.ret)
                break
            else:self.fail('missing exit')
if __name__=='__main__':unittest.main()
